from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory, admit_source_note
from app.core.memory.memory_integrity import compatible_memories
from app.core.memory.memory_store import MemoryStore
from app.core.memory.participant_observation import review_participants
from app.core.rag.recall_semantics import recall_context


@pytest.fixture
def storage(tmp_path):
    path = tmp_path / "roles.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


def capture(db, sentence, *, speaker="user", quote=None, content=None, basis="reported"):
    mid = db.add_message("scene", speaker, sentence)
    evidence = [{"message_id": mid, "quote": quote or sentence}]
    result = admit_memory(
        {"content": content or sentence, "kind": "self" if speaker == "assistant" else "fact",
         "basis": basis, "evidence": evidence}, [db.get_message_row(mid)],
        session_key="scene", writer="inline" if speaker == "assistant" else "extractor",
    )
    assert result.accepted
    return result.metadata


@pytest.mark.parametrize(("sentence", "expected"), [
    ("I upgraded your tail.", dict(actor="I", action="upgraded", item="tail", owner="your")),
    ("Aiko’s violin case was repaired by me.",
     dict(actor="me", action="repaired", item="violin case", owner="Aiko")),
    ("Her compass was polished.", dict(action="polished", item="compass")),
    ("She mended her notebook.", dict(action="mended", item="notebook")),
    ("Robin gave the key to me.", dict(actor="Robin", action="gave", item="key", recipient="me")),
    ("Robin gave my key to them.", dict(actor="Robin", action="gave", item="key", owner="my")),
    ("My key was returned by someone.", dict(action="returned", item="key", owner="My")),
    ("I packed my compass carefully.", {}),
    ("I pinned my badge onto your bag.",
     dict(actor="I", action="pinned", item="badge", owner="my", link="onto",
          target="bag", target_owner="your")),
    ("You tied the ribbon to my basket.",
     dict(actor="You", action="tied", item="ribbon", link="to",
          target="basket", target_owner="my")),
    ("I clipped Jo's ribbon to her red folder.",
     dict(actor="I", action="clipped", item="ribbon", owner="Jo", link="to", target="red folder")),
    ("She pinned a note on a board.",
     dict(action="pinned", item="note", link="on", target="board")),
    ("I almost pinned my badge onto your bag.", {}),
    ("I tied my ribbon to your bag and left.", {}),
    ("You tied her ribbon to your bag twice.", {}),
    ("Did you tie my ribbon to your bag?", {}),
    ("My blue folder was handed to Jules by Robin.",
     dict(actor="Robin", action="handed", item="blue folder", owner="My", recipient="Jules")),
    ("If Robin packed my compass, it should be here.", {}),
    ("Robin didn't repair my compass.", {}),
    ("Nobody repaired my compass.", {}),
    ("Did Robin repair my compass?", {}),
    ("Robin said Aiko repaired my compass.", {}),
    ('“I repaired your compass.”', {}),
    ("Robin packed my compass and my folder.", {}),
    ("Robin sent her mine.", {}),
    ("I saw a box of sea glass.", dict(actor="I", action="saw", item="box of sea glass")),
    ("I borrowed a lamp from Ana.", dict(actor="I", action="borrowed", item="lamp",
                                         origin="Ana")),
    ("I tried on a linen jacket.", dict(actor="I", action="tried on", item="linen jacket")),
    ("I bought a key for Liv.", dict(actor="I", action="bought", item="key", beneficiary="Liv")),
    ("I saw a bike at the market.", dict(actor="I", action="saw", item="bike", place="market")),
    ("I almost bought the lamp.", {}),
    ("I saw a lamp and bought it.", {}),
    ("I saw a lamp I might buy.", {}),
    ("I saw a friend of mine.", {}),
])
def test_direct_roles_keep_only_source_spans(storage, sentence, expected):
    db, store = storage
    meta = capture(db, sentence)
    row = SimpleNamespace(metadata=meta)
    assert review_participants(row, store) == expected
    assert ("participant_observation" in meta) == bool(expected)
    assert recall_context(row) == ""


@pytest.mark.parametrize(("report", "citation", "proposal", "expected"), [
    ("I spotted a blue bicycle at the market.", "a blue bicycle", "Robin owns a blue bicycle.",
     "Robin spotted a blue bicycle at the market."),
    ("I borrowed a lamp from Nia.", "I borrowed a lamp", "Robin has Nia's lamp.",
     "Robin borrowed a lamp from Nia."),
    ("I rented a canoe.", "I rented a canoe.", "Robin bought a canoe.", "Robin rented a canoe."),
    ("I bought a coat for myself.", "I bought a coat for myself.", "Robin saw a coat.",
     'Robin said: "I bought a coat for myself."'),
    ("I bought a kite for Mira.", "I bought a kite for Mira.", "Robin owns a kite.",
     "Robin bought a kite for Mira."),
])
def test_extractor_retains_action_when_proposed_owner_is_unsupported(
        storage, report, citation, proposal, expected):
    db, store = storage
    mid = db.add_message("scene", "user", report)
    candidate, decision = admit_source_note(
        {"content": proposal, "kind": "fact", "temporal_type": "durable",
         "evidence": [{"message_id": mid, "quote": citation}], "supersedes_memory_id": 45},
        [db.get_message_row(mid)], session_key="scene", writer="extractor", user_name="Robin")
    assert decision.accepted and candidate["content"] == expected
    assert (candidate["kind"], candidate["temporal_type"]) == ("event", "past_event")
    assert decision.metadata["admission"]["supersedes_memory_id"] is None
    assert decision.metadata["claim_fidelity"]["sources"][0]["quote"] == report
    fields = review_participants(SimpleNamespace(metadata=decision.metadata), store)
    assert fields and "owner" not in fields


