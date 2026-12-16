from contextlib import closing
from threading import Event
from types import SimpleNamespace
import json

import pytest

from app.core.conversation.clarification_reply import (
    SETTLED_GUIDANCE, UNANSWERED_CHOICE_GUIDANCE, WEIGHING_GUIDANCE, weighing_context,
    ANSWER_ONLY_GUIDANCE, answer_only_requested,
    CONNECTION_GUIDANCE, COPY_QUESTION, CURRENT_REPLY_GUIDANCE, PRACTICAL_CHECK_GUIDANCE,
    STORY_GUESS, STORY_PAUSE,
    MISSING_FACT_GUIDANCE, REPORT_GUIDANCE, STORY_REVEAL,
    answered_copy_question, choice_guidance,
    clarification_question, is_clarification_question, ordinary_reply_guidance, report_contract,
)
from app.core.conversation.clock_reading import LOOKUP_GUIDANCE, check_clock
from app.core.conversation.choice_evidence import (
    check_count_choice, clock_comparison, only_arrival_goal,
)
from app.core.conversation.clarification_reply import CONSTRAINED_CHOICE_GUIDANCE
from app.core.conversation.clarification_reply import PLAYFUL_RULE_GUIDANCE, SERIOUS_PIVOT_GUIDANCE
from app.core.infra.chat_database import ChatDatabase
from app.core.conversation.opinion_read import OPINION_CONTRACTS, read_opinion
from app.core.session.prompt_assembler import PromptAssembler
from scripts.choice_chat_replay import COUNTS, DECISIONS, DRAFT, INVITATIONS, MIX, TRAIN_CHOICE
from scripts.opinion_replay import ENVELOPE


@pytest.mark.parametrize(("report", "ask"), [
    ("We expect thirteen to nineteen parcels.", False),
    ("We expect eleven to nineteen parcels.", True),
    ("We expect thirteen to nineteen crates.", True),
])
def test_spoken_counts_use_both_ends_and_the_requested_unit(report, ask):
    question = ("I prefer courier pickup for twelve parcels or more and drop-off otherwise. "
                "Which option should I choose?")
    decision = check_count_choice(question, report)
    if ask:
        assert decision.reply == "Are there 12 parcels or more?"
    else:
        assert "selects 'courier pickup'" in decision.guidance


@pytest.mark.parametrize(("current", "expected"), [
    ("I might take a print or maybe just watch.", UNANSWERED_CHOICE_GUIDANCE),
    ("Part of me wants to go and part of me wants to stay.", UNANSWERED_CHOICE_GUIDANCE),
    ("I've decided to stay. Look at my drawing!", SETTLED_GUIDANCE),
    ("I decided earlier. Now I'm torn between staying and going.", UNANSWERED_CHOICE_GUIDANCE),
    ("I've decided to stay. What else did they say?", ""),
    ('The script says "I am torn between staying and going".', ""),
    ("I'd love to see it.", ""),
])
def test_thinking_aloud_needs_a_choice_and_a_recent_report(current, expected):
    source = "The notice doesn't say whether I can bring it."
    assert weighing_context(current, ("One more thing.", source)) == expected
    assert weighing_context(current, ("One.", "Two.", "Three.", source)) == ""


def test_last_report_can_reopen_or_settle_a_condition():
    current = "I'm torn between walking and driving."
    answered = "The notice doesn't say, but the steward confirmed the road is open."
    open_again = "They confirmed it last week. I haven't checked since the roadworks."
    assert weighing_context(current, (answered, open_again)) == WEIGHING_GUIDANCE
    assert weighing_context(current, (open_again, answered)) == UNANSWERED_CHOICE_GUIDANCE
    assert weighing_context(current, (open_again + " They just confirmed it again.",)
                            ) == WEIGHING_GUIDANCE


