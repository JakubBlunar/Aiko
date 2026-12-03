"""Turn ownership and promotion across the brain search / speaking-window boundary."""
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

from app.core.session.speaking_window_jobs_mixin import SpeakingWindowJobsMixin
from app.llm.search.turn_receipts import SearchReceipts, active_searches, capture


HITS = [{"title": "Gallery", "url": "https://gallery.example", "snippet": "Open on Sundays."}]


def owner(turn):
    return SearchReceipts("test-session", turn)


def host():
    session = SpeakingWindowJobsMixin()
    session.session_key = "test-session"
    session._remember_history = True
    session._settings = SimpleNamespace(search=SimpleNamespace(save_brain_searches=True))
    session._scheduler = Mock()
    session._idle_knowledge = Mock()
    return session


def test_consecutive_turns_and_empty_search_preserve_their_own_ordered_evidence():
    session = host()
    jobs = []
    for turn in ("first", "second"):
        receipts = owner(turn)
        token = active_searches.set(receipts)
        try:
            capture(turn + " gallery", HITS)
            capture(turn + " museum", HITS)
            capture(turn + " missing", [])
        finally:
            active_searches.reset(token)
        session._maybe_schedule_search_distill_job(receipts, "Open on Sundays.")
        jobs.append(session._scheduler.submit.call_args.args[0])
    assert [job.dedupe_key for job in jobs] == [
        "search_knowledge_distill:first", "search_knowledge_distill:second"]
    for job in jobs:
        job.callable(Event())
    calls = session._idle_knowledge.distil_and_store.call_args_list
    assert [call.args[0] for call in calls] == [
        "first gallery", "first museum", "second gallery", "second museum"]
    assert all(call.kwargs["reply"] == "Open on Sundays." for call in calls)


def test_cancel_session_switch_and_disabling_saves_invalidate_jobs():
    session = host()
    receipts = owner("original")
    receipts.searches.append(("gallery hours", HITS))
    session._maybe_schedule_search_distill_job(receipts, "Open Sundays.")
    job = session._scheduler.submit.call_args.args[0]
    stop = Event()
    stop.set()
    job.callable(stop)
    session._remember_history = False
    job.callable(Event())
    session._remember_history = True
    session.session_key = "other"
    job.callable(Event())
    session.session_key = receipts.session
    session._settings.search.save_brain_searches = False
    job.callable(Event())
    session._idle_knowledge.distil_and_store.assert_not_called()


def test_empty_search_and_unowned_evidence_submit_nothing():
    session = host()
    capture("unowned", HITS)
    session._maybe_schedule_search_distill_job(None, "a reply")
    receipts = owner("empty")
    receipts.searches.append(("a question", []))
    session._maybe_schedule_search_distill_job(receipts, "a reply")
    session._scheduler.submit.assert_not_called()


def test_reviewed_answer_limits_promotion_to_the_selected_passage():
    session = host()
    receipts = owner("reviewed")
    other = {**HITS[0], "snippet": "The collection was restored in 1910."}
    receipts.searches.append(("opening hours", [other, *HITS]))
    receipts.answer_sources = frozenset()
    session._maybe_schedule_search_distill_job(receipts, "The opening hours are unknown.")
    session._scheduler.submit.assert_not_called()
    receipts.answer_sources = frozenset([(HITS[0]["url"], HITS[0]["snippet"])])
    session._maybe_schedule_search_distill_job(receipts, "Open on Sundays.")
    session._scheduler.submit.call_args.args[0].callable(Event())
    assert session._idle_knowledge.distil_and_store.call_args.args == ("opening hours", HITS)
    assert receipts.searches[0][1] == [other, *HITS]
