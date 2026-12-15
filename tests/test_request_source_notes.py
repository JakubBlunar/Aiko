"""Cross-writer checks for requests quoted, adopted or answered by someone else."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note


def write(source, span, proposed, writer):
    row = SimpleNamespace(id=1, role="user", session_id="s", content=source,
                          created_at="2026-10-01T12:00:00+00:00")
    proposal = {"kind": "self_tagged" if writer == "inline" else "preference",
                "content": proposed, "basis": "reported", "temporal_type": "preference",
                "evidence": [{"message_id": 1, "quote": span}]}
    return admit_source_note(proposal, [row], session_key="s", writer=writer, user_name="Mira")


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source, span, claim", [
    ('Jo texted, "For weekend rides, I need the directions in writing."',
     "I need the directions in writing.", "Mira requested written directions on weekend rides."),
    ("My aunt said, “Please read the menu aloud.”",
     "Please read the menu aloud.", "Mira asks for the menu to be read aloud."),
    ('The carpenter wrote: "I prefer hand tools."', "I prefer hand tools.",
     "Mira prefers hand tools."),
])
def test_reported_request_is_not_the_messengers_preference(writer, source, span, claim):
    _, decision = write(source, span, claim, writer)
    assert not decision.accepted
    assert decision.metadata["claim_fidelity_refusal"] == "quoted_speaker"


@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_accept_attributed_reports_and_independent_requests(writer):
    quote = "I prefer hand tools."
    line = f'Jo said, "{quote}"'
    _, attributed = write(line, quote, "Jo prefers hand tools.", writer)
    assert attributed.accepted
    _, independent = write(line + " I prefer power tools.", "I prefer power tools.",
                           "Mira prefers power tools.", writer)
    assert independent.accepted
    _, own = write(f'I wrote: "{quote}"', quote, "Mira prefers hand tools.", writer)
    assert own.accepted


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source", [
    "Remember this: when we rehearse, please pause after each line.",
    "During practice, I prefer you to wait for my signal.",
])
def test_undertaking_inferred_from_just_a_request_preserves_request(writer, source):
    note, decision = write(source, source, "Aiko will wait during practice.", writer)
    assert decision.accepted
    assert note["content"] == "Mira asked: " + source
    assert decision.metadata["admission"]["source_message_ids"] == [1]
    assert decision.metadata["source_note_fallback"] == "request_as_commitment"


def test_an_actual_report_of_an_agreement_can_stand():
    source = "Aiko agreed to wait during practice."
    note, decision = write(source, source, source, "extractor")
    assert decision.accepted and note["content"] == source
    assert "source_note_fallback" not in decision.metadata
