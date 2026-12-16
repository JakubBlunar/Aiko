"""An explicitly meaningful episode can be remembered without turning it into a routine."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note
from app.core.memory.personal_response import response_to_moment, separate_moments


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


def test_one_off_choice_does_not_authorize_an_enduring_taste():
    line = "I wore a blue coat for that one performance."
    row = SimpleNamespace(id=1, session_id="s", role="user", content=line,
                          created_at="2026-10-10T12:00:00+00:00")
    proposal = dict(content="Sam prefers blue coats.", kind="preference", basis="reported",
                    temporal_type="durable", evidence=[dict(message_id=1, quote=line)])
    note, outcome = admit_source_note(proposal, [row], session_key="s", writer="extractor",
                                      user_name="Sam")
    assert outcome.accepted and line in note["content"] and "prefers" not in note["content"]
    assert note["temporal_type"] == "past_event"


def test_roles_are_preserved_inside_a_nested_clause():
    text = "The part that mattered was when you stayed until I finished. I felt valued."
    assert response_to_moment(text, "Sam").startswith(
        "Sam felt valued when Aiko stayed until Sam finished.")


def test_split_only_independent_explanations_from_same_speaker():
    rows = [SimpleNamespace(id=n, session_id="s", role="user", content=text,
                            created_at="2026-10-10T12:00:00+00:00") for n, text in enumerate((
        "I felt welcome when you saved me a seat.",
        "I felt heard when you paused the music. That's why that visit was special.",
    ), 1)]
    items = [dict(message_id=row.id, quote=row.content) for row in rows]
    mixed = dict(content="Sam felt heard when Aiko saved a seat.", evidence=items,
                 kind="event", basis="reported")
    first, second = separate_moments([mixed], rows, "s", "Sam")
    assert first["content"] == "Sam felt welcome when Aiko saved Sam a seat."
    assert second["content"] == (
        "Sam felt heard when Aiko paused the music. That visit mattered to Sam.")
    for i, note in enumerate((first, second)):
        assert note["evidence"] == [items[i]]
        _, decision = admit_source_note(note, rows, session_key="s", writer="extractor",
                                        user_name="Sam")
        assert decision.accepted
        assert decision.metadata["admission"]["source_message_ids"] == [rows[i].id]
    for changes in (dict(evidence=items[:1] * 2), dict(basis="inferred"),
                    dict(destination="working"), dict(observation={})):
        proposal = {**mixed, **changes}
        assert list(separate_moments([proposal], rows, "s", "Sam")) == [proposal]
    rows[1].role = "assistant"
    assert list(separate_moments([mixed], rows, "s", "Sam")) == [mixed]
