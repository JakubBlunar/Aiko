"""The question the cue pool exists to answer: did Aiko actually use it?

Before this, a cue was retired the moment its block rendered, so acting
on one and ignoring one were the same event. These tests are about the
difference: stage A judges her reply, stage B judges what the user says
next, and every path out of ``surfaced`` is bounded so the retry loop
terminates even when the matcher is wrong every single time.

Uses a real :class:`CueStore` on a throwaway file, because the state
machine under test is the store's.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from app.core.infra import timephrase
from app.core.conversation.question_balance import CURIOSITY_CUE_TYPES
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_accounting import (
    REASON_CADENCE_BLOCK,
    REASON_IMPORTANCE_FLOOR,
    REASON_NO_STOCK,
    REASON_QUESTION_BALANCE,
    REASON_TOPIC_MISS,
    take_decline_notes,
)
from app.core.proactive.cue_store import (
    STATE_AWAITING,
    STATE_EXPIRED,
    STATE_PENDING,
    STATE_USED,
    CueStore,
)
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.live_mode_mixin import LiveModeMixin


class _Host(CuePoolMixin):
    """A SessionController stripped to what the mixin touches."""

    def __init__(self, store: CueStore, *, embedder=None) -> None:
        self._cue_store = store
        self._surfaced_pool_cues: list = []
        self._cue_pool_listeners: list = []
        self._embedder = embedder


class _FakeEmbedder:
    def __init__(self, vec) -> None:
        self._vec = vec
        self.calls = 0

    def embed(self, text: str):
        self.calls += 1
        return self._vec


def _vec(*xs: float) -> np.ndarray:
    arr = np.asarray(xs, dtype=np.float32)
    return arr / float(np.linalg.norm(arr) or 1.0)


class _Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.store = CueStore(ChatDatabase(Path(tmp.name) / "chat.db"))
        self.host = _Host(self.store)

    def _state(self, cue_id: int) -> str:
        rows = self.store.list_for_user()
        return next(r.state for r in rows if r.id == cue_id)

    def _row(self, cue_id: int):
        return next(r for r in self.store.list_for_user() if r.id == cue_id)

    def _surface(self, cue_type: str, subject: str, text: str = "cue") -> int:
        cue_id = self.store.add(cue_type, subject, text)
        row = self.host.take_pool_cue(cue_type)
        self.assertIsNotNone(row)
        self.assertEqual(row.id, cue_id)
        return cue_id


# ── surfacing is not consumption ─────────────────────────────────────────


class SurfacingTests(_Fixture):
    def test_a_clue_to_a_reason_does_not_settle_the_earlier_event(self):
        from app.core.proactive.curiosity_answer import short_answer
        from scripts.companion_contribution_replay import BANNER, FADED, SIGN, TRIM

        self.assertFalse(short_answer(SIGN, "Because the maker may have trimmed the edge."))
        self.assertTrue(short_answer(SIGN, "Because the maker trimmed the edge."))

        def add(question):
            return self.store.add("curiosity_seed", "cafe sign", question,
                                  payload={"about": "subject", "prompt_text": question})

        layout = add(SIGN)
        self.host.take_pool_cue("curiosity_seed")
        self.host._settle_pool_cues(user_text=BANNER, assistant_text=(
            "Perhaps the cafe sign was cramped because its maker worked from the left."))
        self.assertEqual(self._state(layout), STATE_PENDING)
        self.assertEqual(self._row(layout).ask_count, 0)
        self.host._settle_pool_cues(
            user_text="My banner was cramped because I copied the cafe sign.",
            assistant_text="I see.")
        self.assertEqual(self._state(layout), STATE_PENDING)
        self.host._settle_pool_cues(user_text=TRIM, assistant_text="Ah, that explains it.")
        self.assertEqual(self._state(layout), STATE_USED)
        ink = add(FADED)
        self.host._settle_pool_cues(user_text=TRIM, assistant_text="Ah, that explains it.")
        self.assertEqual(self._state(ink), STATE_PENDING)

    def test_asked_seed_retires_after_pivot_without_reviving_a_derived_want(self):
        from app.core.conversation import wants_ledger as ledger
        from app.core.conversation.cue_wants import claim_forward_wants, refresh_forward_wants

        question = "What is the cello carrier made of?"
        ident = self._surface("curiosity_seed", "material of the cello carrier", question)
        wants, _ = ledger.add_want(ledger.LedgerState(), text=question, kind="ask",
                                   source="curiosity_seed", source_ref=f"cue:{ident}",
                                   now=timephrase.utcnow())
        self.host._settle_pool_cues(user_text="The carrier arrived.", assistant_text=question)
        self.host._settle_awaiting_cues(user_text="My brother got the audition!")
        row = self._row(ident)
        self.assertEqual((row.state, row.used_evidence, row.ask_count),
                         (STATE_EXPIRED, "curiosity_let_go", 1))
        self.assertFalse(refresh_forward_wants(wants, self.store).wants)
        self.assertFalse(claim_forward_wants(self.host, wants.wants, block="initiative_block"))

    def test_current_turn_holds_a_pivot_and_settles_a_later_volunteered_answer(self):
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        question = "What is the cello carrier made of?"
        ident = self.store.add("curiosity_seed", "material of the cello carrier", question)
        for user in ("Anyway, rehearsal was lovely.",
                     "The cello carrier is made of canvas. I wonder who made it."):
            token = current_attempt.set(SurfaceAttempt(user_text=user))
            try:
                self.assertIsNone(self.host.take_pool_cue("curiosity_seed", force=True))
            finally:
                current_attempt.reset(token)
            self.assertEqual(self._state(ident), STATE_PENDING)
            self.host._settle_pool_cues(user_text=user, assistant_text="That makes sense.")
        row = self._row(ident)
        self.assertEqual((row.state, row.surfaced_count, row.ask_count), (STATE_USED, 0, 0))

    def test_expired_unasked_seed_with_a_want_can_still_hear_the_answer(self):
        from app.core.conversation import wants_ledger as ledger
        from app.core.conversation.cue_wants import refresh_forward_wants

        question = "What is the cello carrier made of?"
        ident = self.store.add("curiosity_seed", "material of the cello carrier", question)
        self.store.expire(ident, evidence="ttl")
        wants, _ = ledger.add_want(ledger.LedgerState(), text=question, kind="ask",
                                   source="curiosity_seed", source_ref=f"cue:{ident}",
                                   now=timephrase.utcnow())
        self.host._chat_db = self.store._db
        self.host._chat_db.kv_set(ledger.KV_WANTS_LEDGER, ledger.serialize(wants))
        self.assertTrue(refresh_forward_wants(wants, self.store).wants)
        self.host._settle_pool_cues(user_text="The cello carrier is made of canvas.",
                                    assistant_text="Easy to carry.")
        self.assertEqual(self._state(ident), STATE_USED)
        self.assertFalse(refresh_forward_wants(wants, self.store).wants)

    def test_specific_question_waits_for_an_answer_after_verified_ask(self):
        from app.core.conversation.delivery import DeliveryLedger

        question = "What is the cello carrier made of?"
        ident = self._surface("curiosity_seed", "material of the cello carrier", question)
        ledger = DeliveryLedger(lambda: ("s1", 1))
        self.host.delivery_ledger = lambda: ledger
        token = ledger.begin("s1")
        ledger.set_spoken_context(token, question)
        clip = ledger.offer_audio("speaker")
        ledger.end_audio(clip)
        ledger.receipt(clip, "played", "speaker", "speaker")
        ledger.finish(token, 8)
        self.host._settle_pool_cues(user_text="The carrier arrived.", assistant_text=question,
                                    assistant_message_id=8)
        self.assertEqual(self._state(ident), STATE_AWAITING)
        self.host._settle_awaiting_cues(user_text="Canvas.")
        self.assertEqual(self._state(ident), STATE_USED)

    def test_unconfirmed_question_cannot_supply_the_subject_of_a_one_word_answer(self):
        question = "What is the cello carrier made of?"
        ident = self._surface("curiosity_seed", "material of the cello carrier", question)
        self.host._settle_pool_cues(user_text="The carrier arrived.", assistant_text=question,
                                    assistant_message_id=8)
        self.host._settle_awaiting_cues(user_text="Canvas.")
        self.assertNotEqual(self._state(ident), STATE_USED)
        self.assertEqual(self.store.get(ident).payload["feedback"][-1]["state"],
                         "question_delivery_unknown")

    def test_presented_questions_about_two_materials_do_not_share_one_answer(self):
        from app.core.conversation.delivery import DeliveryLedger

        question = "What is the cello carrier made of?"
        ident = self._surface("curiosity_seed", "material of the cello carrier", question)
        ledger = DeliveryLedger(lambda: ("s1", 1))
        self.host.delivery_ledger = lambda: ledger
        token = ledger.begin("s1")
        ledger.finish(token, 8)
        ledger.offer_text(8, "screen")
        ledger.receipt(token, "text_presented", "screen", "screen")
        self.host._settle_pool_cues(user_text="Both arrived.", assistant_message_id=8,
                                    assistant_text=question + " What is the strap made of?")
        self.assertTrue(self._row(ident).payload["competing_question"])
        self.host._settle_awaiting_cues(user_text="Canvas.")
        self.assertNotEqual(self._state(ident), STATE_USED)

    def test_assistant_speculation_cannot_answer_the_users_question(self):
        question = "What is the cello carrier made of?"
        ident = self.store.add("curiosity_seed", "material of the cello carrier", question)
        self.host._settle_pool_cues(user_text="The cello carrier arrived.",
                                    assistant_text="Maybe the cello carrier is made of canvas.")
        self.assertEqual(self._state(ident), STATE_PENDING)

    def test_saved_question_paces_seed_provider_without_losing_topical_seed(self) -> None:
        from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin

        class PacingHost(_Host, InnerLifeProvidersMixin):
            pass

        host = PacingHost(self.store)
        host._settings = SimpleNamespace(agent=SimpleNamespace())
        host.session_key = "first"
        messages = [
            SimpleNamespace(role="assistant", content="Do you fold your laundry?"),
            SimpleNamespace(role="user", content="My mum folds the laundry."),
        ]
        host._chat_db = SimpleNamespace(get_messages=lambda session, limit: messages)
        related = self.store.add("curiosity_seed", "laundry folding", "Laundry question")
        unrelated = self.store.add("curiosity_seed", "fish shaped cookies", "Cookie question")
        for seed in self.store.pending("curiosity_seed"):
            payload = {**seed.payload, "quality": {"version": 1,
                       "useful_because": "Explore a concrete way to make laundry easier."}}
            import json
            self.store._db.execute_commit("UPDATE cue_pool SET payload = ? WHERE id = ?",
                                          (json.dumps(payload), seed.id))
        block = host._render_curiosity_seeds_block()
        self.assertIn("laundry folding", block)
        self.assertNotIn("cookies", block)
        self.assertEqual(self._row(related).surfaced_count, 1)
        self.assertEqual(self._row(unrelated).surfaced_count, 0)
        self.assertIn("Stay with the answer", host._render_question_balance_block())

    def test_pacing_holds_unrelated_curiosity_without_spending_stock(self) -> None:
        self.host._curiosity_pacing_active = lambda: True
        for cue_type in sorted(CURIOSITY_CUE_TYPES):
            with self.subTest(cue_type=cue_type):
                cue_id = self.store.add(cue_type, "fish shaped cookies", "A question")
                self.assertIsNone(self.host.take_pool_cue(
                    cue_type, user_text="My mum folds the laundry.",
                ))
                self.assertEqual(self._row(cue_id).surfaced_count, 0)
                self.assertEqual(self._state(cue_id), STATE_PENDING)
                self.assertEqual(
                    take_decline_notes(self.host)[cue_type], REASON_QUESTION_BALANCE,
                )

    def test_pacing_skips_unrelated_candidate_but_allows_topical_followup(self) -> None:
        self.host._curiosity_pacing_active = lambda: True
        related = self.store.add("curiosity_seed", "laundry folding", "Laundry question")
        unrelated = self.store.add("curiosity_seed", "fish shaped cookies", "Cookie question")
        row = self.host.take_pool_cue(
            "curiosity_seed", user_text="My mum folds the laundry.",
        )
        self.assertIsNotNone(row)
        self.assertEqual(row.id, related)
        self.assertEqual(self._row(related).surfaced_count, 1)
        self.assertEqual(self._row(unrelated).surfaced_count, 0)

    def test_pacing_does_not_block_answer_earned_observations(self) -> None:
        self.host._curiosity_pacing_active = lambda: True
        cue_id = self.store.add(
            "interest_continuation", "laundry folding", "An observation",
            payload={"session_id": "first"},
        )
        self.host.session_key = "first"
        row = self.host.take_pool_cue(
            "interest_continuation", user_text="My mum folds the laundry.",
        )
        self.assertIsNotNone(row)
        self.assertEqual(row.id, cue_id)

    def test_ratio_suppression_also_covers_notice_and_gradient(self) -> None:
        self.host._question_balance_suppressed = lambda: True
        for cue_type in ("knowledge_gap_notice", "curiosity_gradient"):
            with self.subTest(cue_type=cue_type):
                cue_id = self.store.add(cue_type, "laundry folding", "A question")
                self.assertIsNone(self.host.take_pool_cue(
                    cue_type, user_text="My mum folds the laundry.",
                ))
                self.assertEqual(self._row(cue_id).surfaced_count, 0)
                self.assertEqual(
                    take_decline_notes(self.host)[cue_type], REASON_QUESTION_BALANCE,
                )

    def test_pacing_releases_after_statement_and_debug_force_can_bypass(self) -> None:
        cue_id = self.store.add("curiosity_seed", "fish shaped cookies", "A question")
        self.host._curiosity_pacing_active = lambda: True
        self.assertIsNone(self.host.take_pool_cue("curiosity_seed"))
        self.host._curiosity_pacing_active = lambda: False
        self.assertEqual(self.host.take_pool_cue("curiosity_seed").id, cue_id)
        forced_id = self.store.add("curiosity_seed", "coffee brewing", "Another question")
        self.host._curiosity_pacing_active = lambda: True
        self.assertEqual(self.host.take_pool_cue("curiosity_seed", force=True).id, forced_id)

    def test_same_text_in_another_block_does_not_commit_omitted_cue(self) -> None:
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        cue_id = self.store.add("interest_drift", "photography", "Shared wording")
        attempt = SurfaceAttempt()
        token = current_attempt.set(attempt)
        try:
            self.host.take_pool_cue("interest_drift")
            attempt.finish("Shared wording", included_blocks={"persona": 14})
        finally:
            current_attempt.reset(token)
        self.assertEqual(self._row(cue_id).surfaced_count, 0)

    def test_transformed_claim_still_requires_actual_destination(self) -> None:
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        original = "Heads-up: the lens comparison needs an answer."
        rendered = "Quiet note: the lens comparison needs an answer."
        cue_id = self.store.add("dropped_topic", "lens comparison", original)
        cases = (
            ("", {"dropped_topic_block": len(rendered)}, ""),
            (rendered, {"persona": len(rendered)}, ""),
            (rendered, {"dropped_topic_block": len(rendered)}, "preview"),
            (rendered, {"dropped_topic_block": len(rendered)}, "overflow_retry"),
        )
        for text, blocks, discarded in cases:
            with self.subTest(text=text, blocks=blocks, discarded=discarded):
                attempt = SurfaceAttempt()
                token = current_attempt.set(attempt)
                try:
                    self.host.take_pool_cue("dropped_topic")
                    attempt.record_transformation("dropped_topic_block", original, rendered)
                    attempt.finish(text, included_blocks=blocks, discarded=discarded)
                finally:
                    current_attempt.reset(token)
                self.assertEqual(self._row(cue_id).surfaced_count, 0)
                self.assertEqual(self.host._surfaced_pool_cues, [])

    def test_feedback_binds_actual_expression_without_assuming_delivery(self) -> None:
        cue_id = self._surface("knowledge_gap_notice", "photography")
        self.host._settle_pool_cues(
            user_text="hello", assistant_text="How does photography work?",
            assistant_message_id=17,
        )
        row = self._row(cue_id)
        self.assertEqual(row.payload["asked_message_id"], 17)
        self.assertEqual(row.payload["asked_text"], "How does photography work?")
        self.assertEqual(row.payload["feedback"][-1]["state"], "no_answer_yet")
        self.host._settle_awaiting_cues(user_text="Photography uses light.", user_message_id=18)
        row = self._row(cue_id)
        self.assertEqual(row.payload["feedback"][-1]["state"], "answer_matched")
        self.assertEqual(row.payload["feedback"][-1]["user_message_id"], 18)

    def test_attempt_commits_only_final_inclusion_once(self) -> None:
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        cue_id = self.store.add("interest_drift", "photography", "A new thought")
        attempt = SurfaceAttempt()
        token = current_attempt.set(attempt)
        try:
            self.host.take_pool_cue("interest_drift")
            self.host.take_pool_cue("interest_drift")
            self.assertEqual(self._row(cue_id).surfaced_count, 0)
            attempt.finish("A new thought")
            attempt.finish("A new thought")
        finally:
            current_attempt.reset(token)
        self.assertEqual(self._row(cue_id).surfaced_count, 1)
        self.assertEqual(len(self.host._surfaced_pool_cues), 1)

    def test_retry_and_omission_leave_stock_unspent(self) -> None:
        from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

        cue_id = self.store.add("interest_drift", "photography", "A new thought")
        for discarded in ("overflow_retry", "preview", ""):
            attempt = SurfaceAttempt()
            token = current_attempt.set(attempt)
            try:
                self.host.take_pool_cue("interest_drift")
                attempt.finish("No selected cue", discarded=discarded)
            finally:
                current_attempt.reset(token)
        self.assertEqual(self._row(cue_id).surfaced_count, 0)
        self.assertEqual(self.host._surfaced_pool_cues, [])

    def test_quiet_mode_leaves_interest_successor_unclaimed(self) -> None:
        self.host.session_key = "main"
        self.host._settings = SimpleNamespace(agent=SimpleNamespace(live_quiet=True))
        cue_id = self.store.add(
            "interest_continuation", "portrait lenses", "Answer-linked observation",
            payload={"session_id": "main"},
        )
        self.assertIsNone(self.host.take_pool_cue(
            "interest_continuation", user_text="Those portrait lenses", cue_id=cue_id,
        ))
        self.assertEqual(self._row(cue_id).state, STATE_PENDING)
        self.assertEqual(self._row(cue_id).surfaced_count, 0)

    def test_interest_continuation_honors_session_and_topic(self) -> None:
        self.host.session_key = "main"
        other = self.store.add(
            "interest_continuation", "portrait lenses", "Other session",
            payload={"session_id": "other"},
        )
        self.assertIsNone(self.host.take_pool_cue(
            "interest_continuation", user_text="Those portrait lenses", cue_id=other,
        ))
        selected = self.store.add(
            "interest_continuation", "shorter lens", "Answer-linked observation",
            payload={"session_id": "main"},
        )
        row = self.host.take_pool_cue(
            "interest_continuation", user_text="The shorter lens seems suitable", cue_id=selected,
        )
        self.assertEqual(row.id, selected)

    def test_interest_pivot_or_refusal_withdraws_without_surfacing(self) -> None:
        self.host.session_key = "main"
        for text in ("Stop comparing portrait lenses", "Tell me about the weather"):
            with self.subTest(text=text):
                cue_id = self.store.add(
                    "interest_continuation", "portrait lenses", "Answer-linked observation",
                    payload={"session_id": "main"},
                )
                self.assertIsNone(self.host.take_pool_cue(
                    "interest_continuation", user_text=text, cue_id=cue_id,
                ))
                self.assertEqual(self._row(cue_id).state, STATE_EXPIRED)
                self.assertEqual(self._row(cue_id).surfaced_count, 0)

    def test_exact_cue_claim_does_not_take_a_sibling(self) -> None:
        selected = self.store.add("away_activities", "sketchbook", "Selected thought")
        sibling = self.store.add("away_activities", "music", "Other thought")
        self.host._live_talk_about_payload = {"cue_id": selected}
        text = LiveModeMixin._render_live_talk_about_block(self.host)
        self.assertIn("Selected thought", text)
        self.assertNotIn("Other thought", text)
        self.assertEqual(self._row(selected).surfaced_count, 1)
        self.assertEqual(self._row(sibling).surfaced_count, 0)
        self.host._live_talk_about_payload = {"cue_id": selected}
        self.assertEqual(LiveModeMixin._render_live_talk_about_block(self.host), "")
        self.assertEqual(self._row(selected).surfaced_count, 1)

    def test_exact_cue_claim_still_honors_type_and_cadence(self) -> None:
        selected = self.store.add("self_callback", "sketchbook", "Selected thought")
        self.assertIsNone(self.host.take_pool_cue("away_activities", cue_id=selected))
        self.assertEqual(self._row(selected).surfaced_count, 0)
        self.assertIsNotNone(self.host.take_pool_cue("self_callback", cue_id=selected))
        sibling = self.store.add("self_callback", "music", "Other thought")
        self.assertIsNone(self.host.take_pool_cue("self_callback", cue_id=sibling))
        self.assertEqual(self._row(sibling).surfaced_count, 0)

    def test_taking_a_cue_marks_it_surfaced_not_used(self) -> None:
        cue_id = self._surface("interest_drift", "film photography")
        self.assertEqual(self._state(cue_id), "surfaced")
        self.assertEqual(self._row(cue_id).surfaced_count, 1)

    def test_a_rejected_candidate_does_not_spend_a_surfacing(self) -> None:
        """Inspecting a cue and deciding against it must be free."""
        cue_id = self.store.add("interest_drift", "film photography", "cue")
        row = self.host.take_pool_cue(
            "interest_drift", relevant=lambda payload: False,
        )
        self.assertIsNone(row)
        self.assertEqual(self._state(cue_id), STATE_PENDING)
        self.assertEqual(self._row(cue_id).surfaced_count, 0)

    def test_force_bypasses_the_provider_gate(self) -> None:
        cue_id = self.store.add("interest_drift", "film photography", "cue")
        row = self.host.take_pool_cue(
            "interest_drift", relevant=lambda payload: False, force=True,
        )
        self.assertEqual(row.id, cue_id)


class DeclineReasonTests(_Fixture):
    """H7: an empty pick is classified where the causes are actually
    distinguishable, rather than nine providers each reporting the same
    unreadable ``provider``."""

    def _reason(self, cue_type: str) -> str | None:
        return take_decline_notes(self.host).get(cue_type)

    def test_an_empty_shelf_reads_as_no_stock(self) -> None:
        self.assertIsNone(self.host.take_pool_cue("interest_drift"))
        self.assertEqual(self._reason("interest_drift"), REASON_NO_STOCK)

    def test_a_refused_predicate_reads_as_a_topic_miss(self) -> None:
        self.store.add("interest_drift", "film photography", "cue")
        self.assertIsNone(
            self.host.take_pool_cue(
                "interest_drift", relevant=lambda payload: False,
            )
        )
        self.assertEqual(self._reason("interest_drift"), REASON_TOPIC_MISS)

    def test_the_predicate_reason_is_the_caller_s_to_name(self) -> None:
        self.store.add("concept_hypothesis", "walking", "cue")
        self.assertIsNone(
            self.host.take_pool_cue(
                "concept_hypothesis",
                relevant=lambda payload: False,
                note_as=REASON_IMPORTANCE_FLOOR,
            )
        )
        self.assertEqual(
            self._reason("concept_hypothesis"), REASON_IMPORTANCE_FLOOR,
        )

    def test_the_cadence_gate_is_named_apart_from_an_empty_shelf(self) -> None:
        # ``self_callback`` carries a surfacing cooldown, so a second cue
        # queued right behind a fresh surfacing is blocked rather than
        # missing -- a distinction the catch-all could not make.
        self.store.add("self_callback", "a", "cue a")
        self.assertIsNotNone(self.host.take_pool_cue("self_callback"))
        take_decline_notes(self.host)
        self.store.add("self_callback", "b", "cue b")
        self.assertIsNone(self.host.take_pool_cue("self_callback"))
        self.assertEqual(self._reason("self_callback"), REASON_CADENCE_BLOCK)

    def test_a_cadence_hold_outranks_the_predicate_it_starved(self) -> None:
        """H43. The hold restricts the pick to cues that have already had a
        showing, which removes most of the shelf *before* the predicate
        sees any of it. Scoring the survivors' refusal as ``topic_miss``
        moved the turn into the **eligible** denominator when the cue had
        in fact been under its own clock, inflating the very ratio
        ``topic_miss`` is read off -- and it was the largest bucket in the
        ledger by an order of magnitude.
        """
        self.store.add("self_callback", "a", "cue a")
        self.assertIsNotNone(self.host.take_pool_cue("self_callback"))
        take_decline_notes(self.host)
        # Now blocked. A never-shown cue behind the hold plus a predicate
        # that refuses everything is the exact shape that mis-scored.
        self.store.add("self_callback", "b", "cue b")
        self.assertIsNone(
            self.host.take_pool_cue(
                "self_callback", relevant=lambda payload: False,
            )
        )
        self.assertEqual(self._reason("self_callback"), REASON_CADENCE_BLOCK)

    def test_a_topic_miss_still_reads_as_one_when_it_is_the_only_gate(
        self,
    ) -> None:
        """The other side of the tie-break: nothing was held, so the
        predicate genuinely is what refused, and the undercount must not
        swallow the real signal."""
        self.store.add("interest_drift", "film photography", "cue")
        self.assertIsNone(
            self.host.take_pool_cue(
                "interest_drift", relevant=lambda payload: False,
            )
        )
        self.assertEqual(self._reason("interest_drift"), REASON_TOPIC_MISS)

    def test_none_means_the_caller_owns_the_accounting(self) -> None:
        """The dual-mode providers fall through rather than deciding, so
        a note from here would beat the reason that actually applied."""
        self.assertIsNone(
            self.host.take_pool_cue("interest_drift", note_as=None)
        )
        self.assertEqual(take_decline_notes(self.host), {})

    def test_a_successful_pick_notes_nothing(self) -> None:
        self.store.add("interest_drift", "film photography", "cue")
        self.assertIsNotNone(self.host.take_pool_cue("interest_drift"))
        self.assertEqual(take_decline_notes(self.host), {})


# ── stage A: fulfilment=spoken ───────────────────────────────────────────


class SpokenTests(_Fixture):
    def test_saying_it_is_the_whole_point(self) -> None:
        cue_id = self._surface("interest_drift", "film photography")
        self.host._settle_pool_cues(
            user_text="what have you been up to",
            assistant_text="I've been weirdly into film photography lately.",
        )
        self.assertEqual(self._state(cue_id), STATE_USED)

    def test_ignoring_it_returns_it_to_the_pool(self) -> None:
        cue_id = self._surface("interest_drift", "film photography")
        self.host._settle_pool_cues(
            user_text="what's for dinner",
            assistant_text="Something with noodles, probably.",
        )
        self.assertEqual(self._state(cue_id), STATE_PENDING)

    def test_the_retry_loop_terminates(self) -> None:
        """max_surfacings is what makes a wrong matcher safe to ship."""
        cue_id = self._surface("interest_drift", "film photography")
        for _ in range(4):
            self.host._settle_pool_cues(
                user_text="unrelated", assistant_text="also unrelated",
            )
            row = self.host.take_pool_cue("interest_drift")
            if row is None:
                break
        self.assertEqual(self._state(cue_id), STATE_EXPIRED)
        self.assertLessEqual(self._row(cue_id).surfaced_count, 2)

    def test_the_subject_is_matched_not_the_cue_sentence(self) -> None:
        """The framing words never appear in her reply; the subject does."""
        cue_id = self._surface(
            "interest_drift",
            "film photography",
            "Heads-up: you've found yourself drawn to film photography.",
        )
        self.host._settle_pool_cues(
            user_text="hey",
            # Shares "photography" with the subject and nothing else with
            # the cue line's framing.
            assistant_text="Been shooting a lot of photography lately.",
        )
        self.assertEqual(self._state(cue_id), STATE_USED)


# ── stage A: cosine, and where it is trusted ─────────────────────────────


class CosineTests(_Fixture):
    def test_combined_embedding_is_skipped_without_an_embedded_whole_turn_cue(self) -> None:
        embedder = _FakeEmbedder(_vec(1.0, 0.0))
        for pool_shape in ("empty", "reply_only", "lexical_seed"):
            if pool_shape == "reply_only":
                self.store.add("interest_drift", "rust debugging", "cue", embedding=_vec(1, 0))
                self.host.take_pool_cue("interest_drift")
            elif pool_shape == "lexical_seed":
                self.store.add("curiosity_seed", "rust debugging", "seed")
            self.host._settle_pool_cues(
                user_text="I've been debugging Rust",
                assistant_text="Rust debugging is getting easier",
                reply_vec=_vec(1.0, 0.0),
                turn_vec_provider=lambda: embedder.embed("combined turn"),
            )
        self.assertEqual(embedder.calls, 0)

    def test_embedded_seeds_share_one_on_demand_combined_embedding(self) -> None:
        vec = _vec(1.0, 0.0)
        embedder = _FakeEmbedder(vec)
        seeds = [self.store.add("curiosity_seed", subject, "seed", embedding=vec)
                 for subject in ("coffee brewing", "film photography")]
        self.host._settle_pool_cues(
            user_text="Something unrelated",
            assistant_text="Another unrelated sentence",
            turn_vec_provider=lambda: embedder.embed("combined turn"),
        )
        self.assertEqual(embedder.calls, 1)
        for seed in seeds:
            self.assertEqual(self._state(seed), STATE_USED)
            self.assertTrue(self._row(seed).used_evidence.startswith("semantic"))

    def test_a_pivot_with_no_shared_words_counts_for_wander(self) -> None:
        """Off-topic by construction, so a high cosine means she pivoted."""
        vec = _vec(1.0, 0.0, 0.0)
        cue_id = self.store.add(
            "associative_wander", "rust debugging", "cue", embedding=vec,
        )
        self.host.take_pool_cue("associative_wander")
        self.host._settle_pool_cues(
            user_text="hi",
            assistant_text="funny how patience shows up in both",
            reply_vec=vec,
        )
        self.assertEqual(self._state(cue_id), STATE_USED)
        self.assertTrue(self._row(cue_id).used_evidence.startswith("semantic"))

    def test_the_same_cosine_does_not_count_for_an_on_topic_cue(self) -> None:
        """Its subject IS the live topic, so cosine only measures that."""
        vec = _vec(1.0, 0.0, 0.0)
        cue_id = self.store.add(
            "interest_drift", "rust debugging", "cue", embedding=vec,
        )
        self.host.take_pool_cue("interest_drift")
        self.host._settle_pool_cues(
            user_text="hi", assistant_text="mm, sure", reply_vec=vec,
        )
        self.assertEqual(self._state(cue_id), STATE_PENDING)

    def test_a_near_miss_cosine_is_still_recorded(self) -> None:
        """The distribution is the calibration data; discarding it wastes it."""
        cue_id = self.store.add(
            "interest_drift", "rust debugging", "cue",
            embedding=_vec(1.0, 0.0, 0.0),
        )
        self.host.take_pool_cue("interest_drift")
        self.host._settle_pool_cues(
            user_text="hi",
            assistant_text="mm, sure",
            reply_vec=_vec(0.8, 0.6, 0.0),
        )
        evidence = self._row(cue_id).used_evidence
        self.assertTrue(evidence.startswith("none:"))
        self.assertAlmostEqual(float(evidence.split(":")[1]), 0.8, places=1)

    def test_a_lexical_hit_records_its_cosine_alongside_the_overlap(
        self,
    ) -> None:
        """Where the semantic floor belongs is answered by contrasting the
        cosine on lexical-hit turns against the cosine on missed turns, and
        the first arm of that only exists if a lexical row carries one.
        """
        cue_id = self.store.add(
            "interest_drift", "rust debugging", "cue",
            embedding=_vec(1.0, 0.0, 0.0),
        )
        self.host.take_pool_cue("interest_drift")
        self.host._settle_pool_cues(
            user_text="hi",
            assistant_text="the rust debugging is going somewhere",
            reply_vec=_vec(0.8, 0.6, 0.0),
        )
        self.assertEqual(self._state(cue_id), STATE_USED)
        evidence = self._row(cue_id).used_evidence
        self.assertTrue(evidence.startswith("lexical:"))
        self.assertIn("/cos:", evidence)
        self.assertAlmostEqual(
            float(evidence.split("/cos:")[1]), 0.8, places=1,
        )

    def test_a_semantic_verdict_is_not_padded_with_its_own_cosine(
        self,
    ) -> None:
        """It is already the score; repeating it would only be noise."""
        vec = _vec(1.0, 0.0, 0.0)
        cue_id = self.store.add(
            "associative_wander", "rust debugging", "cue", embedding=vec,
        )
        self.host.take_pool_cue("associative_wander")
        self.host._settle_pool_cues(
            user_text="hi",
            assistant_text="funny how patience shows up in both",
            reply_vec=vec,
        )
        self.assertNotIn("/cos:", self._row(cue_id).used_evidence)

    def test_a_wander_matches_the_far_half_of_the_pair(self) -> None:
        cue_id = self.store.add(
            "associative_wander",
            "hiking trails / rust debugging",
            "cue",
            payload={"match_subject": "rust debugging"},
        )
        row = self.host.take_pool_cue("associative_wander")
        row.payload["match_subject"] = "rust debugging"
        self.host._settle_pool_cues(
            user_text="planning a hike",
            # Only the distant half appears. Matching the near half would
            # only have proved she stayed on topic.
            assistant_text="reminds me of debugging, oddly",
        )
        self.assertEqual(self._state(cue_id), STATE_USED)


# ── stage A -> B: fulfilment=answered ────────────────────────────────────


class AnsweredTests(_Fixture):
    def _ask(self, subject: str = "garage band") -> int:
        cue_id = self._surface("dormant_interest", subject)
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text="whatever happened with the garage band?",
        )
        return cue_id

    def test_asking_is_not_using(self) -> None:
        cue_id = self._ask()
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.assertEqual(self._row(cue_id).ask_count, 1)

    def test_the_answer_settles_it_on_the_next_turn(self) -> None:
        cue_id = self._ask()
        self.host._settle_awaiting_cues(
            user_text="the band fizzled out honestly",
        )
        self.assertEqual(self._state(cue_id), STATE_USED)

    def test_an_answer_about_something_else_leaves_it_alive(self) -> None:
        """She asked and got nothing, so the curiosity is not satisfied."""
        cue_id = self._ask()
        self.host._settle_awaiting_cues(user_text="anyway, work was brutal")
        row = self._row(cue_id)
        self.assertEqual(row.state, STATE_PENDING)
        self.assertIsNotNone(row.not_before)

    def test_the_reask_cooldown_keeps_it_off_the_shelf(self) -> None:
        self._ask()
        self.host._settle_awaiting_cues(user_text="anyway, work was brutal")
        self.assertEqual(self.store.count_pending("dormant_interest"), 0)

    def test_asks_are_bounded_too(self) -> None:
        cue_id = self._ask()
        self.host._settle_awaiting_cues(user_text="anyway, work was brutal")
        # Second ask, still no answer -> out of asks.
        self.store.mark_surfaced(cue_id)
        self.store.mark_asked(cue_id)
        self.host._settle_awaiting_cues(user_text="totally different subject")
        self.assertEqual(self._state(cue_id), STATE_EXPIRED)
        self.assertEqual(self._row(cue_id).used_evidence, "max_asks")

    def test_the_user_message_is_embedded_only_when_it_could_help(
        self,
    ) -> None:
        embedder = _FakeEmbedder(_vec(1.0, 0.0, 0.0))
        self.host._embedder = embedder
        # knowledge_gap_notice is lexical-only, so there is nothing a
        # vector could decide and the round-trip is skipped.
        cue_id = self._surface("knowledge_gap_notice", "type theory")
        self.host._settle_pool_cues(
            user_text="hey", assistant_text="I keep circling type theory.",
        )
        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.host._settle_awaiting_cues(user_text="tell me about lunch")
        self.assertEqual(embedder.calls, 0)


class _FakeHypothesis:
    def __init__(self, hid: int) -> None:
        self.hypothesis_id = hid
        self.asked_count = 0
        self.statement = "walking clears his head"
        self.is_live = True
        self.linked_concept_id = None
        self.support_count = 1
        self.quality = {}


class _FakeHypothesisStore:
    """Only the two calls ``_stamp_hypothesis_ask`` makes."""

    def __init__(self, *rows: _FakeHypothesis) -> None:
        self.rows = {row.hypothesis_id: row for row in rows}
        self.updates = 0

    def get(self, hid: int):
        return self.rows.get(int(hid))

    def update(self, row) -> None:
        self.updates += 1


class HypothesisAskStampTests(_Fixture):
    """L30 Phase B spends an invention's one ask *here*, not at publish.

    Publishing used to spend it, which deadlocked the lane on the live
    graph: the shelf renders about one ``concept_hypothesis`` a day while
    the producer queues several, so most cues were never surfaced and yet
    every row counted as asked -- un-re-askable and un-expirable at once,
    until twelve of them filled ``hypothesis_max_open`` and invention
    stopped for good.
    """

    def _cue(self, hid: int = 7, subject: str = "walking clears his head"):
        return self.store.add(
            "concept_hypothesis",
            subject,
            "does walking clear your head?",
            payload={
                "target_type": "hypothesis",
                "target_id": hid,
                "source_id": f"hypothesis:{hid}",
            },
        )

    def _ask(self, hid: int = 7) -> int:
        cue_id = self._cue(hid)
        row = self.host.take_pool_cue("concept_hypothesis")
        self.assertIsNotNone(row)
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text="does walking clears his head, you think?",
        )
        return cue_id

    def test_the_real_ask_spends_it(self) -> None:
        row = _FakeHypothesis(7)
        self.host._hypothesis_store = _FakeHypothesisStore(row)

        cue_id = self._ask()

        self.assertEqual(self._state(cue_id), STATE_AWAITING)
        self.assertEqual(row.asked_count, 1)

    def test_surfacing_without_asking_spends_nothing(self) -> None:
        """The exact case that wedged the shelf: rendered, not raised."""
        row = _FakeHypothesis(7)
        self.host._hypothesis_store = _FakeHypothesisStore(row)

        self._cue()
        self.assertIsNotNone(self.host.take_pool_cue("concept_hypothesis"))
        self.host._settle_pool_cues(
            user_text="hey", assistant_text="anyway, lunch was good",
        )

        self.assertEqual(row.asked_count, 0)

    def test_a_non_hypothesis_cue_is_left_alone(self) -> None:
        store = _FakeHypothesisStore(_FakeHypothesis(7))
        self.host._hypothesis_store = store

        self._surface("dormant_interest", "garage band")
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text="whatever happened with the garage band?",
        )

        self.assertEqual(store.updates, 0)

    def test_a_row_deleted_since_publish_cannot_surface(self) -> None:
        self.host._hypothesis_store = _FakeHypothesisStore()
        cue_id = self._cue(hid=99)
        self.assertIsNone(self.host.take_pool_cue("concept_hypothesis"))
        self.assertEqual(self._state(cue_id), "pending")

    def test_no_hypothesis_store_cannot_surface_the_cue(self) -> None:
        cue_id = self._cue()
        self.assertIsNone(self.host.take_pool_cue("concept_hypothesis"))
        self.assertEqual(self._state(cue_id), "pending")

    def test_nonleading_question_spends_ask_without_confirming_claim(self) -> None:
        row = _FakeHypothesis(7)
        self.host._hypothesis_store = _FakeHypothesisStore(row)
        cue_id = self._cue()
        self.store.patch_payload(cue_id, {"quality": {
            "version": 1, "check_question": "What helps you switch out of work mode?",
        }})
        self.assertIsNotNone(self.host.take_pool_cue("concept_hypothesis"))
        self.host._settle_pool_cues(
            user_text="hey", assistant_text="What helps you switch out of work mode?",
        )
        saved = self.store.get(cue_id)
        self.assertEqual(saved.state, STATE_AWAITING)
        self.assertEqual(saved.payload["asked_text"], "What helps you switch out of work mode?")
        self.assertEqual(row.asked_count, 1)
        self.assertEqual(row.support_count, 1)

    def test_topical_statement_and_unrelated_question_do_not_spend_ask(self) -> None:
        for text in (
            "Walking clears your head. I'll keep you company.",
            "Walking clears your head. Which movie should we watch?",
            'The flyer said, "Start here. Does walking clear your head? Give it a try."',
        ):
            with self.subTest(text=text):
                cue_id = self._cue()
                row = self.store.get(cue_id)
                self.store.mark_surfaced(cue_id)
                self.host._register_surfaced_cue(row)
                self.host._settle_pool_cues(
                    user_text="walking clears my head", assistant_text=text,
                    reply_vec=_vec(1, 0), assistant_message_id=99,
                )
                saved = self.store.get(cue_id)
                self.assertEqual(saved.ask_count, 0)
                self.assertEqual(saved.payload["feedback"][-1]["state"], "not_asked")

    def test_only_the_target_question_is_saved(self) -> None:
        cue_id = self._cue()
        row = self.store.get(cue_id)
        self.store.mark_surfaced(cue_id)
        self.host._register_surfaced_cue(row)
        self.host._settle_pool_cues(
            user_text="hello",
            assistant_text="Nice to see you. Does walking clear your head? Tea is ready.",
            assistant_message_id=99,
        )
        payload = self.store.get(cue_id).payload
        self.assertEqual(payload["asked_text"], "Does walking clear your head?")
        self.assertTrue(payload["ask_verified"])


class BroadcastTests(_Fixture):
    def test_a_used_cue_reaches_the_listener(self) -> None:
        seen: list[dict] = []
        self.host.add_cue_pool_listener(seen.append)
        self._surface("interest_drift", "film photography")
        self.host._settle_pool_cues(
            user_text="hi", assistant_text="into film photography lately",
        )
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["state"], "used")
        self.assertEqual(seen[0]["subject"], "film photography")

    def test_an_ignored_cue_is_not_broadcast(self) -> None:
        seen: list[dict] = []
        self.host.add_cue_pool_listener(seen.append)
        self._surface("interest_drift", "film photography")
        self.host._settle_pool_cues(user_text="hi", assistant_text="mm")
        self.assertEqual(seen, [])


class SurfaceTimeLedgerTests(_Fixture):
    """Cues whose content is chosen when the block renders.

    The gap family has no worker to draft ahead: the arming event is a
    duration, and which reflection or journal beat gets used depends on
    the message being answered. So the row is written at the moment it
    surfaces -- and from there it is an ordinary pool cue, which is the
    whole point of doing it this way.
    """

    # A reflection, which is what this cue's subject actually is -- a
    # sentence rather than a topic label, which is why its policy asks
    # for three shared content words instead of one.
    _SUBJECT = "whether the interview prep is leaving him any sleep"
    _TEXT = "Turning over: you've been thinking about this -- '...'"

    def _record(self):
        row = self.host.record_surfaced_cue(
            "turning_over", self._SUBJECT, self._TEXT,
        )
        self.assertIsNotNone(row)
        return row

    def test_recording_lands_the_row_already_surfaced(self) -> None:
        row = self._record()
        self.assertEqual(self._state(row.id), "surfaced")
        self.assertEqual(self._row(row.id).surfaced_count, 1)

    def test_a_miss_comes_back_for_the_next_render(self) -> None:
        """The leak this closes: a one-shot slot spent on a turn she ignored."""
        row = self._record()
        self.host._settle_pool_cues(
            user_text="what's for dinner", assistant_text="pasta, probably",
        )
        self.assertEqual(self._state(row.id), STATE_PENDING)

        again = self.host.take_pool_cue("turning_over")
        self.assertIsNotNone(again)
        self.assertEqual(again.id, row.id)
        self.assertEqual(again.text, self._TEXT)

    def test_using_it_retires_it(self) -> None:
        row = self._record()
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text=(
                "honestly I kept wondering whether the interview prep was "
                "leaving you any sleep"
            ),
        )
        self.assertEqual(self._state(row.id), STATE_USED)
        self.assertIsNone(self.host.take_pool_cue("turning_over"))

    def test_the_retry_budget_still_applies(self) -> None:
        row = self._record()
        for _ in range(3):
            self.host._settle_pool_cues(user_text="hi", assistant_text="mm")
            self.host.take_pool_cue("turning_over")
        self.assertEqual(self._state(row.id), STATE_EXPIRED)

    def test_recording_without_a_store_is_a_no_op(self) -> None:
        self.assertIsNone(
            _Host(None).record_surfaced_cue("turning_over", "x", "y"),
        )


class DraftAgeDisclosureTests(_Fixture):
    """K-time10 — cue text is frozen at draft time, then read much later.

    A worker writes the line while the user is away and it waits in the
    pool for a fitting moment. Pending rows have been observed surfacing
    44 hours after they were drafted, by which point "you've been
    wondering how his interview went" reads as a thought Aiko is having
    right now, and she relays it as fresh news.
    """

    def _age_cue(self, cue_id: int, hours: float) -> None:
        when = (
            timephrase.utcnow() - timedelta(hours=hours)
        ).isoformat()
        conn = self.store._conn()
        conn.execute(
            "UPDATE cue_pool SET created_at = ? WHERE id = ?", (when, cue_id),
        )
        conn.commit()

    def test_a_stale_cue_says_when_it_was_noticed(self) -> None:
        cue_id = self.store.add("interest_drift", "film photography", "cue")
        self._age_cue(cue_id, 30)
        row = self.host.take_pool_cue("interest_drift")
        self.assertIn("This thought was recorded", row.text)
        self.assertNotIn("you first noticed", row.text)
        self.assertIn("yesterday", row.text)
        self.assertIn("only if it matters", row.text)
        self.assertNotIn("sitting on", row.text)
        self.assertEqual(self.store.get(cue_id).text, "cue")

    def test_a_fresh_cue_is_left_clean(self) -> None:
        self.store.add("interest_drift", "film photography", "cue")
        row = self.host.take_pool_cue("interest_drift")
        self.assertEqual(row.text, "cue")

    def test_the_stored_row_is_not_rewritten(self) -> None:
        # The note is for this render only; post-turn accounting and any
        # later surfacing should see the producer's original wording.
        cue_id = self.store.add("interest_drift", "film photography", "cue")
        self._age_cue(cue_id, 30)
        self.host.take_pool_cue("interest_drift")
        self.assertEqual(self._row(cue_id).text, "cue")

    def test_the_note_does_not_disturb_the_used_verdict(self) -> None:
        cue_id = self.store.add(
            "interest_drift",
            "film photography",
            "Heads-up: you've been drawn to film photography.",
        )
        self._age_cue(cue_id, 30)
        self.host.take_pool_cue("interest_drift")
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text="I've been weirdly into film photography lately.",
        )
        self.assertEqual(self._state(cue_id), STATE_USED)


class SurfacingCadenceTests(_Fixture):
    """``surface_cooldown_hours``: how often she may open a *new* one.

    The types that carry it are rare by nature rather than by scarcity,
    and their rarity used to be an accident of production -- a worker
    that drafted one cue a fortnight surfaced one a fortnight.
    Deficit-driven scheduling keeps the shelf stocked, so the cadence had
    to move to where it is actually about the reader.

    ``self_callback`` is the type under test because it is the one with a
    non-zero cooldown; the rest have no cadence and must be unaffected.
    """

    def _queue(self, subject: str) -> int:
        return self.store.add("self_callback", subject, f"cue about {subject}")

    def test_a_second_new_cue_waits_out_the_window(self) -> None:
        self._queue("the restless stretch back in spring")
        self.assertIsNotNone(self.host.take_pool_cue("self_callback"))
        self._queue("wanting to get back into astronomy")
        self.assertIsNone(self.host.take_pool_cue("self_callback"))

    def test_a_retry_is_never_delayed_by_the_cadence(self) -> None:
        """An in-flight cue is unfinished business, not a new one."""
        cue_id = self._queue("the restless stretch back in spring")
        self.host.take_pool_cue("self_callback")
        self.host._settle_pool_cues(user_text="hi", assistant_text="mm")
        self.assertEqual(self._state(cue_id), STATE_PENDING)

        again = self.host.take_pool_cue("self_callback")
        self.assertIsNotNone(again)
        self.assertEqual(again.id, cue_id)

    def test_a_retry_is_reachable_from_behind_a_blocked_new_cue(self) -> None:
        """The reason the gate filters candidates instead of the winner.

        ``pending`` sorts unseen cues first, so the fresh row is the one
        offered up -- and rejecting it after the fact would hide the
        retry sitting directly behind it.
        """
        retried = self._queue("the restless stretch back in spring")
        self.host.take_pool_cue("self_callback")
        self.host._settle_pool_cues(user_text="hi", assistant_text="mm")
        fresh = self._queue("wanting to get back into astronomy")

        claimed = self.host.take_pool_cue("self_callback")
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.id, retried)
        self.assertEqual(self._state(fresh), STATE_PENDING)

    def test_a_used_cue_still_counts_as_a_recent_surfacing(self) -> None:
        """Landing one is the strongest reason not to open another."""
        self._queue("the restless stretch back in spring")
        self.host.take_pool_cue("self_callback")
        self.host._settle_pool_cues(
            user_text="hey",
            assistant_text=(
                "funny, I told you about that restless stretch back in "
                "spring -- it's settled down"
            ),
        )
        self._queue("wanting to get back into astronomy")
        self.assertIsNone(self.host.take_pool_cue("self_callback"))

    def test_force_ignores_the_cadence(self) -> None:
        self._queue("the restless stretch back in spring")
        self.host.take_pool_cue("self_callback")
        self._queue("wanting to get back into astronomy")
        self.assertIsNotNone(
            self.host.take_pool_cue("self_callback", force=True),
        )

    def test_a_type_without_a_cadence_is_untouched(self) -> None:
        self.store.add("interest_drift", "film photography", "cue")
        self.store.add("interest_drift", "bread", "cue")
        self.assertIsNotNone(self.host.take_pool_cue("interest_drift"))
        self.assertIsNotNone(self.host.take_pool_cue("interest_drift"))


class SelfCorrectionPoolTests(_Fixture):
    """K38's owed correction, now that it outlives the process."""

    _SUBJECT = "I really love hiking in the mountains."

    def test_an_owed_correction_survives_a_restart(self) -> None:
        """The concrete thing the in-memory slot could not do.

        A crash or a restart between the slip and the next turn used to
        drop the correction silently, leaving Aiko's wrong statement
        standing as the last word on it.
        """
        self.store.add("self_correction", self._SUBJECT, "Heads-up: ...")
        restarted = _Host(self.store)
        row = restarted.take_pool_cue("self_correction")
        self.assertIsNotNone(row)
        self.assertEqual(row.text, "Heads-up: ...")

    def test_owning_the_correction_retires_it(self) -> None:
        cue_id = self._surface(
            "self_correction", self._SUBJECT, "Heads-up: ...",
        )
        self.host._settle_pool_cues(
            user_text="wait, really?",
            assistant_text=(
                "oh hang on, I had that backwards -- I love hiking in the "
                "mountains, I don't hate it"
            ),
        )
        self.assertEqual(self._state(cue_id), STATE_USED)

    def test_reading_past_it_gets_one_more_turn_then_stops(self) -> None:
        cue_id = self._surface(
            "self_correction", self._SUBJECT, "Heads-up: ...",
        )
        self.host._settle_pool_cues(user_text="ok", assistant_text="anyway")
        self.assertEqual(self._state(cue_id), STATE_PENDING)
        self.host.take_pool_cue("self_correction")
        self.host._settle_pool_cues(user_text="ok", assistant_text="anyway")
        self.assertEqual(self._state(cue_id), STATE_EXPIRED)


class NoStoreTests(unittest.TestCase):
    """A session without a pool must behave as it did before one existed."""

    def test_every_entry_point_is_a_no_op(self) -> None:
        host = _Host(None)
        self.assertIsNone(host.take_pool_cue("interest_drift"))
        self.assertIsNone(host.record_surfaced_cue("turning_over", "a", "b"))
        self.assertFalse(host._queue_pool_cue("self_correction", "a", "b"))
        host._settle_pool_cues(user_text="a", assistant_text="b")
        host._settle_awaiting_cues(user_text="a")


if __name__ == "__main__":
    unittest.main()
