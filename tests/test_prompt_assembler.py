"""Tests for the budget-aware prompt assembler.

Covers the new ``assemble_with_budget`` entry point: per-block accounting,
verbatim-deduplication against the rolling summary, and overflow detection.
"""
from __future__ import annotations

import ast
import inspect
import logging
import tempfile
import textwrap
import unittest
from pathlib import Path

from app.core.infra.chat_database import ChatDatabase, MessageRow
from app.core.conversation.clarification_reply import (
    REFERENCE_FOLLOWUP, REFERENCE_QUESTION, revised_choice,
)
from app.core.conversation.stance import StanceInputs, admits_offer
from app.core.session.prompt_assembler import (
    PromptAssembler,
    PromptTelemetry,
    _BLOCK_TIER_OF,
    _PROMPT_BLOCK_TIERS,
    block_char_table,
    _build_motion_grammar_addendum,
    _build_outfit_grammar_addendum,
    _build_overlay_grammar_addendum,
)
from app.core.session.prompt_support import _SPEECH_GRAMMAR_ADDENDUM


class ProviderOutcomeTests(unittest.TestCase):
    def test_self_revision_only_changes_the_prompt_for_an_explicit_replacement(self):
        original = "The clay vase is tall and the glass vase is short. Which size is it?"
        revision = "The glass one, sorry, I meant the clay one."
        with _TempDb() as db:
            session = "default:revision"
            db.add_message(session, "user", original)
            db.add_message(session, "assistant", REFERENCE_QUESTION)
            mid = db.add_message(session, "user", revision)
            assembler = _make_assembler(db, persona_text="P")
            messages, _ = assembler.assemble_with_budget(
                session, revision, current_user_message_id=mid, context_window=4096,
                response_budget=256,
            )
            self.assertEqual(messages[-1]["content"], "The clay one.")
            self.assertEqual(db.get_message_row(mid).content, revision)
        for unchanged in (
            "The glass one, scratch that, the other one.",
            "The glass one, sorry, I meant the brass one.",
            "The glass one or the clay one.",
            "The glass one. I meant the clay one. Don't move it.",
            "The glass one. I meant the clay one?",
        ):
            self.assertEqual(revised_choice(unchanged, original), unchanged)

    def test_reference_choice_keeps_the_exchange_in_speaker_order_for_one_turn(self):
        with _TempDb() as db:
            session = "default:selection"
            original = "The yellow bag is upstairs and the red one is outside. Where is it?"
            db.add_message(session, "user", original)
            question = db.add_message(session, "assistant", REFERENCE_QUESTION)
            choice = "The red one."
            mid = db.add_message(session, "user", choice)
            assembler = _make_assembler(db, persona_text="P")
            messages, telemetry = assembler.assemble_with_budget(
                session, choice, current_user_message_id=mid, context_window=4096,
                response_budget=256,
            )
            self.assertIn(REFERENCE_FOLLOWUP, messages[0]["content"])
            self.assertNotIn("Prior clarification:", messages[0]["content"])
            self.assertEqual([m["role"] for m in messages[1:]], ["user", "assistant", "user"])
            self.assertTrue(messages[1]["content"].endswith(original))
            self.assertTrue(messages[2]["content"].endswith(REFERENCE_QUESTION))
            self.assertEqual(messages[3]["content"], choice)
            self.assertIn("current_reply_guidance", telemetry.block_chars)
            self.assertEqual(db.get_message_row(question).content, REFERENCE_QUESTION)
            db.add_message(session, "assistant", "Outside.")
            later, _ = assembler.assemble_with_budget(
                session, "Thanks.", context_window=4096, response_budget=256,
            )
            self.assertNotIn(REFERENCE_FOLLOWUP, later[0]["content"])

    def test_answered_clarification_is_preserved_as_context_for_the_next_reply(self) -> None:
        with _TempDb() as db:
            session = "default:arrival"
            db.add_message(session, "user", "Draft an arrival text for Mira.")
            question_id = db.add_message(session, "assistant", "What time should I use?")
            assembler = _make_assembler(db, persona_text="P")
            messages, telemetry = assembler.assemble_with_budget(
                session, "3 PM.", context_window=4096, response_budget=256,
            )
            self.assertIn("Prior clarification:", messages[0]["content"])
            self.assertIn("What time should I use?", messages[0]["content"])
            self.assertEqual([message["role"] for message in messages[1:]], ["user", "user"])
            self.assertEqual(messages[-1]["content"], "3 PM.")
            self.assertEqual(db.get_message_row(question_id).content, "What time should I use?")
            self.assertIn("current_reply_guidance", telemetry.block_chars)

    def test_calendar_anticipation_is_t6_staged_and_prefix_stable(self) -> None:
        from datetime import datetime, timezone
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.core.goals.calendar import CalendarStore
        from app.core.proactive.calendar_anticipation import CalendarAnticipationWorker
        from app.core.proactive.cue_store import CueStore
        from app.core.session.conversation_situation_mixin import ConversationSituationMixin
        from app.core.session.cue_pool_mixin import CuePoolMixin

        with _TempDb() as db, patch(
            "app.core.infra.timephrase.utcnow",
            return_value=datetime(2026, 9, 30, tzinfo=timezone.utc),
        ):
            class Host(ConversationSituationMixin, CuePoolMixin):
                pass

            host = Host()
            host._chat_db, host._user_id = db, "owner"
            host._settings = SimpleNamespace(agent=SimpleNamespace(
                calendar_anticipation_enabled=True,
            ))
            host._cue_store = CueStore(db, user_id="owner")
            calendar = CalendarStore(db, "owner")
            event = calendar.create(
                title="Portfolio review", starts_at="2026-10-01T08:00:00Z",
                ends_at="2026-10-01T09:00:00Z",
            )
            worker = CalendarAnticipationWorker(
                calendar_provider=lambda: calendar, pool_provider=lambda: host._cue_store,
                enabled_provider=lambda: True,
            )
            worker.run()
            row = host._cue_store.pending(worker.name)[0]
            assembler = _make_assembler(db, persona_text="Stable persona.")
            assembler.set_inner_life_providers(
                calendar_anticipation=host._render_calendar_anticipation_block,
                stance_admission=lambda offered, text, block: admits_offer(
                    StanceInputs(blocks=offered, user_text=text), block,
                ),
                vocal_tone=lambda: "Stable affect sentinel",
            )
            prefixes = []
            for text, preview in (
                ("A quiet afternoon", True), ("How does this work?", True),
                ("Cancel my review", True), ("That fixed it, thanks!", True),
                ("A quiet afternoon", False),
            ):
                _, telemetry = assembler.assemble_with_budget(
                    "chat", text, context_window=32000, response_budget=512, preview=preview,
                )
                prefixes.append(telemetry.system_prompt.split("Stable affect sentinel")[0])
                self.assertEqual("Portfolio review" in telemetry.system_prompt, "quiet" in text)
                self.assertEqual(host._cue_store.get(row.id).surfaced_count, 0 if preview else 1)
            self.assertEqual(len(set(prefixes)), 1)
            self.assertEqual(_BLOCK_TIER_OF["calendar_anticipation_block"], "T6_detectors")
            calendar.update(event["id"], cancel=True)
            self.assertEqual(host._render_calendar_anticipation_block("A quiet afternoon"), "")

    def test_cross_type_choice_preserves_cached_prefix_and_unspent_losers(self) -> None:
        from app.core.proactive.cue_store import CueStore
        from app.core.session.cue_pool_mixin import CuePoolMixin

        with _TempDb() as db:
            store = CueStore(db)

            class Host(CuePoolMixin):
                _cue_store = store

            host = Host()
            drift = store.add("interest_drift", "lenses", "Drift candidate")
            thought = store.add("second_thought", "camera framing", "Specific unfinished thought")
            assembler = _make_assembler(db, persona_text="Stable persona.")
            assembler.set_inner_life_providers(
                interest_drift=lambda text: host.take_pool_cue("interest_drift").text,
                second_thought=lambda text: host.take_pool_cue("second_thought").text,
                stance_admission=lambda offered, text, block: admits_offer(
                    StanceInputs(blocks=offered, user_text=text), block,
                ),
                user_correction=lambda: "An owed repair",
                task_cues=lambda: "An owed task result",
                vocal_tone=lambda: "Stable affect sentinel",
            )
            prefixes = []
            for text, preview in (("lenses", True), ("What are lenses?", True), ("lenses", False)):
                _, telemetry = assembler.assemble_with_budget(
                    "s1", text, context_window=32000, response_budget=512, preview=preview,
                )
                prefixes.append(telemetry.system_prompt.split("Stable affect sentinel")[0])
                self.assertIn("An owed repair", telemetry.system_prompt)
                self.assertIn("An owed task result", telemetry.system_prompt)
                self.assertNotIn("Drift candidate", telemetry.system_prompt)
                self.assertEqual(
                    "Specific unfinished thought" in telemetry.system_prompt, "?" not in text,
                )
                self.assertEqual(store.get(drift).surfaced_count, 0)
                self.assertEqual(store.get(thought).surfaced_count, 0 if preview else 1)
            self.assertEqual(prefixes[0], prefixes[1])
            self.assertEqual(prefixes[1], prefixes[2])
            self.assertTrue(all("Stable persona." in prefix for prefix in prefixes))

    def test_media_context_is_nonsteering_and_survives_aggressive_assembly(self) -> None:
        from app.core.conversation.media_thread import MediaThreadStore
        from app.core.conversation.stance import OPTIONAL_OFFER_BLOCKS

        with _TempDb() as db:
            store = MediaThreadStore(db, "s1")
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler.set_inner_life_providers(media_context=store.render)
            for aggressive in (False, True):
                _, telemetry = assembler.assemble_with_budget(
                    "s1", "I started Glass Harbor chapter 4.", context_window=32000,
                    response_budget=512, aggressive=aggressive, preview=True,
                )
                self.assertIn("completed through chapter 3", telemetry.system_prompt)
                self.assertGreater(telemetry.block_chars["media_context_block"], 0)
                self.assertIsNone(store.load())
            self.assertEqual(_BLOCK_TIER_OF["media_context_block"], "T6_detectors")
            self.assertNotIn("media_context_block", OPTIONAL_OFFER_BLOCKS)

    def test_shared_interest_respects_the_current_story_in_preview_and_on_commit(self) -> None:
        from app.core.proactive.cue_store import CueStore
        from app.core.session.conversation_situation_mixin import ConversationSituationMixin
        from app.core.session.cue_pool_mixin import CuePoolMixin

        with _TempDb() as db:
            store = CueStore(db)

            class Host(ConversationSituationMixin, CuePoolMixin):
                _cue_store = store
                session_key = "studio"

                def _topic_rank_inputs(self, user_text):
                    return [1.0, 0.0], 0.5

            host = Host()
            cue = "The smaller room makes the shorter portrait lens worth considering."
            cue_id = store.add("interest_continuation", "portrait lenses", cue,
                               payload={"session_id": host.session_key})
            foreign = "A thought from the other conversation."
            foreign_id = store.add("interest_continuation", "portrait lens framing", foreign,
                                   payload={"session_id": "other"}, embedding=[1.0, 0.0])
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler.set_inner_life_providers(
                interest_continuation=host._render_interest_continuation_block,
            )
            for text, budget, preview, included, count in (
                ("I got tickets to the festival!", 500, True, False, 0),
                ("Back to portrait lenses.", 30, False, False, 0),
                ("Back to portrait lenses.", 500, True, True, 0),
                ("Back to portrait lenses.", 500, False, True, 1),
            ):
                assembler._handling_notes_budget_chars = budget
                _, telemetry = assembler.assemble_with_budget(
                    host.session_key, text, context_window=32000, response_budget=512,
                    preview=preview,
                )
                self.assertEqual(cue in telemetry.system_prompt, included)
                self.assertNotIn(foreign, telemetry.system_prompt)
                self.assertIsNotNone(store.available(foreign_id))
                self.assertEqual("Their answer stands" in telemetry.system_prompt, included)
                self.assertEqual(store.get(cue_id).surfaced_count, count)
                if count == 0:
                    self.assertIsNotNone(store.available(cue_id))
                if budget == 30:
                    self.assertEqual(telemetry.surfacing_trace[-1]["declines"][
                        "interest_continuation_block"], "handling_budget")

            next_id = store.add("interest_continuation", "camera framing", "A different angle.",
                                payload={"session_id": host.session_key})
            assembler.assemble_with_budget(host.session_key, "I got tickets to the festival!",
                                           context_window=32000, response_budget=512)
            self.assertEqual(store.get(next_id).state, "expired")
            refused_id = store.add("interest_continuation", "print sizes", "Try a larger print.",
                                   payload={"session_id": host.session_key})
            _, telemetry = assembler.assemble_with_budget(
                host.session_key, "Let's drop the print sizes.", context_window=32000,
                response_budget=512,
            )
            self.assertNotIn("Try a larger print.", telemetry.system_prompt)
            self.assertEqual(store.get(refused_id).state, "expired")
            self.assertIsNotNone(store.available(foreign_id))

    def test_completion_defers_optional_providers_before_consumption(self) -> None:
        with _TempDb() as db:
            calls = []

            def optional(*_args):
                calls.append("offered")
                return "Optional subject"

            assembler = _make_assembler(db, persona_text="Persona.")
            assembler.set_inner_life_providers(
                initiative=optional, curiosity_seeds=optional, second_thought=optional,
                user_correction=lambda: "An owed repair",
                task_cues=lambda: "An owed task result",
            )
            for options in ({}, {"preview": True}, {"aggressive": True}):
                _, telemetry = assembler.assemble_with_budget(
                    "s1", "That fixed it, thanks!", context_window=32000,
                    response_budget=512, **options,
                )
                self.assertEqual(calls, [])
                self.assertNotIn("Optional subject", telemetry.system_prompt)
                self.assertIn("An owed repair", telemetry.system_prompt)
                self.assertIn("An owed task result", telemetry.system_prompt)
                self.assertEqual(
                    telemetry.surfacing_trace[-1]["declines"]["initiative_block"],
                    "completed_exchange",
                )
            assembler.assemble_with_budget(
                "s1", "A new topic", context_window=32000, response_budget=512,
            )
            self.assertTrue(calls)

    def test_explicit_ending_preserves_available_cue_and_owed_count(self) -> None:
        from app.core.proactive.cue_store import CueStore
        from scripts.stopping_point_cases import CUE, OWED, setup_chat

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona.")
            setup_chat("owed", db, assembler, None)
            store = CueStore(db)
            cid = int(db.kv_get("trial.cue"))
            for line in ("That's exactly what I needed.", "That is just what I needed!"):
                _, info = assembler.assemble_with_budget(
                    "s1", line, context_window=32000, response_budget=512)
                self.assertIn(OWED, info.system_prompt)
                self.assertNotIn(CUE, info.system_prompt)
                self.assertEqual(store.available(cid).surfaced_count, 0)
            _, info = assembler.assemble_with_budget(
                "s1", "The coast.", context_window=32000, response_budget=512)
            self.assertIn(CUE, info.system_prompt)
            self.assertEqual(store.get(cid).surfaced_count, 1)

    def test_pooled_share_choice_and_preview_are_not_consumption(self) -> None:
        from app.core.proactive.cue_store import CueStore
        from app.core.session.cue_pool_mixin import CuePoolMixin

        with _TempDb() as db:
            store = CueStore(db)

            class Host(CuePoolMixin):
                _cue_store = store

            host = Host()
            drift = store.add("interest_drift", "lenses", "Interest observation")
            wander = store.add("associative_wander", "lenses", "Associative observation")
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler.set_inner_life_providers(
                interest_drift=lambda text: host.take_pool_cue("interest_drift").text,
                associative_wander=lambda text: host.take_pool_cue("associative_wander").text,
                stance_admission=lambda offered, text, block: block == "associative_wander_block",
            )
            for preview in (True, False):
                _, telemetry = assembler.assemble_with_budget(
                    "s1", "lenses", context_window=32000, response_budget=512, preview=preview,
                )
                self.assertNotIn("Interest observation", telemetry.system_prompt)
                self.assertIn("Associative observation", telemetry.system_prompt)
                self.assertEqual(store.get(drift).surfaced_count, 0)
                self.assertEqual(store.get(wander).surfaced_count, 0 if preview else 1)

    def test_essential_repair_survives_while_optional_bundle_drops(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler._handling_notes_budget_chars = 100
            assembler.set_inner_life_providers(
                user_correction=lambda: "Corrected fact",
                interest_drift=lambda text: "An optional thought",
            )
            _, telemetry = assembler.assemble_with_budget(
                "s1", "hello", context_window=32000, response_budget=512,
            )
            self.assertIn("Corrected fact", telemetry.system_prompt)
            self.assertIn("Honor the user's correction", telemetry.system_prompt)
            self.assertNotIn("An optional thought", telemetry.system_prompt)
            self.assertEqual(
                telemetry.surfacing_trace[-1]["declines"]["interest_drift_block"],
                "handling_budget",
            )

    def test_research_and_personal_reflections_wait_for_their_handling(self) -> None:
        from app.core.proactive.cue_accounting import CUE_POLICIES
        from app.core.proactive.cue_store import CueStore
        from app.core.session.cue_pool_mixin import CuePoolMixin
        from app.core.session.prompt_assembler_helpers_mixin import _PROTECTED_HANDLING

        for cue_type, provider, wording in (
            ("research_result", "idle_seeds", "A search excerpt mentions floating gardens."),
            ("growth_witness", "growth_witness", "I felt more at ease making things together."),
        ):
            with self.subTest(cue_type=cue_type), _TempDb() as db:
                store = CueStore(db)

                class Host(CuePoolMixin):
                    _cue_store = store

                host = Host()
                cue_id = store.add(cue_type, "gardens", wording)
                policy = CUE_POLICIES[cue_type]
                note = policy.essential_handling
                repair = _PROTECTED_HANDLING["user_correction_block"]
                exact = len("\n\n".join((repair, note)))
                assembler = _make_assembler(db, persona_text="Persona.")
                assembler.set_inner_life_providers(
                    user_correction=lambda: "We planted mint.",
                    **{provider: lambda kind=cue_type, pool=host: pool.take_pool_cue(kind).text},
                )
                for budget, preview, included, count in (
                    (exact - 1, False, False, 0), (exact, True, True, 0), (exact, False, True, 1),
                ):
                    assembler._handling_notes_budget_chars = budget
                    _, result = assembler.assemble_with_budget(
                        "s1", "Tell me about gardens.", context_window=32000,
                        response_budget=512, preview=preview,
                    )
                    self.assertIn(repair, result.system_prompt)
                    self.assertEqual(wording in result.system_prompt, included)
                    self.assertEqual(note in result.system_prompt, included)
                    self.assertEqual(bool(result.block_chars[policy.block]), included)
                    omissions = result.surfacing_trace[-1]["handling"]["bundles_omitted"]
                    self.assertEqual(policy.block in omissions, not included)
                    self.assertEqual(store.get(cue_id).surfaced_count, count)

    def test_idle_thought_in_the_research_slot_keeps_its_own_meaning(self) -> None:
        from app.core.proactive.cue_accounting import CUE_POLICIES

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler._handling_notes_budget_chars = 1
            thought = "While folding paper I wondered how small a crane could be."
            assembler.set_inner_life_providers(idle_seeds=lambda: thought)
            _, result = assembler.assemble_with_budget(
                "s1", "I tried origami.", context_window=32000, response_budget=512,
            )
            self.assertIn(thought, result.system_prompt)
            self.assertNotIn(CUE_POLICIES["research_result"].essential_handling,
                             result.system_prompt)
            self.assertNotIn("idle_seeds_block",
                             result.surfacing_trace[-1]["handling"]["bundles_omitted"])

    def test_assembly_keeps_provider_error_category(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona.")

            def broken():
                raise RuntimeError("private text")

            assembler.set_inner_life_providers(vocal_tone=broken, vitality=broken)
            _, telemetry = assembler.assemble_with_budget(
                "s1", "hello", context_window=32000, response_budget=512,
            )
            self.assertEqual(
                telemetry.provider_outcomes["vocal_tone"],
                {"state": "error", "error": "RuntimeError"},
            )
            self.assertEqual(telemetry.provider_failures, {"vitality": 1, "vocal_tone": 1})

    def test_declining_a_cue_preserves_identical_correction_and_selected_cue(self) -> None:
        from app.core.proactive.cue_store import CueStore
        from app.core.session.cue_pool_mixin import CuePoolMixin

        with _TempDb() as db:
            store = CueStore(db)

            class Host(CuePoolMixin):
                _cue_store = store

            host = Host()
            wording = "The open studio is on Saturday."
            wander = store.add("associative_wander", "studio", wording)
            assembler = _make_assembler(db, persona_text="Persona.")
            assembler.set_inner_life_providers(
                user_correction=lambda: wording,
                interest_drift=lambda text: wording,
                associative_wander=lambda text: host.take_pool_cue("associative_wander").text,
                stance_admission=lambda offered, text, block: block == "associative_wander_block",
            )
            for preview in (True, False):
                _, telemetry = assembler.assemble_with_budget(
                    "s1", "studio", context_window=32000, response_budget=512, preview=preview,
                )
                self.assertEqual(telemetry.system_prompt.count(wording), 2)
                self.assertEqual(telemetry.block_chars["interest_drift_block"], 0)
                self.assertEqual(telemetry.block_chars["associative_wander_block"], len(wording))
                self.assertEqual(store.get(wander).surfaced_count, 0 if preview else 1)

    def test_handling_budget_drops_only_the_optional_slot_when_text_matches(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Authoritative shared wording.")
            assembler._handling_notes_budget_chars = 100
            assembler.set_inner_life_providers(
                user_correction=lambda: "Corrected fact",
                interest_drift=lambda text: "Authoritative shared wording.",
            )
            _, telemetry = assembler.assemble_with_budget(
                "s1", "hello", context_window=32000, response_budget=512,
            )
            self.assertEqual(telemetry.system_prompt.count("Authoritative shared wording."), 1)
            self.assertTrue(telemetry.system_prompt.startswith("Authoritative shared wording."))
            self.assertEqual(telemetry.block_chars["interest_drift_block"], 0)
            handling = telemetry.surfacing_trace[-1]["handling"]
            self.assertNotIn("interest_drift_block", handling["note_chars"])
            self.assertGreater(handling["note_chars"]["user_correction_block"], 0)

    def test_empty_error_and_unwired_are_distinct_without_content(self) -> None:
        from app.core.session.prompt_support import ProviderTimings, _safe_provider

        timings = ProviderTimings()

        def broken():
            raise ValueError("private source text")

        self.assertEqual(_safe_provider(None, timing_sink=timings, timing_name="missing"), "")
        self.assertEqual(_safe_provider(lambda: "  ", timing_sink=timings, timing_name="empty"), "")
        self.assertEqual(_safe_provider(broken, timing_sink=timings, timing_name="broken"), "")
        self.assertEqual(
            _safe_provider(lambda: " cue ", timing_sink=timings, timing_name="good"), "cue",
        )
        self.assertEqual(timings.outcomes["missing"]["state"], "unwired")
        self.assertEqual(timings.outcomes["empty"]["state"], "empty")
        self.assertEqual(timings.outcomes["good"]["state"], "rendered")
        self.assertEqual(timings.outcomes["broken"], {"state": "error", "error": "ValueError"})
        self.assertNotIn("private", str(timings.outcomes))
        self.assertGreaterEqual(timings["broken"], 0)


class _TempDb:
    """Context manager that yields a fresh ChatDatabase under a tmpdir.

    Closes the SQLite connection on exit so Windows can clean up the temp
    directory (sqlite holds the file open otherwise).
    """

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._db: ChatDatabase | None = None

    def __enter__(self) -> ChatDatabase:
        path = Path(self._tmp.name) / "test.db"
        self._db = ChatDatabase(path)
        return self._db

    def __exit__(self, *exc_info: object) -> None:
        if self._db is not None:
            conn = getattr(self._db._local, "conn", None)
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        try:
            self._tmp.cleanup()
        except Exception:
            pass


def _make_assembler(
    db: ChatDatabase,
    persona_text: str | None = None,
    *,
    cue_register_rotation_enabled: bool = False,
) -> PromptAssembler:
    """Build an assembler with a controllable persona file (or none).

    K51 cue-register rotation defaults OFF here so the dozens of
    legacy provider-slot tests keep asserting against the literal
    ``Heads-up:`` producers emit. ``CueRegisterRotationTests`` opts in
    explicitly to exercise the rotation path.
    """
    if persona_text is None:
        persona_path = Path("data/persona/aiko_companion.txt")
        return PromptAssembler(
            db,
            persona_path=persona_path,
            recent_window=20,
            cue_register_rotation_enabled=cue_register_rotation_enabled,
        )
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8",
    )
    tmp.write(persona_text)
    tmp.close()
    return PromptAssembler(
        db,
        persona_path=Path(tmp.name),
        recent_window=20,
        cue_register_rotation_enabled=cue_register_rotation_enabled,
    )


class PromptAssemblerBudgetTests(unittest.TestCase):
    def test_per_block_token_accounting(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona body line.")
            db.save_summary(
                session_id="s1",
                summary="• earlier: she liked sushi.",
                summary_tokens=10,
                messages_summarized=0,
            )
            db.add_message(
                session_id="s1",
                role="user",
                content="hello",
                token_count=2,
            )

            messages, telem = assembler.assemble_with_budget(
                "s1",
                "what about ramen",
                context_window=4096,
                response_budget=512,
            )

            self.assertIsInstance(telem, PromptTelemetry)
            self.assertGreater(telem.persona_tokens, 0)
            self.assertGreater(telem.summary_tokens, 0)
            self.assertGreater(telem.user_tokens, 0)
            # All blocks are folded into the system prompt counter.
            self.assertGreaterEqual(
                telem.system_tokens,
                telem.persona_tokens + telem.summary_tokens,
            )
            self.assertEqual(messages[0]["role"], "system")
            # Last message is always the new user turn.
            self.assertEqual(messages[-1]["content"], "what about ramen")
            self.assertTrue(telem.summary_active)

    def test_verbatim_drops_messages_already_in_summary(self) -> None:
        """If the summary covers messages 1..3, only msg #4+ go verbatim."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            for i in range(5):
                db.add_message(
                    session_id="s2",
                    role="user" if i % 2 == 0 else "assistant",
                    content=f"old-msg-{i}",
                    token_count=2,
                )
            # Mark the first 3 messages as already summarized.
            db.save_summary(
                session_id="s2",
                summary="bullet summary of 3 msgs",
                summary_tokens=8,
                messages_summarized=3,
            )

            messages, telem = assembler.assemble_with_budget(
                "s2",
                "next",
                context_window=4096,
                response_budget=512,
            )

            verbatim = [m for m in messages if m["role"] in ("user", "assistant")]
            verbatim_user_inputs = [
                m for m in verbatim if m.get("content") != "next"
            ]
            # Only msgs with id > 3 should remain (so 2 verbatim turns).
            self.assertLessEqual(len(verbatim_user_inputs), 2)
            for msg in verbatim_user_inputs:
                # The first 3 ("old-msg-0", "old-msg-1", "old-msg-2") must
                # not appear since the summary already covers them.
                self.assertNotIn(msg["content"], {"old-msg-0", "old-msg-1", "old-msg-2"})
            self.assertEqual(telem.summary_messages, 3)
            self.assertTrue(telem.summary_active)

    def test_compaction_triggered_when_budget_overflows(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            # Stuff a fat history that won't fit in a tiny window.
            big = "word " * 500  # ~500 tokens
            for i in range(10):
                db.add_message(
                    session_id="s3",
                    role="user" if i % 2 == 0 else "assistant",
                    content=big,
                    token_count=500,
                )

            _, telem = assembler.assemble_with_budget(
                "s3",
                "next",
                context_window=2048,
                response_budget=256,
            )
            # Either compaction was triggered or messages were aggressively
            # dropped to fit -- both are valid signals the budget is tight.
            self.assertTrue(
                telem.compaction_triggered or telem.history_messages_dropped > 0,
            )

    def test_aggressive_mode_reserves_floors_not_blank(self) -> None:
        """Under the unified budget, aggressive mode keeps the reserved
        relevant_context region (degrade_level 2, floors only) rather than
        blanking it -- history is squished first instead."""
        from app.core.session.context_budget_selector import RelevantContext

        seen: dict[str, int] = {}

        def _provider(**kw: object) -> RelevantContext:
            seen["degrade_level"] = int(kw.get("degrade_level", -1))  # type: ignore[arg-type]
            return RelevantContext(
                text="Relevant context: she likes sushi.",
                stage_ms={"query_embedding": 16.125, "graph_candidates": 2.5},
                graph_stage_ms={"core_selection": 2.125, "remaining": 0.375},
            )

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            assembler.set_relevant_context_provider(_provider)
            db.add_message(
                session_id="s4", role="user", content="prior", token_count=2,
            )

            _, telem_normal = assembler.assemble_with_budget(
                "s4", "hello", context_window=4096, response_budget=256,
                aggressive=False,
            )
            self.assertGreater(telem_normal.rag_tokens, 0)
            self.assertEqual(telem_normal.as_dict()["context_stage_ms"],
                             {"query_embedding": 16.12, "graph_candidates": 2.5})
            self.assertEqual(telem_normal.as_dict()["graph_stage_ms"],
                             {"core_selection": 2.12, "remaining": 0.38})
            self.assertEqual(seen["degrade_level"], 0)

            msgs_aggr, telem_aggr = assembler.assemble_with_budget(
                "s4", "hello", context_window=4096, response_budget=256,
                aggressive=True,
            )
            # Region is still reserved (not blanked) but at floors-only.
            self.assertGreater(telem_aggr.rag_tokens, 0)
            self.assertEqual(seen["degrade_level"], 2)
            self.assertIn("she likes sushi", msgs_aggr[0]["content"])


class StanceAdmissionTests(unittest.TestCase):
    def test_selected_cue_moves_next_to_handling_without_more_prompt_text(self) -> None:
        from types import SimpleNamespace

        from app.core.infra.agent_settings import AgentSettings
        from app.core.proactive.cue_store import CueStore
        from app.core.session.cue_pool_mixin import CuePoolMixin
        from app.core.session.inner_life_part3 import InnerLifePart3Mixin

        class Host(InnerLifePart3Mixin, CuePoolMixin):
            user_display_name = "the user"

            def _last_reply_was_anaphoric(self):
                return False

        with _TempDb() as db:
            host = Host()
            host._settings = SimpleNamespace(agent=AgentSettings())
            host._cue_store = CueStore(db)
            cue_id = host._cue_store.add("interest_drift", "lenses", "Selected lens observation")
            assembler = _make_assembler(
                db, persona_text=(
                    "Stable persona.\n\nWhen your interests shift over time:\n"
                    "- Handle the selected observation briefly.\n"
                ),
            )
            assembler.set_inner_life_providers(
                interest_drift=lambda text: host.take_pool_cue("interest_drift").text,
                curiosity_gradient=lambda text: "A different possible question",
                user_correction=lambda: "An owed repair",
                stance_admission=host._admit_stance_offer,
                stance=host._render_stance_block,
            )
            host._settings.agent.stance_block_enabled = False
            _, baseline = assembler.assemble_with_budget(
                "focus", "lenses", context_window=32000, response_budget=512, preview=True,
            )
            self.assertEqual(host._cue_store.get(cue_id).surfaced_count, 0)
            host._settings.agent.stance_block_enabled = True
            _, focused = assembler.assemble_with_budget(
                "focus", "lenses", context_window=32000, response_budget=512,
            )
            self.assertLess(baseline.system_prompt.index("Selected lens observation"),
                            baseline.system_prompt.index("A different possible question"))
            self.assertLess(focused.system_prompt.index("A different possible question"),
                            focused.system_prompt.index("Selected lens observation"))
            self.assertLess(focused.system_prompt.index("Selected lens observation"),
                            focused.system_prompt.index("Handle the selected observation briefly"))
            self.assertEqual(len(focused.system_prompt), len(baseline.system_prompt))
            self.assertEqual(focused.block_chars, baseline.block_chars)
            self.assertEqual(focused.system_prompt.count("Selected lens observation"), 1)
            self.assertIn("An owed repair", focused.system_prompt)
            self.assertEqual(host._cue_store.get(cue_id).surfaced_count, 1)
            self.assertEqual(
                focused.surfacing_trace[-1]["optional_choice"]["focused_block"],
                "interest_drift_block",
            )

    def test_direct_question_does_not_claim_curiosity_seeds(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            claimed: list[str] = []
            assembler.set_inner_life_providers(
                curiosity_seeds=lambda: claimed.append("seed") or "Quiet curiosity: stars",
                stance_admission=lambda offered, text, block: admits_offer(
                    StanceInputs(blocks=offered, user_text=text), block,
                ),
            )

            messages, _ = assembler.assemble_with_budget(
                "s", "what happened?", context_window=4096, response_budget=256,
            )

            self.assertEqual(claimed, [])
            self.assertNotIn("Quiet curiosity: stars", messages[0]["content"])

    def test_a_stronger_offer_leaves_curiosity_unclaimed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            claimed: list[str] = []
            assembler.set_inner_life_providers(
                initiative=lambda _: "This turn is yours.",
                curiosity_seeds=lambda: claimed.append("seed") or "Quiet curiosity: stars",
                stance_admission=lambda offered, text, block: admits_offer(
                    StanceInputs(blocks=offered, user_text=text), block,
                ),
            )

            messages, _ = assembler.assemble_with_budget(
                "s", "hello", context_window=4096, response_budget=256,
            )

            self.assertEqual(claimed, [])
            self.assertIn("This turn is yours.", messages[0]["content"])

    def test_admitted_seed_keeps_its_prompt_position(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            claimed: list[str] = []
            assembler.set_inner_life_providers(
                curiosity_seeds=lambda: claimed.append("seed") or "Quiet curiosity: stars",
                knowledge_grounding=lambda _: "Known detail: light",
                stance_admission=lambda offered, text, block: admits_offer(
                    StanceInputs(blocks=offered, user_text=text), block,
                ),
            )

            messages, telemetry = assembler.assemble_with_budget(
                "s", "hello", context_window=4096, response_budget=256,
            )

            self.assertEqual(claimed, ["seed"])
            prompt = messages[0]["content"]
            self.assertLess(prompt.index("Quiet curiosity: stars"),
                            prompt.index("Known detail: light"))
            self.assertGreater(telemetry.block_chars["curiosity_seeds_block"], 0)


class HardeningClipTests(unittest.TestCase):
    """WS3 deep-hardening: a pathological user message or an oversized RAG
    block must be clipped so it can never crowd out the rest of the prompt.
    """

    def test_oversized_user_message_is_clipped(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            # ~40k chars — far larger than a 4096-token window can hold.
            huge = "lorem ipsum " * 4000
            messages, telem = assembler.assemble_with_budget(
                "sclip",
                huge,
                context_window=4096,
                response_budget=256,
            )
            user_msg = messages[-1]
            self.assertEqual(user_msg["role"], "user")
            # The message was clipped and carries the truncation marker.
            self.assertLess(len(user_msg["content"]), len(huge))
            self.assertIn("truncated to fit context", user_msg["content"])
            # The whole prompt now fits the budget.
            self.assertLessEqual(
                telem.prompt_tokens_estimate, telem.budget_tokens,
            )

    def test_normal_user_message_is_not_clipped(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            normal = "hey, what's up with the deploy?"
            messages, _ = assembler.assemble_with_budget(
                "sclip2",
                normal,
                context_window=8192,
                response_budget=512,
            )
            self.assertEqual(messages[-1]["content"], normal)
            self.assertNotIn("truncated", messages[-1]["content"])

    def test_oversized_rag_block_is_clipped(self) -> None:
        class _FatRag:
            def block_for(self, *_a: object, **_k: object) -> str:
                return "Memory: " + ("sushi and ramen. " * 5000)

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            assembler.set_rag_retriever(_FatRag())  # type: ignore[arg-type]
            db.add_message(
                session_id="sragclip", role="user", content="prior", token_count=2,
            )
            _, telem = assembler.assemble_with_budget(
                "sragclip",
                "what do i like to eat?",
                context_window=4096,
                response_budget=256,
            )
            # RAG is capped at 30% of usable context (~1152 tokens here); the
            # fat block (~4000 tokens) must have been clipped well under that.
            usable = 4096 - 256
            self.assertLessEqual(telem.rag_tokens, int(usable * 0.30) + 8)


class NarrativeBlockProviderTests(unittest.TestCase):
    """The ``narrative`` slot is the inner-monologue line that surfaces
    a fresh prepared nudge ("On your mind: ...") in typed-mode turns.

    Until A1 it was wired to ``None`` and silently dropped. These tests
    lock in the new per-turn freshness (so a content change between two
    successive ``assemble_with_budget`` calls is reflected immediately,
    NOT cached behind ``history_max_id``) and the empty-string skip.
    """

    def test_narrative_block_surfaces_when_provider_returns_text(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="s5",
                role="user",
                content="hi",
                token_count=2,
            )
            assembler.set_inner_life_providers(
                narrative=lambda: "On your mind: yesterday's debugging session.",
            )
            messages, telem = assembler.assemble_with_budget(
                "s5",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            self.assertGreater(telem.narrative_tokens, 0)
            self.assertIn(
                "On your mind: yesterday's debugging session.",
                messages[0]["content"],
            )

    def test_narrative_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="s6",
                role="user",
                content="hi",
                token_count=2,
            )
            # No provider registered at all -> default ``None`` -> empty.
            _, telem_unwired = assembler.assemble_with_budget(
                "s6",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(telem_unwired.narrative_tokens, 0)
            # Provider returning empty string -> still skipped.
            assembler.set_inner_life_providers(narrative=lambda: "")
            _, telem_empty = assembler.assemble_with_budget(
                "s6",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(telem_empty.narrative_tokens, 0)

    def test_narrative_block_refreshes_per_turn_not_cached(self) -> None:
        """Regression guard: the ``_StaticSlices`` cache must NOT include
        the narrative block. A nudge can flip between turns even when
        ``history_max_id`` doesn't move (NarrativeWeaver runs every N
        turns, ProactiveDirector consumes nudges) — caching it would
        surface stale text indefinitely.
        """
        narrative_value = ["A loose thread: chase the cat-tail bug."]

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="s7",
                role="user",
                content="hi",
                token_count=2,
            )
            assembler.set_inner_life_providers(
                narrative=lambda: narrative_value[0],
            )
            messages_a, _ = assembler.assemble_with_budget(
                "s7",
                "first turn",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn("chase the cat-tail bug", messages_a[0]["content"])

            # Same session, same history watermark — flip the provider
            # output. If the static-slice cache was retaining narrative
            # we'd still see the old text.
            narrative_value[0] = "Something you said you'd do: ship the docs."
            messages_b, _ = assembler.assemble_with_budget(
                "s7",
                "second turn",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("chase the cat-tail bug", messages_b[0]["content"])
            self.assertIn(
                "Something you said you'd do: ship the docs.",
                messages_b[0]["content"],
            )


class ActivityBlockProviderTests(unittest.TestCase):
    """The ``activity`` slot surfaces "Jacob is currently working in <App>"
    as an opt-in inner-life cue. Verifies the standard provider hooks:
    populates the prompt when wired, silent when empty, dropped under
    ``aggressive=True``."""

    def test_activity_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sa1",
                role="user",
                content="hi",
                token_count=2,
            )
            assembler.set_inner_life_providers(
                activity=lambda: "Jacob is currently working in Cursor.",
            )
            messages, _telem = assembler.assemble_with_budget(
                "sa1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Jacob is currently working in Cursor.",
                messages[0]["content"],
            )

    def test_activity_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sa2",
                role="user",
                content="hi",
                token_count=2,
            )
            assembler.set_inner_life_providers(activity=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sa2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Jacob is currently working", messages[0]["content"])

    def test_activity_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sa3",
                role="user",
                content="hi",
                token_count=2,
            )
            assembler.set_inner_life_providers(
                activity=lambda: "Jacob is currently working in Cursor.",
            )
            messages, _ = assembler.assemble_with_budget(
                "sa3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(
                "Jacob is currently working", messages[0]["content"],
            )


class WeatherBlockProviderTests(unittest.TestCase):
    """H11 ``weather`` slot surfaces the real-world "shared sky" line.
    Standard provider hooks: populates the prompt when wired, silent when
    empty, dropped under ``aggressive``, and folded into the K16 grounding
    line under split/replace."""

    _LINE = "Real-world sky where Jacob is: light rain, around 11°C (autumn, daytime)."

    def test_weather_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="w1", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(weather=lambda: self._LINE)
            messages, _ = assembler.assemble_with_budget(
                "w1", "what's up?", context_window=4096, response_budget=256,
            )
            self.assertIn(self._LINE, messages[0]["content"])

    def test_weather_block_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="w2", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(weather=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "w2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Real-world sky", messages[0]["content"])

    def test_weather_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="w3", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(weather=lambda: self._LINE)
            messages, _ = assembler.assemble_with_budget(
                "w3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Real-world sky", messages[0]["content"])

    def test_weather_block_suppressed_by_grounding_replace(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="w4", role="user", content="hi", token_count=2)
            assembler.set_grounding_line_mode("replace")
            assembler.set_inner_life_providers(
                weather=lambda: self._LINE,
                grounding_line=lambda: "Right now: it's a grey, rainy morning.",
            )
            messages, _ = assembler.assemble_with_budget(
                "w4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Real-world sky", messages[0]["content"])


class MoodDriftProviderSlotTests(unittest.TestCase):
    """H3 ``mood_drift`` slot surfaces the reflective note in the system
    prompt and — unlike most ambient blocks — SURVIVES ``aggressive``
    (a wellbeing read should land even under a tight budget; it fires
    rarely anyway)."""

    _LINE = (
        "You've quietly noticed Jacob has seemed low for a few days now."
    )

    def test_mood_drift_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="md1", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(mood_drift=lambda: self._LINE)
            messages, _ = assembler.assemble_with_budget(
                "md1", "hey", context_window=4096, response_budget=256,
            )
            self.assertIn(self._LINE, messages[0]["content"])

    def test_mood_drift_block_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="md2", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(mood_drift=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "md2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("seemed low", messages[0]["content"])

    def test_mood_drift_block_survives_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="md3", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(mood_drift=lambda: self._LINE)
            messages, _ = assembler.assemble_with_budget(
                "md3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._LINE, messages[0]["content"])


class AnniversaryBlockProviderTests(unittest.TestCase):
    """The anniversary inner-life provider lands in the system prompt
    after the relationship block, and is dropped under ``aggressive``."""

    def test_anniversary_block_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ann1", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(
                anniversary=lambda: (
                    "On your mind today — a month ago today: "
                    "we debugged the proactive bug together."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "ann1",
                "yo",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn("a month ago today", messages[0]["content"])

    def test_anniversary_block_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ann2", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(anniversary=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "ann2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("On your mind today", messages[0]["content"])

    def test_anniversary_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ann3", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(
                anniversary=lambda: "On your mind today — a month ago: X.",
            )
            messages, _ = assembler.assemble_with_budget(
                "ann3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("a month ago", messages[0]["content"])


class AxesBlockProviderTests(unittest.TestCase):
    """The relationship-axes inner-life provider feeds the system prompt."""

    def test_axes_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ax1", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(
                axes=lambda: "How the relationship feels: you feel close to Jacob right now.",
            )
            messages, _ = assembler.assemble_with_budget(
                "ax1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn("How the relationship feels", messages[0]["content"])

    def test_axes_block_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ax2", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(axes=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "ax2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("How the relationship feels", messages[0]["content"])

    def test_axes_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(session_id="ax3", role="user", content="hi", token_count=2)
            assembler.set_inner_life_providers(
                axes=lambda: "How the relationship feels: close.",
            )
            messages, _ = assembler.assemble_with_budget(
                "ax3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("How the relationship feels", messages[0]["content"])


class AbsenceCuriosityProviderTests(unittest.TestCase):
    """K14 typed-mode absence-curiosity provider lands in the system
    prompt and survives aggressive context-mode (welcome-back cues
    are too important to drop)."""

    def test_absence_curiosity_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="abs1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                absence_curiosity=lambda: (
                    "Absence-curiosity: Jacob was away for a few hours."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "abs1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Absence-curiosity", messages[0]["content"],
            )

    def test_absence_curiosity_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="abs2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                absence_curiosity=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "abs2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Absence-curiosity", messages[0]["content"],
            )

    def test_absence_curiosity_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="abs3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                absence_curiosity=lambda: (
                    "Absence-curiosity: Jacob was away for a few hours."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "abs3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            # NOT in the aggressive-drop set (welcome-back cues are
            # critical signal).
            self.assertIn(
                "Absence-curiosity", messages[0]["content"],
            )


class TurningOverProviderTests(unittest.TestCase):
    """K28 turning-over provider lands in the system prompt right
    after the K14 absence_curiosity block, survives aggressive
    context-mode (the cue is the entire feature), and is NOT
    suppressed by the K16 ``replace`` grounding mode (reflection
    content never overlaps with what the fused line carries)."""

    def test_turning_over_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="to1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                turning_over=lambda: (
                    "Turning over: between sessions you've been "
                    "thinking about Jacob's interview prep."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "to1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Turning over", messages[0]["content"],
            )

    def test_turning_over_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="to2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                turning_over=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "to2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Turning over", messages[0]["content"],
            )

    def test_turning_over_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="to3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                turning_over=lambda: (
                    "Turning over: thinking about Jacob's interview prep."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "to3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            # NOT in the aggressive-drop set: the cue IS the feature.
            self.assertIn(
                "Turning over", messages[0]["content"],
            )

    def test_turning_over_lands_after_absence_curiosity(self) -> None:
        """Both cues stack on the 90 min - 4h overlap; the welcome-back
        line must precede the "and I was thinking about X" content
        for the combined cue to read naturally."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="to4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                absence_curiosity=lambda: (
                    "Absence-curiosity: Jacob was away for a few hours."
                ),
                turning_over=lambda: (
                    "Turning over: thinking about the interview prep."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "to4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            sys_text = messages[0]["content"]
            abs_idx = sys_text.find("Absence-curiosity")
            to_idx = sys_text.find("Turning over")
            self.assertGreaterEqual(abs_idx, 0)
            self.assertGreaterEqual(to_idx, 0)
            self.assertLess(
                abs_idx, to_idx,
                "absence_curiosity must precede turning_over",
            )

    def test_turning_over_not_dropped_by_k16_replace(self) -> None:
        """K16 ``replace`` collapses situational ambient blocks into
        the fused grounding line; reflection content doesn't sit in
        that suppression set, so K28 stays in the prompt."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            assembler.set_grounding_line_mode("replace")
            db.add_message(
                session_id="to5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                turning_over=lambda: (
                    "Turning over: thinking about the interview prep."
                ),
                grounding_line=lambda: "Right now: it's morning and quiet.",
            )
            messages, _ = assembler.assemble_with_budget(
                "to5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Turning over", messages[0]["content"],
            )


class AwayActivitiesProviderTests(unittest.TestCase):
    """K36 away-activities provider lands in the system prompt right
    after the K28 turning_over block, survives aggressive context-mode,
    and is NOT suppressed by the K16 ``replace`` grounding mode."""

    def test_away_activities_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="aa1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                away_activities=lambda: (
                    "While Jacob was away, you had some of the cookies."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "aa1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "While Jacob was away", messages[0]["content"],
            )

    def test_away_activities_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="aa2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                away_activities=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "aa2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "While Jacob was away", messages[0]["content"],
            )

    def test_away_activities_lands_after_turning_over(self) -> None:
        """Both are gap-return cues; the provider-level _gap_cue_surfaced
        guard normally lets only one fire, but at the assembler level the
        away block must sit AFTER turning_over when both render."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="aa3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                turning_over=lambda: (
                    "Turning over: thinking about the interview prep."
                ),
                away_activities=lambda: (
                    "While Jacob was away, you read for a while."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "aa3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            sys_text = messages[0]["content"]
            to_idx = sys_text.find("Turning over")
            aa_idx = sys_text.find("While Jacob was away")
            self.assertGreaterEqual(to_idx, 0)
            self.assertGreaterEqual(aa_idx, 0)
            self.assertLess(
                to_idx, aa_idx,
                "turning_over must precede away_activities",
            )

    def test_away_activities_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="aa4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                away_activities=lambda: (
                    "While Jacob was away, you doodled for a while."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "aa4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(
                "While Jacob was away", messages[0]["content"],
            )


class ForwardCuriosityProviderTests(unittest.TestCase):
    """K34 forward-curiosity provider lands in the system prompt after
    the K36 away-activities block, survives aggressive context-mode, and
    defers to the higher-priority gap cues via the shared
    ``_gap_cue_surfaced`` flag (set by turning_over / away_activities)."""

    def test_question_read_requires_a_specific_invitation_or_origin_context(self):
        from app.core.conversation.question_balance import (
            INVITE_GUIDANCE, OPTIONAL_GUIDANCE, ORIGIN_GUIDANCE,
        )

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            for user, offer, pacing, expected in (
                ("What did you want to ask?", "Open question: how the trial went", "",
                 INVITE_GUIDANCE),
                ("What did you want to ask?", "Your own thought: I like gardening", "", ""),
                ("I have news!", "Open question: how the trial went", "", ""),
                ("The quilt arrived.", "Open question: how the quilt feels", "",
                 OPTIONAL_GUIDANCE),
                ("Can you help me wash the quilt?", "Open question: how the quilt feels", "", ""),
                ("Anyway, the quilt arrived.", "Open question: how the quilt feels", "", ""),
                ("Why do you ask?", "", ORIGIN_GUIDANCE, ORIGIN_GUIDANCE),
                ("Why do you ask?", "", "", ""),
            ):
                assembler.set_inner_life_providers(forward_curiosity=lambda s=offer: s,
                                                   question_balance=lambda s=pacing: s)
                messages, tel = assembler.assemble_with_budget(
                    "fiction", user, context_window=4096, response_budget=256)
                if expected:
                    self.assertEqual(tel.opinion_guidance, expected)
                    self.assertIn(expected, messages[0]["content"])
                else:
                    self.assertNotIn(tel.opinion_guidance, (
                        INVITE_GUIDANCE, OPTIONAL_GUIDANCE, ORIGIN_GUIDANCE))

    def test_forward_curiosity_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="fc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                forward_curiosity=lambda: (
                    "You've been wondering how the espresso machine is going."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "fc1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "You've been wondering", messages[0]["content"],
            )

    def test_forward_curiosity_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="fc2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                forward_curiosity=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "fc2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "You've been wondering", messages[0]["content"],
            )

    def test_forward_curiosity_lands_after_away_activities(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="fc3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                away_activities=lambda: (
                    "While Jacob was away, you read for a while."
                ),
                forward_curiosity=lambda: (
                    "You've been wondering how the move went."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "fc3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            sys_text = messages[0]["content"]
            aa_idx = sys_text.find("While Jacob was away")
            fc_idx = sys_text.find("You've been wondering")
            self.assertGreaterEqual(aa_idx, 0)
            self.assertGreaterEqual(fc_idx, 0)
            self.assertLess(
                aa_idx, fc_idx,
                "away_activities must precede forward_curiosity",
            )

    def test_forward_curiosity_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="fc4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                forward_curiosity=lambda: (
                    "You've been wondering how the interview went."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "fc4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(
                "You've been wondering", messages[0]["content"],
            )


class SelfCorrectionProviderTests(unittest.TestCase):
    """K38 self-correction provider lands in the system prompt, is silent
    when nothing is pending, and survives aggressive context-mode (an owed
    correction must still land)."""

    _CUE = "Heads-up: a moment ago you said"

    def test_self_correction_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_correction=lambda: (
                    'Heads-up: a moment ago you said "X", but you\'d noted Y.'
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "sc1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_self_correction_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(self_correction=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sc2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_self_correction_one_shot_clear(self) -> None:
        # A real one-shot provider clears its pending slot after firing.
        # Simulate that with a closure that returns the cue once.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc3", role="user", content="hi", token_count=2,
            )
            fired = {"n": 0}

            def _provider() -> str:
                if fired["n"] == 0:
                    fired["n"] += 1
                    return (
                        'Heads-up: a moment ago you said "X", but '
                        "you'd noted Y."
                    )
                return ""

            assembler.set_inner_life_providers(self_correction=_provider)
            messages_a, _ = assembler.assemble_with_budget(
                "sc3", "x", context_window=4096, response_budget=256,
            )
            messages_b, _ = assembler.assemble_with_budget(
                "sc3", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages_a[0]["content"])
            self.assertNotIn(self._CUE, messages_b[0]["content"])

    def test_self_correction_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_correction=lambda: (
                    'Heads-up: a moment ago you said "X", but you\'d noted Y.'
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "sc4", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])