@pytest.mark.parametrize("settled", [False, True])
def test_reading_a_choice_preserves_roles_and_checks_the_speakers_words(tmp_path, settled):
    source = "The teacher invited us to bring our own paper."
    current = ("I've decided to stay home. I found a sketch I love!" if settled else
               "I'm torn between bringing my notebook and just watching.")
    guide = SETTLED_GUIDANCE if settled else WEIGHING_GUIDANCE
    path = tmp_path / "persona.txt"
    path.write_text("You are Aiko.", encoding="utf-8")
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        db.add_message("fiction", "user", source)
        db.add_message("fiction", "assistant", "I like the green paper.")
        mid = db.add_message("fiction", "user", current)
        messages, telemetry = PromptAssembler(db, persona_path=path).assemble_with_budget(
            "fiction", current, current_user_message_id=mid, context_window=8192,
            response_budget=300)
    assert telemetry.opinion_guidance == guide
    assert source not in messages[0]["content"]
    assert messages[-1]["content"] == current
    assert len(OPINION_CONTRACTS[guide]) + 2 <= len(guide)

    def read(reference, reply="Lovely!"):
        payload = {"reply": reply, "quote": reference}
        client = SimpleNamespace(
            last_usage=SimpleNamespace(done_reason="stop"),
            chat_stream=lambda *args, **kwargs: [json.dumps(payload)],
        )
        return read_opinion(client, messages, guide, model="test", options={}, stop_event=Event())

    assert read("a sketch I love" if settled else "invited us to bring") == "Lovely!"
    assert read("", reply="") == ""
    assert read("I like the green paper") == ""
    assert read("invited us to bring" if settled else "bringing my notebook") == ""


@pytest.mark.parametrize("text", [
    "What did I say about the noise?",
    "Wait, what did I just tell you about the package?",
    "Do you remember what I mentioned about the trip?",
    "Can you remind me what I said about the color?",
])
def test_direct_report_question_needs_earlier_user_words(text):
    assert ordinary_reply_guidance(text, "It was quite a surprise.") == REPORT_GUIDANCE
    assert ordinary_reply_guidance(text, "", "Was it quiet?") != REPORT_GUIDANCE


def test_report_read_names_the_requested_aspect_within_the_existing_turn_budget():
    assert "about the texture." in report_contract("What did I say regarding the texture?")
    longest = report_contract("What did I tell you about " + "x" * 120 + "?")
    assert len(longest) + 2 <= len(REPORT_GUIDANCE)


@pytest.mark.parametrize("text", [
    "What did you say about the noise?",
    "Translate 'What did I say about the noise?'",
    "What did I say about the noise? Can you help me fix it?",
    "What did I say about the noise? Just the answer.",
    "What did I say about the noise? If you don't remember, say unknown.",
])
def test_report_read_leaves_other_tasks_alone(text):
    assert ordinary_reply_guidance(text, "The cabin was quiet.") != REPORT_GUIDANCE


@pytest.mark.parametrize("request_text", [
    "Does that remind you of anything I mentioned?",
    "How does that relate to what we've discussed?",
    "Does this tie in with something I’ve shared?",
])
def test_invited_connection_uses_the_specific_exchange(request_text):
    assert ordinary_reply_guidance(request_text) == CONNECTION_GUIDANCE


@pytest.mark.parametrize("request_text", [
    "What does this remind you of?",
    "Can you connect to my printer?",
    "How would you translate 'Does that remind you of anything I said?'",
    "What does this pattern mean?",
])
def test_ordinary_answers_leave_the_connection_optional(request_text):
    assert ordinary_reply_guidance(request_text) == CURRENT_REPLY_GUIDANCE


def test_connection_question_keeps_the_source_and_speaker_in_the_turn(tmp_path):
    db = ChatDatabase(tmp_path / "connection.db")
    with closing(db._get_conn()):
        session = "replay:connection"
        detail = "My brother folded an origami crane."
        db.add_message(session, "user", detail)
        db.add_message(session, "assistant", "What color was it?")
        prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt")
        for request_text, guidance in (
            ("Does this paper bird remind you of anything I said?", CONNECTION_GUIDANCE),
            ("I saw a little clay fox in a shop. Does that tie in with anything we talked about?",
             CONNECTION_GUIDANCE),
            ("What is origami?", CURRENT_REPLY_GUIDANCE),
            ("What did I say about my brother?", REPORT_GUIDANCE),
        ):
            messages, info = prompt.assemble_with_budget(
                session, request_text, context_window=8192, response_budget=256)
            assert guidance in messages[0]["content"], messages[0]["content"][-900:]
            assert messages[-3]["role"] == "user"
            assert messages[-3]["content"].endswith(detail)
            assert info.opinion_guidance == ("" if guidance == CURRENT_REPLY_GUIDANCE else guidance)


