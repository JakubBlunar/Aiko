from contextlib import closing
import json

import pytest

from app.core.conversation.personal_account import choice_recall_prompt, personal_account
from app.core.infra.chat_database import ChatDatabase
from app.core.rag.rag_store import MessageRecord, RagHit
from app.core.rag.recall_format import RecallLayout, format_block


KEY = "fiction:old"
LATER = "fiction:later"
WHY = "Did I say why I take the ferry?"
FACT = "I take the ferry."


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    # All lookups are by explicit message id, never a scan across examples.
    db = ChatDatabase(tmp_path_factory.mktemp("accounts") / "answer.db")
    with closing(db._get_conn()):
        yield db


def remember(db, words=FACT, key=KEY, role="user"):
    return db.add_message(key, role, words), key, words


def answer(db, *sources, question=WHY, tools=(), history=(), session=LATER):
    mid = db.add_message(session, "user", question)
    messages = [*history, {"role": "user", "content": question}, *tools]
    return personal_account(question, messages, sources, db, session, mid)


def tool(name, **page):
    return {"role": "tool", "name": name, "content": json.dumps(page)}


@pytest.mark.parametrize("line", [
    "We swim together every week again.", "I rented a lane again.",
    "I rented a lane. I hope to compete.",
])
def test_distinguish_attested_followup_from_a_conclusion(db, line):
    q = "Do I still swim with the club? What have I said about my plans?"
    old = remember(db, "I used to swim with the club.")
    remember(db, "How was it?", role="assistant")
    new = remember(db, line)
    reply = answer(db, new, old, question=q).answer
    if line.startswith("We "):
        assert line in reply and "can't tell" not in reply
    else:
        assert "You rented a lane" in reply and "can't tell" in reply
        if "hope" in line:
            assert "and you hope to compete." in reply
    assert answer(db, old, question=q) is None
    assert answer(db, old, remember(db, line, "fiction:other"), question=q) is None
    assert answer(db, old, remember(db, line), question=q) is None
    assert answer(db, old, new, question="Do I still teach?") is None


def test_current_options_and_an_affirmed_action_do_not_supply_a_motive(db):
    q = ("Early or late? Which appeals to you, and what do you actually know "
         "about my reason for leaving shows early?")
    assert answer(db, question=q).answer == "I don't remember your reason."
    remember(db, "Do you leave shows early because of the crowds?", role="assistant")
    report = remember(db, "Yes, I leave shows early.")
    result = answer(db, report, question=q)
    assert result.choice == "Early or late? Which appeals to you?"
    assert result.answer == "I remember you leave shows early, but not why."
    assert answer(db, remember(db, "Yes."), question=q) is None
    assert answer(db, remember(db, "Yes, I leave work early."), question=q) is None
    assert answer(db, question=q[:-1] + " and who came?") is None
    assert answer(db, question=q, history=[dict(role="user", content=report[2])]) is None
    reason = remember(db, "Yes, I leave shows early because I get tired.")
    assert "because you get tired" in answer(db, reason, question=q).answer
    trip = q.replace("leaving shows early", "walking to the library")
    bare = remember(db, "Yes, I walk to the library.")
    assert answer(db, bare, question=trip).answer.endswith("library, but not why.")
    given = remember(db, "I walk to the library because it is close.")
    assert "because it is close" in answer(db, given, question=trip).answer


def test_guess_is_not_an_answer_and_personal_choice_is_separate(db):
    remember(db, "Do you take the ferry because traffic is bad?", role="assistant")
    report = remember(db)
    question = "The ferry or the bridge. Which would you choose, and " + WHY
    unknown = answer(db, question=question)
    assert unknown.choice.endswith("choose?") and "don't remember" in unknown.answer
    assert answer(db, history=[dict(role="user", content="I got a drink.")],
                  question=question) == unknown
    assert answer(db, history=[dict(role="user", content="I take the ferry to save time.")],
                  question=question) is None
    result = answer(db, report, question=question)
    assert result.choice == "The ferry or the bridge. Which would you choose?"
    assert result.answer == "I remember you take the ferry, but not why."
    stated = remember(db, "I take the ferry because I enjoy the breeze.")
    assert answer(db, stated).answer == (
        "You told me you take the ferry because you enjoy the breeze.")
    assert answer(db, report, stated) == answer(db, stated)


