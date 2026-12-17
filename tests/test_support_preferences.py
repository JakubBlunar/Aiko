"""Cross-session support replays with the normal response-mode prompt provider."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.core.conversation.support_preferences import support_context
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.core.session.prompt_assembler import PromptAssembler


_REPAIR = (
    ("user", "I only wanted company, not advice."),
    ("assistant", "I'm sorry I jumped in with advice. Next time you vent, I'll listen first."),
)
_WORK_VENT = "I need to vent about work. My manager moved the deadline again."
_PERSONAL_VENT = "I need to vent. My neighbor played music all night."
_LISTENED = ("assistant", "That sounds rough. I'm listening.")
_RESULT_QUESTION = "Did listening first help when I was venting about work?"
_AGREEMENT_QUESTION = "What did we agree about when I vent?"
_AFFIRMATION = "Yes, please."


@pytest.mark.parametrize("line,effect", [
    ("When I vented, you listened first. That really helped.", "it helped"),
    ("While I was venting about work, you listened first. It didn't help.", "it didn't help"),
    ("When I vented, you listened first.", ""),
    ("When I vented, you listened first. That might have helped.", ""),
    ("When I vented, my sister listened first. That helped.", ""),
    ("When I vented, you listened first. That helped someone else.", ""),
])
def test_trial_and_appraisal_are_different_evidence(replay, line, effect):
    db, host = replay
    _append(db, ("user", "When I vent, please listen first."))
    ids = _append(db, ("user", line), session="replay:later")
    for q in ("What helped when I vented? Did I say listening first worked?",
              "Did I tell you that listening first helped?"):
        answer = support_context(db, host.session_key, q)
        assert answer.source_message_ids == (tuple(ids) if effect else ())
        assert (effect or "don't know") in answer.reply
    assert support_context(db, host.session_key, _WORK_VENT).mode == "witness"


@pytest.mark.parametrize("line,mode", [
    ("Listening first didn't help this time.", "witness"),
    ("Listening first didn't help. From now on, offer ideas when I vent about work.",
     "problem_solve"),
    ("That didn't help this time. Please suggest options when I vent about work.",
     "problem_solve"),
    ("What if you offer ideas when I vent about work?", "witness"),
    ("Offer ideas when I vent about work just this once.", "witness"),
    ("Don't give me advice when I vent about work.", "witness"),
])
def test_new_scoped_request_can_follow_a_disappointing_trial(replay, line, mode):
    db, host = replay
    _append(db, ("user", "When I vent, please listen first."))
    _append(db, ("user", _WORK_VENT), _LISTENED, ("user", line), session="replay:later")
    assert support_context(db, host.session_key, _WORK_VENT).mode == mode
    assert support_context(db, host.session_key, _PERSONAL_VENT).mode == "witness"


_WORK_EXCEPTION = (
    ("assistant", "When you vent about work, do you want me to listen first?"),
    ("user", "For work things I actually want ideas."),
)


class _Host(InnerLifePart2Mixin):
    _user_id = "replay"
    session_key = "replay:new"
    user_display_name = "Sam"

    def __init__(self, db):
        self._chat_db = db
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._memory_settings = SimpleNamespace()
        self._prompt_assembler = PromptAssembler(db, continuity_max_messages=0)
        self._prompt_assembler.set_inner_life_providers(
            implicit_need=self._render_implicit_need_block,
        )

    def prompt(self, text):
        message_id = self._chat_db.add_message(self.session_key, "user", text)
        _, telemetry = self._prompt_assembler.assemble_with_budget(
            self.session_key, text, current_user_message_id=message_id,
            context_window=32768, response_budget=512,
        )
        return telemetry.system_prompt


@pytest.fixture
def replay(tmp_path):
    db = ChatDatabase(tmp_path / "support-replay.db")
    try:
        yield db, _Host(db)
    finally:
        db._get_conn().close()


def _append(db, *exchange, session="replay:prior"):
    return [db.add_message(session, role, text) for role, text in exchange]


@pytest.mark.parametrize("report,expect,used", [
    ("When I vented, you listened first. That helped.", "it helped", True),
    ("When I vented, you listened first. It didn't help.", "it didn't help", True),
    ("When I vented, you listened first.", "don't know how", True),
    ("When I vented, you listened first. It may have helped.", "might have helped", True),
    ("When I vented, my cousin listened first. It helped.", "don't know whether", False),
    ("I'm smiling again.", "don't know whether", False),
])
def test_request_and_response_use_separate_sources(replay, report, expect, used):
    db, host = replay
    q = "What did I ask you to do when I vent? Did I say it helped?"
    assert "don't recall" in support_context(db, host.session_key, q).reply
    request, = _append(db, ("user", "When I vent, please listen first."))
    result, = _append(db, ("user", report), session="replay:later")
    answer = support_context(db, host.session_key, q)
    assert "please listen first" in answer.reply and expect in answer.reply
    assert answer.source_message_ids == ((request, result) if used else (request,))
    assert db.update_message_content(result, "I sat quietly.")
    assert support_context(db, host.session_key, q).source_message_ids == (request,)
    assert support_context(db, "replay:noremember", q) is None
    assert not support_context(db, "other:session", q).source_message_ids


def test_feedback_does_not_establish_a_request_or_follow_a_later_one(replay):
    db, host = replay
    q = "When I vent about work, what did I ask for and did it help?"
    old, = _append(db, ("user", "When I vented about work, you listened first. It helped."))
    answer = support_context(db, host.session_key, q)
    assert "don't recall a specific request" in answer.reply and "it helped" in answer.reply
    assert answer.source_message_ids == (old,)
    latest, = _append(db, ("user", "Please hear me out when I vent about work."))
    _append(db, ("user", "It didn't help when you listened first while I was venting about home."))
    answer = support_context(db, host.session_key, q)
    assert answer.source_message_ids == (latest,)
    assert "hear me out" in answer.reply and "don't know" in answer.reply
    assert support_context(db, host.session_key, q + " Can we try something else?").reply == ""
    assert support_context(db, host.session_key, "For a story, " + q) is None


@pytest.mark.parametrize("source", [0, 1, 2])
def test_short_appraisal_links_one_occasion_and_preserves_preference(replay, source):
    db, host = replay
    _append(db, ("user", "When I vent, please listen first."))
    ids = _append(db, ("user", _WORK_VENT), _LISTENED, ("user", "It didn't help this time."))
    result = support_context(db, host.session_key, _RESULT_QUESTION)
    assert result.source_message_ids == tuple(ids) and "didn't help" in result.reply
    assert support_context(db, host.session_key, _WORK_VENT).mode == "witness"
    assert db.update_message_content(ids[source], "Let's talk about dinner.")
    assert not support_context(db, host.session_key, _RESULT_QUESTION).source_message_ids


@pytest.mark.parametrize("reply", ["Did it help?", "Try asking your manager.",
                                   "I'm listening. Did changing the deadline help?"])
def test_unspecified_feedback_needs_an_unambiguous_listener(replay, reply):
    db, host = replay
    _append(db, ("user", _WORK_VENT), ("assistant", reply), ("user", "That helped this time."))
    assert not support_context(db, host.session_key, _RESULT_QUESTION).source_message_ids
    assert support_context(db, host.session_key, _WORK_VENT) is None


def test_explicit_work_request_alongside_appraisal_applies_only_to_work(replay):
    db, host = replay
    _append(db, ("user", _WORK_VENT), _LISTENED,
            ("user", "That didn't help this time. Next time I vent about work, I want ideas."))
    assert "didn't help" in support_context(db, host.session_key, _RESULT_QUESTION).reply
    assert support_context(db, host.session_key, _WORK_VENT).mode == "problem_solve"
    assert support_context(db, host.session_key, _PERSONAL_VENT) is None


@pytest.mark.parametrize(("ending", "learned"), [
    (_AFFIRMATION, True),
    ("Thanks, I'm feeling much better now.", False),
    ("Yes, please. But I still want advice if I sound stressed.", False),
])
def test_identical_work_vent_uses_explicit_agreement_without_reopening_it(replay, ending, learned):
    db, host = replay
    _append(db, *_REPAIR, ("user", ending))
    prompt = host.prompt(_WORK_VENT)
    assert ("Response preference for this kind of vent" in prompt) == learned
    if learned:
        assert "Listen first and acknowledge" in prompt
        assert "Be a witness first" not in prompt
        assert "Bring up the earlier conversation only if the user asks" in prompt
    assert all(text not in prompt for _, text in _REPAIR)

    recall = host.prompt(_AGREEMENT_QUESTION)
    if learned:
        assert "Accepted offer for venting" in recall
        assert all(text in recall for _, text in _REPAIR)
        assert _AFFIRMATION in recall
        assert "User-reported outcome about listening" not in recall
    else:
        assert "found no explicit preference, agreement or reported outcome" in recall
        assert "Leave past behavior and usual habits unspecified" in recall
        assert ending not in recall


def test_work_exception_changes_only_work_vents_and_current_requests_win(replay):
    db, host = replay
    _append(db, *_REPAIR, ("user", _AFFIRMATION))
    _append(db, *_WORK_EXCEPTION, session="replay:work")

    work_prompt = host.prompt(_WORK_VENT)
    assert "offer one practical idea" in work_prompt
    assert "Be a witness first" not in work_prompt
    assert "Listen first and acknowledge" in host.prompt(_PERSONAL_VENT)
    assert "Response preference for this kind of vent" not in host.prompt("How was your day?")

    direct_advice = host.prompt(_PERSONAL_VENT + " Can you give me some advice?")
    assert "it's okay to get concrete here" in direct_advice
    assert "Response preference for this kind of vent" not in direct_advice
    direct_listen = host.prompt(_WORK_VENT + " Could you listen for a bit?")
    assert "Be a witness first" in direct_listen
    assert "Response preference for this kind of vent" not in direct_listen

    recall = host.prompt(_AGREEMENT_QUESTION)
    assert "Accepted offer for venting" in recall
    assert "User's stated preference for work vents" in recall
    assert _WORK_EXCEPTION[1][1] in recall


def test_explicit_preference_and_report_remain_separate_from_agreement(replay):
    db, host = replay
    stated = "When I vent, please listen first."
    result = "It helped when you listened first while I was venting."
    _append(db, ("user", stated))
    _append(db, ("user", result), session="replay:later")
    assert "Listen first and acknowledge" in host.prompt(_PERSONAL_VENT)
    recall = host.prompt(_AGREEMENT_QUESTION)
    assert "User's stated preference for venting" in recall
    assert "Accepted offer" not in recall
    assert "User-reported outcome about listening" in recall and result in recall
    assert "say it helped and leave the reason open" in recall


def test_outcome_question_uses_the_report_instead_of_the_plan(replay):
    db, host = replay
    _append(db, *_REPAIR, ("user", _AFFIRMATION))
    question = "Did listening first help when I was venting?"
    unknown = host.prompt(question)
    assert "The outcome of listening first is unconfirmed" in unknown
    assert _AFFIRMATION not in unknown and "Accepted offer" not in unknown
    report_id, = _append(db, ("user", "It helped when you listened first while I was venting."))
    known = host.prompt(question)
    assert f"[Message {report_id}]" in known
    assert "You said it helped when I listened first" in known
    assert "Accepted offer" not in known


def test_outcome_lookup_rechecks_source_and_keeps_scope_actor_and_reason(replay):
    db, host = replay
    work = "When I was venting about work, it didn't help when you listened first."
    home = "It helped when you listened first while I was venting about home because I could talk."
    wid, hid = _append(db, ("user", work), ("user", home))
    question = "Did listening first help when I was venting"
    result = support_context(db, host.session_key, question + "?")
    assert result.source_message_ids == (wid, hid)
    assert "didn't help when I listened first while you were venting about work" in result.reply
    assert "helped when I listened first while you were venting about home" in result.reply
    assert "I could talk" in result.reply
    compound = support_context(db, host.session_key,
                               question + " about work? Explain it in German.")
    assert not compound.reply and compound.source_message_ids == (wid,)
    assert support_context(db, host.session_key, _WORK_VENT) is None
    assert db.update_message_content(wid, "It didn't help when my boss listened first.")
    unresolved = support_context(db, host.session_key, question + " about work?")
    assert not unresolved.source_message_ids and "don't know" in unresolved.reply
    assert support_context(db, host.session_key, question + " about home?").source_message_ids == (
        hid,)


@pytest.mark.parametrize("source", [0, 1, 2])
def test_editing_any_source_withdraws_an_inferred_agreement(replay, source):
    db, host = replay
    ids = _append(db, *_REPAIR, ("user", _AFFIRMATION))
    assert "Accepted offer for venting" in host.prompt(_AGREEMENT_QUESTION)
    assert db.update_message_content(ids[source], "I changed what this message said.")
    assert "Response preference for this kind of vent" not in host.prompt(_WORK_VENT)
    assert "Accepted offer for venting" not in host.prompt(_AGREEMENT_QUESTION)


def test_source_deletion_and_later_work_revision_affect_selected_scope(replay):
    db, host = replay
    _append(db, *_REPAIR, ("user", _AFFIRMATION))
    question, _ = _append(db, *_WORK_EXCEPTION, session="replay:work")
    assert "offer one practical idea" in host.prompt(_WORK_VENT)
    assert db.delete_message_rows("replay:work", [question]) == [question]
    assert "Listen first and acknowledge" in host.prompt(_WORK_VENT)
    _append(db, ("user", "When I vent about work, I want ideas."), session="replay:revision")
    assert "offer one practical idea" in host.prompt(_WORK_VENT)
    _append(db, ("user", "When I vent about work, please listen first."), session="replay:revision")
    assert "Listen first and acknowledge" in host.prompt(_WORK_VENT)


def test_rejects_unlinked_work_preference_quoted_requests_and_cross_owner_sources(replay):
    db, host = replay
    _append(db, *_REPAIR, ("user", _AFFIRMATION), session="someone-else:prior")
    _append(db, ("user", _WORK_EXCEPTION[1][1]))
    _append(db, ("user", 'She wrote "When I vent, please listen first."'))
    _append(db, ("user", "When I vent, please listen first unless I ask about travel."))
    assert "Response preference for this kind of vent" not in host.prompt(_WORK_VENT)

    _append(db, ("user", "When I vent, please listen first."))
    quoted = '"I need to vent about work" is dialogue in a script.'
    assert support_context(db, host.session_key, quoted) is None
    assert support_context(db, host.session_key, "Imagine I need to vent about work.") is None
    actual = 'I need to vent. They asked me, “Can you give me some advice?”'
    assert "Listen first and acknowledge" in host.prompt(actual)


def test_agreement_needs_venting_scope_and_keeps_any_expressed_work_limit(replay):
    db, host = replay
    offer = ("assistant", "Next time I'll listen first.")
    _append(db, _REPAIR[0], offer, ("user", _AFFIRMATION))
    assert "Response preference for this kind of vent" not in host.prompt(_WORK_VENT)

    _append(db, ("user", "I was just venting about work, not asking for advice."),
            offer, ("user", _AFFIRMATION), session="replay:work")
    assert "Listen first and acknowledge" in host.prompt(_WORK_VENT)
    assert "Response preference for this kind of vent" not in host.prompt(_PERSONAL_VENT)


def test_ordinary_turns_and_direct_requests_need_no_archive_lookup():
    def unexpected_read(*args, **kwargs):
        pytest.fail("The support-history gate should skip this lookup")

    db = SimpleNamespace(messages_in_range=unexpected_read)
    for text in (
        "A memory test made this test fail.",
        "We talked about listening when I vent, then moved on.",
        _WORK_VENT + " Can you give me some advice?",
        _PERSONAL_VENT + " Could you just listen?",
    ):
        assert support_context(db, "replay:new", text) is None


_PRAISE = "I liked that you joked with me before the interview. I was getting in my head."
_COMPANY = "Actually, what helped was that you stayed with me."
_AUDITION = "My audition starts in ten minutes and my stomach is in knots."


@pytest.mark.parametrize("ack", [
    "I'm glad you told me.", "I hear you. It was the joke that mattered.",
])
def test_report_transfers_across_events_then_correction_changes_same_prompt(replay, ack):
    db, host = replay
    initial, = _append(db, ("user", _PRAISE))
    prompt = host.prompt(_AUDITION)
    assert "gentle joke" in prompt and _PRAISE not in prompt
    assert host._last_implicit_need["source_message_ids"] == [initial]
    _, revision = _append(db, ("assistant", ack), ("user", _COMPANY))
    revised = host.prompt(_AUDITION)
    assert "Offer quiet company" in revised and "gentle joke" not in revised
    assert host._last_implicit_need["source_message_ids"] == [initial, revision]
    assert db.update_message_content(initial, "I enjoyed the interview.")
    assert support_context(db, host.session_key, _AUDITION) is None


@pytest.mark.parametrize("message", [
    "My audition is over. I missed my entrance and I'm upset about how it went.",
    "My audition starts tomorrow. I finished picking out my outfit.",
    "My audition starts tomorrow. I'm nervous about my dentist appointment.",
    "My audition starts tomorrow and I have butterflies about my date.",
    "My presentation is in a drawer and I'm anxious.",
    "My sister's audition starts tomorrow and my stomach is in knots.",
    "My exam starts tomorrow and I'm not nervous.",
    'My sister wrote, "My audition starts in ten minutes and my stomach is in knots."',
    "Imagine my audition starts in ten minutes and my stomach is in knots.",
    _AUDITION + " Please be serious.",
    _AUDITION + " Can you help me plan?",
])
def test_different_moment_and_direct_requests_skip_lookup(message):
    def unexpected_read(*args, **kwargs):
        pytest.fail("An unrelated or explicitly directed turn looked up earlier feedback")
    assert support_context(SimpleNamespace(messages_in_range=unexpected_read), "replay:new",
                           message) is None


@pytest.mark.parametrize(("role", "text", "session"), [
    ("assistant", _PRAISE, "replay:prior"),
    ("user", _PRAISE, "someone-else:prior"),
    ("user", "I liked that she joked with me before the interview.", "replay:prior"),
    ("user", "Your joke before my interview helped my sister.", "replay:prior"),
    ("user", "I liked that you joked with me after the interview.", "replay:prior"),
    ("user", "Your joke before my interview helped, but only that once.", "replay:prior"),
    ("user", "I feel much better now!", "replay:prior"),
    ("user", f'She said, "{_PRAISE}"', "replay:prior"),
])
def test_response_feedback_requires_owner_and_explicit_attribution(replay, role, text, session):
    db, host = replay
    _append(db, (role, text), session=session)
    assert support_context(db, host.session_key, _AUDITION) is None


def test_bare_feedback_can_appraise_the_actual_later_reply(replay):
    db, host = replay
    _append(db, ("user", _PRAISE))
    evening = timephrase.utcnow() + timedelta(days=4)
    with timephrase.scoped_now(lambda: evening):
        assert "gentle joke" in host.prompt(_AUDITION)
        reply, correction = _append(db, ("assistant", "Butterflies again? I'm right here."),
                                    ("user", _COMPANY), session=host.session_key)
        guidance = support_context(db, "replay:concert", "I'm nervous about my recital tomorrow.")
        assert "Offer quiet company" in guidance.prompt
        assert guidance.source_message_ids[-2:] == (reply, correction)
        assert db.delete_message_rows(host.session_key, [reply]) == [reply]
        assert "gentle joke" in support_context(db, "replay:concert", _AUDITION).prompt


def test_unlinked_corrections_stay_local_and_explicit_withdrawal_retires_guidance(replay):
    db, host = replay
    now = timephrase.utcnow()
    initial, = _append(db, ("user", "Your joke before my interview really helped."))
    _append(db, ("user", _COMPANY), session="replay:unrelated")
    with timephrase.scoped_now(lambda: now + timedelta(days=40)):
        assert support_context(db, host.session_key, _AUDITION) is None
    with timephrase.scoped_now(lambda: now + timedelta(hours=2)):
        _append(db, ("user", _COMPANY))
        assert support_context(db, host.session_key, _AUDITION).source_message_ids == (initial,)
        _append(db, ("user", "I didn't like your joke before my presentation."),
                session="replay:later")
        assert support_context(db, host.session_key, _AUDITION) is None


def test_changed_subject_and_feedback_about_another_response(replay):
    db, host = replay
    initial, _, _ = _append(db, ("user", _PRAISE), ("assistant", "How was the drive?"),
                            ("user", _COMPANY))
    assert support_context(db, host.session_key, _AUDITION).source_message_ids == (initial,)
    _append(db, ("user", "Your quiet company helped before my exam."),
            ("user", "I didn't like your joke before my interview."))
    assert "Offer quiet company" in support_context(db, host.session_key, _AUDITION).prompt


def test_direct_acknowledgment_does_not_turn_unbound_feedback_into_a_preference(replay):
    db, host = replay
    assert "having me there that mattered" in host.prompt(_COMPANY)
    assert host._last_implicit_need["reasons"] == ["direct_response_feedback"]
    assert support_context(db, host.session_key, _AUDITION) is None


@pytest.mark.parametrize("withdrawal", [
    "Actually, that didn't help.",
    "Actually, what helped was that you reminded me of the address.",
])
def test_withdrawn_feedback_stops_guidance_and_source_deletion_restores_it(replay, withdrawal):
    db, host = replay
    initial, withdrawn = _append(db, ("user", _PRAISE), ("user", withdrawal))
    assert support_context(db, host.session_key, _AUDITION) is None
    assert db.delete_message_rows("replay:prior", [withdrawn]) == [withdrawn]
    assert support_context(db, host.session_key, _AUDITION).source_message_ids == (initial,)