def test_item_report_cannot_restore_stale_time_or_fabricate_a_citation(storage):
    db, _ = storage
    sentence = "I saw a lamp yesterday."
    mid = db.add_message("scene", "user", sentence)
    for quote, expected in ((sentence, True), ("I bought a lamp.", False)):
        candidate, result = admit_source_note(
            {"content": "Robin saw a lamp.", "kind": "event",
             "evidence": [{"message_id": mid, "quote": quote}]},
            [db.get_message_row(mid)], session_key="scene", writer="extractor", user_name="Robin")
        assert result.accepted is expected
        assert "yesterday" not in candidate["content"]
        assert "participant_observation" not in result.metadata


def test_role_observation_uses_speakers_words_even_when_summary_swaps_them(storage):
    db, store = storage
    meta = capture(db, "I repaired your notebook.", speaker="assistant",
                   content="Robin repaired Aiko's notebook.")
    source = meta["claim_fidelity"]["sources"][0]
    assert source["role"] == "assistant"
    assert meta["participant_observation"]["revision"] == source["revision"]
    fields = review_participants(SimpleNamespace(metadata=meta), store)
    assert fields["actor"] == "I" and fields["owner"] == "your"


@pytest.mark.parametrize(("source", "quote", "basis"), [
    ("Robin mended my case.", "Robin mended", "reported"),
    ("I imagined it. Robin mended my case.", "Robin mended my case.", "reported"),
    ("Robin mended my case.", "robin mended my case.", "reported"),
    ("Robin mended my case.", "Robin mended my case.", "inferred"),
])
def test_skipped_pilot_fields_do_not_drop_ordinary_notes(storage, source, quote, basis):
    db, _ = storage
    meta = capture(db, source, quote=quote, basis=basis, content="Robin may have mended my case.")
    assert "claim_fidelity" in meta and "participant_observation" not in meta


def test_sqlite_roundtrip_edit_and_rewrite(storage, tmp_path):
    db, store = storage
    sentence = "I handed Aiko's notebook to Jules."
    meta = capture(db, sentence)
    saved = store.add(sentence, "fact", np.ones(3), metadata=meta)
    with closing(MemoryStore(tmp_path / "roles.db")) as reopened:
        row = reopened.get(saved.id)
        assert review_participants(row, reopened)["recipient"] == "Jules"
    assert db.update_message_content(meta["participant_observation"]["message_id"],
                                     "It belonged to Jules.")
    assert review_participants(saved, store) == {}
    store.update(saved.id, content="Robin corrected the ownership.")
    assert "participant_observation" not in store.get(saved.id).metadata


def test_legacy_retry_is_idempotent_and_cannot_absorb_a_new_receipt(storage):
    db, store = storage
    sentence = "Robin repaired my compass."
    meta = capture(db, sentence)
    old = {k: v for k, v in meta.items() if k != "participant_observation"}
    first = store.add(sentence, "fact", np.ones(3), metadata=old)
    assert review_participants(first, store) == {}
    annotated = replace(first, metadata=meta)
    assert compatible_memories(annotated, first)
    assert not compatible_memories(first, annotated)
    assert store.add(sentence, "fact", np.ones(3), metadata=meta) is None


def save_report(db, store, sentence, *, wording=None, force=False):
    return store.add(wording or sentence, "fact", np.array([1., 0.]),
                     metadata=capture(db, sentence), tier="scratchpad", skip_dedupe=force)


@pytest.mark.parametrize(("first", "second", "expected"), [
    ("I washed her lunchbox.", "I washed Ana's lunchbox.", 2),
    ("I clipped my pin to your bag.", "I clipped my pin to my bag.", 2),
    ("I clipped my pin to your bag.", "I clipped my pin to your coat.", 2),
    ("I clipped my pin to your bag.", "I clipped the pin to your bag.", 2),
    ("I clipped my pin to your bag.", "I clipped my pin to your bag.", 1),
    ("I washed Ana's lunchbox.", "I washed her lunchbox.", 2),
    ("I washed her lunchbox.", "I washed her lunchbox.", 2),
    ("I copied the brass key.", "I copied the steel key.", 2),
    ("I lent my lamp to Jen.", "I lent my lamp to Jenny.", 2),
    ("I lent my lamp to Jennifer (also called Jen).", "I lent my lamp to Jen.", 1),
    ("I lent my lamp to Jen.", "I lent my lamp to Jennifer (also called Jen).", 2),
    ("Kit packed my backpack.", "My backpack was packed by Kit.", 1),
    ("I saw a lamp.", "I bought a lamp.", 2),
    ("I borrowed a lamp from Mia.", "I bought a lamp from Mia.", 2),
    ("I borrowed a lamp from Mia.", "I borrowed a lamp from Lia.", 2),
    ("I bought a lamp for Mia.", "I bought a lamp for Lia.", 2),
    ("I saw a lamp at the market.", "I saw a lamp at the fair.", 2),
    ("I rented a lamp from Mia.", "I rented a lamp from Mia.", 1),
    ("I lent my lamp to Kim.", "I returned my lamp to Kim.", 2),
])
def test_role_check_even_when_generated_notes_and_vectors_are_identical(storage,
                                                                       first, second, expected):
    db, store = storage
    for report in (first, second):
        save_report(db, store, report, wording="A workshop log entry.")
    assert store.count() == expected


