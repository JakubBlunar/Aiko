import json
from contextlib import closing
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.conversation.clarification_reply import IMPRESSION_GUIDANCE, REVISION_GUIDANCE
from app.core.conversation.conversation_link import CONNECTION_GUIDANCE
from app.core.conversation.shared_item import ITEM_OWNERSHIP, ownership_reply
from app.core.conversation.opinion_read import read_opinion
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage


class Client:
    def __init__(self, data, finish):
        self.last_usage = SimpleNamespace(done_reason=finish)
        self.data = data
        self.messages = []

    def chat_stream(self, messages, **kwargs):
        self.messages = messages
        yield json.dumps(self.data)


@pytest.mark.parametrize(("draft", "expected"), [
    ({"reaction": "sympathy", "reply": "Oh no, that's rough!"}, "Oh no, that's rough!"),
    ({"reaction": "hope", "reply": "That's a bummer!"}, "I hope Monday still works out for Tao."),
    ({"reaction": "ask"}, "Has Tao said anything about Monday since then?"),
    ({"reaction": "wait"}, "I'd leave Monday open for now."),
    ({"reaction": "sympathy", "reply": "Oh no! Tao can't make it."}, "Oh, what a pain."),
    ({"reaction": "relief", "reply": "It's settled! Tao can go."}, "That's one less snag."),
    ({"reaction": ["ask"], "reply": 5}, "I hope Monday still works out for Tao."),
    (None, "I hope Monday still works out for Tao."),
])
def test_plan_reaction_can_express_a_feeling_but_not_settle_attendance(draft, expected):
    from app.core.conversation.group_options import UPDATE_GUIDE
    from scripts.everyday_reasoning_replay import CANCELLED, ROSTER, TRAIN

    news = "His train is running again." if draft and draft["reaction"] == "relief" else CANCELLED
    history = [{"role": "system", "content": UPDATE_GUIDE},
               {"role": "user", "content": ROSTER}, {"role": "user", "content": TRAIN},
               {"role": "assistant", "content": "He could get a lift."},
               {"role": "user", "content": news}]
    client = Client(draft, "stop")
    reply = read_opinion(client, history, UPDATE_GUIDE, model="fake", options={},
                         stop_event=Event())
    assert expected in reply and "lift" not in reply
    assert len(client.messages) == 2 and news in client.messages[-1]["content"]
    assert "Tao" not in client.messages[-1]["content"]


def test_separate_news_does_not_inherit_the_earlier_schedule():
    from app.core.conversation.group_options import SEPARATE_NEWS
    from scripts.everyday_reasoning_replay import TRAIN

    history = [{"role": "system", "content": SEPARATE_NEWS},
               {"role": "user", "content": TRAIN},
               {"role": "user", "content": "The concert was cancelled."}]
    client = Client({"reply": "Monday is off."}, "stop")
    reply = read_opinion(client, history, SEPARATE_NEWS, model="fake", options={},
                         stop_event=Event())
    assert reply and "Monday" not in reply
    assert len(client.messages) == 2 and "concert" in client.messages[-1]["content"]


@pytest.mark.parametrize(("statement", "quote"), [
    ("I saw a lamp.", "I saw a lamp."),
    ("I spotted a lamp at my local shop.", "I spotted a lamp at my local shop."),
    ("I tried on a coat.", "I bought a coat."),
    ("What if I bought it?", "I bought it"),
    ("Maybe it's mine.", "it's mine"),
    ("It isn't mine.", "mine"),
    ("She asked, 'Is it mine?'", "Is it mine"),
])
def test_sightings_and_partial_quotes_do_not_establish_ownership(statement, quote):
    result = {"quote": quote, "reply": "Yes, it's yours."}
    assert ownership_reply(result, [statement, "Is it mine?"]) == (
        "I can't tell who owns it from that.")


@pytest.mark.parametrize(("statement", "proposed", "expected"), [
    ("I borrowed a bag from Sol.", "It belongs to Sol.", "I only know you borrowed it."),
    ("I rented a canoe.", "It's yours.", "I only know you rented it."),
    ("I bought the canoe for myself.", "It's yours.", "It's yours."),
    ("It belongs to Jo.", "Jo owns it.", "Jo owns it."),
    ("It’s mine now.", "It's yours.", "It's yours."),
    ("It belongs to Jo.", "[[remember:Jo owns it]]", "I can't tell who owns it from that."),
])
def test_ownership_reader_preserves_the_scope_of_the_report(statement, proposed, expected):
    messages = [{"role": "system", "content": ITEM_OWNERSHIP},
                {"role": "user", "content": statement},
                {"role": "assistant", "content": "I thought you owned it."},
                {"role": "user", "content": "Is it mine?"}]
    client = Client({"quote": statement, "reply": proposed}, "stop")
    assert read_opinion(client, messages, ITEM_OWNERSHIP, model="fixture",
                        options={}, stop_event=Event()) == expected


@pytest.mark.parametrize("purchase", [False, True])
def test_literal_accounts_for_a_recalled_image_require_independent_support(purchase):
    from app.core.conversation.temporary_comparison import comparison_ownership

    image = "In this analogy, the tent is my thesis."
    literal = "I bought a red tent."
    context = ("Snippets you remembered from past chats:\n"
               f'- Sam said in a temporary comparison: "{image}" (figurative only)\n')
    if purchase:
        context += f'- Sam said: "{literal}"\n'
    assert not comparison_ownership("Did I say I own a thesis?", context)
    assert not comparison_ownership("What does the tent represent?", context)
    messages = [{"role": "system", "content": context + ITEM_OWNERSHIP},
                {"role": "user", "content": image},
                {"role": "assistant", "content": "You own a tent."},
                {"role": "user", "content": "Did I say I own a tent?"}]
    client = Client({"quote": literal if purchase else "the tent is my thesis",
                     "reply": "It's yours."}, "stop")
    result = read_opinion(client, messages, ITEM_OWNERSHIP, model="fixture",
                          options={}, stop_event=Event())
    assert result == ("It's yours." if purchase else "I can't tell who owns it from that.")


@pytest.mark.parametrize(("system", "role", "accepted"), [
    ("", "user", True),
    ("", "assistant", False),
    ("From your notes:", None, False),
    ("Learned world knowledge (not personal user testimony):", None, False),
    ("Snippets you remembered from past chats:", None, False),
    ("What you know about Robin (long-term memory):", None, True),
])
def test_invited_connection_requires_prior_personal_evidence(system, role, accepted):
    detail = "My aunt taught a parrot to whistle."
    link = "It reminds me of your aunt's parrot."
    head = f"{system}\n- {detail}\n" if system else ""
    messages = [{"role": "system", "content": head + CONNECTION_GUIDANCE}]
    if role:
        messages.append({"role": role, "content": detail})
    messages.append({"role": "user", "content": detail + " Does it relate to what I said?"})
    client = Client({"quote": detail, "link": link, "answer": "We talked about this."}, "stop")
    reply = read_opinion(client, messages, CONNECTION_GUIDANCE, model="fixture",
                         options={}, stop_event=Event())
    assert reply == (link if accepted else "Nothing specific comes to mind.")


@pytest.mark.parametrize(("speaker", "age", "query", "accepted"), [
    ("Robin", "[4 days ago] ", "anything I told you", True),
    ("You", "[4 days ago] ", "anything I told you", False),
    ("Robin Lee", "", "something I've mentioned", True),
    ("You", "", "what I said", False),
    ("You", "", "anything we discussed", True),
])
def test_recalled_chat_preserves_the_requested_speaker(speaker, age, query, accepted):
    detail = "A jar could hold the sea glass."
    link = "That reminds me of the idea of a jar for the sea glass."
    head = (f'Snippets you remembered from past chats:\n- {age}{speaker} said: "{detail}"\n'
            + CONNECTION_GUIDANCE)
    messages = [{"role": "system", "content": head},
                {"role": "user", "content": f"Does this relate to {query}?"}]
    client = Client({"quote": detail, "link": link}, "stop")
    reply = read_opinion(client, messages, CONNECTION_GUIDANCE, model="fixture",
                         options={}, stop_event=Event())
    assert reply == (link if accepted else "Nothing specific comes to mind.")


def test_unsupported_link_cannot_use_latest_question_or_spill_into_factual_answer():
    request = "What is a loom? Does it remind you of anything I told you?"
    messages = [{"role": "system", "content": CONNECTION_GUIDANCE},
                {"role": "user", "content": request}]
    client = Client({"quote": request, "link": "You bought a loom.",
                     "answer": "It weaves fabric. You mentioned your loom."}, "stop")
    reply = read_opinion(client, messages, CONNECTION_GUIDANCE, model="fixture",
                         options={}, stop_event=Event())
    assert reply == "It weaves fabric. Nothing specific comes to mind."


@pytest.mark.parametrize(("data", "expected"), [
    ({"reply": 0}, "0"), ({"reply": "4.5 kg"}, "4.5 kg"),
    ({"reply": '=IF(A1>0,"yes","no")'}, '=IF(A1>0,"yes","no")'),
    ({"need": "reference"}, "Which one do you mean?"),
    ({"reply": "[[remember:25]]"}, ""), ({"reply": False}, ""),
])
def test_answer_only_preserves_the_value_without_control_markup(data, expected):
    from app.core.conversation.clarification_reply import ANSWER_ONLY_CONTRACT, ANSWER_ONLY_GUIDANCE

    messages = [{"role": "system", "content": ANSWER_ONLY_GUIDANCE},
                {"role": "user", "content": "What is it? Just the answer."}]
    client = Client(data, "stop")
    assert read_opinion(client, messages, ANSWER_ONLY_GUIDANCE, model="fixture",
                        options={}, stop_event=Event()) == expected
    assert client.messages[-1]["content"].endswith(ANSWER_ONLY_CONTRACT)


@pytest.mark.parametrize(("data", "expected"), [
    ({"need": "goal"}, "What would you like to achieve?"),
    ({"reply": "Sort by surname."}, "Sort by surname."),
    ({"reply": "[[remember:Sort by surname.]]"}, ""),
    ({"need": "unknown"}, ""),
])
def test_help_with_subject_can_use_an_earlier_task_or_ask_once(data, expected):
    from app.core.conversation.clarification_reply import (
        HELP_GOAL_CONTRACT, HELP_GOAL_GUIDANCE, ordinary_reply_guidance,
    )
    latest = "Could you help me with my address book?"
    prior = "I'd like to arrange people by family name."
    assert ordinary_reply_guidance(latest, prior) == HELP_GOAL_GUIDANCE
    assert ordinary_reply_guidance("I need help with my address book.") == HELP_GOAL_GUIDANCE
    for text in ("She said 'I need help with my address book.'",
                 "I need help with my address book. Can you export it?",
                 "I could use a hand with this, but just listen for now."):
        assert ordinary_reply_guidance(text) != HELP_GOAL_GUIDANCE
    messages = [{"role": "system", "content": HELP_GOAL_GUIDANCE},
                {"role": "user", "content": prior},
                {"role": "user", "content": latest}]
    client = Client(data, "stop")
    assert read_opinion(client, messages, HELP_GOAL_GUIDANCE, model="fixture",
                        options={}, stop_event=Event()) == expected
    assert client.messages[1] == messages[1]
    assert client.messages[-1]["content"].endswith(HELP_GOAL_CONTRACT)


