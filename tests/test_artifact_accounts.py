"""Memory admission must distinguish describing, handling and making the same work."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note


def store_proposal(source, claim, writer, *, quote, extra=None):
    row = SimpleNamespace(id=1, session_id="s", role="user", content=source, created_at="")
    proposal = {"content": claim, "kind": "fact" if writer == "extractor" else "self_tagged",
                **(extra or {})}
    if quote is not None:
        proposal["evidence"] = [{"message_id": 1, "quote": quote}]
    return admit_source_note(proposal, [row], session_key="s", writer=writer, user_name="Mira")


@pytest.mark.parametrize("writer", ["extractor", "inline"])
@pytest.mark.parametrize(("source", "quote", "expected"), [
    ("The label looks like a star. The display is confirmed! I folded that star into a lantern.",
     "looks like a star", "The label looks like a star."),
    ("The medallion reminds me of a shell.", "a shell", "The medallion reminds me of a shell."),
    ("There are two kites on the envelope.", "two kites", "There are two kites on the envelope."),
    ("I didn't carve the print. I framed it.", "carve the print",
     "I didn't carve the print."),
    ("Rowan designed the label and I tied it on.", "designed the label",
     "Rowan designed the label and I tied it on."),
    ("I made the frame, not the print.", "made the frame", "I made the frame, not the print."),
    ("I made the label myself.", "made the label", "I made the label myself."),
    ("The badge resembles a poppy. I made it.", "I made it.",
     "The badge resembles a poppy. I made it."),
])
def test_credit_keeps_the_cited_actors_objects_and_qualifications(source, quote, expected, writer):
    note, outcome = store_proposal(source, "Mira designed the label and confirmed its display.",
                                   writer, quote=quote, extra={"supersedes_memory_id": 42})
    assert outcome.accepted and note["content"] == f'Mira said, “{expected}”'
    assert outcome.metadata["admission"]["evidence"] == [{"message_id": 1, "quote": expected}]
    assert outcome.metadata["admission"]["supersedes_memory_id"] is None


def test_plain_tag_cannot_assign_creation_from_resemblance():
    source = "The bag resembles an accordion."
    _, outcome = store_proposal(source, "Mira designed the bag.", "inline", quote=None)
    assert not outcome.accepted
    _, ordinary = store_proposal(source, "Mira prefers short reminders.", "inline", quote=None)
    assert ordinary.accepted
    literal, supported = store_proposal(source, source, "inline", quote=None)
    assert supported.accepted and literal["content"] == f'Mira said, “{source}”'


def test_comparison_in_another_sentence_does_not_replace_an_independent_note():
    source = "The pin looks like a leaf. I go to choir on Wednesdays."
    text = "Mira goes to choir on Wednesdays."
    note, outcome = store_proposal(source, text, "extractor", quote="I go to choir on Wednesdays.")
    assert outcome.accepted and note["content"] == text


def test_a_resemblance_is_not_durable_taste_but_a_stated_preference_can_be():
    for source, claim, kind in (
        ("The pin looks like a leaf.", "Mira likes her original design.", "event"),
        ("I like the pin because it looks like a leaf.", "Mira likes the leaf-shaped pin.",
         "preference"),
    ):
        note, outcome = store_proposal(source, claim, "extractor", quote=source,
                                       extra={"kind": "preference"})
        assert outcome.accepted and note["kind"] == kind
        if kind == "event":
            assert note["content"] == f'Mira said, “{source}”'


def test_reversed_status_citations_do_not_assign_two_events_to_one_project():
    lines = ["The market got the go-ahead!", "The exhibition is confirmed!"]
    rows = [SimpleNamespace(id=i, session_id="s", role="user", content=s, created_at="")
            for i, s in enumerate(lines, start=1)]
    proposal = {"content": "Mira confirmed both dates for her market exhibition.", "kind": "event",
                "evidence": [{"message_id": row.id, "quote": row.content} for row in rows[::-1]]}
    note, outcome = admit_source_note(proposal, rows, session_key="s", writer="extractor",
                                      user_name="Mira")
    assert outcome.accepted and note["content"] == f'Mira said, “{lines[0]}” “{lines[1]}”'
    assert outcome.metadata["admission"]["source_message_ids"] == [1, 2]


def test_an_everyday_decision_stays_on_its_existing_path():
    source = "I made a decision to take a break."
    claim = "Mira made a decision to take a break."
    note, outcome = store_proposal(source, claim, "extractor", quote=source)
    assert outcome.accepted and note["content"] == claim