def test_short_nickname_cannot_bridge_two_explicit_names(storage):
    db, store = storage
    for name in ("Bee", "Beatrice (aka Bee)", "Bianca (aka Bee)"):
        save_report(db, store, f"I mailed my notebook to {name}.")
    assert store.count() == 3


def test_archived_source_cannot_absorb_the_only_active_report(storage):
    db, store = storage
    report = "I copied my recipe."
    first = save_report(db, store, report)
    store.update(first.id, tier="archive")
    fresh = save_report(db, store, report)
    assert fresh is not None and fresh.tier == "scratchpad"


def test_edit_to_survivor_during_consolidation_keeps_the_other_report(storage):
    from tests.test_memory_consolidation_worker import _make_worker

    db, store = storage
    sources = [save_report(db, store, text, force=True) for text in (
        "I mailed my recipe to Noor.", "My recipe was mailed to Noor by me.",
    )]
    changed = []

    def correct_survivor(event):
        changed.append(event["memory_id"])
        store.update(event["memory_id"], content="Robin corrected the workshop log.")

    _make_worker(store, notify=correct_survivor).run()
    assert len(changed) == 1
    assert all(store.get(m.id).tier != "archive" for m in sources)


@pytest.mark.parametrize("change", ["source_edit", "wrong_speaker", "wrong_session", "bad_span"])
def test_unverifiable_receipt_cannot_absorb_fresh_report(storage, change):
    db, store = storage
    text = "I polished my kettle."
    metadata = capture(db, text)
    source = metadata["claim_fidelity"]["sources"][0]
    if change == "source_edit":
        db.update_message_content(source["message_id"], "I polished Mia's kettle.")
    elif change == "wrong_speaker":
        source["role"] = "assistant"
    elif change == "wrong_session":
        source["session_id"] = "elsewhere"
    else:
        metadata["participant_observation"]["spans"]["owner"] = [0, 1]
    store.add(text, "fact", np.array([1., 0.]), metadata=metadata)
    assert save_report(db, store, text) is not None


@pytest.mark.parametrize("worker", ["periodic", "scratchpad"])
@pytest.mark.parametrize("edited", [False, True])
def test_real_consolidators_preserve_receipts_and_check_sources(storage, worker, edited):
    from app.core.memory.memory_consolidator import MemoryConsolidator
    from tests.test_memory_consolidation_worker import _make_worker

    db, store = storage
    first = save_report(db, store, "I folded my blue apron.", force=True)
    same = save_report(db, store, "My blue apron was folded by me.", force=True)
    other = save_report(db, store, "I folded her blue apron.", force=True)
    if edited:
        mid = same.metadata["participant_observation"]["message_id"]
        db.update_message_content(mid, "The apron belonged to someone else.")
    if worker == "periodic":
        MemoryConsolidator(ollama=object(), model="unused", memory_store=store,
                           chat_db=db).maybe_run("scene")
    else:
        _make_worker(store).run()
    active = [m for m in (first, same, other) if store.get(m.id).tier != "archive"]
    assert other in active
    assert len(active) == (3 if edited else 2)
    if not edited:
        survivor = next(m for m in active if m.id != other.id)
        assert review_participants(store.get(survivor.id), store)["owner"].casefold() == "my"


@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_two_objects_keep_the_original_perspective_and_no_extra_details(storage, writer):
    from app.core.memory.recalled_report import recalled_report

    db, store = storage
    original = "You clipped the key to my bag."
    mid = db.add_message("scene", "user", original)
    candidate, decision = admit_source_note(
        dict(kind="event" if writer == "extractor" else "self_tagged",
             content="Robin clipped Aiko's small key to the bag for luck.",
             evidence=[{"message_id": mid, "quote": "clipped the key"}]),
        [db.get_message_row(mid)], session_key="scene", writer=writer, user_name="Robin")
    assert decision.accepted and original in candidate["content"]
    assert "small" not in candidate["content"]
    memory = store.add(candidate["content"], candidate["kind"], np.ones(3),
                       source_session="scene", source_message_id=mid, metadata=decision.metadata,
                       temporal_type=candidate["temporal_type"])
    report = recalled_report(memory, store).render("Robin", "")
    assert "Aiko clipped the key to the bag." in report
    assert "Robin owned the bag." in report
    assert "Nobody said who owned the key" in report
