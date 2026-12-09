"""K47 — question/share balance (stop interviewing).

Three layers:

1. The pure helpers in ``app.core.conversation.question_balance``
   (``is_question_turn`` / ``compute_ratio`` / ``should_suppress`` /
   ``render_share_first_cue``).
2. The post-turn gate logic ``PostTurnMixin._update_question_balance``
   (ring append + suppress-countdown arm/decay) via a minimal host.
3. The provider plumbing: ``_render_question_balance_block`` surfaces
   the share-first cue while armed, and the question-pushing providers
   early-return ``""`` while armed.
"""
from __future__ import annotations

import unittest
from collections import deque
from types import SimpleNamespace
from typing import Any

from app.core.conversation.question_balance import (
    compute_ratio,
    is_question_turn,
    render_share_first_cue,
    should_suppress,
)
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.post_turn_mixin import PostTurnMixin


# ── 1. pure helpers ────────────────────────────────────────────────


class PureHelperTests(unittest.TestCase):
    def test_is_question_turn_any_question_mark(self) -> None:
        self.assertTrue(is_question_turn("how are you?"))
        self.assertTrue(is_question_turn("wait, really? cool."))
        self.assertFalse(is_question_turn("that's wild."))
        self.assertFalse(is_question_turn(""))
        self.assertFalse(is_question_turn(None))  # type: ignore[arg-type]

    def test_compute_ratio(self) -> None:
        self.assertEqual(compute_ratio([]), 0.0)
        self.assertEqual(compute_ratio([True, True]), 1.0)
        self.assertAlmostEqual(compute_ratio([True, False, True]), 2 / 3)

    def test_should_suppress_requires_min_samples(self) -> None:
        # 100% questions but only 3 samples < min_samples=5 -> no.
        self.assertFalse(
            should_suppress([True, True, True], threshold=0.55, min_samples=5)
        )

    def test_should_suppress_strictly_above_threshold(self) -> None:
        flags = [True] * 6 + [False] * 4  # ratio 0.6
        self.assertTrue(
            should_suppress(flags, threshold=0.55, min_samples=5)
        )
        # exactly at threshold does NOT fire (strict >).
        half = [True] * 5 + [False] * 5  # ratio 0.5
        self.assertFalse(
            should_suppress(half, threshold=0.5, min_samples=5)
        )

    def test_render_share_first_cue_name(self) -> None:
        cue = render_share_first_cue("Jacob")
        self.assertIn("Jacob", cue)
        self.assertIn("share first", cue.lower())
        # fallback name
        self.assertIn("them", render_share_first_cue(None))


# ── 2. post-turn gate logic ────────────────────────────────────────


