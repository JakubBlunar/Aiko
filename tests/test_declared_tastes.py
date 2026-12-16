"""Dated personal statements and a good conversation are independent signals."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.declared_tastes import comparable, propose, _current, _recent_shift
from app.core.concepts.proposers.base import ProposerContext
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.self_taste import taste_terms
from scripts.declared_taste_replay import CASES, scenario


def note(i, line, day=None):
    at = timephrase.utcnow() + timedelta(days=i if day is None else day)
    return SimpleNamespace(id=i, content=line, created_at=at.isoformat(), source_message_id=i * 2)


def choice(*notes, focus="soft edges", ids=(1, 2)):
    ask = Mock(return_value=[dict(focus=focus, evidence_memory_ids=list(ids))])
    return propose(ProposerContext(call_llm=ask), _current(notes))


def test_aspect_distinction_requires_the_same_subject():
    from app.core.concepts.declared_tastes import _different_aspect

    narrow = "you like the motion of trains"
    assert _different_aspect(narrow, "you dislike trains")
    assert _different_aspect("you like trains", narrow)
    assert not _different_aspect(narrow, "you like trains at night")
    assert not _different_aspect(narrow, "you like the sound of trains")


def test_recurring_quality_stays_distinct_from_the_broader_dislike():
    a = note(1, "I love the colours of bright lights at festivals.")
    b = note(2, "I enjoy the colours of bright lights at fairs.")
    c = note(3, "I dislike bright lights.")
    result, = choice(a, b, c, focus="colours of bright lights")
    assert result.label == "you like the colours of bright lights"
    assert result.evidence == [("memory", "1"), ("memory", "2")]
    assert not choice(a, b, c, focus="bright lights")
    assert not choice(a, b, c, focus="colours of bright lights", ids=(1, 2, 3))


def test_feature_can_cross_activities_but_the_reason_does_not():
    a = note(1, "I love prints with soft edges.")
    b = note(2, "I prefer soft edges in my drawings.")
    result, = choice(a, b)
    assert result.label == "you like soft edges"
    assert result.evidence == [("memory", "1"), ("memory", "2")]
    assert not choice(a, b, focus="soft edges because they calm me")
    assert not choice(a, b, ids=(1, 1))
    assert not choice(a, b, ids=(1, 2, 8))
    assert not choice(a, b, ids=(True, 2))
    b.source_message_id = a.source_message_id
    assert not choice(a, b)


@pytest.mark.parametrize("ids,accepted", [([1, 2], True), ([1], False), ([1, 3], False)])
def test_paraphrases_require_independent_review_and_use_original_words(ids, accepted):
    notes = [note(1, "I love rooms with tall windows."),
             note(2, "I prefer rooms with windows that reach the ceiling.")]
    ask = Mock(side_effect=[
        [dict(focus="windows because they are calming", evidence_memory_ids=[1, 2])],
        [dict(equivalent_ids=ids)],
    ])
    result = propose(ProposerContext(call_llm=ask), notes)
    assert bool(result) is accepted and ask.call_count == 2
    if accepted:
        assert result[0].label == "you like rooms with tall windows"


def test_different_days_conditions_and_directions():
    a = note(1, "I like soft edges.")
    assert not choice(a, note(2, "I love soft edges.", day=1))
    assert not choice(a, note(2, "I dislike soft edges."))
    assert not choice(a, note(2, "I like soft edges when drawing."))
    assert not choice(a, note(2, "I love soft edges."), note(3, "I no longer like soft edges."))
    assert choice(a, note(2, "I love soft edges."), note(3, "I dislike soft edges in photos."))
    # Past support cannot return with a single new observation.
    notes = [a, note(2, "I no longer enjoy soft edges."), note(3, "I love soft edges.")]
    assert not choice(*notes, ids=(1, 3))
    assert choice(*notes, note(4, "I like soft edges."), ids=(3, 4))


@pytest.mark.parametrize("line", [
    "I no longer enjoy this one.", "I might like sharp corners.",
    "I love coffee for now.", "I prefer that one.",
])
def test_local_and_tentative_cannot_overturn(line):
    assert taste_terms(line) is None


def test_scope_can_be_restored_only_from_agreeing_sources():
    a = note(1, "I like open windows when I'm reading.")
    b = note(2, "I prefer open windows when I'm reading.")
    scoped, = choice(a, b, focus="open windows")
    assert scoped.label == "you like open windows when you're reading"
    assert not choice(a, note(2, "I love open windows when painting."), focus="open windows")


def test_gradual_change_requires_different_examples_after_the_last_contrary_one():
    label = "you dislike long pauses"
    a = note(1, "I love songs with long pauses.")
    b = note(3, "I enjoy poems with long pauses.")
    assert _recent_shift([a, b], label) == [a, b]
    assert not _recent_shift([a, note(2, "I like songs with long pauses.")], label)
    assert not _recent_shift([a, note(2, "I hate plays with long pauses."), b], label)
    assert not _recent_shift([a, note(2, "I love plays with long pauses.", day=1)], label)
    assert not _recent_shift([a, b], "you dislike long pauses when reading")


def test_dislike_and_absence_of_liking_are_distinct():
    assert taste_terms("I don't like ice anymore.") == ("stop_like", "ice")
    assert taste_terms("I no longer dislike ice.") == ("stop_dislike", "ice")
    assert taste_terms("I hate ice.") == ("dislike", "ice")


def test_topic_engagement_cannot_reinforce_a_personal_taste():
    store = Mock()
    store.evidence_of.return_value = [SimpleNamespace(src_type="memory")]
    old = SimpleNamespace(concept_id=1, label="you like soft edges", kind="taste", subject="aiko")
    incoming = SimpleNamespace(evidence=[("cluster", "2")], label=old.label)
    assert not comparable(store, old, incoming)
    incoming.evidence = [("memory", "2")]
    assert comparable(store, old, incoming)
    incoming.label = "you dislike soft edges"
    assert not comparable(store, old, incoming)


@pytest.mark.parametrize("case", ["change", "scoped", "same_day", "return", "warming"])
def test_worker_history_and_dependencies_survive_reopening(tmp_path, case, capsys):
    turns, _ = CASES[case]
    responses = []
    calls = iter(enumerate(turns))

    def extract(*args, **kwargs):
        i, (_, _, line) = next(calls)
        raw = json.dumps({"memories": [dict(
            kind="self", temporal_type="preference", content=line,
            evidence=[dict(message_id=2 * i + 2, quote=line)],
        )]})
        responses.append((raw, "stop"))
        return raw, SimpleNamespace(done_reason="stop")

    def stream(messages, **kwargs):
        assert timephrase.today_anchor() in messages[0]["content"]
        prompt = messages[-1]["content"]
        if kwargs["surface"] == "concept_revival_review":
            assert "no longer like" in prompt and "parks with" in prompt
            assert "mazes with" in prompt and "gardens with" in prompt
            assert "maps with" not in prompt and "games with" not in prompt
            yield json.dumps({"verdict": "RESOLVED", "resolved_memory_ids": [3]})
            return
        if case == "warming":
            focus = "strict timers"
            ids = [3, 4] if "quizzes" in prompt else [1, 2]
        elif case == "return":
            focus = "hidden paths"
            ids = [1, 2]
            if "gardens" in prompt:
                assert "maps with" not in prompt
                ids = [4, 5, 6] if "parks" in prompt else [4, 5]
        elif "intricate patterns" in prompt:
            assert "clean lines" not in prompt
            focus, ids = "intricate patterns", [4, 5]
        else:
            focus = "quiet music when reading" if case == "scoped" else "clean lines"
            ids = [1, 2]
        yield json.dumps({"concepts": [dict(focus=focus, evidence_memory_ids=ids)]})

    client = SimpleNamespace(chat_json=extract, chat_stream=stream, responses=responses)
    # Identical embeddings deliberately challenge dedupe across days and opposite tastes.
    embeddings = SimpleNamespace(embed=lambda _: np.ones(8, dtype=np.float32))
    scenario(tmp_path, client, SimpleNamespace(seed=71, model="fixture"), embeddings, case)
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result["passed"], json.dumps(result)
    if case == "same_day":
        assert not any(step["calls"] for step in result["stages"])
        return
    assert result["stages"][1]["before"] == ["candidate"]
    if case == "warming":
        assert result["stages"][2]["active"] == ["you dislike strict timers"]
        assert result["stages"][3]["active"] == ["you like strict timers"]
    if case == "return":
        assert result["stages"][-1]["rows"] == [
            ["you like hidden paths", "active", ["1", "2", "4", "5", "6"]]]
        assert result["stages"][-2]["candidates"] == ["you like hidden paths"]
    if case == "change":
        path = tmp_path / "change.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
            store = ConceptStore(db)
            store.load_all()
            old, new = sorted(store.all(), key=lambda c: c.concept_id)
            assert not store.is_assertable(old.concept_id) and store.is_assertable(new.concept_id)
            assert store.dependencies.withdrawn_premises(old.concept_id) == {
                ("memory", "1"), ("memory", "2")}
            assert memories.get(1).content == turns[0][2]
            assert memories.get(3).content == turns[3][2]
            assert store.dependencies.assess(new.concept_id)["valid_source_count"] == 2