@pytest.mark.parametrize("text", [
    "What's the total? Just the answer, please.",
    "Just give me the answer. What's the total?",
    "What's the total? Please only tell me the number.",
    "Just the city name: where is it?",
    "Only the result, please. Add the two figures.",
    "How much is left? Reply with the number only.",
    "What time is the train? Give only the time.",
    "What does this mean? No explanation.",
    "I want the sum of B2 through B8. Just the formula.",
])
def test_explicit_answer_only_request(text):
    assert answer_only_requested(text)


@pytest.mark.parametrize("text", [
    "What time is it?", "I'm just curious about the result.",
    "I want more than just the answer.", "Don't give me just the number.",
    "Explain it, not just the answer.", "Just the answer? Actually, explain the steps.",
    "Translate 'just the answer' into French.", "She wrote “Just the answer.”",
    "The title only appeared once.", "Only the name changed.",
    "Which of those did I choose? Just the answer.",
    "Just the answer: Which of those did I choose?",
])
def test_unrequested_or_unresolved_brevity_stays_on_the_ordinary_path(text):
    assert not answer_only_requested(text)


def test_brief_answer_keeps_the_goal_exchange_but_does_not_change_the_next_turn(tmp_path):
    db = ChatDatabase(tmp_path / "short.db")
    with closing(db._get_conn()):
        session = "replay:brief"
        db.add_message(session, "user", "I want help with my spreadsheet.")
        db.add_message(session, "assistant", "What would you like to achieve?")
        prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt")
        request = "I need the total of A2 through A5. Just the formula."
        messages, info = prompt.assemble_with_budget(
            session, request, context_window=8192, response_budget=256)
        assert info.opinion_guidance == ANSWER_ONLY_GUIDANCE
        assert messages[-2]["role"] == "assistant"
        assert messages[-2]["content"].endswith("What would you like to achieve?")
        assert messages[-1]["content"] == request
        db.add_message(session, "user", request)
        db.add_message(session, "assistant", "=SUM(A2:A5)")
        messages, info = prompt.assemble_with_budget(
            session, "How does that work?", context_window=8192, response_budget=256)
        assert info.opinion_guidance != ANSWER_ONLY_GUIDANCE
        assert ANSWER_ONLY_GUIDANCE not in messages[0]["content"]


@pytest.mark.parametrize("text", [
    "What did I call the painting? If you're unsure, just say 'I forget'.",
    "Which shelf was the atlas on? Answer with the number or pass if you don't know.",
    "If you can't remember, say so. Where did I park my bike?",
])
def test_missing_fact_uses_the_speakers_own_fallback(text):
    assert ordinary_reply_guidance(text) == MISSING_FACT_GUIDANCE


@pytest.mark.parametrize("text", [
    "Which one did we choose?",
    "Which day was the workshop? If you don't know, ask me.",
    "What did he mean by “If you're unsure, just say no”?",
    "Which folder was it? If you don't know, please check my notes.",
    "How can you answer if you don't know?",
])
def test_ambiguity_quotes_and_requests_to_check_keep_their_own_route(text):
    assert ordinary_reply_guidance(text) != MISSING_FACT_GUIDANCE


