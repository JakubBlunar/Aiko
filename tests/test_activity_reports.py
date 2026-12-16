from types import SimpleNamespace as NS

import pytest

from app.core.conversation.recall_question import with_recall_scope
from app.core.memory.activity_reports import regular_return, separate_aspirations
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.name_scope import news_reminder


def test_relationship_reminder_requires_attributed_news():
    line = "My neighbour Jo won the contest!"
    assert news_reminder([NS(role="user", content=line)])
    assert not news_reminder([NS(role="assistant", content=line)])
    assert not news_reminder([NS(role="user", content="Jo won the contest!")])
    assert not news_reminder([NS(role="user", content="My neighbour Jo could win.")])


def test_correction_guidance_leaves_the_details_open():
    line = "It was you who booked the cabin, not me."
    messages = [dict(role="user", content=line)]
    assert "motive" in with_recall_scope(messages, line)[0]["content"]
    assert with_recall_scope(messages, "Who booked the cabin?") is messages
    line = "You pinned the photo to my jacket."
    reply = with_recall_scope([dict(role="user", content=line)], line)
    assert "I pinned the photo to your jacket." in reply[0]["content"]


def test_schedule_needs_an_assertion():
    assert regular_return("We swim every week again.")
    for modal in ["might", "won't", "never", "hope to", "would", "no longer"]:
        assert not regular_return(f"We {modal} swim every week again.")


@pytest.mark.parametrize("line", [
    "My feet hurt after walking another mile.",
    "I meant that same mile when I said my feet hurt.",
])
def test_another_instance_or_the_same_instance_keeps_its_qualifier(line):
    row = NS(id=5, role="user", session_id="s", content=line,
             created_at="2026-04-04T10:00:00+00:00")
    note = dict(kind="fact", content="Jo's feet hurt after walking miles.",
                evidence=[dict(message_id=5, quote=line)])
    saved, verdict = admit_source_note(note, [row], session_key="s", writer="extractor",
                                       user_name="Jo")
    assert verdict.accepted and line in saved["content"]
    assert saved["temporal_type"] == "past_event"


def test_completed_weekday_drops_calculated_prose_and_keeps_shared_actor():
    line = "We visited the museum on Tuesday."
    row = NS(id=5, role="user", session_id="s", content=line,
             created_at="2026-04-04T10:00:00+00:00")
    note = dict(kind="event", content="Jo visited the museum on Tuesday, April 7, 2026.",
                evidence=[dict(message_id=5, quote=line)])
    saved, verdict = admit_source_note(note, [row], session_key="s", writer="extractor",
                                       user_name="Jo")
    assert verdict.accepted and saved["content"] == f'Jo said, “{line}”'
    assert verdict.metadata["claim_fidelity"]["event_time"].startswith("2026-03-31")


def test_a_step_and_an_aspiration_do_not_supply_a_reason_or_restart():
    rows = [NS(id=i, role="user", session_id="s", content=text,
               created_at="2026-04-04T10:00:00+00:00")
            for i, text in enumerate(("I used to take photographs.",
                                      "I rented a lens again. I hope to exhibit my work."), 1)]
    evidence = [dict(message_id=row.id, quote=row.content) for row in rows]
    note = dict(kind="fact", content="Jo rented a lens to exhibit photos.", evidence=evidence)
    split = separate_aspirations([note, dict(note, evidence=evidence[1:])], rows, "s", "Jo")
    assert len(split) == 2
    for row, item in zip(rows, split, strict=True):
        assert item["content"] == f'Jo said, “{row.content}”'
        assert item["evidence"] == [evidence[row.id - 1]]
        assert item["temporal_type"] == "past_event"
        assert admit_source_note(item, rows, writer="extractor", session_key="s",
                                 user_name="Jo")[1].accepted


@pytest.mark.parametrize("line", [
    "I rented a lens again. I hope to exhibit my work.",
    "I rented a lens today. I hope to exhibit my work.",
    "I rented a lens because I want to exhibit my work.",
])
def test_never_bypass_invalid_or_uncited_evidence(line):
    row = NS(id=5, role="user", session_id="s", content=line)
    note = dict(kind="event", content="Jo took photos.",
                evidence=[dict(message_id=5, quote="I tried a lens.")])
    assert separate_aspirations([note], [row], "s", "Jo") == [note]
    note["evidence"][0]["quote"] = line
    assert separate_aspirations([note], [row], "other", "Jo") == [note]
    if "today" in line or "because" in line:
        assert separate_aspirations([note], [row], "s", "Jo") == [note]


def test_scope_can_follow_recall_without_changing_the_question_or_tool_output():
    q = "Do I still swim with the club? What have I said about my plans?"
    messages = [dict(role="user", content=q), dict(role="assistant", tool_calls=[{}]),
                dict(role="tool", name="recall", content="{}")]
    updated = with_recall_scope(messages, q)
    assert "schedule" in updated[0]["content"]
    assert messages[0]["content"] == q
    assert updated[1:] == messages[1:]
    unrelated = "Do I still have time to catch the bus?"
    original = [dict(role="user", content=unrelated)]
    assert with_recall_scope(original, unrelated) is original
