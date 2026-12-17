"""Build the message list sent to Ollama on every turn.

Inputs (all optional):
  - persona file (data/persona/aiko_companion.txt)
  - long-term memory block from :class:`MemoryRetriever` (cross-session)
  - latest summary row (covers everything before the recent window)
  - last N messages from chat_database.messages
  - the new user input

Output: ``list[dict]`` ready for ``OllamaClient.chat_stream`` plus a typed
:class:`PromptTelemetry` describing how the budget was spent. The new
:meth:`PromptAssembler.assemble_with_budget` is the canonical entry point;
``build()`` is kept as a thin alias that returns only the messages for callers
that don't need telemetry.
"""
from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from pathlib import Path
from typing import Any, TYPE_CHECKING

from app.core.conversation import cue_register
from app.core.conversation.conversation_situation import (
    OTHER_COMPARISON_HEADER, PENDING_COMPARISON_HEADER, RETURNED_COMPARISON_HEADER,
)
from app.core.conversation.check_choice import CHECK_CHOICE, check_options, repeat_trial
from app.core.conversation.diagnostic_capture import proposed_test
from app.core.conversation.feasibility import check_feasibility
from app.core.conversation.word_finding import word_finding
from app.core.conversation.noticing_walk import noticing_walk
from app.core.conversation.walkthrough import question as walkthrough_question
from app.core.conversation.consideration import CHOICE_GUIDANCE, LIMIT_GUIDANCE, check_consideration
from app.core.conversation.shared_retrospective import check_retrospective
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.earned_familiarity import SIMPLE_GREETING, simple_greeting
from app.core.conversation.nickname_recall import nickname_answer, nickname_question, nickname_style
from app.core.conversation.taste_development import TASTE_PICK_GUIDANCE, check_taste
from app.core.conversation.routine_continuity import (
    RITUAL_VIEW_GUIDANCE, SHORTCUT_VIEW, check_routine, check_shortcut,
)
from app.core.conversation.shared_future import check_shared_future
from app.core.conversation.namesake import check_name
from app.core.conversation.activity_role import (
    SOLVING_ALOUD, check_activity_role, puzzle_opening, teaching_guidance,
)
from app.core.conversation.decision_hindsight import check_hindsight
from app.core.conversation.shared_creation import JOINT_LINES, check_shared_creation, period_scene
from app.core.conversation.story_version import VERSION_GUIDE
from app.core.conversation.improv import improv_guidance
from app.core.conversation.temporary_comparison import comparison_answer
from app.core.conversation.personal_milestone import (
    MILESTONE, PREPARATION, check_milestone, check_preparation, occasion_guidance,
)
from app.core.conversation import independent_association, personal_association
from app.core.conversation.shared_item import ITEM_ENCOUNTER, ITEM_OWNERSHIP
from app.core.conversation.temporary_comparison import comparison_ownership
from app.core.conversation import curiosity_premise, social_response
from app.core.conversation.curiosity_connection import CLUE_GUIDANCE, invited_clue
from app.core.conversation.eye_for_detail import check_eye_for_detail
from app.core.conversation.project_purpose import check_project_purpose
from app.core.conversation.shared_influence import (
    IMAGINED_TRIAL_GUIDANCE, OUTCOME_GUIDANCE, check_influence,
)
from app.core.world.writing_practice import practice_answer
from app.core.conversation.contingency import check_contingency
from app.core.conversation.narrative_reasoning import check_timeline
from app.core.conversation.meaning_disagreement import check_meanings
from app.core.conversation.plan_recipients import check_recipients
from app.core.conversation.missing_clue import check_missing_clue
from app.core.conversation.group_options import check_group_options
from app.core.conversation.outlook_recall import outlook_question, earlier_outlook
from app.core.conversation.story_stakes import check_stakes, mixed_outlook_guidance
from app.core.conversation.observation_checks import observation_guidance
from app.core.conversation.outcome_comparison import check_outcomes
from app.core.conversation.choice_evidence import check_count_choice
from app.core.conversation.price_comparison import check_price_choice
from app.core.conversation.clock_reading import check_clock
from app.core.conversation.shared_game import shared_game
from app.core.conversation.action_status import GardenReceipt, garden_status
from app.core.conversation.handoff_status import handoff_status
from app.core.conversation.story_reply import STORY_HEADER, story_contract, story_question
from app.core.conversation.pursuit_reply import pursuit_reply
from app.core.conversation import music_choice, painting_choice, work_choice
from app.core.conversation import passage_answer
from app.core.conversation.reference_answer import ReadingAnswer, reference_answer
from app.core.conversation.lookup_request import (
    LOOKUP_GUIDANCE, asks_for_report_only, saved_lookup_passages,
)
from app.core.conversation.clarification_reply import (
    ANSWER_ONLY_GUIDANCE, CLARIFICATION_GUIDANCE, COPY_ANSWER_GUIDANCE, CURRENT_REPLY_GUIDANCE,
    ARGUMENT_GUIDANCE, IMPRESSION_GUIDANCE, REFERENCE_FOLLOWUP, REFERENCE_QUESTION,
    answer_only_requested, answered_copy_question, argument_guidance, choice_guidance,
    weighing_context, without_agreement_demand,
    is_clarification_question,
    ordinary_reply_guidance, revised_choice,
)
from app.core.conversation.stance import POOLED_CHOICE_BLOCKS
from app.core.conversation.implicit_need import (
    ONE_STEP, STILL_LISTENING, STOP_PLANNING, listening_followup,
)
from app.core.conversation.personal_expectations import personal_reading
from app.core.conversation.opinion_read import OPINION_CONTRACTS, without_standalone_vote
from app.core.conversation.social_understanding import PLAY_SHIFT, possible_play_shift
from app.core.conversation.independent_view import independent_view
from app.core.conversation.association_view import ASSOCIATION, SEPARATE_FEELING, immediate_view
from app.core.conversation.print_status import print_status
from app.core.conversation.question_balance import (
    ORIGIN_GUIDANCE, forward_guidance,
)
from app.core.conversation.reference_reply import REFERENCE_GAP, EditionOffer
from app.core.memory.detail_repair import offered_question, tentative_reply_guidance
from app.core.conversation.media_thread import (
    album_reply_guidance, album_reply_sources, bookmark_reply_guidance, check_media_completion,
)
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory import credit_comparison
from app.core.memory.public_knowledge import without_rendered_claims
from app.core.session.prompt_prefix_telemetry import (
    PrefixDivergence,
    PrefixSnapshot,
    diagnose_divergence,
    message_digest,
)
from app.llm.chat_client import CACHE_BREAKPOINT_KEY
from app.llm.token_utils import estimate_tokens, estimate_tokens_for_chars

if TYPE_CHECKING:
    from app.core.memory.memory_retriever import MemoryRetriever
    from app.core.rag.rag_retriever import RagRetriever

from app.core.persona.avatar_actions import chat_actions
from app.core.session.prompt_support import (
    DEFAULT_PERSONA_PATH,
    _SAFETY_TOKENS,
    _MESSAGE_OVERHEAD,
    build_speech_grammar_addendum,
    build_learned_style_addendum,
    _TOUCH_GRAMMAR_ADDENDUM,
    _build_overlay_grammar_addendum,
    _build_outfit_grammar_addendum,
    _build_motion_grammar_addendum,
    _safe_provider,
    _timed_phase,
    PromptTelemetry,
    ProviderTimings,
    _StaticSlices,
)
from app.core.session.prompt_assembler_helpers_mixin import (
    PromptAssemblerHelpersMixin,
)
from app.core.session.surfacing_attempt import current_attempt, trace_assembly
from app.core.session.prompt_region import lookup_region

log = logging.getLogger("app.prompt_assembler")


# ── Prompt-cache prefix-stability ladder ─────────────────────────────
#
# OpenAI (and any vendor that ships compatible prompt caching) hashes
# the request's token stream and returns "longest prefix that matches a
# previous request in the last 5-10 min". Cache matching ends at the
# FIRST differing token. To keep the cache hit-rate high we lay
# ``system_parts`` out from most-stable (T0) to most-volatile (T6),
# strictly. WITHIN each tier the relative order is preserved so the
# existing behavioural cluster comments stay correct (e.g. "K28
# turning_over lands right after K14 absence_curiosity" still holds —
# both blocks are T6, the comment governs in-tier order).
#
# Contract: when adding a new prompt block, pick the tier that matches
# its volatility and append it to that list. Never inline a per-turn
# block above a stable one; that single byte change invalidates every
# token after it (including history messages and the user message),
# costing ~10x on the input side. See ``docs/prompt-caching.md``.
#
# This constant is purely documentation/audit — the actual ordering is
# enforced by the explicit ``if block: system_parts.append(block)``
# cascade in :meth:`PromptAssembler.assemble_with_budget`. Tests in
# ``tests/test_prompt_assembler.py::PromptCachePrefixOrderingTests``
# lock the cross-tier invariants in place.
_PROMPT_BLOCK_TIERS: dict[str, tuple[str, ...]] = {
    # T0 — stable across sessions. Persona file edit / config flip is
    # the only thing that should ever invalidate this.
    #
    # The run from ``persona`` through ``clarification_guidance`` is also
    # the explicit GPT-5.6 cache prefix (``stable_head_parts`` in
    # ``assemble_with_budget``). Inserting anything that moves per turn
    # into that run silently costs the whole ~9.7k-token discount, and
    # nothing will fail — which is exactly what ``profile_block`` did
    # before it was measured, so it is deliberately left OUTSIDE the head
    # despite being filed here. See ``docs/prompt-caching.md``.
    "T0_stable": (
        "persona",
        "speech_grammar_addendum",
        "overlay_grammar_block",
        "outfit_grammar_block",
        "motion_grammar_block",
        "touch_grammar_addendum",
        # L18b: bridges the fixed talk-style defaults to the learned
        # communication_style lines that surface at T3. Constant text, so
        # it belongs in the cache prefix alongside the other addenda.
        "learned_style_addendum",
        "clarification_guidance",
        "profile_block",
        "petname_block",
        "catchphrase_block",
        # K26: the handful of his phrases that have drifted into her own
        # speech. Sits with catchphrase / petname (the "how the two of
        # them talk" cluster) and moves on a scale of weeks.
        "voice_adoption_block",
        "diary_awareness_block",
        "memory_awareness_block",
    ),
    # T1 — per-arc / per-day. Changes a few times a day at most.
    # Order matches the append cascade exactly: anniversary + milestone
    # cluster with relationship ("how do we know each other") ahead of
    # axes. P44 made this load-bearing — divergence ``lost_chars`` sums
    # the blocks at and after the break in ladder order, so a constant
    # that disagrees with the cascade misreports the cost.
    "T1_semi_stable": (
        "relationship_block",
        "milestone_block",
        "axes_block",
        "arc_block",
        "agenda_block",
        "goals_block",
        "coactivation_block",
        "day_color_block",
    ),
    # T2 — compaction only. Only mutates when a SummaryWorker run
    # collapses old history into a new summary row. ``continuity_block``
    # is the exception: it renders on the opening turns of a conversation
    # and then goes quiet for good. It leads the tier because it is about
    # the conversation *before* this one, and the two blocks under it are
    # about this one — and it costs no extra cache churn wherever it
    # sits, since its disappearance moves everything below T2 regardless.
    "T2_summary": (
        "continuity_block",
        "summary_text",
        "thread_note_text",
    ),
    # T3 — per-turn but topic-stable. The unified relevant_context region
    # (memories + topic clusters + concepts under one turn-relevance budget,
    # reserved before history). Same items often surface on consecutive turns
    # on the same thread, so it still caches well in practice.
    "T3_rag": (
        "relevant_context",
    ),
    # T4 — ambient awareness. Hourly to per-turn changes.
    "T4_ambient": (
        "grounding_block",
        "ambient",
        "circadian_block",
        "pajama_block",
        "ambient_noise_block",
        "world_block",
        "activity_block",
        # H11: real-world "shared sky" line — situational ambient, folded
        # into the grounding line like world / activity.
        "weather_block",
        # H19: slow multi-day hobby trend — clusters with the "what she's
        # doing" ambient blocks but survives the grounding-line fusion.
        "hobby_block",
        "sensory_anchor_block",
    ),
    # T5 — per-turn affect / style. Updates after every reply.
    "T5_affect_style": (
        "affect_block",
        # K68: embodied vitality (body energy). The layer between "what
        # she feels" (affect) and "how she moves" (Live2D); a slow body
        # state that updates per turn, so it sits in the affect cluster
        # right after affect_block.
        "vitality_block",
        "mood_hint",
        "mood_inertia_block",
        # H3: rare slow-drift reflective note (sustained low / recovery /
        # single-axis drift). Clusters with the mood family; surfaces at
        # most once per finding.
        "mood_drift_block",
        "mood_shell_block",
        "intimacy_pacing_block",
        "emotion_episode_block",
        "style_signal_block",
        "user_state_block",
        "vocal_tone_block",
    ),
    # T6 — live ``user_text``-dependent detectors. The freshest cues
    # the LLM reads before the user message. Almost always change
    # turn-to-turn.
    "T6_detectors": (
        # Schema v43: authoritative identity-wide sleep state. It precedes
        # every inferred return cue and suppresses contradictory floor-taking.
        "sleep_state_block",
        # Semantic present-continuity extracted off-turn, joined with this
        # turn's dialogue act and authoritative world state. It reports
        # facts rather than offering a floor-taking move.
        "conversation_situation_block",
        "trusted_beliefs_block",
        "belief_gaps_block",
        "clarification_block",
        "calibration_block",
        "rupture_block",
        "self_correction_block",
        # K82: circling back to a skipped ask. Sits with K38
        # self-correction -- both are one-shot "own what you missed"
        # beats, K38 for a slip in her own reply, K82 for an unanswered
        # point in his. Survives aggressive.
        "dropped_topic_block",
        # F13: owning a user correction. Sits with K38 self-correction --
        # both are one-shot "own what you got wrong" beats, K38 for a slip
        # in her own reply, F13 for a fact the user set straight.
        "user_correction_block",
        # F14: owning a self-discovered fact reversal. Rounds out the "own
        # what you got wrong" trio -- K38 for a slip in her own reply, F13
        # for a fact the user set straight, F14 for one her own research
        # reversed.
        "fact_reversal_block",
        "promise_followthrough_block",
        "misattunement_block",
        # K69: implicit-need response-mode steer. Sits right after
        # misattunement (both are live-read "how to respond to THIS
        # message" cues).
        "implicit_need_block",
        "opinion_injection_block",
        # L18c: boundary-vs-conversation clash cue. Sits next to the K29
        # stance cue (same live-read-on-the-user cluster).
        "boundary_clash_block",
        # K46: "don't cave on taste pushback" — sits right after the K29
        # stance cue (same live-read-on-the-user cluster).
        "stance_persistence_block",
        "reconnection_block",
        # K-time4: within-session elapsed + mid-session pause. Sits with
        # the gap cluster (same-session sibling of reconnection).
        "session_clock_block",
        "absence_curiosity_block",
        "turning_over_block",
        "sleep_return_block",
        # H26: "caught mid-something". Before away_activities — the two
        # disagree about whether the beat is finished, and this one is
        # the reading the room agrees with.
        "caught_mid_activity_block",
        "away_activities_block",
        "forward_curiosity_block",
        # L30b: last of the gap-cue family, matching GAP_CUE_ORDER — a
        # belief probe is the heaviest thing to open a lull with.
        "concept_hypothesis_block",
        "follow_up_block",
        # K70: rare longitudinal "you've grown since we met" cue. Sits
        # with the cue-producer / time-anchored family (follow_up); a
        # watermark-gated one-shot drafted by GrowthWitnessWorker.
        "growth_witness_block",
        # K71: rare "close the loop on my own past" cue (her continuity).
        # Sibling of growth_witness — watermark-gated cue-producer.
        "self_callback_block",
        # L14: occasional staleness-driven "check in on where they're
        # heading" cue over an active aspiration concept. Sibling
        # cue-producer; watermark-gated one-shot drafted by
        # AspirationMomentumWorker.
        "aspiration_momentum_block",
        # K72: rare, hard-gated "you doing okay?" wellbeing concern.
        # Sibling cue-producer; watermark-gated one-shot, drops on deflect.
        "wellbeing_concern_block",
        # K73: warm "this has become our thing" shared-ritual beat.
        # Sibling cue-producer; cooldown + acknowledged-flag gated.
        "shared_ritual_block",
        # K96: a thought she was still chewing on after a reply had already
        # gone out, drafted by the post-reply think pass. Nearest in spirit
        # to self_callback — both are her own continuity rather than a read
        # on him, that one reaching back weeks and this one a few turns —
        # but appended after shared_ritual rather than beside
        # self_callback, because self_callback -> aspiration_momentum ->
        # wellbeing_concern is an adjacency three tests pin deliberately.
        "second_thought_block",
        # C6 Level-3 companion intake. Own CueSpec / CuePolicy; not a
        # gap cue. After second_thought so the pinned adjacencies
        # (self_callback -> aspiration_momentum -> wellbeing_concern,
        # shared_ritual -> second_thought) stay intact.
        "companion_activity_block",
        "interest_continuation_block",
        "calendar_anticipation_block",
        "delivery_provenance_block",
        "media_context_block",
        # P44 measurement moved these two down from T0/T1. Both looked
        # stable and neither is: ``anniversary_block`` stamps
        # ``last_anniversaried_at`` as a side effect of rendering, so it
        # alternates between content and nothing on a 6h rotation, and
        # ``narrative_block`` is re-read from disk every turn by design.
        # Sitting high in the ladder they were breaking the prefix on
        # 8 of 16 turns and taking ~28 KB of otherwise-cacheable prompt
        # down with them. Here, among the other one-shot cue-producer
        # surfaces they behave like, a flip costs only what follows.
        "anniversary_block",
        "narrative_block",
        # K80: "that line just became a bit" — the phrase-sized sibling
        # of the K73 ritual beat. One-shot, watermark-gated.
        "inside_joke_block",
        # L12: rare, gentle "a friction worth sitting with" cue over an active
        # tension (meta) concept. Sibling cue-producer; strictly cooldowned
        # one-shot drafted by TensionCueWorker -- the only surface for a
        # tension (kept out of the relevant-context block).
        "tension_block",
        # K-time3: forward sweep over future_plan rows due in the horizon
        # window, with the relative times pre-resolved. Clusters with the
        # other future-plan / time-anchored cues (follow_up).
        "upcoming_horizon_block",
        "appreciation_block",
        "reciprocal_vulnerability_block",
        "novelty_block",
        "stagnation_block",
        "style_pattern_block",
        "question_balance_block",
        "tease_rhythm_block",
        "self_noticing_block",
        "vulnerability_budget_block",
        "user_reactions_block",
        # D2 Part B — in-chat attachment turn hint (per-turn; what the
        # user attached to THIS message). NOT dropped under aggressive.
        "attachments_block",
        # H25 — what the local vision model saw in an image shared on
        # THIS turn. Sits immediately after the attachment list it
        # annotates. Never dropped under aggressive: the user is looking
        # at the picture they just sent, and a reply that ignores it is
        # the exact failure this block exists to fix.
        "seen_image_block",
        # Brain orchestration chunk 6 — running-tasks state block.
        # Sibling of ``task_cues_block``: this block announces what's
        # *still working*, the cue block announces *deltas*
        # (results landed, blocked on input). State comes before
        # delta so the prompt reads "you're doing A and B; A just
        # finished" rather than the reverse. NOT dropped under
        # ``aggressive`` — when the user asks "are you still working
        # on X?" they expect Aiko to know, even on a tight budget.
        "running_tasks_block",
        # Brain orchestration chunk 5 — parked task cues (results,
        # input-needed questions). T6 because the cue list is
        # turn-specific (drained on each assembly) and clusters with
        # the other "live read" blocks. NOT dropped under
        # ``aggressive`` — a parked task waiting for an answer is
        # exactly what tight prompts need to keep surfaced.
        "task_cues_block",
        "initiative_block",
        "thread_ownership_block",
        "wants_block",
        "topic_appetite_block",
        # K81: taste-lean steer — a rare, lull-gated "you're allowed to steer
        # toward what you love" permission slip. Clusters with the other
        # lull-gated "things Aiko could lean into" slips; reads the K18
        # standing lull reading so it must run after the stagnation provider.
        # K85e: the same permission slip for a subject of her own rather
        # than a shared one. Sits *before* taste because a pursuit is the
        # thing this family exists to give her -- taste is bond-scoped, so
        # leaning on it still points the lull at him. Shares taste's
        # once-per-conversation latch: it is one slip with two sources,
        # not two.
        "pursuit_lean_block",
        "taste_lean_block",
        # L42: rare trust/lull-gated acknowledgement of a conduct concept.
        "conduct_notice_block",
        # L17e: the rarest of the lot -- once per conversation, once per
        # change, behind a month-long cooldown. Reads the drift worker's
        # bounded pending snapshot plus the K18 lull reading, so it sits
        # with the other lull-gated permission slips.
        "concept_learning_block",
        # K67: dormant-interest re-opener — "we haven't talked about X in
        # ages". A rare, lull-gated reach back to a once-loved-but-quiet
        # topic; clusters with the other "things Aiko could bring up on a
        # lull" permission slips, and reads the K18 standing lull reading so
        # it must run after the stagnation provider.
        "dormant_interest_block",
        "tease_ledger_block",
        "curiosity_seeds_block",
        # H17: "while I was <doing X> earlier I started wondering ..." —
        # a thought from her own idle life. Clusters with curiosity seeds
        # (both are "things Aiko's been mulling on her own time").
        "idle_seeds_block",
        "knowledge_gaps_block",
        # K61 (F8/F9): informational-turn steer toward learned
        # specifics. Query-aware (consumes ``user_text``), so it lands
        # in T6 with the other detectors. Clusters right after the
        # knowledge-gap line — both are "what Aiko knows / wonders
        # about" surfaces.
        "knowledge_grounding_block",
        # F10f: "I keep circling X but never dug in" — clusters with the
        # knowledge-gap / grounding surfaces (all "what Aiko does /
        # doesn't know about a recurring topic").
        "knowledge_gap_notice_block",
        # F10h: per-cluster affect ("topic temperature") — a topical
        # tonal cue, sits with the other topic-graph-derived surfaces.
        "topic_temperature_block",
        # F10i: per-topic confidence self-model — hedge / earned
        # familiarity, last of the topic-graph-derived cues.
        "topic_confidence_block",
        # K66: earned familiarity — let deep shared history on a topic show
        # as shorthand register. Sits with the other topic-graph cues.
        "earned_familiarity_block",
        # K75: user-expertise calibration — steer explanation depth to the
        # user's own competence on the topic. Sits with the topic-graph cues.
        "user_expertise_block",
        # K64a: associative wandering — "funny, this reminds me of ..."
        # connects the live topic to a distant cluster. Sits with the
        # other topic-graph-derived surfaces (it's drawn from the graph).
        "associative_wander_block",
        # K63: long-arc callback — "weeks ago you said ...". A rare reach
        # back to an old, topically-linked memory; query-aware, clusters
        # with the other "this reminds me of" surfaces.
        "long_arc_callback_block",
        # K64b: interest drift — "I've been drawn to X lately" / fading.
        # Slow self-aware register shift from per-cluster mass over time;
        # sits with the other topic-graph-derived surfaces.
        "interest_drift_block",
        # K64c: curiosity gradient — "I keep brushing past X, I'm curious".
        # A thin cluster on the rim of a dense one; sits with the other
        # topic-graph-derived surfaces.
        "curiosity_gradient_block",
        # Live Pass 10: one-shot talk-about from an admitted main-wake.
        # Lands before handling notes / K92 so INITIATE already has a
        # provider when stance runs.
        "live_talk_about_block",
        "current_reply_guidance",
        "gesture_context_block",
        "avatar_actions_block",
        # The handling notes for whichever hoisted blocks rendered above,
        # lifted out of the persona so they cost nothing on the turns
        # their block is absent. Second-last in the tier because it is
        # about the others.
        "handling_notes_block",
        # K92 phase 2: the one stance the blocks above add up to. Dead
        # last, and it has to be -- it reads which of them rendered, and
        # it is the only block permitted to argue with them (a FOLLOW or
        # a brevity ask contradicts whatever steer lost). Renders on a
        # minority of turns by design: the rungs that already have a
        # provider get nothing here.
        "stance_block",
    ),
}

# Reverse index: block name -> tier key. Built once at import.
_BLOCK_TIER_OF: dict[str, str] = {
    name: tier
    for tier, names in _PROMPT_BLOCK_TIERS.items()
    for name in names
}

# K16: the blocks the unified grounding line stands in for, by mode. The
# suppression itself is a run of local assignments inside
# ``assemble_with_budget`` (locals cannot be written through a loop), so
# these are the *readable* copy — and they exist because the answer was
# needed somewhere the assembler is not: the H53 audit spent a day
# concluding that ten "dead" blocks were this feature working, and the
# only statement of the set was a comment.
#
# ``tests/test_block_firing_audit.py`` parses the suppression region out
# of the assembler source and fails if these drift from what it blanks.
GROUNDING_SUPPRESSED_SPLIT: frozenset[str] = frozenset({
    "circadian_block",
    "ambient_noise_block",
    "world_block",
    "activity_block",
    "weather_block",
})
GROUNDING_SUPPRESSED_REPLACE: frozenset[str] = GROUNDING_SUPPRESSED_SPLIT | {
    "affect_block",
    "mood_hint",
    "relationship_block",
    "user_state_block",
    "mood_shell_block",
}


def grounding_suppressed(mode: str) -> frozenset[str]:
    """Blocks the K16 grounding line replaces under ``mode``.

    ``off`` suppresses nothing (the provider returns ``""`` and the
    granular blocks carry the information themselves).
    """
    if mode == "replace":
        return GROUNDING_SUPPRESSED_REPLACE
    if mode == "split":
        return GROUNDING_SUPPRESSED_SPLIT
    return frozenset()


