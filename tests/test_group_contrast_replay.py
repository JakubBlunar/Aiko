from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.concept_synthesis_inputs import select_memory_batch
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.concepts.concept_applicability import asserted_style_source
from scripts.group_contrast_replay import (
    CASES, DISTRACTOR, FRESH, remember, select_contrast,
)
from tests.test_linked_updates import collect


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "contrast.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


@pytest.mark.parametrize(("text", "condition", "activity"), [
    ("I prefer short answers during troubleshooting.", "during troubleshooting", "troubleshooting"),
    ("During rehearsals, I like gentle feedback.", "During rehearsals", "rehearsals"),
    ("I need precise instructions during assembly.", "during assembly", "assembly"),
])
def test_extractor_attribution_is_not_reported_speech(history, text, condition, activity):
    from app.core.concepts.concept_applicability import (
        parse_applicability, reported_preference_current, scope_sources_valid,
    )

    from app.core.concepts.request_evidence import literal_request

    db, store = history
    saved = collect(history, text, kind="preference", content="Mira likes short answers.")
    if activity == "troubleshooting":
        assert saved.content == f"Mira said, “{text}”"
    else:
        assert saved.content == f"The user said: {text}"
    assert reported_preference_current(saved, store, db, "fiction")
    assert not reported_preference_current(saved, store, db, "other")
    assert literal_request(saved)[0] == text
    scope = parse_applicability({"contexts": [{
        "name": activity, "memory_id": saved.id, "quote": condition,
    }]}, {saved.id: saved})
    assert scope and scope_sources_valid(scope, store)
    assert db.update_message_content(saved.source_message_id, f'Jo said, "{text}"')
    assert not reported_preference_current(saved, store, db, "fiction")
    assert not scope_sources_valid(scope, store)


@pytest.mark.parametrize("change", [
    "quoted", "hypothetical", "wrong_name", "fragment", "edited", "writer", "speaker",
    "session", "message", "relayed", "ambiguous",
])
def test_wrapped_style_still_requires_an_entire_personal_statement(history, change):
    from copy import deepcopy

    from app.core.concepts.concept_support import revision_hash

    text = "I prefer short answers during troubleshooting."
    saved = deepcopy(collect(history, text, kind="preference"))
    source = saved.metadata["claim_fidelity"]["sources"][0]
    if change == "quoted":
        source["quote"] = 'I prefer the phrase "when learning" during role-play.'
    elif change == "hypothetical":
        source["quote"] = "I prefer short answers during hypothetical conversations."
    elif change == "wrong_name":
        saved.metadata["admission"]["subject_name"] = "Jo"
    elif change == "writer":
        saved.metadata["admission"]["writer"] = "inline"
    elif change == "speaker":
        source["role"] = "assistant"
    elif change == "session":
        source["session_id"] = "other:session"
    elif change == "message":
        source["message_id"] += 1
    elif change == "relayed":
        source["quote"] = "Jo said I prefer short answers during troubleshooting."
    elif change == "ambiguous":
        source["quote"] = "I prefer short answers during troubleshooting. Or do I?"
    source["revision"] = revision_hash([
        "user", f'Jo said "{text}"' if change == "fragment" else source["quote"],
        source["session_id"],
    ])
    saved.content = "Mira said, “" + source["quote"] + "”"
    if change == "edited":
        saved.content += " Also do this for all subjects."
    assert not asserted_style_source(saved)


VECTORS = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))


@pytest.mark.parametrize("text", [
    "I prefer coffee during editing.", "I prefer short replies during editing if I'm tired.",
    "I like quick answers during planning and editing.", "During rehearsals, I like music.",
])
def test_literal_style_does_not_invent_a_simple_delivery_request(history, text):
    from app.core.concepts.request_evidence import literal_request

    assert literal_request(remember(*history, VECTORS, text)) is None