@pytest.mark.parametrize(("previous", "current", "expected"), [
    ("", ENVELOPE, STORY_PAUSE),
    ("", ENVELOPE + " One guess before I tell you!", STORY_GUESS),
    (ENVELOPE, "Go on, take a guess!", STORY_GUESS),
    (ENVELOPE, "You get one guess!", STORY_GUESS),
    ("", ENVELOPE + " Have a guess!", STORY_GUESS),
    ("", "Have a guess!", CURRENT_REPLY_GUIDANCE),
    (ENVELOPE, "You have one guess left in the quiz.", CURRENT_REPLY_GUIDANCE),
    ("Go on, take a guess!", "It was a ticket!", STORY_REVEAL),
    ("", "Guess what? My sister won!", STORY_REVEAL),
    ("", 'You’ll never guess what the note said: “Welcome home!”', STORY_REVEAL),
    ("", "You won’t believe what fell out of my great-aunt’s suitcase.", STORY_PAUSE),
    ("", 'Translate “Guess what?” into Spanish.', CURRENT_REPLY_GUIDANCE),
    ("", ENVELOPE + " Can you help me fix the clasp?", CURRENT_REPLY_GUIDANCE),
    ("", "Guess what this function returns.", CURRENT_REPLY_GUIDANCE),
    ("", "You won't believe how happy she was!", CURRENT_REPLY_GUIDANCE),
    ("", "You won't believe what a night we had!", CURRENT_REPLY_GUIDANCE),
    (ENVELOPE, "How do I fix the clasp?", CURRENT_REPLY_GUIDANCE),
    ("Guess what? My sister won!", "It was raining at work.", CURRENT_REPLY_GUIDANCE),
])
def test_storyteller_keeps_the_floor_until_they_guess_or_reveal(previous, current, expected):
    assert ordinary_reply_guidance(current, previous) == expected


def test_story_contracts_fit_their_reserved_prompt_space():
    from app.core.conversation.opinion_read import OPINION_CONTRACTS

    for guidance in (STORY_PAUSE, STORY_GUESS, STORY_REVEAL):
        assert len(OPINION_CONTRACTS[guidance]) + 2 <= len(guidance)


def test_a_story_already_in_progress_can_pause_invite_a_guess_or_reveal():
    from scripts.story_answer_replay import cases

    for case, ending in cases():
        earlier, question = [line for _, line in case.history]
        kind = case.name.split("_")[1]
        expected = {"guess": STORY_GUESS, "reveal": STORY_REVEAL}.get(kind, STORY_PAUSE)
        assert ordinary_reply_guidance(case.message, earlier, question) == expected
        if ending:
            assert ordinary_reply_guidance(ending[0], case.message, "Go on.") == STORY_REVEAL
    assert ordinary_reply_guidance("I wrote a note and then...", "What?", "And?") != STORY_PAUSE
    assert ordinary_reply_guidance('Translate "Want to guess?"') != STORY_GUESS


def test_pointing_something_out_is_not_always_a_request_for_instructions():
    from app.core.conversation.personal_milestone import SHARED_SIGHT, SIGHT_QUESTION
    from scripts.sharing_a_first_replay import cases

    for case, _ in cases():
        guide = ordinary_reply_guidance(case.message)
        assert (guide == SHARED_SIGHT) == (case.expected in ("delight", "quiet"))
        assert (guide == SIGHT_QUESTION) == (case.expected == "question")
    for line in ("Look, the first sunflower! Is it mine?", "Look, the first step is easy?",
                 "Look, my first bowl! How should I glaze it?"):
        assert ordinary_reply_guidance(line) not in (SHARED_SIGHT, SIGHT_QUESTION)


def test_practical_pick_is_for_this_goal_and_these_alternatives():
    from app.core.conversation.clarification_reply import PURPOSE_PICK
    from scripts.personal_history_replay import routes, seating

    for case, question in [*routes(), *seating()]:
        assert (ordinary_reply_guidance(question) == PURPOSE_PICK) == (case.expected != "direct")
    question = "Which do you recommend, the blue desk or the oak desk?"
    assert ordinary_reply_guidance(question) != PURPOSE_PICK
    assert ordinary_reply_guidance("I'd love that. Which one do you own?") != PURPOSE_PICK


