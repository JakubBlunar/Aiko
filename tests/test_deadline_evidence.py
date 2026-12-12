"""Repairs are limited to independently cited, unambiguous future due days."""

from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note


def extract(source, content, *, quote=None, timing=None):
    row = SimpleNamespace(id=1, session_id="s", role="user", content=source,
                          created_at="2026-11-22T12:00:00Z")
    note = {"content": content, "kind": "fact", "temporal_type": "past_event",
            "event_time": "2026-02-01T04:30:00Z", "event_time_evidence": timing,
            "evidence": [{"message_id": 1, "quote": quote or source}]}
    return admit_source_note(note, [row], session_key="s", writer="extractor", user_name="Mira")


@pytest.mark.parametrize("day", ["December 10, 2026", "10 December 2026", "2026-12-10"])
def test_future_due_day_is_recovered_from_the_literal_sentence(day):
    quote = f"My portfolio deadline is {day}."
    source = "My interview was on November 16, 2026. " + quote
    note, result = extract(source, f"Mira's portfolio has a deadline of {day}.", quote=quote)
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert result.metadata["admission"]["temporal_scope"] == "future_plan"
    receipt = result.metadata["claim_fidelity"]
    assert receipt["precision"] == "day" and receipt["quote"] == day
    assert receipt["event_time"].startswith("2026-12-10T23:59:")


def test_other_task_and_explicit_day_receipt():
    day = "January 3, 2027"
    note, result = extract(f"My lease renewal is due on {day}.",
                           f"Mira's lease renewal is due {day}.",
                           timing={"message_id": 1, "quote": day})
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert result.metadata["claim_fidelity"]["precision"] == "day"


@pytest.mark.parametrize("source,content", [
    ("My draft is due December 10, 2026.", "Mira's film is due December 10, 2026."),
    ("My draft is due December 10, 2026.", "Mira's draft is due December 11, 2026."),
    ("My draft is due December 10, 2026.", "Jo's draft is due December 10, 2026."),
    ("My draft is due in December.", "Mira's draft is due in December."),
    ("My draft is due December 10.", "Mira's draft is due December 10."),
    ("My draft is due March 1, 2026.", "Mira's draft is due March 1, 2026."),
    ("My draft is due February 30, 2027.", "Mira's draft is due February 30, 2027."),
    ("My draft is due Monday 10, 2027.", "Mira's draft is due Monday 10, 2027."),
    ("My draft if accepted is due December 10, 2026.",
     "Mira's draft if accepted is due December 10, 2026."),
    ("My draft is due December 10, 2026 at 3pm.", "Mira's draft is due December 10, 2026."),
    ("My draft is due December 10, 2026?", "Mira's draft is due December 10, 2026."),
])
def test_no_automatic_date_when_scope_is_uncertain(source, content):
    note, _ = extract(source, content)
    assert note["temporal_type"] != "future_plan"
    assert not note.get("event_time_evidence")


def test_no_date_from_partial_conditional_quote():
    quote = "my draft is due December 10, 2026."
    note, _ = extract("If accepted, " + quote, "Mira's draft is due December 10, 2026.",
                      quote=quote)
    assert not note.get("event_time_evidence")