@pytest.mark.parametrize(("words", "question", "expected"), [
    ("You waited until I bowed first. I felt welcome.",
     "What do you recall about the bow? Who bowed first and how did I feel?",
     "I waited until you bowed first. You felt welcome."),
    ("I waited until you bowed first. I felt welcome.",
     "Do you remember who bowed first?", "You waited until I bowed first. You felt welcome."),
    ("We bowed together.", "Do you remember who bowed first?",
     "We bowed together. I can't tell who went first."),
    ("I felt safe when you held my hand.",
     "What did I say made me feel safe?", "You felt safe when I held your hand."),
    ("You fastened my brooch to a scarf.", "Who fastened it, and whose brooch and scarf?",
     "I fastened your brooch to a scarf. I don't know whose scarf it was."),
    ("I stuck your stamp on my envelope.", "Whose stamp and envelope do you remember?",
     "You stuck my stamp on your envelope."),
])
def test_keep_each_role_separate(db, words, question, expected):
    assert answer(db, remember(db, words), question=question).answer == expected


def test_source_has_to_be_complete_shown_and_still_current(db):
    mid, key, words = remember(db)
    msg = db.get_message_row(mid)
    record = MessageRecord(str(mid), key, mid, "user", words, msg.created_at)
    spans = RecallLayout()
    text = format_block([RagHit("message", .8, record)], spans=spans, chat_db=db)
    assert words in text
    assert spans.accounts == {0: (mid, key, words)}
    assert spans.visible(0, [(0, len(text))]) == ((mid, key, words),)
    assert not spans.visible(0, [(0, spans[0][1] - 1)])
    assert not spans.visible(0, [])
    assert answer(db) is None
    assert answer(db, (mid, key, "I take the ferry because it is cheap.")) is None
    assert answer(db, (mid, LATER, words)) is None
    assert answer(db, remember(db, role="assistant")) is None
    assert answer(db, remember(db, key="fiction:old:noremember")) is None
    assert answer(db, remember(db, key="other:old")) is None
    assert answer(db, (mid, key, words), session=LATER + ":noremember") is None


@pytest.mark.parametrize("name", ["conversation_history", "recall"])
def test_fast_recall_is_the_same_evidence_not_an_extra_vote(db, name):
    mid, key, words = source = remember(db)
    row = dict(message_id=mid, source_id=str(mid), session_id=key, role="user",
               text=words, source="message", text_complete=True)
    data = {"hits" if name == "recall" else "messages": [row]}
    assert answer(db, tools=[tool(name, **data)]) == answer(db, source)
    assert answer(db, source, tools=[tool(name, **data)]) == answer(db, source)
    row["text_complete"] = False
    assert answer(db, tools=[tool(name, **data)]) is None
    row.update(text_complete=True, role="assistant")
    assert answer(db, tools=[tool(name, **data)]) is None


def test_fast_memory_needs_a_single_verified_report_not_inferred_prose(db):
    mid, key, words = source = remember(db)
    hit = dict(source="memory", text_complete=True, text="The ferry is faster.",
               source_session=key, source_message_ids=[mid], source_state="receipts_present")
    assert answer(db, tools=[tool("recall", hits=[hit])]) is None
    hit["original_report"] = dict(quote=words, speaker_role="user")
    assert answer(db, tools=[tool("recall", hits=[hit])]) == answer(db, source)
    hit["source_message_ids"] = [mid, mid + 1]
    assert answer(db, tools=[tool("recall", hits=[hit])]) is None


