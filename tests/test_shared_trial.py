"""One-off convenience and a request to stop don't establish a preferred replacement."""
from contextlib import closing
from types import SimpleNamespace

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore
from app.core.memory.shared_trial import exchange_sources, prepare_trials


def setup_trial(feedback):
    lines = ["I used to start our weekend games.", "How about shorter games instead?",
             "We tried shorter games this week.", "I enjoyed shorter games.", feedback]
    rows = [SimpleNamespace(id=n, session_id="s", role="user" if n % 2 else "assistant",
                            content=line, created_at="2026-10-10T12:00:00+00:00")
            for n, line in enumerate(lines, 1)]
    note = dict(content="Robin prefers long games.", kind="preference", basis="reported",
                temporal_type="durable", evidence=[dict(message_id=5, quote=feedback)])
    return rows, note


@pytest.mark.parametrize("line", [
    "I love shorter games too. Let's keep doing that.", "I'd like us to stop doing shorter games.",
    "That worked this week. I was short on time.",
])
def test_user_report_does_not_certify_mutual_endorsement(line):
    rows, proposal = setup_trial(line)
    note, = prepare_trials([proposal], rows, "s", "Robin")
    assert note["kind"] == "event" and "this week" not in note["content"]
    assert "long games" not in note["content"] and "We tried shorter games" in note["content"]
    assert (line in note["content"] if line.startswith("I")
            else "on that occasion" in note["content"])
    _, result = admit_source_note(note, rows, session_key="s", writer="extractor",
                                  user_name="Robin")
    assert result.accepted, result.metadata
    assert result.metadata["admission"]["source_message_ids"] == [3, 5]


@pytest.mark.parametrize("index,attr,value", [
    (1, "content", "How about shorter songs instead?"), (2, "role", "assistant"),
    (3, "session_id", "other"), (4, "created_at", "2026-10-10T14:00:00+00:00"),
    (4, "content", "I prefer longer games."), (4, "id", 8),
])
def test_no_bridge_or_supersession(index, attr, value):
    rows, proposal = setup_trial("That worked this week.")
    rows[4].content = "That worked this week. I was short on time."
    setattr(rows[index], attr, value)
    assert prepare_trials([proposal], rows, "s", "Robin") == [proposal]


def test_expose_a_complete_pair_only_while_both_sources_are_current(tmp_path):
    source, proposal = setup_trial("That worked this week. I was short on time.")
    db = ChatDatabase(tmp_path / "trial.db")
    with closing(db._get_conn()), closing(MemoryStore(tmp_path / "trial.db")) as store:
        rows = [db.get_message_row(db.add_message("s", row.role, row.content)) for row in source]
        note, = prepare_trials([proposal], rows, "s", "Robin")
        _, decision = admit_source_note(note, rows, session_key="s", writer="extractor",
                                        user_name="Robin")
        memory = SimpleNamespace(content=note["content"], metadata=decision.metadata,
                                 source_session="s", kind="event")
        assert len(exchange_sources(memory, store, memory.content)) == 2
        assert not exchange_sources(memory, store, memory.content[:16])
        db.delete_message_rows("s", [rows[2].id])
        assert not exchange_sources(memory, store, memory.content)


@pytest.mark.parametrize("response", [
    "I enjoyed them.", "Yes, let's keep doing that.", "Only for one more concert.",
])
def test_trial_and_reply_stay_user_reports_even_if_collector_assumes_assent(response):
    rows, proposal = setup_trial(response)
    rows[2].content = "We tested shorter games together."
    rows[3].content = "Would you like to try shorter games again?"
    proposal.update(content="Robin and Aiko agreed to keep playing.", basis="explicit agreement")
    note, = prepare_trials([proposal], rows, "s", "Robin")
    assert note["basis"] == "reported" and note["kind"] == "event"
    assert "agreed" not in note["content"] and response in note["content"]
    assert rows[3].content not in note["content"]
    assert [s["message_id"] for s in note["evidence"]] == [3, 5]
    _, admission = admit_source_note(note, rows, session_key="s", writer="extractor",
                                     user_name="Robin")
    assert admission.accepted, admission.metadata
    rows[3].content = "Would you like to try longer games again?"
    assert prepare_trials([proposal], rows, "s", "Robin") == [proposal]
