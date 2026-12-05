"""J7 — gift / promise-kept signals must reach the moment scheduler.

Regression guard for the ordering bug where the relationship-axes updater
cleared ``_last_turn_gift_received`` / ``_last_turn_promise_kept`` before
``_maybe_schedule_moment_llm_job`` read them off ``self``, so giving Aiko a
gift or keeping a promise could never seed a shared moment. The fix passes
the signals in as explicit kwargs; these tests pin that contract.
"""
from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import Mock

from app.core.relationship.shared_moment_extractor import MomentDetector, shared_first_report
from app.core.session.speaking_window_jobs_mixin import SpeakingWindowJobsMixin
from app.core.session.world_mixin import WorldMixin


class _StubDetector:
    def __init__(self) -> None:
        self.should_run_kwargs: dict[str, Any] | None = None

    def should_run_llm(self, **kwargs: Any) -> bool:
        self.should_run_kwargs = kwargs
        # Block the actual job submission — we only care about the signals.
        return False


class _StubScheduler:
    def __init__(self) -> None:
        self.submitted: list[Any] = []

    def submit(self, job: Any) -> None:
        self.submitted.append(job)


class _Host(SpeakingWindowJobsMixin):
    """Minimal host exposing only what the scheduler method touches."""

    def __init__(self) -> None:
        self._moment_detector = _StubDetector()
        self._scheduler = _StubScheduler()
        self.session_key = "user::sess"
        self._last_turn_gift_received = False
        self._last_turn_promise_kept = False

    class _DB:
        def get_messages(self, *_a: Any, **_k: Any) -> list[Any]:
            return []

    _chat_db = _DB()


class MomentSignalForwardingTests(unittest.TestCase):
    def _run(self, **kwargs: Any) -> dict[str, Any]:
        host = _Host()
        host._maybe_schedule_moment_llm_job(
            user_text="hi",
            assistant_text="hey",
            raw_assistant_text="hey",
            milestone=None,
            **kwargs,
        )
        assert host._moment_detector.should_run_kwargs is not None
        return host._moment_detector.should_run_kwargs

    def test_gift_signal_forwarded(self) -> None:
        seen = self._run(gift_signal=True)
        self.assertTrue(seen["gift_signal"])
        self.assertFalse(seen["promise_kept_signal"])

    def test_promise_signal_forwarded(self) -> None:
        seen = self._run(promise_kept_signal=True)
        self.assertTrue(seen["promise_kept_signal"])
        self.assertFalse(seen["gift_signal"])

    def test_defaults_false_when_not_passed(self) -> None:
        seen = self._run()
        self.assertFalse(seen["gift_signal"])
        self.assertFalse(seen["promise_kept_signal"])

    def test_user_feedback_can_open_review_without_an_assistant_reaction(self) -> None:
        host = _Host()
        for text, expected in (
            ("I really like when you hum while we pack up.", True),
            ("You forgot the wave before rehearsal.", True),
            ("I still did not get my little send-off.", True),
            ("The conductor forgot her baton.", False),
            ("Time for our rehearsal.", False),
        ):
            host._maybe_schedule_moment_llm_job(
                user_text=text, assistant_text="Okay", raw_assistant_text="Okay", milestone=None,
            )
            self.assertEqual(host._moment_detector.should_run_kwargs["feedback_signal"], expected)

    def test_does_not_read_instance_flags(self) -> None:
        # Even if the (already-cleared) instance flags are False, an
        # explicit True kwarg must win — proving the scheduler no longer
        # depends on the instance-flag clearing order.
        host = _Host()
        host._last_turn_gift_received = False
        host._maybe_schedule_moment_llm_job(
            user_text="hi",
            assistant_text="hey",
            raw_assistant_text="hey",
            milestone=None,
            gift_signal=True,
        )
        assert host._moment_detector.should_run_kwargs is not None
        self.assertTrue(host._moment_detector.should_run_kwargs["gift_signal"])

    def test_completed_joint_report_and_its_neighbours(self) -> None:
        for text, expected in (
            ("We finally finished our first duet together!", True),
            ("What a ride! You and I built a boat together for the first time.", True),
            ("We might have made our first quilt together.", False),
            ("If we finished our first duet together, would it count?", False),
            ("We played our first duet together?", False),
            ('The note says "We played our first duet together."', False),
            ("We played our usual duet together.", False),
            ("We played our first duet together again.", False),
            ("My cousins played their first duet together.", False),
        ):
            with self.subTest(text=text):
                self.assertEqual(shared_first_report(text), expected)

    def test_count_screen_once_through_queue_worker_and_listing(self) -> None:
        host = _Host()
        detector = MomentDetector(ollama=Mock(), model="test", min_turn_gap=1)
        host._moment_detector = detector
        def turn(reaction, raw):
            detector.notify_user_turn()
            host._maybe_schedule_moment_llm_job(user_text="Hello", assistant_text="Hi",
                raw_assistant_text=raw, resolved_reaction=reaction, milestone=None)

        turn("neutral", "Hi")
        turn("excited", "Hi")
        host._scheduler.submitted[0].callable(None)
        turn("neutral", "[[reaction:tender]] Hi")
        stats = WorldMixin.list_shared_moments(host)["detector_stats"]
        self.assertEqual(len(host._scheduler.submitted), 1)
        self.assertEqual([stats[k] for k in (
            "screen_no_signal", "screen_eligible", "screen_throttled", "screen_reaction",
            "llm_scheduled", "llm_returned_null", "llm_persisted")], [1, 1, 1, 2, 1, 1, 0])


if __name__ == "__main__":
    unittest.main()