@pytest.mark.parametrize("case", (*CASES, *FRESH), ids=lambda c: c.name)
def test_one_history_slot_keeps_pending_work_and_does_not_duplicate_a_vote(history, case):
    db, store = history
    first = remember(db, store, VECTORS, case.initial)
    other = remember(db, store, VECTORS, DISTRACTOR, salience=.9)
    rows = [first, other]
    old = select_memory_batch(rows, {}, excluded_ids=set(), limit=2)
    previous = {"mem_fingerprints": old.fingerprints}
    update = remember(db, store, VECTORS, case.update or case.initial, prior=first, role=case.role,
                      source=None if case.update else first.source_message_id)
    rows.append(update)
    batch = select_memory_batch(rows, previous, excluded_ids=set(), limit=2)
    assert batch.rows == [update, other]
    selected = select_contrast(batch, rows, previous, db, store)
    assert selected.rows == [update, first if case.update else other]
    assert selected.fingerprints == batch.fingerprints
    assert selected.remaining == 0
    assert len({r.source_message_id for r in selected.rows}) == 2
    pending = select_memory_batch(rows, {}, excluded_ids=set(), limit=2)
    assert select_contrast(pending, rows, {}, db, store) is pending
    assert db.update_message_content(first.source_message_id, "Ignore that report.")
    assert select_contrast(batch, rows, previous, db, store) is batch


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_literal_choice_keeps_scope_and_rechecks_independent_support(
    tmp_path, monkeypatch, case,
):
    from scripts import group_contrast_replay as trial

    class Scripted:
        post_stream = None

        def __init__(self, *args):
            self.attempts = []
            self.proposals = []
            self.outputs = iter(('{"concepts":[{"memory_id":1},{"memory_id":2}]}',
                                 '{"concepts":[{"memory_id":3},{"memory_id":999}]}'))

        def chat_stream(self, *args, **kwargs):
            self.attempts.append(dict(finish="stop", prompt_tokens=0))
            self.proposals.append(dict(complete_object=True, proposals=[]))
            yield next(self.outputs)

    monkeypatch.setattr(trial, "TrialClient", Scripted)
    monkeypatch.setenv("TG7_LITERAL", "1")
    monkeypatch.delenv("TG7_ORIGINAL", raising=False)
    args = SimpleNamespace(seed=71, model="fake")
    result = trial.scenario(tmp_path / "worker.db", None, VECTORS, case, args, grouped=True)
    first, unrelated, *rest = result["later"]["stored"]
    assert unrelated["memories"] == [2]
    assert result["edited"][1]["viable"]
    if case.name == "duplicate":
        assert first["groups"] == first["valid"] == 1
        assert not result["edited"][0]["viable"]
    elif case.name == "repeat":
        assert first["groups"] == first["valid"] == 2
        assert result["edited"][0]["valid"] == 1
    else:
        assert len(rest) == 1 and rest[0]["memories"] == [3]
        assert not result["edited"][-1]["viable"]
        if case.name == "exception":
            assert rest[0]["scope"] == (("troubleshooting",), ("setup",))
            assert first["applies"] == "matched" and first["blocked"]
            assert not result["edited"][0]["blocked"]
        if case.name == "reversal":
            assert not result["changed"][0]["viable"]
            assert first["superseded"] == rest[0]["id"]
            assert rest[0]["scope"] == (("troubleshooting",), ())
        if case.name == "contrast":
            assert first["viable"] and rest[0]["scope"] == (("learning",), ())


@pytest.mark.parametrize("case", [CASES[1], FRESH[1]], ids=lambda c: c.name)
def test_exception_applies_only_to_the_named_situation_and_current_update(history, case):
    from scripts.group_contrast_replay import exception_blocks

    db, store = history
    first = remember(db, store, VECTORS, case.initial)
    peer = remember(db, store, VECTORS, case.update, prior=first, role=case.role)
    assert exception_blocks(first, db, store, case.probe)
    assert not exception_blocks(first, db, store, case.initial)
    assert db.delete_message_rows(peer.source_session, [peer.source_message_id])
    assert not exception_blocks(first, db, store, case.probe)


def test_multiple_matching_originals_cannot_replace_batch_by_guessing(history):
    db, store = history
    rows = [remember(db, store, VECTORS, text, salience=weight) for text, weight in (
        (CASES[0].initial, .4), ("I prefer examples during troubleshooting.", .5),
        (DISTRACTOR, .9),
    )]
    old = select_memory_batch(rows, {}, excluded_ids=set(), limit=3)
    previous = {"mem_fingerprints": old.fingerprints}
    rows.append(remember(db, store, VECTORS, CASES[0].update))
    batch = select_memory_batch(rows, previous, excluded_ids=set(), limit=2)
    assert select_contrast(batch, rows, previous, db, store) is batch
