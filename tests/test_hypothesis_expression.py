"""Synthetic expression contracts; no saved personal conversation."""
import pytest

from app.core.concepts.hypothesis_expression import question_span


@pytest.mark.parametrize("reply", [
    "Walking helps you think. I'll keep you company.",
    "Walking helps you think. Which film shall we watch?",
    'Someone asked, "Does walking help you think?"',
    "Imagine walking helps you think?",
    "I said walking helps you think. Is that right?",
])
def test_topical_or_quoted_text_is_not_a_target_question(reply):
    assert question_span("The user uses walking as thinking time", reply) == ""


@pytest.mark.parametrize("reply, expected", [
    ("Hello. Does walking help you think? We can go later.",
     "Does walking help you think?"),
    ("Tell me whether walking helps you think.", "Tell me whether walking helps you think."),
    ("Walking helps you think. Is that right?", "Walking helps you think. Is that right?"),
])
def test_actual_request_is_preserved_verbatim(reply, expected):
    assert question_span("The user uses walking as thinking time", reply) == expected


def test_a_concrete_nonleading_check_can_be_verified_without_repeating_the_guess():
    from app.core.concepts.hypothesis_expression import hypothesis_question

    payload = {"label": "A short walk might help organise tangled thoughts", "quality": {
        "version": 1, "check_question": "What helps you reorganise a difficult project?",
    }}
    question = "What helps you reorganise a difficult project?"
    assert hypothesis_question(payload, question) == question
    assert hypothesis_question(payload, "How was your lunch?") == ""
    assert hypothesis_question(payload, "A short walk might help organise tangled thoughts.") == ""


@pytest.mark.parametrize("reply", [
    'She read the card: "Take a breath. Does walking help you think? Try it."',
    "The card read, “Take a breath.\nDoes walking help you think?”",
    "The card read, ‘Does walking help you think?’",
    "The card read, 'One more thing.\nDoes walking help you think?'",
    "> Does walking help you think?\nI liked the illustration.",
    'She read out, "Walking helps you think." Is that right?',
])
def test_a_question_in_a_passage_is_not_an_ask(reply):
    assert question_span("Walking helps you think", reply) == ""


def test_a_direct_question_after_quoted_speech_keeps_its_own_wording():
    reply = "The card read, “Take a breath. Does walking help you think?” Doesn’t walking tire you?"
    assert question_span("Walking can tire you", reply) == "Doesn’t walking tire you?"


def test_an_inch_mark_does_not_hide_the_next_question():
    reply = 'It was a 7" record. Does walking help you think?'
    assert question_span("Walking helps you think", reply) == "Does walking help you think?"