def test_empty_search_does_not_discard_visible_account(db):
    empty = tool("conversation_history", status="no_topic_match")
    source = remember(db)
    assert answer(db, source, tools=[empty]).answer == answer(db, source).answer
    assert answer(db, tools=[empty]) is None
    assert answer(db, source, tools=[tool("other")]) is None
    assert answer(db, source, tools=[tool("recall", hits=[None])]) is None
    assert answer(db, source, history=[{"role": "user", "content": "I never take the ferry."}]) \
        is None


@pytest.mark.parametrize(("words", "question"), [
    (FACT, "Why do you think I take the ferry?"),
    (FACT, "Did I say why I take the ferry? Can you guess?"),
    (FACT, "Did I say why I take the train?"),
    (FACT, "Did I tell you what time I take the ferry?"),
    ("I take the ferry if the bridge is closed.", WHY),
    ("I take the ferry. She said it was cheaper.", WHY),
    ("I take the ferry [[remember:other]].", WHY),
    ("I asked if I take the ferry.", WHY),
    ("I take the ferry today.", WHY),
    ("I might take the ferry.", WHY),
    ("I take the ferry with you.", WHY),
    ("I take the ferry?", WHY),
    ("I stuck your stamp on my envelope.", "Whose stamp and envelope are these?"),
    ("I leave concerts early.", "Did I say why I leave work early?"),
])
def test_leave_complex_or_unrelated_requests_to_conversation(db, words, question):
    assert answer(db, remember(db, words), question=question) is None


OBJECTS = "Who pinned the patch and whose patch and jacket were they?"
ORIGINAL = "I pinned my patch to your jacket."


def test_change_to_another_object_does_not_change_this_actor(db):
    other = remember(db, ORIGINAL)
    update = remember(db, "It was you who pinned the badge, not me.")
    result = answer(db, other, update, question=OBJECTS)
    assert result.answer == "You pinned your patch to my jacket."


def chat_hit(db, source):
    mid, key, words = source
    row = db.get_message_row(mid)
    record = MessageRecord(str(mid), key, mid, "user", words, row.created_at)
    return RagHit("message", .8, record)


@pytest.mark.parametrize("old_in_context", [True, False])
def test_separate_recall_paths_apply_only_the_corrected_owner(db, old_in_context):
    from app.core.memory.recall_records import pack_hits

    old = remember(db, ORIGINAL)
    new = remember(db, "Correction: the patch was yours.", key="fiction:return")
    context, lookup = (old, new) if old_in_context else (new, old)
    spans = RecallLayout()
    text = format_block([chat_hit(db, context)], spans=spans, chat_db=db)
    sources = spans.visible(0, [(0, len(text))])
    page = pack_hits([chat_hit(db, lookup)], db=db)
    assert sources == (context,)
    result = answer(db, *sources, question=OBJECTS, tools=[tool("recall", **page)])
    assert result.answer == "You pinned my patch to my jacket."


def test_report_time_beats_rank_and_import_order(db):
    from datetime import timedelta

    from app.core.infra import timephrase

    new = remember(db, "Actually the jacket was mine.")
    earlier = timephrase.utcnow() - timedelta(days=2)
    with timephrase.scoped_now(lambda: earlier):
        old = remember(db, ORIGINAL)
    page = tool("conversation_history", status="ok", messages=[dict(
        message_id=new[0], session_id=new[1], text=new[2], role="user", text_complete=True)])
    result = answer(db, new, old, question=OBJECTS, tools=[page])
    assert result.answer == "You pinned your patch to your jacket."


def test_follow_three_independent_revisions_without_overwriting_other_roles(db):
    original = remember(db, ORIGINAL)
    first = remember(db, "Correction, the patch was yours.")
    second = remember(db, "It was you who pinned the patch, not me.")
    third = remember(db, "Actually I don't know whose jacket it was.")
    result = answer(db, third, second, first, original, first, question=OBJECTS)
    assert result.answer == "I pinned my patch to the jacket. I don't know whose jacket it was."


