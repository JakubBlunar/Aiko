from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.dialogue_evidence import boundary_clarifications
from app.core.concepts.proposers.base import ProposerContext
from app.core.concepts.proposers.boundary_user import propose_boundary_user
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore


@pytest.fixture
def history(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), closing(MemoryStore(db_path=tmp_path / "chat.db")) as store:
        yield db, store


def note(history, words, *, quote=None, speaker="user", session="studio"):
    db, store = history
    mid = db.add_message(session, speaker, words)
    return store.add("Mira discussed how to start a rehearsal.", "self_tagged", np.ones(3),
                     skip_dedupe=True, source_session=session, source_message_id=mid,
                     metadata={"admission": {"subject": "user", "evidence": [
                         {"message_id": mid, "quote": words if quote is None else quote},
                     ]}})


@pytest.mark.parametrize(("middle", "second_session", "allowed"), [
    (None, "studio", True),
    (("assistant", "Which ones do you mean?"), "studio", True),
    (("assistant", "What did your director ask for?"), "studio", False),
    (("user", "I was thinking about the theatre."), "studio", False),
    (None, "elsewhere", False),
])
def test_neighbouring_request_is_still_the_referent(history, middle, second_session, allowed):
    db, store = history
    first = note(history, "Please wait for my signal to begin.")
    if middle:
        db.add_message("studio", *middle)
    second = note(history, "I meant the solo rehearsals only.", session=second_session)
    pairs = boundary_clarifications(store, [second, first], "Mira")
    assert bool(pairs) == allowed
    if allowed:
        label, rationale = pairs[first.id, second.id]
        assert "“Please wait for my signal to begin.”" in label
        assert "“I meant the solo rehearsals only.”" in label
        assert f"memory [{second.id}]" in rationale


@pytest.mark.parametrize(("words", "quote", "speaker"), [
    ("Our conductor said, please check with me before starting.", None, "user"),
    ("Please wait for tomorrow.", None, "user"),
    ("Please wait for my signal.", "wait for my signal", "user"),
    ("Please wait for my signal.", None, "assistant"),
])
def test_partial_or_unsuitable_receipts_cannot_supply_label(history, words, quote, speaker):
    _, store = history
    first = note(history, words, quote=quote, speaker=speaker)
    second = note(history, "I meant the solo rehearsals.")
    assert not boundary_clarifications(store, [first, second], "Mira")


def test_writer_rechecks_sources_and_defers_opposite_reinforcement(history):
    from test_concept_synthesis_worker import WorkerHarness

    db, store = history
    a = note(history, "Please wait for my signal.")
    b = note(history, "I meant the solo rehearsals only.")
    raw = {"label": "Ask Mira for the signal", "rationale": "Aiko checks first.",
           "evidence_memory_ids": [a.id, b.id]}
    ctx = ProposerContext(call_llm=lambda *_: [raw], user_name="Mira",
                          boundary_clarifications=lambda notes:
                          boundary_clarifications(store, notes, "Mira"))
    proposal, = propose_boundary_user(ctx, memories=[a, b])
    half = replace(ctx, call_llm=lambda *_: [{**raw, "evidence_memory_ids": [a.id]}])
    assert not propose_boundary_user(half, memories=[a, b])
    worker = WorkerHarness(lambda *_: {}).worker
    worker._memory_store = store
    worker._concept_store = ConceptStore(db)
    worker._user_name_provider = lambda: "Mira"
    stats = {"added": 0, "reinforced": 0, "by_subject": {}}
    worker._persist(replace(proposal, clarified_wording=None), stats)
    old, = worker._concept_store.all()
    worker._persist(replace(proposal, reinforces_id=old.concept_id), stats)
    with patch.object(worker, "_find_duplicate", return_value=(old, .99)):
        worker._persist(replace(proposal), stats)
    assert worker._routing_stats["uncertain_match"] == 2
    assert stats["reinforced"] == 0
    db._get_conn().execute("UPDATE messages SET content='Different speaker intent' WHERE id=?",
                           (a.source_message_id,))
    db._get_conn().commit()
    worker._persist(proposal, stats)
    assert stats["dependency_source_changed"] == 1
    assert stats["added"] == 1
