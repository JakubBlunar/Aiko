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


@pytest.mark.parametrize("line", [
    "I don't know yet.", "I'm not sure.", "No idea.", "Sorry, I have no clue!",
])
def test_a_whole_unknown_answer_does_not_inherit_the_guessed_activity(line):
    question = "Which boats will take part?"
    assert premise.unanswered(line, question)
    assert not premise.unanswered(line, "I liked the colors.")
    assert not premise.unanswered(line + " My team just won!", question)
    assert not premise.unanswered(line + " Could you help me?", question)

    assert not premise.unanswered(line, "I already saw it. " + question)


def test_guess_masking_lasts_one_prompt_and_leaves_history_intact(tmp_path):
    from contextlib import closing

    from app.core.infra.chat_database import ChatDatabase
    from app.core.session.prompt_assembler import PromptAssembler

    db = ChatDatabase(tmp_path / "test.db")
    with closing(db._get_conn()):
        key = "fiction:chat"
        db.add_message(key, "user", GIVEN)
        question = "Which boats will take part?"
        mid = db.add_message(key, "assistant", question)
        persona = tmp_path / "persona.txt"
        persona.write_text("You are Aiko.", encoding="utf-8")
        prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction")
        for answer, mask in (("I don't know.", True), ("Yes, two boats.", False),
                             ("No idea, can you check?", False)):
            messages, info = prompt.assemble_with_budget(key, answer, context_window=8192,
                                                         response_budget=192, preview=True)
            assert (premise.UNKNOWN in info.system_prompt) == mask
            assert any(GIVEN in m["content"] for m in messages)
            assert any(question in m["content"] for m in messages)
            if mask:
                class Client:
                    last_usage = SimpleNamespace(done_reason="stop")

                    def chat_stream(self, prompt, **kwargs):
                        assert not any(question in m["content"] for m in prompt)
                        assert any(GIVEN in m["content"] for m in prompt)
                        yield json.dumps({"reply": "Fair enough."})

                out = read_opinion(Client(), messages, info.opinion_guidance,
                                   model="test", options={}, stop_event=Event())
                assert out == "Fair enough."
            assert db.get_message_row(mid).content == question
        assert not premise.acknowledgment({"reply": "Which team?"})
        assert not premise.acknowledgment({"reply": "[[remember:made up]]"})


def test_a_restatement_can_replace_a_guessed_meaning_without_taking_over_other_requests():
    asked = "Which boats will take part?"
    for statement in ("It's a puppet show.", "Actually, it was an art show."):
        assert premise.supplied_detail(statement, asked, GIVEN)
    assert premise.supplied_detail("Yes, she's directing.", "Is she directing?", GIVEN)
    assert premise.supplied_detail("it's a puppet show.", asked, "lee's show is in May.")
    assert not premise.supplied_detail("Yes, she's directing.", asked, "It's a big day.")
    assert not premise.supplied_detail("Yes, she did.", asked, GIVEN)
    for statement in ("A puppet show?", "It's a different festival.", "Yes.",
                      "It's a puppet show. Can you suggest music?",
                      "It's a puppet show. Anyway, my band won."):
        assert not premise.supplied_detail(statement, asked, GIVEN)
    assert not premise.supplied_detail("It's a puppet show.", "Oh!", GIVEN)


def test_a_direct_answer_supplies_its_own_detail_to_the_reader():
    class Client:
        last_usage = SimpleNamespace(done_reason="stop")

        def chat_stream(self, messages, **kwargs):
            assert not any("boats" in m["content"] for m in messages)
            assert "puppet" in messages[-1]["content"]
            yield json.dumps({"reply": "I love puppet shows."})

    turns = [{"role": "system", "content": premise.DETAIL},
             {"role": "user", "content": GIVEN},
             {"role": "assistant", "content": "Which boats will take part?"},
             {"role": "user", "content": "It's a puppet show."}]
    out = read_opinion(Client(), turns, premise.DETAIL, model="test", options={},
                       stop_event=Event())
    assert out == "I love puppet shows."
    assert premise.acknowledgment({"reply": "What kind of puppets?"}, premise.REACT)
    assert not premise.acknowledgment({"reply": "Who? Where?"}, premise.REACT)
    two = {"reply": "A puppet show? I love puppets. How long are you on stage?"}
    assert premise.acknowledgment(two, premise.REACT) == "A puppet show? I love puppets."
    assert not premise.acknowledgment(two)
