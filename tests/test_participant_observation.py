from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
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
])
def test_direct_roles_keep_only_source_spans(storage, sentence, expected):
    db, store = storage
    meta = capture(db, sentence)
    row = SimpleNamespace(metadata=meta)
    assert review_participants(row, store) == expected
    assert ("participant_observation" in meta) == bool(expected)
    assert recall_context(row) == ""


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


def test_observer_is_neutral_for_older_notes_and_dedupe(storage):
    db, store = storage
    sentence = "Robin repaired my compass."
    meta = capture(db, sentence)
    old = {k: v for k, v in meta.items() if k != "participant_observation"}
    first = store.add(sentence, "fact", np.ones(3), metadata=old)
    assert review_participants(first, store) == {}
    assert compatible_memories(first, replace(first, metadata=meta))
    assert store.add(sentence, "fact", np.ones(3), metadata=meta) is None