def test_finally_can_report_progress_or_just_an_ordinary_activity():
    from app.core.conversation.personal_milestone import EARLIER_BARRIER, ORDINARY_STEP

    news = "I finally visited the gallery."
    for earlier in ("I have been avoiding the gallery.", "I've been putting off gallery visits."):
        assert ordinary_reply_guidance(news, earlier) == EARLIER_BARRIER
    for earlier in ("I've been avoiding errands.", "I usually go to the gallery.", ""):
        assert ordinary_reply_guidance(news, earlier) == ORDINARY_STEP
    for other in ("I finally visited the gallery. What's next?", "I finally visited but left.",
                  "I finally got bad news.", 'She said "I finally visited the gallery."'):
        assert ordinary_reply_guidance(other) not in (ORDINARY_STEP, EARLIER_BARRIER)


def test_only_a_request_to_recall_the_speakers_own_taste_checks_the_original():
    from app.core.conversation.clarification_reply import PREFERENCE_CHECK

    for ask in ("Red or blue? Do you remember which I prefer?",
                "Tea or juice? Have I told you which one I like?"):
        assert ordinary_reply_guidance(ask) == PREFERENCE_CHECK
    for other in ("Red or blue? Which do you prefer?", 'Red or blue? "Which do I like?"',
                  "Do I need to pick one?"):
        assert ordinary_reply_guidance(other) != PREFERENCE_CHECK


def test_recovery_question_has_a_specific_clarification_and_can_be_answered():
    for question in (DRAFT, MIX):
        assert "[[clarify:restore_copy]]" in choice_guidance(question)
    assert clarification_question("[[clarify:restore_copy]]") == COPY_QUESTION
    assert is_clarification_question(COPY_QUESTION)


def test_general_choices_and_unrelated_turns():
    assert "restore_copy" not in choice_guidance("Should I use cotton or linen?")
    assert choice_guidance("The original canvas was red.") == ""
    assert choice_guidance("I backed up a different file yesterday.") == ""
    assert "different item" in choice_guidance("Correction: the backup was for another model.")


@pytest.mark.parametrize(("prior", "fits"), [
    ("I need to arrive by six for rehearsal.", ("5:20",)),
    ("I need to arrive by half past six for rehearsal.", ("5:20", "6:10")),
    ("I need to arrive by 5:20 for rehearsal.", ("5:20",)),
    ("I need to arrive by five for rehearsal.", ()),
])
def test_choice_clock_order(prior, fits):
    assert clock_comparison(TRAIN_CHOICE, prior).fits == fits


def test_choice_clock_requires_matching_occasion_and_readings():
    deadline = DECISIONS["known_early"][0]
    assert clock_comparison(TRAIN_CHOICE, deadline.replace("rehearsal", "supper")) is None
    assert clock_comparison(TRAIN_CHOICE, deadline.replace("need", "don't need")) is None
    assert clock_comparison(TRAIN_CHOICE.replace("gets in", "leaves"), deadline) is None
    assert clock_comparison(TRAIN_CHOICE.replace("5:20", "5:20 tomorrow"), deadline) is None
    assert clock_comparison(TRAIN_CHOICE.replace("5:20", "12:20"), deadline) is None
    assert clock_comparison("Actually I can arrive by seven. " + TRAIN_CHOICE, deadline) is None
    assert clock_comparison(TRAIN_CHOICE.replace("gets in", "might get in"), deadline) is None


def test_missing_arrival_requires_no_other_answer():
    assert only_arrival_goal(TRAIN_CHOICE, [DECISIONS["missing"][0]])
    for key in ("known_early", "same_choice"):
        assert not only_arrival_goal(TRAIN_CHOICE, [DECISIONS[key][0]])
    assert not only_arrival_goal("We need to arrive by five. " + TRAIN_CHOICE, [])
    assert choice_guidance(TRAIN_CHOICE) == CONSTRAINED_CHOICE_GUIDANCE
    assert choice_guidance("Which train did I take?") == ""


def test_invented_rule_and_practical_pivot_are_separate_turns():
    assert ordinary_reply_guidance("My toaster demands tribute for every slice.") == (
        PLAYFUL_RULE_GUIDANCE)
    assert ordinary_reply_guidance("Jokes aside, how do I clean it?") == SERIOUS_PIVOT_GUIDANCE
    for text in ("My toaster takes two minutes per slice.",
                 "The operator never charges a toll per bicycle.",
                 'Translate "my toaster demands tribute for every slice".'):
        assert ordinary_reply_guidance(text) != PLAYFUL_RULE_GUIDANCE


