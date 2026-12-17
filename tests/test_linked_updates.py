from contextlib import closing
import json

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.typed_memory_replay import Case, save
from tests.test_memory_extractor_watermark import _FakeEmbedder, _FakeOllama


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "updates.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


def prior(history, text):
    db, store = history
    link = "different_context" if text.startswith(("I prefer", "I like")) else ""
    return save(db, store, _FakeEmbedder(), Case("trial", text, "", link, "", ""))


def collect(history, text, *, content="Mira finished the wooden stand.", kind="event",
            relation=None, edit=None, **fields):
    db, store = history
    key = "fiction:late"
    mid = db.add_message(key, "user", text)
    db.add_message(key, "assistant", "Thanks for telling me.")
    citation = {"message_id": mid, "quote": text}
    note = dict(kind=kind, content=content, evidence=[citation],
                temporal_type="preference" if kind == "preference" else "past_event", **fields)
    if relation:
        note["contextual_relation"] = dict(prior_memory_id=relation, report=citation,
                                           relation="different_context")

    class Embedder(_FakeEmbedder):
        def embed(self, text):
            if edit:
                edit(db, mid)
            return super().embed(text)

    model = _FakeOllama([json.dumps({"memories": [note]})])
    worker = MemoryExtractor(db, store, Embedder(), model, model="fake", min_window_messages=2,
                             context_window=lambda: 16384, user_id_provider=lambda: "fiction",
                             user_display_name_provider=lambda: "Mira")
    count = worker.extract_for_session(key)
    assert len(model.prompts) == 1
    return store.list_recent()[0] if count else None


@pytest.mark.parametrize("text", ["I finished it.", "I heard Tia finished the wooden stand.",
                                  "I finished the wooden bridge.", "Tia finished the wooden stand.",
                                  "I never finished the wooden stand."])
def test_object_person_and_denial_survive_biased_paraphrase(history, text):
    prior(history, "I plan to finish the wooden stand.")
    saved = collect(history, text)
    assert saved.content == f"Mira said, “{text}”"
    assert "follow_through" not in saved.metadata


@pytest.mark.parametrize("change", ["invalid", "edited", "source"])
def test_only_independent_testimony_survives_invalid_or_stale_link(history, change):
    first = prior(history, "I prefer short replies when tired.")
    text = "I prefer long replies during debugging."

    def edit(db, mid):
        if change != "invalid":
            db._get_conn().execute("UPDATE messages SET content='edited' WHERE id=?",
                                   (mid if change == "source" else first.source_message_id,))
            db._get_conn().commit()

    saved = collect(history, text, kind="preference", edit=edit,
                    content="Mira always prefers long replies.",
                    relation=100 if change == "invalid" else first.id,
                    supersedes_memory_id=first.id)
    if change == "source":
        assert saved is None
        return
    assert saved.content == f"Mira said, “{text}”"
    assert not saved.metadata.get("contextual_relation")
    assert saved.metadata["admission"]["supersedes_memory_id"] is None
    assert not history[1].get(first.id).metadata.get("superseded_by")


def test_bad_basis_cannot_be_rescued(history):
    assert collect(history, "I prefer long replies during debugging.", kind="preference",
                   basis="stated", relation=999) is None


@pytest.mark.parametrize(("original", "text", "role"), [
    ("I plan to finish the blue bookcase.", "I finished the blue bookcase.", "reported_completed"),
    ("I plan to submit the award proposal.", "I submitted the award proposal.",
     "reported_completed"),
    ("I plan to complete the garden mural.", "I started the garden mural.", "reported_action"),
    ("I plan a garden tour on Friday.", "I rescheduled the garden tour to Sunday.", "changed_plan"),
    ("I plan a painting lesson.", "I cancelled the painting lesson.", "cancelled"),
    ("I plan a journey by coach.", "I cancelled the coach journey.", "cancelled"),
    ("I plan to draw the station map for my uncle.", "I finished the station map.",
     "reported_completed"),
    ("I plan to knit the cream scarf for Ellis.", "I completed the cream scarf.",
     "reported_completed"),
    ("I prefer warm light during dinner.", "I prefer cool light while reading.",
     "different_context"),
    ("I like taking long walks.", "I like taking long walks except in rain.", "counterexample"),
    ("I prefer the upstairs office.", "I now prefer the lobby instead of the upstairs office.",
     "changed_preference"),
])
def test_unique_target_and_direct_report(history, original, text, role):
    first = prior(history, original)
    choice = original.startswith(("I prefer", "I like"))
    saved = collect(history, text, kind="preference" if choice else "event")
    link = saved.metadata["contextual_relation" if choice else "follow_through"]
    assert link["prior_memory_id"] == first.id
    assert link["relation" if choice else "status"] == role
    assert link["report"]["quote"] == text
    assert saved.metadata["admission"]["temporal_scope"] == saved.temporal_type
    assert history[1].get(first.id).use_count == 0