def _resolve_blocks(local_vars: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Yield ``(ladder name, rendered text)`` for every registered block.

    Names resolve as ``<name>``, then ``<name>_block``, then
    ``<name>_text`` — the three shapes the assembler actually uses. The
    first spelling that exists wins even if it holds a non-string (a
    provider result object rather than text), because falling through to
    a suffixed sibling would silently measure the wrong local.
    """
    for name in _BLOCK_TIER_OF:
        for candidate in (name, f"{name}_block", f"{name}_text"):
            if candidate in local_vars:
                value = local_vars[candidate]
                if isinstance(value, str):
                    yield name, value
                break


def block_hash_table(local_vars: dict[str, Any]) -> dict[str, str]:
    """Per-block content digest, keyed by ``_PROMPT_BLOCK_TIERS`` name.

    The change-detection half of :func:`block_char_table`. Comparing two
    of these across consecutive turns says *which* block moved, and the
    char table says what that cost — together they locate where the
    provider's prompt cache stopped matching.

    Digests are truncated blake2b: this is drift detection between two
    turns of one process, not a security boundary, so 8 bytes is ample
    and keeps the JSONL record small.
    """
    return {
        name: hashlib.blake2b(
            text.encode("utf-8"), digest_size=8,
        ).hexdigest()
        for name, text in _resolve_blocks(local_vars)
    }


def block_char_table(local_vars: dict[str, Any]) -> dict[str, int]:
    """Per-block character cost, keyed by ``_PROMPT_BLOCK_TIERS`` name.

    P31 needs "which block costs how many tokens, and in which tier" —
    the *volatile* heavy blocks are the ones that pay full price past the
    cache prefix, and there was no way to see them. Rather than thread a
    size sink through ~90 append sites, this reads the block locals of
    ``assemble_with_budget`` by the names the tier ladder already
    registers. That constant used to describe itself as "purely
    documentation/audit"; this makes the audit real, and
    ``tests/test_prompt_assembler.py::BlockCharTableTests`` fails if a
    registered name stops resolving (a rename or a typo), which the
    ladder had no protection against before.

    Names resolve via :func:`_resolve_blocks`. Blocks that rendered
    empty are reported as ``0`` rather than omitted, so "renders every
    turn, always empty" is visible: that's exactly the content-gating
    candidate P31 is hunting.
    """
    return {name: len(text) for name, text in _resolve_blocks(local_vars)}


# An explicit cache breakpoint only earns its keep if the prefix through
# it clears OpenAI's 1,024-token floor, and ``estimate_tokens`` is a char
# heuristic rather than a tokenizer. Requiring a 50% margin means a
# mis-estimate costs us a cache write we'd have paid anyway, whereas
# marking a prefix that turns out to be short is a silent no-op that also
# suppresses the implicit breakpoint. Persona alone is ~9.7k tokens, so
# this only ever bites on a stub persona.
_CACHE_BREAKPOINT_MIN_TOKENS = 1536
_SYSTEM_PART_SEPARATOR = "\n\n---\n\n"


def _joined_system_chars(parts: Iterable[str]) -> int:
    separator_chars = len(_SYSTEM_PART_SEPARATOR)
    total = sum(len(part) + separator_chars for part in parts if part)
    return max(0, total - separator_chars)


def _stable_prefix_offset(parts: list[str], head_count: int) -> int:
    """Character offset into the joined system prompt where a tier boundary sits.

    ``0`` means "don't mark a breakpoint" — either there is nothing before
    ``head_count`` (no persona) or it is too short to be cacheable.
    Callers must treat 0 as absent rather than as a valid offset.

    Mirrors the join in :meth:`assemble_with_budget` exactly, including
    the empty-part filter, so the returned offset always lands on a real
    boundary in ``system_prompt``.
    """
    if head_count <= 0:
        return 0
    head_chars = _joined_system_chars(parts[:head_count])
    if estimate_tokens_for_chars(head_chars) < _CACHE_BREAKPOINT_MIN_TOKENS:
        return 0
    return head_chars


def _cache_breakpoints(
    parts: list[str],
    *,
    head: int,
    t0_end: int,
    t2_end: int,
    t3_end: int,
) -> tuple[int, ...]:
    """The offsets to mark for the prompt cache, ascending.

    Four of them, which is the service limit, because the service reads
    from the *longest* marked prefix that matches. A later mark is
    therefore never a gamble: on a turn where its span held still it
    caches more, and on a turn where it moved an earlier mark matches
    exactly as it would have anyway. There is no turn where adding one is
    worse — the only cost is the request being a few content blocks
    bigger.

    Which four is a measurement, not a guess. Over 1,081 logged turns
    (``data/prompt-cache.jsonl``), match rate x mean covered chars:

    ==============  ==========  ============
    boundary        matches     covers
    ==============  ==========  ============
    T0 head             99.7%   43,065
    end of T0           71.6%   46,307
    end of T1           57.0%   47,679
    end of T2           42.9%   49,006
    end of T3            5.6%   66,355
    T4/T5/T6 ends        5.6%   67k-74k
    ==============  ==========  ============

    Expected cached chars per turn, best subsets of size four: head +
    T0 + T2 + T3 wins at 47.3k of a 74.1k prompt (63.9%), against 42.9k
    (58.0%) for the head alone. T1 loses its slot to T2 because T1's
    extra span over T0 is only ~1.4k chars while T2's is ~2.7k, and T3
    keeps its slot despite matching rarely because when it does match it
    covers 17k more than anything before it. The tiers past T3 are not
    worth a mark: they match no more often than T3 and add under 8k.

    Two things quietly decide whether this keeps paying. The T1/T2 rates
    above assume ``arc_block``'s turn count and ``relationship_block``'s
    total stay coarsened (see ``app/core/infra/prompt_stability.py``) —
    with live integers there they were 15.3% and 12.8%, and putting one
    back costs the mark silently. And T3's 5.6% is ``relevant_context``
    re-retrieving on 94% of turns; deduping it against the summary is
    what would turn that boundary from a lottery ticket into the biggest
    win on the list.

    Returns ``()`` when there is no cacheable head — a later mark alone
    would suppress the implicit breakpoint while matching far less often.
    """
    head_offset = _stable_prefix_offset(parts, head)
    if not head_offset:
        return ()
    offsets = [head_offset]
    for count in (t0_end, t2_end, t3_end):
        offset = _stable_prefix_offset(parts, count)
        # Equal to the previous means the tiers between them were all
        # empty, and a duplicate would only emit an empty content block.
        if offset > offsets[-1]:
            offsets.append(offset)
    return tuple(offsets)


# P44: how many sessions keep a prefix snapshot alive. Divergence only
# ever compares against the immediately preceding turn, so this exists
# purely so a few interleaved sessions (main chat + a background replay)
# do not evict each other.
_PREFIX_SNAPSHOT_SESSIONS = 8


class PromptAssembler(PromptAssemblerHelpersMixin):
    def __init__(
        self,
        db: ChatDatabase,
        *,
        persona_path: Path | str = DEFAULT_PERSONA_PATH,
        recent_window: int = 20,
        memory_retriever: "MemoryRetriever | None" = None,
        rag_retriever: "RagRetriever | None" = None,
        history_age_prefix_enabled: bool = True,
        cue_register_rotation_enabled: bool = True,
        speech_texture_enabled: bool = True,
        continuity_max_messages: int = 6,
        continuity_owner: str = "default",
        handling_notes_budget_chars: int = 5000,
    ) -> None:
        self._db = db
        self._persona_path = Path(persona_path)
        self._recent_window = max(2, int(recent_window))
        self._persona_cache: tuple[float, str] | None = None
        # Raw text of the companion conditional_handling.txt, by mtime.
        self._handling_notes_cache: tuple[float, str] | None = None
        # The two files merged and split into core + per-cue notes, keyed on
        # ``(persona mtime, cue mtime, speech_texture_enabled)`` -- see
        # ``_persona_split``.
        self._persona_split_cache: (
            tuple[tuple[float, float, bool], str, dict[str, str]] | None
        ) = None
        self._memory_retriever = memory_retriever
        self._rag_retriever = rag_retriever
        # K-time1 toggle. When True, every history message in the LLM
        # prompt is prefixed with a relative-age tag (``[2 min ago]``,
        # ``[just now]``, ``[yesterday 18:45]``). Set False for a
        # byte-identical history to the pre-K-time1 behaviour.
        self._history_age_prefix_enabled = bool(history_age_prefix_enabled)
        # How many messages a conversation may hold and still count as
        # "just opened" for the continuity bridge. 0 disables the block.
        self._continuity_max_messages = max(0, int(continuity_max_messages))
        self._continuity_owner = continuity_owner
        # P44: last turn's prompt shape per session, for prefix-divergence
        # diagnosis. Bounded because a long-lived process accumulates
        # sessions it will never assemble for again.
        self._prefix_snapshots: dict[str, PrefixSnapshot] = {}
        # K51 toggle. When True, cue blocks that open with the literal
        # ``Heads-up:`` get their prefix rotated across a few register
        # shapes at assembly time (deterministic per turn) so the
        # model never reads the same coach template thrice in one
        # prompt. False = byte-identical legacy cues.
        self._cue_rotation_enabled = bool(cue_register_rotation_enabled)
        # K49 toggle. When False the persona's "Speech texture:" subsection
        # is lifted out at load time, so Aiko loses the standing permission
        # to use disfluencies. Applied to the persona rather than kept as a
        # separate code-side block so the guidance stays in the one place
        # the user can edit it.
        self._speech_texture_enabled = bool(speech_texture_enabled)
        # Ceiling on the T6 persona hoist. The hoist emits a note for every
        # block that rendered and nothing bounds how many that is, so this
        # is the guardrail on the tail -- see ``_fit_handling_notes``. 0
        # disables it.
        self._handling_notes_budget_chars = max(
            0, int(handling_notes_budget_chars),
        )
        # Carry-over hint: the most recent assistant reaction. Lets the LLM
        # keep an emotional through-line across turns without us writing it
        # explicitly into the persona.
        self._last_reaction: str | None = None
        # Listening-window slice cache (Phase 3 of the
        # listening_window_prefetch plan). Single-entry-per-session is
        # sufficient — there's only ever one active conversation per
        # process. Last hit/miss is exposed via ``last_slice_cache_event``
        # so :class:`TurnRunner` can fold it into the "turn done:" log.
        self._slice_cache: dict[str, _StaticSlices] = {}
        # P3: cheap per-session invalidation signature stored alongside the
        # slice cache. When it still matches, the hit path skips the
        # ``get_messages`` + ``get_latest_summary`` reads entirely.
        self._slice_head_sig: dict[str, tuple] = {}
        self._last_slice_cache_event: str = "skip"
        # P22: monotonically-incrementing assembly sequence. Bumped at the
        # top of every ``assemble_with_budget`` call so inner-life providers
        # that each need the recent-history window (K23 misattunement, K30
        # self-noticing, K54 topic-appetite) can share a single
        # ``get_messages`` read keyed on this seq instead of each issuing
        # their own overlapping query. See
        # ``SessionController._inner_life_recent_messages``.
        self._assembly_seq: int = 0

        # Phase-2/3/4 block providers. Each callable returns a short text
        # snippet (or ``""`` to skip) that gets folded into the system
        # prompt. They run on the hot path so must be cheap (<1ms each):
        # SQL reads + dict lookups, no LLM. Set via ``set_inner_life_providers``.
        self._affect_provider: Callable[[], str] | None = None
        # K68: embodied vitality — body-energy register cue. Updates per
        # turn (idle recovery + spend/boost); survives aggressive mode
        # (a tired body is exactly when the terse-register cue matters).
        self._vitality_provider: Callable[[], str] | None = None
        self._circadian_provider: Callable[[], str] | None = None
        # K27 -- daily personality colour. Slow ambient cue rolled
        # once per local day, kept standalone (not folded into the
        # K16 unified grounding line). Returns a one-line phrase
        # like "Your day's colour today: pensive -- slower replies,
        # more 'hmm'...". The provider has a lazy fallback so the
        # very first turn after midnight always has a fresh colour,
        # even when the idle-worker hasn't fired yet.
        self._day_color_provider: Callable[[], str] | None = None
        self._profile_provider: Callable[[], str] | None = None
        self._diary_awareness_provider: Callable[[], str] | None = None
        self._memory_awareness_provider: Callable[[], str] | None = None
        self._user_state_provider: Callable[[], str] | None = None
        self._relationship_provider: Callable[[], str] | None = None
        self._arc_provider: Callable[[], str] | None = None
        self._narrative_provider: Callable[[], str] | None = None
        self._agenda_provider: Callable[[], str] | None = None
        # Aiko's room: compact ambient block describing her current
        # location + nearby items. See WorldStore.render_block.
        self._world_provider: Callable[[], str] | None = None
        self._conversation_situation_provider: Callable[[str], str] | None = None
        # Activity awareness (Phase 4c): the foreground app the user
        # is in, surfaced as "<user> is currently working in <App>."
        # Always empty string when the feature is disabled or no app
        # was captured. Desktop-only opt-in; browser users never set
        # the underlying state. Dropped in aggressive mode.
        self._activity_provider: Callable[[], str] | None = None
        # H11: terse "shared sky" line built from the real-world weather at
        # the user's configured location ("it's grey and rainy where you
        # are"). Situational ambient; dropped in aggressive mode and folded
        # into the K16 grounding line alongside circadian / world / activity.
        self._weather_block_provider: Callable[[], str] | None = None
        # H19: standing "what she's been up to lately" hobby line. Slow
        # multi-day trend; rendered fresh but changes rarely. Dropped in
        # aggressive mode alongside world / activity.
        self._hobby_provider: Callable[[], str] | None = None
        # Schema v7: "On your mind today — a year ago today, …" line that
        # surfaces a single shared_moment matching one of the calendar
        # anniversary windows. Always empty when no match for today;
        # rate-limited per moment by the provider itself. Dropped in
        # aggressive mode.
        self._anniversary_provider: Callable[[], str] | None = None
        # J8: one-shot milestone-celebration cue. Armed post-turn when a
        # relationship milestone (100 turns / 1 week / 1 month / …) crosses,
        # consumed by the provider on the next turn. Empty almost always;
        # deferred (not consumed) in aggressive mode so a milestone never
        # gets silently swallowed under context pressure.
        self._milestone_provider: Callable[[], str] | None = None
        # Schema v7: terse relationship-axes line. Only renders when an
        # axis exceeds the notability threshold (default 0.5). Dropped
        # in aggressive mode.
        self._axes_provider: Callable[[], str] | None = None
        # F2 personality backlog: knowledge-gap "Things you've been
        # wondering about with <user>" line. Unlike the other inner-life
        # providers this one takes the current ``user_text`` so it can
        # pick the most-relevant open gap by cosine similarity. Returns
        # empty when no gap is sufficiently relevant. Dropped in
        # aggressive mode.
        self._knowledge_gaps_provider: Callable[[str], str] | None = None
        # F10f: surface a "I keep circling X but never dug in" cue when the
        # live turn is on a dense-but-unresearched topic. Query-aware
        # (consumes ``user_text``); dropped in aggressive mode.
        self._knowledge_gap_notice_provider: Callable[[str], str] | None = None
        # F10h: per-cluster affect ("topic temperature"). Nudges tone when
        # the live turn lands on a warm / tender cluster. Query-aware
        # (consumes ``user_text``); dropped in aggressive mode.
        self._topic_temperature_provider: Callable[[str], str] | None = None
        # F10i: per-topic confidence self-model. Hedge on a thin cluster,
        # speak with earned familiarity on a rich one. Query-aware
        # (consumes ``user_text``); dropped in aggressive mode.
        self._topic_confidence_provider: Callable[[str], str] | None = None
        # K66: earned familiarity — deep shared history on a topic shown as
        # shorthand register. Query-aware (consumes ``user_text``); dropped
        # in aggressive mode.
        self._earned_familiarity_provider: Callable[[str], str] | None = None
        # K75: user-expertise depth steer — pitch explanation depth to the
        # user's competence on the live topic cluster. Query-aware (consumes
        # ``user_text``); dropped in aggressive mode.
        self._user_expertise_provider: Callable[[str], str] | None = None
        # K64a: associative wandering — surface a "funny, this reminds me
        # of ..." connection between the live topic and a distant cluster.
        # Query-aware (consumes ``user_text``); dropped in aggressive mode.
        self._associative_wander_provider: Callable[[str], str] | None = None
        # K63: long-arc callback — surface a rare "weeks ago you said ..."
        # reach back to an old, topically-linked memory. Query-aware
        # (consumes ``user_text``); dropped in aggressive mode.
        self._long_arc_callback_provider: Callable[[str], str] | None = None
        # K64b: interest drift — surface a slow "I've been drawn to X
        # lately" / "X has gone quiet" register shift when the live turn is
        # on a topic whose mass has drifted. Query-aware; dropped aggressive.
        self._interest_drift_provider: Callable[[str], str] | None = None
        # K67: dormant-interest re-opener. No-arg (lull-gated, not query-
        # aware) — surfaces a once-loved-but-quiet topic on a natural lull.
        self._dormant_interest_provider: Callable[[], str] | None = None
        # K64c: curiosity gradient — surface a "I keep brushing past X, I'm
        # curious" cue when the live turn is on a familiar topic with an
        # under-explored adjacent edge. Query-aware; dropped aggressive.
        self._curiosity_gradient_provider: Callable[[str], str] | None = None
        # K61: informational-turn knowledge-grounding steer.
        self._knowledge_grounding_provider: Callable[[str], str] | None = (
            None
        )
        # K2 personality backlog: belief-gap "you had Jacob pegged as X
        # but it actually reads Y" lines. Source rows come from the
        # post-turn :class:`BeliefGapDetector`; the provider only
        # renders cached gaps from the previous turn -- it does no
        # work itself, so we can safely call it on every turn. Dropped
        # in aggressive mode.
        self._belief_gaps_provider: Callable[[], str] | None = None
        self._trusted_beliefs_provider: Callable[[str], str] | None = None
        # K17 — clarification-repair one-shot. The post-turn detector
        # stashes a result on the controller; this provider renders
        # it on the very next turn and clears the slot.
        self._clarification_provider: Callable[[], str] | None = None
        # K80 — inside-joke birth one-shot. Sibling of the clarification
        # provider: the post-turn detector stashes the just-born bit and
        # this renders it exactly once.
        self._inside_joke_provider: Callable[[], str] | None = None
        # K20 — metacognitive calibration. Reads the persisted
        # per-user CalibrationState and renders a one-line hedge cue
        # when global / topic scores have dropped below threshold.
        # Not one-shot: the state persists across turns and decays
        # toward baseline lazily on each read.
        self._calibration_provider: Callable[[], str] | None = None
        # K24 — sensory anchoring layer. Adaptive per-arc cadence;
        # the provider returns a one-line "small physical beat
        # available" cue when the cooldown is clear AND the dice
        # cooperate. NOT one-shot from the assembler's POV: state
        # lives on the controller's :class:`SensoryAnchorCadence`.
        self._sensory_anchor_provider: Callable[[], str] | None = None
        # K8 — affect-rupture one-shot. Sibling of the clarification
        # provider above; same one-shot contract.
        self._rupture_provider: Callable[[], str] | None = None
        # K45 — mood-inertia one-shot. Post-turn detector stashes a
        # rendered cue when the fresh reaction tag strongly outran the
        # smoothed felt state; this provider surfaces it once on the
        # next turn and clears the slot. T5 (reaction-shaping family,
        # sits right after the mood carryover hint).
        self._mood_inertia_provider: Callable[[], str] | None = None
        # H3 — mood-drift narrator. Slow read-only awareness of how the
        # user's mood + the relationship axes have drifted over days/weeks.
        # Provider samples lazily, detects drift, and surfaces ONE gentle
        # reflective note per finding (cooldown + signature watermark in
        # the provider). T5 (mood family); not dropped under aggressive —
        # a wellbeing read is exactly what should survive a tight budget,
        # and it already fires rarely.
        self._mood_drift_provider: Callable[[], str] | None = None
        # K38 — self-correction one-shot. Post-turn detector stashes a
        # SelfCorrectionHit when Aiko's reply contradicted one of her own
        # high-confidence fact/preference memories; this provider renders
        # the cue once on the next turn and clears the slot.
        self._self_correction_provider: Callable[[], str] | None = None
        # K82 — dropped-topic one-shot. Post-turn detector queues a cue
        # when Aiko's reply covered only one of two separable asks; this
        # provider claims it once on the next turn so she circles back.
        self._dropped_topic_provider: Callable[[], str] | None = None
        # F13 — user-correction one-shot. The off-turn UserCorrectionWorker
        # queues a cue after it confirms the user corrected a stored fact
        # and superseded it; this provider renders the acknowledgment once
        # on a following turn and clears the slot.
        self._user_correction_provider: Callable[[], str] | None = None
        # F14 — fact-reversal one-shot. The F1 idle fact-checker queues a
        # cue when its own research contradicts and rewrites a claim Aiko
        # had surfaced; this provider renders the acknowledgment once on a
        # following turn and clears the slot.
        self._fact_reversal_provider: Callable[[], str] | None = None
        # K43 — promise follow-through one-shot. The idle worker arms a
        # pending cue in kv_meta when an assistant-side promise has sat
        # open past the age gate; this provider renders it once ("close
        # the loop — or own that you haven't") and clears the slot.
        self._promise_followthrough_provider: Callable[[], str] | None = None
        # K23 — subtle misattunement detector. Per-turn detector that
        # fires ``mild_disengagement`` when {user} goes very short or
        # pivots topics right after a substantial Aiko reply. Unlike
        # the K8/K17 one-shots, this provider takes ``user_text`` and
        # runs the detector itself on every call -- cooldown lives on
        # the controller, not in a pending slot.
        self._misattunement_provider: Callable[[str], str] | None = None
        # K69 — implicit-need reading. Per-turn provider that classifies
        # the response *mode* the live user message is implicitly asking
        # for (witness / problem_solve / reassure / celebrate) and steers
        # the reply to answer the need, not the literal words. Takes
        # ``user_text``; silent on the common neutral turn. NOT dropped
        # under aggressive mode (sibling of misattunement).
        self._implicit_need_provider: Callable[[str], str | PracticalAnswer] | None = None
        self._pursuit_history_provider = None
        self._writing_items_provider = None
        # K29 — opinion injection detector. Per-turn provider that
        # fires a one-line cue when {user_name}'s latest message
        # contradicts one of Aiko's stored ``kind="self"`` stance
        # memories. Sibling of the K23 misattunement provider: same
        # provider-time shape, takes ``user_text``, runs the
        # detector itself on every call -- cooldown + per-session
        # cap + LLM rate-limiter all live on the controller. The
        # detector is deliberately conservative (only ``definite``
        # heuristic verdicts fire immediately; ``borderline`` runs
        # through an LLM YES/NO gate) so an Aiko with a few stored
        # stances doesn't slip into contrarianism.
        self._opinion_injection_provider: Callable[[str], str] | None = None
        # L18c boundary-clash — soft cue when the live turn nears an
        # active boundary concept. Takes ``user_text`` (embeds it, reads
        # active boundaries via ConceptView, cosine-gated). Sits in the
        # same T6 "live read on the turn" cluster as K29.
        self._boundary_clash_provider: Callable[[str], str] | None = None
        # K46 stance-persistence — "hold your take" cue on mild taste
        # pushback right after a K29 stance. Takes ``user_text`` (it
        # classifies the live pushback band), sits right after the K29
        # opinion-injection block so the "share your take" + "don't cave"
        # cues never appear in opposite orders.
        self._stance_persistence_provider: Callable[[str], str] | None = None
        # K14 typed-mode absence-curiosity one-shot. Same shape as the
        # K8 rupture provider: post-turn engagement tracker stashes a
        # pending absence duration on the controller when a typed gap
        # lands in the configured band; this provider renders the cue
        # on the very next turn and clears the slot.
        self._absence_curiosity_provider: Callable[[], str] | None = None
        # J5 reconnection ritual. Unlike the rest of the gap family this
        # one self-computes the gap at assembly time (so it can colour the
        # FIRST reply back), closeness-scaled, one-shot per return.
        self._reconnection_provider: Callable[[], str] | None = None
        # K-time4: within-session elapsed + mid-session pause cue.
        self._session_clock_provider: Callable[[], str] | None = None
        # J10 appreciation beat. Rare, specific gratitude anchored to a
        # recent positive shared moment; closeness + long cooldown gated.
        self._appreciation_provider: Callable[[], str] | None = None
        # J9 reciprocal vulnerability. user_text provider (live low-mood
        # gate); stage + trust + K15-budget gated, long cooldown.
        self._reciprocal_vulnerability_provider: (
            Callable[[str], str] | None
        ) = None
        # K28 "What I've been turning over" one-shot. Sibling of the
        # K14 absence_curiosity provider: same post-turn-armed slot
        # mechanic but a longer gap threshold (default 90 min) and
        # a different render (surfaces one recent reflection rather
        # than welcoming the user back). Stacks with K14 on the
        # 90 min - 4h overlap; the welcome-back line precedes the
        # "and I was thinking about X" content in the system prompt
        # so the two cues read naturally together.
        self._turning_over_provider: Callable[[], str] | None = None
        # H21 "I dozed off while you were away" one-shot. Runs right after
        # turning_over and before away_activities/forward_curiosity in the
        # gap-cue family: an overnight return reads as having slept (with an
        # optional dream woven in) rather than as ordinary away-activities.
        # Defers to turning_over via the shared _gap_cue_surfaced flag.
        self._sleep_return_provider: Callable[[], str] | None = None
        self._sleep_state_provider: Callable[[], str] | None = None
        # K36 "things I did while you were away" one-shot. Consumer of the
        # IdleAwayActivityWorker journal; same post-turn-armed slot as K28
        # turning_over but reads the kv journal ring. Defers to
        # turning_over via the shared _gap_cue_surfaced flag so only one
        # gap cue fires per return.
        self._away_activities_provider: Callable[[], str] | None = None
        self._caught_mid_activity_provider: Callable[[], str] | None = None
        # K34 "forward curiosity" one-shot. Consumer of the
        # ForwardCuriosityWorker question ring; runs LAST of the three
        # gap-return cues so it defers to turning_over + away_activities
        # via the shared _gap_cue_surfaced flag.
        self._forward_curiosity_provider: Callable[[], str] | None = None
        # L30b "test a hunch by asking". Dual-mode, so it takes user_text:
        # the topic path needs the live message, the gap path only needs
        # its slot. Runs LAST of the gap cues (it is last in
        # GAP_CUE_ORDER) and only spends _gap_cue_surfaced on that path.
        self._concept_hypothesis_provider: Callable[[str], str] | None = None
        # Follow-up cue: surfaces one "you could ask how their plan went"
        # hint after a user-mentioned future_plan's event time passes.
        # Independent of the gap-return cue family (does not touch
        # _gap_cue_surfaced).
        self._follow_up_provider: Callable[[], str] | None = None
        # K70 growth-witness cue. Consumer of the GrowthWitnessWorker
        # finding ring; surfaces a rare "you've grown since we met"
        # observation on a later turn. Watermark-gated one-shot,
        # independent of the gap-return cue family (like follow_up).
        self._growth_witness_provider: Callable[[], str] | None = None
        self._wellbeing_concern_provider: Callable[[], str] | None = None
        self._companion_activity_provider: Callable[[], str] | None = None
        self._shared_ritual_provider: Callable[[], str] | None = None
        # K71 self-callback cue. Consumer of the SelfCallbackWorker ring;
        # surfaces a rare "close the loop on my own aged feeling /
        # intention" beat. Watermark-gated one-shot, independent of the
        # gap-return cue family (like growth_witness / follow_up).
        self._self_callback_provider: Callable[[], str] | None = None
        # K96 second thought. Consumer of the ``second_thought`` pool cue
        # the post-reply think pass drafts. Takes the live message because
        # a loose end is only worth reopening if it still fits -- the same
        # relevance problem ``long_arc_callback`` has.
        self._second_thought_provider: Callable[[str], str] | None = None
        self._interest_continuation_provider: Callable[[str], str] | None = None
        self._calendar_anticipation_provider: Callable[[str], str] | None = None
        self._media_context_provider: Callable[[str], str] | None = None
        self._delivery_provenance_provider: Callable[[], str] | None = None
        # L14 aspiration-momentum cue. Consumer of the
        # AspirationMomentumWorker ring; surfaces an occasional, private
        # "check in on where they're heading" nudge over an active
        # aspiration. Watermark-gated one-shot, sibling of growth_witness /
        # self_callback.
        self._aspiration_momentum_provider: Callable[[], str] | None = None
        # L12 tension cue. Consumer of the TensionCueWorker ring; surfaces a
        # rare, gentle "a friction worth sitting with" observation over an
        # active tension (meta) concept. Tension concepts are otherwise kept
        # OUT of the relevant-context block, so this cooldowned cue is their
        # only surface. Watermark-gated one-shot, sibling of aspiration_momentum.
        self._tension_provider: Callable[[], str] | None = None
        # K-time3: upcoming-horizon cue. A forward sweep over future_plan
        # rows due within the horizon window, rendered with the relative
        # times pre-resolved so the model never recomputes a future date.
        self._upcoming_horizon_provider: Callable[[], str] | None = None
        # K5 mood-shell tilt. NOT one-shot -- derived fresh every turn
        # from current affect / relationship axes / pending moments,
        # so the renderer is stateless from the assembler's POV.
        # Returns ``""`` when nothing notable crosses the gate. Part
        # of the K16 ``replace`` suppression set because it folds
        # affect colour into a single tonal line.
        self._mood_shell_provider: Callable[[], str] | None = None
        # J12 personality backlog: intimacy pacing / boundary-calibration
        # cue. A standing register directive (closeness ceiling consent
        # cap + "follow his pace" nudge). Built every turn (the stored
        # user-pace EMA mutates after each reply); lands in T5 next to
        # the mood-shell tilt. NOT dropped under ``aggressive`` and NOT
        # in the K16 grounding-line suppression matrix — it's a
        # consent/pacing cue, not an ambient grounding block.
        self._intimacy_pacing_provider: Callable[[], str] | None = None
        # K1 personality backlog: "Aiko's quiet long-term goals" inner-life
        # bullet listing up to ``goals_max_rendered`` active goals plus the
        # most recent reflection note when one fits. Cheap mirror walk via
        # :class:`GoalStore`; no per-turn LLM. The block clusters with
        # ``agenda_block`` and the other "things Aiko is carrying" cues
        # in the system prompt. Dropped in aggressive mode along with
        # ``agenda`` so the budget stays focused on the user's message
        # under tight contexts. Empty until the worker bootstrap (or a
        # user / self-tag write) lands the first goal.
        self._goals_provider: Callable[[], str] | None = None
        # L4 co-activation: one hedged line naming the topics that keep
        # lighting up together in the same conversations (+ one gone quiet).
        # Lives in the T1 group after the goals block; dropped under
        # aggressive pressure; silent until a clear mode exists off a mature
        # graph. (F10e interest_map + L5 concept surfacing were folded into
        # the T3 ``relevant_context`` region — see build_relevant_context.)
        self._coactivation_provider: Callable[[], str] | None = None
        # L26 co-activation trace: optional structured-trace sibling of the
        # coactivation provider. Called immediately after the text provider
        # inside ``_build_static_slices_with_history`` so the dict it returns
        # (set as a side effect of the text render on the owning controller)
        # is captured onto ``_StaticSlices`` and rides the slice cache.
        # Return ``{"mode": ..., "quiet": ..., "reason": ...}``. (The concept
        # trace now rides back on the ``relevant_context`` region result.)
        self._coactivation_trace_provider: Callable[[], dict] | None = None
        # Unified context budget: the T3 ``relevant_context`` region builder
        # (owned by the session controller, which has the stores + hedging
        # helpers) plus the sizing knobs. The provider is called during the
        # budget math with the reserved ``budget_tokens`` + a ``degrade_level``
        # so surfacing is reserved *before* history is packed. Sizing defaults
        # here keep a stand-alone assemble (tests / lean wiring) functional;
        # ``set_context_budget_sizing`` overrides from memory settings.
        self._relevant_context_provider: (
            Callable[..., Any] | None
        ) = None
        self._context_budget_enabled: bool = True
        self._context_budget_fraction: float = 0.15
        self._context_budget_max_tokens: int = 4096
        self._context_budget_min_tokens: int = 256
        self._context_budget_history_floor_tokens: int = 1024
        # K6 personality backlog: surprise/novelty signal. Takes the
        # current ``user_text`` (like the F2 knowledge-gap provider)
        # because the detector compares the live turn embedding to a
        # rolling centroid. Returns ``""`` on silent/warmup/cooldown
        # turns; banded "Heads-up: ..." lines otherwise. Dropped in
        # aggressive mode.
        self._novelty_provider: Callable[[str], str] | None = None
        # K18 personality backlog: topic stagnation signal. Sibling
        # of the novelty provider above; consumes the per-turn
        # distance K6 just computed (no extra embedding) and emits
        # a "Heads-up: you've been circling..." line when the rolling
        # mean distance stays low for a window. Order in
        # ``set_inner_life_providers`` matters -- novelty must run
        # first so K18 can read its ``last_distance`` / ``last_band``
        # off the K6 detector. Dropped in aggressive mode.
        self._stagnation_provider: Callable[[str], str] | None = None
        # Anti-rut layer: AikoStylePatternTracker watches Aiko's *own*
        # recent assistant turns and emits an opener / question /
        # length "Heads-up" cue when one of the bands trips. Provider
        # takes no args (the post-turn pipeline already pushed the
        # stripped reply into the tracker on the previous turn).
        # Sibling of K6/K18 in voice and shape; clusters next to them
        # in the system prompt. Dropped in aggressive mode like the
        # other style cues.
        self._style_pattern_provider: Callable[[], str] | None = None
        # K47 question/share balance: proactive share-first cue surfaced
        # while the question/share gate is armed (Aiko's recent replies
        # have leaned too hard on questions). Pairs with the suppression
        # of the question-pushing providers (curiosity_seeds /
        # forward_curiosity / follow_up / knowledge_gaps + narrative
        # open_question). No args; the post-turn pipeline owns the
        # counter. Dropped in aggressive mode like the other cues.
        self._question_balance_provider: Callable[[], str] | None = None
        # K48 tease rhythm: one-shot banter-budget cue (ease off / one
        # more step is safe), armed post-turn from the tease classifier +
        # K32 landing signal + humor axis. Clusters with the other
        # Aiko-side noticing cues; dropped in aggressive mode.
        self._tease_rhythm_provider: Callable[[], str] | None = None
        # K13 stylometric mirror: tracks Jacob's *own* writing style
        # (terseness / formality / emoji / slang / question rate)
        # across recent user turns and surfaces a one-line "How
        # Jacob writes lately: ..." directive so Aiko's register
        # stays calibrated across days. Pair of the anti-rut tracker
        # (which is the Aiko-side half). No args; the post-turn
        # pipeline updates the analyzer state. Unlike K6/K18 this
        # block is *always* rendered (including aggressive mode)
        # because register is the first thing the budget should
        # preserve. Returns "" during warmup or when every axis is
        # default.
        self._style_signal_provider: Callable[[], str] | None = None
        # K30 personality backlog: "self-noticing cues" — one block
        # that fans the three agreement-streak / flat-affect /
        # repeated-thought sub-detectors. Same register and cadence
        # as ``style_pattern`` (Aiko-side patterns I'm in), dropped
        # in aggressive mode for the same reason. Takes no args;
        # post-turn pushes affect samples + assistant embeddings
        # into rings on :class:`SessionController` which the
        # provider reads. Returns "" when none of the three
        # sub-detectors fire (the steady state).
        self._self_noticing_provider: Callable[[], str] | None = None
        # K15 personality backlog: "Self-disclosure / vulnerability
        # budget" inner-life cue. One-line nudge ("you've shared a
        # lot of softness with Jacob recently -- let yourself stay
        # surface this turn") that paces how often Aiko opens up
        # personally. Takes no args; the provider on
        # :class:`SessionController` reads ``kv_meta``, applies
        # rolling decay, and renders the cue based on the
        # spent/capacity ratio. NOT suppressed under
        # ``aggressive=True`` because the cue is one line and the
        # whole point is to make the over-cap warning persist
        # through tight-budget turns when long replies would
        # otherwise compound the over-disclosure. NOT included in
        # the K16 grounding-line suppression matrix because it's
        # a budget cue, not an ambient grounding block.
        self._vulnerability_budget_provider: Callable[[], str] | None = None
        # K32: resolve pending clicks against this session and its history.
        # No pending clicks means no lookup or context.
        self._user_reactions_provider: Callable[[str, list], str] | None = None
        self._reaction_answer_provider: Callable[
            [str, str, list], PracticalAnswer | None
        ] | None = None
        # D2 Part B — in-chat attachment turn hint. When the user
        # attached image / text files to the message being processed
        # this turn, the provider renders a one-line list of
        # ``Attachments:<file> (image|text)`` paths + tells Aiko to act
        # on them via ``start_workflow`` (describe_image / read_file).
        # Reads per-turn session state set at the top of
        # ``chat_once_streaming``; silent when nothing is attached. NOT
        # suppressed under ``aggressive`` — a fresh attachment is
        # exactly what the user wants acted on.
        self._attachments_provider: Callable[[], str] | None = None
        self._seen_image_provider: Callable[[], str] | None = None
        # Brain-orchestration chunk 6 — running-tasks state block.
        # Sibling of ``_task_cues_provider`` below: this provider
        # renders what's *still working* (state), the other renders
        # *deltas* (results / blocked tasks). Reads
        # :meth:`TaskOrchestrator.list_running` directly; the format
        # is "Tasks running for {user_name} right now:" plus one
        # bullet per active task (handler + status + progress%).
        # Cap at 5 bullets so a task-bomb can't blow the budget.
        # Empty when no tasks are running or the master switch
        # ``agent.tasks_running_block_enabled`` is off (the common
        # path on most turns). NOT suppressed under ``aggressive`` —
        # "are you still working on X?" needs an honest answer even
        # on a tight budget.
        self._running_tasks_provider: Callable[[], str] | None = None
        # Brain-orchestration chunk 5 — parked task cues. Provider
        # drains :class:`TaskCueStore` on each assembly and renders a
        # T6 block with success / failure / question sub-headers (see
        # :func:`app.core.tasks.cue_render.render_cue_block`).
        # ``SessionController`` installs this provider during init via
        # :meth:`TaskOrchestrationMixin.drain_task_cues_for_render`,
        # which also cancels any pending escalation timer so a cue
        # that just surfaced doesn't double-fire as a proactive. The
        # provider returns ``""`` when nothing is parked, so the
        # common path costs one dict lookup. NOT suppressed under
        # ``aggressive`` — a parked task waiting on an answer is
        # exactly what a tight budget needs to keep visible.
        self._task_cues_provider: Callable[[], str] | None = None
        # K9 personality backlog: "Quiet curiosity" inner-life bullet
        # listing 1-2 active curiosity seeds (topics Aiko has been
        # quietly wondering about that haven't come up yet). Cheap
        # mirror walk + provider-side rotation; no per-turn LLM. The
        # block is suppressed in aggressive mode along with novelty /
        # stagnation so the budget stays focused on the user's
        # message. Empty when no active seeds exist.
        self._curiosity_seeds_provider: Callable[[], str] | None = None
        # H17 idle seeds. One-shot "while I was <doing X> earlier I
        # started wondering ..." cue produced by the away-activity beats.
        # Cue-producer pattern (watermark + cooldown), dropped in
        # aggressive mode alongside the curiosity seeds.
        self._idle_seeds_provider: Callable[[], str] | None = None
        # K52 wants ledger. Pressure-banded "things Aiko wants from
        # the conversation" cue — soft list below the imperative
        # threshold, a single directive paragraph above it. Dropped
        # in aggressive mode alongside curiosity seeds.
        self._wants_provider: Callable[[], str] | None = None
        # K53 initiative turns. Takes the live ``user_text`` (for the
        # substantial-message escape hatch) and returns the one-turn
        # "this turn is yours" directive on cadence, else "".
        self._initiative_provider: Callable[[str], str] | None = None
        # Live Pass 10: one-shot talk-about for an admitted main-wake.
        # The session stashes a payload and this provider consumes it.
        self._live_talk_about_provider: Callable[[], str] | None = None
        # K55 thread ownership. Takes the live ``user_text`` (the
        # reply being evaluated against the opened-thread embedding)
        # and returns the one-shot "circle back" cue on a pivot,
        # else "".
        self._thread_ownership_provider: Callable[[str], str] | None = None
        # K54 topic appetite. Once-per-conversation "tapped out on
        # this topic, here's my offer" permission slip. Must run
        # after the K18 stagnation provider (reads its standing
        # ``last_mean``) and after the K52 wants provider has matured
        # the ledger this turn.
        self._topic_appetite_provider: Callable[[], str] | None = None
        # K92 phase 2 conversational stance. Unlike every other provider
        # here it is handed *what the other blocks decided* -- the set of
        # ladder names that rendered non-empty, plus the live user text --
        # because its whole job is to name the one decision they add up
        # to. It must therefore run last; see the call site.
        self._stance_provider: (
            Callable[[frozenset[str], str], str] | None
        ) = None
        self._stance_admission_provider: (
            Callable[[frozenset[str], str, str], bool] | None
        ) = None
        # K81 taste lean. A rare, lull-gated permission slip to steer toward a
        # topic Aiko genuinely enjoys (an active ``taste`` concept). Reads the
        # K18 standing lull reading, so it must run after the stagnation
        # provider, like topic_appetite.
        self._taste_lean_provider: Callable[[], str] | None = None
        self._pursuit_lean_provider: Callable[[], str] | None = None
        self._conduct_notice_provider: Callable[[], str] | None = None
        # L17e. Takes the live ``user_text`` so the "is the conversation
        # already about this belief" check can be done lexically, keeping
        # embeddings off the turn path.
        self._concept_learning_provider: Callable[[str], str] | None = None
        # K57 directed emotion episodes. Takes the live ``user_text``
        # (acknowledgment detection resolves a live episode) and
        # returns the strongest episode's register cue — or the
        # one-shot thaw cue right after a resolution.
        self._emotion_episode_provider: Callable[[str], str] | None = None
        # K59 tease economy. Rare collection-opportunity permission
        # slip from the payback ledger (humor-gated, cooldown-gated).
        self._tease_ledger_provider: Callable[[], str] | None = None
        # K16 unified ambient grounding line. One paragraph that fuses
        # circadian/world/activity/affect/relationship/user_state/
        # ambient_noise into a single continuous-awareness sentence at
        # the top of the system prompt. Provider returns ``""`` when
        # ``agent.grounding_line_mode == "off"``; the suppression of the
        # underlying granular blocks lives inline in
        # ``assemble_with_budget`` based on the per-turn mode argument.
        self._grounding_line_provider: Callable[[], str] | None = None
        # K16 mode selector: ``"off"`` / ``"replace"`` / ``"split"``.
        # Stored on the assembler (rather than threaded through
        # ``assemble_with_budget``) so :class:`TurnRunner` doesn't need
        # to thread a per-turn arg. ``SessionController`` sets the mode
        # once at boot via :meth:`set_grounding_line_mode` and again on
        # any settings reload. Suppression of granular blocks lives
        # inline in :meth:`assemble_with_budget` keyed off this value.
        self._grounding_line_mode: str = "off"
        # Per-turn dynamic blocks: not part of ``_StaticSlices`` because
        # they change every utterance. ``vocal_tone`` is set immediately
        # before the live turn dispatch by ``SessionController`` after
        # analysing the captured WAV; ``catchphrase`` is set by the
        # speaking-window mining job.
        self._vocal_tone_provider: Callable[[], str] | None = None
        self._catchphrase_provider: Callable[[], str] | None = None
        # K26 — the slow sibling of ``catchphrase``: which of *his*
        # phrases Aiko has taken on as her own.
        self._voice_adoption_provider: Callable[[], str] | None = None
        self._petname_provider: Callable[[], str] | None = None
        self._ambient_noise_provider: Callable[[], str] | None = None
        # Alexia bundle: capability lookup → drives the dynamic overlay
        # grammar block, plus a pajama hint provider for the
        # quiet-conversation cue when auto-outfit resolves to pajamas.
        self._avatar_capabilities_provider: (
            Callable[[], dict[str, bool] | None] | None
        ) = None
        self._pajama_provider: Callable[[], str] | None = None
        # Phase: motion grammar — provider returns the list of motion
        # filename stems (e.g. ``["wave", "nod", "dh"]``) registered in
        # the loaded rig, in declaration order. Crossed with the
        # ``_MOTION_GRAMMAR_DESCRIPTIONS`` registry to decide which
        # ``[[motion:X]]`` lines to advertise.
        self._motion_names_provider: Callable[[], list[str]] | None = None
        # First-run identity: callable returning the user's display name.
        # Threaded down to the RAG block formatters so the "What you know
        # about <name>" header reflects whatever the user typed into the
        # onboarding modal. Defaults to a generic placeholder when the
        # caller didn't wire it, which is fine for tests / fixtures.
        self._user_display_name_provider: Callable[[], str] | None = None

    # ── P44: prompt-cache prefix divergence ───────────────────────────────

    def _diagnose_prefix(
        self,
        session_key: str,
        *,
        block_hashes: dict[str, str],
        block_chars: dict[str, int],
        history_dicts: list[dict[str, Any]],
        sys_chars: int,
    ) -> PrefixDivergence:
        """Compare this turn's prompt shape against the previous one.

        History messages are hashed with their role folded in, because a
        role flip alone changes the rendered prompt. The snapshot is
        replaced (not merged) so the comparison is always against the
        immediately preceding turn -- that is the only comparison the
        provider's prefix cache actually makes.
        """
        current = PrefixSnapshot(
            block_hashes=block_hashes,
            block_chars=block_chars,
            history_hashes=tuple(
                message_digest(
                    f"{msg.get('role', '')}\n{msg.get('content', '') or ''}",
                )
                for msg in history_dicts
            ),
            history_chars=sum(
                len(msg.get("content", "") or "") for msg in history_dicts
            ),
            sys_chars=int(sys_chars),
        )
        divergence = diagnose_divergence(
            self._prefix_snapshots.get(session_key), current,
        )
        # Pop before setting so re-insertion moves the key to the end and
        # eviction below drops the least recently assembled session.
        self._prefix_snapshots.pop(session_key, None)
        self._prefix_snapshots[session_key] = current
        while len(self._prefix_snapshots) > _PREFIX_SNAPSHOT_SESSIONS:
            self._prefix_snapshots.pop(next(iter(self._prefix_snapshots)))
        return divergence

    # ── public API ────────────────────────────────────────────────────────


    def build(
        self,
        session_key: str,
        user_text: str,
        *,
        context_window: int,
        response_budget: int,
    ) -> list[dict[str, Any]]:
        """Backward-compatible thin wrapper over :meth:`assemble_with_budget`.

        Returns just the ``messages`` list. Callers that need the budget
        accounting should use :meth:`assemble_with_budget` instead.
        """
        messages, _telemetry = self.assemble_with_budget(
            session_key, user_text,
            context_window=context_window,
            response_budget=response_budget,
        )
        return messages

    @trace_assembly
    def assemble_with_budget(
        self,
        session_key: str,
        user_text: str,
        *,
        context_window: int,
        response_budget: int,
        aggressive: bool = False,
        current_user_message_id: int | None = None,
    ) -> tuple[list[dict[str, Any]], PromptTelemetry]:
        """Compose the full message list and return per-block telemetry.

        ``aggressive=True`` is used by :class:`TurnRunner` after a synchronous
        compaction when the previous assembly overflowed. It shrinks the
        recent-message window and drops the RAG block (the rolling summary
        already encodes long-term context).
        """
        # P2 (perf backlog): per-phase wall time. Captured via
        # ``_safe_provider(timing_sink=…)`` and ``_timed_phase`` context
        # managers below; folded into ``PromptTelemetry.provider_ms`` at
        # the end so MCP / get_last_response_detail can attribute "this
        # turn was slow because of <provider>" without a custom log
        # dive.
        provider_ms = ProviderTimings()
        assemble_started_at = time.perf_counter()
        # P22: new assembly -> invalidate the providers' shared
        # recent-history memo. Wraps at a large bound so it never grows
        # unboundedly across a long-lived process.
        self._assembly_seq = (self._assembly_seq + 1) & 0x7FFFFFFF
        # Standalone outward copy has its own audience. Assemble no private context
        # and consume no pending conversational cues, including on a retry.
        from app.core.conversation.audience_draft import brief, draft_prompt

        if request := brief(user_text, self._db, self._continuity_owner, session_key,
                            current_user_message_id):
            return draft_prompt(request, context_window, response_budget)
        media_context_block = ""
        if self._media_context_provider is not None:
            with _timed_phase(provider_ms, "media_context"):
                try:
                    media_context_block = self._media_context_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("media_context", exc)
        from app.core.conversation.show_progress import EpisodeContext, viewing_prompt

        if isinstance(media_context_block, EpisodeContext):
            # Use only the scoped exchanges. General recall, unfiltered recent
            # history and proactive offers could restore a retracted spoiler.
            image = ""
            if self._seen_image_provider is not None:
                try:
                    image = self._seen_image_provider() or ""
                except Exception as exc:
                    provider_ms.failed("seen_image", exc)
            return viewing_prompt(self._load_persona(), media_context_block, user_text,
                                  context_window, response_budget, image=image)
        # Listening-window cache hit (Phase 3): if the slices we built
        # speculatively while the user was speaking still match the
        # session's static state, skip the persona disk read,
        # the two SQLite queries, and the eight inner-life providers.
        # Otherwise build fresh and stash the result for next turn.
        recent_window = (
            self._recent_window if not aggressive else max(2, self._recent_window // 2)
        )
        # P3: compute the cheap head signature once. On a hit it lets us
        # skip the ``get_messages`` + ``get_latest_summary`` round-trips;
        # on a miss we still fall through to the full validation below.
        try:
            fast_key = self._fast_slice_signature(
                session_key, recent_window, aggressive,
            )
        except Exception:
            fast_key = None

        cached = self._slice_cache.get(session_key)
        slice_event = "miss"
        if cached is not None and fast_key is not None and (
            self._slice_head_sig.get(session_key) == fast_key
        ):
            # Cheap path: nothing the static slices depend on has moved
            # since they were built, so trust the cache without touching
            # the recent-message window or summary row.
            slices = cached
            slice_event = "hit"
        elif cached is not None:
            try:
                # We rebuild history_msgs to recompute the live cache key —
                # this is the same SQL the cache would have run, so when
                # the cache is stale we still pay only one query (we then
                # reuse `live_history` for the build below).
                live_history = self._db.get_messages(session_key, limit=recent_window)
                live_summary = self._db.get_latest_summary(session_key)
                live_already = (
                    int(live_summary.messages_summarized)
                    if (live_summary and live_summary.summary.strip())
                    else 0
                )
                if live_already > 0:
                    live_history = [
                        row for row in live_history
                        if getattr(row, "id", 0) and int(row.id) > live_already
                    ]
                live_key = self._compute_static_cache_key(
                    session_key, live_history, recent_window, aggressive,
                )
            except Exception:
                live_key = None
                live_history = None
                live_summary = None
                live_already = 0
            if live_key is not None and live_key == cached.cache_key:
                slices = cached
                slice_event = "hit"
            else:
                self._slice_cache.pop(session_key, None)
                slices = self._build_static_slices_with_history(
                    session_key,
                    aggressive=aggressive,
                    history_msgs=live_history,
                    summary=live_summary,
                    already_summarized=live_already,
                    audit=provider_ms,
                )
                self._slice_cache[session_key] = slices
            # Refresh the cheap signature so the next turn can fast-path
            # (covers both the confirmed hit and the rebuild).
            if fast_key is not None:
                self._slice_head_sig[session_key] = fast_key
        else:
            slices = self._build_static_slices(
                session_key, aggressive=aggressive, audit=provider_ms,
            )
            self._slice_cache[session_key] = slices
            if fast_key is not None:
                self._slice_head_sig[session_key] = fast_key
        self._last_slice_cache_event = slice_event

        persona = slices.persona
        summary = slices.summary_row
        already_summarized = slices.already_summarized
        # The runner persists the current input before assembly. It is
        # appended separately below, so exclude that exact row from history.
        # Use identity rather than text: a real repeated message must survive.
        # Keep the cached slices intact for previews and later turns.
        history_msgs = [
            row for row in slices.history_msgs
            if not (user_text and current_user_message_id is not None
                    and row.id == current_user_message_id)
        ]
        ambient = slices.ambient
        mood_hint = slices.mood_hint
        affect_block = slices.affect_block
        # K68 -- embodied vitality. NOT cached in _StaticSlices because
        # the provider mutates kv_meta on every call (lazy recovery toward
        # the circadian baseline + the one-shot MCP force flag), same
        # rationale as day_color below. Cheap: one kv_get + one float
        # relax + one kv_set on the steady-state path.
        vitality_block = ""
        if self._vitality_provider is not None:
            with _timed_phase(provider_ms, "vitality"):
                try:
                    vitality_block = self._vitality_provider() or ""
                except Exception as exc:
                    provider_ms.failed("vitality", exc)
                    vitality_block = ""
        circadian_block = slices.circadian_block
        # K27 -- daily personality colour. NOT cached in _StaticSlices
        # because the provider mutates state on two paths: (1) the
        # lazy fallback writes a fresh roll to kv_meta on the first
        # turn after a local-date rollover, and (2) the MCP
        # ``force_day_color`` / ``reroll_day_color`` shortcuts consume
        # one-shot flags. Built on every assembly so those state
        # transitions happen exactly once. Cheap: one kv_get + one
        # date compare on the steady-state path.
        day_color_block = ""
        if self._day_color_provider is not None:
            with _timed_phase(provider_ms, "day_color"):
                try:
                    day_color_block = self._day_color_provider() or ""
                except Exception as exc:
                    provider_ms.failed("day_color", exc)
                    day_color_block = ""
        # K2 -- live, query-dependent interpretations. Tentative readings can
        # help before concepts form; expiry and relevance are evaluated per turn.
        trusted_beliefs_block = ""
        if self._trusted_beliefs_provider is not None:
            with _timed_phase(provider_ms, "trusted_beliefs"):
                try:
                    trusted_beliefs_block = self._trusted_beliefs_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("trusted_beliefs", exc)
                    trusted_beliefs_block = ""
        profile_block = slices.profile_block
        user_state_block = slices.user_state_block
        relationship_block = slices.relationship_block
        arc_block = slices.arc_block
        agenda_block = slices.agenda_block
        goals_block = slices.goals_block
        coactivation_block = slices.coactivation_block

        # T3 ``relevant_context`` (memories + topic clusters + concepts under
        # a single turn-relevance token budget) is built *after* the rest of
        # the system base is known -- see the budget block below -- so its
        # budget can be *reserved before* history is packed. It subsumes the
        # retired memory_block (30% clip), interest_map_block (top-N by size),
        # and concept_block (top-N by confidence). ``relevant_context`` /
        # ``context_budget`` fields are populated there; kept here so the
        # telemetry references stay valid on the no-provider path.
        relevant_context_block = ""
        context_budget_telemetry: dict[str, Any] = {}
        context_stage_ms: dict[str, float] = {}
        graph_stage_ms: dict[str, float] = {}
        region_concept_trace: dict = {"surfaced": [], "reason": "no_provider"}
        decision_reply = ""
        comparison_report = None
        rag_prefetch_event = "skip"

        summary_text = ""
        if summary and summary.summary.strip():
            summary_text = "Earlier conversation (summary):\n" + summary.summary.strip()
        # K21: fresh-eyes thread note (cached in static slices, session-stable
        # until the ThreadResummaryWorker re-drafts). Sits in T2 right after
        # the rolling summary so the cache prefix stays intact.
        thread_note_text = slices.thread_note
        # A previous session can change independently of the cached history.
        continuity_block = self._continuity_block(
            session_key,
            history_len=len(slices.history_msgs),
            already_summarized=already_summarized,
        )

        # Per-turn dynamic blocks read fresh on every assemble (NOT cached
        # in static slices). Vocal-tone is captured by the live-capture
        # path; catchphrase / pet-name / ambient noise come from cheap
        # store reads. Narrative reads from the prepared-nudge store,
        # whose contents change between turns even when ``history_max_id``
        # doesn't move (NarrativeWeaver runs every N turns, ProactiveDirector
        # consumes nudges) — caching it would surface stale text.
        vocal_tone_block = _safe_provider(
            self._vocal_tone_provider,
            timing_sink=provider_ms, timing_name="vocal_tone",
        )
        catchphrase_block = _safe_provider(
            self._catchphrase_provider,
            timing_sink=provider_ms, timing_name="catchphrase",
        )
        voice_adoption_block = _safe_provider(
            self._voice_adoption_provider,
            timing_sink=provider_ms, timing_name="voice_adoption",
        )
        petname_block = _safe_provider(
            self._petname_provider,
            timing_sink=provider_ms, timing_name="petname",
        )
        ambient_noise_block = _safe_provider(
            self._ambient_noise_provider,
            timing_sink=provider_ms, timing_name="ambient_noise",
        )
        pajama_block = _safe_provider(
            self._pajama_provider,
            timing_sink=provider_ms, timing_name="pajama",
        )
        narrative_block = _safe_provider(
            self._narrative_provider,
            timing_sink=provider_ms, timing_name="narrative",
        )
        # Aiko's room: read fresh every turn so cookie consumption / state
        # changes from agent tools surface immediately in the next prompt.
        # Dropped in aggressive mode to free tokens for history.
        world_block = "" if aggressive else _safe_provider(
            self._world_provider,
            timing_sink=provider_ms, timing_name="world",
        )
        # Activity awareness: read fresh so a user who alt-tabs to a
        # different app between turns is reflected in the next prompt.
        # Dropped in aggressive mode for the same reason as world.
        activity_block = "" if aggressive else _safe_provider(
            self._activity_provider,
            timing_sink=provider_ms, timing_name="activity",
        )
        # H11: real-world weather "shared sky" line. Read fresh every turn
        # so a snapshot refreshed by the WeatherWorker between turns shows
        # up immediately; the provider itself only reads the cached kv_meta
        # snapshot (no network on the turn thread). Dropped in aggressive
        # mode and folded into the grounding line like world / activity.
        weather_block = "" if aggressive else _safe_provider(
            self._weather_block_provider,
            timing_sink=provider_ms, timing_name="weather",
        )
        # H19: standing hobby line. Slow multi-day trend (changes only on a
        # hobby advance/rotation); dropped in aggressive mode like world /
        # activity. NOT suppressed by the grounding-line fusion (it's a
        # trend, not a situational ambient block).
        hobby_block = "" if aggressive else _safe_provider(
            self._hobby_provider,
            timing_sink=provider_ms, timing_name="hobby",
        )
        # Schema v7: shared-moment anniversary line + relationship-axes
        # summary. Both empty strings most turns; the anniversary
        # provider also stamps the chosen moment so it won't fire
        # repeatedly inside the rate-limit window. Dropped in
        # aggressive mode.
        anniversary_block = "" if aggressive else _safe_provider(
            self._anniversary_provider,
            timing_sink=provider_ms, timing_name="anniversary",
        )
        # J8: milestone-celebration one-shot. Not called in aggressive mode
        # so the slot is deferred rather than consumed under context
        # pressure (a milestone is a once-per-threshold beat we don't want
        # to lose).
        milestone_block = "" if aggressive else _safe_provider(
            self._milestone_provider,
            timing_sink=provider_ms, timing_name="milestone",
        )
        axes_block = "" if aggressive else _safe_provider(
            self._axes_provider,
            timing_sink=provider_ms, timing_name="axes",
        )
        # F2: knowledge-gap "wondering about" line. Query-aware (so the
        # block picks the gap closest to what the user is talking about
        # right now) which is why it's not a zero-arg provider.
        knowledge_gaps_block = ""
        if not aggressive and self._knowledge_gaps_provider is not None:
            with _timed_phase(provider_ms, "knowledge_gaps"):
                try:
                    knowledge_gaps_block = self._knowledge_gaps_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("knowledge_gaps", exc)
                    knowledge_gaps_block = ""

        # F10f: surface a self-aware "I keep circling X but never dug in"
        # cue when the live turn is on a dense-but-unresearched topic.
        # Query-aware (the provider gates on user_text topic relevance),
        # dropped in aggressive mode like the F2 gap block above.
        knowledge_gap_notice_block = ""
        if not aggressive and self._knowledge_gap_notice_provider is not None:
            with _timed_phase(provider_ms, "knowledge_gap_notice"):
                try:
                    knowledge_gap_notice_block = (
                        self._knowledge_gap_notice_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("knowledge_gap_notice", exc)
                    knowledge_gap_notice_block = ""

        # F10h: per-cluster affect — nudge tone when the live turn lands
        # on a warm / tender cluster. Query-aware (the provider embeds
        # user_text + matches a cluster), dropped in aggressive mode.
        topic_temperature_block = ""
        if not aggressive and self._topic_temperature_provider is not None:
            with _timed_phase(provider_ms, "topic_temperature"):
                try:
                    topic_temperature_block = (
                        self._topic_temperature_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("topic_temperature", exc)
                    topic_temperature_block = ""

        # F10i: per-topic confidence — hedge on a thin cluster, speak with
        # earned familiarity on a rich one. Query-aware, dropped in
        # aggressive mode.
        topic_confidence_block = ""
        if not aggressive and self._topic_confidence_provider is not None:
            with _timed_phase(provider_ms, "topic_confidence"):
                try:
                    topic_confidence_block = (
                        self._topic_confidence_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("topic_confidence", exc)
                    topic_confidence_block = ""

        # K66: earned familiarity — deep shared history on the live topic
        # surfaced as shorthand register. Query-aware (the provider embeds
        # user_text + matches a high-mass cluster), dropped in aggressive
        # mode.
        earned_familiarity_block = ""
        if not aggressive and self._earned_familiarity_provider is not None:
            with _timed_phase(provider_ms, "earned_familiarity"):
                try:
                    earned_familiarity_block = (
                        self._earned_familiarity_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("earned_familiarity", exc)
                    earned_familiarity_block = ""

        # K75: user-expertise depth steer — pitch explanation depth to the
        # user's competence on the live topic cluster. Query-aware (embeds
        # user_text + matches a cluster, reads the learned estimate),
        # dropped in aggressive mode.
        user_expertise_block = ""
        if not aggressive and self._user_expertise_provider is not None:
            with _timed_phase(provider_ms, "user_expertise"):
                try:
                    user_expertise_block = (
                        self._user_expertise_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("user_expertise", exc)
                    user_expertise_block = ""

        # K64a: associative wandering — surface a "funny, this reminds me
        # of ..." connection between the live topic and a distant cluster.
        # Query-aware (the provider gates on user_text topic relevance),
        # dropped in aggressive mode.
        associative_wander_block = ""
        if not aggressive and self._associative_wander_provider is not None:
            associative_wander_block = _safe_provider(
                lambda: self._associative_wander_provider(user_text),
                timing_sink=provider_ms, timing_name="associative_wander",
            )
        else:
            provider_ms.record("associative_wander", "aggressive" if aggressive else "unwired")

        # K63: long-arc callback — surface a rare "weeks ago you said ..."
        # reach to an old topically-linked memory. Query-aware, dropped in
        # aggressive mode (a flourish, not a steering signal).
        long_arc_callback_block = ""
        if not aggressive and self._long_arc_callback_provider is not None:
            with _timed_phase(provider_ms, "long_arc_callback"):
                try:
                    long_arc_callback_block = (
                        self._long_arc_callback_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("long_arc_callback", exc)
                    long_arc_callback_block = ""

        # K64b: interest drift — surface a slow "I've been drawn to X
        # lately" / "X has gone quiet" register shift when the live turn is
        # on a drifting topic. Query-aware, dropped in aggressive mode.
        interest_drift_block = ""
        if not aggressive and self._interest_drift_provider is not None:
            interest_drift_block = _safe_provider(
                lambda: self._interest_drift_provider(user_text),
                timing_sink=provider_ms, timing_name="interest_drift",
            )
        else:
            provider_ms.record("interest_drift", "aggressive" if aggressive else "unwired")

        # K64c: curiosity gradient — surface a "I keep brushing past X, I'm
        # curious" cue when the live turn is on a familiar topic with an
        # under-explored adjacent edge. Query-aware, dropped in aggressive.
        curiosity_gradient_block = ""
        if not aggressive and self._curiosity_gradient_provider is not None:
            with _timed_phase(provider_ms, "curiosity_gradient"):
                try:
                    curiosity_gradient_block = (
                        self._curiosity_gradient_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("curiosity_gradient", exc)
                    curiosity_gradient_block = ""

        # K61: on informational turns, steer Aiko toward learned
        # specifics (F9 ``knowledge`` / G3 ``curiosity_finding`` rows)
        # instead of survey-hedging. Query-aware, local-only (one
        # regex + one embed + a cosine scan), dropped under aggressive.
        knowledge_grounding_block = ""
        if (
            not aggressive
            and self._knowledge_grounding_provider is not None
        ):
            with _timed_phase(provider_ms, "knowledge_grounding"):
                try:
                    knowledge_grounding_block = (
                        self._knowledge_grounding_provider(
                            credit_comparison.with_previous(user_text, history_msgs)) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("knowledge_grounding", exc)
                    knowledge_grounding_block = ""

        sleep_state_block = ""
        if self._sleep_state_provider is not None:
            with _timed_phase(provider_ms, "sleep_state"):
                try:
                    sleep_state_block = self._sleep_state_provider() or ""
                except Exception as exc:
                    provider_ms.failed("sleep_state", exc)
                    sleep_state_block = ""

        conversation_situation_block = ""
        if self._conversation_situation_provider is not None:
            with _timed_phase(provider_ms, "conversation_situation"):
                try:
                    conversation_situation_block = (
                        self._conversation_situation_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("conversation_situation", exc)
                    conversation_situation_block = ""

        belief_gaps_block = ""
        if not aggressive and self._belief_gaps_provider is not None:
            with _timed_phase(provider_ms, "belief_gaps"):
                try:
                    belief_gaps_block = self._belief_gaps_provider() or ""
                except Exception as exc:
                    provider_ms.failed("belief_gaps", exc)
                    belief_gaps_block = ""

        # K17 — clarification-repair one-shot. Same shape as the K2
        # belief-gap provider: stateless from the assembler's POV, the
        # post-turn detector stashes a result and the inner-life
        # provider clears the slot on the read here. Resolved before
        # rendering so the system_parts ordering stays explicit.
        # NOT gated on aggressive mode -- a "you missed his point"
        # cue is exactly the kind of thing aggressive mode wants to
        # keep, since it directly steers the next reply.
        clarification_block = ""
        if self._clarification_provider is not None:
            with _timed_phase(provider_ms, "clarification"):
                try:
                    clarification_block = self._clarification_provider() or ""
                except Exception as exc:
                    provider_ms.failed("clarification", exc)
                    clarification_block = ""

        # K20 — metacognitive calibration. Sibling of the
        # clarification provider above; renders a hedge cue when the
        # per-user CalibrationState has dropped below threshold.
        # NOT gated on aggressive mode -- a "Jacob's been double-
        # checking you" cue is steering-critical (it tilts the
        # whole turn's register) and exactly the kind of thing
        # aggressive mode wants to keep.
        calibration_block = ""
        if self._calibration_provider is not None:
            with _timed_phase(provider_ms, "calibration"):
                try:
                    calibration_block = self._calibration_provider() or ""
                except Exception as exc:
                    provider_ms.failed("calibration", exc)
                    calibration_block = ""

        # K24 — sensory anchoring layer. Adaptive per-arc cadence
        # that occasionally surfaces a "small physical beat
        # available" cue so Aiko can substitute a sensory detail
        # for an emotional statement. Resolved here so the
        # ``system_parts`` ordering stays explicit; placement is
        # *after* world_block / activity_block in the assembled
        # prompt (the body beat is texture on top of the room
        # location). Gated on aggressive mode: when context is
        # tight the body beat is a graceful skip.
        sensory_anchor_block = ""
        if self._sensory_anchor_provider is not None and not aggressive:
            with _timed_phase(provider_ms, "sensory_anchor"):
                try:
                    sensory_anchor_block = (
                        self._sensory_anchor_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("sensory_anchor", exc)
                    sensory_anchor_block = ""

        # K8 — affect-rupture one-shot. Sibling of the clarification
        # provider; same one-shot contract, same not-gated-on-
        # aggressive policy (a "their mood just dipped" cue is
        # critical signal Aiko needs to soften the next reply).
        rupture_block = ""
        if self._rupture_provider is not None:
            with _timed_phase(provider_ms, "rupture"):
                try:
                    rupture_block = self._rupture_provider() or ""
                except Exception as exc:
                    provider_ms.failed("rupture", exc)
                    rupture_block = ""

        # K45 — mood-inertia one-shot. Same one-shot contract as the
        # rupture provider and same not-gated-on-aggressive policy:
        # the provider clears the pending slot when it renders, so
        # dropping the block after the read would silently lose the
        # "let the words catch up" beat.
        mood_inertia_block = ""
        if self._mood_inertia_provider is not None:
            with _timed_phase(provider_ms, "mood_inertia"):
                try:
                    mood_inertia_block = self._mood_inertia_provider() or ""
                except Exception as exc:
                    provider_ms.failed("mood_inertia", exc)
                    mood_inertia_block = ""

        # H3 — mood-drift narrator. Built every turn (the provider samples
        # lazily + mutates kv watermark state), but almost always empty
        # since a finding surfaces at most once. Not dropped under
        # aggressive — see the provider-init comment.
        mood_drift_block = ""
        if self._mood_drift_provider is not None:
            with _timed_phase(provider_ms, "mood_drift"):
                try:
                    mood_drift_block = self._mood_drift_provider() or ""
                except Exception as exc:
                    provider_ms.failed("mood_drift", exc)
                    mood_drift_block = ""

        # K38 — self-correction one-shot. Sibling of the rupture
        # provider; same one-shot contract and same not-gated-on-
        # aggressive policy (an owed correction must land even when the
        # prompt is trimmed).
        self_correction_block = ""
        if self._self_correction_provider is not None:
            with _timed_phase(provider_ms, "self_correction"):
                try:
                    self_correction_block = self._self_correction_provider() or ""
                except Exception as exc:
                    provider_ms.failed("self_correction", exc)
                    self_correction_block = ""

        # K82 — dropped-topic one-shot. Sibling of the self-correction
        # provider; same one-shot contract and same not-gated-on-
        # aggressive policy (an owed circle-back must land even when the
        # prompt is trimmed).
        dropped_topic_block = ""
        if self._dropped_topic_provider is not None:
            with _timed_phase(provider_ms, "dropped_topic"):
                try:
                    dropped_topic_block = self._dropped_topic_provider() or ""
                except Exception as exc:
                    provider_ms.failed("dropped_topic", exc)
                    dropped_topic_block = ""

        # F13 — user-correction one-shot. Sibling of the self-correction
        # provider; same one-shot pool-backed contract and same
        # not-gated-on-aggressive policy (an owed acknowledgment of a
        # correction the user made must land even when the prompt is
        # trimmed).
        user_correction_block = ""
        if self._user_correction_provider is not None:
            with _timed_phase(provider_ms, "user_correction"):
                try:
                    user_correction_block = self._user_correction_provider() or ""
                except Exception as exc:
                    provider_ms.failed("user_correction", exc)
                    user_correction_block = ""

        # F14 — fact-reversal one-shot. Sibling of the user-correction
        # provider; same one-shot pool-backed contract and same
        # not-gated-on-aggressive policy (owning a reversal her own research
        # turned up must land even when the prompt is trimmed).
        fact_reversal_block = ""
        if self._fact_reversal_provider is not None:
            with _timed_phase(provider_ms, "fact_reversal"):
                try:
                    fact_reversal_block = self._fact_reversal_provider() or ""
                except Exception as exc:
                    provider_ms.failed("fact_reversal", exc)
                    fact_reversal_block = ""

        # K43 — promise follow-through one-shot. Same one-shot contract
        # as rupture/self-correction (provider consumes a pending slot)
        # and the same not-gated-on-aggressive policy: the provider
        # clears the kv slot when it renders, so dropping the block
        # after the read would silently lose an owed beat.
        promise_followthrough_block = ""
        if self._promise_followthrough_provider is not None:
            with _timed_phase(provider_ms, "promise_followthrough"):
                try:
                    promise_followthrough_block = (
                        self._promise_followthrough_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("promise_followthrough", exc)
                    promise_followthrough_block = ""

        # K23 — subtle misattunement detector. Per-turn detector
        # reading the last assistant reply length, this user message
        # length, and K6's last_band. Empty on most turns (cooldown +
        # narrow trigger gates). Not gated on aggressive mode -- the
        # "pull back, lighter" instruction is exactly the kind of
        # steering an aggressive turn benefits from.
        misattunement_block = ""
        if (
            getattr(self, "_misattunement_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "misattunement"):
                try:
                    misattunement_block = self._misattunement_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("misattunement", exc)
                    misattunement_block = ""

        # K69 — implicit-need reading (vent vs fix vs reassure). Per-turn
        # heuristic classifier over the live user message that steers the
        # *response mode* (witness / problem_solve / reassure / celebrate),
        # silent on the common neutral turn. Not gated on aggressive mode --
        # answering the need instead of the literal message matters most
        # when the budget is tight. Sits with misattunement (both steer how
        # to respond to THIS message).
        implicit_need_block = ""
        support_answer = None
        if getattr(self, "_implicit_need_provider", None) is not None:
            with _timed_phase(provider_ms, "implicit_need"):
                try:
                    support = self._implicit_need_provider(user_text)
                    if isinstance(support, PracticalAnswer):
                        support_answer = support
                    else:
                        implicit_need_block = support or ""
                except Exception as exc:
                    provider_ms.failed("implicit_need", exc)
                    implicit_need_block = ""

        # K29 — opinion injection detector. Per-turn detector that
        # checks the live user message against Aiko's stored
        # ``kind="self"`` stance memories and fires a "you've got a
        # different read on this" cue when a real contradiction
        # lands. Empty on most turns (no stance touched + heuristic
        # gate + cooldown + per-session cap). Not gated on
        # aggressive mode -- a steering signal to disagree where it
        # fits is exactly what tight budgets need.
        opinion_injection_block = ""
        if (
            getattr(self, "_opinion_injection_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "opinion_injection"):
                try:
                    opinion_injection_block = (
                        self._opinion_injection_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("opinion_injection", exc)
                    opinion_injection_block = ""

        # L18c — boundary-vs-conversation clash. Fires a soft cue when the
        # live turn nears an active boundary concept (cosine-gated, no
        # LLM). Empty on almost every turn (needs an active boundary AND a
        # topical match). Not gated on aggressive mode -- a steer to hold a
        # soft line where the turn brushes it is what tight budgets want.
        boundary_clash_block = ""
        if getattr(self, "_boundary_clash_provider", None) is not None:
            with _timed_phase(provider_ms, "boundary_clash"):
                try:
                    boundary_clash_block = (
                        self._boundary_clash_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("boundary_clash", exc)
                    boundary_clash_block = ""

        # K46 — stance persistence. Fires a "hold your take" cue when a
        # mild pushback lands right after Aiko stated a taste (K29 cue
        # fired in the last few turns). Empty on almost every turn (needs
        # a recent stance AND a mild-pushback band). Not gated on
        # aggressive mode -- "don't fold on your own preference" is a
        # steering signal tight budgets want, same as K29.
        stance_persistence_block = ""
        if (
            getattr(self, "_stance_persistence_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "stance_persistence"):
                try:
                    stance_persistence_block = (
                        self._stance_persistence_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("stance_persistence", exc)
                    stance_persistence_block = ""

        # J5 reconnection ritual. Self-computes the gap at assembly time
        # (so it can colour the FIRST reply back after a long absence),
        # closeness-scaled, one-shot per return. Leads the gap cluster.
        # NOT gated on aggressive mode -- a returning user's welcome is
        # exactly the wrong thing to drop under context pressure, and the
        # block is short.
        reconnection_block = ""
        if getattr(self, "_reconnection_provider", None) is not None:
            with _timed_phase(provider_ms, "reconnection"):
                try:
                    reconnection_block = self._reconnection_provider() or ""
                except Exception as exc:
                    provider_ms.failed("reconnection", exc)
                    reconnection_block = ""

        # K-time4 session-clock: how long this sitting has run + a notable
        # mid-session pause. Sibling of reconnection (a within-session time
        # cue rather than a cross-session return). One-shot watermarked.
        session_clock_block = ""
        if getattr(self, "_session_clock_provider", None) is not None:
            with _timed_phase(provider_ms, "session_clock"):
                try:
                    session_clock_block = self._session_clock_provider() or ""
                except Exception as exc:
                    provider_ms.failed("session_clock", exc)
                    session_clock_block = ""

        # K14 typed-mode absence-curiosity one-shot. Empty on most
        # turns (only fires when the post-turn tracker stashed an
        # absence_seconds in the configured band). NOT gated on
        # aggressive mode -- this cue is the entire point of K14
        # typed-mode, and dropping it would silently break the
        # behaviour Jacob signed off on.
        absence_curiosity_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_absence_curiosity_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "absence_curiosity"):
                try:
                    absence_curiosity_block = (
                        self._absence_curiosity_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("absence_curiosity", exc)
                    absence_curiosity_block = ""

        # K28 "What I've been turning over" one-shot. Sibling of the
        # K14 block above: same post-turn-armed mechanic but a longer
        # gap threshold (90 min default) and a different render -- the
        # provider runs a picker over recent reflection memories and
        # returns a "Turning over: ..." cue or empty. NOT gated on
        # aggressive mode (same rationale as K14: the cue IS the
        # entire feature, dropping it silently would defeat the point).
        # NOT in the K16 ``replace`` suppression set: the fused
        # grounding line never carries reflection content, so K28 is
        # purely additive on top.
        turning_over_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_turning_over_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "turning_over"):
                try:
                    turning_over_block = (
                        self._turning_over_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("turning_over", exc)
                    turning_over_block = ""

        # H21 "I dozed off while you were away" one-shot. Runs AFTER
        # turning_over (so it reads the just-reset _gap_cue_surfaced flag)
        # and BEFORE away_activities/forward_curiosity, so an overnight
        # return wins the one-of slot with the sleep frame (and an optional
        # dream) rather than an ordinary away-activity beat.
        sleep_return_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_sleep_return_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "sleep_return"):
                try:
                    sleep_return_block = (
                        self._sleep_return_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("sleep_return", exc)
                    sleep_return_block = ""

        # H26 "caught mid-something" one-shot. Runs BEFORE away_activities
        # because the two contradict each other: that one says she
        # finished a beat, this one that she is still in it. When a beat
        # is genuinely open the world state agrees with this block, so it
        # takes the slot.
        caught_mid_activity_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_caught_mid_activity_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "caught_mid_activity"):
                try:
                    caught_mid_activity_block = (
                        self._caught_mid_activity_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("caught_mid_activity", exc)
                    caught_mid_activity_block = ""

        # K36 "things I did while you were away" one-shot. Runs AFTER
        # turning_over + sleep_return so it can read the just-set
        # _gap_cue_surfaced flag and defer (only one gap cue per return).
        away_activities_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_away_activities_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "away_activities"):
                try:
                    away_activities_block = (
                        self._away_activities_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("away_activities", exc)
                    away_activities_block = ""

        # K34 "forward curiosity" one-shot. Runs AFTER turning_over and
        # away_activities so it reads their _gap_cue_surfaced flag and
        # defers (only one of the three gap cues surfaces per return).
        forward_curiosity_block = ""
        if (
            not sleep_state_block
            and
            getattr(self, "_forward_curiosity_provider", None) is not None
        ):
            with _timed_phase(provider_ms, "forward_curiosity"):
                try:
                    forward_curiosity_block = (
                        self._forward_curiosity_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("forward_curiosity", exc)
                    forward_curiosity_block = ""

        # L30b: "you've had this hunch and never checked it". Runs after
        # every other gap cue so its fallback path reads their
        # _gap_cue_surfaced flag and stands down; its topic path is
        # independent of that family and can fire mid-conversation.
        concept_hypothesis_block = ""
        if getattr(self, "_concept_hypothesis_provider", None) is not None:
            with _timed_phase(provider_ms, "concept_hypothesis"):
                try:
                    concept_hypothesis_block = (
                        self._concept_hypothesis_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("concept_hypothesis", exc)
                    concept_hypothesis_block = ""

        # Follow-up cue: "their plan just happened, you can ask how it
        # went". Time-anchored (not gap-gated), independent of the
        # _gap_cue_surfaced family.
        follow_up_block = ""
        if getattr(self, "_follow_up_provider", None) is not None:
            with _timed_phase(provider_ms, "follow_up"):
                try:
                    follow_up_block = self._follow_up_provider() or ""
                except Exception as exc:
                    provider_ms.failed("follow_up", exc)
                    follow_up_block = ""

        # K70 growth-witness: rare "you've grown since we met" cue. Built
        # every turn (the provider consumes a watermark) but almost always
        # empty — a finding surfaces at most once every couple of weeks.
        # Watermark-gated, independent of the gap-return family.
        growth_witness_block = ""
        if getattr(self, "_growth_witness_provider", None) is not None:
            with _timed_phase(provider_ms, "growth_witness"):
                try:
                    growth_witness_block = (
                        self._growth_witness_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("growth_witness", exc)
                    growth_witness_block = ""

        # K71 self-callback: rare "close the loop on my own past" cue.
        # Built every turn (consumes a watermark) but almost always empty.
        # Watermark-gated, independent of the gap-return family.
        self_callback_block = ""
        if getattr(self, "_self_callback_provider", None) is not None:
            with _timed_phase(provider_ms, "self_callback"):
                try:
                    self_callback_block = (
                        self._self_callback_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("self_callback", exc)
                    self_callback_block = ""

        # K96 second thought: a loose end from earlier in this conversation
        # that the post-reply think pass wrote down. Takes the live message
        # because the pool holds the row while relevance decides whether
        # this is the turn for it.
        second_thought_block = ""
        if getattr(self, "_second_thought_provider", None) is not None:
            with _timed_phase(provider_ms, "second_thought"):
                try:
                    second_thought_block = (
                        self._second_thought_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("second_thought", exc)
                    second_thought_block = ""

        delivery_provenance_block = ""
        if getattr(self, "_delivery_provenance_provider", None) is not None:
            try:
                delivery_provenance_block = self._delivery_provenance_provider() or ""
            except Exception:
                log.debug("delivery_provenance provider raised", exc_info=True)

        interest_continuation_block = ""
        calendar_anticipation_block = ""
        if self._calendar_anticipation_provider is not None:
            calendar_anticipation_block = _safe_provider(
                lambda: self._calendar_anticipation_provider(user_text),
                timing_sink=provider_ms, timing_name="calendar_anticipation",
            )
        if getattr(self, "_interest_continuation_provider", None) is not None:
            with _timed_phase(provider_ms, "interest_continuation"):
                try:
                    interest_continuation_block = (
                        self._interest_continuation_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("interest_continuation", exc)

        # L14 aspiration momentum: occasional "check in on where they're
        # heading" cue. Built every turn (consumes a watermark) but almost
        # always empty. Watermark-gated, sibling of growth_witness.
        aspiration_momentum_block = ""
        if getattr(self, "_aspiration_momentum_provider", None) is not None:
            with _timed_phase(provider_ms, "aspiration_momentum"):
                try:
                    aspiration_momentum_block = (
                        self._aspiration_momentum_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("aspiration_momentum", exc)
                    aspiration_momentum_block = ""

        # L12 tension cue: rare, gentle "a friction worth sitting with" beat
        # over an active tension (meta) concept. Built every turn (consumes a
        # watermark) but almost always empty. Sibling of aspiration_momentum.
        tension_block = ""
        if getattr(self, "_tension_provider", None) is not None:
            with _timed_phase(provider_ms, "tension"):
                try:
                    tension_block = self._tension_provider() or ""
                except Exception as exc:
                    provider_ms.failed("tension", exc)
                    tension_block = ""

        # K72 wellbeing concern: rare, hard-gated "you doing okay?" cue.
        # Built every turn (consumes a watermark) but almost always empty.
        wellbeing_concern_block = ""
        if getattr(self, "_wellbeing_concern_provider", None) is not None:
            with _timed_phase(provider_ms, "wellbeing_concern"):
                try:
                    wellbeing_concern_block = (
                        self._wellbeing_concern_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("wellbeing_concern", exc)
                    wellbeing_concern_block = ""

        # C6 Level-3 companion intake: one optional notice of what he's
        # doing on the machine. Built every turn (claims a pool row) but
        # empty unless a Level-2 reading armed a cue. Not a gap cue.
        companion_activity_block = ""
        if getattr(self, "_companion_activity_provider", None) is not None:
            with _timed_phase(provider_ms, "companion_activity"):
                try:
                    companion_activity_block = (
                        self._companion_activity_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("companion_activity", exc)
                    companion_activity_block = ""

        # K73 shared ritual: warm "this has become our thing" beat.
        # Built every turn (consumes a cooldown/ack flag) but rare.
        shared_ritual_block = ""
        if getattr(self, "_shared_ritual_provider", None) is not None:
            with _timed_phase(provider_ms, "shared_ritual"):
                try:
                    shared_ritual_block = (
                        self._shared_ritual_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("shared_ritual", exc)
                    shared_ritual_block = ""

        # K80 inside-joke birth: "that line just became a bit". One-shot
        # (the provider clears the slot on read); the phrase-sized
        # sibling of the K73 ritual beat.
        inside_joke_block = ""
        if getattr(self, "_inside_joke_provider", None) is not None:
            with _timed_phase(provider_ms, "inside_joke"):
                try:
                    inside_joke_block = self._inside_joke_provider() or ""
                except Exception as exc:
                    provider_ms.failed("inside_joke", exc)
                    inside_joke_block = ""

        # K-time3 upcoming-horizon: pre-resolved future relative times for
        # plans due within the horizon window. Time-anchored (not gap-gated),
        # independent of the _gap_cue_surfaced family.
        upcoming_horizon_block = ""
        if getattr(self, "_upcoming_horizon_provider", None) is not None:
            with _timed_phase(provider_ms, "upcoming_horizon"):
                try:
                    upcoming_horizon_block = (
                        self._upcoming_horizon_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("upcoming_horizon", exc)
                    upcoming_horizon_block = ""

        # J10 appreciation beat. Rare (long cooldown), specific, anchored
        # to a recent positive shared moment. Volatile one-shot so it
        # lives in T6 with the gap family rather than T1 — when it fires
        # it shouldn't bust the stable prefix.
        appreciation_block = ""
        if getattr(self, "_appreciation_provider", None) is not None:
            with _timed_phase(provider_ms, "appreciation"):
                try:
                    appreciation_block = self._appreciation_provider() or ""
                except Exception as exc:
                    provider_ms.failed("appreciation", exc)
                    appreciation_block = ""

        # J9 reciprocal vulnerability. user_text provider so the low-mood
        # suppression reads the live message. Rare (long cooldown),
        # stage/trust/K15-budget gated.
        reciprocal_vulnerability_block = ""
        if getattr(self, "_reciprocal_vulnerability_provider", None) is not None:
            with _timed_phase(provider_ms, "reciprocal_vulnerability"):
                try:
                    reciprocal_vulnerability_block = (
                        self._reciprocal_vulnerability_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("reciprocal_vulnerability", exc)
                    reciprocal_vulnerability_block = ""

        # K5 mood-shell tilt. Stateless: derives a one-line emotional
        # directive from current affect + relationship axes + pending
        # moments every turn, returns "" when nothing is notable. NOT
        # gated on aggressive mode (a tonal cue is exactly what
        # aggressive mode wants to keep). Part of the K16 ``replace``
        # suppression set so a unified grounding line doesn't fight
        # with the mood-shell line.
        mood_shell_block = ""
        if getattr(self, "_mood_shell_provider", None) is not None:
            with _timed_phase(provider_ms, "mood_shell"):
                try:
                    mood_shell_block = self._mood_shell_provider() or ""
                except Exception as exc:
                    provider_ms.failed("mood_shell", exc)
                    mood_shell_block = ""

        # J12: closeness-ceiling consent cue + "follow his pace" nudge.
        # A standing register directive; built every turn because the
        # stored user-pace EMA mutates after each reply.
        intimacy_pacing_block = ""
        if getattr(self, "_intimacy_pacing_provider", None) is not None:
            with _timed_phase(provider_ms, "intimacy_pacing"):
                try:
                    intimacy_pacing_block = (
                        self._intimacy_pacing_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("intimacy_pacing", exc)
                    intimacy_pacing_block = ""

        # K57: directed emotion episode. Takes ``user_text`` for the
        # acknowledgment pass; NOT gated on aggressive mode (a live
        # episode is a register directive — exactly what a tight
        # budget should keep — and the provider consumes one-shot
        # thaw state, so skipping the call could lose the melt beat).
        emotion_episode_block = ""
        if self._emotion_episode_provider is not None:
            with _timed_phase(provider_ms, "emotion_episode"):
                try:
                    emotion_episode_block = (
                        self._emotion_episode_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("emotion_episode", exc)
                    emotion_episode_block = ""

        # K6: per-turn surprise/novelty signal. Same shape as the F2
        # knowledge-gap provider (takes ``user_text``), since the
        # detector scores the live utterance against a rolling
        # centroid. Returns "" on silent / warmup / cooldown turns,
        # which is the common case.
        novelty_block = ""
        if not aggressive and self._novelty_provider is not None:
            with _timed_phase(provider_ms, "novelty"):
                try:
                    novelty_block = self._novelty_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("novelty", exc)
                    novelty_block = ""

        # K18: topic-stagnation signal. Sibling of K6 above and runs
        # immediately after, so the stagnation detector can read the
        # just-populated ``last_distance``/``last_band`` off the
        # ``NoveltyDetector`` to decide whether to fire (and whether
        # to enter post-novelty suppression). Same provider shape
        # (takes ``user_text`` for symmetry, though the streak
        # detector itself doesn't read it). Returns "" on the common
        # silent / warmup / cooldown / suppressed turn.
        stagnation_block = ""
        if not aggressive and self._stagnation_provider is not None:
            with _timed_phase(provider_ms, "stagnation"):
                try:
                    stagnation_block = self._stagnation_provider(user_text) or ""
                except Exception as exc:
                    provider_ms.failed("stagnation", exc)
                    stagnation_block = ""

        # Anti-rut layer: AikoStylePatternTracker. Watches Aiko's
        # *own* recent assistant turns and emits an opener / question
        # / length "Heads-up" cue when she ruts. No args -- the
        # post-turn pipeline already fed the previous reply's
        # stripped text into the tracker. Same dropping discipline
        # as K6/K18 (aggressive mode skips it).
        style_pattern_block = ""
        if not aggressive and self._style_pattern_provider is not None:
            with _timed_phase(provider_ms, "style_pattern"):
                try:
                    style_pattern_block = self._style_pattern_provider() or ""
                except Exception as exc:
                    provider_ms.failed("style_pattern", exc)
                    style_pattern_block = ""

        # K47: question/share balance share-first cue. Sibling of the
        # anti-rut style_pattern cue; surfaces while the proactive
        # question/share gate is armed (paired with suppression of the
        # question-pushing providers). Dropped in aggressive mode.
        question_balance_block = ""
        if not aggressive and self._question_balance_provider is not None:
            with _timed_phase(provider_ms, "question_balance"):
                try:
                    question_balance_block = (
                        self._question_balance_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("question_balance", exc)
                    question_balance_block = ""

        # K48: tease-rhythm banter-budget cue. Sibling of the anti-rut /
        # share-first cues; one-shot, armed post-turn. Dropped in
        # aggressive mode.
        tease_rhythm_block = ""
        if not aggressive and self._tease_rhythm_provider is not None:
            with _timed_phase(provider_ms, "tease_rhythm"):
                try:
                    tease_rhythm_block = self._tease_rhythm_provider() or ""
                except Exception as exc:
                    provider_ms.failed("tease_rhythm", exc)
                    tease_rhythm_block = ""
        play_shift = possible_play_shift(
            user_text, history_msgs, tease_cue=bool(tease_rhythm_block),
        )
        if play_shift:
            # The one-shot verdict describes the earlier tease. Don't ask for another
            # jab before the current message has been interpreted.
            tease_rhythm_block = ""

        # K30: self-noticing cues. Sibling of ``style_pattern`` (same
        # persona block, same anti-narration rules) -- fans three
        # sub-detectors (agreement streak / flat affect / repeated
        # thought) into one Heads-up cluster. Sits right after the
        # opener / question / length cues so all of Aiko's "patterns
        # I'm in" beats render together. Dropped in aggressive mode
        # like the rest of the rut cluster -- the budget gets the
        # user's message back when context is tight.
        self_noticing_block = ""
        if not aggressive and self._self_noticing_provider is not None:
            with _timed_phase(provider_ms, "self_noticing"):
                try:
                    self_noticing_block = self._self_noticing_provider() or ""
                except Exception as exc:
                    provider_ms.failed("self_noticing", exc)
                    self_noticing_block = ""

        # K15: self-disclosure / vulnerability budget cue. One-line
        # pacing nudge ("you've shared a lot of softness recently --
        # let yourself stay surface this turn unless a moment really
        # earns it"). Soft enforcement: the persona block teaches
        # Aiko to read the cue but allows real moments to override.
        # NOT dropped under ``aggressive=True`` -- a tight budget is
        # exactly when an over-cap warning matters most (long replies
        # compound over-disclosure). NOT in the K16 grounding-line
        # suppression matrix because it's a pacing cue, not an
        # ambient grounding block.
        vulnerability_budget_block = ""
        if self._vulnerability_budget_provider is not None:
            with _timed_phase(provider_ms, "vulnerability_budget"):
                try:
                    vulnerability_budget_block = (
                        self._vulnerability_budget_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("vulnerability_budget", exc)
                    vulnerability_budget_block = ""

        # The provider drains once even if a later budget pass drops the block.
        user_reactions_block = ""
        if self._user_reactions_provider is not None:
            with _timed_phase(provider_ms, "user_reactions"):
                try:
                    user_reactions_block = (
                        self._user_reactions_provider(session_key, history_msgs) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("user_reactions", exc)
                    user_reactions_block = ""

        # Brain-orchestration chunk 6: running-tasks state block.
        # Sibling of the task_cues_block below. State first
        # (what's still working), deltas after (what just finished
        # or is blocked). Empty string is the common case (no
        # tasks running) — typical turn pays a single dict lookup.
        running_tasks_block = ""
        if self._running_tasks_provider is not None:
            with _timed_phase(provider_ms, "running_tasks"):
                try:
                    running_tasks_block = (
                        self._running_tasks_provider() or ""
                    )
                except Exception as exc:
                    provider_ms.failed("running_tasks", exc)
                    running_tasks_block = ""

        # Brain-orchestration chunk 5: parked task cues. The
        # provider drains :class:`TaskCueStore` (cancelling any
        # pending escalation in the process so a cue that surfaces
        # naturally doesn't also escalate) and returns a multi-line
        # T6 block. Empty string is the common case (no tasks
        # parked) — every other turn this is a one-line provider
        # cost. The provider itself owns the rendering, so
        # ``assemble_with_budget`` just shuttles the string through.
        task_cues_block = ""
        if self._task_cues_provider is not None:
            with _timed_phase(provider_ms, "task_cues"):
                try:
                    task_cues_block = self._task_cues_provider() or ""
                except Exception as exc:
                    provider_ms.failed("task_cues", exc)
                    task_cues_block = ""

        # D2 Part B — in-chat attachment turn hint. One line listing the
        # files the user attached to this turn's message + a nudge to
        # act on them via ``start_workflow``. Silent when nothing's
        # attached.
        attachments_block = ""
        if self._attachments_provider is not None:
            with _timed_phase(provider_ms, "attachments"):
                try:
                    attachments_block = self._attachments_provider() or ""
                except Exception as exc:
                    provider_ms.failed("attachments", exc)
                    attachments_block = ""

        # H25 — what she saw in an image shared this turn. The vision
        # pass has already run synchronously by the time assembly starts,
        # so this provider is a pure read of the stashed result.
        seen_image_block = ""
        if self._seen_image_provider is not None:
            with _timed_phase(provider_ms, "seen_image"):
                try:
                    seen_image_block = self._seen_image_provider() or ""
                except Exception as exc:
                    provider_ms.failed("seen_image", exc)
                    seen_image_block = ""

        # K13: stylometric mirror. One short "How Jacob writes lately"
        # line that shapes Aiko's register across days. Unlike the
        # K6/K18/anti-rut cues this block is intentionally NOT gated
        # on ``aggressive`` -- if the budget is tight, register is
        # still the first thing we want to preserve. The provider
        # already returns "" during warmup or when every axis is
        # default, so the line costs zero on the common new-user /
        # neutral-register turn.
        style_signal_block = ""
        if self._style_signal_provider is not None:
            with _timed_phase(provider_ms, "style_signal"):
                try:
                    style_signal_block = self._style_signal_provider() or ""
                except Exception as exc:
                    provider_ms.failed("style_signal", exc)
                    style_signal_block = ""

        curiosity_seeds_block = ""

        # H17: a thought from Aiko's own idle life ("while I was reading
        # earlier I started wondering ..."). Same aggressive-mode posture
        # as the curiosity seeds. Empty until an idle beat produced a seed.
        idle_seeds_block = ""
        if not aggressive and self._idle_seeds_provider is not None:
            idle_seeds_block = _safe_provider(
                self._idle_seeds_provider,
                timing_sink=provider_ms,
                timing_name="idle_seeds",
            )

        # K55: thread-ownership evaluation. NOT gated on aggressive
        # mode — the provider consumes one-shot state (the opened
        # thread), so skipping the call would silently lose the
        # single granted return; it renders rarely (only on a pivot
        # away from a thread Aiko opened in the previous turn).
        thread_ownership_block = ""
        if self._thread_ownership_provider is not None:
            with _timed_phase(provider_ms, "thread_ownership"):
                try:
                    thread_ownership_block = (
                        self._thread_ownership_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("thread_ownership", exc)
                    thread_ownership_block = ""

        # K52: wants ledger. Same aggressive-mode posture as the
        # curiosity seeds — a tight budget should focus on the
        # user's message, not on Aiko's agenda.
        wants_block = ""
        if not aggressive and self._wants_provider is not None:
            wants_block = _safe_provider(
                self._wants_provider,
                timing_sink=provider_ms,
                timing_name="wants",
            )

        # K54: topic appetite. Same aggressive-mode posture as the
        # wants block (it's a permission slip, not a directive), and
        # it must run after the wants provider so the ledger is
        # matured for this turn, and after the K18 stagnation
        # provider so ``last_mean`` reflects the live conversation.
        topic_appetite_block = ""
        if not aggressive and self._topic_appetite_provider is not None:
            topic_appetite_block = _safe_provider(
                self._topic_appetite_provider,
                timing_sink=provider_ms,
                timing_name="topic_appetite",
            )

        # K85e: pursuit lean. Runs before taste and shares its
        # once-per-conversation latch, so on a quiet turn where both could
        # fire only this one does — a subject of her own beats a shared
        # one, which is the whole point of the K85 family.
        pursuit_lean_block = ""
        if not aggressive and self._pursuit_lean_provider is not None:
            pursuit_lean_block = _safe_provider(
                self._pursuit_lean_provider,
                timing_sink=provider_ms,
                timing_name="pursuit_lean",
            )

        # K81: taste lean. Same posture as topic_appetite — a lull-gated
        # permission slip (not a directive), no-arg, dropped under aggressive,
        # and run after the stagnation provider so ``last_mean`` reflects the
        # live conversation.
        taste_lean_block = ""
        if not aggressive and self._taste_lean_provider is not None:
            taste_lean_block = _safe_provider(
                self._taste_lean_provider,
                timing_sink=provider_ms,
                timing_name="taste_lean",
            )

        conduct_notice_block = ""
        if not aggressive and self._conduct_notice_provider is not None:
            conduct_notice_block = _safe_provider(
                self._conduct_notice_provider,
                timing_sink=provider_ms,
                timing_name="conduct_notice",
            )

        # L17e: "my read on this has changed". Takes ``user_text`` for the
        # lexical live-relevance check, and is dropped under aggressive --
        # a belief revision volunteered while the budget is under pressure
        # is exactly the wrong moment for it.
        concept_learning_block = ""
        if not aggressive and self._concept_learning_provider is not None:
            with _timed_phase(provider_ms, "concept_learning"):
                try:
                    concept_learning_block = (
                        self._concept_learning_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("concept_learning", exc)
                    concept_learning_block = ""

        # K67: dormant-interest re-opener. Lull-gated (reads the K18 standing
        # reading, so it must run after the stagnation provider, like
        # topic_appetite above), no-arg, dropped under aggressive — a rare
        # nicety, not load-bearing context.
        dormant_interest_block = ""
        if not aggressive and self._dormant_interest_provider is not None:
            dormant_interest_block = _safe_provider(
                self._dormant_interest_provider,
                timing_sink=provider_ms,
                timing_name="dormant_interest",
            )

        # K59: tease-ledger collection opportunity. Same posture as
        # wants / topic_appetite — a permission slip, dropped under
        # aggressive (the provider only stamps offered/cooldown when
        # it actually fires, so a skipped call loses nothing).
        tease_ledger_block = ""
        if not aggressive and self._tease_ledger_provider is not None:
            tease_ledger_block = _safe_provider(
                self._tease_ledger_provider,
                timing_sink=provider_ms,
                timing_name="tease_ledger",
            )

        # K53: initiative directive. NOT gated on aggressive mode —
        # the director's counter advances on every evaluated turn, so
        # dropping the call here would silently lose a scheduled
        # beat; the provider itself fires rarely (cadence + gates).
        initiative_block = ""
        if not sleep_state_block and self._initiative_provider is not None:
            with _timed_phase(provider_ms, "initiative"):
                try:
                    initiative_block = (
                        self._initiative_provider(user_text) or ""
                    )
                except Exception as exc:
                    provider_ms.failed("initiative", exc)
                    initiative_block = ""

        # K16: unified ambient grounding line. Always built (the
        # provider itself short-circuits to ``""`` when the mode is
        # ``off``); the suppression of the granular ambient blocks
        # happens just below this block. Timing lands in the same
        # ``provider_ms`` dict as every other provider so MCP
        # ``get_last_response_detail`` can attribute the cost.
        grounding_block = ""
        if not aggressive and self._grounding_line_provider is not None:
            grounding_block = _safe_provider(
                self._grounding_line_provider,
                timing_sink=provider_ms, timing_name="grounding_line",
            )
        # Suppression matrix (see AgentSettings.grounding_line_mode):
        #   off     -> grounding_block already "" via the provider; no
        #              granular suppression.
        #   split   -> drop {circadian, ambient_noise, world, activity,
        #              weather}.
        #   replace -> drop {circadian, ambient_noise, affect, mood
        #              hint, relationship, user_state, world, activity,
        #              weather}.
        # Anniversary, profile, pajama, knowledge_gaps, belief_gaps,
        # novelty, stagnation, agenda, axes, petname, vocal_tone,
        # catchphrase, narrative, arc, day_color are NEVER suppressed —
        # they each carry data that fusing dilutes. K27 day_color is
        # explicitly a trend/phase block (slow daily under-current),
        # not a situational block, so it survives both modes.
        grounding_mode = self._grounding_line_mode
        if grounding_block and grounding_mode in ("split", "replace"):
            circadian_block = ""
            ambient_noise_block = ""
            world_block = ""
            activity_block = ""
            weather_block = ""
            if grounding_mode == "replace":
                affect_block = ""
                mood_hint = ""
                relationship_block = ""
                user_state_block = ""
                # K5 mood-shell folds affect colour into a single tonal
                # line, which is exactly what the K16 unified grounding
                # line replaces. Drop it in ``replace`` mode so the two
                # don't double-up; keep it in ``split`` because the
                # mood-shell line lives in the "trend / phase" cluster
                # that ``split`` preserves.
                mood_shell_block = ""

        # K51 — cue-register rotation. Every producer emits the literal
        # ``Heads-up: ...`` (single audit point); here, at the last
        # moment before layout, the prefix is rotated across a few
        # register shapes keyed on a per-turn seed + running ordinal so
        # two cues in one prompt never share a shape. The seed is
        # derived from (user_text, history length) — deterministic
        # across the tool pass and streaming pass of the same turn, no
        # clock, no RNG. All rotated blocks live in the uncached T5/T6
        # tail, so this has zero prompt-cache impact. The shared-prefix
        # lint runs regardless of the toggle to catch future template
        # regressions.
        cue_block_names = (
            "mood_inertia_block",
            "clarification_block",
            "calibration_block",
            "rupture_block",
            "self_correction_block",
            "dropped_topic_block",
            "user_correction_block",
            "fact_reversal_block",
            "promise_followthrough_block",
            "misattunement_block",
            "opinion_injection_block",
            "boundary_clash_block",
            "stance_persistence_block",
            "inside_joke_block",
            "novelty_block",
            "stagnation_block",
            "style_pattern_block",
            "question_balance_block",
            "tease_rhythm_block",
            "self_noticing_block",
            "user_reactions_block",
        )
        cue_blocks = {
            "mood_inertia_block": mood_inertia_block,
            "clarification_block": clarification_block,
            "calibration_block": calibration_block,
            "rupture_block": rupture_block,
            "self_correction_block": self_correction_block,
            "dropped_topic_block": dropped_topic_block,
            "user_correction_block": user_correction_block,
            "fact_reversal_block": fact_reversal_block,
            "promise_followthrough_block": promise_followthrough_block,
            "misattunement_block": misattunement_block,
            "opinion_injection_block": opinion_injection_block,
            "boundary_clash_block": boundary_clash_block,
            "stance_persistence_block": stance_persistence_block,
            "inside_joke_block": inside_joke_block,
            "novelty_block": novelty_block,
            "stagnation_block": stagnation_block,
            "style_pattern_block": style_pattern_block,
            "question_balance_block": question_balance_block,
            "tease_rhythm_block": tease_rhythm_block,
            "self_noticing_block": self_noticing_block,
            "user_reactions_block": user_reactions_block,
        }
        if self._cue_rotation_enabled:
            attempt = current_attempt.get()
            seed = cue_register.turn_seed(user_text, len(history_msgs))
            ordinal = 0
            for name in cue_block_names:
                block = cue_blocks[name]
                if not block:
                    continue
                lines = cue_register.count_cue_lines(block)
                if lines == 0:
                    continue
                cue_blocks[name] = cue_register.rotate_cue_prefix(
                    block, seed=seed, ordinal=ordinal,
                )
                if attempt is not None:
                    attempt.record_transformation(name, block, cue_blocks[name])
                ordinal += lines
            mood_inertia_block = cue_blocks["mood_inertia_block"]
            clarification_block = cue_blocks["clarification_block"]
            calibration_block = cue_blocks["calibration_block"]
            rupture_block = cue_blocks["rupture_block"]
            self_correction_block = cue_blocks["self_correction_block"]
            dropped_topic_block = cue_blocks["dropped_topic_block"]
            user_correction_block = cue_blocks["user_correction_block"]
            fact_reversal_block = cue_blocks["fact_reversal_block"]
            promise_followthrough_block = cue_blocks[
                "promise_followthrough_block"
            ]
            misattunement_block = cue_blocks["misattunement_block"]
            opinion_injection_block = cue_blocks["opinion_injection_block"]
            boundary_clash_block = cue_blocks["boundary_clash_block"]
            stance_persistence_block = cue_blocks["stance_persistence_block"]
            inside_joke_block = cue_blocks["inside_joke_block"]
            novelty_block = cue_blocks["novelty_block"]
            stagnation_block = cue_blocks["stagnation_block"]
            style_pattern_block = cue_blocks["style_pattern_block"]
            question_balance_block = cue_blocks["question_balance_block"]
            tease_rhythm_block = cue_blocks["tease_rhythm_block"]
            self_noticing_block = cue_blocks["self_noticing_block"]
            user_reactions_block = cue_blocks["user_reactions_block"]
        offenders = cue_register.lint_shared_prefixes(
            list(cue_blocks.values()),
        )
        for prefix, count in offenders:
            log.info("cue-lint: prefix=%r count=%d", prefix, count)

        # Layout follows the prompt-cache prefix-stability ladder (see
        # ``_PROMPT_BLOCK_TIERS`` near the top of the file and
        # ``docs/prompt-caching.md``). Strictly: T0 stable -> T6
        # per-turn detectors. Within each tier the existing behavioural
        # cluster comments still apply (e.g. K28 turning_over must
        # follow K14 absence_curiosity — both T6).
        system_parts: list[str] = []
        # How many leading ``system_parts`` entries are byte-stable turn
        # over turn: persona + the constant grammar addenda, and nothing
        # after. This is where the explicit cache breakpoint goes, so it
        # deliberately stops short of ``profile_block`` — which is filed
        # under T0 but measured moving on 30% of turns.
        # ── T0: STABLE ────────────────────────────────────────────────
        # Persona + grammar addenda + narrative + profile +
        # petname + catchphrase. THIS IS THE CACHE PREFIX — adding any
        # per-turn content above this point invalidates the prefix and
        # collapses the OpenAI cache hit-rate to ~0.
        overlay_grammar_block = outfit_grammar_block = motion_grammar_block = ""
        if persona:
            system_parts.append(persona)
            # Phase 1c: speech grammar addendum sits immediately after the
            # persona so the model picks up the [[laugh]] / [[sigh]] /
            # [[gasp]] / [[hum]] grammar without us editing the
            # user-customisable persona file. Constant cost; under 60
            # tokens.
            speech_grammar_addendum = build_speech_grammar_addendum(
                self._resolve_user_display_name(),
            )
            system_parts.append(speech_grammar_addendum)
            capabilities: dict[str, bool] | None = None
            if self._avatar_capabilities_provider is not None:
                try:
                    capabilities = self._avatar_capabilities_provider()
                except Exception as exc:
                    provider_ms.failed("avatar_capabilities", exc)
            overlay_grammar_block = _build_overlay_grammar_addendum(capabilities)
            outfit_grammar_block = _build_outfit_grammar_addendum(capabilities)
            motion_names: list[str] = []
            if self._motion_names_provider is not None:
                try:
                    motion_names = list(self._motion_names_provider() or [])
                except Exception as exc:
                    provider_ms.failed("motion_names", exc)
            motion_grammar_block = _build_motion_grammar_addendum(motion_names)
            if overlay_grammar_block:
                system_parts.append(overlay_grammar_block)
            if outfit_grammar_block:
                system_parts.append(outfit_grammar_block)
            if motion_grammar_block:
                system_parts.append(motion_grammar_block)
            # K31 soft physicality: ``[[touch:KIND]]`` grammar. Lands
            # in the same cluster as the other tag grammars so the
            # LLM reads the full stage-direction vocabulary together.
            # Delivery checks the enabled setting and current boundaries.
            touch_grammar_addendum = _TOUCH_GRAMMAR_ADDENDUM
            system_parts.append(touch_grammar_addendum)
            # L18b: bridge the fixed talk-style defaults above to the
            # learned communication_style / boundary lines that surface at
            # T3. Constant text -> stays in the cache prefix; self-gating
            # wording -> inert on turns where nothing surfaces.
            learned_style_addendum = build_learned_style_addendum(
                self._resolve_user_display_name(),
            )
            system_parts.append(learned_style_addendum)
        clarification_guidance = CLARIFICATION_GUIDANCE
        system_parts.append(clarification_guidance)
        stable_head_parts = len(system_parts)
        if profile_block:
            system_parts.append(profile_block)
        if petname_block:
            system_parts.append(petname_block)
        # K9 catchphrases live in T0: they're an extracted-from-history
        # stable user fact ("Jacob says 'lol no'") that only mutates
        # when the catchphrase miner runs (hourly idle worker). Sits
        # next to petname because both encode "how this person talks".
        if catchphrase_block:
            system_parts.append(catchphrase_block)
        # K26: the phrases of his she's picked up. Right after the running
        # jokes — same "how the two of them talk" cluster — and just as
        # stable: it only changes when the voice-adoption worker promotes
        # or retires one, which is a matter of weeks.
        if voice_adoption_block:
            system_parts.append(voice_adoption_block)
        # Configuration-stable availability and provenance, not a speaking cue.
        diary_awareness_block = _safe_provider(self._diary_awareness_provider)
        if diary_awareness_block:
            system_parts.append(diary_awareness_block)
        # Capability grammar only: this supplies no topic or stance offer.
        memory_awareness_block = _safe_provider(self._memory_awareness_provider)
        if memory_awareness_block:
            system_parts.append(memory_awareness_block)
        # Second cache breakpoint. Measured: T0's tail (profile / petname /
        # catchphrase / voice-adoption) holds still on 72% of turns, so
        # marking here catches ~3.2k chars the head mark cannot -- and on
        # the other 28% the head mark still matches exactly as before.
        t0_end_parts = len(system_parts)

        # ── T1: SEMI-STABLE (per-arc / per-day) ──────────────────────
        # Relationship / axes / arc / agenda / goals / day_color /
        # anniversary. Changes a few times a day at most.
        if relationship_block:
            system_parts.append(relationship_block)
        # Milestone + axes sit right after the relationship block so the
        # "how do we know each other" pieces cluster together in the
        # system prompt. Anniversary used to lead this group and now
        # renders down in T6 -- see the ladder note there.
        if milestone_block:
            system_parts.append(milestone_block)
        if axes_block:
            system_parts.append(axes_block)
        if arc_block:
            system_parts.append(arc_block)
        if agenda_block:
            system_parts.append(agenda_block)
        if goals_block:
            # K1: "Aiko's quiet long-term goals." One short bullet
            # block listing 1-3 active goals plus the latest progress
            # note when there's room. Lands immediately after agenda
            # so the "things Aiko is carrying" cluster reads as
            # "follow-ups for you (agenda) -> what she's been
            # working on herself (goals)". Empty until the worker
            # bootstrap or a manual write seeds the ring; dropped
            # in aggressive mode alongside agenda.
            system_parts.append(goals_block)
        # F10e interest_map_block + L5 concept_block used to land here (T1);
        # both are now folded into the T3 ``relevant_context`` region so they
        # are turn-relevance scored and share the unified budget. Removing
        # them from T1 also makes the T0-T2 cache prefix more stable.
        if coactivation_block:
            # L4: the topics that keep co-firing in the same conversations
            # (+ one gone quiet), a hedged "current mode" read. Lands right
            # after the goals block (the F10e interest_map / L5 concept blocks
            # that used to sit here moved to the T3 relevant_context region).
            # Dropped in aggressive mode alongside its siblings;
            # empty until a clear co-activation mode exists off a mature
            # graph.
            system_parts.append(coactivation_block)
        if day_color_block:
            # K27 -- daily personality colour. Trend/phase block (slow
            # daily under-current), not a situational block, so it
            # survives K16 ``split``/``replace``. Lives in T1 because
            # the kv_meta row only flips at local midnight.
            system_parts.append(day_color_block)
        # ── T2: SUMMARY (compaction-only) ────────────────────────────
        # Only mutates when SummaryWorker collapses old history into a
        # new summary row. Stable across consecutive turns until the
        # next compaction event, so it caches for the whole arc.
        if continuity_block:
            system_parts.append(continuity_block)
        if summary_text:
            system_parts.append(summary_text)
        if thread_note_text:
            system_parts.append(thread_note_text)

        # ── T3: RELEVANT CONTEXT (unified budget) ─────────────────────
        # Per-turn retrieval but topic-stable: the same surfaced memories /
        # clusters / concepts often repeat on consecutive turns within one
        # thread, so this layer caches well in practice. The region text is
        # built + inserted at THIS index in the budget block below, once the
        # rest of the system base is known (so its budget is reserved before
        # history).
        t3_insert_index = len(system_parts)

        # ── T4: AMBIENT AWARENESS ────────────────────────────────────
        # Hourly to per-turn changes (clock, posture, foreground app).
        # K16: unified ambient grounding line. Lands at the head of the
        # ambient cluster so the LLM reads "where we are right now"
        # before the granular ambient cues. Empty in mode ``off``;
        # non-empty in ``replace`` and ``split`` (the granular blocks
        # are then suppressed by the matrix applied above when this
        # block rendered). The mode gate is defensive: even if a
        # provider misbehaves and returns text while the mode is
        # ``off``, the assembler refuses to append.
        if grounding_block and grounding_mode in ("replace", "split"):
            system_parts.append(grounding_block)
        if ambient:
            system_parts.append(ambient)
        if circadian_block:
            system_parts.append(circadian_block)
        if pajama_block:
            # Pajama-aware cue lands right next to the circadian block
            # so the LLM sees both pieces of "what time is it / what
            # are you wearing" in one neighbourhood.
            system_parts.append(pajama_block)
        if ambient_noise_block:
            system_parts.append(ambient_noise_block)
        if world_block:
            system_parts.append(world_block)
        # Activity block lands right after world so the two
        # "ambient awareness" cues (where Aiko is, what the user is
        # doing) sit next to each other in the system prompt.
        if activity_block:
            system_parts.append(activity_block)
        # H11: real-world "shared sky" line lands right after the
        # where-Aiko-is / what-the-user-is-doing ambient cluster, so the
        # situational awareness blocks sit together.
        if weather_block:
            system_parts.append(weather_block)
        if hobby_block:
            # H19: standing "what she's been up to lately" line — clusters
            # with the ambient "what she's doing" cues but is a slow
            # multi-day trend (survives the grounding-line fusion).
            system_parts.append(hobby_block)
        if sensory_anchor_block:
            # K24: sensory anchor sits right after the ambient
            # awareness cluster (world + activity). The body beat
            # is texture on top of the room location -- it tells
            # Aiko "you could touch the {item}" while the world
            # block grounds where she is. Intentionally NOT added
            # to the K16 grounding-line suppression matrix above:
            # the fused grounding paragraph never mentions specific
            # items + verb classes, so the cue is always additive
            # rather than redundant.
            system_parts.append(sensory_anchor_block)

        # ── T5: AFFECT / STYLE (per-turn) ────────────────────────────
        # AffectState updates after every reply, so this whole cluster
        # is uncached on every turn — but it sits AFTER the stable
        # prefix so the cache covers everything up to here.
        if affect_block:
            system_parts.append(affect_block)
        if vitality_block:
            # K68: embodied-energy register cue (LOW/HIGH only). Sits
            # right after affect — the body-state counterpart to the
            # feeling. NOT dropped under aggressive (a low-battery body is
            # exactly when the terse-register cue matters) and NOT in the
            # K16 grounding-line suppression matrix (it's a delivery
            # mechanic, not ambient colour).
            system_parts.append(vitality_block)
        if mood_hint:
            system_parts.append(mood_hint)
        if mood_inertia_block:
            # K45: mood-inertia sits directly after the carryover hint —
            # both are reaction-shaping beats ("carry the mood" vs
            # "your face outran the feeling, let the words catch up").
            system_parts.append(mood_inertia_block)
        if mood_drift_block:
            # H3: slow multi-day/week reflective note, clustered with the
            # mood family. Surfaces rarely (once per finding).
            system_parts.append(mood_drift_block)
        if mood_shell_block:
            # K5 mood-shell tilt: one-line emotional directive (e.g.
            # "Lean affectionate and steady; let warmth show.") sits
            # right after affect/mood because it derives from the
            # axes + affect colour the assistant just read. Empty on
            # most turns (silenced unless something crosses the gate)
            # and dropped in K16 ``replace`` mode (the unified
            # grounding line subsumes it).
            system_parts.append(mood_shell_block)
        if intimacy_pacing_block:
            # J12: closeness-ceiling consent cap + "follow his pace"
            # nudge. Sits next to the mood-shell tilt as a standing
            # register directive. NOT dropped under aggressive and NOT
            # in the K16 suppression matrix — a contained boundary is a
            # consent cue, not ambient colour.
            system_parts.append(intimacy_pacing_block)
        if emotion_episode_block:
            # K57: the strongest directed-emotion episode (or its
            # one-shot thaw). Sits right after the mood-shell line —
            # it's the *objectful* sibling of that objectless tonal
            # tilt, and the strongest register directive in T5.
            system_parts.append(emotion_episode_block)
        if style_signal_block:
            # K13: "How Jacob writes lately: terse, casual, asks back
            # often." NOT gated on aggressive (register shaping is a
            # budget priority). Empty during warmup or when every
            # axis is default. Sits in T5 because the style tracker
            # updates after every user turn (axes drift per message).
            system_parts.append(style_signal_block)
        if user_state_block:
            system_parts.append(user_state_block)
        if vocal_tone_block:
            system_parts.append(vocal_tone_block)

        # ── T6: DETECTORS (per-turn, live ``user_text``-dependent) ───
        # The freshest cues the LLM reads before the user message.
        # Almost always change turn-to-turn. WITHIN this tier the
        # existing relative ordering preserves the behavioural
        # clusters (noticing cues / pacing cues / reaction cluster).
        if sleep_state_block:
            system_parts.append(sleep_state_block)
        if conversation_situation_block:
            system_parts.append(conversation_situation_block)
        if trusted_beliefs_block:
            # K2: query-dependent, temporary interpretations; context only,
            # offers no stance and does not request a question or topic change.
            system_parts.append(trusted_beliefs_block)
        if belief_gaps_block:
            # K2: surface up to two "your read on X doesn't match the
            # room" lines right alongside the knowledge-gap block.
            # Same "things on Aiko's mind" cluster -- belief gaps are
            # the affective sibling of knowledge gaps.
            system_parts.append(belief_gaps_block)
        if clarification_block:
            # K17: clarification-repair beats every other noticing cue
            # because it's the loudest signal in the room ("you missed
            # the point"). Goes right after belief_gaps so all the
            # "noticing cues" cluster together and lands above novelty
            # / stagnation / style_pattern -- if she missed the point
            # she should re-read first, react second.
            system_parts.append(clarification_block)
        if calibration_block:
            # K20: metacognitive calibration sits right after K17 in
            # the noticing-Jacob cluster. K17 = "you misread him";
            # K20 = "he doesn't trust your claim". Both steer the
            # next reply (clarification asks Aiko to re-read; K20
            # asks her to hedge), so they belong together.
            system_parts.append(calibration_block)
        if rupture_block:
            # K8: affect-rupture sits right after K17 so the "noticing
            # cues" cluster together at the top of the reaction-
            # shaping section. If both fire on the same turn (a
            # confused user whose mood also dropped), the
            # clarification cue tells Aiko what to fix while the
            # rupture cue tells her how to soften.
            system_parts.append(rupture_block)
        if self_correction_block:
            # K38: self-correction sits right after the rupture cue.
            # Both are one-shot post-turn detectors that steer this
            # turn's opening: rupture = "soften, his mood dipped",
            # self-correction = "own the slip you just made". Survives
            # aggressive mode -- an owed correction must land.
            system_parts.append(self_correction_block)
        if dropped_topic_block:
            # K82: dropped-topic sits right after the self-correction
            # cue. Both are one-shot "own what you missed" beats --
            # K38 for a slip in her own reply, K82 for an unanswered
            # point in his. Survives aggressive mode -- an owed
            # circle-back must land.
            system_parts.append(dropped_topic_block)
        if user_correction_block:
            # F13: owning a user correction sits right after the K38
            # self-correction cue. Both are one-shot "own what you got
            # wrong" beats -- K38 for a slip in her own reply, F13 for a
            # fact the user set straight. Survives aggressive mode: an
            # owed acknowledgment of a correction must land.
            system_parts.append(user_correction_block)
        if fact_reversal_block:
            # F14: owning a self-discovered reversal sits right after the
            # F13 user-correction cue, rounding out the "own what you got
            # wrong" trio -- K38 for a slip in her reply, F13 for a fact the
            # user set straight, F14 for one her own research reversed.
            # Survives aggressive mode: an owed acknowledgment must land.
            system_parts.append(fact_reversal_block)
        if promise_followthrough_block:
            # K43: promise follow-through sits right after the
            # self-correction cue — both are "own what you owe" beats
            # (slip you made vs loop you left open). One-shot: the
            # provider already cleared its kv slot, so this block must
            # land whenever it's non-empty.
            system_parts.append(promise_followthrough_block)
        if misattunement_block:
            # K23: subtle-misattunement sits in the same noticing-Jacob
            # cluster as K17/K20/K8. K17 = "you misread him"; K20 =
            # "he doesn't trust your claim"; K8 = "his mood dipped";
            # K23 = "he went quiet on you / pivoted away". All four
            # steer the next reply (re-read / hedge / soften / pull
            # back) and benefit from being in the same paragraph of
            # the prompt. NOT in the K16 suppression set -- the
            # fused grounding line never carries misattunement
            # signal, so K23 is purely additive on top.
            system_parts.append(misattunement_block)
        if implicit_need_block:
            # K69: response-mode steer (vent vs fix vs reassure vs
            # celebrate) sits right after misattunement -- both read the
            # live user turn and steer HOW to reply. NOT in the K16
            # suppression set (the grounding line carries no need signal).
            system_parts.append(implicit_need_block)
        if opinion_injection_block:
            # K29: stance-contradiction sits in the same "live read on
            # the user's turn" cluster as K8 / K17 / K23 -- they all
            # steer the next reply based on something that just
            # happened (mood dip / misread / pull-back / stored take
            # contradicts). Lands right after misattunement so the
            # "pull back" + "share your take" cues never appear in
            # opposite orders. NOT in the K16 suppression set: the
            # fused grounding line never carries stance signal so
            # K29 is purely additive on top.
            system_parts.append(opinion_injection_block)
        if boundary_clash_block:
            # L18c: boundary-vs-conversation clash sits next to the K29
            # stance cue -- both are live reads on the user's turn that
            # steer HOW to reply (share your take / hold a soft line). NOT
            # in the K16 suppression set: the fused grounding line carries
            # no boundary signal, so this is purely additive on top.
            system_parts.append(boundary_clash_block)
        if stance_persistence_block:
            # K46: "don't cave on taste pushback" lands right after the
            # K29 stance cue so the "share your take" + "hold your take"
            # beats read in order. Only one of the two fires on a given
            # turn (K29 on the contradiction, K46 on the mild push-back
            # a turn or two later), but pinning the order keeps the
            # cluster coherent. NOT in the K16 suppression set.
            system_parts.append(stance_persistence_block)
        if reconnection_block:
            # J5: leads the gap cluster — the warm "good to see you, it's
            # been a while" re-anchoring beat that colours the first reply
            # back after a long absence. Sits before the K14 welcome-back
            # curiosity so the greeting reads before the "what were you up
            # to" follow-ons.
            system_parts.append(reconnection_block)
        if session_clock_block:
            # K-time4: within-session time awareness (elapsed sitting +
            # notable mid-session pause). Sits with the gap cluster — it's
            # the "same conversation, but a while" sibling of reconnection.
            system_parts.append(session_clock_block)
        if absence_curiosity_block:
            # K14 typed-mode: "Jacob was away for a few hours before
            # this message" sits right next to the other reaction-
            # shaping cues so the welcome-back framing lives in the
            # same cluster as the rupture / clarification beats. Same
            # one-shot policy: appears exactly once per qualifying
            # gap.
            system_parts.append(absence_curiosity_block)
        if turning_over_block:
            # K28: "Turning over: between sessions you've been thinking
            # about ..." lands *immediately after* the K14 welcome-back
            # line. Order matters: the welcome-back framing must
            # precede the "and I was thinking about X" content for the
            # combined cue to read naturally on a 90 min - 4h gap
            # (where both K14 and K28 fire). One-shot, same as K14.
            system_parts.append(turning_over_block)
        if sleep_return_block:
            # H21: "While you were away you actually dozed off ..." sits
            # right after turning_over and before the away/forward cues.
            # The provider's _gap_cue_surfaced guard makes this win the
            # one-of slot on an overnight return. One-shot.
            system_parts.append(sleep_return_block)
        if caught_mid_activity_block:
            # H26: "you're in the middle of X right now" — the same gap
            # family, placed before K36 because it is the live reading of
            # the world state rather than a report about it. One-shot.
            system_parts.append(caught_mid_activity_block)
        if away_activities_block:
            # K36: "While you were away you ..." sits right after the H21
            # sleep_return block — all gap-return cues, but the provider's
            # _gap_cue_surfaced guard ensures only one actually renders
            # per return. One-shot.
            system_parts.append(away_activities_block)
        if forward_curiosity_block:
            # K34: "You've been wondering ..." sits right after the K36
            # away-activities block — the third gap-return cue. The
            # provider's _gap_cue_surfaced guard ensures only one of the
            # three renders per return. One-shot.
            system_parts.append(forward_curiosity_block)
        hypothesis_slot = len(system_parts)
        if concept_hypothesis_block:
            # L30b: "you've had this hunch and never checked it" — last of
            # the gap-cue family, and the only one that can also arrive on
            # topic rather than on a return.
            system_parts.append(concept_hypothesis_block)
        if follow_up_block:
            # FollowUpWorker cue: "their plan just happened, you can ask
            # how it went". Time-anchored, independent of the gap-cue
            # family, watermark-gated one-shot.
            system_parts.append(follow_up_block)
        growth_witness_slot = len(system_parts)
        system_parts.append(growth_witness_block)
        if self_callback_block:
            # K71: rare "close the loop on my own past" cue. Sits right
            # after the K70 growth-witness cue — both are watermark-gated
            # cue-producer surfaces (her continuity vs his growth).
            system_parts.append(self_callback_block)
        if aspiration_momentum_block:
            # L14: occasional "check in on where they're heading" cue over
            # an active aspiration. Sits with the growth_witness /
            # self_callback cue-producer family; watermark-gated one-shot.
            system_parts.append(aspiration_momentum_block)
        if wellbeing_concern_block:
            # K72: rare, hard-gated "you doing okay?" concern. Sits with
            # the growth_witness / self_callback cue-producer family;
            # watermark-gated one-shot. NOT in the K16 suppression set —
            # the grounding line carries no multi-day wellbeing signal.
            system_parts.append(wellbeing_concern_block)
        if shared_ritual_block:
            # K73: warm "this has become our thing" beat. Sits with the
            # cue-producer family; cooldown + acknowledged-flag gated
            # one-shot. NOT in the K16 suppression set.
            system_parts.append(shared_ritual_block)
        second_thought_slot = len(system_parts)
        if second_thought_block:
            # K96: a loose end from earlier in this same conversation, the
            # same instinct as self_callback at a much shorter range.
            # Stays immediately after shared_ritual (tests pin that
            # adjacency); companion_activity follows as its own surface.
            system_parts.append(second_thought_block)
        if companion_activity_block:
            # C6 Level-3: noticing what he's doing on the machine. Own
            # cue-producer surface; not in the gap mutex. After
            # second_thought so the pinned cue-family adjacencies stay.
            system_parts.append(companion_activity_block)
        interest_continuation_slot = len(system_parts)
        if interest_continuation_block:
            system_parts.append(interest_continuation_block)
        calendar_anticipation_slot = len(system_parts)
        if calendar_anticipation_block:
            system_parts.append(calendar_anticipation_block)
        if delivery_provenance_block:
            system_parts.append(delivery_provenance_block)
        if media_context_block:
            system_parts.append(media_context_block)
        # Relocated from T0/T1 by the P44 prefix-break measurements. Both
        # are volatile in practice despite reading as background: see the
        # note beside them in ``_PROMPT_BLOCK_TIERS``. The constant and
        # this cascade have to move together -- ``PromptLadderOrderTests``
        # enforces it, because ``lost_chars`` is computed by summing the
        # blocks at and after the break in ladder order.
        if anniversary_block:
            system_parts.append(anniversary_block)
        if narrative_block:
            system_parts.append(narrative_block)
        if inside_joke_block:
            # K80: the phrase-sized sibling of K73 — a bit that just
            # became theirs. Right after the ritual beat so both
            # "this is ours now" cues read as one thought.
            system_parts.append(inside_joke_block)
        tension_slot = len(system_parts)
        if tension_block:
            # L12: rare, gentle "a friction worth sitting with" observation
            # over an active tension (meta) concept. Sits with the cue-producer
            # family. This slot can yield to complete evidence about the same tension.
            system_parts.append(tension_block)
        if upcoming_horizon_block:
            # K-time3: "coming up ..." with the relative times pre-resolved.
            # Sits right after the follow_up cue — both are future-plan /
            # time-anchored surfaces. Cooldown + signature gated.
            system_parts.append(upcoming_horizon_block)
        if appreciation_block:
            # J10: rare specific gratitude anchored to a recent positive
            # shared moment. Cooldown + anti-repeat watermarked one-shot.
            system_parts.append(appreciation_block)
        if reciprocal_vulnerability_block:
            # J9: rare cue letting Aiko open up so the user can be the
            # supportive one. Suppressed when the user reads low-mood.
            system_parts.append(reciprocal_vulnerability_block)
        if novelty_block:
            # K6: surface the "Heads-up: Jacob just brought up
            # something new" line right after belief_gaps so reaction
            # cues cluster together and land before the knowledge_gap
            # "wondering about" bullet -- reacting beats wondering.
            system_parts.append(novelty_block)
        if stagnation_block:
            # K18: sibling of K6 -- "Heads-up: you've been circling
            # the same topic for a bit" sits immediately next to the
            # surprise cue so reaction-shaping context clusters
            # together. Empty on the common turn (suppressed by
            # warmup, cooldown, post-novelty window, or above-
            # threshold mean).
            system_parts.append(stagnation_block)
        if style_pattern_block:
            # Anti-rut layer: a "Heads-up: your last few replies have
            # all opened with..." / "...all ended on a question" /
            # "...have been running long" line. Sits next to the
            # K6/K18 cues since it's the same shape (a noticing cue
            # Aiko reads and silently corrects on this turn). Empty
            # on the common no-rut turn.
            system_parts.append(style_pattern_block)
        if question_balance_block:
            # K47: share-first cue. Sits right after the anti-rut
            # style_pattern cue (same "notice and self-correct" shape)
            # and is paired with the suppression of the question-pushing
            # providers, so the turn reads as "offer something of yours"
            # instead of another interview question. Empty on the common
            # turn (gate not armed).
            system_parts.append(question_balance_block)
        if tease_rhythm_block:
            # K48: banter-budget cue — "ease off" or "the roast landed,
            # one gentle step further is safe". Same noticing-cue family
            # as style_pattern / question_balance; one-shot, empty on the
            # common no-tease turn.
            system_parts.append(tease_rhythm_block)
        if self_noticing_block:
            # K30: self-noticing cluster — agreement-streak,
            # flat-affect, and/or repeated-thought Heads-ups (1-3
            # lines depending on which sub-detectors fired). Sits
            # right after the K30 anti-rut block so the "patterns
            # I'm in" cluster reads together and the persona block
            # can teach Aiko them as one register-shift family.
            # Empty on the common no-streak turn.
            system_parts.append(self_noticing_block)
        if vulnerability_budget_block:
            # K15: self-disclosure / vulnerability budget cue. Sits
            # right after the K30 self-noticing cluster so the
            # "register I'm in / how much have I shared" pair reads
            # as one self-aware family — both teach Aiko to pace
            # herself, just on different axes (rut vs. depth).
            # Silent on the common turn (budget under 50% spent).
            system_parts.append(vulnerability_budget_block)
        if user_reactions_block:
            # K32: "Jacob just hearted that line" one-shot. Sits
            # after the K15 budget cue so the reciprocity beat
            # (Aiko reached out, Jacob reacted) reads in order in
            # the prompt context. Drained by the provider on
            # render so it never re-fires on the next turn.
            system_parts.append(user_reactions_block)
        if attachments_block:
            # D2 Part B: in-chat attachment turn hint. Lands right
            # before the running/parked task blocks so the "the user
            # just handed me these files -> hand them to start_workflow"
            # beat reads adjacent to the task machinery it triggers.
            # Per-turn (reflects only what was attached to THIS message).
            system_parts.append(attachments_block)
        if seen_image_block:
            # H25: what she saw in an image on this turn. Directly after
            # the attachment list so the prompt reads "he sent you this
            # file -> and here is what it looks like", which is the
            # order she needs to react rather than promise to look.
            system_parts.append(seen_image_block)
        if running_tasks_block:
            # Brain-orchestration chunk 6: running-tasks state
            # block. Lands BEFORE task_cues_block so the prompt
            # reads "you're currently doing A and B; B just
            # finished" rather than the reverse. Read directly
            # from :class:`TaskOrchestrator` (no draining) so the
            # same task can stay surfaced across many turns until
            # it actually terminates. Capped at 5 bullets by the
            # provider so a task-bomb can't balloon the block.
            system_parts.append(running_tasks_block)
        if task_cues_block:
            # Brain-orchestration chunk 5: parked task cues land in
            # the T6 cluster right after the K32 reaction one-shot.
            # Both are "live read on what just happened" beats —
            # K32 says "Jacob reacted", this says "your background
            # task finished / is blocked". The cue store enforces
            # its own aggregation cap (default 5) so the block
            # never balloons. Drained on every assembly so an old
            # cue surfacing once doesn't re-fire next turn — the
            # escalation manager owns the "if she stayed silent,
            # nudge" path instead.
            system_parts.append(task_cues_block)
        if initiative_block:
            # K53: the one-turn floor-taking directive. Leads the
            # "things on Aiko's mind" cluster — it's the strongest
            # imperative in the prompt and the blocks below it
            # (wants / curiosity / gaps) supply its material.
            system_parts.append(initiative_block)
        if thread_ownership_block:
            # K55: the one-shot circle-back cue. Sits directly under
            # the initiative directive — same family (Aiko holding
            # her own thread), and the two never fire on the same
            # turn (the thread was opened BY the last directive, so
            # the cadence counter just reset).
            system_parts.append(thread_ownership_block)
        if wants_block:
            # K52: wants ledger — leads the "things on Aiko's mind"
            # cluster because it carries the strongest directive
            # (the imperative band outranks the soft curiosity /
            # knowledge-gap permission slips below it).
            system_parts.append(wants_block)
        if topic_appetite_block:
            # K54: the once-per-conversation "tapped out" negotiation
            # slip. Lands right under the wants block — its offer IS
            # the strongest want, so the two read as one thought.
            system_parts.append(topic_appetite_block)
        if pursuit_lean_block:
            # K85e: the same slip for something she does on her own,
            # ahead of taste because taste is bond-scoped and this isn't.
            system_parts.append(pursuit_lean_block)
        if taste_lean_block:
            # K81: the rare "lean toward what you love" permission slip.
            # Clusters with the other lull-gated "things Aiko could bring
            # up" slips — a gentle nudge to steer toward a topic she enjoys.
            system_parts.append(taste_lean_block)
        if conduct_notice_block:
            system_parts.append(conduct_notice_block)
        if concept_learning_block:
            # L17e: the rare "I've come to see this differently" slip.
            system_parts.append(concept_learning_block)
        if dormant_interest_block:
            # K67: the rare "we haven't talked about X in ages" re-opener.
            # Clusters with the other lull-gated "things Aiko could bring
            # up" permission slips — a warm reach back to a dropped thread.
            system_parts.append(dormant_interest_block)
        if tease_ledger_block:
            # K59: the rare "collect on an old one" permission slip.
            # Clusters with the wants/appetite "things on Aiko's
            # mind" family, just before the softer curiosity cues.
            system_parts.append(tease_ledger_block)
        curiosity_seeds_slot = len(system_parts)
        system_parts.append(curiosity_seeds_block)
        idle_seeds_slot = len(system_parts)
        system_parts.append(idle_seeds_block)
        if knowledge_gaps_block:
            # F2: surface one "wondering about" bullet right after
            # agenda. Keeps the "things on Aiko's mind" cluster
            # together in the system prompt.
            system_parts.append(knowledge_gaps_block)
        knowledge_grounding_slot = len(system_parts)
        if knowledge_grounding_block:
            # K61: informational-turn steer toward learned specifics.
            # Sits right after the knowledge-gap line so the "what Aiko
            # knows / wonders about" surfaces cluster together.
            system_parts.append(knowledge_grounding_block)
        if knowledge_gap_notice_block:
            # F10f: "I keep circling X but never dug in" — clusters with
            # the knowledge-gap / grounding surfaces (all "what Aiko does
            # / doesn't know about a recurring topic").
            system_parts.append(knowledge_gap_notice_block)
        if topic_temperature_block:
            # F10h: per-cluster affect — tonal nudge for a warm / tender
            # topic, sits with the other topic-graph-derived cues.
            system_parts.append(topic_temperature_block)
        if topic_confidence_block:
            # F10i: per-topic confidence — hedge / earned-familiarity
            # register cue, last of the topic-graph-derived surfaces.
            system_parts.append(topic_confidence_block)
        if earned_familiarity_block:
            # K66: earned familiarity — deep shared history shown as
            # shorthand register, clusters with the other topic-graph cues.
            system_parts.append(earned_familiarity_block)
        if user_expertise_block:
            # K75: user-expertise depth steer — pitch explanation depth to
            # the user's competence, clusters with the other topic-graph cues.
            system_parts.append(user_expertise_block)
        associative_wander_slot = len(system_parts)
        if associative_wander_block:
            # K64a: associative wandering — "funny, this reminds me of ..."
            # connection cue, sits with the other topic-graph-derived
            # surfaces (it is drawn from the same cluster geometry).
            system_parts.append(associative_wander_block)
        if long_arc_callback_block:
            # K63: long-arc callback — rare "weeks ago you said ..." reach,
            # clusters with the other "this reminds me of" surfaces.
            system_parts.append(long_arc_callback_block)
        interest_drift_slot = len(system_parts)
        if interest_drift_block:
            # K64b: interest drift — slow "drawn to X lately" / "X gone
            # quiet" register shift.
            system_parts.append(interest_drift_block)
        if curiosity_gradient_block:
            # K64c: curiosity gradient — "I keep brushing past X" cue, last
            # of the topic-graph-derived surfaces.
            system_parts.append(curiosity_gradient_block)
        live_talk_about_block = ""
        if self._live_talk_about_provider is not None:
            live_talk_about_block = _safe_provider(
                self._live_talk_about_provider,
                timing_sink=provider_ms,
                timing_name="live_talk_about",
            )
        if live_talk_about_block:
            # Live Pass 10: the 4B intent packet for an admitted main-wake.
            # Present-tense steer, not a fake user line. Lands before
            # handling notes so K92 sees INITIATE already has a provider.
            system_parts.append(live_talk_about_block)
        pursuit_answer = _safe_provider(
            lambda: pursuit_reply(user_text, history_msgs, self._pursuit_history_provider),
            timing_sink=provider_ms, timing_name="pursuit_history",
        ) if self._pursuit_history_provider is not None else ""
        pursuit_guidance = (f"Recorded answer to the user's question:\n{pursuit_answer}"
                            if pursuit_answer else "")
        recent_users = tuple(islice((m.content for m in reversed(history_msgs)
                                    if m.role == "user"), 5))
        previous_user = recent_users[0] if recent_users else ""
        practical = walkthrough_question(self._db, session_key, user_text)
        practical_kind = "walkthrough_question"
        if not practical.guidance and not pursuit_guidance and nickname_question(user_text):
            with _timed_phase(provider_ms, "nickname_recall"):
                try:
                    practical = nickname_answer(user_text, self._db, self._continuity_owner,
                                                session_key, current_user_message_id)
                    practical_kind = "nickname_recall"
                except Exception as exc:
                    provider_ms.failed("nickname_recall", exc)
        if not practical.guidance and self._reaction_answer_provider is not None:
            with _timed_phase(provider_ms, "reaction_answer"):
                try:
                    answer = self._reaction_answer_provider(session_key, user_text, history_msgs)
                    if isinstance(answer, PracticalAnswer):
                        practical, practical_kind = answer, "reaction_answer"
                except Exception as exc:
                    provider_ms.failed("reaction_answer", exc)
        if not practical.guidance:
            practical = check_feasibility(user_text, recent_users)
            practical_kind = "plan_feasibility"
        if not practical.guidance and support_answer is not None:
            practical, practical_kind = support_answer, "support_outcome"
        if not practical.guidance:
            practical = word_finding(user_text, history_msgs)
            practical_kind = "word_finding"
        if not practical.guidance:
            practical = noticing_walk(user_text, recent_users)
            practical_kind = "noticing_walk"
        if not practical.guidance:
            practical = check_consideration(user_text, history_msgs, db=self._db,
                                            owner=self._continuity_owner, key=session_key,
                                            current_id=current_user_message_id)
            practical_kind = "considerate_choice"
        if not practical.guidance:
            practical = check_outcomes(user_text, previous_user)
            practical_kind = "outcome_comparison"
        if not practical.guidance:
            practical = check_activity_role(user_text, previous_user, self._db,
                                            self._continuity_owner, session_key,
                                            current_user_message_id, older_users=recent_users[1:2])
            practical_kind = "activity_role"
        if not practical.guidance:
            practical = check_name(user_text, history_msgs, self._db, self._continuity_owner,
                                   session_key, current_user_message_id)
            practical_kind = "namesake"
        if not practical.guidance and not period_scene(user_text):
            practical = check_hindsight(user_text, previous_user, self._db, self._continuity_owner,
                                        session_key, current_user_message_id)
            practical_kind = "decision_hindsight"
        if not practical.guidance:
            practical = check_shared_creation(user_text, previous_user, self._db,
                                              self._continuity_owner, session_key,
                                              current_user_message_id)
            practical_kind = "shared_creation"
        if not practical.guidance:
            practical = check_eye_for_detail(user_text, previous_user, self._db,
                                             self._continuity_owner, session_key,
                                             current_user_message_id)
            practical_kind = "eye_for_detail"
        if not practical.guidance:
            practical = check_shared_future(user_text, history_msgs, self._db,
                                            self._continuity_owner, session_key,
                                            current_user_message_id)
            practical_kind = "shared_future"
        if not practical.guidance:
            practical = check_retrospective(
                user_text, self._db, self._continuity_owner, session_key, current_user_message_id)
            practical_kind = "shared_retrospective"
        if not practical.guidance:
            practical = check_routine(user_text, previous_user, self._db, self._continuity_owner,
                                      session_key, current_user_message_id)
            practical_kind = "routine_continuity"
        if not practical.guidance:
            practical = check_project_purpose(user_text, previous_user, self._db,
                                              self._continuity_owner, session_key,
                                              current_user_message_id)
            practical_kind = "project_purpose"
        if not practical.guidance:
            practical = check_influence(user_text, history_msgs, self._db, self._continuity_owner,
                                        session_key, current_user_message_id)
            practical_kind = "shared_influence"
        if not practical.guidance:
            def prior_draft_readings():
                from app.core.conversation.perspective_sources import remarks

                return remarks(self._db, self._continuity_owner, session_key,
                               current_user_message_id)

            practical = practice_answer(user_text, self._writing_items_provider,
                                        history=history_msgs, archive=prior_draft_readings)
            practical_kind = "writing_practice"
        if not practical.guidance:
            practical = check_taste(user_text, previous_user, self._db, self._continuity_owner,
                                    session_key, current_user_message_id)
            practical_kind = "taste_development"
        if not practical.guidance:
            practical = check_recipients(user_text, recent_users)
            practical_kind = "plan_recipients"
        if not practical.guidance and not conversation_situation_block.startswith(STORY_HEADER):
            for kind, check, context in (
                ("conditional_agreement", check_contingency, recent_users),
                ("story_timeline", check_timeline, recent_users),
                ("meaning_disagreement", check_meanings, recent_users),
                ("missing_clue", check_missing_clue, recent_users),
                ("group_options", check_group_options, recent_users),
                ("story_stake", check_stakes, recent_users),
            ):
                practical = check(user_text, context)
                if practical.guidance:
                    practical_kind = kind
                    break
        if not practical.guidance and not pursuit_guidance:
            practical = check_milestone(user_text, self._db, self._continuity_owner,
                                        session_key, current_user_message_id)
            practical_kind = "personal_milestone"
        if not practical.guidance and not pursuit_guidance:
            practical = check_preparation(user_text, previous_user, self._db,
                                          self._continuity_owner, session_key,
                                          current_user_message_id)
            practical_kind = "earlier_preparation"
        if not practical.guidance and not pursuit_guidance:
            practical = check_shortcut(user_text, previous_user, self._db, self._continuity_owner,
                                       session_key, current_user_message_id)
            practical_kind = "routine_shortcut"
        if not practical.guidance and not pursuit_guidance:
            practical = check_media_completion(media_context_block, user_text, recent_users)
            practical_kind = "media_completion"
        prior_assistant = (history_msgs[-1].content if history_msgs and
                           history_msgs[-1].role == "assistant" else "")
        if world_block and not practical.guidance and not pursuit_guidance:
            practical = handoff_status(user_text, self._db)
            practical_kind = "handoff_status"
        if world_block and not practical.guidance and not pursuit_guidance:
            practical = print_status(user_text, self._db)
            practical_kind = "print_status"
        if world_block and not practical.guidance and not pursuit_guidance:
            practical = garden_status(user_text, self._db, session_key, current_user_message_id)
            practical_kind = "garden_status"
        if not practical.guidance and not pursuit_guidance:
            practical = shared_game(user_text, prior_assistant, self._db)
            practical_kind = "shared_game"
        if not practical.guidance and not pursuit_guidance:
            practical = check_count_choice(user_text, previous_user, prior_assistant)
            practical_kind = "count_choice"
        if not practical.guidance and not pursuit_guidance:
            practical = check_price_choice(user_text, previous_user)
            practical_kind = "price_choice"
        if not practical.guidance and not pursuit_guidance:
            practical = comparison_answer(user_text, recent_users)
            practical_kind = "temporary_comparison"
        if not practical.guidance and not pursuit_guidance and "?" in (user_text or ""):
            try:
                practical = reference_answer(
                    user_text, recent_users, self._db, self._continuity_owner,
                    session_key, current_user_message_id, knowledge=knowledge_grounding_block,
                    items=self._writing_items_provider, prior_assistant=prior_assistant,
                    prior_assistant_at=(history_msgs[-1].created_at if prior_assistant else ""),
                    history=history_msgs,
                )
                practical_kind = "reference_answer"
            except Exception as exc:
                provider_ms.failed("reference_answer", exc)
        if not practical.guidance and not pursuit_guidance and user_text:
            practical = personal_reading(user_text, history_msgs)
            practical_kind = "personal_reading"
        current_reply_guidance = ((pursuit_guidance
                                   or practical.guidance
                                   or observation_guidance(user_text, previous_user)
                                   or improv_guidance(user_text, recent_users)
                                   or immediate_view(user_text, prior_assistant,
                                                     observation=previous_user)
                                   or tentative_reply_guidance(user_text, prior_assistant)
                                   or teaching_guidance(user_text, recent_users)
                                   or independent_view(user_text, history_msgs)
                                   or choice_guidance(user_text, (m.content for m in history_msgs),
                                                      previous_user=previous_user)
                                   or argument_guidance(user_text, previous_user, prior_assistant))
                                  if (user_text or "").strip() else "")
        if user_text and not current_reply_guidance:
            current_reply_guidance = weighing_context(user_text, recent_users)
        if (user_text or "").strip() and not current_reply_guidance:
            practical = check_clock(user_text, (previous_user, prior_assistant))
            practical_kind = "clock_reading"
            current_reply_guidance = (
                practical.guidance
                or bookmark_reply_guidance(media_context_block, user_text)
                or album_reply_guidance(media_context_block, user_text, previous_user)
                or occasion_guidance(user_text)
                or ordinary_reply_guidance(user_text, previous_user, prior_assistant)
            )
        if not current_reply_guidance or current_reply_guidance == CURRENT_REPLY_GUIDANCE:
            current_reply_guidance = (
                mixed_outlook_guidance(user_text, history_msgs) or current_reply_guidance)
        if (current_reply_guidance in ("", CURRENT_REPLY_GUIDANCE)
                and (subject := outlook_question(user_text))):
            with _timed_phase(provider_ms, "outlook_recall"):
                try:
                    current_reply_guidance = earlier_outlook(
                        self._db, self._continuity_owner, session_key, current_user_message_id,
                        subject, user_text) or current_reply_guidance
                except Exception as exc:
                    provider_ms.failed("outlook_recall", exc)
        if (current_reply_guidance in ("", CURRENT_REPLY_GUIDANCE)
                and question_balance_block != ORIGIN_GUIDANCE):
            current_reply_guidance = (
                forward_guidance(user_text, forward_curiosity_block) or current_reply_guidance)
        if (not intimacy_pacing_block and simple_greeting(user_text)
                and current_reply_guidance == SIMPLE_GREETING):
            with _timed_phase(provider_ms, "nickname_style"):
                try:
                    current_reply_guidance += nickname_style(
                        self._db, self._continuity_owner, session_key, current_user_message_id)
                except Exception as exc:
                    provider_ms.failed("nickname_style", exc)
        reply_guidance_slot = len(system_parts)
        prompt_history = history_msgs
        if (current_reply_guidance == CURRENT_REPLY_GUIDANCE and previous_user
                and curiosity_premise.unanswered(user_text, prior_assistant)):
            current_reply_guidance = curiosity_premise.UNKNOWN
        elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
              and curiosity_premise.supplied_detail(user_text, prior_assistant, previous_user)):
            current_reply_guidance = curiosity_premise.DETAIL
        if current_reply_guidance:
            if conversation_situation_block.startswith(OTHER_COMPARISON_HEADER):
                current_reply_guidance = (
                    "The current subject has no result from the earlier test. If you have no "
                    "separate source about it, say you only have the symptom the user just "
                    "named. Give no additional observations or diagnoses without a source."
                )
            elif proposed_test(user_text):
                current_reply_guidance = (
                    "The user has proposed a test with two possible outcomes. Both are "
                    "predictions. Unless the user has already reported this exact test's result, "
                    "keep both explanations open. Briefly invite them to try the check and tell "
                    "you what they observe. Describe any possible finding conditionally."
                )
            elif conversation_situation_block.startswith(
                (PENDING_COMPARISON_HEADER, RETURNED_COMPARISON_HEADER)
            ):
                current_reply_guidance = (
                    "If the user reports what they observed, use their newest observation "
                    "and the matching conditional conclusion in the troubleshooting comparison. "
                    "Name what happened and which explanation fits better. Explicitly keep the "
                    "other named explanation possible. One test can shift the balance without "
                    "establishing the cause. Stop there unless the user asks for next steps. "
                    "For a changed or unclear setup, explain why both causes remain open. "
                    "For a proposed test, keep the predictions conditional."
                )
            elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                  and (check_options(user_text) or repeat_trial(user_text))):
                current_reply_guidance = CHECK_CHOICE
            elif (history_msgs and history_msgs[-1].role == "assistant"
                  and answered_copy_question(user_text, history_msgs[-1].content)):
                current_reply_guidance = COPY_ANSWER_GUIDANCE
            elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                  and answer_only_requested(user_text, previous_user)):
                # Keep the actual clarification and answer in speaker order.
                current_reply_guidance = ANSWER_ONLY_GUIDANCE
            elif (history_msgs and history_msgs[-1].role == "assistant"
                  and history_msgs[-1].content.strip() == REFERENCE_QUESTION):
                # Preserve who asked and who answered, including a short selection.
                current_reply_guidance = REFERENCE_FOLLOWUP
            elif (history_msgs and history_msgs[-1].role == "assistant"
                    and implicit_need_block != STOP_PLANNING
                    and is_clarification_question(history_msgs[-1].content)):
                prior = history_msgs[-1]
                age = (timephrase.age_prefix(prior.created_at, timephrase.now())
                       if self._history_age_prefix_enabled else "")
                question = f"[{age}] {prior.content.strip()}" if age else prior.content.strip()
                # Carry the prior question as context instead of inviting the model to echo it.
                prompt_history = history_msgs[:-1]
                current_reply_guidance = (
                    "Your previous reply asked for clarification. The latest user message may "
                    "supply the answer. Use any detail they supplied to complete their request "
                    "directly and briefly. For a proposed test, wait for the user to report "
                    "what happened before drawing a conclusion. If the request is still blocked, "
                    "acknowledge what "
                    f"remains unknown without guessing.\nPrior clarification: {question}"
                )
            if (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                    and listening_followup(user_text, previous_user)):
                current_reply_guidance = STILL_LISTENING
            system_parts.append(current_reply_guidance)
        from app.core.touch.conversation_gestures import gesture_context
        from app.core.touch import gesture_preferences

        # A receipt or a boundary clarifies the action channel. It offers no stance.
        gesture_context_block = gesture_context(
            user_text, history_msgs[-1] if history_msgs else None,
            self._resolve_user_display_name(),
        )
        waiting_gestures = gesture_preferences.waiting_kinds(
            self._db, session_key, user_text, prior_assistant,
        )
        if waiting_gestures:
            gesture_context_block = "\n".join(filter(None, (
                gesture_context_block, gesture_preferences.guidance(waiting_gestures),
            )))
        if gesture_context_block:
            system_parts.append(gesture_context_block)
        avatar_actions_block = chat_actions(capabilities) if persona else ""
        if avatar_actions_block:
            system_parts.append(avatar_actions_block)
        budget_tokens = max(
            512,
            int(context_window) - int(response_budget) - _SAFETY_TOKENS,
        )

        def retrieve(parts):
            return lookup_region(
                system_base_chars=_joined_system_chars(parts), budget_tokens=budget_tokens,
                context_window=context_window, user_text=user_text, history_msgs=history_msgs,
                session_key=session_key, aggressive=aggressive,
                size_budget=self._size_context_budget, provider=self._relevant_context_provider,
            )

        lookup = None
        attempt = current_attempt.get()
        if attempt is not None and attempt.cue_targets:
            # Price the proposed cues and their handling before arbitration. Retrieval
            # runs once; every later admission and stance sees the reconciled blocks.
            lookup = retrieve([*system_parts, self._render_handling_notes(locals())])
            repeated = attempt.repeated_cues(lookup.region)
            if concept_hypothesis_block and "concept_hypothesis_block" in repeated:
                concept_hypothesis_block = ""
                system_parts[hypothesis_slot] = ""
            if tension_block and "tension_block" in repeated:
                tension_block = ""
                system_parts[tension_slot] = ""
        if self._stance_admission_provider is not None:
            offered = frozenset(name for name, text in _resolve_blocks(locals()) if text)
            for block_name, block_text, slot in (
                ("interest_drift_block", interest_drift_block, interest_drift_slot),
                ("associative_wander_block", associative_wander_block, associative_wander_slot),
                ("second_thought_block", second_thought_block, second_thought_slot),
                ("interest_continuation_block", interest_continuation_block,
                 interest_continuation_slot),
                ("calendar_anticipation_block", calendar_anticipation_block,
                 calendar_anticipation_slot),
            ):
                if not block_text:
                    continue
                try:
                    admitted = self._stance_admission_provider(offered, user_text or "", block_name)
                except Exception:
                    admitted = False
                if not admitted:
                    system_parts[slot] = ""
                    if block_name == "interest_drift_block":
                        interest_drift_block = ""
                    elif block_name == "second_thought_block":
                        second_thought_block = ""
                    elif block_name == "interest_continuation_block":
                        interest_continuation_block = ""
                    elif block_name == "calendar_anticipation_block":
                        calendar_anticipation_block = ""
                    else:
                        associative_wander_block = ""

        # K92 phase 3: check whether ASK can win before the seed provider
        # marks one or two pool rows surfaced. Keep its place in the prompt
        # by filling the slot reserved in the "things on Aiko's mind" cluster.
        if not aggressive and self._curiosity_seeds_provider is not None:
            admitted = True
            if self._stance_admission_provider is not None:
                offered = frozenset(
                    name for name, text in _resolve_blocks(locals()) if text
                )
                try:
                    admitted = self._stance_admission_provider(
                        offered, user_text or "", "curiosity_seeds_block",
                    )
                except Exception:
                    log.debug("stance admission raised", exc_info=True)
            if admitted:
                curiosity_seeds_block = _safe_provider(
                    self._curiosity_seeds_provider,
                    timing_sink=provider_ms, timing_name="curiosity_seeds",
                )
                system_parts[curiosity_seeds_slot] = curiosity_seeds_block
        # Read off this frame's locals by the names the tier ladder
        # registers -- the same resolution ``block_char_table`` uses, so
        # adding a hoisted block needs no edit here. Must stay below every
        # block that can claim a handling note.
        handling_omissions = self._handling_bundle_omissions(locals())
        if "growth_witness_block" in handling_omissions:
            system_parts[growth_witness_slot] = ""
            growth_witness_block = ""
        if "idle_seeds_block" in handling_omissions:
            system_parts[idle_seeds_slot] = ""
            idle_seeds_block = ""
        if "interest_continuation_block" in handling_omissions:
            system_parts[interest_continuation_slot] = ""
            interest_continuation_block = ""
        if "curiosity_seeds_block" in handling_omissions:
            system_parts[curiosity_seeds_slot] = ""
            curiosity_seeds_block = ""
        if (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                and invited_clue(user_text, curiosity_seeds_block)):
            current_reply_guidance = CLUE_GUIDANCE
            system_parts[reply_guidance_slot] = current_reply_guidance
        elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
              and curiosity_premise.invited(user_text, curiosity_seeds_block)):
            current_reply_guidance = curiosity_premise.INVITED
            system_parts[reply_guidance_slot] = current_reply_guidance
        elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
              and personal_association.invites_association(user_text)):
            current_reply_guidance = personal_association.GUIDANCE
            system_parts[reply_guidance_slot] = current_reply_guidance
        elif (current_reply_guidance == CURRENT_REPLY_GUIDANCE
              and implicit_need_block not in (STOP_PLANNING, ONE_STEP)
              and (social_guidance := social_response.guidance(user_text))):
            current_reply_guidance = social_guidance
            system_parts[reply_guidance_slot] = current_reply_guidance
        if "interest_drift_block" in handling_omissions:
            system_parts[interest_drift_slot] = ""
            interest_drift_block = ""
        if "associative_wander_block" in handling_omissions:
            system_parts[associative_wander_slot] = ""
            associative_wander_block = ""
        if "second_thought_block" in handling_omissions:
            system_parts[second_thought_slot] = ""
            second_thought_block = ""
        if "calendar_anticipation_block" in handling_omissions:
            system_parts[calendar_anticipation_slot] = ""
            calendar_anticipation_block = ""
        handling_notes_block = self._render_handling_notes(
            locals(), note_chars=attempt.handling_note_chars if attempt is not None else None,
        )
        if handling_notes_block:
            # The persona's handling notes for the blocks that actually
            # fired, gathered into one section at the end of the cluster.
            # They used to sit in T0 on every turn; each of these blocks is
            # present on a small minority of them, and an instruction about
            # a cue that isn't there is not guidance, it's ballast.
            system_parts.append(handling_notes_block)

        # K92 phase 2: name the single stance every steer above adds up
        # to. Resolved off this frame's locals for the same reason the
        # handling notes are, and computed *here* rather than post-turn
        # because the row in ``turn_stance`` has to describe the prompt
        # that was actually built -- a decision recomputed later from
        # fresher inputs would be a better answer to a question nobody
        # asked. The offer set is taken before ``stance_block`` exists as
        # a local so the block can never read itself.
        stance_offers = frozenset(
            name for name, text in _resolve_blocks(locals()) if text
        )
        stance_block = ""
        if self._stance_provider is not None:
            provider = self._stance_provider
            stance_block = _safe_provider(
                lambda: provider(stance_offers, user_text or ""),
                timing_sink=provider_ms,
                timing_name="stance",
            )
        attempt = current_attempt.get()
        if attempt is not None:
            selected_block = attempt.decision.get("reason", "")
            if (
                selected_block in POOLED_CHOICE_BLOCKS
                and attempt.optional_choice.get("winner") == selected_block
            ):
                selected_text = locals().get(selected_block, "")
                if selected_text:
                    slot = {
                        "second_thought_block": second_thought_slot,
                        "interest_drift_block": interest_drift_slot,
                        "associative_wander_block": associative_wander_slot,
                        "curiosity_seeds_block": curiosity_seeds_slot,
                        "interest_continuation_block": interest_continuation_slot,
                        "calendar_anticipation_block": calendar_anticipation_slot,
                    }[selected_block]
                    system_parts[slot] = ""
                    focus_index = len(system_parts) - int(bool(handling_notes_block))
                    system_parts.insert(focus_index, selected_text)
                    attempt.optional_choice["focused_block"] = selected_block
        if stance_block:
            system_parts.append(stance_block)

        if lookup is None:
            lookup = retrieve(system_parts)
        region = lookup.region
        cleaned_user, user_tokens = lookup.cleaned_user, lookup.user_tokens
        region_reserved, region_degrade = lookup.reserved, lookup.degrade_level
        pending_episode, rag_lookup_ms = lookup.pending_episode, lookup.elapsed_ms
        if region is not None:
            relevant_context_block = getattr(region, "text", "") or ""
            decision_reply = getattr(region, "decision_reply", "")
            comparison_report = getattr(region, "comparison_report", None)
            sel = getattr(region, "selection", None)
            if sel is not None:
                try:
                    context_budget_telemetry = sel.as_dict()
                except Exception:
                    context_budget_telemetry = {}
            region_concept_trace = getattr(
                region, "concept_trace", region_concept_trace,
            )
            # The region builder owns the speculative RAG pre-fetch reuse
            # now (memory retrieval moved out of the assembler), so the
            # hit/miss/skip event rides back on the region object.
            rag_prefetch_event = getattr(region, "prefetch_event", "skip")
            context_stage_ms = getattr(region, "stage_ms", {}) or {}
            graph_stage_ms = getattr(region, "graph_stage_ms", {}) or {}
            if current_reply_guidance and getattr(region, "reply_guidance", ""):
                current_reply_guidance = region.reply_guidance
                system_parts[reply_guidance_slot] = current_reply_guidance
            if pending_episode and getattr(region, "episode_question_resolved", False):
                # Give the model the resolved request as one turn. The stored exchange
                # stays verbatim, and any history predating the clarification still fits.
                prompt_history = history_msgs[:pending_episode.history_index]
                cleaned_user = f"{cleaned_user}\n\n{pending_episode.text}"
                user_tokens = estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD
        if (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                and not (decision_reply or comparison_report or pending_episode)
                and comparison_ownership(user_text, relevant_context_block)):
            current_reply_guidance = ITEM_OWNERSHIP
            system_parts[reply_guidance_slot] = current_reply_guidance
        if (current_reply_guidance in (CURRENT_REPLY_GUIDANCE, ITEM_ENCOUNTER)
                and not (decision_reply or comparison_report or curiosity_seeds_block
                         or implicit_need_block
                         or question_balance_block or pending_episode)):
            if personal_association.volunteered_observation(
                    user_text, history_msgs, relevant_context_block):
                current_reply_guidance = personal_association.OBSERVATION
            else:
                try:
                    current_reply_guidance = independent_association.guidance(
                        user_text, history_msgs, relevant_context_block, self._db,
                        self._continuity_owner) or independent_association.notice(
                            user_text) or current_reply_guidance
                except Exception as exc:
                    provider_ms.failed("independent_association", exc)
            system_parts[reply_guidance_slot] = current_reply_guidance
        if current_reply_guidance == SOLVING_ALOUD and cleaned_user == user_text:
            cleaned_user = puzzle_opening(cleaned_user, relevant_context_block)
            user_tokens = estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD
        if current_reply_guidance == ARGUMENT_GUIDANCE and cleaned_user == user_text:
            cleaned_user = without_agreement_demand(cleaned_user)
            user_tokens = estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD
        if current_reply_guidance == IMPRESSION_GUIDANCE and cleaned_user == user_text:
            # Give a fallback generation the same material as the private reading.
            cleaned_user = without_standalone_vote(cleaned_user)
            user_tokens = estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD
        if current_reply_guidance == REFERENCE_FOLLOWUP and cleaned_user == user_text:
            # The full revision stays in storage. Only the final pick answers this question.
            cleaned_user = revised_choice(cleaned_user, previous_user)
            user_tokens = estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD
        if (pursuit_answer and current_reply_guidance == pursuit_guidance
                and not decision_reply and comparison_report is None):
            decision_reply = pursuit_answer
        practical_reply_kind = "private_reading" if isinstance(practical, ReadingAnswer) else ""
        if (practical.reply and current_reply_guidance == practical.guidance
                and not decision_reply and comparison_report is None):
            decision_reply = practical.reply
            practical_reply_kind = practical_kind
        if relevant_context_block:
            if knowledge_grounding_block and attempt is not None:
                knowledge_grounding_block = without_rendered_claims(
                    knowledge_grounding_block, attempt.grounding_bullets,
                    getattr(region, "recalled_public_bullets", {}),
                )
                system_parts[knowledge_grounding_slot] = knowledge_grounding_block
            system_parts.insert(t3_insert_index, relevant_context_block)

        system_prompt = _SYSTEM_PART_SEPARATOR.join(p for p in system_parts if p)
        # The three tier indices were all captured before T3 was inserted,
        # and an insert at ``t3_insert_index`` shifts only what follows it,
        # so they still delimit what they were taken to delimit. T3's own
        # end is one part later exactly when something was inserted.
        cache_breakpoints = _cache_breakpoints(
            system_parts,
            head=stable_head_parts,
            t0_end=t0_end_parts,
            t2_end=t3_insert_index,
            t3_end=t3_insert_index + (1 if relevant_context_block else 0),
        )

        # Pre-build per-block telemetry. Per-block estimates use the same
        # heuristic as ``estimate_tokens`` so the sum is internally consistent
        # with ``prompt_tokens_estimate``. ``rag_tokens`` now measures the
        # unified relevant_context region.
        persona_tokens = estimate_tokens(persona) if persona else 0
        ambient_tokens = estimate_tokens(ambient) if ambient else 0
        mood_tokens = estimate_tokens(mood_hint) if mood_hint else 0
        rag_tokens = (
            estimate_tokens(relevant_context_block) if relevant_context_block else 0
        )
        summary_tokens = estimate_tokens(summary_text) if summary_text else 0
        affect_tokens = estimate_tokens(affect_block) if affect_block else 0
        circadian_tokens = estimate_tokens(circadian_block) if circadian_block else 0
        profile_tokens = estimate_tokens(profile_block) if profile_block else 0
        user_state_tokens = estimate_tokens(user_state_block) if user_state_block else 0
        relationship_tokens = estimate_tokens(relationship_block) if relationship_block else 0
        arc_tokens = estimate_tokens(arc_block) if arc_block else 0
        narrative_tokens = estimate_tokens(narrative_block) if narrative_block else 0
        agenda_tokens = estimate_tokens(agenda_block) if agenda_block else 0
        world_tokens = estimate_tokens(world_block) if world_block else 0
        system_tokens = estimate_tokens(system_prompt) + (_MESSAGE_OVERHEAD if system_prompt else 0)

        history_budget = max(
            128, budget_tokens - system_tokens - user_tokens,
        )
        history_dicts, history_tokens, kept_count, dropped_count = self._fit_history(
            prompt_history,
            history_budget,
            prefix_enabled=self._history_age_prefix_enabled,
        )

        # Record the surfacing reservation + whether history was squished to
        # make room (so the drawer can show "reserved N, history trimmed").
        if context_budget_telemetry or region_reserved:
            context_budget_telemetry = {
                **context_budget_telemetry,
                "reserved": int(region_reserved),
                "degrade_level": int(region_degrade),
                "history_trimmed": bool(dropped_count),
            }

        # In aggressive mode every block has been shrunk; if we still don't
        # fit, drop more from the head of history until we do.
        if aggressive:
            while history_dicts and (
                system_tokens + user_tokens + history_tokens > budget_tokens
            ):
                dropped = history_dicts.pop(0)
                cost = estimate_tokens(dropped.get("content", "")) + _MESSAGE_OVERHEAD
                history_tokens = max(0, history_tokens - cost)
                kept_count = max(0, kept_count - 1)
                dropped_count += 1

        messages: list[dict[str, Any]] = []
        if system_prompt:
            system_msg: dict[str, Any] = {
                "role": "system", "content": system_prompt,
            }
            if cache_breakpoints:
                system_msg[CACHE_BREAKPOINT_KEY] = cache_breakpoints
            messages.append(system_msg)
        messages.extend(history_dicts)
        if cleaned_user:
            messages.append({"role": "user", "content": cleaned_user})

        prompt_tokens_estimate = system_tokens + history_tokens + user_tokens
        compaction_triggered = (
            prompt_tokens_estimate > budget_tokens
            or (prompt_history and not history_dicts and not aggressive)
        )

        # P44: both tables are read off this frame's locals, so they must
        # be taken here rather than inside the constructor call below --
        # by then ``locals()`` would also carry the telemetry object.
        block_chars = block_char_table(locals())
        block_hashes = block_hash_table(locals())
        divergence = self._diagnose_prefix(
            session_key,
            block_hashes=block_hashes,
            block_chars=block_chars,
            history_dicts=history_dicts,
            sys_chars=len(system_prompt),
        )

        opinion_guidance = current_reply_guidance
        if (current_reply_guidance == CURRENT_REPLY_GUIDANCE
                and implicit_need_block in (ONE_STEP, STOP_PLANNING)
                and implicit_need_block in system_prompt and previous_user):
            opinion_guidance = implicit_need_block
        catalogue_cards = ()
        if (isinstance(practical, (painting_choice.PaintingOffer, music_choice.MusicOffer,
                                    work_choice.WorkOffer, EditionOffer))
                and current_reply_guidance == practical.guidance
                and practical.guidance in system_prompt):
            catalogue_cards = practical.cards
            opinion_guidance = practical.guidance.partition("\n")[0]
        if play_shift and current_reply_guidance == CURRENT_REPLY_GUIDANCE:
            # Leave tool selection alone. Only the spoken reply needs the reading.
            opinion_guidance = PLAY_SHIFT
        if (question_balance_block == ORIGIN_GUIDANCE
                and current_reply_guidance in ("", CURRENT_REPLY_GUIDANCE)):
            opinion_guidance = ORIGIN_GUIDANCE
        instruction = current_reply_guidance.partition("\n")[0]
        if instruction in (independent_association.GUIDE, independent_association.NOTICE,
                           CHOICE_GUIDANCE, LIMIT_GUIDANCE, TASTE_PICK_GUIDANCE,
                           ASSOCIATION, SEPARATE_FEELING, PREPARATION,
                           passage_answer.GUIDE,
                           RITUAL_VIEW_GUIDANCE, SHORTCUT_VIEW, OUTCOME_GUIDANCE,
                           IMAGINED_TRIAL_GUIDANCE, VERSION_GUIDE, JOINT_LINES) or (
                instruction == MILESTONE and occasion_guidance(user_text)):
            # The dated source rows following these instructions stay in system context.
            opinion_guidance = instruction
        telemetry = PromptTelemetry(
            waiting_gestures=tuple(sorted(waiting_gestures)),
            concept_shadow=getattr(region, "concept_shadow", None),
            context_window=int(context_window),
            budget_tokens=budget_tokens,
            persona_tokens=persona_tokens,
            ambient_tokens=ambient_tokens,
            mood_tokens=mood_tokens,
            rag_tokens=rag_tokens,
            summary_tokens=summary_tokens,
            system_tokens=system_tokens,
            history_tokens=history_tokens,
            user_tokens=user_tokens,
            tool_tokens=0,
            affect_tokens=affect_tokens,
            circadian_tokens=circadian_tokens,
            profile_tokens=profile_tokens,
            user_state_tokens=user_state_tokens,
            relationship_tokens=relationship_tokens,
            arc_tokens=arc_tokens,
            narrative_tokens=narrative_tokens,
            agenda_tokens=agenda_tokens,
            world_tokens=world_tokens,
            prompt_tokens_estimate=prompt_tokens_estimate,
            history_messages_kept=kept_count,
            history_messages_dropped=dropped_count,
            summary_active=bool(summary_text),
            summary_messages=int(already_summarized),
            compaction_triggered=bool(compaction_triggered),
            rag_prefetch_event=rag_prefetch_event,
            slice_cache_event=slice_event,
            # P2: per-phase wall time. ``provider_ms`` is rounded for
            # log readability but the dict only contains entries for
            # providers that actually ran this build.
            provider_ms={k: round(v, 2) for k, v in provider_ms.items()},
            provider_outcomes=dict(provider_ms.outcomes),
            provider_failures=dict(provider_ms.failures),
            # P31a: per-block character cost. Read off this frame's locals
            # by the names the tier ladder registers -- see
            # ``block_char_table``. One dict snapshot per assembly.
            block_chars=block_chars,
            # P44: where this prompt stopped matching the previous one.
            prefix_diverged=divergence.diverged or "",
            prefix_tier=divergence.tier or "",
            prefix_lost_chars=divergence.lost_chars,
            prefix_lost_pct=divergence.lost_pct,
            prefix_changed=divergence.changed,
            prefix_changed_blocks=divergence.changed_blocks,
            prefix_changed_by_tier=dict(divergence.changed_by_tier),
            history_diverged_at=(
                -1 if divergence.history_diverged is None
                else divergence.history_diverged
            ),
            history_slid=divergence.history_slid,
            rag_lookup_ms=round(rag_lookup_ms, 2),
            context_stage_ms=context_stage_ms,
            graph_stage_ms=graph_stage_ms,
            assemble_ms=round(
                (time.perf_counter() - assemble_started_at) * 1000.0, 2,
            ),
            # P1 fields are stamped post-assemble by ``TurnRunner`` from
            # the embedder's per-turn counters; we leave them at the
            # default 0 here so a stand-alone assemble call (e.g. tests
            # without a turn boundary) still produces a valid telemetry.
            #
            # L26: carry the (possibly slice-cached) concept / co-activation
            # block trace straight through to metrics, tagged with the
            # slice-cache event + aggressive flag so a reader can tell
            # "cached vs freshly built vs dropped under pressure".
            # L26 + unified budget: the concept trace now comes from the T3
            # relevant_context region (built fresh each turn, turn-relevance
            # scored) rather than the retired slice-cached concept block.
            concepts_surfaced={
                **dict(region_concept_trace or {}),
                "aggressive": bool(aggressive),
            },
            decision_reply=decision_reply,
            recalled_reference_gap=REFERENCE_GAP in relevant_context_block,
            repair_question=offered_question(long_arc_callback_block, system_prompt),
            lookup_sources=saved_lookup_passages(
                knowledge_grounding_block, getattr(region, "recalled_public_bullets", {}) or {},
                idle_seeds_block, attempt.claims.values(),
            ) if (attempt and current_reply_guidance in (LOOKUP_GUIDANCE, CURRENT_REPLY_GUIDANCE)
                  and asks_for_report_only(user_text or "")) else None,
            practical_reply_kind=practical_reply_kind,
            garden_receipt=(isinstance(practical, GardenReceipt)
                            and current_reply_guidance == practical.guidance
                            and practical.guidance in system_prompt),
            opinion_guidance=(opinion_guidance if opinion_guidance in OPINION_CONTRACTS else ""),
            catalogue_cards=catalogue_cards,
            album_sources=(album_reply_sources(media_context_block)
                          if media_context_block and album_reply_guidance(media_context_block)
                          == current_reply_guidance else ()),
            comparison_report=comparison_report,
            recalled_accounts=(getattr(region, "recalled_accounts", ())
                               if relevant_context_block and relevant_context_block in system_prompt
                               else ()),
            story_read=(conversation_situation_block.startswith(STORY_HEADER + "\n")
                        and story_question(user_text)
                        and prompt_tokens_estimate + estimate_tokens(story_contract(user_text)) + 2
                        <= budget_tokens
                        and current_reply_guidance == CURRENT_REPLY_GUIDANCE),
            coactivation_surfaced={
                **dict(slices.coactivation_trace or {}),
                "slice_cache_event": slice_event,
                "aggressive": bool(aggressive),
            },
            # Unified context budget: reserved vs used tokens, per-source
            # counts / top scores / dropped-for-budget, degrade level, and
            # whether history was squished to make room.
            context_budget=dict(context_budget_telemetry),
            # Carry the assembled system block through so the session can
            # expose the last turn's prompt on demand (Diagnostics panel /
            # MCP debug). Not serialised into the broadcast metrics dict.
            system_prompt=system_prompt,
            # K96: the offsets that went onto ``messages[0]``, carried so a
            # post-turn pass can rebuild a byte-identical prefix and read
            # the cache instead of paying to send ~74k characters again.
            cache_breakpoints=tuple(cache_breakpoints or ()),
        )

        # Per plan: tweaking-only headline for the prompt build. Stays
        # at DEBUG so default-INFO logs aren't flooded; bump
        # `app.core.session.prompt_assembler` to DEBUG when tracing retrieval/budget.
        # Field names align with AGENTS.md "Standard line shape".
        # P2: ``inner_blocks`` was previously a hard-coded count of 10
        # static slots that never picked up novelty / belief_gaps /
        # routines / etc.; now it's the live provider count derived
        # from the timing dict, so adding a new provider doesn't
        # silently leave it out of the headline. ``provider_ms_total``
        # rolls up the wall time of every provider that actually ran;
        # ``slowest_provider`` calls out the worst offender so a
        # regression in a single provider lights up immediately.
        provider_count = len(provider_ms)
        provider_ms_total = sum(provider_ms.values())
        if provider_ms:
            slowest_name, slowest_ms = max(
                provider_ms.items(), key=lambda kv: kv[1],
            )
            slowest_field = f"{slowest_name}:{slowest_ms:.1f}"
        else:
            slowest_field = "-"
        log.debug(
            "prompt built: ctx=%d budget=%d est_tokens=%d "
            "sys=%d hist=%d user=%d rag_tokens=%d "
            "history_msgs_in=%d history_msgs_out=%d "
            "providers=%d provider_ms_total=%.1f slowest_provider=%s "
            "rag_lookup_ms=%.1f assemble_ms=%.1f "
            "summary_active=%s compaction=%s aggressive=%s",
            context_window,
            budget_tokens,
            prompt_tokens_estimate,
            system_tokens,
            history_tokens,
            user_tokens,
            telemetry.rag_tokens,
            len(history_msgs),
            kept_count,
            provider_count,
            provider_ms_total,
            slowest_field,
            telemetry.rag_lookup_ms,
            telemetry.assemble_ms,
            "1" if telemetry.summary_active else "0",
            "1" if telemetry.compaction_triggered else "0",
            "1" if aggressive else "0",
        )
        return messages, telemetry

    # ── helpers ───────────────────────────────────────────────────────────


