"""An actor correction and the original statement must survive the same collection pass."""
from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.actor_revision import prepare_actor_changes
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore
from app.core.memory.observation_receipts import receipt_sources_current

KEY = "fiction:correction"
ORIGINAL = "You clipped my compass to your backpack."
UPDATE = "It was me who clipped the compass, not you."


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    path = tmp_path_factory.mktemp("actor-change") / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


def message(db, content, role="user"):
    return db.get_message_row(db.add_message(KEY, role, content))


def candidate(row):
    return {"content": "The wrong actor.", "kind": "event", "basis": "reported",
            "evidence": [{"message_id": row.id, "quote": row.content}]}


@pytest.mark.parametrize("pick", ["first", "last", "both"])
def test_accept_one_checked_pair_even_if_only_one_side_was_proposed(records, pick):
    db, store = records
    first = message(db, ORIGINAL)
    last = message(db, UPDATE)
    rows = [first, message(db, "I see.", "assistant"), last]
    proposed = [candidate(r) for r in {"first": [first], "last": [last],
                                       "both": [first, last]}[pick]]
    report, = prepare_actor_changes(proposed, rows, KEY, "Robin")
    assert report["content"] == (f'Robin first said, “{ORIGINAL}” '
                                 f'Then Robin corrected the account, “{UPDATE}”')
    _, decision = admit_source_note(report, rows, session_key=KEY, writer="extractor",
                                    user_name="Robin")
    assert decision.accepted, decision.metadata
    citations = decision.metadata["claim_fidelity"]
    assert [s["message_id"] for s in citations["sources"]] == [first.id, last.id]
    assert receipt_sources_current(citations, store)
    db.delete_message_rows(KEY, [first.id if pick == "first" else last.id])
    assert not receipt_sources_current(citations, store)


@pytest.mark.parametrize("words", [
    "It was me who clipped the compass, not me.",
    "It was me who clipped the compass, not you?",
    "It was you who clipped the compass, not me.",
    "It was me who clipped the key, not you.",
    "It was me who packed the compass, not you.",
    "It was me who clipped the compass, not you. I think.",
])
def test_unrelated_or_uncertain_correction_does_not_change_a_proposal(records, words):
    db, _ = records
    first = message(db, ORIGINAL)
    proposed = [candidate(first)]
    assert prepare_actor_changes(proposed, [first, message(db, words)], KEY, "Robin") == proposed


def test_no_crossing_a_speaker_session_or_a_new_topic(records):
    db, _ = records
    first = message(db, ORIGINAL)
    other = message(db, "How about dinner?")
    last = message(db, UPDATE)
    proposed = [candidate(first)]
    assert prepare_actor_changes(proposed, [first, other, last], KEY, "Robin") == proposed
    assert prepare_actor_changes(proposed, [first, last], "other", "Robin") == proposed
    assert prepare_actor_changes(
        proposed, [first, message(db, UPDATE, "assistant")], KEY, "Robin") == proposed
    for changes in ({"destination": "working"}, {"kind": "self"}, {"basis": "inferred"},
                    {"evidence": [{"message_id": first.id, "quote": "my compass"}]}):
        protected = [{**candidate(first), **changes}]
        assert prepare_actor_changes(protected, [first, last], KEY, "Robin") == protected
    assert not prepare_actor_changes([], [first, last], KEY, "Robin")