@pytest.mark.parametrize(("text", "expected"), [
    ("There's a gap in the new frame. What could we check first?", True),
    ("The drawer sticks. What would you try first?", True),
    ("The buckle is stiff. Could that approach work here too?", True),
    ("Would the old cabinet repair help here?", True),
    ("Would my old coat work for the wedding?", False),
    ('Translate "What should I check first?" into Dutch.', False),
    ("What did I try with the buckle?", False),
    ("What should I check first? Then write a list of parts.", False),
])
def test_first_check_guidance_stays_with_a_current_practical_question(text, expected):
    assert (choice_guidance(text) == PRACTICAL_CHECK_GUIDANCE) == expected


def test_serious_request_can_end_a_bit_without_classifying_the_topic():
    assert "first useful step" in ordinary_reply_guidance("Jokes aside, how can I mend the bag?")
    assert ordinary_reply_guidance("Seriously, that bag charges rent.") == CURRENT_REPLY_GUIDANCE


def test_recovery_answer_refers_to_the_preceding_question():
    assert answered_copy_question("Yes, I tested the restore.", COPY_QUESTION)
    assert answered_copy_question("No, just the original.", "Have you verified your backup?")
    assert not answered_copy_question("Yes, I can.", "Can you describe the original?")
    assert not answered_copy_question("The print is blue.", COPY_QUESTION)


def test_choice_preserves_the_users_cutoff_and_unit():
    guidance = choice_guidance("Should I print invitations? I print for 12 guests or fewer.")
    assert "12 guests or fewer" in guidance
    assert "How many guests" in guidance


@pytest.mark.parametrize(("case", "pick"), [
    ("below", "print invitations"), ("edge", "print invitations"),
    ("above", "send digital ones"), ("corrected", "send digital ones"),
    ("inclusive", "courier pickup"), ("fewer", "drop-off"),
])
def test_whole_range_decides_without_requesting_an_exact_count(case, pick):
    prior, choice, _ = COUNTS[case]
    decision = check_count_choice(choice, prior)
    assert f"selects '{pick}'" in decision.guidance
    assert "one short sentence" in decision.guidance
    assert not decision.reply  # Aiko still words the recommendation.


def test_current_range_wins_and_other_units_are_not_converted():
    choice = "We expect eight to ten guests. " + INVITATIONS
    result = check_count_choice(choice, "We expect 12 guests.")
    assert "selects 'print invitations'" in result.guidance
    for case in ("crossing", "other_unit"):
        prior, request, _ = COUNTS[case]
        assert check_count_choice(request, prior).reply == "Are there 10 guests or fewer?"
    assert not check_count_choice(INVITATIONS, "", "We expect 8 guests.").guidance


def test_answer_to_cutoff_does_not_invent_an_exact_count_or_bind_to_another_question():
    question = check_count_choice(INVITATIONS, "We expect 9-12 guests.").reply
    for answer, action in (("Yes.", "Print invitations"), ("No!", "Send digital ones")):
        line = check_count_choice(answer, INVITATIONS, question).reply
        assert line.startswith(action) and "10" not in line and "?" not in line
        for other in ("Are there 11 guests or fewer?", "Are there 10 guests or more?",
                      "Are there 10 tables or fewer?", "Do you like paper?"):
            assert not check_count_choice(answer, INVITATIONS, other).guidance
        assert not check_count_choice(answer, "A different topic.", question).guidance
    assert not check_count_choice("No, the rule changed.", INVITATIONS, question).guidance
    at_limit = check_count_choice("Ten guests.", INVITATIONS, question)
    assert at_limit.reply == "Print invitations, then."
    assert check_count_choice("11", INVITATIONS, question).reply == "Send digital ones, then."
    assert not check_count_choice("Ten tables.", INVITATIONS, question).guidance


def test_identical_actions_do_not_need_a_count():
    choice = INVITATIONS.replace("send digital ones", "print invitations")
    answer = check_count_choice(choice, "We expect 9 to 12 guests.")
    assert "No count is needed" in answer.guidance
    assert not answer.reply