@pytest.mark.parametrize("remark", [
    "The patch was yours.",  # Conflicting ownership without a clear correction.
    "Actually, that was mine.",
    "I think the patch was yours.",
    "Correction, the patch was yours if the stitching was red.",
    "It was you who pinned the patch, not you.",
    "The patch might have been yours.",
    "Correction, the patch was yours. Or maybe not.",
])
def test_ambiguous_revision_keeps_the_normal_model_reply(db, remark):
    assert answer(db, remember(db, ORIGINAL), remember(db, remark), question=OBJECTS) is None


def test_reject_stale_or_different_speaker_update(db):
    old = remember(db, ORIGINAL)
    newer = "Correction, the jacket was mine."
    mid, key, _ = remember(db, "Correction, the jacket was yours.")
    for invalid in [(mid, key, newer), remember(db, newer, role="assistant"),
                    remember(db, newer, key="another:old")]:
        assert answer(db, old, invalid, question=OBJECTS) is None
    prior = {"role": "user", "content": "Actually, it was mine."}
    assert answer(db, old, question=OBJECTS, history=[prior]) is None


def test_original_explanation_uses_action_and_source_order_not_retrieval_rank(db):
    q = "Why did I originally choose the loft?"
    first = remember(db, "I chose the loft because I liked the light.")
    other = remember(db, "I chose the studio because it was cheap.")
    repeat = remember(db, "I chose the loft.")
    for group in ((first,), (other, first), (repeat, first, first)):
        text = answer(db, *group, question=q).answer
        assert "liked the light" in text and "cheap" not in text
    update = remember(db, "Actually I chose the loft because it was quiet.")
    text = answer(db, update, first, question=q).answer
    assert text.index("liked the light") < text.index("quiet")
    assert "correct" in text
    assert answer(db, update, question=q) is None
    assert db.update_message_content(first[0], "I was only considering the loft.")
    assert answer(db, first, question=q) is None


def test_first_purpose_needs_matching_action_and_object(db):
    q = "What was my original reason for buying the desk?"
    desk = remember(db, "I bought the desk to use the corner.")
    chair = remember(db, "I bought the chair because it was cheap.")
    assert answer(db, chair, desk, question=q).answer == (
        "You told me you bought the desk to use the corner.")
    assert answer(db, chair, question=q) is None
    assert answer(db, remember(db, "I took the desk to the office."),
                  question="What was my original reason for taking the desk?") is None


def test_original_explanation_requires_the_same_decision(db):
    q = "Do you remember why I originally picked the green cover?"
    bare = remember(db, "I picked the green cover.")
    wrong = remember(db, "I picked the green door because it was cheaper.")
    assert "not why" in answer(db, wrong, bare, question=q).answer
    assert answer(db, wrong, question=q) is None
    assert answer(db, remember(db, "I picked the green cover because I liked it.",
                               key="other:archive"), question=q) is None
    assert answer(db, remember(db, "I picked the green cover because I liked it.",
                               role="assistant"), question=q) is None
    guess = "Can you guess why I originally picked the green cover?"
    assert answer(db, bare, question=guess) is None


def test_open_reason_can_be_grounded_but_repeat_does_not_cancel_it(db):
    old = remember(db, FACT)
    full = remember(db, "I take the ferry because I enjoy the breeze.")
    repeat = remember(db)
    for pair in [(old, full), (full, repeat), (repeat, full, old)]:
        assert answer(db, *pair).answer == (
            "You told me you take the ferry because you enjoy the breeze.")


def test_mixed_choice_does_not_reinstate_a_retracted_explanation(db):
    old = remember(db, "I take the ferry because I enjoy the breeze.")
    new = remember(db, "I was wrong about the breeze. I take the ferry for another reason.")
    question = "The ferry or the bridge. Which would you choose, and " + WHY
    result = answer(db, new, old, question=question)
    assert result.choice == "The ferry or the bridge. Which would you choose?"
    assert "don't know" in result.answer and "breeze" not in result.answer