@pytest.mark.parametrize("reason", ["ambiguous", "other_verb", "other_owner", "edited", "wrong"])
def test_same_words_are_insufficient(history, reason):
    db, store = history
    action = "buy" if reason == "other_verb" else "finish"
    text = f"I plan to {action} the wooden stand."
    first = prior(history, text)
    if reason == "ambiguous":
        prior(history, text)
    if reason == "edited":
        db._get_conn().execute("UPDATE messages SET content='edited' WHERE id=?",
                               (first.source_message_id,))
        db._get_conn().commit()
    if reason == "other_owner":
        store._get_conn().execute("UPDATE memories SET source_session='other:early' WHERE id=?",
                                  (first.id,))
        store._get_conn().commit()
        store._reload_mirror()
    fields = {"follow_through": {"prior_memory_id": 999}} if reason == "wrong" else {}
    saved = collect(history, "I finished the wooden stand.", **fields)
    assert not saved.metadata.get("follow_through")


def test_competing_contexts_do_not_gain_an_arbitrary_link(history):
    prior(history, "I prefer short answers when tired.")
    prior(history, "I prefer detailed answers while coding.")
    saved = collect(history, "I prefer precise answers during reviews.", kind="preference")
    assert not saved.metadata.get("contextual_relation")


@pytest.mark.parametrize("plan", [
    "I plan a city tour by bicycle.", "I plan the bus tour of the city.",
    "I plan a city tour by a bus company.",
])
def test_mode_change_or_shared_words_do_not_cancel_a_trip(history, plan):
    prior(history, plan)
    row = collect(history, "I cancelled the bus city tour.")
    assert not row.metadata.get("follow_through")


def test_finishing_a_gift_does_not_identify_its_recipient(history):
    for who in ("brother", "sister"):
        prior(history, f"I plan to make the silver pendant for my {who}.")
    row = collect(history, "I finished the silver pendant.")
    assert not row.metadata.get("follow_through")
    assert row.content == "Mira said, “I finished the silver pendant.”"


def test_common_head_noun_is_not_a_contextual_preference(history):
    prior(history, "I prefer toy trains while playing.")
    saved = collect(history, "I prefer night trains while travelling.", kind="preference")
    assert not saved.metadata.get("contextual_relation")


@pytest.mark.parametrize(("text", "reason"), [
    ("I finished the wooden stand.", "follow_through_written"),
    ("I finished the wooden door.", "no_unique_match"),
    ("I finished the silver spoon.", "no_targets"),
])
def test_link_counts_are_content_free_and_scoped(history, text, reason):
    from app.core.memory.pattern_accounting import intake_snapshot

    if reason != "no_targets":
        prior(history, "I plan to finish the wooden stand.")
    collect(history, text)
    db, _ = history
    counts = intake_snapshot(db, "fiction")
    assert counts["links_batches"] == counts["links_" + reason] == 1
    assert "wooden" not in str(counts)
    assert not intake_snapshot(db, "elsewhere")


@pytest.mark.parametrize(("plan", "report", "linked"), [
    ("I'll make the garden gate.", "I finally got the garden gate finished.", True),
    ("I am going to finish the cedar chest.", "I've finally finished the cedar chest.", True),
    ("I will submit the music proposal.", "I managed to submit the music proposal.", True),
    ("I plan to send the school form.", "I managed to send the school form.", True),
    ("I plan to finish the cedar chest.", "I got the cedar bench finished.", False),
    ("I plan to submit the music proposal.", "I managed to finish the music proposal.", False),
    ("I plan to make the wooden stand.", "Tia finished the wooden stand.", False),
    ("I plan to make the wooden stand.", "I got it finished.", False),
    ("I plan to make the wooden stand.", "I got the wooden stand nearly finished.", False),
])
def test_indirect_outcomes_preserve_original_citations(history, plan, report, linked):
    from app.core.memory.typed_groups import groups_for

    first = prior(history, plan)
    saved = collect(history, report)
    db, store = history
    view = groups_for(first.id, db=db, store=store, owner="fiction")
    assert bool(view.groups) == linked
    if linked:
        assert saved.metadata["follow_through"]["report"]["quote"] == report
        assert view == groups_for(saved.id, db=db, store=store, owner="fiction")