def test_unavailable_answer_keeps_both_branches_without_repeating_the_question():
    prior, choice, _ = COUNTS["unavailable"]
    line = check_count_choice(choice, prior).reply
    assert "10 guests or fewer, print invitations" in line and "Otherwise, send digital" in line
    prior, choice, _ = COUNTS["undecided"]
    question = check_count_choice(choice, prior).reply
    assert question == "Are there 6 copies or more?"
    assert check_count_choice("No.", choice, question).reply == "Your desk printer, then."
    reply = check_count_choice("I don't know yet.", choice, question).reply
    assert "six copies or more" in reply and "your desk printer" in reply and "?" not in reply


@pytest.mark.parametrize("prior", [
    "We have 14 to 8 guests.", "I wish we had 9 guests.", "We might have 8 guests.",
    "We expect 7 guests. That was for another party.", 'Lee said "We expect 7 guests."',
])
def test_unclear_count_stays_in_conversation(prior):
    assert not check_count_choice(INVITATIONS, prior).guidance


def test_personal_pick_yields_to_a_concrete_recovery_question():
    assert "actual alternatives" in choice_guidance("Two poster designs. Which do you prefer?")
    question = ("I have two drafts. Which one would you keep if I permanently replace the "
                "original but want a way back?")
    assert "restore_copy" in choice_guidance(question)


def test_reconsideration_uses_history_and_leaves_unrelated_chat_alone():
    history = ("More people stayed for the second act.",)
    question = "Do you still think the new cast drew a bigger crowd?"
    assert "earlier explanation" in choice_guidance(question, iter(history))
    assert not choice_guidance(question)
    assert not choice_guidance("Do you still think about that evening?", history)
    assert not choice_guidance("I forgot to mention the cast party. Are you coming?", history)


@pytest.mark.parametrize("text", [
    "The ferry leaves at 21:47. What time does it leave?",
    "The notice says 00:32. Is that AM or PM?",
    "Convert 12:00 from a 24-hour clock",
    "The note says 6:15. Is that in the morning?",
])
def test_clock_guidance_depends_on_the_question_and_a_clock_value(text):
    assert check_clock(text).guidance


def test_literal_time_lookup_requires_the_same_event_and_an_unqualified_listing():
    report = "The board says the final shuttle is at 21:05."
    ask = "What time is the final shuttle?"
    assert check_clock("We're outside. " + report + " " + ask).reply == "21:05"
    assert not check_clock(report + " What time is the first shuttle?").reply
    assert not check_clock("If the final shuttle is at 21:05. " + ask).reply
    assert not check_clock(report + " The board was wrong. " + ask).reply


@pytest.mark.parametrize(("source", "answer"), [
    ("00:01", "12:01 AM"), ("13:09", "1:09 PM"), ("23:58", "11:58 PM"),
    ("24-hour listing says 12:00", "12:00 PM"), ("4:25 p.m.", "4:25 PM"),
    ("24-hour clock reads 06:31", "6:31 AM"),
])
def test_a_simple_conversion_preserves_the_local_clock_reading(source, answer):
    assert answer in check_clock("What time is that in 12-hour notation?", [source]).reply


def test_period_requires_evidence_and_more_complex_requests_stay_in_chat():
    assert check_clock("Is 19:06 AM or PM?").reply == "That's 7:06 PM."
    assert check_clock("Is 8:23 AM or PM?").reply == "8:23 alone doesn't specify AM or PM."
    question = "The slip just says '6:15'. Is that AM or PM?"
    assert check_clock(question).reply == "6:15 alone doesn't specify AM or PM."
    assert not check_clock(question, ["It's an evening show."]).reply
    for text in ("Doors at 18:20, music at 19:10. Is that AM or PM?",
                 "Please remind me at 18:20. Is that AM or PM?",
                 "The train leaves at 18:20. What time is that in New York?",
                 "The 12-hour display says 18:20 PM. Is that AM or PM?"):
        assert not check_clock(text).reply


