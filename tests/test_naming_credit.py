"""Naming, suggesting and adopting have different speakers and different evidence."""
from types import SimpleNamespace

import pytest

from app.core.memory.memory_admission import admit_source_note
from app.core.memory.naming_credit import naming_label
from app.core.conversation.clarification_reply import CHANGE_NEWS_GUIDANCE, ordinary_reply_guidance


def propose(source, claim, writer, *, quote=None, other_role="assistant"):
    rows = [SimpleNamespace(id=1, session_id="s", role="user", content=source, created_at=""),
            SimpleNamespace(id=2, session_id="s", role=other_role, created_at="",
                            content="I'm calling it Peach Bell.")]
    note = {"content": claim, "kind": "fact" if writer == "extractor" else "self_tagged"}
    if writer == "extractor" or quote is not None:
        note["evidence"] = [{"message_id": 1, "quote": quote or source}]
    return admit_source_note(note, rows, session_key="s", writer=writer,
                             proposal_message_id=2, user_name="Mira")


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source", [
    "The lantern looks like a peach bell.", "Did you name it Peach Bell?",
    "I didn't call it Peach Bell.", "I named the red lantern Peach Ring.",
    "Let's keep Peach Bell.", "I called the shop to order a Peach Bell.",
])
def test_comparison_question_refusal_or_different_name_cannot_support_credit(source, writer):
    _, decision = propose(source, 'Mira named the red lantern "Peach Bell".', writer)
    assert not decision.accepted


@pytest.mark.parametrize("source", [
    "I named the lantern Peach Bell.", "My sister named the flute Peach Bell.",
    "Yes, let's keep Peach Bell as its name.", "Yes, let's call it Peach Bell.",
])
@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_accept_actual_source_without_inventing_who_named_what(source, writer):
    note, decision = propose(source, 'Mira named the red lantern "Peach Bell".', writer)
    assert decision.accepted and decision.source_message_id == 1
    assert note["content"] == f'Mira said, “{source}”'
    assert decision.metadata["claim_fidelity"]["sources"][0]["quote"] == source


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("words", ["Let's leave it unnamed.", "It does not need a title."])
def test_declining_a_name_does_not_establish_a_motive(writer, words):
    note, decision = propose(words, "Mira decided to leave the lantern unnamed, preferring "
                             "not to name a character they haven't met yet.", writer)
    assert decision.accepted and note["content"] == f'Mira said, “{words}”'


def test_assistant_can_remember_her_own_naming_choice():
    words = "I'm calling it Peach Bell."
    rows = [SimpleNamespace(id=1, session_id="s", role="user", created_at="",
                            content="The lantern looks like a peach."),
            SimpleNamespace(id=2, session_id="s", role="assistant", content=words, created_at="")]
    proposal = {"kind": "self", "content": 'I dubbed the lantern "Peach Bell".',
                "evidence": [{"message_id": 2, "quote": words}]}
    note, decision = admit_source_note(proposal, rows, session_key="s", writer="inline",
                                       proposal_message_id=2, user_name="Mira")
    assert decision.accepted and decision.source_message_id == 2
    assert note["content"] == f'I said, “{words}”'


def test_citation_cannot_borrow_a_different_sentence():
    _, decision = propose("I named the lantern Peach Bell. The pipe rang.",
                          'Mira named the pipe "Peach Bell".', "extractor", quote="The pipe rang.")
    assert not decision.accepted


@pytest.mark.parametrize("ordinary", [
    "Mira called the shop for advice.", "Mira called it quits.",
    "The comet was named after Halley.",
])
def test_non_naming_notes_keep_their_ordinary_admission(ordinary):
    assert not naming_label(ordinary)


def test_pivot_guidance_leaves_actual_questions_available():
    note = ordinary_reply_guidance("The drum sounded like a bee. On another note, the gig is on!")
    assert note == CHANGE_NEWS_GUIDANCE
    assert "leave it unnamed" in ordinary_reply_guidance(
        "Let's keep the piece untitled. Anyway, the show is on!")
    assert "leave it unnamed" not in ordinary_reply_guidance(
        "Let's not leave it unnamed. Anyway, the show is on!")
    assert "new development" not in ordinary_reply_guidance(
        "The drum sounded like a bee. Anyway, what name would you give it?")
