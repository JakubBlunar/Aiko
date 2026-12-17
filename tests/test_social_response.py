"""The people in a story can feel differently, or say nothing about it."""
import json
from threading import Event
from types import SimpleNamespace

from app.core.conversation import social_response
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.result_news import news_line


def test_a_short_account_can_invite_listening_without_assuming_distress():
    for text in ("I need to vent. They changed my hours.",
                 "She barely said anything after lunch.",
                 "I'm happy for Jan. Jan is nervous.",
                 "My brother left without saying a word."):
        assert social_response.personal_account(text)
    for text in ("", "The radio went quiet.", "My radio went quiet.", "Did she say anything?",
                 "I need to vent. Can you help me choose?",
                 "He went quiet. Anyway, my band won.",
                 "She said “I need to vent.”", "I feel happy.",
                 "She went quiet. Please suggest a reply."):
        assert not social_response.personal_account(text)


def test_line_preference_keeps_the_feeling_with_its_source():
    pair = {"reply": "She's nervous about it.", "alternative": "I'm here."}
    for report in ("I'm nervous.", "He's nervous.", "She was quiet.", "She's worried.",
                   "Maybe she's nervous.", "Is she nervous?", "I doubt she's nervous.",
                   "She must be nervous."):
        assert news_line(pair, [], report) == pair["alternative"]
    assert news_line(pair, [], "She said she was nervous.") == pair["reply"]
    pair["reply"] = "You're sad about it."
    assert news_line(pair, [], "I'm sad.") == pair["reply"]
    assert news_line(pair, [], "He's sad.") == pair["alternative"]
    for own in ("I'm happy for you.", "I love hearing that.", "I'm proud of you."):
        assert news_line(dict(pair, reply=own), [], "I got in.") == own


def test_listening_and_reflecting_keep_separate_people_separate():
    assert social_response.reading("She said very little.") == social_response.LISTEN
    story = "I'm excited. Kai is worried."
    assert social_response.reading(story) == social_response.READ
    pair = {"reply": "You're worried.", "alternative": "You're excited. Kai's worried."}
    assert news_line(pair, [], story) == pair["alternative"]
    assert news_line(pair, [], "I'm worried. Kai is excited.") == pair["reply"]


def test_private_interpretation_cannot_supply_a_reaction():
    class Client:
        last_usage = SimpleNamespace(done_reason="stop")

        def chat_stream(self, messages, **kwargs):
            assert social_response.LISTEN in messages[-1]["content"]
            yield json.dumps({"quote": "She's upset.", "reply": "She's upset.",
                              "alternative": "I'm listening."})

    turns = [{"role": "system", "content": social_response.GUIDE},
             {"role": "user", "content": "She went quiet."}]
    out = read_opinion(Client(), turns, social_response.GUIDE, model="test", options={},
                       stop_event=Event())
    assert out == "I'm listening."