@pytest.mark.parametrize(("text", "prior"), [
    ("What time does the play start?", ""),
    ("That's a beautiful poster. Who drew it?", "The play begins at 19:45."),
    ("At 18:15 I wrote a scene about the morning.", ""),
    ("What time does it start?", "The score was 28:94."),
    ("At 16:20 I am drawing. Do you like the sketch?", ""),
    ("The stopwatch reads 18:15. Is that AM or PM?", ""),
    ("The train leaves at 18:20. What time is that in New York?", ""),
])
def test_clock_guidance_stays_out_of_unrelated_turns(text, prior):
    assert not check_clock(text, [prior]).guidance


def test_followup_uses_the_clock_guidance_in_ordinary_prompt_assembly(tmp_path):
    path = tmp_path / "persona.txt"
    path.write_text("You are a friendly companion.", encoding="utf-8")
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        db.add_message("fiction", "user", "The doors open at 17:10 and the music starts at 19:40.")
        db.add_message("fiction", "assistant", "I love a good opening number.")
        assembler = PromptAssembler(db, persona_path=path)
        for question, expected in (("What time does the music start?", True),
                                   ("Do you like the poster?", False)):
            mid = db.add_message("fiction", "user", question)
            messages, _ = assembler.assemble_with_budget(
                "fiction", question, current_user_message_id=mid,
                context_window=8192, response_budget=200)
            assert (LOOKUP_GUIDANCE in messages[0]["content"]) == expected
            assert messages[-1]["content"] == question
        question = "The last tram departs at 23:08. What time is that in 12-hour notation?"
        mid = db.add_message("fiction", "user", question)
        _, telemetry = assembler.assemble_with_budget(
            "fiction", question, current_user_message_id=mid,
            context_window=8192, response_budget=200)
        assert telemetry.practical_reply_kind == "clock_reading"
        assert telemetry.decision_reply == "That's 11:08 PM."


@pytest.mark.parametrize("current,previous", [
    ("Translate 'Nell sent a photo' into French.", ""),
    ("Please rewrite the letter I sent.", ""),
    ("Who took the bus?", "Nell forwarded me a photo."),
    ("Nell forwarded me a photo. Who took the bus?", ""),
    ("Who wrote the song?", "Nell forwarded me a photo."),
    ("I might make dinner.", ""),
    ("We got lost looking for the map.", ""),
    ("It started raining!", "Nell forwarded me a photo."),
])
def test_shared_items_leave_unrelated_news_and_requests_alone(current, previous):
    assert ordinary_reply_guidance(current, previous) == CURRENT_REPLY_GUIDANCE


def test_credit_can_follow_a_handoff_without_a_catalogued_item_name():
    from app.core.conversation.shared_item import SHARED_CREDIT, SHARED_NEWS

    story = "Uma passed along a stencil for the lanterns."
    assert ordinary_reply_guidance(story) == SHARED_NEWS
    assert ordinary_reply_guidance("Who designed it?", story) == SHARED_CREDIT


@pytest.mark.parametrize("report", [
    "I saw a blue bicycle.", "We came across some old postcards.",
    "I rented a canoe.", "I tried on a linen jacket.", "I bought a teapot for myself.",
])
def test_item_encounters_distinguish_news_from_an_ownership_question(report):
    from app.core.conversation.shared_item import ITEM_ENCOUNTER, ITEM_OWNERSHIP

    assert ordinary_reply_guidance(report) == ITEM_ENCOUNTER
    assert ordinary_reply_guidance("Is it mine?", report) == ITEM_OWNERSHIP
    assert ordinary_reply_guidance(report + " Who owns it?") == ITEM_OWNERSHIP
    assert ordinary_reply_guidance("What's the weather like?", report) == CURRENT_REPLY_GUIDANCE


@pytest.mark.parametrize("request_text", [
    "Translate 'I saw a vase. Is it mine?' into French.",
    "I saw a bird. What kind is it?",
    "Please summarize what I saw at the market.",
    "I saw a painting. Describe the composition.",
])
def test_sightings_leave_other_tasks_alone(request_text):
    assert ordinary_reply_guidance(request_text) == CURRENT_REPLY_GUIDANCE
