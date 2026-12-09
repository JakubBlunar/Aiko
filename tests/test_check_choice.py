import json
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.conversation.check_choice import (
    CHECK_CHOICE, CHECK_LIMIT_CONTRACT, check_contract, check_options, check_reply,
)
from app.core.conversation.diagnostic_capture import diagnostic_capture
from app.core.conversation.opinion_read import read_opinion
from tests.test_opinion_read import Client

REQUEST = "How can I tell if the slow image preview is caused by the network or local rendering?"
AUDIO = "What single check would tell us if the hiss is due to the call app or my mic?"


@pytest.mark.parametrize("text", [
    "How can I tell whether I prefer the blue poster or the yellow one?",
    "How can I tell if my headache is caused by stress or dehydration?",
    "The browser lags. Should I close it or wait?",
    "Why is my printer slow?",
    "How can I tell if the printer failed?",
    "How can I tell if my slow preview is due to the network or local rendering or cache?",
    "How can I tell if my slow preview is due to the network or a low battery?",
    "How can I tell if the slow image preview is caused by the network or local rendering? "
    "Please write a report.",
])
def test_unrelated_or_open_ended_question_stays_in_chat(text):
    assert not check_options(text)


@pytest.mark.parametrize(("request_text", "key", "yes", "no"), [
    (REQUEST, "offline", "local rendering", "a network delay"),
    (REQUEST, "transfer", "a network delay", "local rendering"),
    (AUDIO, "local", "the microphone input", "the call app"),
    (AUDIO, "swap", "the call app", "the microphone input"),
])
def test_prediction_belongs_to_aiko_and_is_not_an_observation(request_text, key, yes, no):
    option = check_options(request_text)[key]
    contract = check_contract(request_text)
    assert len(CHECK_CHOICE) >= 2 + len(contract)
    client = Client({"check": key}, "stop")
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": request_text}]
    reply = read_opinion(client, messages, CHECK_CHOICE, model="fixture", options={},
                         stop_event=Event())
    assert client.messages[-1]["content"].endswith(contract)
    assert reply == f"{option.question} If yes, {yes} fits better. If no, {no} fits better."
    rows = [SimpleNamespace(role="user", id=7, content=request_text),
            SimpleNamespace(role="assistant", id=8, content=reply)]
    capture = diagnostic_capture(rows, None)
    observation = capture.bind(json.dumps({"operation": "replace", "summary": "Comparison.",
                                          "diagnostic_verdict": no,
                                          "evidence_message_ids": [7, 8]}))
    notes = json.loads(observation)["working_set"]
    assert notes["question"]["evidence_message_ids"] == [7]
    assert notes["next_check"] == {"text": option.question, "evidence_message_ids": [8]}
    assert [h["text"].lower() for h in notes["hypotheses"]] == [yes, no]
    assert notes["causal_check"]["expects_yes"] == 0
    assert not notes["causal_check"]["result_applies"] and "check_result" not in notes


@pytest.mark.parametrize("change", [
    {"check": "local"}, {"check": "unknown"}, {"check": []}, {"check": None},
    {"reply": "[[remember:it worked]]"}, {"reply": "Would you try another test?"},
])
def test_invalid_proposal_cannot_become_a_check(change):
    assert not check_reply(change, REQUEST)


def test_no_further_test_requested():
    limit = REQUEST[:-1] + " without further testing?"
    assert not check_reply({"check": "offline"}, limit)
    explanation = "Either could explain the delay."
    client = Client({"reply": explanation}, "stop")
    messages = [{"role": "system", "content": CHECK_CHOICE},
                {"role": "user", "content": limit}]
    assert read_opinion(client, messages, CHECK_CHOICE, model="fixture", options={},
                        stop_event=Event()) == explanation
    assert client.messages[-1]["content"].endswith(CHECK_LIMIT_CONTRACT)


@pytest.mark.parametrize("change", ["different goal", "edited reply", "no test"])
def test_observer_only_binds_an_exact_offered_comparison(change):
    question = AUDIO if change == "different goal" else REQUEST
    if change == "no test":
        question = REQUEST[:-1] + ", no more tests?"
    reply = check_options(REQUEST)["offline"].reply()
    if change == "edited reply":
        reply = reply.replace("local rendering", "another cause")
    rows = [SimpleNamespace(role="user", id=7, content=question),
            SimpleNamespace(role="assistant", id=8, content=reply)]
    assert diagnostic_capture(rows, None) is None


@pytest.mark.parametrize(("text", "available", "excluded"), [
    (REQUEST[:-1] + ", without opening the image?", "transfer", "offline"),
    (AUDIO[:-1] + " without recording?", "swap", "local"),
    (AUDIO[:-1] + ", with no spare?", "local", "swap"),
])
def test_withheld_method_is_absent_and_cannot_be_chosen(text, available, excluded):
    assert set(check_options(text)) == {available}
    assert not check_reply({"check": excluded}, text)
    assert check_reply({"check": available}, text)