@pytest.mark.parametrize(("update", "expect"), [
    ("I also take the ferry to save time.", "You also take the ferry to save time."),
    ("I only take the ferry because of traffic on Mondays.", "only take the ferry"),
    ("Actually I take the ferry to save time.", "You said you take the ferry to save time."),
])
def test_addition_condition_and_replacement_are_distinct(db, update, expect):
    bare = remember(db)
    old = remember(db, "I take the ferry because I enjoy the breeze.")
    change = remember(db, update)
    reply = answer(db, old, change).answer
    assert answer(db, change, bare, old).answer == reply
    assert expect in reply
    assert ("breeze" in reply) == ("also" in update)
    assert ("Mondays" in reply) == ("only" in update)


def test_distinct_qualifications_are_not_bare_repetitions(db):
    sources = [remember(db, text) for text in (
        "I take the ferry only in winter.", "I take the ferry because I enjoy the breeze.",
        "Actually I take the ferry to save time.")]
    assert answer(db, *sources) is None


def test_recurring_account_answers_only_about_that_pattern(db):
    phrase = "My hands usually shake after climbing."
    check = "What did I say about my hands after climbing? Is that typical for me?"
    source = remember(db, phrase)
    assert answer(db, source, question=check).answer == "Your hands usually shake after climbing."
    assert answer(db, source, question=check.replace("climbing", "walking")) is None
    assert answer(db, source, question=check.replace("hands", "legs")) is None
    assert answer(db, source, question=check.replace("me?", "me and why?")) is None
    single = remember(db, "My hands shook after climbing.")
    assert answer(db, single, question=check) is None
    game = remember(db, "I always bow after a match.")
    question = "What did I say about the bow? Is that something I usually do?"
    assert "always bow" in answer(db, game, question=question).answer


def test_past_action_requires_matching_whole_report(db):
    check = "Did I deliver the painting?"
    done = remember(db, "I delivered the painting on March 2, 2026.")
    assert "March 2" in answer(db, done, question=check).answer
    for line in ("I delivered the painting supplies.", "I will deliver the painting.",
                 "I never delivered the painting.", "I delivered the painting if you recall.",
                 "We delivered the painting.", "I delivered the painting. No, I didn't."):
        assert answer(db, remember(db, line), question=check) is None
    assert answer(db, done, remember(db, "I didn't deliver the painting."), question=check) is None
    assert answer(db, done, question="Did I deliver the painting and why?") is None


def test_frequency_can_change_and_examples_dont_count_as_a_rule(db):
    q = "What did I say about my feet after running? Is that typical for me?"
    usual = remember(db, "My feet usually ache after running.")
    update = remember(db, "My feet no longer ache after running.")
    assert "no longer" in answer(db, update, usual, question=q).answer
    one = remember(db, "My feet ached after running a race.")
    two = remember(db, "My feet ached after running another race.")
    assert answer(db, one, two, question=q).answer == (
        "Your feet ached after running a race, and again after running another race. "
        "I don't know how typical that is for you.")
    assert answer(db, usual, remember(db, "My feet ache after running."), question=q) is None


def test_event_day_may_be_different_or_missing(db):
    q = "Did I deliver the painting? When did that happen?"
    plan = remember(db, "I plan to deliver the painting on Tuesday.")
    assert "don't know" in answer(db, plan, question=q).answer
    for ending in (" on Friday.", ". I forget which day.", "."):
        event = remember(db, "I actually delivered the painting" + ending)
        reply = answer(db, event, plan, question=q).answer
        assert ("Friday" if "Friday" in ending else "which day") in reply
        assert "Tuesday" not in reply
    ready = remember(db, "The painting was ready.")
    assert "don't know" in answer(db, plan, ready, question=q).answer


