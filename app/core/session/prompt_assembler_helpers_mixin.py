"""Helper methods for :class:`app.core.session.prompt_assembler.PromptAssembler`.

Split out to keep the assembler file under the size budget. These methods
are composed onto PromptAssembler via inheritance, so they run with full
access to ``self``. Patch ``app.core.session.prompt_assembler_helpers_mixin``
for any module-level symbol they look up.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, TYPE_CHECKING

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.infra import timephrase as _timephrase
from app.core.infra.chat_database import MessageRow, SummaryRow
from app.core.proactive.cue_accounting import CUE_POLICIES
from app.core.session.session_continuity import render_continuity_block
from app.core.session.prompt_support import (
    _MESSAGE_OVERHEAD,
    build_speech_grammar_addendum,
    HANDLING_PREAMBLE,
    HANDLING_SECTIONS,
    SPEECH_TEXTURE_SECTION_HEADER,
    conditional_handling_path_for,
    split_persona_section,
    strip_persona_section,
    _TOUCH_GRAMMAR_ADDENDUM,
    ProviderTimings,
    _safe_provider,
    _StaticSlices,
)
from app.llm.token_utils import estimate_messages_tokens, estimate_tokens

if TYPE_CHECKING:
    from app.core.memory.memory_retriever import MemoryRetriever
    from app.core.rag.rag_retriever import RagRetriever

log = logging.getLogger("app.prompt_assembler")

_PROTECTED_HANDLING = {
    "user_correction_block": "Honor the user's correction; do not repeat the superseded claim.",
    "fact_reversal_block": "Own the correction and distinguish prior belief from new evidence.",
    "rupture_block": "Address the immediate repair before adding an optional subject.",
    "delivery_provenance_block": (
        "Delivery receipts do not prove attention, understanding or agreement. "
        "Unknown delivery is not permission to repeat everything."
    ),
}


class PromptAssemblerHelpersMixin:
    """Config setters, persona loader, slice-cache machinery,
    history fitting, and the small per-turn block renderers."""

    def set_diary_awareness_provider(self, provider: Callable[[], str]) -> None:
        self._diary_awareness_provider = provider

    def set_memory_awareness_provider(self, provider: Callable[[], str]) -> None:
        self._memory_awareness_provider = provider

    def set_memory_retriever(self, retriever: "MemoryRetriever | None") -> None:
        self._memory_retriever = retriever

    def set_rag_retriever(self, retriever: "RagRetriever | None") -> None:
        self._rag_retriever = retriever

    def set_relevant_context_provider(
        self, provider: "Callable[..., Any] | None", *,
        on_empty_exposure: "Callable[[], None] | None" = None,
    ) -> None:
        """Wire the unified context-budget region builder.

        The provider is called during ``assemble_with_budget`` with keyword
        args ``user_text``, ``recent_turns``, ``session_key``,
        ``budget_tokens`` (the reserved surfacing budget) and
        ``degrade_level`` and ``episode_question`` (an earlier request awaiting
        an episode identification). It returns a ``RelevantContext`` (``.text`` +
        ``.selection`` + ``.concept_trace``). ``None`` disables the region
        (memories / clusters / concepts simply don't surface).
        """
        self._relevant_context_provider = provider
        # A zero reservation skips the provider entirely. A final empty turn
        # must still replace the previous turn's exposure snapshot.
        self._empty_context_exposure = on_empty_exposure

    def set_context_budget_sizing(
        self,
        *,
        enabled: bool = True,
        fraction: float = 0.15,
        max_tokens: int = 4096,
        min_tokens: int = 256,
        history_floor_tokens: int = 1024,
    ) -> None:
        """Configure the surfacing-budget sizing (from memory settings).

        ``fraction`` * context_window, capped at ``max_tokens``, floored at
        ``min_tokens`` when there is room, and clamped so it never eats the
        ``history_floor_tokens`` protected history slice.
        """
        self._context_budget_enabled = bool(enabled)
        self._context_budget_fraction = max(0.0, min(0.8, float(fraction)))
        self._context_budget_max_tokens = max(0, int(max_tokens))
        self._context_budget_min_tokens = max(0, int(min_tokens))
        self._context_budget_history_floor_tokens = max(
            0, int(history_floor_tokens),
        )

    def _size_context_budget(
        self,
        *,
        context_window: int,
        budget_tokens: int,
        system_base_tokens: int,
        user_tokens: int,
        aggressive: bool,
    ) -> tuple[int, int]:
        """Reserve the surfacing budget *before* history, and pick the
        degradation level.

        Returns ``(surfacing_budget, degrade_level)``:
        - ``surfacing_budget`` = ``min(fraction*ctx, max_tokens)`` clamped to
          ``[0, avail - history_floor]``, then floored at ``min_tokens`` when
          that fits -- so it auto-scales with the window and never starves the
          protected history slice.
        - ``degrade_level`` 0 normal, 1 when the history floor forced the
          budget below its target (shrink surfacing / drop weakest), 2 under
          ``aggressive`` (floors only; history is squished harder instead).
        """
        if not getattr(self, "_context_budget_enabled", True):
            return 0, 2 if aggressive else 0
        avail = max(0, int(budget_tokens) - int(system_base_tokens) - int(user_tokens))
        target = min(
            int(self._context_budget_fraction * int(context_window)),
            int(self._context_budget_max_tokens),
        )
        hi = max(0, avail - int(self._context_budget_history_floor_tokens))
        surfacing = min(target, hi)
        if hi >= int(self._context_budget_min_tokens):
            surfacing = max(surfacing, int(self._context_budget_min_tokens))
        surfacing = max(0, min(surfacing, hi))
        if aggressive:
            return surfacing, 2
        degrade = 1 if surfacing < target else 0
        return surfacing, degrade

    def set_user_display_name_provider(
        self,
        provider: Callable[[], str] | None,
    ) -> None:
        """Wire the user-display-name resolver.

        Called lazily by the assembler each time a prompt block needs the
        name so a rename via ``identity_changed`` takes effect on the
        very next turn without a re-init.
        """
        self._user_display_name_provider = provider

    def _resolve_user_display_name(self) -> str:
        provider = self._user_display_name_provider
        if provider is None:
            return "the user"
        try:
            name = (provider() or "").strip()
        except Exception:
            return "the user"
        return name or "the user"

    def set_inner_life_providers(
        self,
        *,
        affect: Callable[[], str] | None = None,
        vitality: Callable[[], str] | None = None,
        # K92: the only provider taking arguments other than the live
        # user text -- it is handed the ladder names that rendered, since
        # it reports on them rather than adding a surface of its own.
        stance: Callable[[frozenset[str], str], str] | None = None,
        stance_admission: Callable[[frozenset[str], str, str], bool] | None = None,
        circadian: Callable[[], str] | None = None,
        day_color: Callable[[], str] | None = None,
        profile: Callable[[], str] | None = None,
        user_state: Callable[[], str] | None = None,
        relationship: Callable[[], str] | None = None,
        arc: Callable[[], str] | None = None,
        narrative: Callable[[], str] | None = None,
        agenda: Callable[[], str] | None = None,
        goals: Callable[[], str] | None = None,
        coactivation: Callable[[], str] | None = None,
        coactivation_trace: Callable[[], dict] | None = None,
        vocal_tone: Callable[[], str] | None = None,
        catchphrase: Callable[[], str] | None = None,
        voice_adoption: Callable[[], str] | None = None,
        petname: Callable[[], str] | None = None,
        ambient_noise: Callable[[], str] | None = None,
        avatar_capabilities: Callable[[], dict[str, bool] | None] | None = None,
        pajama: Callable[[], str] | None = None,
        motion_names: Callable[[], list[str]] | None = None,
        world: Callable[[], str] | None = None,
        conversation_situation: Callable[[str], str] | None = None,
        media_context: Callable[[str], str] | None = None,
        activity: Callable[[], str] | None = None,
        weather: Callable[[], str] | None = None,
        hobby: Callable[[], str] | None = None,
        anniversary: Callable[[], str] | None = None,
        milestone: Callable[[], str] | None = None,
        axes: Callable[[], str] | None = None,
        knowledge_gaps: Callable[[str], str] | None = None,
        knowledge_gap_notice: Callable[[str], str] | None = None,
        associative_wander: Callable[[str], str] | None = None,
        long_arc_callback: Callable[[str], str] | None = None,
        interest_drift: Callable[[str], str] | None = None,
        dormant_interest: Callable[[], str] | None = None,
        curiosity_gradient: Callable[[str], str] | None = None,
        topic_temperature: Callable[[str], str] | None = None,
        topic_confidence: Callable[[str], str] | None = None,
        earned_familiarity: Callable[[str], str] | None = None,
        user_expertise: Callable[[str], str] | None = None,
        knowledge_grounding: Callable[[str], str] | None = None,
        belief_gaps: Callable[[], str] | None = None,
        trusted_beliefs: Callable[[str], str] | None = None,
        clarification: Callable[[], str] | None = None,
        inside_joke: Callable[[], str] | None = None,
        calibration: Callable[[], str] | None = None,
        sensory_anchor: Callable[[], str] | None = None,
        rupture: Callable[[], str] | None = None,
        mood_inertia: Callable[[], str] | None = None,
        mood_drift: Callable[[], str] | None = None,
        self_correction: Callable[[], str] | None = None,
        dropped_topic: Callable[[], str] | None = None,
        user_correction: Callable[[], str] | None = None,
        fact_reversal: Callable[[], str] | None = None,
        promise_followthrough: Callable[[], str] | None = None,
        misattunement: Callable[[str], str] | None = None,
        implicit_need: Callable[[str], str | PracticalAnswer] | None = None,
        pursuit_history: Callable[[str], dict] | None = None,
        writing_items: Callable[[], list] | None = None,
        opinion_injection: Callable[[str], str] | None = None,
        boundary_clash: Callable[[str], str] | None = None,
        stance_persistence: Callable[[str], str] | None = None,
        absence_curiosity: Callable[[], str] | None = None,
        reconnection: Callable[[], str] | None = None,
        session_clock: Callable[[], str] | None = None,
        appreciation: Callable[[], str] | None = None,
        reciprocal_vulnerability: Callable[[str], str] | None = None,
        turning_over: Callable[[], str] | None = None,
        sleep_state: Callable[[], str] | None = None,
        sleep_return: Callable[[], str] | None = None,
        away_activities: Callable[[], str] | None = None,
        caught_mid_activity: Callable[[], str] | None = None,
        forward_curiosity: Callable[[], str] | None = None,
        # L30b takes ``user_text`` because it is dual-mode: the topic path
        # needs the live message, the gap path does not.
        concept_hypothesis: Callable[[str], str] | None = None,
        follow_up: Callable[[], str] | None = None,
        growth_witness: Callable[[], str] | None = None,
        self_callback: Callable[[], str] | None = None,
        second_thought: Callable[[str], str] | None = None,
        interest_continuation: Callable[[str], str] | None = None,
        calendar_anticipation: Callable[[str], str] | None = None,
        delivery_provenance: Callable[[], str] | None = None,
        aspiration_momentum: Callable[[], str] | None = None,
        tension: Callable[[], str] | None = None,
        wellbeing_concern: Callable[[], str] | None = None,
        companion_activity: Callable[[], str] | None = None,
        shared_ritual: Callable[[], str] | None = None,
        upcoming_horizon: Callable[[], str] | None = None,
        mood_shell: Callable[[], str] | None = None,
        intimacy_pacing: Callable[[], str] | None = None,
        novelty: Callable[[str], str] | None = None,
        stagnation: Callable[[str], str] | None = None,
        style_pattern: Callable[[], str] | None = None,
        question_balance: Callable[[], str] | None = None,
        tease_rhythm: Callable[[], str] | None = None,
        style_signal: Callable[[], str] | None = None,
        self_noticing: Callable[[], str] | None = None,
        vulnerability_budget: Callable[[], str] | None = None,
        curiosity_seeds: Callable[[], str] | None = None,
        idle_seeds: Callable[[], str] | None = None,
        wants: Callable[[], str] | None = None,
        initiative: Callable[[str], str] | None = None,
        live_talk_about: Callable[[], str] | None = None,
        thread_ownership: Callable[[str], str] | None = None,
        topic_appetite: Callable[[], str] | None = None,
        taste_lean: Callable[[], str] | None = None,
        pursuit_lean: Callable[[], str] | None = None,
        conduct_notice: Callable[[], str] | None = None,
        concept_learning: Callable[[str], str] | None = None,
        emotion_episode: Callable[[str], str] | None = None,
        tease_ledger: Callable[[], str] | None = None,
        grounding_line: Callable[[], str] | None = None,
        user_reactions: Callable[[str, list], str] | None = None,
        reaction_answer: Callable[[str, str, list], PracticalAnswer | None] | None = None,
        attachments: Callable[[], str] | None = None,
        seen_image: Callable[[], str] | None = None,
        task_cues: Callable[[], str] | None = None,
        running_tasks: Callable[[], str] | None = None,
    ) -> None:
        """Register optional inner-life block providers.

        Each provider returns a short, prompt-ready string (or empty to
        skip). Workers register themselves via this hook so the assembler
        doesn't need to know about every concrete table.
        """
        if affect is not None:
            self._affect_provider = affect
        if media_context is not None:
            self._media_context_provider = media_context
        if vitality is not None:
            self._vitality_provider = vitality
        if circadian is not None:
            self._circadian_provider = circadian
        if day_color is not None:
            self._day_color_provider = day_color
        if profile is not None:
            self._profile_provider = profile
        if user_state is not None:
            self._user_state_provider = user_state
        if relationship is not None:
            self._relationship_provider = relationship
        if arc is not None:
            self._arc_provider = arc
        if narrative is not None:
            self._narrative_provider = narrative
        if agenda is not None:
            self._agenda_provider = agenda
        if goals is not None:
            self._goals_provider = goals
        if coactivation is not None:
            self._coactivation_provider = coactivation
        if coactivation_trace is not None:
            self._coactivation_trace_provider = coactivation_trace
        if vocal_tone is not None:
            self._vocal_tone_provider = vocal_tone
        if catchphrase is not None:
            self._catchphrase_provider = catchphrase
        if voice_adoption is not None:
            self._voice_adoption_provider = voice_adoption
        if petname is not None:
            self._petname_provider = petname
        if ambient_noise is not None:
            self._ambient_noise_provider = ambient_noise
        if avatar_capabilities is not None:
            self._avatar_capabilities_provider = avatar_capabilities
        if pajama is not None:
            self._pajama_provider = pajama
        if motion_names is not None:
            self._motion_names_provider = motion_names
        if world is not None:
            self._world_provider = world
        if conversation_situation is not None:
            self._conversation_situation_provider = conversation_situation
        if activity is not None:
            self._activity_provider = activity
        if weather is not None:
            self._weather_block_provider = weather
        if hobby is not None:
            self._hobby_provider = hobby
        if anniversary is not None:
            self._anniversary_provider = anniversary
        if milestone is not None:
            self._milestone_provider = milestone
        if axes is not None:
            self._axes_provider = axes
        if knowledge_gaps is not None:
            self._knowledge_gaps_provider = knowledge_gaps
        if knowledge_gap_notice is not None:
            self._knowledge_gap_notice_provider = knowledge_gap_notice
        if associative_wander is not None:
            self._associative_wander_provider = associative_wander
        if long_arc_callback is not None:
            self._long_arc_callback_provider = long_arc_callback
        if interest_drift is not None:
            self._interest_drift_provider = interest_drift
        if dormant_interest is not None:
            self._dormant_interest_provider = dormant_interest
        if curiosity_gradient is not None:
            self._curiosity_gradient_provider = curiosity_gradient
        if topic_temperature is not None:
            self._topic_temperature_provider = topic_temperature
        if topic_confidence is not None:
            self._topic_confidence_provider = topic_confidence
        if earned_familiarity is not None:
            self._earned_familiarity_provider = earned_familiarity
        if user_expertise is not None:
            self._user_expertise_provider = user_expertise
        if knowledge_grounding is not None:
            self._knowledge_grounding_provider = knowledge_grounding
        if belief_gaps is not None:
            self._belief_gaps_provider = belief_gaps
        if trusted_beliefs is not None:
            self._trusted_beliefs_provider = trusted_beliefs
        if clarification is not None:
            self._clarification_provider = clarification
        if inside_joke is not None:
            self._inside_joke_provider = inside_joke
        if calibration is not None:
            self._calibration_provider = calibration
        if sensory_anchor is not None:
            self._sensory_anchor_provider = sensory_anchor
        if rupture is not None:
            self._rupture_provider = rupture
        if mood_inertia is not None:
            self._mood_inertia_provider = mood_inertia
        if mood_drift is not None:
            self._mood_drift_provider = mood_drift
        if self_correction is not None:
            self._self_correction_provider = self_correction
        if dropped_topic is not None:
            self._dropped_topic_provider = dropped_topic
        if user_correction is not None:
            self._user_correction_provider = user_correction
        if fact_reversal is not None:
            self._fact_reversal_provider = fact_reversal
        if promise_followthrough is not None:
            self._promise_followthrough_provider = promise_followthrough
        if misattunement is not None:
            self._misattunement_provider = misattunement
        if implicit_need is not None:
            self._implicit_need_provider = implicit_need
        if pursuit_history is not None:
            self._pursuit_history_provider = pursuit_history
        if writing_items is not None:
            self._writing_items_provider = writing_items
        if opinion_injection is not None:
            self._opinion_injection_provider = opinion_injection
        if boundary_clash is not None:
            self._boundary_clash_provider = boundary_clash
        if stance_persistence is not None:
            self._stance_persistence_provider = stance_persistence
        if absence_curiosity is not None:
            self._absence_curiosity_provider = absence_curiosity
        if reconnection is not None:
            self._reconnection_provider = reconnection
        if session_clock is not None:
            self._session_clock_provider = session_clock
        if appreciation is not None:
            self._appreciation_provider = appreciation
        if reciprocal_vulnerability is not None:
            self._reciprocal_vulnerability_provider = reciprocal_vulnerability
        if turning_over is not None:
            self._turning_over_provider = turning_over
        if sleep_state is not None:
            self._sleep_state_provider = sleep_state
        if sleep_return is not None:
            self._sleep_return_provider = sleep_return
        if away_activities is not None:
            self._away_activities_provider = away_activities
        if caught_mid_activity is not None:
            self._caught_mid_activity_provider = caught_mid_activity
        if forward_curiosity is not None:
            self._forward_curiosity_provider = forward_curiosity
        if concept_hypothesis is not None:
            self._concept_hypothesis_provider = concept_hypothesis
        if follow_up is not None:
            self._follow_up_provider = follow_up
        if growth_witness is not None:
            self._growth_witness_provider = growth_witness
        if self_callback is not None:
            self._self_callback_provider = self_callback
        if second_thought is not None:
            self._second_thought_provider = second_thought
        if interest_continuation is not None:
            self._interest_continuation_provider = interest_continuation
        if calendar_anticipation is not None:
            self._calendar_anticipation_provider = calendar_anticipation
        if delivery_provenance is not None:
            self._delivery_provenance_provider = delivery_provenance
        if aspiration_momentum is not None:
            self._aspiration_momentum_provider = aspiration_momentum
        if tension is not None:
            self._tension_provider = tension
        if wellbeing_concern is not None:
            self._wellbeing_concern_provider = wellbeing_concern
        if companion_activity is not None:
            self._companion_activity_provider = companion_activity
        if shared_ritual is not None:
            self._shared_ritual_provider = shared_ritual
        if upcoming_horizon is not None:
            self._upcoming_horizon_provider = upcoming_horizon
        if mood_shell is not None:
            self._mood_shell_provider = mood_shell
        if intimacy_pacing is not None:
            self._intimacy_pacing_provider = intimacy_pacing
        if novelty is not None:
            self._novelty_provider = novelty
        if stagnation is not None:
            self._stagnation_provider = stagnation
        if style_pattern is not None:
            self._style_pattern_provider = style_pattern
        if question_balance is not None:
            self._question_balance_provider = question_balance
        if tease_rhythm is not None:
            self._tease_rhythm_provider = tease_rhythm
        if style_signal is not None:
            self._style_signal_provider = style_signal
        if self_noticing is not None:
            self._self_noticing_provider = self_noticing
        if vulnerability_budget is not None:
            self._vulnerability_budget_provider = vulnerability_budget
        if curiosity_seeds is not None:
            self._curiosity_seeds_provider = curiosity_seeds
        if idle_seeds is not None:
            self._idle_seeds_provider = idle_seeds
        if wants is not None:
            self._wants_provider = wants
        if initiative is not None:
            self._initiative_provider = initiative
        if live_talk_about is not None:
            self._live_talk_about_provider = live_talk_about
        if thread_ownership is not None:
            self._thread_ownership_provider = thread_ownership
        if topic_appetite is not None:
            self._topic_appetite_provider = topic_appetite
        if stance is not None:
            self._stance_provider = stance
        if stance_admission is not None:
            self._stance_admission_provider = stance_admission
        if taste_lean is not None:
            self._taste_lean_provider = taste_lean
        if pursuit_lean is not None:
            self._pursuit_lean_provider = pursuit_lean
        if conduct_notice is not None:
            self._conduct_notice_provider = conduct_notice
        if concept_learning is not None:
            self._concept_learning_provider = concept_learning
        if emotion_episode is not None:
            self._emotion_episode_provider = emotion_episode
        if tease_ledger is not None:
            self._tease_ledger_provider = tease_ledger
        if grounding_line is not None:
            self._grounding_line_provider = grounding_line
        if user_reactions is not None:
            self._user_reactions_provider = user_reactions
        if reaction_answer is not None:
            self._reaction_answer_provider = reaction_answer
        if attachments is not None:
            self._attachments_provider = attachments
        if seen_image is not None:
            self._seen_image_provider = seen_image
        if task_cues is not None:
            self._task_cues_provider = task_cues
        if running_tasks is not None:
            self._running_tasks_provider = running_tasks

        from app.core.conversation.stance import OPTIONAL_OFFER_BLOCKS
        from app.core.session.surfacing_attempt import guard_optional_provider

        for block in OPTIONAL_OFFER_BLOCKS:
            attribute = "_" + block.removesuffix("_block") + "_provider"
            provider = getattr(self, attribute, None)
            if provider is not None:
                setattr(self, attribute, guard_optional_provider(provider, block))

    def set_last_reaction(self, reaction: str | None) -> None:
        if not reaction:
            self._last_reaction = None
            return
        cleaned = str(reaction).strip().lower()
        if cleaned in ("", "neutral"):
            self._last_reaction = None
        else:
            self._last_reaction = cleaned

    def set_grounding_line_mode(self, mode: str) -> None:
        """K16: configure how the unified grounding line interacts with
        the granular ambient blocks.

        Accepts ``"off"`` / ``"replace"`` / ``"split"`` (case-
        insensitive); anything else clamps to ``"off"`` so a typo
        upstream never wedges the prompt. See
        :attr:`AgentSettings.grounding_line_mode` for the full mode
        table and suppression matrix. Idempotent — call again on
        settings reload to flip modes live.
        """
        cleaned = str(mode or "").strip().lower()
        if cleaned not in ("off", "replace", "split"):
            cleaned = "off"
        self._grounding_line_mode = cleaned

    def reload_persona(self) -> None:
        """Force re-read on next ``build()`` call."""
        self._persona_cache = None
        self._handling_notes_cache = None
        self._persona_split_cache = None

    @property
    def last_slice_cache_event(self) -> str:
        """``"hit"`` / ``"miss"`` / ``"skip"`` from the most recent build.

        ``skip`` means no static-slice cache was consulted (e.g., aggressive
        rebuild after compaction). The value is set as a side effect of
        :meth:`assemble_with_budget`; callers should read it immediately
        after the call.
        """
        return self._last_slice_cache_event

    def reset_slice_cache(self, session_key: str | None = None) -> None:
        """Drop the listening-window slice cache for ``session_key``.

        Called by :class:`SessionController` whenever long-lived state
        the slices depend on changes (e.g., persona reload, session
        switch, model change). Pass ``None`` to clear all sessions.
        """
        if session_key is None:
            self._slice_cache.clear()
        else:
            self._slice_cache.pop(session_key, None)

    def prebuild_static_slices(
        self, session_key: str, *, aggressive: bool = False,
    ) -> _StaticSlices:
        """Build everything the prompt needs except the user message and RAG.

        Safe to call from any thread. Result is stashed in a per-session
        cache; :meth:`assemble_with_budget` will reuse it if the cache key
        still matches at commit. Cheap (5-20 ms total: persona
        disk read, two SQLite queries, ~8 inner-life provider callbacks)
        and idempotent — calling it more than once during the same phrase
        just refreshes the cache.
        """
        slices = self._build_static_slices(session_key, aggressive=aggressive)
        self._slice_cache[session_key] = slices
        return slices

    @staticmethod
    def _safe_trace(
        provider: Callable[[], dict] | None, default: dict, audit: ProviderTimings | None = None,
    ) -> dict:
        """Run an L26 trace provider, swallowing failures.

        Returns a fresh copy of the provider's dict (so a later block
        render mutating its controller slot can't retro-edit a cached
        slice), or ``default`` when the provider is unwired / raised /
        returned nothing.
        """
        if provider is None:
            return dict(default)
        try:
            value = provider()
        except Exception as exc:
            if audit is not None:
                audit.failed("coactivation_trace", exc)
            else:
                log.debug("concept trace provider raised", exc_info=True)
            return dict(default)
        return dict(value) if isinstance(value, dict) else dict(default)

    def _build_static_slices(
        self, session_key: str, *, aggressive: bool, audit: ProviderTimings | None = None,
    ) -> _StaticSlices:
        return self._build_static_slices_with_history(
            session_key,
            aggressive=aggressive,
            history_msgs=None,
            summary=None,
            already_summarized=None,
            audit=audit,
        )

    def _build_static_slices_with_history(
        self,
        session_key: str,
        *,
        aggressive: bool,
        history_msgs: list[MessageRow] | None,
        summary: SummaryRow | None,
        already_summarized: int | None,
        audit: ProviderTimings | None = None,
    ) -> _StaticSlices:
        """Static slice builder with optional pre-fetched history/summary.

        ``assemble_with_budget``'s cache-miss path already paid for the
        SQLite reads to compute the live cache key; it passes them in
        here so we don't double-read. Pass ``None`` for any value to
        fetch fresh.
        """
        persona = self._load_persona()
        if summary is None and already_summarized is None:
            summary = self._db.get_latest_summary(session_key)
            already_summarized = (
                int(summary.messages_summarized)
                if (summary and summary.summary.strip())
                else 0
            )
        elif already_summarized is None:
            already_summarized = (
                int(summary.messages_summarized)
                if (summary and summary.summary.strip())
                else 0
            )
        recent_window = (
            self._recent_window if not aggressive else max(2, self._recent_window // 2)
        )
        if history_msgs is None:
            history_msgs = self._db.get_messages(session_key, limit=recent_window)
            if already_summarized > 0:
                history_msgs = [
                    row for row in history_msgs
                    if getattr(row, "id", 0) and int(row.id) > already_summarized
                ]
        thread_note = self._thread_note_block(session_key)
        ambient = self._ambient_block()
        mood_hint = self._mood_carryover_hint()
        def read(provider, name):
            return _safe_provider(provider, timing_sink=audit, timing_name=name)

        circadian_block = read(self._circadian_provider, "circadian")
        affect_block = read(self._affect_provider, "affect")
        profile_block = read(self._profile_provider, "profile")
        user_state_block = read(self._user_state_provider, "user_state")
        relationship_block = read(self._relationship_provider, "relationship")
        arc_block = read(self._arc_provider, "arc")
        agenda_block = "" if aggressive else read(self._agenda_provider, "agenda")
        goals_block = "" if aggressive else read(self._goals_provider, "goals")
        # interest_map + concept now flow through the T3 relevant_context
        # region (built per turn in ``assemble_with_budget``), so they are no
        # longer cached here. Only the L4 co-activation block stays.
        if aggressive:
            coactivation_block = ""
            coactivation_trace = {
                "mode": None, "quiet": None, "reason": "aggressive",
            }
        else:
            # L26: the text render stamps its structured trace onto the
            # owning controller as a side effect; the paired trace provider
            # (wired alongside the text one) reads that slot back. Call the
            # trace provider immediately after the matching text provider so
            # the dict is consistent with the text we just built, then
            # snapshot it onto the slices so it rides the cache.
            coactivation_block = read(self._coactivation_provider, "coactivation")
            coactivation_trace = self._safe_trace(
                self._coactivation_trace_provider,
                {"mode": None, "quiet": None, "reason": "unknown"}, audit,
            )
        cache_key = self._compute_static_cache_key(
            session_key, history_msgs, recent_window, aggressive,
        )
        return _StaticSlices(
            cache_key=cache_key,
            persona=persona,
            summary_row=summary,
            already_summarized=already_summarized,
            thread_note=thread_note,
            history_msgs=history_msgs,
            ambient=ambient,
            mood_hint=mood_hint,
            affect_block=affect_block,
            circadian_block=circadian_block,
            profile_block=profile_block,
            user_state_block=user_state_block,
            relationship_block=relationship_block,
            arc_block=arc_block,
            agenda_block=agenda_block,
            goals_block=goals_block,
            coactivation_block=coactivation_block,
            coactivation_trace=coactivation_trace,
            built_at=time.monotonic(),
        )

    def _fast_slice_signature(
        self,
        session_key: str,
        recent_window: int,
        aggressive: bool,
    ) -> tuple:
        """P3: cheap slice-cache invalidator.

        Combines the DB head signature (``MAX(id)`` / ``COUNT(*)`` /
        latest-summary watermark — two scalar queries) with the same
        persona mtime, last-reaction, window and aggressive
        inputs the full ``_compute_static_cache_key`` uses. A conservative
        superset: when this tuple is unchanged the full key is guaranteed
        unchanged too, so the hit path can skip ``get_messages`` +
        ``get_latest_summary``.
        """
        head = self._db.get_history_head(session_key)
        persona_mtime = self._persona_mtimes()
        return (
            session_key,
            head[0],
            head[1],
            head[2],
            persona_mtime,
            self._last_reaction or "",
            recent_window,
            bool(aggressive),
        )

    def _compute_static_cache_key(
        self,
        session_key: str,
        history_msgs: list[MessageRow],
        recent_window: int,
        aggressive: bool,
    ) -> tuple:
        persona_mtime = self._persona_mtimes()
        history_max_id = 0
        if history_msgs:
            history_max_id = max(int(getattr(m, "id", 0) or 0) for m in history_msgs)
        return (
            session_key,
            history_max_id,
            len(history_msgs),
            persona_mtime,
            self._last_reaction or "",
            recent_window,
            bool(aggressive),
        )

    def _mood_carryover_hint(self) -> str:
        """Mention Aiko's most recent emotional reaction so she keeps a
        through-line across turns. Skip when neutral / unset.
        """
        reaction = self._last_reaction
        if not reaction:
            return ""
        return (
            f"Your last reaction was '{reaction}'. Carry that mood naturally "
            f"into this turn unless the new context obviously calls for a "
            f"different one."
        )

    def _thread_note_block(self, session_key: str) -> str:
        """K21 fresh-eyes note: Aiko's recently-refreshed read of where
        this thread stands now. Complements (does not replace) the
        rolling summary; rendered as its own small T2 block. Empty until
        the :class:`ThreadResummaryWorker` has drafted one for the
        session.
        """
        try:
            row = self._db.get_thread_note(session_key)
        except Exception:
            return ""
        if row is None:
            return ""
        note = (row.note or "").strip()
        if not note:
            return ""
        return "Where this conversation stands now:\n" + note

    def _continuity_block(
        self,
        session_key: str,
        *,
        history_len: int,
        already_summarized: int,
    ) -> str:
        """Bridge the seam when this conversation has only just started.

        See :mod:`app.core.session.session_continuity` for why the seam
        needs bridging at all. This half is the gate and the reads.

        **"Is this a seam?" costs no query.** ``already_summarized > 0``
        means the SummaryWorker has already compacted this session, so it
        is long and self-sustaining; otherwise every message it has is in
        ``history_msgs``, and its length is the message count. So the
        common case — an established conversation — is decided from
        values the caller already computed, and the two extra reads only
        happen during the handful of turns that open a session.
        """
        if self._continuity_max_messages <= 0:
            return ""
        if already_summarized > 0:
            return ""
        if history_len >= self._continuity_max_messages:
            return ""
        try:
            previous = self._db.latest_other_session(session_key, user_id=self._continuity_owner)
            if previous is None:
                return ""
            prev_session_id, last_iso = previous
            note = ""
            row = self._db.get_thread_note(prev_session_id)
            if row is not None:
                note = row.note or ""
            return render_continuity_block(
                last_message_iso=last_iso,
                note=note,
                now=timephrase.now(),
                user_name=self._resolve_user_display_name(),
            )
        except Exception:
            log.debug("continuity block failed", exc_info=True)
            return ""

    @staticmethod
    def _ambient_block() -> str:
        """Light "what time is it" hint so Aiko can naturally pick up on the
        time of day without us having to tell her every turn. Phrased as a
        cue, not a directive -- the persona is responsible for tone.
        """
        try:
            now = timephrase.now()
        except Exception:
            return ""
        hour = now.hour
        if hour < 5:
            pod = "late night"
        elif hour < 9:
            pod = "early morning"
        elif hour < 12:
            pod = "morning"
        elif hour < 14:
            pod = "midday"
        elif hour < 18:
            pod = "afternoon"
        elif hour < 22:
            pod = "evening"
        else:
            pod = "late night"
        # Use platform-safe format strings (Windows %-d / Unix %-d differ).
        # K-time6: include the year + a compact ISO date so the anchor is
        # unambiguous for the residual cases where the model still does its
        # own arithmetic (cross-year spans, "how long ago was X").
        date_part = now.strftime("%A, %B %d, %Y").replace(" 0", " ")
        time_part = now.strftime("%I:%M %p").lstrip("0")
        iso_date = now.strftime("%Y-%m-%d")
        return (
            f"Right now it's {date_part}, {pod} ({time_part}) [{iso_date}]. "
            f"Use this naturally if it's relevant; don't announce the time "
            f"unprompted."
        )

    def build_eval_messages(
        self,
        user_text: str,
        *,
        full_context: bool,
        session_key: str = "persona_regression",
        context_window: int = 8192,
        response_budget: int = 512,
    ) -> list[dict[str, Any]]:
        """K10: build the message list for one persona-regression golden turn.

        ``full_context=False`` (minimal scope): persona sheet + the
        always-on speech + touch grammar addenda + the golden user line.
        Deterministic-ish; isolates persona-sheet drift from the rest of
        the prompt.

        ``full_context=True`` (full scope): the live assembled system
        prompt (persona + inner-life blocks + RAG retrieved for the
        golden line), with history discarded and the golden line appended
        as the user turn. Catches memory contamination + prompt rot.
        Note: this drives the real RAG path and perturbs ``_slice_cache``
        / ``RagRetriever.last_surfaced_memory_ids``, so callers must run
        it only while the session is idle.
        """
        if full_context:
            messages, _telemetry = self.assemble_with_budget(
                session_key,
                user_text,
                context_window=context_window,
                response_budget=response_budget,
                preview=True,
            )
            system_parts = [
                m
                for m in messages
                if isinstance(m, dict) and m.get("role") == "system"
            ]
            return [*system_parts, {"role": "user", "content": user_text}]

        persona = self._load_persona()
        grammar = build_speech_grammar_addendum(self._resolve_user_display_name())
        system_text = "\n\n".join(
            part for part in (persona, grammar, _TOUCH_GRAMMAR_ADDENDUM) if part
        )
        return [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ]

    def _load_persona(self) -> str:
        """The always-on persona: everything except the hoisted notes."""
        core, _sections = self._persona_split()
        return self._render_persona_text(core)

    def task_speaking_persona(self) -> str:
        """Effective editable persona for bounded local reporting consumers."""
        return self._load_persona()

    def persona_handling_notes(self, block: str) -> str:
        """The handling note for one prompt block, or ``""``.

        Called by the assembler for each hoisted block that actually
        rendered this turn. Empty when the block has no hoisted section,
        when the user renamed or deleted that section, or when the persona
        is unreadable -- in every case the T0 stanza still states the
        general contract, so a cue is never left with no guidance at all.
        """
        _core, sections = self._persona_split()
        return self._render_persona_text(sections.get(str(block), ""))

    def _persona_mtimes(self) -> tuple[float, float]:
        """``(persona, handling-notes)`` mtimes, ``0.0`` for a missing file.

        Both feed the static prompt cache key. The notes file only ever
        contributes to T6, with one exception that makes it matter here:
        emptying it takes the last section away, and the T0 stanza that
        introduces cues goes with it.
        """
        try:
            persona = self._persona_path.stat().st_mtime
        except OSError:
            persona = 0.0
        try:
            path = conditional_handling_path_for(self._persona_path)
            handling = path.stat().st_mtime
        except OSError:
            handling = 0.0
        return persona, handling

    def _read_handling_notes(self, mtime: float) -> str:
        """Raw text of the companion handling-notes file, ``""`` if absent.

        Absent is a normal state, not a fault: an install whose persona
        still carries the sections inline never needs this file, and the
        caller falls back to the T0 stanza when a section is missing from
        both.
        """
        if not mtime:
            return ""
        cached = getattr(self, "_handling_notes_cache", None)
        if cached is not None and cached[0] == mtime:
            return cached[1]
        path = conditional_handling_path_for(self._persona_path)
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            log.warning("handling notes file %s unreadable: %s", path, exc)
            raw = ""
        self._handling_notes_cache = (mtime, raw)
        return raw

    @staticmethod
    def _handling_headers() -> dict[str, tuple[str, ...]]:
        """Block name -> the persona headers hoisted for it, in prompt order.

        Two sources because the pairing belongs in two different places. A
        pool cue's header sits on its ``CuePolicy``, next to the matching
        and retry rules that govern the same cue; a block that is merely
        rare, with no subject to track consumption against, has no policy
        to live on and is listed in ``HANDLING_SECTIONS`` instead.

        Ordered by the tier ladder so the gathered notes come out in the
        same order as the blocks they explain -- on the rare turn two fire,
        reading them paired is the difference between guidance and a
        jumble. The import is deferred because the ladder lives in the
        assembler, which imports this mixin.
        """
        from app.core.session.prompt_assembler import _BLOCK_TIER_OF

        merged: dict[str, tuple[str, ...]] = {
            block: tuple(headers)
            for block, headers in HANDLING_SECTIONS.items()
        }
        for policy in CUE_POLICIES.values():
            if not policy.handling_section or not policy.block:
                continue
            merged[policy.block] = (
                merged.get(policy.block, ()) + (policy.handling_section,)
            )
        ladder = list(_BLOCK_TIER_OF)
        return {
            block: merged[block]
            for block in sorted(
                merged,
                key=lambda name: (
                    ladder.index(name) if name in ladder else len(ladder),
                    name,
                ),
            )
        }

    def _persona_split(self) -> tuple[str, dict[str, str]]:
        """Split the persona into core text plus per-block handling notes.

        The notes normally live in their own ``conditional_handling.txt``
        beside the persona, because they are the one part of Aiko's
        character text that isn't always-on -- each rides into T6 with its
        block. They are still honoured inline in the persona itself, and an
        inline copy *wins*: a user who edited a section in place before the
        files were split keeps their wording instead of silently reverting
        to the shipped default.

        Cached against ``(both mtimes, speech_texture_enabled)`` rather than
        the rendered output: the split runs on the *raw* text, before
        ``{user_name}`` is substituted, because that is how the headers are
        written in the files (several contain the placeholder).
        """
        path = self._persona_path
        mtime, handling_mtime = self._persona_mtimes()
        if not mtime:
            return "", {}
        if self._persona_cache is not None and self._persona_cache[0] == mtime:
            raw = self._persona_cache[1]
        else:
            try:
                raw = path.read_text(encoding="utf-8").strip()
            except OSError as exc:
                log.warning("persona file %s unreadable: %s", path, exc)
                raw = ""
            self._persona_cache = (mtime, raw)
        if not raw:
            return "", {}
        # K49: gate applied after the mtime cache so flipping the setting at
        # runtime takes effect without a persona reload, and the cache keeps
        # holding what the file actually says.
        texture = bool(getattr(self, "_speech_texture_enabled", True))
        key = (mtime, handling_mtime, texture)
        cached = getattr(self, "_persona_split_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1], cached[2]
        if not texture:
            raw = strip_persona_section(raw, SPEECH_TEXTURE_SECTION_HEADER)
        core = raw
        handling_raw = self._read_handling_notes(handling_mtime)
        registry = self._handling_headers()
        shadowed: list[str] = []
        # Resolve each header once, then hand the text to every block that
        # claims it. Cutting per block instead would break the sharing on
        # the inline path only: the first block's ``split_persona_section``
        # takes the section out of ``core``, so the second would find
        # nothing there and quietly fall back to the shipped file -- two
        # blocks in one family reading different wording, or none at all if
        # the user had also deleted it from the file.
        by_header: dict[str, str] = {}
        for header in dict.fromkeys(
            header for headers in registry.values() for header in headers
        ):
            core, extracted = split_persona_section(core, header)
            _rest, from_file = split_persona_section(handling_raw, header)
            if extracted and from_file:
                shadowed.append(header)
            text = extracted or from_file
            if text:
                by_header[header] = text
        sections: dict[str, str] = {}
        for block, headers in registry.items():
            # A block may claim several headers -- one renderer covering
            # several situations. They are joined in declaration order so
            # the note reads as one passage rather than a pile.
            found = [by_header[h] for h in headers if h in by_header]
            if found:
                sections[block] = "\n\n".join(found)
        if shadowed:
            # The upgrade shape: a data volume predating the file split has
            # the sections inline *and* gets the new file seeded next to it.
            # Preferring the inline copy is right -- it may be hand-edited --
            # but silence would leave someone editing the new file and seeing
            # no effect, which is the exact trap the split was meant to close.
            log.info(
                "persona defines %d handling section(s) inline (%s); "
                "the copies in %s are ignored. Delete them from the persona "
                "to switch over.",
                len(shadowed),
                ", ".join(sorted(shadowed)),
                conditional_handling_path_for(path).name,
            )
        if sections:
            core = f"{core}\n\n{HANDLING_PREAMBLE}"
        self._persona_split_cache = (key, core, sections)
        return core, sections

    def _essential_handling(
        self, local_vars: dict[str, Any], sections: dict[str, str] | None = None,
    ) -> dict[str, str]:
        from app.core.session.surfacing_attempt import current_attempt

        notes = dict(_PROTECTED_HANDLING)
        notes.update({
            policy.block: policy.essential_handling
            for policy in CUE_POLICIES.values() if policy.essential_handling
        })
        attempt = current_attempt.get()
        # Idle activity thoughts share the research slot. Only a staged excerpt
        # in that slot calls for search provenance.
        research = CUE_POLICIES["research_result"]
        idle_text = local_vars.get(research.block, "")
        if not (idle_text and attempt and any(
            claim.cue_type == research.name and research.block in claim.blocks
            and claim.text in idle_text for claim in attempt.claims.values()
        )):
            notes.pop(research.block)
        if attempt is not None:
            for claim in attempt.claims.values():
                policy = CUE_POLICIES.get(claim.cue_type)
                if policy is None or not policy.handling_section:
                    continue
                for block in claim.blocks - {policy.block}:
                    rendered = local_vars.get(block, "")
                    if rendered and claim.text in rendered:
                        if sections is None:
                            _, sections = self._persona_split()
                        note = self._render_persona_text(sections.get(policy.block, ""))
                        if note:
                            notes[block] = note
        return {name: text for name, text in notes.items() if local_vars.get(name)}

    def _handling_bundle_omissions(self, local_vars: dict[str, Any]) -> set[str]:
        from app.core.session.surfacing_attempt import current_attempt

        budget = int(getattr(self, "_handling_notes_budget_chars", 5000))
        if budget <= 0:
            return set()
        essential = self._essential_handling(local_vars)
        reserved = {text for name, text in essential.items() if name in _PROTECTED_HANDLING}
        used = len("\n\n".join(reserved))
        omitted = set()
        for name, text in essential.items():
            if text in reserved:
                continue
            cost = len(text) + (2 if reserved else 0)
            if used + cost > budget:
                omitted.add(name)
                attempt = current_attempt.get()
                if attempt is not None:
                    attempt.declines[name] = "handling_budget"
            else:
                reserved.add(text)
                used += cost
        return omitted

    def _render_handling_notes(
        self, local_vars: dict[str, Any], *, note_chars: dict[str, int] | None = None,
    ) -> str:
        """Gather the handling notes for the blocks that rendered this turn.

        Blocks are read off the assembler's own locals by the names the
        tier ladder registers, the same resolution ``block_char_table``
        uses. A hand-written dict of block-name to block-text was fine at
        seven entries and would be a second place to forget at thirty --
        and forgetting is silent, since a missing entry just means the note
        never ships.

        One section rather than a note appended to each block, for two
        reasons. The blocks are interleaved with a dozen unrelated surfaces
        in T6, so per-block notes would scatter guidance through the middle
        of the cluster; and on the rare turn two fire, the model reads
        their instructions together, which is where "never stack two of
        them" from the T0 stanza has to be legible.

        Notes are deduplicated because a passage may cover a family of
        blocks -- the three repair detectors share one, since the failure
        mode they warn about is the same one. Two of a family firing on the
        same turn is the *likely* case rather than the exotic one, and
        printing the paragraph twice would read as emphasis.
        """
        owner_by_note: dict[str, str] = {}
        _, sections = self._persona_split()
        for block, raw_note in sections.items():
            rendered = next(
                (
                    local_vars[candidate]
                    for candidate in (block, f"{block}_block", f"{block}_text")
                    if candidate in local_vars
                ),
                None,
            )
            if not isinstance(rendered, str) or not rendered:
                continue
            note = self._render_persona_text(raw_note)
            if note:
                owner_by_note.setdefault(note, block)
        parts = list(owner_by_note)
        required = self._essential_handling(local_vars, sections)
        essential = list(dict.fromkeys(required.values()))
        if essential:
            parts = [note for note in parts if note not in essential]
            budget = int(getattr(self, "_handling_notes_budget_chars", 5000))
            if budget > 0:
                total = sum(len(note) + 2 for note in (*essential, *parts)) - 2
                while parts and total > budget:
                    widest = max(parts, key=len)
                    parts.remove(widest)
                    total -= len(widest) + 2
            parts = [*essential, *parts]
        else:
            parts = self._fit_handling_notes(parts)
        if not parts:
            return ""
        if note_chars is not None:
            for block, note in required.items():
                owner_by_note.setdefault(note, block)
            for note in parts:
                owner = owner_by_note[note]
                note_chars[owner] = note_chars.get(owner, 0) + len(note)
        # The lead-in does real work: these sections keep their persona
        # headers, and one of them ("Quiet curiosity:") is also the header
        # of its own cue block a few sections up. Without it the pair
        # reads as the same list twice.
        return "How to handle the cues above:\n\n" + "\n\n".join(parts)

    def _fit_handling_notes(self, parts: list[str]) -> list[str]:
        """Drop the largest notes until the hoist fits its budget.

        The hoist had no ceiling: it emits a note for every block that
        rendered this turn, and the number that render is not something
        any one provider controls. That was survivable while the premise
        held -- each section is for a minority of turns -- and it stopped
        holding quietly. Measured over 942 turns, 940 of them hoisted
        something.

        Largest-first is the drop order because it keeps the most cues
        explained per character. Dropping smallest-first would shed
        several specific warnings to keep one long passage of general
        prose, which is backwards: a cue in the prompt with no handling
        note is the exact failure the hoist exists to prevent, so the
        thing to minimise is how many cues end up in that state.

        Render order is unchanged. Selection reorders, then restores the
        tier ladder, because notes are meant to be read paired with the
        blocks they explain.
        """
        budget = int(getattr(self, "_handling_notes_budget_chars", 5000))
        if budget <= 0:
            return parts
        # ``\n\n`` between notes, so the joined length is what to measure.
        total = sum(len(p) for p in parts) + 2 * max(0, len(parts) - 1)
        if total <= budget:
            return parts
        keep = list(parts)
        # Never drop the last one: a hoist that renders its lead-in with
        # nothing under it is worse than an over-budget one.
        while len(keep) > 1:
            widest = max(keep, key=len)
            keep.remove(widest)
            total -= len(widest) + 2
            if total <= budget:
                break
        log.debug(
            "handling notes over budget: %d notes -> %d (budget %d chars)",
            len(parts), len(keep), budget,
        )
        return [p for p in parts if p in keep]

    def _render_persona_text(self, text: str) -> str:
        # Phase 4d: render the {user_name} placeholder per-call so a rename
        # via onboarding takes effect without invalidating the mtime cache.
        # If the persona file has stray ``{`` braces (e.g. literal JSON) the
        # ``.format()`` call would raise -- fall back to the raw text.
        if not text:
            return ""
        try:
            return text.format(user_name=self._resolve_user_display_name())
        except Exception:
            log.debug(
                "persona templating failed; falling back to raw text",
                exc_info=True,
            )
            return text

    @staticmethod
    def _format_age(created_at_iso: str, now: datetime) -> str:
        """Render the wall-clock age of a chat-history message.

        K-time1 helper. Returns short relative-age phrases meant to be
        wrapped in brackets and prepended to history-message content:

        - < 60s          -> ``just now``
        - 1-59 min       -> ``N min ago``
        - same calendar day -> ``today HH:MM``
        - previous day   -> ``yesterday HH:MM``
        - 2-6 days old   -> ``DayName HH:MM`` (e.g. ``Wednesday 18:45``)
        - older          -> ``Mon DD HH:MM`` (e.g. ``May 28 18:45``)

        Returns ``""`` if ``created_at_iso`` can't be parsed (defensive
        — caller should treat the empty string as "skip the prefix").
        ``now`` must be a timezone-aware datetime.

        K-time5: the banding logic now lives in
        :func:`app.core.infra.timephrase.age_prefix` (single canonical
        implementation). This stays a thin static method so existing
        callers + ``test_prompt_assembler`` keep working.
        """
        return _timephrase.age_prefix(created_at_iso, now)

    @staticmethod
    def _fit_history(
        history: list[MessageRow],
        budget_tokens: int,
        *,
        prefix_enabled: bool = False,
        now: datetime | None = None,
    ) -> tuple[list[dict[str, Any]], int, int, int]:
        """Greedy newest-first packer.

        Returns ``(messages, history_tokens, kept_count, dropped_count)``.
        ``dropped_count`` counts messages that were available in ``history``
        but didn't fit within ``budget_tokens``.

        When ``prefix_enabled`` is True (K-time1), every kept message's
        content is prefixed with ``[<relative age>] `` so the LLM has a
        per-message wall-clock anchor. The prefix is included in the
        token-cost accounting so the budget stays honest.
        """
        remaining = max(128, int(budget_tokens))
        kept: list[dict[str, Any]] = []
        running = 0
        dropped = 0
        anchor = now if now is not None else timephrase.utcnow()
        for row in reversed(history):
            content = (row.content or "").strip()
            if not content:
                continue
            if prefix_enabled:
                age = PromptAssemblerHelpersMixin._format_age(row.created_at, anchor)
                if age:
                    content = f"[{age}] {content}"
            cost = estimate_tokens(content) + _MESSAGE_OVERHEAD
            if running + cost > remaining:
                dropped += 1
                continue
            role = "assistant" if row.role == "assistant" else "user"
            kept.append({"role": role, "content": content})
            running += cost
        kept.reverse()
        return kept, running, len(kept), dropped

    @staticmethod
    def _estimate(messages: list[dict[str, Any]]) -> int:
        # Reuse the LangChain-shaped estimator on duck-typed dicts.
        class _Shim:
            def __init__(self, content: str) -> None:
                self.content = content

        return estimate_messages_tokens([_Shim(m.get("content", "")) for m in messages])