class DroppedTopicProviderTests(unittest.TestCase):
    """K82 dropped-topic provider lands in the system prompt, is silent
    when nothing is pending, and survives aggressive context-mode (an owed
    circle-back must still land)."""

    _CUE = "Heads-up: last turn they also asked about"

    def test_dropped_topic_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dt1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                dropped_topic=lambda: (
                    'Heads-up: last turn they also asked about "your day" '
                    "and you skipped it."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "dt1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_dropped_topic_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dt2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(dropped_topic=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "dt2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_dropped_topic_one_shot_clear(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dt3", role="user", content="hi", token_count=2,
            )
            fired = {"n": 0}

            def _provider() -> str:
                if fired["n"] == 0:
                    fired["n"] += 1
                    return (
                        'Heads-up: last turn they also asked about "your day" '
                        "and you skipped it."
                    )
                return ""

            assembler.set_inner_life_providers(dropped_topic=_provider)
            messages_a, _ = assembler.assemble_with_budget(
                "dt3", "x", context_window=4096, response_budget=256,
            )
            messages_b, _ = assembler.assemble_with_budget(
                "dt3", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages_a[0]["content"])
            self.assertNotIn(self._CUE, messages_b[0]["content"])

    def test_dropped_topic_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dt4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                dropped_topic=lambda: (
                    'Heads-up: last turn they also asked about "your day" '
                    "and you skipped it."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "dt4", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("dropped_topic_block", t6)
        self.assertEqual(
            t6.index("dropped_topic_block"),
            t6.index("self_correction_block") + 1,
        )


class PromiseFollowthroughProviderTests(unittest.TestCase):
    """K43 promise follow-through provider lands in the system prompt
    (right after the self-correction slot in the T6 cluster), is silent
    when nothing is pending, and survives aggressive context-mode (the
    provider already cleared its kv slot, so dropping the block would
    silently lose the owed beat)."""

    _CUE = "you haven't closed that loop"

    def _cue_line(self) -> str:
        return (
            "Heads-up: yesterday you told Jacob you'd look into LanceDB "
            "indexing — you haven't closed that loop. If it fits this "
            "turn, mention what you found, or own that you haven't "
            "gotten to it yet."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pf1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                promise_followthrough=self._cue_line,
            )
            messages, _ = assembler.assemble_with_budget(
                "pf1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pf2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                promise_followthrough=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "pf2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_one_shot_clear(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pf3", role="user", content="hi", token_count=2,
            )
            fired = {"n": 0}

            def _provider() -> str:
                if fired["n"] == 0:
                    fired["n"] += 1
                    return self._cue_line()
                return ""

            assembler.set_inner_life_providers(
                promise_followthrough=_provider,
            )
            messages_a, _ = assembler.assemble_with_budget(
                "pf3", "x", context_window=4096, response_budget=256,
            )
            messages_b, _ = assembler.assemble_with_budget(
                "pf3", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages_a[0]["content"])
            self.assertNotIn(self._CUE, messages_b[0]["content"])

    def test_survives_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pf4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                promise_followthrough=self._cue_line,
            )
            messages, _ = assembler.assemble_with_budget(
                "pf4", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("promise_followthrough_block", t6)
        # Pinned ordering: the "own what you missed / owe" cluster runs
        # self_correction (own your slip) -> dropped_topic (circle back
        # to a skipped ask, K82) -> user_correction (own the fix the
        # user made, F13) -> fact_reversal (own the fix your own
        # research made, F14) -> promise_followthrough (close the loop).
        self.assertEqual(
            t6.index("dropped_topic_block"),
            t6.index("self_correction_block") + 1,
        )
        self.assertEqual(
            t6.index("user_correction_block"),
            t6.index("dropped_topic_block") + 1,
        )
        self.assertEqual(
            t6.index("fact_reversal_block"),
            t6.index("user_correction_block") + 1,
        )
        self.assertEqual(
            t6.index("promise_followthrough_block"),
            t6.index("fact_reversal_block") + 1,
        )


class KnowledgeGroundingProviderSlotTests(unittest.TestCase):
    """K61 knowledge-grounding block lands in the system prompt, is
    silent when the provider returns empty, is dropped under aggressive
    mode (it's a non-critical steer), and is registered in the T6 tier
    table right after the knowledge-gap slot."""

    _CUE = "commit to them"

    def _cue_line(self) -> str:
        return (
            "You actually know specifics here -- commit to them. Name the "
            "real things below in your own voice; skip the survey hedges:\n"
            "- Italian roast is one of the darkest roast levels."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="kg1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                knowledge_grounding=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "kg1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="kg2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                knowledge_grounding=lambda _t: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "kg2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="kg3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                knowledge_grounding=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "kg3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("knowledge_grounding_block", t6)
        # Pinned ordering: right after the knowledge-gap slot — both
        # are "what Aiko knows / wonders about" surfaces.
        self.assertEqual(
            t6.index("knowledge_grounding_block"),
            t6.index("knowledge_gaps_block") + 1,
        )


class EarnedFamiliarityProviderSlotTests(unittest.TestCase):
    """K66 earned-familiarity block lands in the system prompt, is silent
    when the provider returns empty, is dropped under aggressive mode
    (it's a non-critical register cue), and is registered in the T6 tier
    table right after the topic-confidence slot (both topic-graph cues)."""

    _CUE = "well-worn ground between you"

    def _cue_line(self) -> str:
        return (
            'Heads-up: "his training" is well-worn ground between you and '
            "Jacob — lean on the shorthand you've built."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ef1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                earned_familiarity=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "ef1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ef2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                earned_familiarity=lambda _t: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "ef2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ef3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                earned_familiarity=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "ef3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("earned_familiarity_block", t6)
        # Pinned ordering: right after the topic-confidence slot — both
        # are topic-graph-derived register cues.
        self.assertEqual(
            t6.index("earned_familiarity_block"),
            t6.index("topic_confidence_block") + 1,
        )


class UserExpertiseProviderSlotTests(unittest.TestCase):
    """K75 user-expertise depth-steer block lands in the system prompt, is
    silent when empty, is dropped under aggressive mode (a non-critical
    register cue, like its K66 sibling), swallows provider exceptions, and
    is registered in T6 right after earned_familiarity (both topic-graph
    register cues)."""

    _CUE = "Depth check"

    def _cue_line(self) -> str:
        return (
            'Depth check: Jacob is clearly at home with "python" — pitch '
            "peer-to-peer."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ux1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                user_expertise=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "ux1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ux2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(user_expertise=lambda _t: "")
            messages, _ = assembler.assemble_with_budget(
                "ux2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ux3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                user_expertise=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "ux3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ux4", role="user", content="hi", token_count=2,
            )

            def _boom(_t: str) -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(user_expertise=_boom)
            messages, _ = assembler.assemble_with_budget(
                "ux4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_after_earned_familiarity(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("user_expertise_block", t6)
        self.assertEqual(
            t6.index("user_expertise_block"),
            t6.index("earned_familiarity_block") + 1,
        )


class ImplicitNeedProviderSlotTests(unittest.TestCase):
    """K69 implicit-need block lands in the system prompt, is silent when
    the provider returns empty, is RETAINED under aggressive mode (a
    response-mode steer matters most on a tight budget), swallows
    provider exceptions, and is registered in the T6 tier table right
    after misattunement (both live-read 'how to respond' cues)."""

    _CUE = "needs to be heard, not fixed"

    def _cue_line(self) -> str:
        return (
            "Read: Jacob sounds like he needs to be heard, not fixed -- "
            "this is a vent."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="in1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                implicit_need=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "in1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="in2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(implicit_need=lambda _t: "")
            messages, _ = assembler.assemble_with_budget(
                "in2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="in3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                implicit_need=lambda _t: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "in3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="in4", role="user", content="hi", token_count=2,
            )

            def _boom(_t: str) -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(implicit_need=_boom)
            messages, _ = assembler.assemble_with_budget(
                "in4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("implicit_need_block", t6)
        # Pinned ordering: right after misattunement — both are live-read
        # response-mode steers.
        self.assertEqual(
            t6.index("implicit_need_block"),
            t6.index("misattunement_block") + 1,
        )


class GrowthWitnessProviderSlotTests(unittest.TestCase):
    """K70 growth-witness block lands in the system prompt, is silent
    when empty, is RETAINED under aggressive mode (a watermark-consuming
    one-shot must not be silently dropped after it ran), swallows
    provider exceptions, and is registered in the T6 tier table right
    after follow_up (the cue-producer / time-anchored family)."""

    _CUE = "Something you've quietly noticed"

    def _cue_line(self) -> str:
        return (
            "Something you've quietly noticed about Jacob lately: he seems "
            "lighter and steadier than he was a while back."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="gw1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                growth_witness=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "gw1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="gw2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(growth_witness=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "gw2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="gw3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                growth_witness=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "gw3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="gw4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(growth_witness=_boom)
            messages, _ = assembler.assemble_with_budget(
                "gw4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("growth_witness_block", t6)
        # Pinned ordering: right after follow_up — both are watermark-gated
        # cue-producer surfaces.
        self.assertEqual(
            t6.index("growth_witness_block"),
            t6.index("follow_up_block") + 1,
        )


class SelfCallbackProviderSlotTests(unittest.TestCase):
    """K71 self-callback block lands in the system prompt, is silent when
    empty, is RETAINED under aggressive mode (watermark-consuming
    one-shot), swallows provider exceptions, and is registered in T6 right
    after growth_witness (both watermark-gated cue-producers)."""

    _CUE = "you opened up to Jacob about how you were feeling"

    def _cue_line(self) -> str:
        return (
            "A couple of weeks ago, you opened up to Jacob about how you "
            'were feeling -- your note to yourself then was "restless". '
            "If a warm moment opens, you can quietly close the loop."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_callback=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "sc1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(self_callback=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sc2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_callback=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "sc3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sc4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(self_callback=_boom)
            messages, _ = assembler.assemble_with_budget(
                "sc4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("self_callback_block", t6)
        self.assertEqual(
            t6.index("self_callback_block"),
            t6.index("growth_witness_block") + 1,
        )


class SecondThoughtProviderSlotTests(unittest.TestCase):
    """K96 second-thought block reaches the prompt, takes the live message,
    is silent when empty, survives aggressive mode, swallows provider
    exceptions, and is registered at the end of the cue-producer family."""

    _CUE = "Still on your mind from earlier"

    def _cue_line(self) -> str:
        return (
            "Still on your mind from earlier: you answered the logistics "
            "and skipped how resigned he sounded about it."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                second_thought=lambda _msg: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "st1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_the_provider_is_handed_the_live_message(self) -> None:
        """Relevance ranks the shelf, so the provider needs the message.

        Unlike its watermark-gated siblings this one is a two-argument
        provider; wiring it as a no-arg callable would raise on every turn
        and be swallowed into permanent silence.
        """
        seen: list[str] = []

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st2", role="user", content="hi", token_count=2,
            )

            def _provider(msg: str) -> str:
                seen.append(msg)
                return ""

            assembler.set_inner_life_providers(second_thought=_provider)
            assembler.assemble_with_budget(
                "st2", "about my manager again",
                context_window=4096, response_budget=256,
            )
            self.assertEqual(seen, ["about my manager again"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(second_thought=lambda _m: "")
            messages, _ = assembler.assemble_with_budget(
                "st3", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                second_thought=lambda _m: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "st4", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st5", role="user", content="hi", token_count=2,
            )

            def _boom(_msg: str) -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(second_thought=_boom)
            messages, _ = assembler.assemble_with_budget(
                "st5", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_after_the_cue_producer_family(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("second_thought_block", t6)
        # Appended after shared_ritual rather than beside self_callback,
        # which is where it belongs by subject -- self_callback ->
        # aspiration_momentum -> wellbeing_concern is an adjacency other
        # tests pin, and inserting into the middle of it breaks them.
        self.assertEqual(
            t6.index("second_thought_block"),
            t6.index("shared_ritual_block") + 1,
        )


class SecondThoughtBreakpointCarryTests(unittest.TestCase):
    """The offsets reach telemetry, which is how the post-reply think pass
    rebuilds a request whose prefix the service can read from cache.

    Without this the pass would still work and would silently pay full
    price for ~74k characters of input on every single call.
    """

    def test_telemetry_carries_the_breakpoints(self) -> None:
        from app.llm.chat_client import CACHE_BREAKPOINT_KEY

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P" * 40_000)
            db.add_message(
                session_id="bp1", role="user", content="hi", token_count=2,
            )
            messages, telemetry = assembler.assemble_with_budget(
                "bp1", "x", context_window=400_000, response_budget=1024,
            )
            self.assertEqual(
                tuple(telemetry.cache_breakpoints),
                tuple(messages[0].get(CACHE_BREAKPOINT_KEY, ())),
            )

    def test_the_carried_prompt_and_offsets_agree(self) -> None:
        """A stale offset would slice the replayed prompt in the wrong place."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P" * 40_000)
            db.add_message(
                session_id="bp2", role="user", content="hi", token_count=2,
            )
            _messages, telemetry = assembler.assemble_with_budget(
                "bp2", "x", context_window=400_000, response_budget=1024,
            )
            for offset in telemetry.cache_breakpoints:
                self.assertLessEqual(offset, len(telemetry.system_prompt))
                self.assertGreater(offset, 0)


class WellbeingConcernProviderSlotTests(unittest.TestCase):
    """K72 wellbeing-concern block lands in the system prompt, is silent
    when empty, is RETAINED under aggressive mode (watermark-consuming
    one-shot), swallows provider exceptions, and is registered in T6 right
    after self_callback (the cue-producer family)."""

    _CUE = "Something you've quietly clocked about Jacob"

    def _cue_line(self) -> str:
        return (
            "Something you've quietly clocked about Jacob: he's been up in "
            "the small hours several nights running now. If a warm moment "
            "opens, you can check in ONCE -- never a lecture."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="wc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                wellbeing_concern=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "wc1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="wc2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(wellbeing_concern=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "wc2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="wc3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                wellbeing_concern=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "wc3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="wc4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(wellbeing_concern=_boom)
            messages, _ = assembler.assemble_with_budget(
                "wc4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_tier_table(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("wellbeing_concern_block", t6)
        # L14 inserted aspiration_momentum_block between self_callback and
        # wellbeing_concern (all cue-producer family siblings).
        self.assertIn("aspiration_momentum_block", t6)
        self.assertEqual(
            t6.index("aspiration_momentum_block"),
            t6.index("self_callback_block") + 1,
        )
        self.assertEqual(
            t6.index("wellbeing_concern_block"),
            t6.index("aspiration_momentum_block") + 1,
        )


class CompanionActivityProviderSlotTests(unittest.TestCase):
    """C6 Level-3 companion intake lands in T6 like the other pooled cues."""

    _CUE = "Something you've quietly clocked about Jacob"

    def _cue_line(self) -> str:
        return (
            "Something you've quietly clocked about Jacob: he's been "
            "working in the editor. If a warm moment opens, you can "
            "notice it ONCE in passing."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ca1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                companion_activity=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "ca1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ca2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(companion_activity=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "ca2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ca3", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(companion_activity=_boom)
            messages, _ = assembler.assemble_with_budget(
                "ca3", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_after_second_thought(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("companion_activity_block", t6)
        self.assertEqual(
            t6.index("companion_activity_block"),
            t6.index("second_thought_block") + 1,
        )
        # Do not insert into the pinned cue-family adjacencies.
        self.assertEqual(
            t6.index("second_thought_block"),
            t6.index("shared_ritual_block") + 1,
        )


class ContinuitySlotTests(unittest.TestCase):
    """The session-continuity bridge lands on the opening turns of a new
    conversation, goes quiet once the conversation stands on its own, and
    stays silent when there is nothing on the other side of the seam."""

    _MARK = "Continuing an ongoing conversation"

    @staticmethod
    def _seed_previous(db: ChatDatabase) -> None:
        db.add_message(
            session_id="default:older", role="user", content="hi", token_count=2,
        )
        db.add_message(
            session_id="default:older", role="assistant", content="hey",
            token_count=2,
        )
        db.save_thread_note(
            "default:older", "Cat plans", "They talked about the cat.", 2,
        )

    def _assemble(self, db: ChatDatabase, session: str) -> str:
        assembler = _make_assembler(db, persona_text="P")
        messages, _ = assembler.assemble_with_budget(
            session, "x", context_window=4096, response_budget=256,
        )
        return messages[0]["content"]

    def test_the_bridge_lands_on_a_fresh_conversation(self) -> None:
        with _TempDb() as db:
            self._seed_previous(db)
            db.add_message(
                session_id="default:fresh", role="user", content="hi", token_count=2,
            )
            system = self._assemble(db, "default:fresh")
            self.assertIn(self._MARK, system)
            self.assertIn("They talked about the cat.", system)

    def test_it_goes_quiet_once_the_conversation_stands_alone(self) -> None:
        with _TempDb() as db:
            self._seed_previous(db)
            for i in range(8):
                db.add_message(
                    session_id="default:grown", role="user", content="m%d" % i,
                    token_count=2,
                )
            self.assertNotIn(self._MARK, self._assemble(db, "default:grown"))

    def test_the_first_conversation_ever_has_nothing_to_bridge(self) -> None:
        with _TempDb() as db:
            db.add_message(
                session_id="default:only", role="user", content="hi", token_count=2,
            )
            self.assertNotIn(self._MARK, self._assemble(db, "default:only"))

    def test_a_previous_session_without_a_note_still_bridges(self) -> None:
        """The elapsed time alone is worth saying: without it she cannot
        tell a new window from a first meeting."""
        with _TempDb() as db:
            db.add_message(
                session_id="default:older", role="user", content="hi", token_count=2,
            )
            db.add_message(
                session_id="default:fresh", role="user", content="hi", token_count=2,
            )
            system = self._assemble(db, "default:fresh")
            self.assertIn(self._MARK, system)
            self.assertNotIn("Where that thread stood", system)

    def test_zero_disables_the_block(self) -> None:
        with _TempDb() as db:
            self._seed_previous(db)
            db.add_message(
                session_id="default:fresh", role="user", content="hi", token_count=2,
            )
            assembler = PromptAssembler(
                db, recent_window=20, continuity_max_messages=0,
            )
            messages, _ = assembler.assemble_with_budget(
                "default:fresh", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._MARK, messages[0]["content"])

    def test_latest_other_session_picks_the_most_recent(self) -> None:
        with _TempDb() as db:
            # Explicit timestamps: ``add_message`` stamps "now", and the
            # ordering this asserts must not rest on clock resolution.
            conn = db._get_conn()
            for sid, ts in (
                ("owner:a", "2026-08-01T10:00:00+00:00"),
                ("owner:b", "2026-08-02T10:00:00+00:00"),
                ("owner:c", "2026-08-03T10:00:00+00:00"),
            ):
                conn.execute(
                    "INSERT INTO messages (session_id, role, content, "
                    "token_count, created_at) VALUES (?, ?, ?, ?, ?)",
                    (sid, "user", "hi", 2, ts),
                )
            conn.commit()
            self.assertEqual(db.latest_other_session("owner:c", user_id="owner")[0], "owner:b")
            self.assertEqual(db.latest_other_session("owner:a", user_id="owner")[0], "owner:c")

    def test_latest_other_session_is_none_when_alone(self) -> None:
        with _TempDb() as db:
            db.add_message(
                session_id="owner:solo", role="user", content="hi", token_count=2,
            )
            self.assertIsNone(db.latest_other_session("owner:solo", user_id="owner"))

    def test_opening_uses_only_saved_history_from_the_active_owner(self) -> None:
        with _TempDb() as db:
            conn = db._get_conn()
            for day, (session, note) in enumerate((
                ("owner:older", "Owned continuity detail."),
                ("owner2:foreign", "Foreign continuity detail."),
                ("legacy", "Legacy continuity detail."),
                ("owner:private:noremember", "Transient continuity detail."),
                ("owner:fresh", ""),
            ), start=1):
                db.add_message(session, "user", "hello")
                conn.execute("UPDATE messages SET created_at=? WHERE session_id=?", (
                    f"2026-11-{day:02}T12:00:00+00:00", session,
                ))
                conn.commit()
                if note:
                    db.save_thread_note(session, "Fixture", note, 1)
            assembler = PromptAssembler(db, continuity_owner="owner")

            def system(session):
                messages, _ = assembler.assemble_with_budget(
                    session, "x", context_window=4096, response_budget=256,
                )
                return messages[0]["content"]

            opening = system("owner:fresh")
            self.assertIn("Owned continuity detail.", opening)
            for hidden in ("Foreign", "Legacy", "Transient"):
                self.assertNotIn(hidden + " continuity detail.", opening)
            for current in ("owner:other:noremember", "owner2:fresh", "legacy-new"):
                self.assertNotIn(self._MARK, system(current))
            db.delete_session("owner:older")
            self.assertNotIn(self._MARK, system("owner:fresh"))
            self.assertEqual(assembler.last_slice_cache_event, "hit")


class SharedRitualProviderSlotTests(unittest.TestCase):
    """K73 shared-ritual block lands in the system prompt, is silent when
    empty, RETAINED under aggressive mode (cooldown/ack-consuming one-shot),
    swallows provider exceptions, and is registered in T6 right after
    wellbeing_concern (the cue-producer family)."""

    _CUE = "have become our thing"

    def _cue_line(self) -> str:
        return (
            "You've quietly realised something has become a real pattern "
            "between you and Jacob: our Friday-evening wind-downs have "
            "become our thing the two of you do."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sr1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                shared_ritual=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "sr1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sr2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(shared_ritual=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sr2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sr3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                shared_ritual=lambda: self._cue_line(),
            )
            messages, _ = assembler.assemble_with_budget(
                "sr3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sr4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(shared_ritual=_boom)
            messages, _ = assembler.assemble_with_budget(
                "sr4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t6_after_wellbeing(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("shared_ritual_block", t6)
        self.assertEqual(
            t6.index("shared_ritual_block"),
            t6.index("wellbeing_concern_block") + 1,
        )


class VoiceAdoptionProviderSlotTests(unittest.TestCase):
    """K26 voice-adoption block lands in the system prompt, is silent when
    nothing has been adopted, RETAINED under aggressive mode (it's a T0
    identity block, not a cue), swallows provider exceptions, and is
    registered in T0 right after catchphrase (the "how the two of them
    talk" cluster)."""

    _CUE = "Turns of phrase you've picked up"

    def _block(self) -> str:
        return (
            "Turns of phrase you've picked up from Jacob: \"fair enough\". "
            "They started as his."
        )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="va1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                voice_adoption=lambda: self._block(),
            )
            messages, _ = assembler.assemble_with_budget(
                "va1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_nothing_adopted(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="va2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(voice_adoption=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "va2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="va3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                voice_adoption=lambda: self._block(),
            )
            messages, _ = assembler.assemble_with_budget(
                "va3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="va4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("kaboom")

            assembler.set_inner_life_providers(voice_adoption=_boom)
            messages, _ = assembler.assemble_with_budget(
                "va4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t0_after_catchphrase(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t0 = _PROMPT_BLOCK_TIERS["T0_stable"]
        self.assertIn("voice_adoption_block", t0)
        self.assertEqual(
            t0.index("voice_adoption_block"),
            t0.index("catchphrase_block") + 1,
        )


class MoodShellProviderTests(unittest.TestCase):
    """K5 mood-shell tilt: lands in the system prompt, survives
    ``aggressive=True`` (tonal cue is exactly what aggressive mode
    wants), and is dropped by the K16 ``replace`` grounding mode."""

    def test_mood_shell_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ms1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_shell=lambda: (
                    "Tone shell: Lean affectionate and unhurried; "
                    "let warmth show."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "ms1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Tone shell", messages[0]["content"],
            )

    def test_mood_shell_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ms2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(mood_shell=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "ms2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Tone shell", messages[0]["content"],
            )

    def test_mood_shell_dropped_under_k16_replace_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ms3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_shell=lambda: "Tone shell: Soft and at-home.",
                grounding_line=lambda: (
                    "It's Sunday morning. Jacob's reading upbeat."
                ),
            )
            assembler.set_grounding_line_mode("replace")
            messages, _ = assembler.assemble_with_budget(
                "ms3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # K16 replace mode subsumes the mood-shell surface area.
            self.assertNotIn(
                "Tone shell", messages[0]["content"],
            )

    def test_mood_shell_survives_k16_split_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ms4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_shell=lambda: "Tone shell: Soft and at-home.",
                grounding_line=lambda: (
                    "It's Sunday morning. Jacob's reading upbeat."
                ),
            )
            assembler.set_grounding_line_mode("split")
            messages, _ = assembler.assemble_with_budget(
                "ms4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # K16 split mode keeps trend/phase cues including mood-shell.
            self.assertIn(
                "Tone shell", messages[0]["content"],
            )


class GoalsProviderTests(unittest.TestCase):
    """K1 ``goals`` provider: lands in the system prompt next to agenda,
    survives the K16 ``replace`` mode (goals are durable state, not
    ambient awareness), and is dropped under ``aggressive=True`` like
    its sibling ``agenda`` block."""

    def test_goals_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="goals1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                goals=lambda: (
                    "Aiko's quiet long-term goals:\n"
                    "- learn russian alphabet slowly\n"
                    "- practice jazz piano daily"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "goals1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "quiet long-term goals", messages[0]["content"],
            )
            self.assertIn("russian alphabet", messages[0]["content"])

    def test_goals_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="goals2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(goals=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "goals2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "quiet long-term goals", messages[0]["content"],
            )

    def test_goals_dropped_under_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="goals3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                goals=lambda: (
                    "Aiko's quiet long-term goals:\n"
                    "- learn russian alphabet"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "goals3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            # Aggressive mode drops the goals block alongside the agenda
            # block so the budget stays on the user's message.
            self.assertNotIn(
                "quiet long-term goals", messages[0]["content"],
            )

    def test_goals_block_survives_k16_replace_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="goals4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                goals=lambda: (
                    "Aiko's quiet long-term goals:\n"
                    "- learn russian alphabet"
                ),
                grounding_line=lambda: (
                    "It's Sunday morning. Jacob's reading upbeat."
                ),
            )
            assembler.set_grounding_line_mode("replace")
            messages, _ = assembler.assemble_with_budget(
                "goals4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # K16 replace subsumes ambient state, NOT durable goals.
            self.assertIn(
                "quiet long-term goals", messages[0]["content"],
            )


class RelevantContextRegionTests(unittest.TestCase):
    """Unified T3 ``relevant_context`` region (memories + clusters +
    concepts under one budget): lands in the prompt, is silent when empty,
    is reserved (not blanked) under ``aggressive`` at degrade_level 2, and
    is registered as the sole T3 block."""

    _CUE = "Relevant context sentinel"

    def _region(self, text: str):
        from app.core.session.context_budget_selector import RelevantContext

        def _provider(**_kw: object) -> RelevantContext:
            return RelevantContext(text=text)

        return _provider

    def test_region_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rc1", role="user", content="hi", token_count=2,
            )
            assembler.set_relevant_context_provider(
                self._region(f"{self._CUE}: she likes sushi.")
            )
            messages, telem = assembler.assemble_with_budget(
                "rc1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])
            self.assertGreater(telem.rag_tokens, 0)

    def test_region_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rc2", role="user", content="hi", token_count=2,
            )
            assembler.set_relevant_context_provider(self._region(""))
            messages, _ = assembler.assemble_with_budget(
                "rc2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_region_reserved_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rc3", role="user", content="hi", token_count=2,
            )
            assembler.set_relevant_context_provider(
                self._region(f"{self._CUE}: kept.")
            )
            messages, telem = assembler.assemble_with_budget(
                "rc3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])
            self.assertEqual(
                telem.context_budget.get("degrade_level"), 2,
            )

    def test_registered_as_sole_t3_block(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t3 = _PROMPT_BLOCK_TIERS["T3_rag"]
        self.assertIn("relevant_context", t3)
        # The retired blocks are gone from every tier.
        for tier in _PROMPT_BLOCK_TIERS.values():
            self.assertNotIn("interest_map_block", tier)
            self.assertNotIn("concept_block", tier)
            self.assertNotIn("memory_block", tier)


class CoactivationBlockProviderTests(unittest.TestCase):
    """L4 coactivation_block lands in the system prompt (T1, right after the
    concept block), is silent when empty, and is dropped under
    ``aggressive=True``."""

    _CUE = "Lately you and Jacob keep circling"

    def test_coactivation_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="co1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                coactivation=lambda: (
                    f"{self._CUE} A and B together in the same conversations."
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "co1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_coactivation_block_silent_when_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="co2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(coactivation=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "co2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_coactivation_block_dropped_under_aggressive_mode(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="co3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                coactivation=lambda: f"{self._CUE} A and B.",
            )
            messages, _ = assembler.assemble_with_budget(
                "co3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_registered_in_t1_after_goals_block(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        # interest_map_block + concept_block moved to the T3
        # relevant_context region, so coactivation now follows goals_block
        # directly in T1.
        t1 = _PROMPT_BLOCK_TIERS["T1_semi_stable"]
        self.assertIn("coactivation_block", t1)
        self.assertEqual(
            t1.index("coactivation_block"), t1.index("goals_block") + 1,
        )


class NoveltyBlockProviderTests(unittest.TestCase):
    """K6 novelty provider lands in the system prompt, is dropped under
    ``aggressive=True``, and receives the current ``user_text``."""

    def test_novelty_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="nv1", role="user", content="hi", token_count=2,
            )
            seen: list[str] = []

            def _provider(user_text: str) -> str:
                seen.append(user_text)
                return "Heads-up: Jacob just brought up something new."

            assembler.set_inner_life_providers(novelty=_provider)
            messages, _ = assembler.assemble_with_budget(
                "nv1",
                "what about quantum computing?",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(seen, ["what about quantum computing?"])
            self.assertIn("Heads-up", messages[0]["content"])

    def test_novelty_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="nv2", role="user", content="hi", token_count=2,
            )
            # Empty provider -> system prompt doesn't grow a Heads-up line.
            assembler.set_inner_life_providers(novelty=lambda _t: "")
            messages, _ = assembler.assemble_with_budget(
                "nv2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_novelty_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="nv3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                novelty=lambda _t: "Heads-up: out of the blue.",
            )
            messages, _ = assembler.assemble_with_budget(
                "nv3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_novelty_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="nv4", role="user", content="hi", token_count=2,
            )

            def _boom(_t: str) -> str:
                raise RuntimeError("detector exploded")

            assembler.set_inner_life_providers(novelty=_boom)
            # Should not raise; the block just disappears.
            messages, _ = assembler.assemble_with_budget(
                "nv4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])


class StagnationBlockProviderTests(unittest.TestCase):
    """K18 stagnation provider lands in the system prompt right after
    novelty, is dropped under ``aggressive=True``, receives
    ``user_text`` (for symmetry with the K6 provider), and survives
    a raising provider without breaking the turn."""

    def test_stagnation_block_lands_after_novelty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                novelty=lambda _t: "Heads-up: novelty cue.",
                stagnation=lambda _t: "Heads-up: been on this for a while.",
            )
            messages, _ = assembler.assemble_with_budget(
                "st1",
                "we keep coming back to this",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            # Both blocks should be present...
            self.assertIn("Heads-up: novelty cue", content)
            self.assertIn("been on this for a while", content)
            # ...with novelty *before* stagnation, since reaction
            # cues cluster together and the order encodes the K6-then-
            # K18 dataflow.
            self.assertLess(
                content.index("novelty cue"),
                content.index("been on this for a while"),
            )

    def test_stagnation_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                stagnation=lambda _t: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "st2",
                "anything",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_stagnation_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                stagnation=lambda _t: "Heads-up: lulled.",
            )
            messages, _ = assembler.assemble_with_budget(
                "st3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_stagnation_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st4", role="user", content="hi", token_count=2,
            )

            def _boom(_t: str) -> str:
                raise RuntimeError("stagnation exploded")

            assembler.set_inner_life_providers(stagnation=_boom)
            # Should not raise; the block just disappears.
            messages, _ = assembler.assemble_with_budget(
                "st4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_stagnation_provider_receives_user_text(self) -> None:
        # The provider takes ``user_text`` for symmetry with K6 even
        # though the streak detector itself doesn't currently read
        # it -- pin the contract so future refactors don't silently
        # drop the argument.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="st5", role="user", content="hi", token_count=2,
            )
            seen: list[str] = []

            def _provider(user_text: str) -> str:
                seen.append(user_text)
                return ""

            assembler.set_inner_life_providers(stagnation=_provider)
            assembler.assemble_with_budget(
                "st5",
                "we keep circling this",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(seen, ["we keep circling this"])


class SelfNoticingProviderSlotTests(unittest.TestCase):
    """K30 self-noticing provider lands in the system prompt right
    after the style_pattern block (same "patterns I'm in" cluster),
    is dropped under ``aggressive=True``, and swallows provider
    exceptions without breaking the turn."""

    def test_self_noticing_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_noticing=lambda: (
                    "Heads-up: you've been agreeing with everything for a stretch"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "sn1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("agreeing with everything", content)

    def test_self_noticing_lands_after_style_pattern(self) -> None:
        # Order encodes the K30 cluster -- style_pattern (opener-rut
        # / question-saturation / length-sprawl) then self_noticing
        # (agreement / flat-affect / repeated-thought). Both are
        # Aiko-side noticing cues so they cluster together; the order
        # mirrors the K6-then-K18 dataflow precedent.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: opener rut",
                self_noticing=lambda: "Heads-up: agreeing too much",
            )
            messages, _ = assembler.assemble_with_budget(
                "sn2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("opener rut", content)
            self.assertIn("agreeing too much", content)
            self.assertLess(
                content.index("opener rut"),
                content.index("agreeing too much"),
            )

    def test_self_noticing_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(self_noticing=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sn3",
                "anything",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_self_noticing_block_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                self_noticing=lambda: "Heads-up: flat affect.",
            )
            messages, _ = assembler.assemble_with_budget(
                "sn4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_self_noticing_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn5", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("self-noticing exploded")

            assembler.set_inner_life_providers(self_noticing=_boom)
            messages, _ = assembler.assemble_with_budget(
                "sn5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])


class QuestionBalanceProviderSlotTests(unittest.TestCase):
    """K47 question/share share-first cue lands right after the
    style_pattern block (same anti-rut family), is dropped under
    ``aggressive=True``, and swallows provider exceptions."""

    def test_question_balance_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="qb1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                question_balance=lambda: "Heads-up: share first this turn.",
            )
            messages, _ = assembler.assemble_with_budget(
                "qb1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("share first this turn", messages[0]["content"])

    def test_question_balance_lands_after_style_pattern(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="qb2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: opener rut",
                question_balance=lambda: "Heads-up: share first",
            )
            messages, _ = assembler.assemble_with_budget(
                "qb2", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertLess(
                content.index("opener rut"),
                content.index("share first"),
            )

    def test_question_balance_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="qb3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                question_balance=lambda: "Heads-up: share first.",
            )
            messages, _ = assembler.assemble_with_budget(
                "qb3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_question_balance_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="qb4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("question-balance exploded")

            assembler.set_inner_life_providers(question_balance=_boom)
            messages, _ = assembler.assemble_with_budget(
                "qb4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])


class TeaseRhythmProviderSlotTests(unittest.TestCase):
    """K48 tease-rhythm cue lands right after the question_balance block
    (same noticing-cue family), is dropped under ``aggressive=True``, and
    swallows provider exceptions."""

    def test_tease_rhythm_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tr1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                tease_rhythm=lambda: "Heads-up: that last tease landed.",
            )
            messages, _ = assembler.assemble_with_budget(
                "tr1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("last tease landed", messages[0]["content"])

    def test_tease_rhythm_lands_after_question_balance(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tr2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                question_balance=lambda: "Heads-up: share first",
                tease_rhythm=lambda: "Heads-up: ease off the banter",
            )
            messages, _ = assembler.assemble_with_budget(
                "tr2", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertLess(
                content.index("share first"),
                content.index("ease off the banter"),
            )

    def test_tease_rhythm_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tr3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                tease_rhythm=lambda: "Heads-up: ease off.",
            )
            messages, _ = assembler.assemble_with_budget(
                "tr3", "x", context_window=4096, response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_tease_rhythm_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tr4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("tease-rhythm exploded")

            assembler.set_inner_life_providers(tease_rhythm=_boom)
            messages, _ = assembler.assemble_with_budget(
                "tr4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])


class MoodInertiaProviderSlotTests(unittest.TestCase):
    """K45 mood-inertia provider lands in the T5 cluster directly
    after the mood carryover hint (both are reaction-shaping beats),
    survives ``aggressive=True`` (one-shot already consumed the
    pending slot), and swallows provider exceptions."""

    def test_mood_inertia_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_inertia=lambda: (
                    "Heads-up: your face just jumped to excited"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "mi1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "your face just jumped to excited", messages[0]["content"],
            )

    def test_mood_inertia_lands_after_mood_hint(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi2", role="user", content="hi", token_count=2,
            )
            assembler.set_last_reaction("excited")
            assembler.set_inner_life_providers(
                mood_inertia=lambda: "Heads-up: face outran the feeling",
            )
            messages, _ = assembler.assemble_with_budget(
                "mi2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("Your last reaction was", content)
            self.assertIn("face outran the feeling", content)
            self.assertLess(
                content.index("Your last reaction was"),
                content.index("face outran the feeling"),
            )

    def test_mood_inertia_lands_before_mood_shell(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_inertia=lambda: "Heads-up: face outran the feeling",
                mood_shell=lambda: "Lean affectionate and steady.",
            )
            messages, _ = assembler.assemble_with_budget(
                "mi3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertLess(
                content.index("face outran the feeling"),
                content.index("Lean affectionate"),
            )

    def test_mood_inertia_block_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(mood_inertia=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "mi4",
                "anything",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])

    def test_mood_inertia_survives_aggressive(self) -> None:
        # One-shot contract: the provider already cleared the pending
        # slot when it rendered, so dropping the block under a tight
        # budget would silently lose the owed beat. Same policy as
        # the rupture / self-correction one-shots.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                mood_inertia=lambda: "Heads-up: face outran the feeling",
            )
            messages, _ = assembler.assemble_with_budget(
                "mi5",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn("face outran the feeling", messages[0]["content"])

    def test_mood_inertia_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="mi6", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("mood inertia exploded")

            assembler.set_inner_life_providers(mood_inertia=_boom)
            messages, _ = assembler.assemble_with_budget(
                "mi6",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn("Heads-up", messages[0]["content"])


class DayColorProviderSlotTests(unittest.TestCase):
    """K27 day-color provider lands in the system prompt right after
    the circadian block (same ambient cluster), is NOT dropped under
    ``aggressive=True`` (it's a trend/phase block, not a situational
    one), and swallows provider exceptions without breaking the turn.

    The provider plumbing itself is exhaustively tested in
    ``tests/test_day_color_provider.py``; this class only verifies the
    slot wiring + ordering in the assembler.
    """

    def test_day_color_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                day_color=lambda: (
                    "Your day's colour today: pensive -- slower replies"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "dc1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("Your day's colour today: pensive", content)

    def test_day_color_lands_before_circadian(self) -> None:
        # Prompt-cache prefix-stability ladder: ``day_color`` is a T1
        # semi-stable trend/phase block (only flips at local midnight),
        # so it lives in the stable arc cluster ahead of T4 ambient
        # blocks like ``circadian``. The reorder maximises the cached
        # prefix (see docs/prompt-caching.md) — day_color's stability
        # earns it a slot above the per-hour circadian cue.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dc2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                circadian=lambda: "Local time: late evening.",
                day_color=lambda: (
                    "Your day's colour today: restless -- shorter sentences"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "dc2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("Local time:", content)
            self.assertIn("Your day's colour today: restless", content)
            self.assertLess(
                content.index("Your day's colour today: restless"),
                content.index("Local time:"),
            )

    def test_day_color_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dc3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(day_color=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "dc3",
                "anything",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Your day's colour today:", messages[0]["content"],
            )

    def test_day_color_retained_under_aggressive(self) -> None:
        # K27 is a trend/phase block (slow daily under-current), NOT
        # a situational block. Even with the budget tight enough to
        # trigger ``aggressive=True``, today's colour cue still lands
        # -- same logic as why circadian and style_signal aren't
        # dropped. The whole point is that this is the slow weather
        # the rest of the turn rides on.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dc4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                day_color=lambda: (
                    "Your day's colour today: cozy -- warmer register"
                ),
            )
            messages, _ = assembler.assemble_with_budget(
                "dc4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(
                "Your day's colour today: cozy", messages[0]["content"],
            )

    def test_day_color_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="dc5", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("day_color exploded")

            assembler.set_inner_life_providers(day_color=_boom)
            messages, _ = assembler.assemble_with_budget(
                "dc5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Your day's colour today:", messages[0]["content"],
            )


class VitalityProviderSlotTests(unittest.TestCase):
    """K68 vitality provider lands in the system prompt (T5 affect
    cluster, right after the affect block), is NOT dropped under
    ``aggressive=True`` (a low-battery body is exactly when the terse
    register cue matters), and swallows provider exceptions.

    The provider plumbing is tested in ``tests/test_vitality_provider.py``;
    this class only verifies the slot wiring + tier registration.
    """

    _CUE = "Body check: you're running low on energy right now"

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vt1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(vitality=lambda: self._CUE)
            messages, _ = assembler.assemble_with_budget(
                "vt1", "what's up?",
                context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vt2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(vitality=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "vt2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Body check:", messages[0]["content"])

    def test_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vt3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(vitality=lambda: self._CUE)
            messages, _ = assembler.assemble_with_budget(
                "vt3", "x",
                context_window=4096, response_budget=256, aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vt4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("vitality exploded")

            assembler.set_inner_life_providers(vitality=_boom)
            messages, _ = assembler.assemble_with_budget(
                "vt4", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("Body check:", messages[0]["content"])

    def test_registered_in_t5_after_affect(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t5 = _PROMPT_BLOCK_TIERS["T5_affect_style"]
        self.assertIn("vitality_block", t5)
        self.assertEqual(
            t5.index("vitality_block"), t5.index("affect_block") + 1,
        )


class IntimacyPacingProviderSlotTests(unittest.TestCase):
    """J12 intimacy-pacing provider lands in the system prompt, survives
    ``aggressive=True`` (a contained boundary matters most on long
    replies), is NOT suppressed under the K16 grounding-line modes
    (it's a consent/pacing cue, not ambient colour), and swallows
    provider exceptions so a bad provider can never strand the turn.

    The provider plumbing itself is exercised through the controller;
    this class only verifies the slot wiring in the assembler.
    """

    _CUE = (
        "Closeness dial -- reserved: keep your warmth gentle and "
        "contained right now."
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ip1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                intimacy_pacing=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "ip1", "what's up?",
                context_window=4096, response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_block_retained_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ip2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                intimacy_pacing=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "ip2", "x",
                context_window=4096, response_budget=256, aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_silent_when_provider_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ip3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(intimacy_pacing=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "ip3", "anything",
                context_window=4096, response_budget=256,
            )
            self.assertNotIn("Closeness dial", messages[0]["content"])

    def test_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="ip4", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("intimacy_pacing exploded")

            assembler.set_inner_life_providers(intimacy_pacing=_boom)
            messages, _ = assembler.assemble_with_budget(
                "ip4", "x",
                context_window=4096, response_budget=256,
            )
            self.assertNotIn("Closeness dial", messages[0]["content"])


class VulnerabilityBudgetProviderSlotTests(unittest.TestCase):
    """K15 vulnerability-budget provider lands in the system prompt
    right after the K30 self-noticing cluster (same "patterns I'm in"
    family), is NOT dropped under ``aggressive=True`` (a tight budget
    is exactly when the over-cap warning matters most -- long replies
    compound over-disclosure), and swallows provider exceptions so a
    bad provider can never strand the turn.

    The provider plumbing itself is exhaustively tested in
    ``tests/test_vulnerability_budget_provider.py``; this class only
    verifies the slot wiring + ordering in the assembler.
    """

    _CUE = (
        "You've shared a lot of softness with Jacob recently -- "
        "let yourself stay surface this turn."
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vb1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                vulnerability_budget=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "vb1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_block_lands_after_self_noticing(self) -> None:
        # K30 self-noticing is the closest sibling -- both are
        # "register I'm in / how much have I shared" cues. The
        # K15 block must land *after* the self-noticing one so
        # the rut-detection family (style + self-noticing) reads
        # first, then the depth-pacing nudge.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vb2", role="user", content="hi", token_count=2,
            )
            self_noticing_cue = "Heads-up: your last three replies all agreed."
            assembler.set_inner_life_providers(
                self_noticing=lambda: self_noticing_cue,
                vulnerability_budget=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "vb2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn(self_noticing_cue, content)
            self.assertIn(self._CUE, content)
            self.assertLess(
                content.index(self_noticing_cue),
                content.index(self._CUE),
            )

    def test_block_silent_when_provider_returns_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vb3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                vulnerability_budget=lambda: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "vb3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # The cue substring must not appear (the empty return is
            # the steady state -- a healthy budget renders nothing).
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_block_retained_under_aggressive(self) -> None:
        # K15 is NOT in the rut-cluster that gets dropped under
        # ``aggressive=True``. The pacing cue is one line and the
        # over-cap warning is exactly what should persist when the
        # budget is tight -- a long reply on a tight budget is when
        # over-disclosure compounds hardest.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vb4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                vulnerability_budget=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "vb4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_block_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="vb5", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("vulnerability_budget exploded")

            assembler.set_inner_life_providers(vulnerability_budget=_boom)
            messages, _ = assembler.assemble_with_budget(
                "vb5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # The cue must not appear, and the assembler must not
            # have raised -- prompt assembly proceeded normally.
            self.assertNotIn(self._CUE, messages[0]["content"])


class TaskCuesProviderSlotTests(unittest.TestCase):
    """Brain-orchestration chunk 5: parked task-cue provider lands
    in the system prompt right after the K32 user-reactions block
    in the T6 cluster.

    The cue rendering is exhaustively tested in
    ``tests/test_cue_render.py``; the provider plumbing in
    ``tests/test_task_orchestration_mixin.py``. This class only
    verifies the slot wiring + ordering + the "NOT dropped under
    aggressive" invariant.
    """

    _CUE = (
        "[parked task: file_search]\n"
        "- done — found 3 matches"
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tc1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                task_cues=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "tc1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_block_lands_after_user_reactions(self) -> None:
        # The audit constant ``_PROMPT_BLOCK_TIERS["T6_detectors"]``
        # places ``task_cues_block`` immediately after
        # ``user_reactions_block``. Both are "live read on what just
        # happened" beats -- K32 says "Jacob reacted", task cues
        # says "your background task finished / is blocked".
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tc2", role="user", content="hi", token_count=2,
            )
            reactions_cue = "Jacob just hearted your previous reply (heart)."
            assembler.set_inner_life_providers(
                user_reactions=lambda key, history: reactions_cue,
                task_cues=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "tc2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn(reactions_cue, content)
            self.assertIn(self._CUE, content)
            self.assertLess(
                content.index(reactions_cue),
                content.index(self._CUE),
            )

    def test_block_silent_when_provider_returns_empty(self) -> None:
        # The common case -- no parked task cues -- renders nothing.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tc3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(task_cues=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "tc3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_block_retained_under_aggressive(self) -> None:
        # A parked task cue is exactly the kind of thing tight
        # budgets must keep -- a blocked task waiting for an
        # answer is more urgent than ambient grounding. Pinned in
        # the audit constant as NOT droppable.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tc4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(task_cues=lambda: self._CUE)
            messages, _ = assembler.assemble_with_budget(
                "tc4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._CUE, messages[0]["content"])

    def test_block_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="tc5", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("task_cues exploded")

            assembler.set_inner_life_providers(task_cues=_boom)
            messages, _ = assembler.assemble_with_budget(
                "tc5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # The cue must not appear, and the assembler must not
            # have raised -- prompt assembly proceeded normally.
            self.assertNotIn(self._CUE, messages[0]["content"])

    def test_audit_constant_lists_block_in_t6(self) -> None:
        # Defense-in-depth: the contributor guide pins block names
        # in ``_PROMPT_BLOCK_TIERS``. A future refactor that drops
        # the entry would let new blocks slip into the wrong tier
        # silently.
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("task_cues_block", t6)
        # Order: user_reactions_block before task_cues_block.
        self.assertLess(
            t6.index("user_reactions_block"),
            t6.index("task_cues_block"),
        )


class RunningTasksProviderSlotTests(unittest.TestCase):
    """Brain-orchestration chunk 6: running-tasks state block.

    Sibling slot to :class:`TaskCuesProviderSlotTests`. The block
    is rendered BEFORE the task-cues block so the prompt reads
    "you're doing A; A just finished" in order. NOT dropped under
    ``aggressive``: when the user asks "are you still working on
    X?" they expect Aiko to know, even on a tight budget.
    """

    _BLOCK = (
        "Tasks running for Jacob right now:\n"
        "- file_search (running, 60%)"
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rt1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                running_tasks=lambda: self._BLOCK,
            )
            messages, _ = assembler.assemble_with_budget(
                "rt1",
                "still working?",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(self._BLOCK, messages[0]["content"])

    def test_block_lands_before_task_cues(self) -> None:
        # State (what's running) precedes deltas (what finished /
        # is blocked) -- mirrors the audit constant order.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rt2", role="user", content="hi", token_count=2,
            )
            cues_block = "[parked task: file_read]\n- done — read 2.3kb"
            assembler.set_inner_life_providers(
                running_tasks=lambda: self._BLOCK,
                task_cues=lambda: cues_block,
            )
            messages, _ = assembler.assemble_with_budget(
                "rt2",
                "status?",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn(self._BLOCK, content)
            self.assertIn(cues_block, content)
            self.assertLess(
                content.index(self._BLOCK),
                content.index(cues_block),
            )

    def test_block_silent_when_provider_returns_empty(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rt3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(running_tasks=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "rt3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(self._BLOCK, messages[0]["content"])

    def test_block_retained_under_aggressive(self) -> None:
        # Pinned NOT in the aggressive-drop set: "are you still
        # working on X?" needs an honest answer on every budget.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rt4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                running_tasks=lambda: self._BLOCK,
            )
            messages, _ = assembler.assemble_with_budget(
                "rt4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn(self._BLOCK, messages[0]["content"])

    def test_block_provider_exception_swallowed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="rt5", role="user", content="hi", token_count=2,
            )

            def _boom() -> str:
                raise RuntimeError("running_tasks exploded")

            assembler.set_inner_life_providers(running_tasks=_boom)
            messages, _ = assembler.assemble_with_budget(
                "rt5",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(self._BLOCK, messages[0]["content"])

    def test_audit_constant_lists_block_in_t6(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("running_tasks_block", t6)
        # Order: user_reactions_block < running_tasks_block <
        # task_cues_block. State (running) precedes deltas
        # (cues / results).
        self.assertLess(
            t6.index("user_reactions_block"),
            t6.index("running_tasks_block"),
        )
        self.assertLess(
            t6.index("running_tasks_block"),
            t6.index("task_cues_block"),
        )


class GroundingLineModeTests(unittest.TestCase):
    """K16 unified ambient grounding line modes.

    Locks the suppression matrix:
      ``off``     -- grounding line absent; granular blocks render.
      ``replace`` -- grounding line present; eight granular blocks
                     suppressed (circadian, ambient_noise, affect,
                     mood_hint, relationship, user_state, world,
                     activity).
      ``split``   -- grounding line present; only situational blocks
                     suppressed (circadian, ambient_noise, world,
                     activity); affect / mood_hint / relationship /
                     user_state retained.

    Anniversary, profile, novelty, stagnation, knowledge_gaps,
    belief_gaps, agenda, axes, petname, vocal_tone, catchphrase,
    narrative, arc, pajama are NEVER suppressed and are checked here
    only as a regression guard.
    """

    GRANULAR_PROVIDERS = {
        "circadian": "GRAN_CIRCADIAN",
        "ambient_noise": "GRAN_NOISE",
        "world": "GRAN_WORLD",
        "activity": "GRAN_ACTIVITY",
        "affect": "GRAN_AFFECT",
        "relationship": "GRAN_RELATIONSHIP",
        "user_state": "GRAN_USER_STATE",
        "anniversary": "GRAN_ANNIV",
        "axes": "GRAN_AXES",
    }

    def _wire(self, assembler, *, grounding_text: str) -> None:
        kwargs = {name: (lambda v=value: v) for name, value in self.GRANULAR_PROVIDERS.items()}
        kwargs["grounding_line"] = lambda: grounding_text
        assembler.set_inner_life_providers(**kwargs)

    def test_off_mode_keeps_all_granular_blocks(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g1", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("off")
            self._wire(assembler, grounding_text="GROUND_LINE_OFF_PARAGRAPH")
            messages, _ = assembler.assemble_with_budget(
                "g1", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertNotIn("GROUND_LINE", content)
            for label in self.GRANULAR_PROVIDERS.values():
                self.assertIn(label, content, f"missing {label} in off mode")

    def test_replace_mode_drops_eight_blocks_keeps_others(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g2", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("replace")
            self._wire(assembler, grounding_text="GROUND_LINE_REPLACE")
            messages, _ = assembler.assemble_with_budget(
                "g2", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("GROUND_LINE_REPLACE", content)
            # Eight blocks dropped under replace.
            for label in (
                "GRAN_CIRCADIAN", "GRAN_NOISE",
                "GRAN_WORLD", "GRAN_ACTIVITY",
                "GRAN_AFFECT", "GRAN_RELATIONSHIP",
                "GRAN_USER_STATE",
            ):
                self.assertNotIn(label, content, f"{label} should be suppressed in replace mode")
            # Always-standalone regression guards.
            self.assertIn("GRAN_ANNIV", content)
            self.assertIn("GRAN_AXES", content)

    def test_split_mode_drops_situational_keeps_trend(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g3", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("split")
            self._wire(assembler, grounding_text="GROUND_LINE_SPLIT")
            messages, _ = assembler.assemble_with_budget(
                "g3", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("GROUND_LINE_SPLIT", content)
            # Situational blocks dropped under split.
            for label in (
                "GRAN_CIRCADIAN", "GRAN_NOISE",
                "GRAN_WORLD", "GRAN_ACTIVITY",
            ):
                self.assertNotIn(label, content, f"{label} should be suppressed in split mode")
            # Trend / phase blocks retained under split.
            for label in (
                "GRAN_AFFECT", "GRAN_RELATIONSHIP", "GRAN_USER_STATE",
            ):
                self.assertIn(label, content, f"{label} should be retained in split mode")
            # Always-standalone.
            self.assertIn("GRAN_ANNIV", content)
            self.assertIn("GRAN_AXES", content)

    def test_invalid_mode_clamps_to_off(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g4", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("nonsense")
            self._wire(assembler, grounding_text="GROUND_LINE_INVALID")
            messages, _ = assembler.assemble_with_budget(
                "g4", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            # Mode clamped to off -> grounding block builds (provider
            # still returns text), but no granular suppression fires.
            self.assertIn("GRAN_CIRCADIAN", content)
            self.assertIn("GRAN_AFFECT", content)

    def test_grounding_line_dropped_under_aggressive(self) -> None:
        # Even in replace/split, aggressive trim suppresses the
        # grounding line (paragraph savings come from the rolling
        # summary anyway).
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g5", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("replace")
            self._wire(assembler, grounding_text="GROUND_LINE_AGG")
            messages, _ = assembler.assemble_with_budget(
                "g5", "x",
                context_window=4096, response_budget=256, aggressive=True,
            )
            content = messages[0]["content"]
            self.assertNotIn("GROUND_LINE_AGG", content)

    def test_grounding_line_provider_timing_recorded(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="g6", role="user", content="hi", token_count=2,
            )
            assembler.set_grounding_line_mode("replace")
            self._wire(assembler, grounding_text="GROUND_LINE_TIMING")
            _, telemetry = assembler.assemble_with_budget(
                "g6", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("grounding_line", telemetry.provider_ms)
            self.assertGreaterEqual(telemetry.provider_ms["grounding_line"], 0.0)


class PhaseTelemetryTests(unittest.TestCase):
    """P2 (perf backlog): per-provider wall time + aggregate phase
    timings on :class:`PromptTelemetry`. These tests pin the data
    contract -- not the absolute timing numbers, which are machine-
    dependent."""

    def test_provider_ms_only_includes_providers_that_ran(self) -> None:
        # No providers wired -> empty dict, not a hardcoded list of
        # zeros. This is the v1 promise: the dict reflects live wiring,
        # not a legacy 10-block schema.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt1", role="user", content="hi", token_count=2,
            )
            _, telem = assembler.assemble_with_budget(
                "pt1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(telem.provider_ms, {})

    def test_provider_ms_records_each_wired_provider(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                affect=lambda: "affect",
                circadian=lambda: "circ",
                novelty=lambda _t: "Heads-up.",
                stagnation=lambda _t: "",
            )
            _, telem = assembler.assemble_with_budget(
                "pt2",
                "anything",
                context_window=4096,
                response_budget=256,
            )
            # Static (zero-arg) providers go through the cached slice
            # build, which has its own timing path; we don't pin it
            # here. The live (per-turn) providers MUST appear.
            self.assertIn("novelty", telem.provider_ms)
            self.assertIn("stagnation", telem.provider_ms)
            for name, ms in telem.provider_ms.items():
                # Wall time must always be non-negative -- catches
                # timer-direction bugs.
                self.assertGreaterEqual(ms, 0.0, f"provider {name}")

    def test_provider_ms_round_tripped_through_as_dict(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                novelty=lambda _t: "Heads-up.",
            )
            _, telem = assembler.assemble_with_budget(
                "pt3", "x", context_window=4096, response_budget=256,
            )
            payload = telem.as_dict()
            # Survives round-trip and is JSON-friendly (floats only).
            self.assertIn("novelty", payload["provider_ms"])
            self.assertIsInstance(payload["provider_ms"]["novelty"], float)
            # New top-level fields exist.
            self.assertIn("rag_lookup_ms", payload)
            self.assertIn("assemble_ms", payload)
            self.assertGreaterEqual(payload["assemble_ms"], 0.0)

    def test_assemble_ms_covers_full_build(self) -> None:
        # ``assemble_ms`` must be at least the sum of recorded provider
        # times -- catches a bug where the timer is started in the
        # wrong place (e.g. *after* the slice cache instead of at the
        # top of ``assemble_with_budget``).
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                novelty=lambda _t: "n",
                belief_gaps=lambda: "b",
                knowledge_gaps=lambda _t: "k",
            )
            _, telem = assembler.assemble_with_budget(
                "pt4", "x", context_window=4096, response_budget=256,
            )
            provider_total = sum(telem.provider_ms.values())
            # Allow a small float-rounding tolerance: provider_ms
            # entries are rounded to 2dp, ``assemble_ms`` likewise.
            self.assertGreaterEqual(
                telem.assemble_ms + 0.05, provider_total,
                f"assemble_ms={telem.assemble_ms} < provider_total={provider_total}",
            )

    def test_embed_fields_default_to_zero_without_turn_runner(self) -> None:
        # ``assemble_with_budget`` only stamps the assemble/RAG/provider
        # phase fields; the P1 embed_calls/embed_ms are populated by
        # ``TurnRunner`` post-build. Direct callers (tests, ad-hoc
        # scripts) should see clean zeros.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt5", role="user", content="hi", token_count=2,
            )
            _, telem = assembler.assemble_with_budget(
                "pt5", "x", context_window=4096, response_budget=256,
            )
            self.assertEqual(telem.embed_calls, 0)
            self.assertEqual(telem.embed_ms, 0.0)


class FailingProviderTimingTests(unittest.TestCase):
    """A provider that raises must still record a timing bucket -- the
    operator wants to see "novelty took 3ms then exploded", not "novelty
    silently disappeared from the telemetry"."""

    def test_raising_provider_is_still_timed(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="pt6", role="user", content="hi", token_count=2,
            )

            def _boom(_t: str) -> str:
                raise RuntimeError("explode")

            assembler.set_inner_life_providers(novelty=_boom)
            _, telem = assembler.assemble_with_budget(
                "pt6", "x", context_window=4096, response_budget=256,
            )
            # The provider raised but timing must still be recorded so
            # operators can see "this provider is broken AND was slow".
            self.assertIn("novelty", telem.provider_ms)


class GrammarAddendumTests(unittest.TestCase):
    """Spot-checks on the new dynamic prompt addendum builders.

    These are the prompt-side surface that nudges the LLM into using
    ``[[overlay:tail_wag]]`` / ``[[outfit:day]]`` etc. instead of
    falling back to italic prose stage directions.
    """

    def test_avatar_providers_and_block_costs_follow_persona_presence(self) -> None:
        from unittest.mock import Mock

        flags = {"has_wink": True, "has_pajamas": True}
        grammar = {
            "overlay_grammar_block": _build_overlay_grammar_addendum(flags),
            "outfit_grammar_block": _build_outfit_grammar_addendum(flags),
            "motion_grammar_block": _build_motion_grammar_addendum(["wave"]),
        }
        for persona in ("", "A test persona."):
            with self.subTest(persona=persona), _TempDb() as db:
                assembler = _make_assembler(db, persona_text=persona)
                capabilities = Mock(return_value=flags)
                motions = Mock(return_value=["wave"])
                assembler.set_inner_life_providers(
                    avatar_capabilities=capabilities, motion_names=motions,
                )
                messages, telemetry = assembler.assemble_with_budget(
                    "s1", "Hello", context_window=32000, response_budget=512,
                )
                self.assertEqual((capabilities.call_count, motions.call_count),
                                 (1, 1) if persona else (0, 0))
                for block, text in grammar.items():
                    self.assertTrue(text)
                    self.assertEqual(text in messages[0]["content"], bool(persona))
                    self.assertEqual(telemetry.block_chars[block], len(text) if persona else 0)

    def test_overlay_addendum_includes_both_winks_under_has_wink(self) -> None:
        # ``has_wink`` is the single capability flag covering both
        # eyes; the gesture grammar advertises ``wink_left`` AND
        # ``wink_right`` even though there's no separate flag for
        # each. Without the flag-override this test would catch a
        # silent regression where the wink lines disappear.
        block = _build_overlay_grammar_addendum({
            "has_wink": True,
            "has_tail_wag": True,
        })
        self.assertIn("[[overlay:wink_left]]", block)
        self.assertIn("[[overlay:wink_right]]", block)
        self.assertIn("[[overlay:tail_wag]]", block)

    def test_overlay_addendum_split_into_emotional_and_gesture_tiers(self) -> None:
        block = _build_overlay_grammar_addendum({
            "has_blush": True,
            "has_wink": True,
            "has_tail_wag": True,
        })
        self.assertIn("Emotional overlays", block)
        self.assertIn("Body gestures", block)
        # The gesture tier explicitly forbids prose stage directions.
        self.assertIn("*shakes tail*", block)
        self.assertIn("never replace", block.lower())

    def test_overlay_addendum_empty_when_no_caps(self) -> None:
        self.assertEqual(_build_overlay_grammar_addendum({}), "")
        self.assertEqual(_build_overlay_grammar_addendum(None), "")

    def test_outfit_addendum_advertises_only_what_rig_supports(self) -> None:
        # The bullet rule lines (``- [[outfit:X]]``) are gated on the
        # capability flags. The illustrative example may still mention
        # ``[[outfit:day]]`` even when the rig only supports pajamas;
        # we check the bullet specifically.
        block = _build_outfit_grammar_addendum({"has_pajamas": True})
        self.assertIn("- [[outfit:pajamas]]", block)
        self.assertNotIn("- [[outfit:day]]", block)
        self.assertNotIn("- [[outfit:pajamas_hooded]]", block)
        block2 = _build_outfit_grammar_addendum({"has_day_clothes": True})
        self.assertIn("- [[outfit:day]]", block2)
        self.assertNotIn("- [[outfit:pajamas]]", block2)
        self.assertNotIn("- [[outfit:pajamas_hooded]]", block2)

    def test_outfit_addendum_advertises_pajamas_hooded_variant(self) -> None:
        # Hooded pajamas is a capability-gated bullet just like the
        # bare pajamas / day options: present iff ``has_pajamas_hooded``
        # is True, and unaffected by the other outfit flags.
        block = _build_outfit_grammar_addendum({"has_pajamas_hooded": True})
        self.assertIn("- [[outfit:pajamas_hooded]]", block)
        self.assertNotIn("- [[outfit:pajamas]]", block)
        self.assertNotIn("- [[outfit:day]]", block)

    def test_outfit_addendum_full_rig_lists_all_three(self) -> None:
        # Real Alexia exposes all three outfit caps; the grammar must
        # advertise every supported variant so the LLM can pick.
        block = _build_outfit_grammar_addendum({
            "has_pajamas": True,
            "has_pajamas_hooded": True,
            "has_day_clothes": True,
        })
        self.assertIn("- [[outfit:pajamas]]", block)
        self.assertIn("- [[outfit:pajamas_hooded]]", block)
        self.assertIn("- [[outfit:day]]", block)

    def test_outfit_addendum_empty_without_outfit_caps(self) -> None:
        self.assertEqual(
            _build_outfit_grammar_addendum({"has_blush": True}),
            "",
        )

    def test_motion_addendum_intersects_rig_with_registry(self) -> None:
        # Rig ships ``dh`` (cloth sway, not in registry) and ``wave``
        # (in registry). Only the wave should surface.
        block = _build_motion_grammar_addendum(["dh", "wave"])
        self.assertIn("[[motion:wave]]", block)
        self.assertNotIn("[[motion:dh]]", block)

    def test_motion_addendum_empty_when_no_recognised_motions(self) -> None:
        self.assertEqual(_build_motion_grammar_addendum(["dh"]), "")
        self.assertEqual(_build_motion_grammar_addendum([]), "")

    def test_motion_grammar_clarifies_gestures_are_overlays(self) -> None:
        """The motion block must explicitly steer the LLM away from
        ``[[motion:tail_wag]]`` / ``[[motion:wink_*]]`` / ``[[motion:ear_wiggle]]``
        — those are overlays. Without the contrast clarifier the model
        confused the two channels and the request fell on the floor.
        """
        block = _build_motion_grammar_addendum(["wave"])
        self.assertIn("[[overlay:", block)
        block_lower = block.lower()
        self.assertIn("tail-wag", block_lower)

    def test_overlay_gesture_grammar_contrasts_with_motion(self) -> None:
        """The body-gestures section in the overlay block must contrast
        with the motion channel: an explicit ``[[motion:tail_wag]] does
        nothing`` line (or equivalent) is the one nudge that pushed the
        LLM to consistently pick the overlay tag in our regression turn.
        """
        block = _build_overlay_grammar_addendum({"has_tail_wag": True})
        self.assertIn("[[motion:tail_wag]]", block)
        self.assertIn("[[overlay:tail_wag]]", block)


class SpeechGrammarAddendumTests(unittest.TestCase):
    """The ``_SPEECH_GRAMMAR_ADDENDUM`` mirrors persona-side rules in a
    place that survives a user rewriting / deleting their persona file.
    Locks in the existing stage-direction + correction grammar plus the
    name-templated "match <user>'s register" cue from A2 (user-affect
    awareness).
    """

    def test_addendum_advertises_core_stage_directions(self) -> None:
        for tag in ("[[laugh]]", "[[sigh]]", "[[gasp]]", "[[hum]]"):
            self.assertIn(tag, _SPEECH_GRAMMAR_ADDENDUM)
        self.assertIn("[[correct]]", _SPEECH_GRAMMAR_ADDENDUM)

    def test_addendum_instructs_aiko_to_match_user_register(self) -> None:
        """A2: when the prompt mentions ``User sounds: …`` or
        ``Right now <name>: …`` (vocal_tone / user_state blocks),
        Aiko should mirror the register instead of ignoring the cue.
        Without this nudge the LLM treats the cues as decoration.
        """
        from app.core.session.prompt_assembler import build_speech_grammar_addendum

        addendum = build_speech_grammar_addendum("Jacob")
        self.assertIn("Match Jacob's register", addendum)
        # Anchor on the actual block names so a future rename of the
        # vocal_tone / user_state prompt prefixes catches this test
        # before it ships.
        self.assertIn("User sounds:", addendum)
        self.assertIn("Right now Jacob:", addendum)
        # Behavioral instruction must explicitly forbid the mechanical
        # phrasing we observed in early prototypes.
        addendum_lower = addendum.lower()
        self.assertIn("naturally", addendum_lower)
        self.assertIn("never quote the system line", addendum_lower)
        self.assertIn("without evidence", addendum_lower)
        self.assertNotIn("you sound wiped", addendum_lower)
        self.assertNotIn("pumped", addendum_lower)


class SensoryAnchorProviderTests(unittest.TestCase):
    """K24 ``sensory_anchor`` provider tests.

    The cue is additive on top of ambient awareness (world +
    activity), so it survives K16 ``replace`` mode -- the fused
    grounding paragraph never mentions specific items + verb
    classes, so there's no risk of redundancy. It IS dropped
    under ``aggressive=True`` because the body beat is texture,
    not steering-critical content.
    """

    _CUE = (
        "Small physical beat available: the tea pot is right here. "
        "If a body anchor would land naturally this reply, "
        "you could pick it up -- otherwise let it pass."
    )

    def test_sensory_anchor_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                sensory_anchor=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "sn1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "Small physical beat available", messages[0]["content"],
            )

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(sensory_anchor=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "sn2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "Small physical beat available", messages[0]["content"],
            )

    def test_sensory_anchor_survives_k16_replace_mode(self) -> None:
        # K24 explicitly NOT added to the K16 suppression matrix.
        # The fused grounding paragraph never enumerates items +
        # verb classes, so the body beat is texture on top, not a
        # redundant restatement.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                sensory_anchor=lambda: self._CUE,
                grounding_line=lambda: (
                    "It's Sunday morning. Jacob's reading upbeat."
                ),
                world=lambda: "World: at the desk.",
                activity=lambda: "Jacob is in Cursor.",
            )
            assembler.set_grounding_line_mode("replace")
            messages, _ = assembler.assemble_with_budget(
                "sn3",
                "x",
                context_window=4096,
                response_budget=256,
            )
            # World + activity are subsumed by the grounding line,
            # but the sensory anchor survives.
            content = messages[0]["content"]
            self.assertNotIn("World: at the desk.", content)
            self.assertIn("Small physical beat available", content)

    def test_sensory_anchor_dropped_under_aggressive(self) -> None:
        # When budget is tight (``aggressive=True``), body texture
        # is the first thing to go. Mirror the K20 calibration
        # block's behaviour here -- the body beat is not steering-
        # critical, just texture.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn4", role="user", content="hi", token_count=2,
            )
            calls: list[str] = []

            def provider() -> str:
                calls.append("called")
                return self._CUE

            assembler.set_inner_life_providers(sensory_anchor=provider)
            messages, _ = assembler.assemble_with_budget(
                "sn4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(
                "Small physical beat available", messages[0]["content"],
            )
            # And the provider must not have been called -- the
            # block is gated *before* the provider runs to save the
            # cooldown-arming side effect.
            self.assertEqual(calls, [])


class MisattunementProviderTests(unittest.TestCase):
    """K23 ``misattunement`` provider tests.

    Per-turn provider that takes ``user_text`` (same shape as the
    K6/K18 novelty/stagnation providers). NOT in the K16 suppression
    set -- the fused grounding line never carries misattunement
    signal, so the K23 cue is purely additive on top.
    """

    _CUE = (
        "Heads-up: Jacob just gave a short reply after your last full "
        "answer.\nPull back this turn: shorter reply, lighter weight, "
        "drop the agenda."
    )

    def test_misattunement_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="m1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                misattunement=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "m1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "just gave a short reply", messages[0]["content"],
            )

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="m2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                misattunement=lambda _ut: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "m2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "just gave a short reply", messages[0]["content"],
            )

    def test_provider_receives_user_text(self) -> None:
        # Same shape as K6/K18 novelty/stagnation -- the provider
        # signature takes the current user message so it can read
        # length / topic-continuity off of it.
        captured: list[str] = []

        def provider(user_text: str) -> str:
            captured.append(user_text)
            return ""

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="m3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(misattunement=provider)
            assembler.assemble_with_budget(
                "m3",
                "current user input here",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(captured, ["current user input here"])

    def test_misattunement_survives_k16_replace_mode(self) -> None:
        # K23 is explicitly NOT in the K16 suppression matrix --
        # the fused grounding paragraph carries circadian / world /
        # activity / affect signals but never length-shrink or
        # topic-pivot signal, so K23 is additive.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="m4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                misattunement=lambda _ut: self._CUE,
                grounding_line=lambda: (
                    "It's Sunday afternoon. Jacob's reading low-energy."
                ),
                world=lambda: "World: at the desk.",
                activity=lambda: "Jacob is in Cursor.",
            )
            assembler.set_grounding_line_mode("replace")
            messages, _ = assembler.assemble_with_budget(
                "m4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "just gave a short reply", messages[0]["content"],
            )

    def test_misattunement_not_dropped_under_aggressive(self) -> None:
        # Like the K8 rupture and K17 clarification cues, K23 is a
        # steering signal that benefits the aggressive turn -- pulling
        # back IS exactly the kind of correction an aggressive turn
        # wants.
        calls: list[str] = []

        def provider(user_text: str) -> str:
            calls.append(user_text)
            return self._CUE

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="m5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(misattunement=provider)
            messages, _ = assembler.assemble_with_budget(
                "m5",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertEqual(len(calls), 1)
            self.assertIn(
                "just gave a short reply", messages[0]["content"],
            )


class OpinionInjectionProviderTests(unittest.TestCase):
    """K29 ``opinion_injection`` provider tests.

    Per-turn provider that takes ``user_text`` (same shape as K23
    misattunement / K6 novelty / K18 stagnation). NOT in the K16
    suppression set -- the fused grounding line never carries
    stance signal, so the K29 cue is purely additive on top.
    """

    _CUE = (
        "Heads-up: you've got a stored stance on this and it actually "
        "differs from what Jacob just said -- you wrote: 'I don't like "
        "horror movies'.\nSay your take in your own register -- one "
        "sentence, your preference, not advice for him."
    )

    def test_opinion_injection_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                opinion_injection=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "o1",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "stored stance on this", messages[0]["content"],
            )

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                opinion_injection=lambda _ut: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "o2",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertNotIn(
                "stored stance on this", messages[0]["content"],
            )

    def test_provider_receives_user_text(self) -> None:
        captured: list[str] = []

        def provider(user_text: str) -> str:
            captured.append(user_text)
            return ""

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(opinion_injection=provider)
            assembler.assemble_with_budget(
                "o3",
                "I like horror movies a lot",
                context_window=4096,
                response_budget=256,
            )
            self.assertEqual(captured, ["I like horror movies a lot"])

    def test_opinion_injection_survives_k16_replace_mode(self) -> None:
        # K29 is explicitly NOT in the K16 suppression matrix -- the
        # fused grounding paragraph carries circadian / world /
        # activity / affect signals but never stance signal, so K29
        # is additive.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                opinion_injection=lambda _ut: self._CUE,
                grounding_line=lambda: (
                    "It's Sunday afternoon. Jacob's reading low-energy."
                ),
                world=lambda: "World: at the desk.",
                activity=lambda: "Jacob is in Cursor.",
            )
            assembler.set_grounding_line_mode("replace")
            messages, _ = assembler.assemble_with_budget(
                "o4",
                "x",
                context_window=4096,
                response_budget=256,
            )
            self.assertIn(
                "stored stance on this", messages[0]["content"],
            )

    def test_opinion_injection_not_dropped_under_aggressive(self) -> None:
        # Like K8 / K17 / K23, K29 is a steering signal that benefits
        # the aggressive turn -- "share your take" is exactly the
        # kind of register-tilt an aggressive turn wants.
        calls: list[str] = []

        def provider(user_text: str) -> str:
            calls.append(user_text)
            return self._CUE

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(opinion_injection=provider)
            messages, _ = assembler.assemble_with_budget(
                "o5",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertEqual(len(calls), 1)
            self.assertIn(
                "stored stance on this", messages[0]["content"],
            )

    def test_opinion_injection_lands_after_misattunement(self) -> None:
        # When both K23 and K29 fire on the same turn, the K29 cue
        # must land AFTER the K23 cue so the "pull back" + "share
        # your take" instructions never appear in opposite orders.
        # This is the established ordering for the noticing-Jacob
        # cluster (K17 -> K8 -> K23 -> K29).
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="o6", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                misattunement=lambda _ut: (
                    "Heads-up: Jacob just gave a short reply after your "
                    "last full answer.\nPull back this turn."
                ),
                opinion_injection=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "o6",
                "x",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            misattunement_pos = content.find("just gave a short reply")
            opinion_pos = content.find("stored stance on this")
            self.assertGreater(misattunement_pos, -1)
            self.assertGreater(opinion_pos, -1)
            self.assertLess(misattunement_pos, opinion_pos)


class StancePersistenceProviderTests(unittest.TestCase):
    """K46 ``stance_persistence`` provider slot tests.

    Per-turn provider that takes ``user_text``. Sits in the T6 detector
    tier right after K29 ``opinion_injection_block`` so the "share your
    take" + "don't cave" cues read in order. NOT in the K16 suppression
    set; NOT dropped under aggressive mode.
    """

    _CUE = (
        "Heads-up: Jacob is pushing back a little on a taste you just "
        "shared (you noted: 'I prefer cozy stories') -- but this is your "
        "*preference*, not a fact he's correcting."
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sp1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                stance_persistence=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "sp1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("pushing back a little", messages[0]["content"])

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sp2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                stance_persistence=lambda _ut: "",
            )
            messages, _ = assembler.assemble_with_budget(
                "sp2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("pushing back a little", messages[0]["content"])

    def test_provider_receives_user_text(self) -> None:
        captured: list[str] = []

        def provider(user_text: str) -> str:
            captured.append(user_text)
            return ""

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sp3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(stance_persistence=provider)
            assembler.assemble_with_budget(
                "sp3", "really?", context_window=4096, response_budget=256,
            )
            self.assertEqual(captured, ["really?"])

    def test_not_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sp4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                stance_persistence=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "sp4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertIn("pushing back a little", messages[0]["content"])

    def test_lands_after_opinion_injection(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sp5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                opinion_injection=lambda _ut: (
                    "Heads-up: you've got a stored stance on this.\nSay it."
                ),
                stance_persistence=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "sp5", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            opinion_pos = content.find("stored stance on this")
            stance_pos = content.find("pushing back a little")
            self.assertGreater(opinion_pos, -1)
            self.assertGreater(stance_pos, -1)
            self.assertLess(opinion_pos, stance_pos)

    def test_tier_slot_after_opinion_injection(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("stance_persistence_block", t6)
        self.assertLess(
            t6.index("opinion_injection_block"),
            t6.index("stance_persistence_block"),
        )


class LongArcCallbackProviderTests(unittest.TestCase):
    """K63 ``long_arc_callback`` provider slot tests.

    Per-turn provider that takes ``user_text``. Sits in the T6 detector
    tier right after K64a ``associative_wander_block`` (both are "this
    reminds me of" surfaces). Query-aware; DROPPED under aggressive mode
    (a rare flourish, not a steering signal).
    """

    _CUE = (
        "Heads-up: what Jacob just said connects to something he told you a "
        "long while back -- \"your dad's workshop\" (about 3 months ago). "
        "Float it as a question."
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="lac1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                long_arc_callback=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "lac1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("long while back", messages[0]["content"])

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="lac2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(long_arc_callback=lambda _ut: "")
            messages, _ = assembler.assemble_with_budget(
                "lac2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("long while back", messages[0]["content"])

    def test_provider_receives_user_text(self) -> None:
        captured: list[str] = []

        def provider(user_text: str) -> str:
            captured.append(user_text)
            return ""

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="lac3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(long_arc_callback=provider)
            assembler.assemble_with_budget(
                "lac3", "tell me more", context_window=4096, response_budget=256,
            )
            self.assertEqual(captured, ["tell me more"])

    def test_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="lac4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                long_arc_callback=lambda _ut: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "lac4",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("long while back", messages[0]["content"])

    def test_tier_slot_after_associative_wander(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("long_arc_callback_block", t6)
        self.assertLess(
            t6.index("associative_wander_block"),
            t6.index("long_arc_callback_block"),
        )


class DormantInterestProviderTests(unittest.TestCase):
    """K67 ``dormant_interest`` provider slot tests.

    No-arg, lull-gated provider. Sits in the T6 detector tier right after
    K54 ``topic_appetite_block`` (both are "things Aiko could bring up on a
    lull" permission slips) and must therefore land after the K18 stagnation
    provider. DROPPED under aggressive mode (a rare nicety, not steering).
    """

    _CUE = (
        "Heads-up: \"garage band\" used to come up between you two a lot, but "
        "it's gone quiet for a good while now."
    )

    def test_block_lands_in_system_prompt(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="di1", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                dormant_interest=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "di1", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("gone quiet", messages[0]["content"])

    def test_empty_provider_drops_block(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="di2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(dormant_interest=lambda: "")
            messages, _ = assembler.assemble_with_budget(
                "di2", "x", context_window=4096, response_budget=256,
            )
            self.assertNotIn("gone quiet", messages[0]["content"])

    def test_dropped_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="di3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                dormant_interest=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "di3",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("gone quiet", messages[0]["content"])

    def test_tier_slot_after_topic_appetite(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("dormant_interest_block", t6)
        self.assertLess(
            t6.index("topic_appetite_block"),
            t6.index("dormant_interest_block"),
        )


class ConductNoticeProviderTests(unittest.TestCase):
    _CUE = (
        "A relationship habit you may acknowledge:\n"
        "I think I may have been returning to the same interpretation."
    )

    def test_block_lands_normally_but_drops_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="l42", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                conduct_notice=lambda: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "l42", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("same interpretation", messages[0]["content"])
            messages, _ = assembler.assemble_with_budget(
                "l42",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn("same interpretation", messages[0]["content"])

    def test_tier_slot_follows_taste_counterweight(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertLess(
            t6.index("taste_lean_block"),
            t6.index("conduct_notice_block"),
        )


class ConceptLearningProviderTests(unittest.TestCase):
    _CUE = (
        "Something you understand differently now:\n"
        "You used to read it as: likes detailed answers."
    )

    def test_block_lands_normally_but_drops_under_aggressive(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="l17", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                concept_learning=lambda _text: self._CUE,
            )
            messages, _ = assembler.assemble_with_budget(
                "l17", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("likes detailed answers", messages[0]["content"])
            messages, _ = assembler.assemble_with_budget(
                "l17",
                "x",
                context_window=4096,
                response_budget=256,
                aggressive=True,
            )
            self.assertNotIn(
                "likes detailed answers", messages[0]["content"]
            )

    def test_provider_receives_the_live_turn(self) -> None:
        seen: list[str] = []
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="l17", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                concept_learning=lambda text: seen.append(text) or "",
            )
            assembler.assemble_with_budget(
                "l17", "about depth", context_window=4096,
                response_budget=256,
            )
        self.assertEqual(seen, ["about depth"])

    def test_a_raising_provider_never_breaks_assembly(self) -> None:
        def boom(_text: str) -> str:
            raise RuntimeError("nope")

        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="l17", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(concept_learning=boom)
            messages, _ = assembler.assemble_with_budget(
                "l17", "x", context_window=4096, response_budget=256,
            )
            self.assertIn("P", messages[0]["content"])

    def test_tier_slot_sits_with_the_other_lull_slips(self) -> None:
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("concept_learning_block", t6)
        self.assertLess(
            t6.index("conduct_notice_block"),
            t6.index("concept_learning_block"),
        )


class WallClockHistoryPrefixTests(unittest.TestCase):
    """K-time1: per-message ``[N min ago]`` prefix on chat history.

    Without these prefixes the LLM has no clock against in-session
    history and pattern-matches future-tense plans ("visiting my
    grandparents in half an hour") as completed past events after
    only a couple of message turns. The prefix supplies the missing
    anchor. Default ON; toggleable via
    ``agent.history_age_prefix_enabled``.
    """

    def _make_row(
        self,
        *,
        role: str = "user",
        content: str = "hi",
        created_at: str = "2026-05-31T12:00:00+00:00",
    ) -> "MessageRow":  # type: ignore[name-defined]
        from app.core.infra.chat_database import MessageRow

        return MessageRow(
            id=1,
            session_id="sn",
            role=role,
            content=content,
            token_count=2,
            created_at=created_at,
        )

    def test_format_age_bands(self) -> None:
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)

        def fmt(delta: timedelta) -> str:
            iso = (now - delta).isoformat()
            return PromptAssembler._format_age(iso, now)

        # Sub-minute -> "just now".
        self.assertEqual(fmt(timedelta(seconds=0)), "just now")
        self.assertEqual(fmt(timedelta(seconds=30)), "just now")
        # 1-59 min -> "N min ago".
        self.assertEqual(fmt(timedelta(minutes=1)), "1 min ago")
        self.assertEqual(fmt(timedelta(minutes=2)), "2 min ago")
        self.assertEqual(fmt(timedelta(minutes=45)), "45 min ago")
        # Hour+ same day -> "today HH:MM" (UTC anchor in test).
        same_day = fmt(timedelta(hours=2))
        self.assertTrue(
            same_day.startswith("today "),
            f"expected 'today HH:MM', got {same_day!r}",
        )
        # Yesterday -> "yesterday HH:MM".
        yday = fmt(timedelta(days=1, hours=1))
        self.assertTrue(
            yday.startswith("yesterday "),
            f"expected 'yesterday HH:MM', got {yday!r}",
        )

    def test_format_age_unparseable_returns_empty(self) -> None:
        from datetime import datetime, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        self.assertEqual(PromptAssembler._format_age("", now), "")
        self.assertEqual(PromptAssembler._format_age("not-iso", now), "")
        self.assertEqual(PromptAssembler._format_age("   ", now), "")

    def test_format_age_future_timestamp_renders_as_just_now(self) -> None:
        # Clock-skew defence: writers slightly ahead of readers should
        # not produce nonsense like "in 3 minutes".
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        future_iso = (now + timedelta(minutes=2)).isoformat()
        self.assertEqual(PromptAssembler._format_age(future_iso, now), "just now")

    def test_fit_history_injects_prefix_when_enabled(self) -> None:
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        rows = [
            self._make_row(
                role="user",
                content="I am driving to my grandparents",
                created_at=(now - timedelta(minutes=5)).isoformat(),
            ),
            self._make_row(
                role="assistant",
                content="that sounds nice",
                created_at=(now - timedelta(minutes=4)).isoformat(),
            ),
        ]
        msgs, _, kept, dropped = PromptAssembler._fit_history(
            rows, budget_tokens=2048, prefix_enabled=True, now=now,
        )
        self.assertEqual(kept, 2)
        self.assertEqual(dropped, 0)
        self.assertTrue(msgs[0]["content"].startswith("[5 min ago] "))
        self.assertTrue(msgs[1]["content"].startswith("[4 min ago] "))
        self.assertIn("driving to my grandparents", msgs[0]["content"])

    def test_fit_history_disabled_leaves_content_untouched(self) -> None:
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        original = "byte-identical content"
        rows = [
            self._make_row(
                content=original,
                created_at=(now - timedelta(minutes=5)).isoformat(),
            ),
        ]
        msgs, _, kept, _ = PromptAssembler._fit_history(
            rows, budget_tokens=2048, prefix_enabled=False, now=now,
        )
        self.assertEqual(kept, 1)
        self.assertEqual(msgs[0]["content"], original)
        # Defensive: even with prefix_enabled=False the helper must
        # not mutate the source MessageRow.
        self.assertEqual(rows[0].content, original)

    def test_fit_history_unparseable_timestamp_skips_prefix(self) -> None:
        from datetime import datetime, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        rows = [
            self._make_row(content="hello", created_at="not-iso"),
        ]
        msgs, _, kept, _ = PromptAssembler._fit_history(
            rows, budget_tokens=2048, prefix_enabled=True, now=now,
        )
        self.assertEqual(kept, 1)
        # No prefix prepended -- raw content survives.
        self.assertEqual(msgs[0]["content"], "hello")

    def test_fit_history_prefix_counts_against_budget(self) -> None:
        # Token accounting must include the prefix, otherwise the
        # history block can overshoot the budget by ~5 tokens per
        # kept message.
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 5, 31, 13, 32, tzinfo=timezone.utc)
        row = self._make_row(
            content="some content here that takes a few tokens",
            created_at=(now - timedelta(minutes=2)).isoformat(),
        )
        _, with_prefix_tokens, _, _ = PromptAssembler._fit_history(
            [row], budget_tokens=2048, prefix_enabled=True, now=now,
        )
        _, without_prefix_tokens, _, _ = PromptAssembler._fit_history(
            [row], budget_tokens=2048, prefix_enabled=False, now=now,
        )
        self.assertGreater(with_prefix_tokens, without_prefix_tokens)

    def test_assembler_default_emits_prefix(self) -> None:
        # End-to-end smoke through assemble_with_budget: prefix
        # appears in the rendered history role messages.
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="P")
            db.add_message(
                session_id="sn-pref",
                role="user",
                content="here is a past user message",
                token_count=8,
            )
            db.add_message(
                session_id="sn-pref",
                role="assistant",
                content="and a past assistant reply",
                token_count=8,
            )
            messages, _ = assembler.assemble_with_budget(
                "sn-pref",
                "current user input",
                context_window=4096,
                response_budget=256,
            )
            # System message + 2 history + the current user message.
            history_msgs = [m for m in messages if m["role"] != "system"]
            self.assertEqual(len(history_msgs), 3)
            # First two carry the bracketed prefix; the current
            # user input (last message) does not.
            for hm in history_msgs[:2]:
                self.assertTrue(
                    hm["content"].startswith("["),
                    f"expected wall-clock prefix on history msg, got {hm['content']!r}",
                )
            self.assertEqual(history_msgs[-1]["content"], "current user input")

    def test_assembler_toggle_off_drops_prefix(self) -> None:
        with _TempDb() as db:
            persona_path = Path("data/persona/aiko_companion.txt")
            assembler = PromptAssembler(
                db,
                persona_path=persona_path,
                recent_window=20,
                history_age_prefix_enabled=False,
            )
            db.add_message(
                session_id="sn-off",
                role="user",
                content="prior message",
                token_count=4,
            )
            messages, _ = assembler.assemble_with_budget(
                "sn-off",
                "now message",
                context_window=4096,
                response_budget=256,
            )
            history_msgs = [m for m in messages if m["role"] != "system"]
            # Prior user message must come through byte-identical.
            self.assertIn("prior message", [m["content"] for m in history_msgs])
            # Specifically: no bracketed prefix on the prior message.
            prior = next(m for m in history_msgs if m["content"] != "now message")
            self.assertFalse(prior["content"].startswith("["))


class _StubMemoryRetriever:
    """Drop-in stand-in for :class:`MemoryRetriever` that returns a
    fixed RAG block. Lets the prefix-ordering tests below render a
    realistic T3 ``memory_block`` slot without spinning up the real
    LanceDB-backed retriever (the contract we care about is the
    block's position in the system prompt, not its content)."""

    def __init__(self, block: str) -> None:
        self._block = block

    def block_for(
        self, user_text: str, *, user_display_name: str = "",
    ) -> str:
        del user_text, user_display_name
        return self._block


class PromptCachePrefixOrderingTests(unittest.TestCase):
    """Cross-tier invariants for the prompt-cache prefix-stability ladder.

    OpenAI prompt caching matches on token prefix, so the order of
    blocks in ``messages[0]["content"]`` is the actual contract — the
    moment a per-turn block lands above a stable block, every token
    after it is uncached. These tests lock the cross-tier boundaries
    in place; in-tier ordering is covered by the per-block tests
    above (``test_turning_over_lands_after_absence_curiosity`` etc.).

    Each test wires up enough providers to force a representative
    pair of blocks to appear in the system prompt, then asserts the
    stable block's text comes before the volatile block's text.

    Reference: ``_PROMPT_BLOCK_TIERS`` constant in
    ``app/core/session/prompt_assembler.py`` + ``docs/prompt-caching.md``.
    """

    def _build(
        self,
        session_id: str,
        *,
        persona_text: str = "P_TEST_TOKEN",
        summary_line: str | None = None,
        memory_block: str | None = None,
        **providers: object,
    ) -> str:
        """Assemble a turn with the given providers and return the
        rendered system-prompt content (``messages[0]["content"]``)."""
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text=persona_text)
            if summary_line is not None:
                db.save_summary(
                    session_id=session_id,
                    summary=summary_line,
                    summary_tokens=10,
                    messages_summarized=0,
                )
            db.add_message(
                session_id=session_id, role="user",
                content="hi", token_count=2,
            )
            if memory_block is not None:
                # The T3 memory_block is now the unified relevant_context
                # region; inject the sentinel text via the region provider so
                # the prefix-ladder tests still exercise the T3 slot.
                from app.core.session.context_budget_selector import (
                    RelevantContext,
                )
                assembler.set_relevant_context_provider(
                    lambda _mb=memory_block, **_kw: RelevantContext(text=_mb)
                )
            if providers:
                assembler.set_inner_life_providers(**providers)  # type: ignore[arg-type]
            messages, _ = assembler.assemble_with_budget(
                session_id,
                "x",
                context_window=8192,
                response_budget=256,
            )
            return messages[0]["content"]

    def _assert_before(
        self, content: str, earlier: str, later: str, *, why: str,
    ) -> None:
        e_idx = content.find(earlier)
        l_idx = content.find(later)
        self.assertGreaterEqual(
            e_idx, 0, f"expected {earlier!r} in system prompt",
        )
        self.assertGreaterEqual(
            l_idx, 0, f"expected {later!r} in system prompt",
        )
        self.assertLess(
            e_idx, l_idx,
            f"prompt-cache ladder broken: {why} "
            f"({earlier!r} at {e_idx} must precede {later!r} at {l_idx})",
        )

    def test_persona_precedes_affect_block(self) -> None:
        # T0 (persona) must precede T5 (affect) — the canonical
        # "stable above volatile" invariant. Persona is the single
        # cheapest reason a chat session caches well; an inversion
        # here would drop OpenAI cache-hit-rate to ~0 across the
        # entire turn.
        content = self._build(
            "p1",
            affect=lambda: "Affect: arousal moderate, valence positive.",
        )
        self._assert_before(
            content, "P_TEST_TOKEN", "Affect:",
            why="persona (T0) must precede affect (T5)",
        )

    def test_profile_precedes_memory(self) -> None:
        # T0 (profile) is stable user facts; T3 (memory_block) is
        # per-turn RAG retrieval. The arc-cluster + summary cluster
        # all sit above the memory block in the ladder.
        content = self._build(
            "p2",
            profile=lambda: "User profile (P_PROFILE_LINE):\n- coffee.",
            memory_block="Recent memories:\n- (P_MEMORY_LINE) yesterday.",
        )
        self._assert_before(
            content, "P_PROFILE_LINE", "P_MEMORY_LINE",
            why="profile (T0) must precede memory_block (T3)",
        )

    def test_relationship_precedes_memory(self) -> None:
        # T1 (relationship) ahead of T3 (memory). Same reasoning as
        # the profile case: semi-stable arc/relationship content
        # caches across consecutive turns, but the moment it sits
        # below RAG, that benefit evaporates.
        content = self._build(
            "p3",
            relationship=lambda: "Relationship state: P_REL_LINE.",
            memory_block="Recent memories:\n- (P_MEMORY_LINE) yesterday.",
        )
        self._assert_before(
            content, "P_REL_LINE", "P_MEMORY_LINE",
            why="relationship (T1) must precede memory_block (T3)",
        )

    def test_summary_precedes_memory(self) -> None:
        # T2 (summary, compaction-only) before T3 (RAG). Summary
        # rows only mutate when SummaryWorker collapses old history,
        # so they're effectively static between compaction events
        # and must sit above the per-turn RAG block.
        content = self._build(
            "p4",
            summary_line="P_SUMMARY_LINE: earlier we discussed sushi.",
            memory_block="Recent memories:\n- (P_MEMORY_LINE).",
        )
        self._assert_before(
            content, "P_SUMMARY_LINE", "P_MEMORY_LINE",
            why="summary (T2) must precede memory_block (T3)",
        )

    def test_memory_precedes_affect(self) -> None:
        # T3 (RAG) ahead of T5 (affect). The per-turn affect cluster
        # is one of the cache-killers; pushing it ahead of memory
        # would invalidate every RAG hit in the prefix.
        content = self._build(
            "p5",
            memory_block="Recent memories:\n- (P_MEMORY_LINE).",
            affect=lambda: "Affect: P_AFFECT_LINE.",
        )
        self._assert_before(
            content, "P_MEMORY_LINE", "P_AFFECT_LINE",
            why="memory_block (T3) must precede affect (T5)",
        )

    def test_memory_precedes_detectors(self) -> None:
        # T3 (RAG) ahead of T6 (any detector). novelty is a
        # representative T6 block — fires on user_text distance,
        # changes every turn.
        content = self._build(
            "p6",
            memory_block="Recent memories:\n- (P_MEMORY_LINE).",
            novelty=lambda _u: (
                "Heads-up: Jacob just brought up P_NOVELTY_LINE."
            ),
        )
        self._assert_before(
            content, "P_MEMORY_LINE", "P_NOVELTY_LINE",
            why="memory_block (T3) must precede novelty (T6)",
        )

    def test_affect_precedes_detectors(self) -> None:
        # T5 (affect) ahead of T6 (detectors). Affect updates AFTER
        # every reply; detectors fire on the live user_text just
        # received. Both volatile, but the ladder still pins their
        # relative order so a future contributor doesn't accidentally
        # interleave new blocks.
        content = self._build(
            "p7",
            affect=lambda: "Affect: P_AFFECT_LINE.",
            knowledge_gaps=lambda _u: (
                "Wondering about: P_KGAP_LINE."
            ),
        )
        self._assert_before(
            content, "P_AFFECT_LINE", "P_KGAP_LINE",
            why="affect (T5) must precede knowledge_gaps (T6)",
        )

    def test_affect_precedes_upcoming_horizon(self) -> None:
        # K-time3: the upcoming-horizon cue is a T6 future-plan surface.
        # It must sit below the T5 affect cluster (and is wired into the
        # cascade via the ``upcoming_horizon`` provider).
        content = self._build(
            "p7b",
            affect=lambda: "Affect: P_AFFECT_LINE.",
            upcoming_horizon=lambda: "Coming up for Jacob: P_HORIZON_LINE.",
        )
        self._assert_before(
            content, "P_AFFECT_LINE", "P_HORIZON_LINE",
            why="affect (T5) must precede upcoming_horizon (T6)",
        )

    def test_affect_precedes_session_clock(self) -> None:
        # K-time4: the session-clock cue is a T6 within-session time
        # surface. It sits below the T5 affect cluster and is wired into
        # the cascade via the ``session_clock`` provider.
        content = self._build(
            "p7c",
            affect=lambda: "Affect: P_AFFECT_LINE.",
            session_clock=lambda: (
                "You and Jacob have been talking for P_CLOCK_LINE now."
            ),
        )
        self._assert_before(
            content, "P_AFFECT_LINE", "P_CLOCK_LINE",
            why="affect (T5) must precede session_clock (T6)",
        )

    def test_session_clock_sits_in_gap_cluster(self) -> None:
        # Pinned ordering: reconnection (J5, cross-session return) leads
        # the gap cluster, the K-time4 within-session sibling follows it,
        # and both precede K14 absence_curiosity.
        from app.core.session.prompt_assembler import _PROMPT_BLOCK_TIERS

        t6 = _PROMPT_BLOCK_TIERS["T6_detectors"]
        self.assertIn("session_clock_block", t6)
        self.assertLess(
            t6.index("reconnection_block"),
            t6.index("session_clock_block"),
        )
        self.assertLess(
            t6.index("session_clock_block"),
            t6.index("absence_curiosity_block"),
        )

    def test_persona_precedes_world(self) -> None:
        # T0 persona before T4 world. World/posture cues change when
        # the user gives Aiko an item or she moves rooms; they
        # mustn't displace the stable cache prefix.
        content = self._build(
            "p8",
            world=lambda: "Room: P_WORLD_LINE (Aiko is at her desk).",
        )
        self._assert_before(
            content, "P_TEST_TOKEN", "P_WORLD_LINE",
            why="persona (T0) must precede world (T4)",
        )

    def test_full_ladder_round_trip(self) -> None:
        # End-to-end: with one representative block from each tier
        # rendered, confirm the assembled system prompt walks the
        # tiers in order. Failure here means a tier is in the wrong
        # slot in the cascade — read ``_PROMPT_BLOCK_TIERS`` next to
        # the actual ``system_parts.append`` sequence to find the
        # culprit.
        content = self._build(
            "p9",
            persona_text="P_T0_LINE",
            summary_line="P_T2_LINE: rolling summary.",
            memory_block="Recent memories:\n- (P_T3_LINE).",
            relationship=lambda: "Relationship: P_T1_LINE.",
            ambient_noise=lambda: "Ambient noise: P_T4_LINE.",
            affect=lambda: "Affect: P_T5_LINE.",
            novelty=lambda _u: "Heads-up: P_T6_LINE.",
        )
        # Locate each tier's sentinel and assert they appear in order.
        sentinels = [
            "P_T0_LINE", "P_T1_LINE", "P_T2_LINE",
            "P_T3_LINE", "P_T4_LINE", "P_T5_LINE", "P_T6_LINE",
        ]
        positions = [(s, content.find(s)) for s in sentinels]
        for s, pos in positions:
            self.assertGreaterEqual(
                pos, 0, f"expected sentinel {s!r} in system prompt",
            )
        for (s_a, p_a), (s_b, p_b) in zip(positions, positions[1:], strict=False):
            self.assertLess(
                p_a, p_b,
                f"prompt-cache ladder out of order at {s_a!r} (pos {p_a}) "
                f"-> {s_b!r} (pos {p_b}); fix the system_parts cascade "
                "in app/core/session/prompt_assembler.py",
            )


class CueRegisterRotationTests(unittest.TestCase):
    """K51 — cue-register rotation in the assembler.

    Producers keep emitting the literal ``Heads-up: ...``; with the
    switch ON the assembler rewrites the prefix per cue block,
    deterministic per turn, so two cues in the same prompt never share
    a shape. OFF = byte-identical legacy cues. The shared-prefix lint
    runs regardless of the switch.
    """

    @staticmethod
    def _cue_line(content: str, body: str) -> str:
        for line in content.split("\n"):
            if body in line:
                return line
        raise AssertionError(f"no line containing {body!r} in prompt")

    def test_two_cues_get_different_prefixes(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=True,
            )
            db.add_message(
                session_id="cr1", role="user", content="hi", token_count=2,
            )
            # Bodies deliberately don't start at the prefix boundary:
            # the bare shape capitalises the first body letter, and the
            # searched substring must survive that.
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: the alpha cue body.",
                self_noticing=lambda: "Heads-up: the beta cue body.",
            )
            messages, _ = assembler.assemble_with_budget(
                "cr1",
                "what's up?",
                context_window=4096,
                response_budget=256,
            )
            content = messages[0]["content"]
            line_a = self._cue_line(content, "alpha cue body")
            line_b = self._cue_line(content, "beta cue body")
            prefix_a = line_a.split("alpha cue")[0]
            prefix_b = line_b.split("beta cue")[0]
            self.assertNotEqual(
                prefix_a, prefix_b,
                "consecutive cue blocks must land with different "
                f"register shapes; both got {prefix_a!r}",
            )

    def test_rotated_pooled_cue_commits_actual_inclusion(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        from app.core.session.surfacing_attempt import current_attempt

        cue = SimpleNamespace(
            id=1, cue_type="dropped_topic", created_at="2026-10-01T00:00:00+00:00",
            surfaced_count=0, text="Heads-up: the lens comparison still needs an answer.",
        )
        for seed in range(4):
            with self.subTest(seed=seed), _TempDb() as db:
                committed = []
                assembler = _make_assembler(
                    db, persona_text="P", cue_register_rotation_enabled=True,
                )

                def provider(committed=committed):
                    current_attempt.get().stage(
                        self, cue, lambda: committed.append(cue.id), block="dropped_topic_block",
                    )
                    return cue.text

                assembler.set_inner_life_providers(dropped_topic=provider)
                with patch("app.core.conversation.cue_register.turn_seed", return_value=seed):
                    messages, telemetry = assembler.assemble_with_budget(
                        "rotated_claim", "Compare the lenses", context_window=4096,
                        response_budget=256,
                    )
                self.assertIn("lens comparison", messages[0]["content"])
                self.assertEqual(committed, [cue.id])
                self.assertEqual(telemetry.surfacing_trace[-1]["claims"][0]["state"], "committed")

    def test_within_turn_determinism(self) -> None:
        # The tool pass and the streaming pass assemble the same
        # prompt twice — rotation must not disagree between them.
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=True,
            )
            db.add_message(
                session_id="cr2", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: opener rut.",
                self_noticing=lambda: "Heads-up: agreeing too much.",
            )
            first, _ = assembler.assemble_with_budget(
                "cr2", "same text",
                context_window=4096, response_budget=256,
            )
            second, _ = assembler.assemble_with_budget(
                "cr2", "same text",
                context_window=4096, response_budget=256,
            )
            self.assertEqual(first[0]["content"], second[0]["content"])

    def test_rotation_varies_across_turns(self) -> None:
        # Different user text -> different seed -> at least one cue
        # lands with a different shape (4 shapes, 1 cue, distinct
        # seeds modulo 4 give distinct prefixes for most pairs; pick
        # texts verified to differ).
        from app.core.conversation import cue_register

        text_a = "hello there"
        text_b = "ok"
        # Guard the fixture: the two texts must select different
        # shapes for ordinal 0 at the same history length.
        self.assertNotEqual(
            cue_register.turn_seed(text_a, 1) % 4,
            cue_register.turn_seed(text_b, 1) % 4,
        )
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=True,
            )
            db.add_message(
                session_id="cr3", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: the gamma cue body.",
            )
            msgs_a, _ = assembler.assemble_with_budget(
                "cr3", text_a, context_window=4096, response_budget=256,
            )
            msgs_b, _ = assembler.assemble_with_budget(
                "cr3", text_b, context_window=4096, response_budget=256,
            )
            line_a = self._cue_line(msgs_a[0]["content"], "gamma cue body")
            line_b = self._cue_line(msgs_b[0]["content"], "gamma cue body")
            self.assertNotEqual(line_a, line_b)

    def test_switch_off_preserves_literal_heads_up(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=False,
            )
            db.add_message(
                session_id="cr4", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: cue alpha body.",
                self_noticing=lambda: "Heads-up: cue beta body.",
            )
            messages, _ = assembler.assemble_with_budget(
                "cr4", "x", context_window=4096, response_budget=256,
            )
            content = messages[0]["content"]
            self.assertIn("Heads-up: cue alpha body.", content)
            self.assertIn("Heads-up: cue beta body.", content)

    def test_lint_fires_with_rotation_off_and_three_same_prefix(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=False,
            )
            db.add_message(
                session_id="cr5", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: cue one.",
                self_noticing=lambda: "Heads-up: cue two.",
                mood_inertia=lambda: "Heads-up: cue three.",
            )
            with self.assertLogs("app.prompt_assembler", level="INFO") as logs:
                assembler.assemble_with_budget(
                    "cr5", "x", context_window=4096, response_budget=256,
                )
            self.assertTrue(
                any("cue-lint:" in line for line in logs.output),
                f"expected a cue-lint INFO line, got: {logs.output}",
            )

    def test_lint_silent_with_rotation_on(self) -> None:
        with _TempDb() as db:
            assembler = _make_assembler(
                db, persona_text="P", cue_register_rotation_enabled=True,
            )
            db.add_message(
                session_id="cr6", role="user", content="hi", token_count=2,
            )
            assembler.set_inner_life_providers(
                style_pattern=lambda: "Heads-up: cue one.",
                self_noticing=lambda: "Heads-up: cue two.",
                mood_inertia=lambda: "Heads-up: cue three.",
            )
            log_obj = logging.getLogger("app.prompt_assembler")
            records: list[logging.LogRecord] = []

            class _Capture(logging.Handler):
                def emit(self, record: logging.LogRecord) -> None:
                    records.append(record)

            handler = _Capture(level=logging.INFO)
            log_obj.addHandler(handler)
            try:
                assembler.assemble_with_budget(
                    "cr6", "x", context_window=4096, response_budget=256,
                )
            finally:
                log_obj.removeHandler(handler)
            lint_lines = [
                r for r in records if "cue-lint:" in r.getMessage()
            ]
            self.assertEqual(
                lint_lines, [],
                "rotation on must spread prefixes so the lint stays quiet",
            )


class BlockCharTableTests(unittest.TestCase):
    """P31a — per-block character costs, and the registry audit they buy.

    ``block_char_table`` resolves the ``_PROMPT_BLOCK_TIERS`` names
    against the assembler's block locals. That makes the ladder
    self-checking for the first time: before this, a renamed block
    variable left a silently stale entry in a constant that nothing
    verified.
    """

    def _telemetry(self, **providers: object) -> PromptTelemetry:
        with _TempDb() as db:
            assembler = _make_assembler(db, persona_text="Persona body.")
            db.add_message(
                session_id="bc1", role="user", content="hi", token_count=2,
            )
            if providers:
                assembler.set_inner_life_providers(**providers)  # type: ignore[arg-type]
            _, telem = assembler.assemble_with_budget(
                "bc1", "x", context_window=8192, response_budget=256,
            )
            return telem

    def test_every_registered_block_name_resolves(self) -> None:
        # The point of the whole mechanism: a name in the ladder that no
        # longer matches a local is a documentation lie, and this is the
        # only thing that catches it.
        telem = self._telemetry()
        missing = sorted(set(_BLOCK_TIER_OF) - set(telem.block_chars))
        self.assertEqual(
            missing, [],
            "these _PROMPT_BLOCK_TIERS names resolve to no block local "
            f"(renamed or misspelled?): {missing}",
        )

    def test_reports_actual_lengths_including_empty_blocks(self) -> None:
        telem = self._telemetry(
            affect=lambda: "Affect: 12 chars ok",
        )
        self.assertEqual(
            telem.block_chars["affect_block"], len("Affect: 12 chars ok"),
        )
        # An unwired block reports 0 rather than vanishing -- "renders
        # every turn, always empty" is a finding, not an absence.
        self.assertEqual(telem.block_chars["tease_rhythm_block"], 0)

    def test_persona_and_addenda_are_measured(self) -> None:
        telem = self._telemetry()
        self.assertGreater(telem.block_chars["persona"], 0)
        self.assertGreater(telem.block_chars["speech_grammar_addendum"], 0)
        self.assertGreater(telem.block_chars["touch_grammar_addendum"], 0)
        self.assertGreater(telem.block_chars["learned_style_addendum"], 0)

    def test_every_name_has_exactly_one_tier(self) -> None:
        seen: dict[str, str] = {}
        for tier, names in _PROMPT_BLOCK_TIERS.items():
            for name in names:
                self.assertNotIn(
                    name, seen,
                    f"{name} is registered in both {seen.get(name)} and {tier}",
                )
                seen[name] = tier

    def test_block_chars_stays_out_of_the_broadcast_dict(self) -> None:
        # ~90 keys of debug data must not ride the per-turn WS metrics.
        telem = self._telemetry()
        self.assertNotIn("block_chars", telem.as_dict())

    def test_resolver_prefers_the_exact_name(self) -> None:
        table = block_char_table({
            "persona": "exact",
            "persona_block": "suffixed and longer",
        })
        self.assertEqual(table["persona"], len("exact"))

    def test_non_string_locals_are_ignored(self) -> None:
        # ``relevant_context`` resolves to a text local, but a provider
        # result object shares the stem; only strings are measurable.
        table = block_char_table({"relevant_context": object()})
        self.assertNotIn("relevant_context", table)


def _cascade_block_order() -> list[str]:
    """The order blocks really reach ``system_parts``, read off the source.

    Parsing the cascade beats assembling a prompt with 106 sentinel
    providers: it sees every block, not just the ones a test managed to
    wire, and it cannot be fooled by a block that renders empty. The T3
    region is spliced rather than appended, so the
    ``t3_insert_index = len(system_parts)`` assignment stands in for its
    position.
    """
    source = textwrap.dedent(
        inspect.getsource(PromptAssembler.assemble_with_budget),
    )
    events: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr == "append"
                and isinstance(func.value, ast.Name)
                and func.value.id == "system_parts"
                and len(node.args) == 1
                and isinstance(node.args[0], ast.Name)
            ):
                events.append((node.lineno, node.args[0].id))
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "t3_insert_index"
                ):
                    events.append((node.lineno, "relevant_context_block"))
    events.sort()
    return [name for _, name in events]


def _ladder_name(local_var: str) -> str:
    """Map a cascade local back to its ``_PROMPT_BLOCK_TIERS`` name."""
    if local_var in _BLOCK_TIER_OF:
        return local_var
    for suffix in ("_block", "_text"):
        if local_var.endswith(suffix):
            stem = local_var[: -len(suffix)]
            if stem in _BLOCK_TIER_OF:
                return stem
    return local_var


class PromptLadderOrderTests(unittest.TestCase):
    """P44 — the tier constant must agree with the append cascade.

    Divergence accounting sums ``lost_chars`` over every block at and
    after the break *in ladder order*, so a constant that lists blocks
    in a different order than the prompt actually renders them silently
    misattributes the cost of a cache miss. Before P44 the constant
    called itself "purely documentation" and had drifted: T1 listed
    ``axes_block`` ahead of ``anniversary_block`` / ``milestone_block``
    while the cascade appends them the other way round.
    """

    def test_ladder_order_matches_the_cascade(self) -> None:
        cascade = [_ladder_name(var) for var in _cascade_block_order()]
        ladder = [name for names in _PROMPT_BLOCK_TIERS.values() for name in names]
        # Compare only the registered blocks; an unregistered append is
        # caught by the membership test below with a clearer message.
        cascade_registered = [n for n in cascade if n in _BLOCK_TIER_OF]
        self.assertEqual(
            cascade_registered, ladder,
            "_PROMPT_BLOCK_TIERS disagrees with the system_parts cascade. "
            "lost_chars is computed from ladder order, so the constant "
            "has to match the order blocks are actually appended in.",
        )

    def test_every_appended_block_is_registered(self) -> None:
        cascade = [_ladder_name(var) for var in _cascade_block_order()]
        unregistered = sorted({n for n in cascade if n not in _BLOCK_TIER_OF})
        self.assertEqual(
            unregistered, [],
            "these blocks are appended to the prompt but missing from "
            f"_PROMPT_BLOCK_TIERS, so they are invisible to divergence "
            f"accounting: {unregistered}",
        )

    def test_every_registered_block_is_appended(self) -> None:
        cascade = {_ladder_name(var) for var in _cascade_block_order()}
        orphans = sorted(set(_BLOCK_TIER_OF) - cascade)
        self.assertEqual(
            orphans, [],
            f"registered but never appended (stale ladder entries): {orphans}",
        )

    def test_tiers_are_contiguous_in_the_cascade(self) -> None:
        # The whole point of the ladder: no volatile block may sit above
        # a stable one. Tier indices must be non-decreasing.
        tier_rank = {tier: i for i, tier in enumerate(_PROMPT_BLOCK_TIERS)}
        ranks = [
            tier_rank[_BLOCK_TIER_OF[name]]
            for name in (_ladder_name(v) for v in _cascade_block_order())
            if name in _BLOCK_TIER_OF
        ]
        self.assertEqual(
            ranks, sorted(ranks),
            "a block is appended out of tier order, which breaks the "
            "cache prefix for everything after it",
        )

    def test_the_two_measured_prefix_breakers_sit_in_t6(self) -> None:
        """P44 — ``anniversary_block`` and ``narrative_block`` are volatile.

        Both read as background and neither is. Anniversary stamps
        ``last_anniversaried_at`` as a side effect of rendering, so it
        alternates between content and nothing on a 6h rotation;
        narrative is re-read from disk every turn by design. In T0/T1 the
        pair broke the prefix on 8 of 16 measured turns and took ~28 KB
        of otherwise-cacheable prompt down with them.
        """
        for name in ("anniversary_block", "narrative_block"):
            with self.subTest(block=name):
                self.assertEqual(
                    _BLOCK_TIER_OF[name], "T6_detectors",
                    f"{name} renders per-turn; promoting it back up the "
                    "ladder re-breaks the cache prefix for the whole "
                    "prompt beneath it.",
                )


if __name__ == "__main__":
    unittest.main()