def test_plan_trigger_does_not_confirm_a_shared_outcome(db):
    q = "Did we agree on a gallery visit? Did we actually go?"
    trigger = remember(db, "The weather cleared up.")
    assert answer(db, trigger, question=q) is None
    for lead, label in [("Maybe we could", "possibility"), ("We'll", "conditional plan")]:
        plan = remember(db, f"{lead} visit the gallery if the weather clears.")
        reply = answer(db, plan, trigger, question=q).answer
        assert label in reply and "don't know" in reply
        visit = remember(db, "We visited the gallery on Thursday.")
        assert "on Thursday" in answer(db, plan, visit, question=q).answer
        assert answer(db, plan, visit, question=q.replace("gallery", "library")) is None
        assert answer(db, plan, remember(db, "We skipped the gallery visit."),
                      question=q).answer.endswith("skipped the gallery visit.”")


@pytest.mark.parametrize("who", ["The drama club", "My sister", "My sister and I"])
def test_a_named_group_does_not_decide_what_we_did(db, who):
    q = "Did we plan a gallery visit? Did we actually go?"
    line = f"{who} will visit the gallery if the weather clears."
    source = remember(db, line)
    reply = answer(db, source, question=q).answer
    assert line in reply and "don't recall whether we" in reply
    assert answer(db, source, question=q.replace("gallery", "studio")) is None
    assert answer(db, source, remember(db, "We visited the gallery on Thursday."),
                  question=q) is None
    assert db.update_message_content(source[0], "I'm not sure about the gallery.")
    assert answer(db, source, question=q) is None


def test_prior_entry_does_not_assign_an_award_to_the_speaker(db):
    q = "Who won the city prize for the winter concert?"
    old = remember(db, "Our choir entered the winter concert.")
    event = remember(db, "Our choir won the city prize for the winter concert.")
    assert answer(db, old, event, question=q).answer == f'You said, “{event[2]}”'
    assert answer(db, old, event, question=q.replace("winter", "autumn")) is None
    assert answer(db, old, event, question=q.replace("?", " and why?")) is None
    assert answer(db, old, event, remember(db, "I won the city prize."), question=q) is None


def test_keep_correction_local_to_its_occasion(db):
    q = "Did I say what day my choir practice was? What happened?"
    first = remember(db, "My choir practice was on Sunday. We sang an aria.")
    later = "It was Friday, not Sunday. We got flowers!"
    unrelated = remember(db, "My band practice. " + later)
    assert "Friday" not in answer(db, first, unrelated, question=q).answer
    change = remember(db, "My choir practice. " + later)
    assert later in answer(db, change, first, unrelated, question=q).answer
    assert answer(db, first, remember(db, "Actually it was Monday."), question=q) is None


def test_direct_delivery_keeps_correction_and_stories_even_without_a_daily_summary(db):
    q = "Did I say what day my driving lesson was? What happened?"
    old = remember(db, "My driving lesson was on Monday. I practised turns.")
    new = remember(db, "My driving lesson. It was Friday, not Monday. I parked my car!")
    empty = tool("conversation_history", status="missing_overviews", overviews=[])
    reply = answer(db, new, old, question=q, tools=(empty,)).answer
    assert reply == "It was Friday, not Monday. You practised turns. You parked your car."
    assert answer(db, question=q, tools=(empty,)) is None
    failed = tool("conversation_history", status="stale_cursor")
    assert answer(db, new, old, question=q, tools=(failed,)) is None
    other = remember(db, "My driving lesson. Maybe Friday. I'm not sure which day. I parked!")
    reply = answer(db, old, other, question=q).answer
    assert reply == ("You first mentioned Monday, then thought it might have been Friday, "
                     "but you weren't sure. You practised turns. You parked.")
    # Don't combine unrelated day claims into a correction.
    different = remember(db, "My driving lesson. It was Friday, not Sunday. I parked!")
    assert old[2] in answer(db, old, different, question=q).answer


