import json
from threading import Event

import pytest

from app.core.conversation.clarification_reply import ordinary_reply_guidance
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.shared_item import RECALLED_CREDIT, recalled_credit_reply
from tests.test_opinion_read import Client


ASK = "What did I say the brass plaque looked like, and did I mention who designed it?"
DETAIL = "The brass plaque looks like a sail."


@pytest.mark.parametrize(("question", "expected"), [
    (ASK, True),
    ("What pattern was on that scarf? Do you remember who knitted it?", True),
    ("Do you remember who wrote Hamlet?", False),
    ("Please translate ‘Do you remember who made it?’", False),
    ("What did I say the brass plaque looked like?", False),
])
def test_credit_guidance_is_for_questions_about_a_remembered_item(question, expected):
    assert (ordinary_reply_guidance(question) == RECALLED_CREDIT) is expected


@pytest.mark.parametrize(("sentence", "credit"), [
    ("I displayed it.", False),
    ("I hung the plaque by the doorway.", False),
    ("I designed the brass frame for the plaque.", False),
    ("I designed a copy of the plaque.", False),
    ("I carved the plaque myself.", False),  # The question is about designing.
    ("I designed the plaque myself.", True),
    ("Noor designed the plaque.", True),
    ("I designed it myself.", True),
])
def test_selected_source_must_credit_the_requested_act_and_object(sentence, credit):
    result = {"description": DETAIL, "credit": sentence}
    reply = recalled_credit_reply(result, [DETAIL + " " + sentence], ASK)
    assert "looks like a sail" in reply
    assert ("don’t remember" not in reply) is credit
    if credit:
        assert ("Noor designed" if sentence.startswith("Noor") else "You designed") in reply


def test_imperfect_quote_can_still_recover_the_description():
    account = "The plaque has two boats. I hung it in the hallway."
    reply = recalled_credit_reply({"description": "Two boats", "credit": None}, [account],
                                  "What was on that hallway plaque? Who designed it?")
    assert "two boats" in reply and "don’t remember" in reply


@pytest.mark.parametrize("tool", ["recall", "conversation_history"])
def test_normal_reader_accepts_fresh_firsthand_tool_results(tool):
    original = DETAIL + " Noor designed the plaque."
    page = ({"hits": [{"source": "memory", "source_state": "receipts_present",
                       "original_report": {"speaker_role": "user", "quote": original}}]}
            if tool == "recall" else {"messages": [{"role": "user", "text": original}]})
    messages = [{"role": "system", "content": RECALLED_CREDIT}, {"role": "user", "content": ASK},
                {"role": "tool", "name": tool, "content": json.dumps(page)}]
    client = Client({"description": DETAIL, "credit": "Noor designed the plaque."}, "stop")
    def read():
        return read_opinion(client, messages, RECALLED_CREDIT, model="fake", options={},
                            stop_event=Event())
    assert "Noor designed" in read()
    messages.append({"role": "tool", "name": "set_reminder", "content": "{}"})
    assert read() == ""


def test_current_question_and_an_assistants_guess_cannot_create_a_maker():
    messages = [{"role": "system", "content": RECALLED_CREDIT},
                {"role": "user", "content": DETAIL},
                {"role": "assistant", "content": "Noor designed the plaque."},
                {"role": "user", "content": ASK}]
    client = Client({"description": DETAIL, "credit": "Noor designed the plaque."}, "stop")
    reply = read_opinion(client, messages, RECALLED_CREDIT, model="fake", options={},
                         stop_event=Event())
    assert "looks like a sail" in reply and "Noor" not in reply and "don’t remember" in reply
