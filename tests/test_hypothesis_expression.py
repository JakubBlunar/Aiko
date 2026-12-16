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


def test_two_questions_sharing_a_habit_match_independently_of_order():
    from app.core.concepts.hypothesis_expression import hypothesis_question, pair_position

    simple = "Do you cycle home?"
    purpose = "Do you cycle home to avoid traffic?"
    for pair in ((simple, purpose), (purpose, simple)):
        text = " ".join(pair)
        assert hypothesis_question({"label": "Ren cycles home"}, text) == simple
        assert hypothesis_question({"label": "Ren cycles home to avoid traffic"}, text) == purpose
        assert pair_position(text, simple) == pair.index(simple)
    assert pair_position(simple + " " + simple, simple) is None
    assert not hypothesis_question({"label": "Ren cycles home"}, simple + " " + simple)


@pytest.mark.parametrize("reply", [
    "Yes.", "She said yes to the first.", "Yes to the first, but only on Fridays.",
    "Yes to the first, the first is just a guess.", "No to the second unless I have time.",
])
def test_qualified_or_ambiguous_ordinals_cannot_become_bare_agreement(reply):
    from app.core.concepts.hypothesis_expression import positional_answer

    pair = ["Do you run?", "Do you cycle?"]
    assert not any(positional_answer(reply, pair, q) for q in pair)


def test_address_requires_both_presented_questions_and_no_intervening_turn():
    from types import SimpleNamespace
    from unittest.mock import patch

    from app.core.session import hypothesis_resolve_mixin as resolver

    asks = [dict(asked_text=q, asked_session_id="s", asked_message_id=9,
                 ask_verified=True, pair_position=i)
            for i, q in enumerate(("Do you run?", "Do you cycle?"))]
    row = SimpleNamespace(payload=asks[1])

    def resolve():
        return resolver._addressed_answer(None, asks, row, "Do you cycle?", "Yes to the second.")

    heard = {"question_delivery": "audio_played"}
    with patch.object(resolver, "question_delivery", side_effect=[{}, heard]):
        assert resolve() is None
    with patch.object(resolver, "question_delivery", return_value=heard):
        assert resolve() == ("Yes", "Yes to the second")
        asks[0]["awaiting_holds"] = 1
        assert resolve() is None
        asks[0].pop("awaiting_holds")
        asks[1]["pair_position"] = 0
        assert resolve() is None
