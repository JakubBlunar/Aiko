"""An episode is not a motive. Its expressly meaningful details matter."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note


def admit(lines, claim):
    rows = [SimpleNamespace(id=n, session_id="s", role="user", content=line,
                            created_at="2026-10-10T12:00:00+00:00")
            for n, line in enumerate(lines, 1)]
    note = dict(kind="event", content=claim, basis="reported", temporal_type="past_event",
                evidence=[dict(message_id=row.id, quote=row.content) for row in rows])
    return admit_source_note(note, rows, session_key="s", writer="extractor", user_name="Robin")


@pytest.mark.parametrize("lines,claim", [
    (["I moved the chair.", "I closed the window."], "Robin prefers a quiet workplace."),
    (["I raised the shade."], "Robin raised the shade to improve the lighting."),
    (["I moved my seat to the left."], "Robin moved a seat to ensure a clear view."),
    (["I placed a cushion on the bench."], "Robin likes soft benches."),
])
def test_an_action_only_does_not_author_a_preference_or_reason(lines, claim):
    _, outcome = admit(lines, claim)
    assert not outcome.accepted and outcome.metadata["claim_fidelity_refusal"] == "added_stance"


@pytest.mark.parametrize("line,claim", [
    ("I preferred the wide bench.", "Robin prefers the wide bench."),
    ("I opened the door to improve the airflow.", "Robin opened it to improve the airflow."),
    ("I replaced the fuse.", "Robin replaced the fuse."),
    ("I moved a book to the left.", "Robin moved a book to the left."),
])
def test_taste_purpose_and_ordinary_testimony_remain_available(line, claim):
    assert admit([line], claim)[1].accepted


def test_a_first_can_be_qualified_by_a_specific_period():
    text = "I played a full set by myself for the first time since my break."
    note, outcome = admit([text], "Robin played a full set by herself.")
    assert outcome.accepted and text in note["content"]
    assert outcome.metadata["source_note_fallback"] == "lost_first"
    assert note["content"].startswith("Robin said")


@pytest.mark.parametrize("basis", ["stated", "explicit correction"])
def test_mislabeled_correction_keeps_only_the_full_report(basis):
    source = "Actually, the regular practice meets on Monday instead of Friday."
    row = SimpleNamespace(id=1, session_id="s", role="user", content=source,
                          created_at="2026-10-10T12:00:00+00:00")
    proposal = dict(kind="fact", content="Robin loves going to practice on Mondays.",
                    temporal_type="durable", basis=basis, supersedes_memory_id=59,
                    evidence=[dict(message_id=1, quote=source)])
    note, outcome = admit_source_note(proposal, [row], session_key="s", writer="extractor",
                                      user_name="Robin")
    assert outcome.accepted and note["content"] == f'Robin said, “{source}”'
    assert "supersedes_memory_id" not in note
    assert outcome.provenance == "inferred"
    assert outcome.metadata["admission"]["supersedes_memory_id"] is None
    for other in (
        source + " No, that's wrong.", "Actually, I'm going there today instead of Friday.",
        "I prefer Monday instead of Friday.", "Actually, what about Monday instead of Friday?",
    ):
        row.content = other
        for quote in (other, source):
            proposal["evidence"][0]["quote"] = quote
            _, result = admit_source_note(proposal, [row], session_key="s", writer="extractor")
            assert not result.accepted


@pytest.mark.parametrize("reason", ["due to", "because of", "caused by"])
def test_a_repeated_observation_does_not_establish_a_mechanism(reason):
    report = "My screen often flickers after lunch."
    claim = f"Robin's screen often flickers {reason} heat."
    note, outcome = admit([report], claim)
    assert outcome.accepted and note["content"] == f'Robin said, “{report}”'
    assert note["temporal_type"] == "durable"
    note, outcome = admit(["My screen often flickers because of heat."], claim)
    assert outcome.accepted and note["content"] == claim


def test_a_milestone_cannot_alone_establish_a_feeling():
    _, outcome = admit(["That was my first time giving a talk! I did it."],
                       "Robin felt relieved after giving a talk.")
    assert not outcome.accepted and outcome.metadata["claim_fidelity_refusal"] == "added_feeling"
    assert admit(["I felt relieved after my first talk."], "Robin felt relieved.")[1].accepted
