"""Invitation, evidence and delivery tests for checking an open question."""
from threading import Event
from types import SimpleNamespace
import json

import pytest

from app.core.conversation import curiosity_premise as premise
from app.core.conversation.opinion_read import read_opinion


BLOCK = "Quiet curiosity:\n- Gia's show\n  Possible direction: Where is Gia's show?"
REQUEST = "Anything else you're curious about for Gia's show?"
GIVEN = "Gia's show is on Sunday."


def test_only_a_matching_invitation_can_take_the_reading():
    for text in (REQUEST, "What were you wondering about Gia's show?",
                 "What do you want to know about Gia's show?"):
        assert premise.invited(text, BLOCK)
        assert not premise.invited(text, "")
    for text in ("Is Gia's show on Sunday?", "What do you want to know about Ren's show?",
                 "I'm curious about Gia's show.", "Anyway, " + REQUEST, REQUEST + " Wait!",
                 "What do you want to know about Gia's show and my trip?"):
        assert not premise.invited(text, BLOCK)
    assert not premise.invited(REQUEST, BLOCK.replace("Possible direction:", "Connection:"))


def test_a_question_can_get_simpler_or_stay_private():
    data = dict(known=GIVEN, question="What kind of costumes did she choose?",
                simpler="What kind of show is it?", reaction="I'm curious too.")
    assert premise.invited_reply(data, [GIVEN]) == data["simpler"]
    assert premise.invited_reply(data, [GIVEN + " She chose the costumes."]) == data["question"]
    assert premise.invited_reply(dict(data, question=None), [GIVEN]) == data["reaction"]
    options = dict(data, question="A play or concert?")
    assert premise.invited_reply(options, [GIVEN]) == data["simpler"]
    for leading in ("What do you want to know about the show?", "Is it at 13:15?",
                    "What makes her nervous about the show?"):
        assert premise.invited_reply(dict(data, question=leading), [GIVEN]) == data["simpler"]
    assert premise.invited_reply(dict(data, question="Is it at 13:15?"),
                                 [GIVEN + " The doors open at 13:15."]) == "Is it at 13:15?"
    assert premise.invited_reply(data, ["A different morning."]) == data["reaction"]
    assert not premise.invited_reply(dict(data, reaction="[[remember:fake]]"), [])
    assert not premise.invited_reply({}, [GIVEN])
    for copied in ("Ask for the missing fact in Possible direction?", "Your question to them?"):
        assert premise.invited_reply(dict(data, question=copied), [GIVEN]) == data["simpler"]
    noon = "Gia's show starts at noon."
    again = dict(data, known=noon, question="What time does it start?", simpler=None)
    assert premise.invited_reply(again, [noon]) == data["reaction"]
    ends = dict(again, question="When does it end?")
    assert premise.invited_reply(ends, [noon]) == ends["question"]
    assert premise.invited_reply(dict(again, known=GIVEN), [GIVEN]) == again["question"]


@pytest.mark.parametrize("finish", ["stop", "length"])
def test_aikos_own_question_is_not_an_account(finish):
    class Client:
        last_usage = SimpleNamespace(done_reason=finish)

        def chat_stream(self, messages, **kwargs):
            assert not any("costumes" in m["content"] for m in messages)
            assert kwargs["surface"] == "opinion_read" and kwargs["format_json"]
            yield json.dumps(dict(known=GIVEN, question="Which costumes did she choose?",
                                  simpler="Where is the show?", reaction="I like that."))

    turns = [{"role": "system", "content": BLOCK + "\n" + premise.INVITED},
             {"role": "user", "content": GIVEN},
             {"role": "assistant", "content": "Did she choose the costumes?"},
             {"role": "user", "content": REQUEST}]
    out = read_opinion(Client(), turns, premise.INVITED, model="test", options={},
                       stop_event=Event())
    assert out == ("Where is the show?" if finish == "stop" else "")