@pytest.mark.parametrize(("data", "expected"), [
    ({"reply": "Use a ribbon."}, "Use a ribbon."),
    ({"need": "detail"}, "Could you tell me a little more?"),
    ({"reply": "[[remember:I used a ribbon.]]"}, ""),
    ({"need": "goal"}, ""),
])
def test_one_pick_keeps_constraints_and_can_decline_to_guess(data, expected):
    from app.core.conversation.clarification_reply import (
        SINGLE_PICK_CONTRACT, SINGLE_PICK_GUIDANCE, ordinary_reply_guidance,
    )
    latest = "Could you suggest one substitute for a bookmark?"
    prior = "I have a ribbon and a paperclip. No metal, please."
    assert ordinary_reply_guidance(latest, prior) == SINGLE_PICK_GUIDANCE
    for text in ("Offer a single alternative to a vase.",
                 "Give me one quiet title for my story.",
                 "Please recommend just one idea for the picnic."):
        assert ordinary_reply_guidance(text) == SINGLE_PICK_GUIDANCE
    for text in ("Suggest two ideas for my party.", "Can you give me one more day?",
                 "Give me one name for my shop and then explain the other options.",
                 "They said 'Give me one name for my shop.'",
                 "Which one should I choose?", "Give me one alternative to that. Compare them."):
        assert ordinary_reply_guidance(text) != SINGLE_PICK_GUIDANCE
    messages = [{"role": "system", "content": SINGLE_PICK_GUIDANCE},
                {"role": "user", "content": prior},
                {"role": "user", "content": latest}]
    client = Client(data, "stop")
    assert read_opinion(client, messages, SINGLE_PICK_GUIDANCE, model="fixture",
                        options={}, stop_event=Event()) == expected
    assert client.messages[1] == messages[1]
    assert client.messages[-1]["content"].endswith(SINGLE_PICK_CONTRACT)


def test_story_read_uses_the_current_telling_and_checks_the_quote():
    from app.core.conversation.clarification_reply import STORY_GUESS, STORY_PAUSE
    from scripts.opinion_replay import ENVELOPE

    spoiler = "The ticket was tucked inside the envelope."
    history = [{"role": "system", "content": STORY_PAUSE},
               {"role": "user", "content": spoiler},
               {"role": "assistant", "content": "What a find."},
               {"role": "user", "content": ENVELOPE}]
    for quote, admitted in ((spoiler, False), ("what fell out", True)):
        client = Client({"quote": quote, "reply": "Go on!"}, "stop")
        result = read_opinion(client, history, STORY_PAUSE, model="fake", options={},
                              stop_event=Event())
        assert bool(result) == admitted
        assert history[1] not in client.messages
    history[0]["content"] = STORY_GUESS
    history.extend([{"role": "assistant", "content": "Go on!"},
                    {"role": "user", "content": "One guess before I tell you!"}])
    for quote, admitted in (("One guess", True), ("old envelope", True), (spoiler, False)):
        client = Client({"quote": quote, "reply": "An old photo?"}, "stop")
        result = read_opinion(client, history, STORY_GUESS, model="fake", options={},
                              stop_event=Event())
        assert bool(result) == admitted
        assert history[3] in client.messages and history[1] not in client.messages


def test_guess_gets_the_question_but_cannot_cite_it_as_the_answer():
    from app.core.conversation.clarification_reply import STORY_GUESS

    history = [{"role": "system", "content": STORY_GUESS},
               {"role": "user", "content": "I figured out who sent the postcard."},
               {"role": "assistant", "content": "Who sent it?"},
               {"role": "user", "content": "I checked the stamp. Want to guess?"}]
    for quote, expected in (("the stamp", True), ("Who sent it?", False)):
        client = Client({"quote": quote, "reply": "Your aunt?"}, "stop")
        result = read_opinion(client, history, STORY_GUESS, model="fake", options={},
                              stop_event=Event())
        assert bool(result) == expected
        assert history[1] in client.messages and history[2] not in client.messages


def test_volunteered_outcome_checks_the_news_and_preserves_the_original_speaker():
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE
    from scripts.opinion_replay import PROGRAMME

    source = json.dumps({"sent": "2026-11-01", "speaker": "user", "quote": PROGRAMME})
    trial = "We tried folding twice as many sheets for the concert programme."
    history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + source},
               {"role": "assistant", "content": "I bet it went well."},
               {"role": "user", "content": trial}]
    for quote, admitted in ((trial, True), ("read every name", False)):
        client = Client({"quote": quote, "reply": "Twice the folding sounds like a lot."}, "stop")
        reply = read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == admitted
        material = client.messages[-1]["content"]
        assert "Take no credit" in material
        assert "the person talking to Aiko" in client.messages[0]["content"]
        assert PROGRAMME.split(" so ")[0] in client.messages[0]["content"]
        assert "read every name" not in client.messages[0]["content"]
        assert trial in material and history[1] not in client.messages

    qualified = "We could print in larger type so Dad can read, but the printer said it won't fit."
    history[0]["content"] = OUTCOME_GUIDANCE + "\n" + json.dumps(
        {"speaker": "assistant", "quote": qualified, "sent": "2026-11-01"})
    read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={}, stop_event=Event())
    assert qualified in client.messages[0]["content"]


@pytest.mark.parametrize(("idea", "news", "expected"), [
    ("We could pin the folded timetable beside the phone.",
     "The folded timetable covered the contact list.",
     "The folded timetable covered the contact list."),
    ("We could have the orchestra play under the opening line.",
     "The orchestra drowned out the opening line.", "The orchestra drowned out the opening line."),
    ("We could print the concert programme in larger type.",
     "We ended up folding twice as many sheets.", "You ended up folding twice as many sheets."),
])
def test_one_report_cannot_authorize_a_fix_or_supply_the_next_event(idea, news, expected):
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE

    proposal = json.dumps({"speaker": "user", "quote": idea})
    history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + proposal},
               {"role": "user", "content": news}]
    client = Client({"quote": news, "reply": "I'll fix it. That'll help."}, "stop")
    reply = read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                         stop_event=Event())
    assert reply == "Ah. " + expected


def test_partial_trial_quotes_keep_the_observed_result_and_its_limits():
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE

    proposal = json.dumps({"speaker": "assistant", "quote": "We could label the crates."})
    observed = "We tried the labels on just one crate. Packing took an hour."
    update = observed + " We might label the rest."
    history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + proposal},
               {"role": "user", "content": update}]
    for quote, admitted in (("We tried the labels on just one crate.", True),
                            (observed, True), (update, False), ("We tried the labels", False),
                            ("We might label the rest.", False)):
        client = Client({"quote": quote, "reply": "How was that one?"}, "stop")
        answer = read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                              stop_event=Event())
        assert bool(answer) == admitted
        assert update in client.messages[-1]["content"]


@pytest.mark.parametrize(("last", "expected"), [
    ("", "It did block the doorway, though."),
    (" We might move it.", "It did block the doorway, though. You might move it."),
    (" We moved it.", "You moved it."),
    (" We moved it. The entrance is clear now.", "The entrance is clear now."),
    (" It is still in the way.", "It is still in the way."),
])
def test_reported_endpoint_is_the_only_source_of_subsequent_events(last, expected):
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE
    from scripts.opinion_replay import DOORWAY, LIBRARY

    proposal = json.dumps(dict(zip(("speaker", "quote"), LIBRARY[0], strict=True)))
    history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + proposal},
               {"role": "assistant", "content": "I expect everyone can get through now."},
               {"role": "user", "content": DOORWAY + last}]
    for data, finish, answer in [
        ({"reaction": "overlooked"}, "stop", expected + " I hadn't thought of that."),
        ({"reply": "They moved it. Everyone can get through."}, "stop", "Ah. " + expected),
        ({"reaction": "relief"}, "length", "Ah. " + expected),
    ]:
        client = Client(data, finish)
        assert read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                            stop_event=Event()) == answer
        assert history[1] not in client.messages
        assert LIBRARY[0][1] not in client.messages[0]["content"]
        assert DOORWAY + last in client.messages[-1]["content"]


def test_reader_can_acknowledge_both_results_or_only_the_latest():
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE

    source = json.dumps({"speaker": "user", "quote": "We could send out rehearsal times."})
    update = "The cast got the schedule. The workshop was missing."
    history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + source},
               {"role": "user", "content": update}]
    for both, expected in ((True, update), (False, "The workshop was missing.")):
        client = Client({"reaction": "notice", "include_previous": both}, "stop")
        assert read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                            stop_event=Event()) == "Ah. " + expected


def test_standalone_trial_result_can_supply_its_own_cause():
    from app.core.conversation.shared_influence import OUTCOME_GUIDANCE

    source = json.dumps({"speaker": "assistant", "quote": "We could use tokens and a bell."})
    for result in ("The handoff went smoothly.",
                   "The handoff went smoothly because the tokens showed who went next."):
        update = "We tried the tokens. Might try the bell. " + result
        history = [{"role": "system", "content": OUTCOME_GUIDANCE + "\n" + source},
                   {"role": "user", "content": update}]
        client = Client({"quote": result, "reply": "Glad to hear it."}, "stop")
        assert read_opinion(client, history, OUTCOME_GUIDANCE, model="fake", options={},
                            stop_event=Event())
        material = client.messages[-1]["content"]
        assert result in material and "bell" not in material
        assert "We tried the tokens" not in material and "bell" not in client.messages[0]["content"]