def _agent(**overrides: Any) -> SimpleNamespace:
    base = dict(
        question_balance_enabled=True,
        question_balance_ratio_threshold=0.55,
        question_balance_window=10,
        question_balance_suppress_turns=2,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class _GateHost(PostTurnMixin):
    def __init__(self, agent: SimpleNamespace | None = None) -> None:
        self._settings = SimpleNamespace(agent=agent or _agent())
        window = self._settings.agent.question_balance_window
        self._question_turn_flags: deque[bool] = deque(maxlen=window)
        self.debug_overrides.arm("question_balance_suppress_remaining", 0)


class PostTurnGateTests(unittest.TestCase):
    def test_arms_after_question_streak(self) -> None:
        host = _GateHost()
        # 6 question turns out of 6 -> ratio 1.0 > 0.55, samples >= 5.
        for _ in range(6):
            host._update_question_balance("how's that going?")
        self.assertEqual(host.debug_overrides.peek("question_balance_suppress_remaining"), 2)

    def test_stays_silent_below_threshold(self) -> None:
        host = _GateHost()
        # mostly statements, one question -> ratio 1/6 < 0.55.
        host._update_question_balance("anyway?")
        for _ in range(5):
            host._update_question_balance("that's wild.")
        # Default 0, the same way the provider guard reads it: the countdown
        # is dropped rather than stored as 0, so absent means "not suppressed".
        self.assertEqual(
            host.debug_overrides.peek("question_balance_suppress_remaining", 0), 0,
        )

    def test_decays_when_ratio_drops(self) -> None:
        host = _GateHost()
        for _ in range(6):
            host._update_question_balance("really?")
        self.assertEqual(host.debug_overrides.peek("question_balance_suppress_remaining"), 2)
        # Now flood the window with statements so ratio falls under
        # threshold; the countdown should decay 2 -> 1 -> 0.
        host._update_question_balance("here's a thought.")  # decay, recompute
        first = host.debug_overrides.peek("question_balance_suppress_remaining")
        for _ in range(20):
            host._update_question_balance("statement.")
        self.assertEqual(
            host.debug_overrides.peek("question_balance_suppress_remaining", 0), 0,
        )
        self.assertLessEqual(first, 2)

    def test_disabled_when_suppress_turns_zero(self) -> None:
        host = _GateHost(_agent(question_balance_suppress_turns=0))
        for _ in range(8):
            host._update_question_balance("why?")
        self.assertEqual(
            host.debug_overrides.peek("question_balance_suppress_remaining", 0), 0,
        )


# ── 3. provider plumbing ───────────────────────────────────────────


class _ProviderHost(InnerLifeProvidersMixin):
    def __init__(
        self,
        *,
        suppress_remaining: int = 0,
        agent: SimpleNamespace | None = None,
    ) -> None:
        agent = agent or _agent()
        # Enable the question-pushing providers' own master switches so
        # the K47 guard is the thing under test (not their own gates).
        for flag in (
            "curiosity_seed_enabled",
            "forward_curiosity_enabled",
            "follow_up_enabled",
        ):
            setattr(agent, flag, True)
        self._settings = SimpleNamespace(agent=agent)
        self.debug_overrides.arm("question_balance_suppress_remaining", suppress_remaining)
        self.user_display_name = "Jacob"
        # Stores the guarded providers would reach for *after* the guard;
        # they should never be touched while suppressed.
        self._knowledge_gap_store = None
        self._memory_store = None


class ProviderTests(unittest.TestCase):
    def test_curiosity_about_the_question_does_not_count_as_an_answer_or_pivot(self):
        from app.core.conversation.question_balance import (
            asks_about_question, render_curiosity_pacing_cue, yields_curiosity,
        )
        for line in ("What made you ask about the noise?", "Why did you want to know?",
                     "When did you first wonder about that?", "How long have you been curious?",
                     "So, what got you thinking about it?", "When did you start wondering?"):
            with self.subTest(line=line):
                self.assertTrue(asks_about_question(line))
                self.assertFalse(yields_curiosity(line))
                self.assertIn("your own curiosity", render_curiosity_pacing_cue(line))
        for line in ("Why did you leave?", "When did I first ask?", "Why do you ask? Can we go?",
                     "What made you change your mind?", "I asked why you were curious."):
            self.assertFalse(asks_about_question(line))
        self.assertIn("handoff", render_curiosity_pacing_cue("Why do you ask? Anyway, news!"))

    def test_origin_needs_a_recent_question_and_still_works_during_share_first(self):
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        token = current_attempt.set(SurfaceAttempt(user_text="Why do you ask?"))
        try:
            for remaining in (0, 2):
                host = _ProviderHost(suppress_remaining=remaining)
                host._question_turn_flags = deque([False], maxlen=10)
                self.assertNotIn("your own curiosity", host._render_question_balance_block())
                host._question_turn_flags.append(True)
                self.assertIn("your own curiosity", host._render_question_balance_block())
        finally:
            current_attempt.reset(token)

    def test_handoff_cue_reflects_the_transition_without_assuming_an_answer(self):
        from app.core.conversation.question_balance import render_curiosity_pacing_cue

        text = "Velvet. On another note, my sister got the solo!"
        self.assertIn("'on another note'", render_curiosity_pacing_cue(text, answered=True))
        self.assertIn("question is settled", render_curiosity_pacing_cue(text, answered=True))
        self.assertNotIn("question is settled", render_curiosity_pacing_cue("Anyway, big news!"))

    def test_unmarked_story_after_an_answer_can_surface_while_share_first_is_active(self):
        from app.core.conversation.question_balance import render_curiosity_pacing_cue
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        host = _ProviderHost(suppress_remaining=2)
        host.session_key = "lining"
        history = [SimpleNamespace(role="assistant", content="What is the case lining made of?")]
        host._chat_db = SimpleNamespace(get_messages=lambda session, limit: history)
        for user, has_opening in (("Velvet. My sister got the solo!", True),
                                  ("My sister got the solo! She rang from the hall.", False)):
            token = current_attempt.set(SurfaceAttempt(user_text=user))
            try:
                cue = host._render_question_balance_block()
                self.assertEqual(cue == render_curiosity_pacing_cue(user, opens_on_question=True),
                                 has_opening)
            finally:
                current_attempt.reset(token)

    def test_pacing_starts_after_one_question_without_ratio_suppression(self) -> None:
        host = _ProviderHost()
        host._question_turn_flags = deque([True], maxlen=10)
        self.assertFalse(host._question_balance_suppressed())
        self.assertTrue(host._curiosity_pacing_active())
        cue = host._render_question_balance_block()
        self.assertIn("Stay with the answer", cue)
        self.assertIn("invite you to hear more", cue)
        host._question_turn_flags.append(False)
        self.assertFalse(host._curiosity_pacing_active())
        self.assertEqual(host._render_question_balance_block(), "")

    def test_bare_closure_gets_an_acknowledgment_even_during_share_first(self):
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        host = _ProviderHost(suppress_remaining=2)
        host._question_turn_flags = deque([True], maxlen=10)
        for text, closed in (("I already answered that.", True), ("Can we drop it?", True),
                             ("I already answered that. Can you find the score?", False),
                             ("Can we drop it off at noon?", False)):
            token = current_attempt.set(SurfaceAttempt(user_text=text))
            try:
                cue = host._render_question_balance_block()
            finally:
                current_attempt.reset(token)
            self.assertEqual("brief acknowledgment" in cue, closed)

    def test_pacing_reads_saved_history_after_restart_and_session_switch(self) -> None:
        host = _ProviderHost()
        host._question_turn_flags = deque([], maxlen=10)
        histories = {
            "first": [
                SimpleNamespace(role="assistant", content="Do you fold your laundry?"),
                SimpleNamespace(role="user", content="Yes, I fold it."),
            ],
            "second": [
                SimpleNamespace(role="assistant", content="That makes sense."),
                SimpleNamespace(role="user", content="Hello."),
            ],
        }
        host._chat_db = SimpleNamespace(
            get_messages=lambda session, limit: histories[session],
        )
        host.session_key = "first"
        self.assertTrue(host._curiosity_pacing_active())
        host.session_key = "second"
        self.assertFalse(host._curiosity_pacing_active())

    def test_short_answer_uses_the_actual_previous_question(self):
        from app.core.conversation.delivery import DeliveryLedger
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        host = _ProviderHost(suppress_remaining=2)
        host.session_key = "case"
        history = [SimpleNamespace(id=21, role="assistant",
                                   content="What is the case lining made of?")]
        host._chat_db = SimpleNamespace(get_messages=lambda session, limit: history)
        ledger = DeliveryLedger(lambda: ("case", 1))
        host.delivery_ledger = lambda: ledger
        response = ledger.begin("case")
        ledger.finish(response, 21)
        token = current_attempt.set(SurfaceAttempt(user_text="Velvet."))
        try:
            self.assertNotIn("one brief statement", host._render_question_balance_block())
            ledger.offer_text(21, "screen")
            ledger.receipt(response, "text_presented", "screen", "screen")
            self.assertIn("one brief statement", host._render_question_balance_block())
            history[0].content = "When is the rehearsal?"
            self.assertNotIn("one brief statement", host._render_question_balance_block())
            history[0].content = 'She asked, "What is the lining made of?" When is the rehearsal?'
            self.assertNotIn("one brief statement", host._render_question_balance_block())
            history[0].content = "What is the hat made of? What is the case made of?"
            self.assertNotIn("one brief statement", host._render_question_balance_block())
            history[0].content = "When is the rehearsal? What is the case made of?"
            self.assertIn("one brief statement", host._render_question_balance_block())
        finally:
            current_attempt.reset(token)

    def test_pacing_respects_existing_disable_switches(self) -> None:
        for overrides in (
            {"question_balance_enabled": False},
            {"question_balance_suppress_turns": 0},
        ):
            with self.subTest(overrides=overrides):
                host = _ProviderHost(agent=_agent(**overrides))
                host._question_turn_flags = deque([True], maxlen=10)
                self.assertFalse(host._curiosity_pacing_active())
                self.assertEqual(host._render_question_balance_block(), "")

    def test_share_first_cue_only_when_armed(self) -> None:
        self.assertEqual(
            _ProviderHost(suppress_remaining=0)._render_question_balance_block(),
            "",
        )
        cue = _ProviderHost(
            suppress_remaining=2
        )._render_question_balance_block()
        self.assertIn("share first", cue.lower())
        self.assertIn("Jacob", cue)

    def test_master_switch_off_never_suppresses(self) -> None:
        host = _ProviderHost(
            suppress_remaining=2,
            agent=_agent(question_balance_enabled=False),
        )
        self.assertFalse(host._question_balance_suppressed())
        self.assertEqual(host._render_question_balance_block(), "")

    def test_question_pushers_muted_while_armed(self) -> None:
        host = _ProviderHost(suppress_remaining=2)
        self.assertTrue(host._question_balance_suppressed())
        self.assertEqual(host._render_knowledge_gaps_block("anything"), "")
        self.assertEqual(host._render_curiosity_seeds_block(), "")
        self.assertEqual(host._render_forward_curiosity_block(), "")
        self.assertEqual(host._render_follow_up_block(), "")

    def test_no_double_decrement_on_repeated_render(self) -> None:
        # The provider must NOT mutate the countdown (decay is post-turn),
        # so two renders in the same assembly stay consistent.
        host = _ProviderHost(suppress_remaining=2)
        host._render_question_balance_block()
        host._render_question_balance_block()
        self.assertEqual(host.debug_overrides.peek("question_balance_suppress_remaining"), 2)


if __name__ == "__main__":
    unittest.main()