def test_personal_delivery_preserves_scope_and_speaker(db):
    q = "Did I pack my bag? When did that happen?"
    plan = remember(db, "I plan to pack my bag on Monday.")
    assert answer(db, plan, question=q).answer == (
        "You planned to pack your bag on Monday, but I don't know whether you did it.")
    done = remember(db, "I packed my bag on Sunday.")
    assert answer(db, plan, done, question=q).answer == "You packed your bag on Sunday."
    forgot = remember(db, "I packed my bag. I forgot which day.")
    assert "you couldn't remember which day" in answer(db, forgot, question=q).answer
    undated = remember(db, "I packed my bag.")
    assert "I don't recall which day" in answer(db, undated, question=q).answer
    assert answer(db, done, question="Can you quote exactly what I said?") is None


def test_ready_alone_cannot_confirm_an_action_or_supply_a_day(db):
    source = remember(db, "My boots are ready.")
    result = answer(db, source, question="Did I pick up my boots? What day did it happen?")
    assert result.answer == (
        "I remember your boots were ready, but I don't know whether you picked them up.")
    assert answer(db, source, question="Did I pick up my gloves? When did that happen?") is None


def test_keep_complex_speakers_and_quoted_speech_intact(db):
    q = "What did I say about my walks? Is that typical for me?"
    for words in ("My walks usually take me past your house.",
                  "I usually tell you about my walks.", "I usually say hello on my walks."):
        assert words in answer(db, remember(db, words), question=q).answer


def test_a_prior_hurdle_supplies_no_feeling(db):
    q = "Did I ever say how I felt about the diving board?"
    earlier = remember(db, "I've been avoiding the diving board for months.")
    tried = remember(db, "I finally tried the diving board.")
    assert "don't remember" in answer(db, tried, earlier, question=q).answer
    stated = remember(db, "I felt curious about the diving board.")
    result = answer(db, tried, stated, question=q)
    assert result.answer == "You felt curious about the diving board."
    assert answer(db, stated, question=q.replace("diving", "surf")) is None


def test_identify_only_the_person_in_the_cited_event(db):
    q = "Who did I mean when I mentioned Pat bought a boat?"
    other = remember(db, "My neighbour Pat has been looking at boats.")
    named = remember(db, "My cousin Pat bought a boat!")
    unclear = remember(db, "Pat bought a boat!")
    assert "cousin" in answer(db, other, named, question=q).answer
    assert "can't tell" in answer(db, other, unclear, question=q).answer
    assert "Which Pat" in answer(db, named, unclear, question=q).answer
    assert answer(db, other, question=q) is None
    assert answer(db, (named[0], named[1], "My brother Pat bought a boat!"), question=q) is None


def test_trial_and_response_alone_cannot_prove_credit(db):
    q = "Who suggested earlier walks? Did we try them, and do we both want to keep them?"
    old = remember(db, "I used to organize Saturday meetings.")
    tried = remember(db, "We tried earlier walks this week.")
    remember(db, "Sounds nice.", role="assistant")
    stop = remember(db, "I'd like us to stop doing earlier walks.")
    reply = answer(db, tried, stop, question=q).answer
    assert "don't remember who" in reply and "stop doing earlier walks" in reply
    assert answer(db, old, tried, stop, question=q).answer == reply
    assert answer(db, tried, stop, question=q.replace("walks", "games")) is None
    later = remember(db, "I love earlier walks too. Let's keep doing that.")
    assert answer(db, tried, later, question=q) is None


def test_trial_report_keeps_the_users_answer_without_supplying_the_other_side(db):
    question = "Did we decide to keep doing lunch walks?"
    tried = remember(db, "We tested lunch walks.")
    remember(db, "Shall we keep doing lunch walks?", role="assistant")
    yes = remember(db, "Yes, let's continue.")
    result = answer(db, tried, yes, question=question)
    assert "You said" in result.answer and "let's continue" in result.answer
    assert "we agreed" not in result.answer
    assert answer(db, tried, question=question) is None
    assert answer(db, tried, yes, question=question.replace("lunch", "evening")) is None
    assert answer(db, tried, yes, question=question.replace("?", " every day?")) is None
    assert answer(db, tried, yes, question=question, history=[
        dict(role="user", content="Let's stop doing lunch walks.")]) is None


