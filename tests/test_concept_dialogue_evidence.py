from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.concepts.concept_support import revision_hash
from app.core.concepts.dialogue_evidence import dialogue_packet
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.concept_dialogue_replay import CASES, _citations, _fixture, _source_first
from scripts.review_concept_dialogue import review

STAMP = "2026-11-18T12:00:00+00:00"


@pytest.fixture
def history(tmp_path):
    with closing(ChatDatabase(tmp_path / "chat.db")._get_conn()) as conn:
        rows = [("a", "assistant", "Only on the street maps?"),
                ("b", "assistant", "Other session, unrelated."),
                ("a", "user", "Yes, only then."),
                ("a", "assistant", "What did your aunt say?"),
                ("a", "user", 'She said "I hate maps". I like them.')]
        conn.executemany("INSERT INTO messages(session_id,role,content,created_at) "
                         "VALUES(?,?,?,?)", [(*row, STAMP) for row in rows])
        conn.commit()
        yield conn


def memory(mid=3, metadata=None, ident=17):
    return SimpleNamespace(id=ident, source_session="a", source_message_id=mid,
                           metadata=metadata or {})


def test_packet_binds_context_but_counts_only_linked_turns(history):
    roots = [memory(), memory(ident=18), memory(5), memory(None)]
    queries = []
    history.set_trace_callback(queries.append)
    packet = dialogue_packet(history, roots)
    assert len(queries) == packet.message_reads == 1
    assert "Only on the street maps?" in packet.text and "Other session" not in packet.text
    assert "preceding context" in packet.text and "linked turn" in packet.text
    assert packet.exchanges["E1"]["anchor_ids"] == [3]
    assert list(packet.exchanges["E1"]["turn_revisions"]) == [1, 3]
    assert packet.exchanges["E2"]["anchor_ids"] == [5]
    assert packet.skipped["no_message_link"] == packet.skipped["overlap"] == 1
    truncated = dialogue_packet(history, roots[:1], max_chars=12)
    assert not truncated.text and not truncated.exchanges and truncated.skipped["char_budget"] == 1


def test_same_words_with_changed_speaker_context_or_receipt(history):
    cite = {"message_id": 3, "quote": "only then", "role": "user", "source_at": STAMP,
            "revision": revision_hash(["user", "Yes, only then.", "a"])}
    row = memory(metadata={"claim_fidelity": {"sources": [cite]}})
    first = dialogue_packet(history, [row])
    assert "literal citation" in first.text
    history.execute("UPDATE messages SET content='Do you mean posters?' WHERE id=1")
    assert first.exchanges != dialogue_packet(history, [row]).exchanges
    history.execute("UPDATE messages SET content='She used to say only then.' WHERE id=3")
    assert dialogue_packet(history, [row]).skipped["citation_changed"] == 1
    history.execute("DELETE FROM messages WHERE id=3")
    assert dialogue_packet(history, [row]).skipped["source_missing"] == 1


def test_missing_incompatible_and_discontinuous_groups_remain_unavailable(history):
    partial = memory(5, {"admission": {"source_message_ids": [1, 5]}})
    wrong_session = memory(2)
    mixed = memory(3, {"admission": {"source_message_ids": [2, 3]}})
    invalid = memory(3, {"admission": {"evidence": [{"message_id": "3", "quote": "Yes"}]}})
    packet = dialogue_packet(history, [partial, wrong_session, mixed, invalid])
    assert not packet.exchanges
    assert packet.skipped["session_mismatch"] == 2
    assert packet.skipped["nonadjacent_sources"] == packet.skipped["invalid_reference"] == 1


def test_replay_validates_citations_against_the_accepted_proposal():
    proposal = SimpleNamespace(label="Keep the surprise", rationale="Asked explicitly.",
                               reinforces_id=None, evidence=[("memory", "12")])
    item = {"label": proposal.label, "rationale": proposal.rationale,
            "supporting_exchanges": ["E1", "E1", "E2", "E3"]}
    offered = {"E1": {"memory_id": 12}, "E2": {"memory_id": 13}}
    assert _citations(proposal, [item], offered) == {
        "status": "invalid", "valid": ["E1"], "invalid": ["E2", "E3"],
    }
    assert _citations(proposal, [item, item], offered)["status"] == "unmatched"
    assert _citations(proposal, [dict(item, supporting_exchanges="E1")], offered) == {
        "status": "malformed", "valid": [],
    }


def test_unlinked_activity_requires_no_message_lookup(history):
    queries = []
    history.set_trace_callback(queries.append)
    packet = dialogue_packet(history, [memory(None)])
    assert not packet.text and not queries and packet.message_reads == 0


def test_source_first_preserves_unlinked_notes_and_stored_wording(tmp_path):
    path = tmp_path / "replay.db"
    case = next(case for case in CASES if case.name == "conditional")
    with closing(ChatDatabase(path)._get_conn()) as conn, closing(MemoryStore(path)) as store:
        _, kwargs, memories = _fixture(conn, store, case)
        packet = dialogue_packet(conn, memories[::-1])
        shown = _source_first(kwargs, packet.exchanges)["candidates"][0].memories
        assert shown[0] is memories[0]
        assert [m.content for m in shown[1:]] == [
            "See original exchange [E2].", "See original exchange [E1].",
        ]
        assert [store.get(m.id).content for m in shown] == list(case.notes)


def test_cohort_counts_viable_child_support_without_exporting_text(tmp_path):
    path = tmp_path / "cohort.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()) as conn, closing(MemoryStore(path)) as memories:
        store = ConceptStore(db)
        child = Concept(label="A standing request", status="active", kind="boundary",
                        created_at=STAMP, confidence=.9)
        parent = Concept(label="A tentative tension", status="candidate", kind="tension",
                         created_at=STAMP, evidence_model="meta")
        for concept in (child, parent):
            store.add(concept)
        mid = conn.execute("INSERT INTO messages(session_id,role,content,created_at) "
                           "VALUES('room','user','Keep the ending secret',?)", (STAMP,)).lastrowid
        conn.commit()
        row = memories.add("Avoid revealing endings", "self_tagged", np.ones(3),
                           source_session="room", source_message_id=mid)
        store.dependencies.add(child.concept_id, [[("memory", str(row.id))]])
        store.dependencies.add(parent.concept_id, [[("concept", str(child.concept_id))]])
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as snapshot:
            snapshot.execute("PRAGMA query_only=ON")
            result = review(snapshot, "2026-11-01", "2026-12-01")
            assert result["reviewed"] == 2
            assert result["totals"]["exchanges"] == result["totals"]["message_reads"] == 2
            assert sum(v["with_exchange"] for v in result["families"].values()) == 2
            assert "Keep the ending" not in json.dumps(result)
            store.dependencies.withdraw_premise(child.concept_id, ("memory", str(row.id)))
            result = review(snapshot, "2026-11-01", "2026-12-01")
            assert sum(v["with_exchange"] for v in result["families"].values()) == 0
