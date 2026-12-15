"""An utterance date, the day someone planned and the outcome are separate evidence."""
from types import SimpleNamespace

import pytest

from app.core.infra import timephrase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.reported_timing import plan_context


def verdict(text, proposed, *, quote=None, basis='reported'):
    row = SimpleNamespace(id=1, session_id="s", role="user", content=text,
                          created_at="2026-11-22T12:00:00+00:00")
    proposal = dict(kind="event", content=proposed, basis=basis, temporal_type="past_event",
                    evidence=[dict(message_id=1, quote=quote or text)])
    return admit_source_note(proposal, [row], session_key="s", writer="extractor",
                             user_name="Mira")


def test_tomorrow_is_relative_to_the_cited_turn_and_stays_a_plan():
    text = "I'm collecting the parcel tomorrow."
    note, result = verdict(text, "Mira plans to collect the parcel tomorrow.")
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert "2026-11-23" in note["content"] and not timephrase.has_relative_deictic(note["content"])
    fidelity = result.metadata["claim_fidelity"]
    assert fidelity["precision"] == "day" and fidelity["quote"] == "tomorrow"
    assert fidelity["sources"][0]["quote"] == text
    assert "2026-11-23" in plan_context(text, "2026-11-22T12:00:00+00:00")


def test_later_has_no_date_and_no_extra_steps():
    note, result = verdict("I'm collecting the parcel later.",
                           "Mira plans to collect the parcel and open it.")
    assert result.accepted and note["temporal_type"] == "future_plan"
    assert "open" not in note["content"] and "no date" in note["content"]
    assert result.metadata["claim_fidelity"]["event_time"] is None


@pytest.mark.parametrize("text", [
    "I'm collecting the parcel tomorrow if I can.",
    "She said I'm collecting the parcel tomorrow.",
    "I'm not collecting the parcel tomorrow.",
    "I'm thinking of collecting the parcel tomorrow.",
    "I'm collecting the parcel tomorrow?",
    "I'm imagining collecting the parcel tomorrow.",
    "I'm collecting the parcel tomorrow. Actually, that's cancelled.",
])
def test_never_rescue_a_condition_or_a_negative_as_a_plan(text):
    _, result = verdict(text, "Mira plans to collect the parcel tomorrow.")
    assert not result.accepted
    assert not plan_context(text, "2026-11-22T12:00:00+00:00")


def test_an_independent_preference_survives_a_mixed_proposal():
    text = "I ordered a notebook today. I generally prefer blank pages."
    note, result = verdict(text, "Mira ordered a notebook today and prefers blank pages.")
    assert result.accepted and note["temporal_type"] == "preference"
    assert note["content"] == "Mira said, “I generally prefer blank pages.”"
    assert result.metadata["admission"]["evidence"][0]["quote"] == "I generally prefer blank pages."
    _, result = verdict(text, "Mira likes notebooks today.", quote="I ordered a notebook today.")
    assert not result.accepted


def test_recall_distinguishes_the_plan_from_when_it_was_said():
    from app.core.memory.recalled_report import RecalledReport

    report = RecalledReport("user", "I'm taking the lamp tomorrow.",
                            "2026-11-22T12:00:00+00:00", "", None, {})
    text = report.render("Mira", "message")
    assert "2026-11-22" in text and "Planned for Monday 2026-11-23" in text
    assert "can't tell" in text and "took place" not in text


def test_stated_plan_label_only_supports_a_full_verbatim_plan():
    text = "I'm collecting the parcel tomorrow."
    note, outcome = verdict(text, "Mira plans to collect it and return it tomorrow.",
                            basis="stated plan")
    assert outcome.accepted and "return" not in note["content"]
    _, outcome = verdict(text, "Mira plans to collect it tomorrow.",
                         quote="the parcel", basis="stated plan")
    assert not outcome.accepted