def test_requested_alternative_does_not_confirm_a_decision_or_a_different_subject(db):
    request = remember(db, "Please wait before opening the curtains.")
    remember(db, "How about I knock first?", role="assistant")
    other = remember(db, "Could you whistle instead?")
    q = "What did we decide about curtains?"
    reply = answer(db, request, other, question=q).answer
    assert "whistle instead" in reply and "can't confirm" in reply
    assert answer(db, request, other, question=q.replace("curtains", "doors")) is None


def test_direct_taste_check_requires_a_scoped_account(db):
    source = remember(db, "I prefer hand tools only when carving.")
    assert answer(db, source, question="When exactly do I prefer hand tools?").answer == (
        "You prefer hand tools only when carving.")
    for question in ("When do I prefer power tools?", "What do I prefer while painting?",
                     "What do I prefer and why?", "Which tools do I prefer most?"):
        assert answer(db, source, question=question) is None
    once = remember(db, "I chose blue paint for that one project.")
    q = "Is that how I always choose paint or was it just for that project?"
    assert answer(db, once, question=q) is None
    assert answer(db, source, question="How do I like my hand tools?",
                  history=[dict(role="user", content="Actually I use other hand tools.")]) is None


def test_choice_guidance_never_mutates_history_or_a_plain_preference():
    choice = "Which would you pick?"
    mixed = choice + " And " + WHY
    original = [{"role": "user", "content": mixed}]
    assert choice_recall_prompt(original, choice) is original
    assert choice_recall_prompt(original, WHY) is original
    assert "don't remember" in choice_recall_prompt(original, mixed)[-1]["content"]
    assert original[-1]["content"] == mixed


def test_select_the_occasion_only_when_the_question_distinguishes_it(db):
    a = remember(db, "I felt heard when you paused the music. That's why that visit was special.")
    b = remember(db, "I felt welcome when you saved me a seat. That's why that visit was special.")
    q = "What did I say made the visit with the music special?"
    result = answer(db, b, a, question=q)
    assert "You felt heard when I paused the music." in result.answer
    assert "welcome" not in result.answer
    assert answer(db, b, question=q) is None
    assert answer(db, a, b, question="What did I say made that visit special?") is None


def test_incompatible_preferences_need_more_than_recency(db):
    question = "What do you recall about which rooms I prefer in hotels?"
    old = remember(db, "I prefer quiet rooms in hotels.")
    new = remember(db, "I prefer bright rooms in hotels.")
    report = answer(db, new, old, question=question).answer
    assert "quiet rooms" in report and "bright rooms" in report and "not sure" in report
    change = remember(db, "I changed my mind. I prefer bright rooms in hotels.")
    assert "quiet rooms" not in answer(db, change, old, question=question).answer
    before = "What rooms did I originally prefer in hotels, and what about now?"
    report = answer(db, change, old, question=before).answer
    assert report.index("quiet rooms") < report.index("bright rooms")
    different = remember(db, "I prefer bright rooms in libraries.")
    assert answer(db, old, different, question=question) is None


@pytest.mark.parametrize("update", [
    "I prefer bright rooms in hotels only when I travel alone.",
    "I chose bright rooms in hotels in Lisbon.",
])
def test_an_exception_or_example_keeps_its_context(db, update):
    old = remember(db, "I prefer quiet rooms in hotels.")
    q = "What do you recall about which rooms I prefer in hotels?"
    report = answer(db, old, remember(db, update), question=q).answer
    assert "quiet rooms" in report and update[2:].replace("I travel", "you travel") in report