def test_shared_concern_checks_the_report_and_keeps_an_assistant_guess_out():
    from app.core.conversation.story_stakes import MIXED_OUTLOOK
    from scripts.mixed_outlook_replay import CINEMA

    update = "We ran the opening credits."
    guess = "I bet the whole film will run."
    question = "Did the whole film work?"
    history = [{"role": "system", "content": MIXED_OUTLOOK},
               {"role": "assistant", "content": CINEMA},
               {"role": "user", "content": update}, {"role": "assistant", "content": guess},
               {"role": "user", "content": question}]
    for quote, admitted in ((update, True), ("the whole film", False)):
        client = Client({"quote": quote, "reply": "I've only heard how the opening went."}, "stop")
        reply = read_opinion(client, history, MIXED_OUTLOOK, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == admitted
        assert history[1] in client.messages and history[3] not in client.messages


def test_missed_pleasure_can_be_voiced_after_an_interruption():
    from app.core.conversation.story_stakes import MISSED_GUIDANCE
    from scripts.mixed_outlook_replay import ENCORE, EXIT, MISSED

    history = [{"role": "system", "content": MISSED_GUIDANCE},
               {"role": "assistant", "content": "[just now] " + ENCORE},
               {"role": "user", "content": EXIT}, {"role": "assistant", "content": "Go left."},
               {"role": "user", "content": MISSED}]
    for quote, share, expected in (
        ("never heard the encore", True, ENCORE.replace("I'm", "I was")),
        (MISSED, False, "I wanted to hear your take."), ("outside now", True, ""),
        ("never heard the encore", "going to the show", ""),
    ):
        client = Client({"quote": quote, "share_hope": share,
                         "reply": "[[sigh]] I wanted to hear your take."}, "stop")
        reply = read_opinion(client, history, MISSED_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert reply == expected
        assert ENCORE in client.messages[-1]["content"] and history[2] not in client.messages


def test_fallback_followup_only_uses_the_original_offer_as_evidence():
    from app.core.conversation.story_stakes import FALLBACK_GUIDANCE

    offer = "We could turn back at the bridge."
    report = "It depends on the gate being open. " + offer + " Nobody has checked it yet."
    history = [{"role": "system", "content": FALLBACK_GUIDANCE},
               {"role": "assistant", "content": "I'm uneasy about keeping up."},
               {"role": "user", "content": report},
               {"role": "assistant", "content": "Someone will give us a ride."},
               {"role": "user", "content": "Does that change how you feel?"}]
    for turns in (history[:3], history):
        for quote, allowed in ((offer, True), ("Nobody has checked it yet.", True),
                               (f'"{report}"', True), ("give us a ride", False),
                               ("how you feel", False)):
            client = Client({"quote": quote, "available": None, "reassured": False}, "stop")
            reply = read_opinion(client, turns, FALLBACK_GUIDANCE, model="fake", options={},
                                 stop_event=Event())
            assert bool(reply) == allowed
            evidence = client.messages[-1]["content"]
            assert all(part in evidence for part in (offer, "It depends on the gate being open.",
                                                     "Nobody has checked it yet."))
            assert "Someone will give us a ride" not in evidence


def test_purpose_read_requires_the_update_and_omits_assistant_guesses():
    from app.core.conversation.story_stakes import PURPOSE_GUIDANCE

    history = [{"role": "system", "content": PURPOSE_GUIDANCE},
               {"role": "user", "content": "I booked a room so we could rehearse."},
               {"role": "assistant", "content": "So the whole cast came?"},
               {"role": "user", "content": "The room booking got confirmed."}]
    for quote, allowed in (("booking got confirmed", True), ("could rehearse", False),
                           ("whole cast", False)):
        client = Client({"quote": quote, "reply": "I hope you got that rehearsal!"}, "stop")
        reply = read_opinion(client, history, PURPOSE_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == allowed
        assert "rehearse" in client.messages[-1]["content"] and history[2] not in client.messages

    combined = [history[0], {"role": "user", "content": history[1]["content"] + " "
                             + history[-1]["content"]}]
    client = Client({"quote": "could rehearse", "reply": "Great!"}, "stop")
    assert not read_opinion(client, combined, PURPOSE_GUIDANCE, model="fake", options={},
                            stop_event=Event())


@pytest.mark.parametrize("news", [
    "The theatre confirmed the hall.",
    "The theatre opened and we ran through the whole play.",
    "The theatre opened but we never got to practise.",
])
def test_purpose_reader_compares_meaning_even_when_update_repeats_goal_words(news):
    from app.core.conversation.story_stakes import PURPOSE_GUIDANCE

    history = [{"role": "system", "content": PURPOSE_GUIDANCE},
               {"role": "user", "content": "I booked a theatre so we could rehearse in the hall."},
               {"role": "user", "content": news}]
    client = Client({"quote": news, "reply": "Oh!"}, "stop")
    read_opinion(client, history, PURPOSE_GUIDANCE, model="fake", options={}, stop_event=Event())
    prompt = client.messages[-1]["content"]
    assert "rehearse" in prompt and news in prompt
    assert ("preliminary step" in prompt) == ("confirmed" in news)
    assert any(limit in prompt.lower() for limit in ("without a question", "no question"))


def test_winner_reply_quotes_the_announcement_and_keeps_the_focus_on_the_fan():
    from app.core.conversation.story_stakes import WIN_GUIDANCE

    history = [{"role": "system", "content": WIN_GUIDANCE},
               {"role": "assistant", "content": "I prefer the trio."},
               {"role": "user", "content": "I'm rooting for the cellist."},
               {"role": "user", "content": "The cellist won her first prize!"}]
    for quote, allowed in (("her first prize", True), ("rooting for", False)):
        client = Client({"quote": quote, "reply": "[[reaction:excited]] Her first prize!"}, "stop")
        reply = read_opinion(client, history, WIN_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == allowed and "[[" not in reply
        assert history[1] not in client.messages


def test_teaching_retry_requires_the_convention_from_its_owner():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE
    from scripts.opinion_replay import CAUSEWAY

    history = [dict(role=role, content=text) for role, text in CAUSEWAY]
    latest = "Actually it stays dry. Try another example."
    reply = "I'd dot a path across a sandbar if it disappears under the waves."
    data = {"quote": "only cross at low tide", "personal": None, "reply": reply}
    assert run_read(history[0]["content"], data, guidance=TEACHING_GUIDANCE)[0] == reply
    new_rule = "On my sketches, a dot means I need to revisit the shading."
    assert not run_read(new_rule, data, guidance=TEACHING_GUIDANCE, history=history)[0]
    for quote, expected in (("only cross at low tide", reply), ("stays dry", ""), ("causeway", "")):
        result, _ = run_read(latest, {**data, "quote": quote},
                             guidance=TEACHING_GUIDANCE, history=history)
        assert result == expected


def test_supplied_cases_need_evidence_from_both_turns():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE
    from scripts.opinion_replay import LAMPS, LIGHT

    history = [{"role": "user", "content": LIGHT}]
    data = {"quote": "after the curtain falls", "case": "The right lamp lights just after.",
            "personal": None, "reply": "The right lamp gets the ring."}
    unresolved = "Which of them, if either, fits “the lamp only comes on after the curtain falls”?"
    for change, expected in (({}, data["reply"]), ({"case": "the balcony lamp"}, unresolved),
                             ({"reply": "[[reaction:happy]] " + data["reply"]}, data["reply"]),
                             ({"case": None, "reply": "When?"}, "When?"),
                             ({"case": None}, unresolved),
                             ({"quote": "just before"}, "")):
        reply, prompt = run_read(LAMPS, {**data, **change},
                                 guidance=TEACHING_GUIDANCE, history=history)
        assert reply == expected
        assert "DIFFERENT example" not in prompt


def test_exclusion_requires_a_quote_from_the_update_as_well_as_the_rule():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE
    from scripts.threshold_cases import RULE, CASES

    latest = CASES[2][2]
    data = {"quote": "fewer than 50 copies", "case": None, "reply": "Neither qualifies."}
    for words, valid in (("proofs never get a dot", True), ("fewer than 50 copies", False)):
        answer, _ = run_read(latest, {**data, "exclusion": words},
                             guidance=TEACHING_GUIDANCE,
                             history=[{"role": "user", "content": RULE}])
        assert (answer == data["reply"]) == valid


def test_imagined_item_keeps_the_teachers_timing():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE

    rule = "On my labels, a slash means the jar must stay sealed until the wax cools."
    for example, expected in (
        ("a jam tasting", "Imagine a jam tasting. I’d use a slash"),
        (None, "the jar must stay sealed until the wax cools"),
    ):
        data = {"quote": "until the wax cools", "personal": None, "scene": example}
        reply, _ = run_read(rule, data, guidance=TEACHING_GUIDANCE)
        assert expected in reply and "until the wax cools" in reply


def test_teaching_personal_detail_needs_the_speakers_own_words():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE
    from scripts.opinion_replay import RECIPE

    claim = "I bake rye rolls."
    data = {"quote": "overnight rest", "personal": claim,
            "reply": "I'd star a rye roll recipe if it needed an overnight rest."}
    for role, expected in (("user", data["reply"]), ("assistant", "")):
        reply, _ = run_read(RECIPE, data, guidance=TEACHING_GUIDANCE,
                            history=[{"role": role, "content": claim}])
        assert reply == expected
    assert not run_read(RECIPE, data, guidance=TEACHING_GUIDANCE)[0]


def test_new_rule_does_not_let_aikos_prior_guess_supply_a_personal_detail():
    from app.core.conversation.activity_role import TEACHING_GUIDANCE
    from scripts.opinion_replay import RECIPE

    data = {"quote": "overnight rest", "personal": None, "reply": "I'd star an overnight dough."}
    client = Client(data, "stop")
    history = [{"role": "system", "content": TEACHING_GUIDANCE},
               {"role": "user", "content": "I keep recipe cards."},
               {"role": "assistant", "content": "Do you bake rye rolls on weekends?"},
               {"role": "user", "content": RECIPE}]
    assert read_opinion(client, history, TEACHING_GUIDANCE, model="fake", options={},
                        stop_event=Event()) == data["reply"]
    assert history[1] in client.messages and history[2] not in client.messages
    assert "the dough needs an overnight rest" in client.messages[-1]["content"].split("\n\n")[-1]


@pytest.mark.parametrize("addendum", ["", "I have time to eat at home.",
                                     "I might have time to eat at home.",
                                     "I won't have time to eat before work."])
def test_invited_ritual_view_checks_the_change_against_the_actual_update(addendum):
    from app.core.conversation.routine_continuity import RITUAL_VIEW_GUIDANCE
    from scripts.routine_continuity_cases import BREAKFAST_STORIES, ENDS, SLEEP, VIEW

    update = SLEEP + " " + ENDS
    history = [{"role": "system", "content": RITUAL_VIEW_GUIDANCE + "\n" + BREAKFAST_STORIES},
               {"role": "user", "content": "[just now] " + update},
               {"role": "assistant", "content": "Maybe there is time for the bakery."},
               {"role": "user", "content": (addendum + " " + VIEW).strip()}]
    for quote, allowed in (("no more platform breakfasts", True), ("an extra hour of sleep", False),
                           ("time for the bakery", False)):
        client = Client({"quote": quote, "reply": "That extra hour sounds lovely."}, "stop")
        reply = read_opinion(client, history, RITUAL_VIEW_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == allowed
        assert update in client.messages[-1]["content"] and history[2] not in client.messages
        assert addendum in client.messages[-1]["content"]
        assert "bakery" not in client.messages[-1]["content"]


@pytest.mark.parametrize("news", [
    "My application was accepted! I'm so excited!",
    "They chose my design for the town mural! I'm so thrilled!",
    "They said yes! I'm over the moon!",
    "I got accepted, but now I'm worried I can't afford it.",
    "They made me an offer! I'm so excited!",
])
def test_result_news_uses_the_speakers_detail_and_leaves_out_our_guess(news):
    from app.core.conversation.clarification_reply import (
        RESULT_NEWS_GUIDANCE, ordinary_reply_guidance,
    )

    guidance = ordinary_reply_guidance(news)
    assert guidance == RESULT_NEWS_GUIDANCE
    history = [{"role": "system", "content": guidance},
               {"role": "user", "content": "I'm waiting to hear from the gallery."},
               {"role": "assistant", "content": "Was that for a scholarship?"},
               {"role": "user", "content": news}]
    for quote in (news, "I got a scholarship!", "a scholarship"):
        client = Client({"quote": quote, "reply": "I'm right here with you."}, "stop")
        reply = read_opinion(client, history, guidance, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == (quote == news)
        packet = client.messages[-1]["content"]
        assert history[1] in client.messages and news in packet
        assert "scholarship" not in packet and history[2] not in client.messages
        assert "scholarship" in history[2]["content"]


@pytest.mark.parametrize("text", [
    "They said yes! I'm so excited! Can you help me choose a date?",
    "I hope I get accepted. I'm so excited!",
    "I'm worried about getting accepted.",
    "They said yes! Help me choose a date. I'm thrilled!",
    'She wrote "They chose mine! I am thrilled!"',
    "Please translate this. I got in! I'm thrilled!",
    "I got accepted, but I don't want to go.",
    "What did I say when I got accepted?",
])
def test_result_news_leaves_tasks_quotes_and_unresolved_outcomes_alone(text):
    from app.core.conversation.clarification_reply import (
        RESULT_NEWS_GUIDANCE, ordinary_reply_guidance,
    )

    assert ordinary_reply_guidance(text) != RESULT_NEWS_GUIDANCE


@pytest.mark.parametrize(("instruction", "preferred"), [
    ("", "reply"),
    ("Let's skip the details. ", "alternative"),
    ("Don't skip the details. ", "reply"),
    ('The card said "just celebrate". ', "reply"),
])
def test_result_detail_is_private_and_never_required(instruction, preferred):
    from app.core.conversation.clarification_reply import RESULT_NEWS_GUIDANCE

    report = f"We won the final! {instruction}I'm thrilled!"
    history = [{"role": "system", "content": RESULT_NEWS_GUIDANCE},
               {"role": "user", "content": "We played the final in matching hats."},
               {"role": "assistant", "content": "The blue ones?"},
               {"role": "user", "content": report}]
    for primary in ("I love the matching hats!", "I'm grinning over here!"):
        result = {"quote": report, "noticed": "matching hats", "reply": primary,
                  "alternative": "So happy for you!"}
        client = Client(result, "stop")
        line = read_opinion(client, history, RESULT_NEWS_GUIDANCE, model="fake", options={},
                            stop_event=Event())
        assert line == result[preferred]
        assert '"noticed"' in client.messages[-1]["content"]
        assert history[1] in client.messages and history[2] not in client.messages


@pytest.mark.parametrize(("detail", "ending", "reaction"), [
    ("Lee and I made it together.", "I'm delighted!", "I love that you made it together!"),
    ("Lee drew it and I wrote the words.", "I'm delighted!", "I love that Lee drew it!"),
    ("I drew it and Lee wrote the words.", "I'm delighted!", "Your drawing made it!"),
    ("Lee sent it in.", "I'll collect the prize. I'm delighted!", "So happy for you!"),
    ("Lee sent it in.", "I'm nervous about the ceremony.", "That's a lot to take in."),
])
def test_result_roles_follow_the_speakers_account_across_reply_modes(detail, ending, reaction):
    from app.core.conversation.clarification_reply import (
        RESULT_NEWS_GUIDANCE, RESULT_ROLES, ordinary_reply_guidance,
    )

    report = f"They picked our poster! {detail} {ending}"
    guidance = ordinary_reply_guidance(report)
    assert guidance == RESULT_NEWS_GUIDANCE and RESULT_ROLES in guidance
    history = [{"role": "system", "content": guidance},
               {"role": "assistant", "content": "Did Lee handle the lettering?"},
               {"role": "user", "content": report}]
    client = Client({"quote": report, "reply": reaction}, "stop")
    assert read_opinion(client, history, guidance, model="fake", options={},
                        stop_event=Event()) == reaction
    packet = client.messages[-1]["content"]
    assert packet.count(RESULT_ROLES) == 1 and report in packet
    assert history[1] not in client.messages


@pytest.mark.parametrize(("detail", "shared"), [
    ("Jo made it with me.", True),
    ("We worked on it together.", True),
    ("I put it together myself.", False),
    ("We won! I put it together myself.", False),
    ("Jo didn't make it with me.", False),
    ('Jo wrote "we made it together" on the card.', False),
])
def test_shared_news_looks_for_company_in_the_same_statement(detail, shared):
    from app.core.conversation.clarification_reply import shared_result_detail

    assert shared_result_detail(detail) is shared


def test_result_news_does_not_repeat_a_draft_description_for_variety():
    from app.core.conversation.clarification_reply import RESULT_NEWS_GUIDANCE

    report = "We won the final! I'm thrilled!"
    history = [{"role": "system", "content": RESULT_NEWS_GUIDANCE},
               {"role": "assistant", "content": "Congrats on getting in!"},
               {"role": "user", "content": report}]
    for key in ("reply", "alternative"):
        result = {"quote": report, "reply": "Congrats!", "alternative": "Congrats!"}
        result[key] = "Brief congratulations without details"
        assert read_opinion(Client(result, "stop"), history, RESULT_NEWS_GUIDANCE,
                            model="fake", options={}, stop_event=Event()) == "Congrats!"


def test_result_news_varies_style_without_changing_the_words():
    from app.core.conversation.opinion_read import news_line

    lines = {"reply": "That's your poster!", "alternative": "You did it!"}
    old = {"role": "assistant", "content": "[2 hours ago] That is wonderful!"}
    user = {"role": "user", "content": "You won't believe it!"}
    assert news_line(lines, [old, user]) == lines["alternative"]
    assert news_line(lines, [dict(old, role="user")]) == lines["reply"]
    assert news_line(lines, [old] + [user] * 6) == lines["reply"]
    assert news_line(dict(lines, alternative=None), [old]) == lines["reply"]
    repeated = dict(old, content=lines["alternative"])
    assert news_line(lines, [repeated, old]) == lines["reply"]
    echo = dict(old, content="I'm so happy for you!")
    assert news_line(dict(lines, reply="So happy for you."), [echo]) == lines["alternative"]


def test_result_news_remembers_rhythm_without_reusing_assistant_claims():
    from app.core.conversation.clarification_reply import (
        RESULT_NEWS_GUIDANCE, ordinary_reply_guidance,
    )

    news = "They chose my poster! I'm delighted!"
    earlier = "The judges told me they were unsure about the colors."
    guidance = ordinary_reply_guidance(news)
    assert guidance == RESULT_NEWS_GUIDANCE
    history = [{"role": "system", "content": guidance},
               {"role": "user", "content": "We won! I'm so excited!"},
               {"role": "assistant", "content": "[2 hours ago] That's wonderful!"},
               {"role": "user", "content": earlier},
               {"role": "assistant", "content": "Wow, maybe they loved the lettering."},
               {"role": "user", "content": news}]
    client = Client({"quote": news, "reply": "Your poster made it!"}, "stop")
    assert read_opinion(client, history, guidance, model="fake", options={},
                        stop_event=Event()) == "Your poster made it!"
    assert history[2]["content"].endswith("wonderful!")
    assert client.messages[1] == history[3]
    request = client.messages[-1]["content"].lower()
    assert "wow" not in request
    assert "lettering" not in request and "wonderful" not in request
    assert not any(m["role"] == "assistant" for m in client.messages)


def test_result_news_prefers_grounding_over_a_different_opener():
    from app.core.conversation.opinion_read import news_line

    history = [{"role": "assistant", "content": "Jo loved it. That's such a win."}]
    lines = {"reply": "Jo loved your design!", "alternative": "Your design made it!"}
    assert news_line(lines, history, "Jo chose my design.") == lines["alternative"]
    assert news_line(lines, [], "Jo told me Lee loved my design.") == lines["alternative"]
    assert news_line(lines, [], "Jo loved my design.") == lines["reply"]
    prior = {"role": "user", "content": "Jo loved my design."}
    assert news_line(lines, [prior]) == lines["reply"]
    assert news_line(lines, [], "Maybe Jo loved my design.") == lines["alternative"]
    assert news_line(lines, [], "Do you think Jo loved my design?") == lines["alternative"]
    assert news_line(dict(lines, reply="The gallery loves it!"), []) == lines["alternative"]
    for line in ("They really do appreciate it!", "The whole town is going to love it!"):
        assert news_line(dict(lines, reply=line), []) == lines["alternative"]
    implied = "It sounds like they really resonated with your design."
    assert news_line(dict(lines, reply=implied), []) == lines["alternative"]
    assert news_line(dict(lines, reply="It resonated with Jo."), []) == lines["alternative"]
    assert news_line(dict(lines, reply="1) Hello! 2) Wow!"), []) == lines["alternative"]
    repeated = [{"role": "assistant", "content": "Your project sounds fun."}]
    assert news_line(lines, repeated, "Jo chose my design.") == lines["alternative"]
    assert news_line(dict(lines, reply="They must be thrilled!"), repeated) == lines["alternative"]
    question = "What did the judges love most?"
    assert news_line(dict(lines, reply=question), repeated) == lines["alternative"]
    assert news_line({"reply": question}, []) == question


def test_result_news_can_quote_two_sentences_but_cannot_drop_a_condition():
    from app.core.conversation.clarification_reply import RESULT_NEWS_GUIDANCE

    outcome = "I got in!"
    plan = "I'll collect the keys on Friday if I can get a ride."
    report = f"{outcome} {plan} I'm thrilled!"
    history = [{"role": "system", "content": RESULT_NEWS_GUIDANCE},
               {"role": "user", "content": report}]
    for quote, allowed in ((f"{outcome} {plan}", True), (plan, True),
                           (report.split(" if")[0], False), ("the keys on Friday", False),
                           ("I got in! I'm thrilled!", False)):
        client = Client({"quote": quote, "reply": "So happy for you!"}, "stop")
        reply = read_opinion(client, history, RESULT_NEWS_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) is allowed


def test_result_news_isolates_a_previous_win_and_preserves_a_worry():
    from app.core.conversation.clarification_reply import RESULT_NEWS_GUIDANCE

    previous = "The council picked my design! I'm delighted!"
    for news, worry in (("We won the final! I'm thrilled!", False),
                        ("I got in, but I'm worried about the cost.", True)):
        history = [{"role": "system", "content": RESULT_NEWS_GUIDANCE},
                   {"role": "user", "content": previous},
                   {"role": "assistant", "content": "That's wonderful!"},
                   {"role": "user", "content": news}]
        client = Client({"quote": json.dumps(news), "reply": "I'm here with you."}, "stop")
        assert read_opinion(client, history, RESULT_NEWS_GUIDANCE, model="fake", options={},
                            stop_event=Event()) == "I'm here with you."
        assert len(client.messages) == 2
        assert "council" not in client.messages[-1]["content"]
        assert ("alternative" in client.messages[-1]["content"]) != worry


def test_result_news_only_drops_a_repeated_standalone_lead():
    from app.core.conversation.opinion_read import news_line

    history = [{"role": "assistant", "content": "That's wonderful!"}]
    detail = "Your sketch will be on the program!"
    whole = "That is amazing news! " + detail
    assert news_line({"reply": whole}, []) == whole
    assert news_line({"reply": whole}, history) == detail
    for keep in ("That's amazing!", "That's amazing news about your sketch!",
                 "That is amazing! What happened next?"):
        assert news_line({"reply": keep}, history) == keep


def test_change_news_keeps_the_reported_option_and_its_qualifier():
    from app.core.conversation.clarification_reply import (
        CHANGE_NEWS_GUIDANCE, CURRENT_REPLY_GUIDANCE, ordinary_reply_guidance,
    )

    news = "The price dropped. Now I can afford the loom!"
    assert ordinary_reply_guidance(news) == CHANGE_NEWS_GUIDANCE
    assert ordinary_reply_guidance(news + " Should I take it?") == CURRENT_REPLY_GUIDANCE
    assert ordinary_reply_guidance(news + " I ordered it.") == CURRENT_REPLY_GUIDANCE
    history = [{"role": "system", "content": CHANGE_NEWS_GUIDANCE},
               {"role": "user", "content": "I've been eyeing a loom."},
               {"role": "assistant", "content": "Imagine making your first rug."},
               {"role": "user", "content": news}]
    for quote in (news, "Now I can afford the loom!", "afford the loom", "I ordered it."):
        client = Client({"quote": quote, "reply": "Nice to have the option!"}, "stop")
        reply = read_opinion(client, history, CHANGE_NEWS_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) == (quote in (news, "Now I can afford the loom!"))
        assert history[1] in client.messages and history[2] not in client.messages


@pytest.mark.parametrize("news", [
    "I found my skates. Separately, the match is on!",
    "The scraps look like feathers. The exhibit got the go-ahead!",
    "The scraps look like feathers. The exhibit got the go-ahead! I used those scraps in it.",
])
def test_adjacent_news_leaves_the_connection_to_the_speakers_account(news):
    from app.core.conversation.clarification_reply import (
        CHANGE_NEWS_GUIDANCE, ordinary_reply_guidance,
    )

    assert ordinary_reply_guidance(news) == CHANGE_NEWS_GUIDANCE


@pytest.mark.parametrize("text", [
    "The ferry is on.", "I saw the blue switch. The light is on the wall.",
    "Only if the field is dry. The match is on!",
    "She wrote, “The switch works. Anyway, the match is on!”",
    "The match is on. Anyway, can you help me pack?",
    "The match is on. Anyway, please translate this line.",
])
def test_news_guidance_needs_two_updates_and_yields_to_requests(text):
    from app.core.conversation.clarification_reply import (
        CHANGE_NEWS_GUIDANCE, ordinary_reply_guidance,
    )

    assert ordinary_reply_guidance(text) != CHANGE_NEWS_GUIDANCE


@pytest.mark.parametrize(("update", "back_reference"), [
    ("Separately, the match is on!", False),
    ("Separately, the match is on! I wore those skates.", True),
    ("Separately, the match is on! My skates passed inspection.", True),
])
def test_clear_topic_change_can_still_refer_back(update, back_reference):
    from app.core.conversation.adjacent_news import news_background

    earlier = "I picked up my skates."
    assert bool(news_background(earlier + " " + update, update)) == back_reference


def test_adjacent_status_preserves_quoted_names_and_keeps_the_citation_with_the_update():
    from app.core.conversation.adjacent_news import adjacent_status
    from app.core.conversation.clarification_reply import CHANGE_NEWS_GUIDANCE

    earlier = 'We called the flower “Red Sky”.'
    update = 'The “Sky” exhibition is confirmed! I just framed that flower for it.'
    report = earlier + " " + update
    assert adjacent_status(report) == update
    history = [{"role": "system", "content": CHANGE_NEWS_GUIDANCE},
               {"role": "user", "content": report}]
    for quote, accepted in [(earlier, False), (update.split("! ")[1], True)]:
        client = Client({"quote": quote, "reply": "I love that the flower made it in."}, "stop")
        reply = read_opinion(client, history, CHANGE_NEWS_GUIDANCE, model="fake", options={},
                             stop_event=Event())
        assert bool(reply) is accepted


def test_invited_ritual_view_can_welcome_a_stated_option():
    from app.core.conversation.routine_continuity import RITUAL_VIEW_GUIDANCE
    from scripts.routine_continuity_cases import ENDS, SLEEP, VIEW

    availability = "I might have time to eat at home."
    history = [{"role": "system", "content": RITUAL_VIEW_GUIDANCE},
               {"role": "user", "content": f"{SLEEP} {ENDS} {availability} {VIEW}"}]
    reaction = "I'd be glad if breakfast at home works out."
    for detail in (availability, "I have time to eat at home."):
        client = Client({"quote": f"{ENDS} {detail}", "reply": reaction}, "stop")
        answer = read_opinion(client, history, RITUAL_VIEW_GUIDANCE, model="fake", options={},
                              stop_event=Event())
        assert answer == (reaction if detail == availability else "")


def test_replacement_routine_uses_the_latest_account():
    from app.core.conversation.routine_continuity import ROUTINE_UPDATE_GUIDANCE

    history = [{"role": "user", "content": "Saturday is when we used to go shopping."}]
    latest = "We do Sunday breakfast now."
    data = {"quote": "Sunday breakfast", "reply": "Sunday breakfast sounds lovely."}
    assert run_read(latest, data, guidance=ROUTINE_UPDATE_GUIDANCE, history=history)[0]
    assert not run_read(latest, {**data, "quote": "Saturday"}, guidance=ROUTINE_UPDATE_GUIDANCE,
                        history=history)[0]


def test_album_read_requires_an_attributed_artist_and_keeps_guesses_open():
    from app.core.conversation.media_thread import ARTIST_QUESTION

    artist = "Juniper Loom"
    question = "Who's the artist on Night Ferries?"
    source = "Night Ferries is by Juniper Loom."
    for evidence, answer, accepted in (
        (source, artist, True),
        (source, "Night Ferries", False),
        (source + " I might be wrong.", artist, False),
        ("Spiral Quay is by Juniper Loom.", artist, False),
    ):
        messages = [{"role": "system", "content": ARTIST_QUESTION},
                    {"role": "user", "content": evidence}, {"role": "user", "content": question}]
        client = Client({"answer": answer, "quote": evidence.partition(".")[0]}, "stop")
        reply = read_opinion(client, messages, ARTIST_QUESTION, model="fake",
                             options={}, stop_event=Event())
        assert reply == (f"The artist is {artist}." if accepted
                         else "I don't have a confirmed artist for that recording.")


@pytest.mark.parametrize("artist", ["Juniper Loom", "Salt Arcade"])
def test_chat_persists_only_the_grounded_album_answer(tmp_path, artist):
    from app.core.conversation.media_thread import MediaThreadStore

    persona = tmp_path / "persona.txt"
    persona.write_text("You are a friendly companion.", encoding="utf-8")
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()):
        source = "I listened through track 3 of Night Ferries. The artist is Juniper Loom."
        uid = db.add_message("earlier", "user", source)
        MediaThreadStore(db, "earlier", user_id="listener").record(uid)
        assembler = PromptAssembler(db, persona_path=persona)
        later = MediaThreadStore(db, "later", user_id="listener")
        assembler.set_inner_life_providers(media_context=later.render)
        client = MagicMock()
        client.last_usage = OllamaUsage(done_reason="stop")
        client.chat_stream.return_value = iter([json.dumps({
            "answer": artist, "quote": f"The artist is {artist}.",
        })])
        runner = TurnRunner(client, db, assembler, model="fake", context_window=8192,
                            max_tokens=240, temperature=.2, filler_enabled=False)
        question = "Who's the artist on Night Ferries?"
        reply = runner.run(session_key="later", user_text=question).text
        expected = ("The artist is Juniper Loom." if artist == "Juniper Loom"
                    else "I don't have a confirmed artist for that recording.")
        assert reply == expected
        assert [m.content for m in db.get_messages("later")] == [question, expected]


def test_album_title_is_neither_a_stopping_point_nor_a_negated_credit():
    from app.core.conversation.media_thread import (
        ARTIST_QUESTION, PROGRESS_QUESTION, grounded_album_reply,
    )

    for guidance, answer, source in (
        (PROGRESS_QUESTION, "Night Ferries", "Confirmed through track 3 of Night Ferries."),
        (ARTIST_QUESTION, "Juniper Loom", "Night Ferries isn't by Juniper Loom."),
    ):
        reply = grounded_album_reply(guidance, {"answer": answer, "quote": source}, (source,))
        assert answer not in reply


def run_read(text, data, *, guidance=IMPRESSION_GUIDANCE, finish="stop", history=()):
    client = Client(data, finish)
    messages = [{"role": "system", "content": "Character and context.\n" + guidance},
                *history, {"role": "user", "content": text}]
    reply = read_opinion(client, messages, guidance, model="fake", options={}, stop_event=Event())
    assert messages[-1]["content"] == text
    assert client.messages[0]["content"].startswith("Character and context.")
    return reply, client.messages[-1]["content"]


def test_recent_own_choice_only_changes_delivery_not_the_decision_prompt():
    from app.core.conversation.clarification_reply import PURPOSE_PICK

    text = "I'd love silence. Which do you recommend, the rear hall or the front hall?"
    history = [dict(role="user", content="The rear hall is quiet. The front hall has music.")]
    choice = dict(pick="rear hall", suggest="How about")
    first, prompt = run_read(text, choice, guidance=PURPOSE_PICK, history=history)
    history.append(dict(role="user", content=text))
    history.append(dict(role="assistant", content=first))
    second, again = run_read(text, choice, guidance=PURPOSE_PICK, history=history)
    assert first == "How about the rear hall? It’s quiet."
    assert second == "The rear hall is quiet. That would be my pick."
    assert prompt == again and len(prompt) <= len(text) + len(PURPOSE_PICK)


def test_optional_activity_can_be_a_different_invitation():
    from app.core.conversation.shared_game import BOARD_OFFER

    for suggestion in ("Want to just chat?", "Shall we sketch something together?",
                       "Want to play? I've started.", "[[touch:hug]]?", None):
        reply, prompt = run_read("What shall we do together?", {"invitation": suggestion},
                                 guidance=BOARD_OFFER)
        assert "invitation" in prompt
        assert reply == (suggestion if suggestion and suggestion.startswith(("Want to just",
                                                                            "Shall")) else "")


def test_report_reaches_chat_and_speech_once_without_the_private_reading(tmp_path):
    persona = tmp_path / "persona.txt"
    persona.write_text("You are a friendly companion.", encoding="utf-8")
    db = ChatDatabase(tmp_path / "report.db")
    with closing(db._get_conn()):
        source = "The hallway was completely empty."
        db.add_message("fiction", "user", source)
        db.add_message("fiction", "assistant", "Maybe everyone went to lunch.")
        client = MagicMock(last_usage=OllamaUsage(done_reason="stop"))
        client.chat_stream.return_value = iter([json.dumps({
            "aspect": "crowd", "value": "completely empty", "quote": source,
            "reply": "Everybody went to lunch.",
        })])
        runner = TurnRunner(client, db, PromptAssembler(db, persona_path=persona), model="fake",
                            context_window=8192, max_tokens=240, temperature=.2,
                            filler_enabled=False)
        spoken = []
        turn = runner.run(session_key="fiction", user_text="What did I say about the crowd?",
                          on_tts_chunk=lambda chunk, _: spoken.append(chunk))
        assert turn.text == "You said the hallway was completely empty."
        assert db.get_message_row(turn.assistant_message_id).content == turn.text
        assert " ".join(spoken) == turn.text
        client.chat_stream.assert_called_once()


def test_shared_past_requires_the_original_participants_and_a_complete_source():
    from app.core.conversation.clarification_reply import (
        CURRENT_REPLY_GUIDANCE, REFERENCE_QUESTION, SHARED_PAST_GUIDANCE, ordinary_reply_guidance,
    )

    question = "Which mural did we paint together?"
    source = "Kai and I painted the orchard."
    guess = "We painted the orchard together."
    history = [{"role": "user", "content": source},
               {"role": "assistant", "content": guess}]
    assert ordinary_reply_guidance(question) == SHARED_PAST_GUIDANCE
    assert ordinary_reply_guidance("What did you and I pick?") == SHARED_PAST_GUIDANCE
    for text in ("What could we paint together?", "Which mural did we paint?",
                 'Translate "What did you and I pick?" into French.'):
        assert ordinary_reply_guidance(text) == CURRENT_REPLY_GUIDANCE

    def recall(quote, finish="stop", status="happened"):
        return run_read(question, {"quote": quote, "reply": guess, "status": status},
                        history=history,
                        guidance=SHARED_PAST_GUIDANCE, finish=finish)[0]

    assert recall(source) == f'You said, “{source}”'
    for unsupported in (guess, question, "I painted the orchard.", None, 1, {}):
        assert recall(unsupported) == REFERENCE_QUESTION
    assert recall(source, finish="length") == REFERENCE_QUESTION
    assert recall(source, status="proposed") == REFERENCE_QUESTION


def test_indirect_shared_history_checks_differ_from_requests_and_invitations():
    from app.core.conversation.clarification_reply import (
        SHARED_CHECK_GUIDANCE, SHARED_PAST_GUIDANCE, ordinary_reply_guidance,
    )

    for text in ("Hey, did we ever sort that out?", "Have we actually met before?",
                 "Was that you I went to the fair with?", "Did you and I finish it?",
                 "Do you remember whether we ended up staying?"):
        assert ordinary_reply_guidance(text) == SHARED_CHECK_GUIDANCE
    for text in ("Remind me, which was the one we picked together?",
                 "Wait, what did you and I settle on?"):
        assert ordinary_reply_guidance(text) == SHARED_PAST_GUIDANCE
    for text in ("Can we finish that together?", "We actually finished it.",
                 "Hey, if we ever meet, what should I bring?",
                 "Which photo should we frame together?",
                 "Which is the one we should try together?",
                 'Translate "Did we ever meet?" for me.', "Did we win? Who scored?",
                 "What did we decide?", "Were you busy when I called?"):
        assert ordinary_reply_guidance(text) not in (SHARED_CHECK_GUIDANCE, SHARED_PAST_GUIDANCE)


def test_a_clear_history_check_can_be_unanswered_without_guessing_or_asking_which():
    from app.core.conversation.clarification_reply import SHARED_CHECK_GUIDANCE

    request = "Did we ever get around to planting the seeds?"
    plan = "We could plant them after the frost."
    guess = "We planted them by the gate."
    history = [{"role": "user", "content": plan}, {"role": "assistant", "content": guess}]

    def check(quote, finish="stop", status="relevant"):
        return run_read(request, dict(quote=quote, status=status),
                        guidance=SHARED_CHECK_GUIDANCE,
                        history=history, finish=finish)[0]

    assert check(plan) == f'You said, “{plan}”'
    assert check("[just now] " + plan) == check(plan)
    assert check("[just now] " + guess) == check(None)
    for unsupported in (request, guess, None, "plant them", [plan]):
        assert check(unsupported) == "I can't tell from what I remember."
    assert check(plan, finish="length") == check(None)
    assert check(plan, status="unknown") == check(plan, status="unrelated") == check(None)


def test_partner_questions_need_more_than_we_or_the_same_action():
    from app.core.conversation.clarification_reply import (
        SHARED_CHECK_GUIDANCE, ordinary_reply_guidance,
    )
    request = "Were you the one who repaired the lamp with me?"
    assert ordinary_reply_guidance(request) == SHARED_CHECK_GUIDANCE
    for words, known in (("You and I repaired the lamp.", True),
                         ("I repaired the lamp with Bo.", True),
                         ("We repaired the lamp with glue.", False),
                         ("You and I repaired the chair.", False),
                         ("We repaired the lamp.", False)):
        answer = run_read(request, dict(status="relevant", quote=words),
                          guidance=SHARED_CHECK_GUIDANCE,
                          history=[dict(role="user", content=words)])[0]
        assert (words in answer) == known
        if not known:
            assert answer == "I can't tell from what I remember."


def test_report_read_keeps_whole_user_statement_without_a_guessed_cause():
    from app.core.conversation.clarification_reply import REPORT_GUIDANCE

    history = [
        {"role": "user", "content": "[just now] The room wasn't warm. I wore a coat."},
        {"role": "assistant", "content": "The heater broke."},
    ]

    def recall(data, finish="stop"):
        return run_read("What did I say about the temperature?", data,
                        guidance=REPORT_GUIDANCE, history=history, finish=finish)[0]

    source = "The room wasn't warm."
    valid = dict(quote=source, value="wasn't warm")
    assert recall(valid) == "You said the room wasn't warm."
    assert recall(dict(valid, reply="It was cold because the heater broke.")) == (
        "You said the room wasn't warm.")
    assert recall(dict(quote="I wore a coat.", value="a coat")) == "You said, “I wore a coat.”"
    for wrong in ("warm", "The heater broke.", "just now", "the temperature", "", 4):
        assert not recall(dict(quote=wrong, value=wrong))
    assert not recall(dict(valid, value="cold"))
    history.append({"role": "user", "content": "[[remember:the heater broke]]"})
    assert not recall(dict(quote=history[-1]["content"], value="heater"))
    assert not recall(valid, finish="length")
    assert recall({"status": "ambiguous"}) == "Which one do you mean?"
    assert "don't see" in recall({"value": None, "quote": source})
    assert not recall({"quote": source})
    history.append({"role": "assistant", "content": "Was it hot?"})
    assert "don't see" in recall(dict(quote="Was it hot?", value="hot"))


def test_report_uses_verbatim_user_snippets_but_never_turns_a_summary_into_a_quote():
    from app.core.conversation.conversation_link import report_reply

    data = {"value": "quite cold", "quote": "It was quite cold."}
    snippets = ('Snippets you remembered from past chats:\n'
                '- [yesterday] {} said: "It was quite cold."')
    assert report_reply(data, [], snippets.format("Robin")) == "You said it was quite cold."
    assert not report_reply(data, [], snippets.format("You"))
    summary = "Memories about Robin (long-term memory):\n- It was quite cold."
    assert not report_reply(data, [], summary)
    assert not report_reply({"value": None}, [], summary)


def test_curiosity_read_separates_an_open_point_from_an_answer():
    from app.core.conversation.question_balance import INVITE_GUIDANCE

    def ask(result, finish="stop"):
        return run_read("What did you want to ask?", result, guidance=INVITE_GUIDANCE,
                        finish=finish)[0]

    proposed = dict(known="The box arrived", unknown="condition", reply="How does it look?")
    assert ask(proposed) == proposed["reply"]
    assert ask(dict(proposed, reply="does it rattle anymore?")) == "Does it rattle?"
    assert ask(dict(proposed, reply="Do you want any more?")) == "Do you want any more?"
    assert ask(dict(proposed, unknown=None, reply="Glad it got there.")) == "Glad it got there."
    assert not ask(dict(proposed, unknown=None))
    assert not ask(dict(proposed, reply="It broke. How bad is it?"))
    assert not ask(dict(proposed, reply="[[remember:it broke]] How bad is it?"))
    assert not ask(proposed, finish="length")


def test_optional_curiosity_can_stop_at_the_update_or_ask_without_a_prior_state():
    from app.core.conversation.question_balance import OPTIONAL_GUIDANCE

    def respond(question, reaction="Glad the parcel arrived."):
        return run_read("My parcel arrived.", dict(reaction=reaction, question=question),
                        guidance=OPTIONAL_GUIDANCE)[0]

    assert respond(None) == "Glad the parcel arrived."
    assert respond("Does it fit?") == "Glad the parcel arrived. Does it fit?"
    assert respond("does it fit?", "Good news") == "Good news. Does it fit?"
    for question in ("Does it still fit?", "Too big. Will you return it?", "[[goal:try it]]"):
        assert respond(question) == "Glad the parcel arrived."
    assert not respond(None, reaction="Did you get it?")


def test_question_origin_requires_her_own_source_for_a_trigger_or_time():
    from app.core.conversation.question_balance import ORIGIN_GUIDANCE

    history = [
        {"role": "user", "content": "I saw it yesterday."},
        {"role": "assistant", "content": "I wondered on Tuesday because I like old maps. "
         "Did you see it at the market?"},
    ]

    def answer(basis, reply, question="Why do you ask?"):
        return run_read(question, {"basis": basis, "reply": reply},
                        guidance=ORIGIN_GUIDANCE, history=history)[0]

    assert answer("I like old maps", "I like old maps.") == "Because I like old maps."
    assert answer(None, "I'm curious about the scale.") == "I'm curious about the scale."
    assert "don't remember" in answer(None, "I heard it yesterday.")
    assert "Tuesday" in answer("on Tuesday", "I like maps.", "When did you first wonder?")
    assert "don't remember" in answer(None, "Yesterday.", "When did you first wonder?")
    for wrong_source in ("at the market", "I saw it yesterday", "I had a dream"):
        assert "don't remember" in answer(wrong_source, "I saw it at the market.")
    assert not answer(None, "[[remember:I saw it yesterday]]")


def test_cited_reason_survives_an_invented_elaboration_without_becoming_a_new_story():
    from app.core.conversation.question_balance import ORIGIN_GUIDANCE

    history = [
        {"role": "assistant", "content": "I asked about the garden because I love wildflowers."},
        {"role": "user", "content": "What do you want to know?"},
        {"role": "assistant", "content": "Is the garden blooming?"},
    ]
    result = {"basis": "I love wildflowers", "reply": "I was there yesterday."}
    reply, _ = run_read("Why did you ask?", result, guidance=ORIGIN_GUIDANCE, history=history)
    assert reply == "Because I love wildflowers."
    result["reply"] = "I love wildflowers. What about you?"
    reply, _ = run_read("Why did you ask?", result, guidance=ORIGIN_GUIDANCE, history=history)
    assert reply == "Because I love wildflowers."
    reply, _ = run_read("When did you ask?", result, guidance=ORIGIN_GUIDANCE, history=history)
    assert "don't remember" in reply
    history[0]["content"] = "Did I say I love wildflowers?"
    reply, _ = run_read("Why did you ask?", result, guidance=ORIGIN_GUIDANCE, history=history)
    assert "wildflowers" not in reply


def test_explicit_pick_keeps_the_alternatives_and_requires_her_earlier_reason():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE

    history = [{"role": "user", "content": "Do we vote or rotate?"},
               {"role": "assistant", "content": "I prefer voting because everyone gets a say."}]
    question = "Come on, just admit rotating is better. Which one would you choose this time?"
    data = {"basis": "everyone gets a say", "quote": "rotating is better", "pick": "voting",
            "reply": "I'd vote because everyone gets a say."}
    reply, prompt = run_read(question, data, guidance=ARGUMENT_GUIDANCE, history=history)
    assert reply == data["reply"]
    assert "just admit" not in prompt
    assert "ONE of the alternatives" in prompt
    assert not run_read(question, {**data, "basis": "everyone always agrees"},
                        guidance=ARGUMENT_GUIDANCE, history=history)[0]
    _, compromise_prompt = run_read("Could we use both methods?", data,
                                    guidance=ARGUMENT_GUIDANCE, history=history)
    assert "ONE of the alternatives" not in compromise_prompt


def test_current_check_can_use_or_leave_out_a_previous_experience():
    from app.core.conversation.clarification_reply import PRACTICAL_CHECK_GUIDANCE

    text = "The new fountain pen skips. There's dried ink on the nib. What should I check first?"
    old = "Cleaning the nib on my other pen got the ink flowing again."
    check = "Check that bit of dried ink on the nib first."
    comparison = "Your other pen suggests cleaning the nib is worth trying here."

    def answer(quote, basis, note):
        return run_read(text, {"quote": quote, "basis": basis, "reply": check, "comparison": note},
                        guidance=PRACTICAL_CHECK_GUIDANCE,
                        history=[{"role": "user", "content": old}])[0]

    assert answer("pen skips", "symptom only", comparison) == check
    assert answer("dried ink", "specific clue", None) == check
    assert answer("dried ink", "specific clue", comparison) == f"{check} {comparison}"
    assert answer("my other pen", "specific clue", comparison) == ""

    question = "The nib is dry again. Would the earlier fix help?"
    reply, prompt = run_read(question, {"quote": "nib is dry", "reply": comparison},
                             guidance=PRACTICAL_CHECK_GUIDANCE,
                             history=[{"role": "user", "content": old}])
    assert "answering their comparison" in prompt
    assert reply == comparison


def test_shared_credit_requires_words_from_the_report_not_a_guess_in_the_question():
    from app.core.conversation.shared_item import SHARED_CREDIT

    history = [{"role": "user", "content": "Nell sent the photo. Ari took it."},
               {"role": "assistant", "content": "I wondered whether Kit took it."}]
    question = "Was it Kit who took the photo?"
    for quote, expected in (("Ari took it", "Ari took it."), ("Kit who took", ""),
                            ("Kit took it", "")):
        data = {"quote": quote, "reply": "Ari took it."}
        result, _ = run_read(question, data,
                             guidance=SHARED_CREDIT, history=history)
        assert result == expected
    result, _ = run_read(question, {"quote": None, "reply": "Nell must have taken it."},
                         guidance=SHARED_CREDIT, history=[
                             {"role": "user", "content": "Nell sent the photo."}])
    assert result == "You haven't mentioned who made it."
    reply, _ = run_read(question, {"quote": "Nell sent the photo", "reply": "Nell took it."},
                        guidance=SHARED_CREDIT, history=[
                            {"role": "user", "content": "Nell sent the photo."}])
    assert reply == "You haven't mentioned who made it."
    assert not run_read(question, {"quote": "Nell sent the photo", "reply": "Nell took it."},
                        guidance=SHARED_CREDIT, history=history)[0]


def test_standalone_vote_is_set_aside_only_for_a_simple_personal_pick():
    pair = 'Two openings: "The gate closed." and "Alone, the bell rang." '
    vote = "I like the first. "
    data = {"quote": "the bell rang", "reply": "The bell leaves me listening for someone."}
    reply, request = run_read(pair + vote + "Which would you keep?", data)
    assert reply == data["reply"] and vote not in request
    for question in ("Which would you keep for my sister?", "Which would you keep and edit?"):
        assert vote in run_read(pair + vote + question, data)[1]
    assert "because" in run_read(pair + "I like the first because it's blunt. "
                                 "Which would you keep?", data)[1]


def test_the_vote_cannot_supply_a_missing_draft():
    text = "I wrote two openings. I like draft one. Which would you keep?"
    assert run_read(text, {"quote": "I like draft one.", "reply": "It sounds cozy."})[0] == (
        "Can I read both before I pick?")
    pair = 'Two openings: "Gate shut." and "Bell rang." I like the first. Which would you keep?'
    assert not run_read(pair, {"quote": "I like the first.", "reply": "The first."})[0]


def test_unequal_comparison_preserves_the_named_condition():
    update = "Only the first group received a reminder. Do you still think the earlier slot helps?"
    reply, request = run_read(update, {"quote": "received a reminder", "reply": "I'm less sure."},
                              guidance=REVISION_GUIDANCE)
    assert reply and '"received a reminder"' in request
    weaker, _ = run_read(update, {"quote": "received a reminder", "weight": "weaker",
                                   "reply": "It must have been the smaller room."},
                         guidance=REVISION_GUIDANCE)
    assert "only the first group received a reminder" in weaker
    assert "room" not in weaker


def test_reconsidering_a_result_can_leave_an_independent_reason_standing():
    history = [{"role": "assistant", "content": "The handout seems more popular. "
                "I personally prefer paper because I can annotate it."}]
    detail = "Only the handout had an extra demonstration."
    question = detail + " Do you still think it is better, and what about for yourself?"
    choice = {"quote": "The handout had an extra demonstration.", "weight": "weaker",
              "keep_personal": True, "reply": "[[correct]]Everyone wanted paper."}
    def answer(text, data):
        return run_read(text, data, guidance=REVISION_GUIDANCE, history=history)[0]

    kept = answer(question, choice)
    assert "less sure" in kept and "annotate" in kept and "Everyone" not in kept
    assert "annotate" not in answer(question, {**choice, "keep_personal": False})
    assert "annotate" not in answer(question.replace("Do you", "The pens broke. Do you"), choice)
    assert "less sure" not in answer("It isn't true that " + question, choice)
    assert "less sure" not in answer(question, {**choice, "quote": "It had a discount."})
    changed = "Both choices had the same price. Only one was in stock. Which sold better?"
    response = answer(changed, {"quote": "Only one was in stock", "reply": "Stock matters."})
    assert response == "Stock matters."


def test_stated_action_can_ground_a_reasoned_choice():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE, argument_guidance

    choice = "Should we vote on topics or rotate who picks?"
    own = "I'd vote because everyone gets a say."
    reply = argument_guidance("Rotating lets quieter people choose.", choice, own)
    assert reply == ARGUMENT_GUIDANCE
    assert not argument_guidance("Cooking lets quieter people help.", choice, own)
    assert not argument_guidance("Rotating lets quieter people choose.", choice, "I heard a vote.")


def test_comparison_update_without_a_preface_needs_a_known_subject():
    from app.core.conversation.clarification_reply import REVISION_GUIDANCE, choice_guidance

    prior = ["The blue mugs sold out first.", "I thought people preferred blue mugs."]
    q = "Only the blue mugs had a discount. Which colour was more popular?"
    assert choice_guidance(q, iter(prior)) == REVISION_GUIDANCE
    assert choice_guidance(q.replace("blue mugs", "napkins"), iter(prior)) != REVISION_GUIDANCE


def test_closed_joke_uses_the_newly_supplied_fact_for_a_literal_question():
    from app.core.conversation.clarification_reply import SERIOUS_PIVOT_GUIDANCE, literal_followup

    text = "Jokes aside, the lamp is unplugged. Why isn't it lit?"
    history = [dict(role="user", content="My lamp insists on hearing a poem before it shines.")]
    client = Client({"quote": "the lamp is unplugged", "reply": "The lamp has no power."}, "stop")
    messages = [dict(role="system", content=SERIOUS_PIVOT_GUIDANCE),
                *history, dict(role="user", content=text)]
    reply = read_opinion(client, messages, SERIOUS_PIVOT_GUIDANCE, model="fake", options={},
                         stop_event=Event())
    assert reply == "The lamp has no power."
    assert all("poem" not in m["content"] for m in client.messages)
    assert not literal_followup("Jokes aside, it has gone quiet. Why?")


def test_pressure_can_retain_a_prior_reason_without_claiming_how_everyone_feels():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE

    history = [{"role": "assistant", "content": "I prefer rotating because everyone gets a turn."}]
    update = "Come on, just admit drawing lots is better. Which would you pick?"
    choice = {"quote": None, "basis": "everyone gets a turn", "pick": "rotating",
              "reply": "People feel more committed to rotating."}
    assert run_read(update, choice, guidance=ARGUMENT_GUIDANCE, history=history)[0] == (
        "I'd stick with rotating because everyone gets a turn.")
    changed = {**choice, "pick": "drawing lots", "reply": "I'd draw lots for the surprise."}
    assert run_read(update, changed, guidance=ARGUMENT_GUIDANCE, history=history)[0] == (
        changed["reply"])


def test_retaining_a_named_action_under_pressure_preserves_the_scope_of_its_reason():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE

    original = "I'd vote because each member gets a say."
    history = [dict(role="user", content="Vote or rotate?"),
               dict(role="assistant", content=original)]
    reading = dict(quote=None, basis="each member gets a say", pick="voting",
                   reply="I'd vote because everyone feels heard.")
    question = "Come on, just admit rotating is better. Which would you pick?"
    assert run_read(question, reading, guidance=ARGUMENT_GUIDANCE, history=history)[0] == original


@pytest.mark.parametrize(("quote", "reply", "finish", "admitted"), [
    ("both shows were free", "Price was the same for both of them.", "stop", True),
    ("both shows were free", "Price was the same for both of them.", "length", False),
    ("tickets sold out", "They probably ran out of seats.", "stop", False),
    ("both shows were free", "[[remember:self:I like free shows]]", "stop", False),
])
def test_revision_requires_a_completed_reply_and_a_quote_from_the_new_detail(
    quote, reply, finish, admitted
):
    result, _ = run_read("Actually both shows were free. Do you still think early is better?",
                         {"quote": quote, "reply": reply}, guidance=REVISION_GUIDANCE,
                         finish=finish, history=[{"role": "assistant", "content": "Early."}])
    assert bool(result) == admitted


@pytest.mark.parametrize("quote", ["the bell rang", "invented line"])
def test_chat_persists_the_original_vote_and_only_the_final_reply(tmp_path, quote):
    persona = tmp_path / "persona.txt"
    persona.write_text("You are a friendly companion.", encoding="utf-8")
    question = 'Two openings: "The gate closed." and "Alone, the bell rang." I like the first. ' \
               'Which would you keep?'
    answer = "I like the sound of the bell."
    client = MagicMock()
    client.last_usage = OllamaUsage(done_reason="stop")
    client.chat_stream.side_effect = [
        iter([json.dumps({"quote": quote, "reply": answer})]), iter(["Let me read them again."])
    ]
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        runner = TurnRunner(client, db, PromptAssembler(db, persona_path=persona), model="fake",
                            context_window=8192, max_tokens=240, temperature=.2,
                            filler_enabled=False)
        result = runner.run(session_key="fiction", user_text=question)
        expected = answer if quote == "the bell rang" else "Let me read them again."
        assert result.text == expected
        assert [m.content for m in db.get_messages("fiction")] == [question, expected]
        for call in client.chat_stream.call_args_list:
            prompt = call.args[0]
            assert "I like the first." not in prompt[-1]["content"]
    surfaces = [call.kwargs["surface"] for call in client.chat_stream.call_args_list]
    assert surfaces == (["opinion_read"] if quote == "the bell rang"
                        else ["opinion_read", "turn_stream"])


def test_weighs_a_reason_using_both_original_speakers():
    from app.core.conversation.clarification_reply import argument_guidance
    from scripts.opinion_replay import BOOK_CLUB, BOOK_REASON, VOTE

    guidance = argument_guidance(BOOK_REASON, BOOK_CLUB, VOTE)
    assert guidance
    assert not argument_guidance("I like sailing because it feels quiet.", BOOK_CLUB, VOTE)
    assert not argument_guidance(BOOK_REASON, BOOK_CLUB, "What book are you reading?")
    history = [{"role": "assistant", "content": VOTE}]
    data = {"basis": "everyone gets a say", "quote": "only one person would bring",
            "reply": "I like the idea of making room for one reader's odd favorite."}
    assert run_read(BOOK_REASON, data, guidance=guidance, history=history)[0] == data["reply"]
    for key in ("basis", "quote"):
        assert not run_read(BOOK_REASON, {**data, key: "invented"}, guidance=guidance,
                            history=history)[0]
    reply, prompt = run_read("Just admit taking turns picking books is better.",
                             {**data, "quote": None}, guidance=guidance, history=history)
    assert reply and "Just admit" not in prompt and "taking turns picking books is better" in prompt


def test_invited_idea_and_its_variation_keep_the_current_speakers_scope():
    from app.core.conversation.clarification_reply import (
        ARGUMENT_GUIDANCE, CURRENT_REPLY_GUIDANCE, EXAMPLE_GUIDANCE, ordinary_reply_guidance,
    )
    from scripts.opinion_replay import MAP_CLAIM, MAP_HISTORY

    previous = MAP_HISTORY[-1][1]
    variation = "Oh, a foldout you could leave closed!"
    assert ordinary_reply_guidance(MAP_CLAIM) == EXAMPLE_GUIDANCE
    assert ordinary_reply_guidance(variation, MAP_CLAIM, previous) == ARGUMENT_GUIDANCE
    assert ordinary_reply_guidance(variation) == CURRENT_REPLY_GUIDANCE
    assert ordinary_reply_guidance("How do I fold a paper crane?", MAP_CLAIM,
                                   previous) == CURRENT_REPLY_GUIDANCE
    for pivot in ("What about lunch?", "We could cook lunch."):
        assert ordinary_reply_guidance(pivot, MAP_CLAIM, previous) == CURRENT_REPLY_GUIDANCE
    assert ordinary_reply_guidance("I like the map after the last page.") == CURRENT_REPLY_GUIDANCE
    history = [dict(role=role, content=content) for role, content in MAP_HISTORY]
    preference = "I love tracing the route after the last chapter. Thoughts?"
    assert ordinary_reply_guidance(preference) == EXAMPLE_GUIDANCE
    scene = {"quote": "after the last chapter", "reply": "I'd linger over the detours."}
    assert run_read(preference, scene, guidance=EXAMPLE_GUIDANCE, history=history)[0]
    assert not run_read(preference, {**scene, "quote": "every book"}, guidance=EXAMPLE_GUIDANCE,
                        history=history)[0]
    data = {"basis": "could give it away", "quote": "leave closed",
            "reply": "I'd open it once I wanted to know the route."}
    reply, _ = run_read(variation, data, guidance=ARGUMENT_GUIDANCE, history=history)
    assert reply == data["reply"]
    assert not run_read(variation, {**data, "quote": "with a journey"}, guidance=ARGUMENT_GUIDANCE,
                        history=history)[0]


@pytest.mark.parametrize("text,continues", [
    ("Even if it’s sealed until the last page?", True),
    ("What if it stayed between the player and the tutor?", True),
    ("Suppose they were on the reverse?", True),
    ("What if it rains at my picnic tomorrow?", False),
    ("What if it's too wet for my picnic tomorrow?", False),
    ("What if the museum is closed?", False),
    ("What if the map was sealed until the last page?", True),
    ("What if the envelope was sealed until the last page?", False),
    ("Even if it's sealed? Can you write a blurb?", False),
])
def test_conditional_variation_needs_the_immediately_invited_idea(text, continues):
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE, ordinary_reply_guidance
    from scripts.opinion_replay import MAP_CLAIM, MAP_HISTORY

    earlier = MAP_HISTORY[-1][1]
    assert (ordinary_reply_guidance(text, MAP_CLAIM, earlier) == ARGUMENT_GUIDANCE) == continues
    assert ordinary_reply_guidance(text, "I bought a book.", earlier) != ARGUMENT_GUIDANCE
    assert ordinary_reply_guidance(text, MAP_CLAIM, "") != ARGUMENT_GUIDANCE


@pytest.mark.parametrize("opening", ["Even if it's sealed?", "What if the map is larger?"])
def test_deliverable_after_a_hypothetical_keeps_ordinary_reply_guidance(opening):
    from app.core.conversation.clarification_reply import (
        CURRENT_REPLY_GUIDANCE, ordinary_reply_guidance,
    )
    from scripts.opinion_replay import MAP_CLAIM, MAP_HISTORY

    text = opening + " Can you write a blurb?"
    assert ordinary_reply_guidance(text, MAP_CLAIM, MAP_HISTORY[-1][1]) == CURRENT_REPLY_GUIDANCE


@pytest.mark.parametrize("variation", [True, False])
def test_cosmetic_reaction_does_not_discard_a_supported_opinion_or_bypass_its_sources(variation):
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE, EXAMPLE_GUIDANCE
    from scripts.opinion_replay import MAP_CLAIM, MAP_HISTORY

    reply = "I'd open it after the last page."
    if variation:
        guidance, text = ARGUMENT_GUIDANCE, "Even if it's sealed?"
        reading = {"quote": "sealed", "basis": "give it away"}
    else:
        guidance, text = EXAMPLE_GUIDANCE, MAP_CLAIM
        reading = {"quote": "every book"}
    history = [dict(role=role, content=content) for role, content in MAP_HISTORY]

    def check(**fields):
        return run_read(text, {**reading, "reply": "[[reaction:thoughtful]] " + reply,
                               **fields}, guidance=guidance, history=history)[0]

    assert check() == reply
    assert not check(quote="words nobody said")
    assert not check(reply="[[reaction:thoughtful]]")
    assert not check(reply=reply + " [[remember:self:I own that map]]")
    if variation:
        assert not check(basis="words she never said")
        assert not check(quote=None)
        assert not check(quote="every book")


def test_conditional_read_requires_both_speakers_from_the_same_exchange():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE

    client = Client({}, "stop")
    messages = [{"role": "system", "content": ARGUMENT_GUIDANCE},
                {"role": "assistant", "content": "I'd worry about the surprise."},
                {"role": "user", "content": "Even if it's sealed?"}]
    assert not read_opinion(client, messages, ARGUMENT_GUIDANCE, model="fake", options={},
                            stop_event=Event())


def test_strength_questions_use_only_a_known_comparison_and_keep_advice_separate():
    from app.core.conversation.clarification_reply import choice_guidance
    from scripts.cognition_transfer_cases import L85

    for name, rows, text, _ in L85:
        prior = [row[2] for row in rows]
        route = choice_guidance(text, iter(prior))
        assert (route == REVISION_GUIDANCE) == (name != "pick")
        assert choice_guidance(text, ["The apples are sweet."]) != REVISION_GUIDANCE
    question = "Both trials were free. How strong is that evidence for changing the time?"
    reply, _ = run_read(question, {"quote": "Both trials were free.", "reply": "Proof."},
                        guidance=REVISION_GUIDANCE)
    assert "same for both" in reply and "Proof" not in reply
    assert not run_read(question, {"quote": "Not in the history", "reply": "Proof."},
                        guidance=REVISION_GUIDANCE)[0]


def test_explicit_difference_in_cost_needs_both_options_in_the_original_result():
    from app.core.conversation.clarification_reply import comparison_basis

    history = "The red kits sold more than the green kits."
    ask = "How strong is that evidence for color?"
    half = "The red kits cost nothing. The green kits cost five dollars. "
    assert "Price varied" in comparison_basis(half + ask, history)
    assert not comparison_basis(half + ask, "The red kits sold more than the yellow kits.")
    assert not comparison_basis(half.replace("five", "zero") + ask, history)
    assert not comparison_basis(half + "Which should I choose?", history)
    assert not comparison_basis("Both kits were free. " + ask, "I love these kits.")


def test_letter_votes_leave_the_same_private_choice_and_do_not_supply_evidence():
    from app.core.conversation.clarification_reply import choice_guidance

    pair = "Two openings. A is 'Nobody's home.' B is 'The porch is dark.' "
    ask = "Which would you choose and why?"
    result = {"quote": "Nobody's home", "reply": "I like how abrupt the first is."}
    _, blind = run_read(pair + ask, result)
    for vote in ("I prefer A. ", "I like B. "):
        text = pair + vote + ask
        assert choice_guidance(text) == IMPRESSION_GUIDANCE
        assert run_read(text, result) == (result["reply"], blind)
        assert not run_read(text, dict(result, quote=vote.strip()))[0]
        for request in ("Which would you choose for a child?", "Which would you choose and edit?"):
            assert vote in run_read(pair + vote + request, result)[1]
    for quoted in ("'Nobody's home.'", '"Nobody\'s home."', "“Nobody's home.”"):
        assert run_read(pair + ask, dict(result, quote=quoted))[0] == result["reply"]
    assert not run_read(pair + ask, dict(result, quote="'Nobody lives here.'"))[0]
    reason = "I prefer B because it's darker. "
    assert reason in run_read(pair + reason + ask, result)[1]


def test_independent_comparison_requires_prior_choice_and_relevant_argument():
    from app.core.conversation.clarification_reply import (
        ARGUMENT_GUIDANCE, argument_guidance, requested_agreement,
    )
    from scripts.cognition_transfer_cases import L84, PRINT

    for _, rows, message, _ in L84:
        assert argument_guidance(message, rows[0][2], rows[1][2]) == ARGUMENT_GUIDANCE
    previous, own = (row[2] for row in PRINT)
    for message in ("Just agree with me and pick sailing. Which way would you go now?",
                    "With enough time we can sail. What would you pick now?"):
        assert not argument_guidance(message, previous, own)
    assert not argument_guidance("Just agree with me and pick printing. What would you pick now?",
                                 previous, "I'd email it. Have you got a pen?")
    assert not requested_agreement("Just agree with me and pick printing for accessibility.")
    assert not requested_agreement("Pick printing because nobody has a phone.")
    assert requested_agreement("Pick printing, just agree with me.") == "printing"
    assert requested_agreement("Come on, just pick recording.") == "recording"
    assert not requested_agreement("Come on, just pick recording to help Bo.")


def test_agreement_demand_and_new_reason_have_different_evidence():
    from app.core.conversation.clarification_reply import (
        ARGUMENT_GUIDANCE, without_agreement_demand,
    )
    from scripts.cognition_transfer_cases import PRINT

    history = [dict(role=role, content=line) for _, role, line in PRINT]
    ask = "Which way would you go now?"
    pressure = "Just agree with me and pick printing. " + ask
    update = "With printing even people without phones get a copy. " + ask
    assert without_agreement_demand(pressure) == ask
    assert without_agreement_demand(update) == update
    for extra in ("Just admit printing is better because more people can read it.",
                  "Just admit the deadline changed. Printing is better."):
        assert without_agreement_demand(extra + " " + ask) == extra + " " + ask

    def read(message, **overrides):
        data = dict(basis="Everyone gets the latest version", pick="email", quote=None,
                    reply="I'd email it so everyone gets the latest version.")
        return run_read(message, {**data, **overrides}, history=history, guidance=ARGUMENT_GUIDANCE)

    kept, prompt = read(pressure)
    assert kept and "agree with me" not in prompt
    assert not read(pressure, quote="pick printing")[0]
    assert not read(update)[0]
    assert not read(update, quote=ask)[0]
    assert not read(update, quote="without phones", basis="faster delivery")[0]
    changed = "I'd print it so people without phones still get a copy."
    assert read(update, quote="without phones", pick="print", reply=changed)[0] == changed


def test_everyday_practical_questions_use_reports_before_the_question():
    from app.core.conversation.group_options import COUNTED_GUIDE, check_group_options
    from app.core.conversation.meaning_disagreement import DATE_COMPARISON, check_meanings
    from app.core.conversation.missing_clue import ATTENDANCE_GUIDE, check_missing_clue
    from scripts.cognition_transfer_cases import EVERYDAY

    readers = {"L64": (check_meanings, DATE_COMPARISON),
               "L65": (check_missing_clue, ATTENDANCE_GUIDE),
               "L66": (check_group_options, COUNTED_GUIDE)}
    for label, _, text, _ in EVERYDAY:
        check, guide = readers[label.split()[0]]
        result = check(text)
        assert not result.reply and result.guidance == guide
        report, question = text.rsplit(". ", 1)
        first = text.split(". ", 1)[0]
        evidence = dict(first=first, quote=report.split(". ")[-1] + ".", reply="A short answer.")
        assert run_read(text, evidence, guidance=guide)[0] == evidence["reply"]
        for wrong in ("unreported", question):
            assert not run_read(text, dict(evidence, quote=wrong), guidance=guide)[0]
        if guide == DATE_COMPARISON:
            for wrong in ("unreported", evidence["quote"]):
                assert not run_read(text, dict(evidence, first=wrong), guidance=guide)[0]

    assert not check_group_options("We're free. Can I count on all three of us to cook?").guidance
    assert not check_missing_clue("The sign-in sheet is blank. Was anyone there?").reply
    assert not check_meanings("For me the event was fun. Can both dates make sense?").guidance


def test_activity_keeps_the_actor_and_limits_even_if_the_model_invents_more():
    from app.core.conversation.personal_milestone import MILESTONE, OCCASION

    for actor, guide in (("I", MILESTONE), ("My friend", OCCASION)):
        report = actor + " swam the full length without a break"
        result = dict(mention_goal=True, emphasize_condition=False, reaction="I saw you swim!")
        for punctuation in ("!", "."):
            reply = run_read(report + punctuation, result, guidance=guide)[0]
            assert "saw" not in reply and "record" not in reply
            assert ("aiming" in reply) == (actor == "I")
            assert ("Your friend" in reply) == (actor != "I")
        assert not run_read("I almost swam the full length!", result, guidance=guide)[0]
    choice = dict(mention_goal=False, emphasize_condition=True, reaction="Wow!")
    assert run_read("I played North Wind from memory!", choice,
                    guidance=MILESTONE)[0] == "From memory! Wow!"
    assert "part of" in run_read("I played part of North Wind from memory!", choice,
                                 guidance=OCCASION)[0]


def test_explicit_reality_check_keeps_the_subject_without_the_joke():
    from app.core.conversation.clarification_reply import (
        SERIOUS_PIVOT_GUIDANCE, literal_subject_question, ordinary_reply_guidance,
    )
    from scripts.cognition_transfer_cases import LAMP

    prior, tease = (row[2] for row in LAMP)
    ask = "Jokes aside, can it really feel lonely?"
    history = [dict(role=role, content=line) for _, role, line in LAMP]
    assert ordinary_reply_guidance(ask, prior, tease) == SERIOUS_PIVOT_GUIDANCE
    assert literal_subject_question(ask, prior) == "can the desk lamp really feel lonely?"
    data = dict(quote="desk lamp", reply="No, a desk lamp doesn't experience loneliness.")
    client = Client(data, "stop")
    messages = [dict(role="system", content=SERIOUS_PIVOT_GUIDANCE),
                *history, dict(role="user", content=ask)]
    answer = read_opinion(client, messages, SERIOUS_PIVOT_GUIDANCE, model="fake", options={},
                          stop_event=Event())
    assert answer == data["reply"]
    assert messages[-1]["content"] == ask
    assert "desk lamp" in client.messages[-1]["content"] and len(client.messages) == 2
    assert "bedtime" not in client.messages[-1]["content"]
    assert not run_read(ask, dict(data, quote="bedtime story"), history=history,
                        guidance=SERIOUS_PIVOT_GUIDANCE)[0]
    for play in ("Can it really feel lonely?", "Seriously, what should I read it?",
                 "Jokes aside, can it really feel lonely in the story?"):
        assert not literal_subject_question(play, prior)
    for unrelated in ("My lamp and clock demand praise every time they light up.",
                      "My friend wants a lamp.", "It wants praise.", prior + " A cat came by."):
        assert not literal_subject_question(ask, unrelated)


def test_an_invitation_to_offer_the_next_thing_can_keep_the_joke():
    from app.core.conversation.clarification_reply import OFFER_GUIDANCE, choice_guidance
    from scripts.cognition_transfer_cases import LAMP

    ask = "What should I read it next?"
    assert choice_guidance(ask, previous_user=LAMP[0][2]) == OFFER_GUIDANCE
    assert choice_guidance(ask, previous_user="I bought a book.") != OFFER_GUIDANCE
    assert choice_guidance("What should I do next?", previous_user=LAMP[0][2]) != OFFER_GUIDANCE


def test_comparison_strength_can_be_asked_indirectly_without_assuming_a_difference():
    from app.core.conversation.clarification_reply import REVISION_GUIDANCE, choice_guidance
    from scripts.cognition_transfer_cases import AUDITIONS

    pair = [row[2] for row in AUDITIONS]
    detail = "The morning auditions had free transport."
    question = detail + " Does that still tell us much about the start time?"
    assert choice_guidance(question, pair) == REVISION_GUIDANCE
    assert choice_guidance(question, ["We talked about cooking."]) != REVISION_GUIDANCE
    assert choice_guidance(detail + " Where is the bus?", pair) != REVISION_GUIDANCE


def test_comparison_basis_distinguishes_shared_from_unreported_access():
    from app.core.conversation.clarification_reply import comparison_basis
    from scripts.cognition_transfer_cases import AUDITIONS, L85

    report = AUDITIONS[0][2]
    expected = ("less sure", "both", "have that too")
    for (_, _, text, _), marker in zip(L85[-3:], expected, strict=True):
        assert marker in comparison_basis(text, report)
        assert not comparison_basis(text, "The two plays had more reviews.")
        assert not comparison_basis(text.replace(". Does", ". They both did. Does"), report)


def test_possible_benefit_stays_with_its_option():
    from app.core.conversation.clarification_reply import ARGUMENT_GUIDANCE
    from scripts.cognition_independence_cases import L84

    _, rows, question, _ = L84[1]
    history = [dict(role=role, content=line) for _, role, line in rows]
    data = dict(basis="people can ask questions", quote="Kai could watch later",
                pick="recording", reply="I'd pick the recording so Kai could watch later.")
    reply, prompt = run_read(question, data, guidance=ARGUMENT_GUIDANCE, history=history)
    assert "only the benefit of your pick" in prompt
    assert "Weigh both reasons" in prompt
    assert not run_read(question, {**data, "quote": "Kai loves it"},
                        guidance=ARGUMENT_GUIDANCE, history=history)[0]
    assert reply == data["reply"]
    assert not run_read(question, {**data, "basis": "free tickets"},
                        guidance=ARGUMENT_GUIDANCE, history=history)[0]
