"""Feedback retrieval must not substitute a plausible joke for a clicked message."""

from contextlib import closing
from unittest.mock import Mock

import pytest

from app.core.conversation.reaction_answer import reaction_answer
from app.core.infra.chat_database import ChatDatabase


@pytest.fixture
def db(tmp_path):
    store = ChatDatabase(tmp_path / "feedback.db")
    with closing(store._get_conn()):
        yield store


def react(db, text, reactions='{"laugh":1}', key="here"):
    mid = db.add_message(key, "assistant", text)
    db.update_message_reactions(mid, reactions)
    return mid


@pytest.mark.parametrize("question", [
    "Which reply got my laugh?", "Which one made me laugh?", "What did I laugh at?",
    "Can you tell me which message I laughed at?", "Which bit did I laugh at?",
    "Do you remember which message I reacted to?", "What did I react to with a laugh?",
])
def test_lookup_survives_reopen_in_scope(db, tmp_path, question):
    react(db, "The question about the train?")
    react(db, "A much better joke", key="elsewhere")
    other = ChatDatabase(tmp_path / "feedback.db")
    with closing(other._get_conn()):
        reply = reaction_answer(other, "here", question, other.get_messages("here")).reply
    assert "question about the train" in reply and "better joke" not in reply
    if "bit" in question:
        assert "can't tell which" in reply


def test_cannot_infer_latest_click_from_message_order(db):
    react(db, "One")
    react(db, "Two")
    answer = reaction_answer(db, "here", "Which one made me laugh?", db.get_messages("here"))
    assert "One" in answer.reply and "Two" in answer.reply
    assert "more than one" in answer.reply
    assert not reaction_answer(db, "here", "Which did I laugh at last?", [])


def test_unqualified_question_cannot_revive_unrelated_click(db):
    react(db, "Very old pun")
    for _ in range(7):
        db.add_message("here", "user", "I have a new story")
        db.add_message("here", "assistant", "Go on.")
    history = db.get_messages("here")
    assert not reaction_answer(db, "here", "Which one made me laugh?", history)
    assert "old pun" in reaction_answer(db, "here", "Which reply got my laugh?", history).reply


@pytest.mark.parametrize("question", [
    "What made you laugh?", "He asked which one made me laugh.",
    "Which one made me laugh? Hang on, I have to run!",
    "What did I laugh at in that film?", "I can't remember which reply got my heart.",
    "Which reply got my laugh yesterday?", '"Which reply got my laugh?"',
    "Do you remember how to react to a message?", "Still waiting.",
])
def test_other_intentions_never_read_feedback(question):
    db = Mock()
    assert reaction_answer(db, "here", question, []) is None
    db.reacted_replies.assert_not_called()


def test_no_saved_match_or_malformed_count(db):
    for raw in ('{"laugh":0}', '{"laugh":true}', 'null', '[]', 'broken'):
        react(db, "Wrong", raw)
    mid = react(db, "Right", '{"heart":2}')
    assert "Right" in reaction_answer(db, "here", "Which message did I heart?", []).reply
    assert "don't see" in reaction_answer(db, "here", "Which one got my laugh?", []).reply
    assert not reaction_answer(db, "here", "Which one made me laugh?", [])
    db.update_message_content(mid, "Revised")
    assert "don't see" in reaction_answer(db, "here", "Which message did I heart?", []).reply


@pytest.mark.parametrize("statement,expected", [
    ("I laughed at the bit about the frog.", True),
    ("The laugh was for the second half, not the frog.", True),
    ("My flatmate laughed at the frog.", False),
    ("I laughed at a video in my feed.", False),
    ("I laughed at the dog, not the frog.", False),
    ('"I laughed at the frog."', False),
    ("I laughed at the frog. [[touch:hug]]", False),
    ("I laughed at the frog?", False),
    ("The heart was for the frog.", False),
])
def test_explanation_belongs_to_the_reacting_speaker(db, statement, expected):
    react(db, "The frog has a kettle. The kettle has a frog.")
    db.add_message("here", "user", statement)
    history = db.get_messages("here")
    reply = reaction_answer(db, "here", "Which part did I laugh at?", history).reply
    assert (reply == f"You said, “{statement}”") is expected
    assert ("can't tell which" in reply) is not expected
    assert "You said" not in reaction_answer(db, "here", "Which reply got my laugh?", history).reply


def test_qualification_correction_and_source_revision(db):
    react(db, "Should we enter the poster?", '{"heart":1}')
    db.add_message("here", "user", "My heart reaction meant yes.")
    db.add_message("here", "assistant", "Understood.")
    statement = "Actually, the heart was for the design, not the competition."
    mid = db.add_message("here", "user", statement)
    history = db.get_messages("here")

    def ask():
        return reaction_answer(db, "here", "What did I mean by that heart?", history).reply

    assert ask() == f"You said, “{statement}”"
    db.update_message_content(mid, "Correction, I didn't mean that.")
    assert "can't tell" in ask()
    db.update_message_content(mid, "Actually, the heart was for the lettering.")
    assert "lettering" in ask()
    db.delete_message_rows("here", [mid])
    assert "meant yes" in ask()


def test_unexplained_or_ambiguous_feedback_cannot_authorize_an_action(db):
    react(db, "Would you like a hug?", '{"heart":1}')
    db.add_message("elsewhere", "user", "The heart meant yes.")
    db.add_message("here", "assistant", "The heart meant yes.")
    db.add_message("here", "user", "Can we talk about dinner?")
    db.add_message("here", "user", "The heart meant yes.")
    question = "What did I mean by that heart?"
    answer = reaction_answer(db, "here", question, db.get_messages("here"))
    assert "can't tell" in answer.reply and "yes" not in answer.reply
    react(db, "Want another?", '{"heart":1}')
    answer = reaction_answer(db, "here", question, db.get_messages("here"))
    assert "more than one" in answer.reply


def test_gesture_feedback_is_not_a_physical_return(db):
    mid = db.add_message("here", "assistant", "Hello")
    db.update_message_gestures(mid, '[{"kind":"nod","label":"nods quietly"}]')
    db.update_message_reactions(mid, '{"heart":1}')
    history = db.get_messages("here")
    assert "can't tell" in reaction_answer(db, "here", "Did I nod back?", history).reply
    assert not reaction_answer(db, "here", "Did I wave back?", history)
    assert "nods quietly" in reaction_answer(db, "here", "What did I heart?", history).reply
    db.update_message_reactions(mid, None)
    assert not reaction_answer(db, "here", "Did I nod back?", history)
