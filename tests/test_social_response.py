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
        assert social_response.guidance(text) == social_response.GUIDE
    for text in ("", "The radio went quiet.", "My radio went quiet.", "Did she say anything?",
                 "I need to vent. Can you help me choose?",
                 "He went quiet. Anyway, my band won.",
                 "She said “I need to vent.”", "I feel happy.",
                 "She went quiet. Please suggest a reply."):
        assert not social_response.guidance(text)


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


def test_time_or_effort_can_be_part_of_the_news_without_swallowing_other_requests():
    for detail in ("It took me two days.", "It only took her ten minutes.",
                   "I worked hard on it!", "It came easily to Jo."):
        assert social_response.guidance("The job is done. " + detail) == social_response.WORK_GUIDE
    for text in ("It took me years.", "I finished it.", "I miss her. It was hard.",
                 "The job is done. It took me weeks. Can you check it?",
                 "The job is done. It took two hours longer than planned."):
        assert not social_response.guidance(text)


def test_praise_keeps_the_worker_and_the_amount_of_work_separate():
    plain = "What a lovely result!"
    for praise, owner, other in (
            ("You worked so hard!", "I", "He"),
            ("Her hard work paid off!", "She", "I"),
            ("They worked hard!", "They", "She"),
            ("Cam's hard work paid off!", "Cam", "Ren")):
        pair = {"reply": praise, "alternative": plain}
        assert news_line(pair, [], f"{owner} worked hard.") == praise
        for report in (f"{other} worked hard.", f"{owner} spent three weeks on it.",
                       f"{owner} never worked hard.", f"Maybe {owner} worked hard.",
                       f"{owner} tried and {other} worked hard."):
            assert news_line(pair, [], report) == plain


def test_a_duration_and_an_outcome_are_neither_skill_nor_struggle():
    plain = "I'm glad you shared that!"
    for praise in ("Luca really worked for it.", "It takes real practice.",
                   "Three weekends of hard work paid off!", "You're so skilled.",
                   "She put in serious work!", "You must have been well-prepared.",
                   "He really earned it.", "I can see the dedication."):
        pair = {"reply": praise, "alternative": plain}
        for report in ("I finished it. It took me three weekends.",
                       "Luca got in.", "I don't know how long she practiced."):
            assert news_line(pair, [], report) == plain
    echo = "Three weekends!"
    assert news_line({"reply": echo, "alternative": plain}, [],
                     "I finished it. It took me three weekends.") == echo


def test_praising_reported_work_does_not_depend_on_the_private_summary():
    class Client:
        last_usage = SimpleNamespace(done_reason="stop")

        def chat_stream(self, messages, **kwargs):
            yield json.dumps({"quote": "I worked hard on it.",
                              "reply": "That's incredible! Your hard work really paid off.",
                              "alternative": "I'm happy for you."})

    for detail, praise in (("I worked hard on it.", True), ("It took me two days.", False)):
        turns = [{"role": "system", "content": social_response.WORK_GUIDE},
                 {"role": "user", "content": "My design was accepted. " + detail}]
        out = read_opinion(Client(), turns, social_response.WORK_GUIDE, model="test",
                           options={}, stop_event=Event())
        assert out and ("hard work" in out) == praise


def test_time_is_available_beside_the_event_and_does_not_replace_it():
    account = "I submitted my film. That took me three weekends!"
    assert social_response.work_reading(account) == social_response.DURATION
    assert social_response.duration_account(account) == (
        "Event: I submitted my film.\nElapsed time only: That took me three weekends!")
    unrelated = "She spent two hours on it. It came easily to her."
    assert social_response.duration_account(unrelated) == unrelated
    assert social_response.work_reading(unrelated) == social_response.WORK
    assert not social_response.work_reading("She made it herself.")


def test_plain_completion_leaves_its_meaning_open():
    for text in ("I finished my scarf.", "I've completed the assignment!",
                 "I just handed in our project."):
        assert social_response.guidance(text) == social_response.WORK_GUIDE
        assert social_response.work_reading(text) == social_response.DONE
    for text in ("I haven't finished my scarf.", "I finished it and I'm exhausted.",
                 "I finished my report. Have you read it?", "I finished with him.",
                 "I finished the mural and I'm relieved."):
        assert not social_response.guidance(text)
