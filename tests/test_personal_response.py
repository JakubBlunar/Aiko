"""An explicitly meaningful episode can be remembered without turning it into a routine."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note
from app.core.memory.personal_response import response_to_moment


@pytest.mark.parametrize("line", [
    "I felt welcome when you saved me a seat.",
    "The part that mattered was when you stayed for my reading. I felt heard.",
])
def test_one_response_is_an_episode_and_roles_stay_with_the_speaker(line):
    row = SimpleNamespace(id=1, session_id="s", role="user", content=line,
                          created_at="2026-10-10T12:00:00+00:00")
    proposal = dict(content="Sam prefers this attention when meeting friends.",
                    kind="preference", basis="reported", temporal_type="durable",
                    evidence=[dict(message_id=1, quote=line)])
    note, outcome = admit_source_note(proposal, [row], session_key="s", writer="extractor",
                                      user_name="Sam")
    assert outcome.accepted and note["kind"] == "event"
    assert note["temporal_type"] == "past_event" and note["content"].startswith("Sam felt")
    assert "when Aiko" in note["content"]
    assert outcome.metadata["claim_fidelity"]["sources"][0]["quote"] == line


@pytest.mark.parametrize("text", [
    "I always feel welcome when you save me a seat.",
    "I felt welcome when you saved me a seat. Please keep doing it.",
    "I felt relieved when you said I could stay.",
    'Jo said, "I felt welcome when you saved me a seat."',
    "I felt welcome when you saved me a seat today.",
])
def test_no_reclassification_of_instructions_frequency_or_relayed_speech(text):
    assert not response_to_moment(text, "Sam")


def test_roles_are_preserved_inside_a_nested_clause():
    text = "The part that mattered was when you stayed until I finished. I felt valued."
    assert response_to_moment(text, "Sam").startswith(
        "Sam felt valued when Aiko stayed until Sam finished.")
