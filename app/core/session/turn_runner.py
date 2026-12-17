"""The single-turn orchestrator.

Replaces the old ``_AgentWrapper`` + ``AgentController`` + ``TurnTriage`` +
``ReasonActReflect`` stack. One ``run()`` call:

  1. Build prompt via :class:`PromptAssembler`.
  2. (Optional) Run a non-streaming ``chat_with_tools`` pass: if the model
     emits tool calls, dispatch them and append the tool messages to the
     prompt before streaming.
  3. Stream from Ollama (cancellable via ``stop_requested``).
  4. Parse ``[[reaction:X]]`` once at the start of the stream.
  5. Strip meta tags for display; emit incremental text via ``on_token``.
  6. Chunk text into sentences for TTS via ``on_tts_chunk``.
  7. Persist the user + assistant messages.
  8. Kick off background workers (summary).
"""
from __future__ import annotations

from app.core.memory.diary_journal import journal_metadata
from app.core.infra import timephrase
from app.core.conversation.comparison_report import ComparisonReport
from app.core.conversation.hidden_pick import choose_hidden_option, hidden_pick_reply
from app.core.conversation.walkthrough import turn as walkthrough_turn
from app.core.conversation.story_reply import read_story
from app.core.conversation import music_choice, painting_choice, work_choice
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.improv import DUET, IMPROV
from app.core.conversation.temporary_comparison import PLAY
from app.core.conversation.shared_item import RECALLED_CREDIT
from app.core.conversation.personal_account import choice_recall_prompt, personal_account
from app.core.conversation.recall_question import with_recall_scope
from app.core.conversation.reference_reply import read_reference_reply, reference_notes

from app.llm.turn_outcome import TurnOutcome
from app.llm.chat_completion_stream import ToolMarkupOnlyError

import json
import logging
import secrets
import threading
from collections import Counter
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, TYPE_CHECKING

from app.core.infra.chat_database import ChatDatabase
from app.core.voice.filler_injector import FillerInjector, pick_lookup_filler
from app.core.voice.pause_stream import speech_prefix_with_pauses
from app.core.infra.log_context import get_turn_id, reset_turn_id, set_turn_id
from app.llm.search.turn_receipts import SearchReceipts, active_searches
from app.core.conversation.lookup_request import asks_for_lookup, lookup_report
from app.core.conversation.action_status import previous_garden_action
from app.core.conversation.room_outcome import RoomChoices, exploration_hint, ground_room_reply
from app.core.world.watering_receipts import action_message
from app.core.session.prompt_assembler import (
    PromptAssembler,
    PromptTelemetry,
    _BLOCK_TIER_OF,
)
from app.core.session.prompt_prefix_telemetry import (
    emit_prefix_record,
    prompt_cache_sink_enabled,
)
from app.core.conversation.clarification_reply import (
    clarification_question, starts_clarification,
)
from app.core.services.response_text_service import (
    extract_diary_entries,
    parse_reaction_at_start,
    parse_reaction_stack_at_start,
    safe_visible_prefix,
    split_text_with_stage_directions,
    strip_all_meta_tags,
    touch_command,
)
from app.core.session.session_text_utils import (
    drain_tts_stream_chunks,
    prepare_tts_text,
    sanitize_assistant_text,
    sanitize_user_text,
    strip_speech_fillers,
)
from app.core.proactive.summary_worker import SummaryWorker
from app.core.session.tool_pass_gate import (
    BRAIN_CORE_FAMILIES,
    GateContext,
    GateDecision,
    select_active_tool_names,
    should_run_tool_pass,
)
from app.llm.ollama_client import OllamaClient, OllamaUsage
from app.llm.token_utils import (
    calibration_state,
    estimate_tokens,
    observe_actual_usage,
)

if TYPE_CHECKING:
    from app.core.memory.memory_store import MemoryStore
    from app.llm.embedder import Embedder


from app.core.services.memory_tags import REMEMBER_TAG_RE

_REMEMBER_TAG_RE = REMEMBER_TAG_RE

# ── forced-choice escape tool ─────────────────────────────────────────
# Chatty models (gpt-5-mini at any reasoning_effort) lose the implicit
# "text vs tool" coin-flip on ``tool_choice="auto"``: they narrate their
# intent ("I'll list the folders") instead of emitting the call. The fix
# is to force ``tool_choice="required"`` so the model MUST pick a tool,
# and to add this synthetic no-op tool as the "I don't actually need a
# tool" escape hatch. That reframes the decision from "text vs tool"
# (which the conversational prior always wins) to "which tool" (where the
# right tool for "what files can you see?" is obviously list_file_roots).
# It is never registered in the ToolRegistry; the turn pass strips it out
# and, when it's the only call, proceeds straight to narration.
_RESPOND_DIRECTLY_TOOL = "respond_directly"
_RESPOND_DIRECTLY_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": _RESPOND_DIRECTLY_TOOL,
        "description": (
            "Select this when NO other tool is needed and you can reply to "
            "the user directly from the conversation -- normal chat, "
            "opinions, banter, reactions, or anything you already know. "
            "This is the 'no tool needed' choice and does nothing on its "
            "own. Pick a real tool instead ONLY when the user needs "
            "information or an action you cannot produce yourself: listing "
            "or reading files, the current time/date, web facts, your saved "
            "memories, or changing your room."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}


def _tool_failure_content(detail: str) -> str:
    """Keep the dispatch outcome visible to the model alongside any partial result."""
    return json.dumps({"ok": False, "error": detail}, ensure_ascii=False)


# Stable header fragments emitted by ``app.core.tasks.cue_render``. When
# one is present in the system prompt a finished-task result is already
# in front of the model, so we relax ``tool_choice`` from "required" to
# "auto" — forcing a pick there just tempts the model to re-run the task
# it already finished (the exact bug the reply-on-complete work fixes).
# These MUST be distinctive enough that the persona's *explanation* of the
# finished-task cue (data/persona/aiko_companion.txt teaches Aiko what the
# block looks like, quoting "...reply now using the result below") does NOT
# trip the detector. The persona's paraphrase stops at "result below"; the
# real ``cue_render`` headers continue past it, so we key off that tail and
# the exact success-header (with its trailing colon). Keep these in lockstep
# with ``_REPLY_HEADER`` / ``_SUCCESS_HEADER`` in app.core.tasks.cue_render.
_FINISHED_TASK_SENTINELS = (
    "reply now using the result below. Do NOT start the task again",
    "Tasks that finished since your last message:",
)


# D3: tools whose dispatch is a multi-second network round-trip the turn
# blocks on. Aiko says what she's doing before one runs, so the pause
# reads as her looking something up rather than as the app hanging. The
# line is spoken only — never routed to ``on_token`` — so the transcript
# and the persisted message stay exactly the model's own words (the same
# contract ``FillerInjector`` keeps).
_SLOW_TOOLS = frozenset({"web_search"})


def _messages_have_finished_task_block(
    messages: list[dict[str, Any]],
) -> bool:
    """True when a finished-task cue/reply block is in the system prompt."""
    for msg in messages:
        if msg.get("role") != "system":
            continue
        content = msg.get("content")
        if isinstance(content, str) and any(
            sentinel in content for sentinel in _FINISHED_TASK_SENTINELS
        ):
            return True
    return False


log = logging.getLogger("app.turn_runner")


def log_turn_output(full_raw: str, *, grounded: bool) -> None:
    from app.core.infra import crash_logging
    if crash_logging.private_text_enabled:
        label = "grounded response" if grounded else "llm raw response"
        log.info("%s: %r", label, full_raw)
    log.info(
        "llm tags: reaction=%s outfit=%s motion=%s overlay=%s remember=%s",
        "Y" if "[[reaction:" in full_raw else "n",
        "Y" if "[[outfit:" in full_raw else "n",
        "Y" if "[[motion:" in full_raw else "n",
        "Y" if "[[overlay:" in full_raw else "n",
        "Y" if "[[remember" in full_raw else "n",
    )


TokenCallback = Callable[[str], None]
TtsChunkCallback = Callable[[str, str], None]
# Phase 1c: stage-direction earcon callback. Receives the kind name
# (``laugh`` / ``sigh`` / ``gasp`` / ``hum`` / ``tsk``) at the *exact*
# point in the stream where it appeared, so the TTS pipeline can
# splice the earcon between text chunks.
EarconCallback = Callable[[str], None]
"""Signature: ``(prepared_text, reaction)``."""

# Alexia bundle: ``[[overlay:NAME]]`` callback. Receives the overlay
# name (``sweat`` / ``blush`` / ``dizzy`` / ...) at the same point in
# the stream as the corresponding tag — TurnRunner forwards it to a
# WS event so the renderer pulses the matching parameter.
OverlayCallback = Callable[[str], None]

# ``[[outfit:NAME]]`` callback — sticky outfit override (pajamas / day).
# Sent to the SessionController which decides whether to apply it
# (might be ignored if the user has manually forced an outfit).
OutfitCallback = Callable[[str], None]

# ``[[motion:NAME]]`` callback — fire-and-forget motion playback.
# SessionController resolves the motion-file index in the rig and
# broadcasts an ``avatar_motion`` WS event for the renderer.
MotionCallback = Callable[[str], None]

# K31 soft physicality: ``[[touch:KIND]]`` callback for the first
# eligible tag on a completed reply. B7 widened it to carry the two
# optional fields ``(kind, emoji, label)``: built-ins ignore the extra
# fields, invented kinds use them for the badge. The SessionController
# threads this to ``avatar_mixin._emit_avatar_touch`` which (on
# dispatch) broadcasts an ``avatar_touch`` WS event AND records the
# gesture descriptor on the assistant message row's ``gestures`` column.
TouchCallback = Callable[[str, str, str], object]

StopPredicate = Callable[[], bool]


@dataclass(slots=True)
class TurnResult:
    text: str
    reaction: str
    usage: OllamaUsage = field(default_factory=OllamaUsage)
    aborted: bool = False
    duration_ms: float = 0.0
    telemetry: PromptTelemetry | None = None
    compactions_run: int = 0  # synchronous compactions invoked this turn
    first_token_ms: float | None = None  # Phase 1c: time-to-first-stream-delta
    filler_emitted: bool = False  # Phase 1c: did the slow-first-token filler fire?
    raw_text: str = ""  # Phase 4a: full pre-strip output (for tag extraction)
    # True when the LLM omitted ``[[reaction:X]]`` and we had to default to
    # ``neutral`` so the response still got spoken / side-channels still
    # dispatched. Surfaced by the MCP ``get_last_response_detail`` tool so
    # we can see at a glance whether grammar compliance is degrading.
    mood_fallback: bool = False
    # H1 + K4: the persisted ``messages`` row id for this turn's
    # assistant reply, exposed so post-turn flows can stamp the
    # parsed arc onto ``messages.arc`` without re-querying the DB.
    # ``None`` when the reply was empty / aborted and never persisted.
    assistant_message_id: int | None = None
    outcome: TurnOutcome | None = None
    search_receipts: SearchReceipts | None = None


class TurnRunner:
    def __init__(
        self,
        ollama: OllamaClient,
        db: ChatDatabase,
        prompt_assembler: PromptAssembler,
        *,
        model: str,
        context_window: int,
        max_tokens: int,
        temperature: float,
        summary_worker: SummaryWorker | None = None,
        memory_store: "MemoryStore | None" = None,
        embedder: "Embedder | None" = None,
        self_tagged_salience: float = 0.7,
        max_prompt_tokens_pct: float = 0.8,
        on_memory_added: Callable[[object], None] | None = None,
        tool_registry: "Any | None" = None,
        on_tool_call: Callable[[str, dict[str, Any]], None] | None = None,
        on_tool_result: Callable[[str, str, bool], None] | None = None,
        filler_threshold_ms: int = 800,
        filler_enabled: bool = True,
        speech_texture_spoken: bool = True,
        prepare_speech: Callable[[str], str] = prepare_tts_text,
        listen_extensions_provider: Callable[[], int] | None = None,
        tool_pass_gate_enabled: bool = True,
        tasks_active_provider: Callable[[], bool] | None = None,
        diary_allowed_provider: Callable[[], bool] | None = None,
        skill_router_enabled: bool = False,
        brain_core_families: "Iterable[str] | None" = None,
        delivery_provider: Callable | None = None,
        information_need_provider: Callable[[str], dict] | None = None,
        source_identity_provider: Callable[[], dict] | None = None,
    ) -> None:
        self._source_identity_provider = source_identity_provider
        self._ollama = ollama
        self._delivery_provider = delivery_provider
        self._information_need_provider = information_need_provider
        self._information_need_seen: tuple | None = None
        self._db = db
        self._prompt = prompt_assembler
        self._model = model
        self._context_window = max(2048, int(context_window))
        self._max_tokens = max(64, int(max_tokens))
        self._temperature = float(temperature)
        self._summary = summary_worker
        self._memory_store = memory_store
        self._embedder = embedder
        self._self_tagged_salience = max(0.0, min(1.0, float(self_tagged_salience)))
        self._max_prompt_tokens_pct = max(0.3, min(0.95, float(max_prompt_tokens_pct)))
        self._on_memory_added = on_memory_added
        self._tool_registry = tool_registry
        # Plugin-contributed brain fast-tool gate maps (set via
        # ``set_plugin_tool_gate`` once code plugins are activated). Empty
        # until then -- the built-in gate tables cover the builtins.
        self._plugin_tool_families: dict[str, str] = {}
        self._plugin_family_patterns: dict[str, Any] = {}
        self._on_tool_call = on_tool_call
        self._on_tool_result = on_tool_result
        self._stop = threading.Event()
        # Phase 1c: slow-first-token filler.
        self._filler = FillerInjector(
            threshold_ms=filler_threshold_ms,
            enabled=filler_enabled,
        )
        # K49: when false, the non-lexical disfluencies the persona invites
        # are dropped from the spoken stream only. The transcript keeps them
        # either way -- an engine with no phoneme control is the reason to
        # turn this off, and that is an audio problem, not a text one.
        self._speech_texture_spoken = bool(speech_texture_spoken)
        self._prepare_speech = prepare_speech
        # Best-effort carry-over of the previous reaction so the filler tone
        # matches recent texture. Updated at the end of each successful run.
        self._last_reaction: str | None = None
        # Phase 6 of listening_window_prefetch: callable that returns the
        # most recent live-capture extension count so the "turn done:"
        # log line can show how often hesitation extended the listening
        # window. Returns 0 when not in live voice mode.
        self._listen_extensions_provider = listen_extensions_provider
        # ── P14: heuristic tool-pass gate ─────────────────────────────
        # When enabled, banter turns with no tool-shaped signal skip the
        # forced ``chat_with_tools`` decision pass entirely (the largest
        # avoidable TTFT contributor). ``tasks_active_provider`` is an
        # optional continuity hook injected by SessionController — True
        # when any task is running / awaiting_input / paused, in which
        # case the pass always runs (the user's message may be the
        # answer a pending task is waiting for).
        self._tool_pass_gate_enabled = bool(tool_pass_gate_enabled)
        self._tasks_active_provider = tasks_active_provider
        self._diary_allowed_provider = diary_allowed_provider
        # True when the *previous* turn dispatched at least one real
        # tool — follow-ups like "and the other folder?" carry no
        # tool-shaped token of their own, so the gate lets them through.
        self._last_turn_dispatched_tool = False
        self._room_choices = RoomChoices()
        self._last_keepsake_read_session: str | None = None
        self._last_keepsake_slip: tuple[str, str] | None = None
        # One-shot MCP bypass (``force_tool_pass``): consumed on the
        # next turn whether or not the pass dispatches anything.
        self._tool_gate_force_next = False
        # Observability counters for the MCP ``get_tool_gate_state``
        # surface. ``_tool_pass_ms_total`` / ``_tool_pass_count`` give a
        # rolling average pass cost so skipped passes can be priced.
        self._tool_gate_last: GateDecision | None = None
        self._tool_gate_turns = 0
        self._tool_gate_skips = 0
        self._tool_pass_ms_total = 0.0
        self._tool_pass_count = 0
        # D3: set when this turn already spoke a "let me check" line ahead
        # of a slow tool, so the slow-first-token filler doesn't stack a
        # second interjection on top of it.
        self._spoke_slow_tool_notice = False
        # ── brain-lane skill router (progressive tool disclosure) ──────
        # When enabled, a tool-shaped turn exposes only the matched
        # families' tools plus the always-on core (time / recall / world),
        # instead of the whole registry. Off = today's behaviour (all
        # tools every gated turn). World is in the core so Aiko's
        # spontaneous room actions survive on any turn.
        self._skill_router_enabled = bool(skill_router_enabled)
        self._brain_core_families: frozenset[str] = (
            frozenset(brain_core_families)
            if brain_core_families is not None
            else BRAIN_CORE_FAMILIES
        )
        # Names sent on the last run pass (for MCP get_tool_gate_state).
        self._last_active_tools: list[str] | None = None
        # Token cost of the ``tools=`` payload on the last decision pass
        # (0 when the gate skipped it). Surfaced in the context widget.
        self._last_tool_schema_tokens: int = 0

    def set_tool_registry(self, registry: "Any | None") -> None:
        self._tool_registry = registry

    def set_plugin_tool_gate(
        self,
        families: "dict[str, str] | None",
        patterns: "dict[str, Any] | None",
    ) -> None:
        """Install plugin-contributed brain fast-tool gate maps.

        ``families`` maps a plugin tool name to its P14 family; ``patterns``
        maps a family to a compiled regex. Both overlay the built-in gate
        tables so plugin fast tools gate / narrow like builtins. Called by
        ``rebuild_tool_registry`` after code plugins are activated.
        """
        self._plugin_tool_families = dict(families or {})
        self._plugin_family_patterns = dict(patterns or {})

    def set_memory(
        self,
        store: "MemoryStore | None",
        embedder: "Embedder | None",
    ) -> None:
        self._memory_store = store
        self._embedder = embedder

    # ── public ────────────────────────────────────────────────────────

    @property
    def model(self) -> str:
        return self._model

    def update_runtime(
        self,
        *,
        client: Any | None = None,
        model: str | None = None,
        context_window: int | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        max_prompt_tokens_pct: float | None = None,
        filler_threshold_ms: int | None = None,
        filler_enabled: bool | None = None,
        speech_texture_spoken: bool | None = None,
        tool_pass_gate_enabled: bool | None = None,
        skill_router_enabled: bool | None = None,
        brain_core_families: "Iterable[str] | None" = None,
    ) -> None:
        # ``client`` lets a route edit swap
        # the chat-LLM backend (e.g. Ollama -> Gemini) without recreating
        # the TurnRunner. Existing in-flight turns keep their reference
        # because the attribute is captured into local variables at the
        # top of ``run()``; new turns pick up the new client.
        if client is not None:
            self._ollama = client
        if model is not None:
            self._model = model
        if context_window is not None:
            self._context_window = max(2048, int(context_window))
        if max_tokens is not None:
            self._max_tokens = max(64, int(max_tokens))
        if temperature is not None:
            self._temperature = float(temperature)
        if max_prompt_tokens_pct is not None:
            self._max_prompt_tokens_pct = max(0.3, min(0.95, float(max_prompt_tokens_pct)))
        if filler_threshold_ms is not None or filler_enabled is not None:
            self._filler.update_runtime(
                threshold_ms=filler_threshold_ms,
                enabled=filler_enabled,
            )
        if speech_texture_spoken is not None:
            self._speech_texture_spoken = bool(speech_texture_spoken)
        if tool_pass_gate_enabled is not None:
            self._tool_pass_gate_enabled = bool(tool_pass_gate_enabled)
        if skill_router_enabled is not None:
            self._skill_router_enabled = bool(skill_router_enabled)
        if brain_core_families is not None:
            self._brain_core_families = frozenset(brain_core_families)

    def request_stop(self) -> None:
        self._stop.set()

    @staticmethod
    def _dispatch_chunk_with_earcons(
        chunk: str,
        *,
        mood: str,
        on_tts_chunk: TtsChunkCallback,
        on_earcon: EarconCallback | None,
        on_overlay: OverlayCallback | None = None,
        on_outfit: OutfitCallback | None = None,
        on_motion: MotionCallback | None = None,
        strip_fillers: bool = False,
        prepare_speech: Callable[[str], str] = prepare_tts_text,
    ) -> None:
        """Phase 1c: split a sentence into text + stage-direction
        earcons and emit each piece in order.

        ``prepare_tts_text`` strips every ``[[...]]`` indiscriminately,
        so we MUST extract the earcon side-channel here before that
        runs. Pieces are dispatched in stream order so a sentence like
        "Yeah [[laugh]] right" plays "Yeah" → laugh-earcon → "right".

        Phase 3c: ``[[correct]]old[[/correct]]new`` blocks emit a
        synthetic ``tsk`` earcon at the correction boundary (right
        before the new text) so the avatar audibly catches itself,
        then the new text is spoken normally.

        Alexia bundle: ``[[overlay:NAME]]`` (transient pulse),
        ``[[outfit:NAME]]`` (sticky outfit override), and
        ``[[motion:NAME]]`` (Live2D motion playback) markers are all
        extracted in the same stream pass and forwarded via their
        respective callbacks, then stripped so the TTS pipeline
        never sees them.

        K49: ``strip_fillers`` drops non-lexical disfluencies from the
        spoken text. This is the right layer for it -- everything here is
        already the audio branch, so the transcript cannot be affected.
        """
        # Phase 3c: turn each [[correct]]…[[/correct]] into a tsk-earcon
        # marker so it lands in the same earcon channel everything else
        # uses. The replacement happens BEFORE
        # ``split_text_with_stage_directions`` so the boundary marker
        # interleaves with any other earcons in stream order.
        from app.core.services.response_text_service import (
            _CORRECTION_BLOCK_PATTERN,
            _MOTION_TAG_PATTERN,
            _OUTFIT_TAG_PATTERN,
            _OVERLAY_TAG_PATTERN,
            _TOUCH_TAG_PATTERN,
            consume_leading_prosody_tag,
        )

        # Fire avatar side-channel markers first (overlay / outfit /
        # motion / touch are all stage directions, not spoken).
        # Stripping them before the earcon split keeps the TTS flow
        # oblivious.
        if on_overlay is not None:
            for match in _OVERLAY_TAG_PATTERN.finditer(chunk):
                try:
                    on_overlay(match.group(1).strip().lower())
                except Exception:
                    log.debug("on_overlay raised", exc_info=True)
        chunk = _OVERLAY_TAG_PATTERN.sub("", chunk)
        if on_outfit is not None:
            for match in _OUTFIT_TAG_PATTERN.finditer(chunk):
                try:
                    on_outfit(match.group(1).strip().lower())
                except Exception:
                    log.debug("on_outfit raised", exc_info=True)
        chunk = _OUTFIT_TAG_PATTERN.sub("", chunk)
        if on_motion is not None:
            for match in _MOTION_TAG_PATTERN.finditer(chunk):
                try:
                    on_motion(match.group(1).strip().lower())
                except Exception:
                    log.debug("on_motion raised", exc_info=True)
        chunk = _MOTION_TAG_PATTERN.sub("", chunk)
        # Touch is dispatched once from the completed turn, independently of TTS.
        chunk = _TOUCH_TAG_PATTERN.sub("", chunk)

        chunk_with_tsk = _CORRECTION_BLOCK_PATTERN.sub("[[tsk]]", chunk)
        pieces = split_text_with_stage_directions(chunk_with_tsk)
        if not pieces:
            return
        for kind, content in pieces:
            if kind == "text":
                delivery, _ = consume_leading_prosody_tag(content)
                prepared = prepare_speech(content)
                if prepared and strip_fillers:
                    prepared = strip_speech_fillers(prepared)
                if prepared:
                    # K105 adds only a silent beat. Preserve this cue through
                    # cleanup for cadence, without enabling legacy rate/gain
                    # tags that were previously stripped at this boundary.
                    if delivery == "pause":
                        prepared = "[[prosody:pause]] " + prepared
                    on_tts_chunk(prepared, mood)
            elif kind == "earcon" and on_earcon is not None:
                try:
                    on_earcon(content)
                except Exception:
                    log.debug("on_earcon raised", exc_info=True)

    def run(
        self,
        session_key: str,
        user_text: str,
        *,
        on_token: TokenCallback | None = None,
        on_tts_chunk: TtsChunkCallback | None = None,
        on_earcon: EarconCallback | None = None,
        on_overlay: OverlayCallback | None = None,
        on_outfit: OutfitCallback | None = None,
        on_motion: MotionCallback | None = None,
        on_touch: TouchCallback | None = None,
        stop_requested: StopPredicate | None = None,
        resume_user_message_id: int | None = None,
        allow_empty_user: bool = False,
    ) -> TurnResult:
        # Allocate a short-lived correlation id so every nested log line
        # carries `turn=…`. Cleared in the finally below regardless of how
        # the inner body exits (success, return, exception).
        turn_id = secrets.token_hex(4)
        token = set_turn_id(turn_id)
        from app.core.conversation.delivery import current_delivery_id

        ledger = self._delivery_provider() if self._delivery_provider is not None else None
        delivery_id = (ledger.begin(session_key, user_turn=bool((user_text or "").strip()))
                       if ledger is not None else "")
        delivery_context = current_delivery_id.set(delivery_id)
        delivery_finished = False
        # P1 (perf backlog): start the per-turn embed counters on this
        # thread. ``_run_inner`` reads them via ``end_turn`` right
        # before the headline INFO log so the counters land both on
        # the log line *and* on ``result.telemetry``. The ``finally``
        # below calls ``end_turn`` again as a defensive cleanup -- it
        # returns ``(0, 0.0)`` on an already-ended turn, so the double
        # call never inflates the numbers, but it does guarantee that
        # an exception mid-flow doesn't leak counter state into the
        # next turn on the same thread.
        if self._embedder is not None:
            try:
                self._embedder.begin_turn()
            except Exception:
                log.debug("embedder.begin_turn failed", exc_info=True)
        owner = SearchReceipts(session_key, turn_id)
        search_token = active_searches.set(None if session_key.endswith(":noremember") else owner)
        outcome = TurnOutcome(model=self._model, user_message_id=resume_user_message_id)
        try:
            source = self._source_identity_provider() if self._source_identity_provider else {}
            outcome.provider_id = source.get("provider_id", "unknown")
            outcome.route_revision = source.get("route_revision", "")
            result = self._run_inner(
                session_key=session_key,
                user_text=user_text,
                on_token=on_token,
                on_tts_chunk=on_tts_chunk,
                on_earcon=on_earcon,
                on_overlay=on_overlay,
                on_outfit=on_outfit,
                on_motion=on_motion,
                on_touch=on_touch,
                stop_requested=stop_requested,
                resume_user_message_id=resume_user_message_id,
                allow_empty_user=allow_empty_user,
                outcome=outcome,
            )
            if ledger is not None:
                ledger.finish(
                    delivery_id, result.assistant_message_id,
                    aborted=bool(getattr(result, "aborted", False)),
                )
            delivery_finished = True
            if owner.searches and not result.aborted:
                result.search_receipts = owner
            return result
        except Exception as exc:
            # An ancillary failure after committing a reply must not rewrite
            # the provenance that listeners and delayed writers already saw.
            if outcome.assistant_message_id is None:
                outcome.fail(exc)
                try:
                    self._db.record_turn_outcome(session_key, outcome)
                except Exception:
                    log.exception("Could not record failed turn outcome")
            raise
        finally:
            if ledger is not None and not delivery_finished:
                ledger.finish(delivery_id, None, aborted=True)
            active_searches.reset(search_token)
            current_delivery_id.reset(delivery_context)
            if self._embedder is not None:
                try:
                    self._embedder.end_turn()
                except Exception:
                    log.debug(
                        "embedder.end_turn (cleanup) failed", exc_info=True,
                    )
            reset_turn_id(token)

    def _run_inner(
        self,
        *,
        session_key: str,
        user_text: str,
        on_token: TokenCallback | None,
        on_tts_chunk: TtsChunkCallback | None,
        on_earcon: EarconCallback | None,
        on_overlay: OverlayCallback | None,
        on_outfit: OutfitCallback | None,
        on_motion: MotionCallback | None,
        on_touch: TouchCallback | None,
        stop_requested: StopPredicate | None,
        resume_user_message_id: int | None,
        allow_empty_user: bool = False,
        outcome: TurnOutcome | None = None,
    ) -> TurnResult:
        outcome = outcome or TurnOutcome(model=self._model)
        self._stop.clear()
        cleaned_user = sanitize_user_text(user_text)
        if not cleaned_user and not allow_empty_user:
            return TurnResult(text="", reaction="neutral")

        # ``resume_user_message_id`` set: caller (voice merge in
        # ``SessionController.process_live_capture``) already updated the
        # existing user row in the chat DB with the merged text, so we
        # must NOT insert a duplicate ``role="user"`` row here. The id
        # is captured purely for the structured log line below.
        # Live main-wake passes ``allow_empty_user`` and must not mint a
        # fake user line.
        if resume_user_message_id is None and cleaned_user:
            outcome.user_message_id = self._db.add_message(
                session_id=session_key,
                role="user",
                content=cleaned_user,
                token_count=estimate_tokens(cleaned_user),
            )

        messages, telemetry = self._prompt.assemble_with_budget(
            session_key,
            cleaned_user,
            context_window=self._context_window,
            response_budget=self._max_tokens,
            current_user_message_id=outcome.user_message_id,
        )

        provider_failures = Counter(telemetry.provider_failures)

        # On projected overflow: fit *this* turn with an aggressive
        # reassembly and schedule the real summary in the background.
        #
        # P20: the summariser LLM call used to run *inline* here
        # (``compact_now``), stalling the turn for up to the worker's
        # ``timeout_seconds`` between user-send and first token — the
        # single worst-case latency spike in the system, landing on
        # exactly the turns that are already the heaviest. It was never
        # needed to *fit*: ``aggressive=True`` reassembly is guaranteed to
        # fit (it drops oldest raw history until system+user+history is
        # within budget), and the summary only adds to the system prompt,
        # so deferring it never hurts the fit. We therefore reassemble
        # aggressively for this turn (dropping the oldest raw history) and
        # push the summariser deadline to *now* so the next turn gets a
        # proper rolling summary instead of dropped context. ``compactions_run``
        # stays 0 — no synchronous compaction happens anymore.
        compactions_run = 0
        if telemetry.compaction_triggered:
            # The aggressive reassembly is what actually *fits* the turn, so
            # it must run whether or not a SummaryWorker is attached. Only the
            # background-compaction scheduling below is summary-worker gated —
            # otherwise a build without a summary worker (worker disabled) would
            # send the overflowing prompt to the model un-trimmed.
            log.info(
                "context overflow projected (est=%d > budget=%d); fitting this "
                "turn aggressively%s",
                telemetry.prompt_tokens_estimate, telemetry.budget_tokens,
                " and scheduling background compaction"
                if self._summary is not None else "",
            )
            if self._summary is not None:
                try:
                    self._summary.notify_compaction_soon(session_key)
                except Exception:
                    log.debug(
                        "notify_compaction_soon (overflow) failed", exc_info=True,
                    )
            messages, telemetry = self._prompt.assemble_with_budget(
                session_key,
                cleaned_user,
                context_window=self._context_window,
                response_budget=self._max_tokens,
                aggressive=True,
                current_user_message_id=outcome.user_message_id,
            )

            provider_failures.update(telemetry.provider_failures)

        # Per plan: "turn start" is tweaking-only telemetry, redundant with the
        # end-of-turn structured INFO line. Stays DEBUG so default-INFO logs
        # carry one entry per turn rather than two.
        log.debug(
            "turn start: model=%s session=%s ctx=%d max=%d msgs=%d est=%d resume_id=%s",
            self._model, session_key[:8], self._context_window, self._max_tokens,
            len(messages), telemetry.prompt_tokens_estimate,
            resume_user_message_id if resume_user_message_id is not None else "-",
        )

        # ── Pass 1: tool calling (optional, P14-gated) ───────────────────
        # If a tool registry is attached we let the model decide whether it
        # wants to call any tools before producing the spoken reply. Tool
        # results are appended as ``role="tool"`` messages and the prompt is
        # then sent through ``chat_stream`` for the user-facing reply.
        #
        # P14: the heuristic gate skips the decision pass entirely on turns
        # with no tool-shaped signal (the pass is a full non-streaming LLM
        # round-trip — the largest avoidable TTFT contributor). Continuity
        # signals (finished-task block, active tasks, previous turn used a
        # tool, MCP force flag) always run the pass; the kill-switch
        # ``agent.tool_pass_gate_enabled=false`` restores the old
        # always-run behaviour.
        # A skipped pass contributes zero. A real call with missing usage
        # makes the turn's cache total unknown, including after a retry.
        tool_usage = OllamaUsage(cached_tokens=0)
        self._last_tool_schema_tokens = 0
        # Per-turn lifetime: cleared here rather than inside the tool pass
        # so a turn the gate skips can't inherit a stale True and mute the
        # slow-first-token filler.
        self._spoke_slow_tool_notice = False
        def choose_private_ballot(options):
            nonlocal tool_usage
            pick, usage = choose_hidden_option(
                self._ollama, options, self._model, self._context_window, self._stop)
            if usage is not None:
                tool_usage = tool_usage.merge(usage)
            return pick

        drafting = getattr(telemetry, "practical_reply_kind", "") == "audience_draft"
        step_reply, repeated_step = ("", False) if drafting else walkthrough_turn(
            self._db, session_key, outcome.user_message_id, cleaned_user)
        if repeated_step:
            prior = self._db.execute_fetchone(
                "SELECT m.id,m.content FROM turn_outcomes o JOIN messages m "
                "ON m.id=o.assistant_message_id WHERE o.session_id=? AND o.user_message_id=? "
                "ORDER BY m.id DESC LIMIT 1", (session_key, outcome.user_message_id))
            if prior:
                return TurnResult(text=prior[1], reaction="neutral", assistant_message_id=prior[0],
                                  telemetry=telemetry)
            on_tts_chunk = None
        fixed_reply = "" if drafting else step_reply or hidden_pick_reply(
            self._db, session_key, outcome.user_message_id, (user_text or "").strip(), messages,
            choose_private_ballot,
        )
        if not fixed_reply and self._tool_registry is not None and len(self._tool_registry) > 0:
            decision_reason = (telemetry.concepts_surfaced.get("reason", "")
                               if telemetry.decision_reply else "")
            if getattr(telemetry, "garden_receipt", False) is True:
                decision_reason = "garden_receipt"
            checked = getattr(telemetry, "practical_reply_kind", "")
            if checked in ("private_reading", "audience_draft", "episode_discussion"):
                decision_reason = checked
            if getattr(telemetry, "opinion_guidance", "") in (
                    painting_choice.GUIDE, music_choice.GUIDE, work_choice.GUIDE):
                decision_reason = "reference_answer"
            if telemetry.decision_reply and checked in (
                "nickname_recall", "reaction_answer", "reference_answer",
            ):
                decision_reason = checked
            if getattr(telemetry, "opinion_guidance", "") in (IMPROV, DUET):
                decision_reason = "fictional_scene"
            if (getattr(telemetry, "practical_reply_kind", "") == "temporary_comparison"
                    or getattr(telemetry, "opinion_guidance", "") == PLAY):
                decision_reason = "temporary_comparison"
            self._room_choices.enter(session_key)
            gate_decision = self._gate_tool_pass(cleaned_user, messages,
                                                 decision_reason=decision_reason)
            telemetry.tool_gate_event = gate_decision.as_event()
            grounded_room = False
            if gate_decision.run:
                tool_pass_t0 = time.monotonic()
                exchange_start = len(messages)
                # Brain-lane skill router: narrow the tool schema list to
                # the matched families + always-on core when enabled.
                # ``None`` (router off / widen-case) sends the full set.
                allow = select_active_tool_names(
                    gate_decision,
                    self._tool_registry.names(),
                    core_families=self._brain_core_families,
                    router_enabled=self._skill_router_enabled,
                    extra_families=self._plugin_tool_families,
                )
                strict = gate_decision.reason in {"premise_recall", "keepsake_offer"}
                previous_action = previous_garden_action(cleaned_user)
                if previous_action:
                    available = set(self._tool_registry.names()) if allow is None else allow
                    if previous_action in available:
                        allow = available - {previous_action}
                        strict = True
                prior_room_change = self._room_choices.only_changes
                source_token = action_message.set(
                    None if session_key.endswith(":noremember") else outcome.user_message_id)
                try:
                    tool_usage = self._maybe_run_tool_pass(
                        messages, stop_requested=stop_requested, allow=allow,
                        strict_allow=strict,
                        room_context=not gate_decision.matched or "world" in gate_decision.matched,
                        room_question=cleaned_user,
                        optional_followup=(
                            gate_decision.reason == "room_followup"
                            or (gate_decision.reason == "last_turn_tool"
                                and self._last_keepsake_read_session == session_key)
                        ),
                        session_key=session_key,
                        on_tts_chunk=on_tts_chunk,
                    )
                except Exception:
                    tool_usage.cached_tokens = None
                    log.exception("tool pre-pass failed; falling back to plain stream")
                finally:
                    action_message.reset(source_token)
                grounded_room = ground_room_reply(
                    messages, exchange_start, cleaned_user, self._last_active_tools,
                    last_count=self._room_choices.last_count(cleaned_user),
                    followup=(gate_decision.reason == "room_followup" or
                              (prior_room_change and "world" in gate_decision.matched)))
                telemetry.tool_pass_ms = round(
                    (time.monotonic() - tool_pass_t0) * 1000.0, 2,
                )
                self._tool_pass_ms_total += telemetry.tool_pass_ms
                self._tool_pass_count += 1
            else:
                # Pass skipped: this turn dispatches nothing, so the
                # continuity flag for the NEXT turn clears here
                # (``_maybe_run_tool_pass`` owns it on the run path).
                self._last_turn_dispatched_tool = False
                self._room_choices.start_pass()
                self._last_keepsake_read_session = None
                self._last_keepsake_slip = None
                self._tool_gate_skips += 1
            # Cost of the tool-schema payload on the decision pass (0 when
            # skipped). Rides a different LLM call than the streamed reply,
            # so it's tracked separately from ``system_tokens``.
            telemetry.tool_schema_tokens = self._last_tool_schema_tokens
            # Tool-pass appendments grow the prompt; refresh telemetry so the
            # post-turn metrics reflect what actually got streamed.
            if grounded_room or tool_usage.prompt_tokens or tool_usage.completion_tokens:
                tool_text_total = self._estimate_messages_tokens(messages)
                # Hardening: the appended tool-call + tool-result messages can
                # push the prompt back over budget (a large tool result on an
                # already-full turn). Re-trim the oldest raw history in place —
                # preserving the system prompt, the current user message, and
                # the whole tool exchange — so the streaming pass still fits.
                if tool_text_total > telemetry.budget_tokens > 0:
                    tool_text_total, retrimmed = self._retrim_messages_to_budget(
                        messages, telemetry.budget_tokens,
                    )
                    if retrimmed:
                        log.info(
                            "tool-pass overflow: re-trimmed %d history msg(s) to "
                            "refit budget (est=%d budget=%d)",
                            retrimmed, tool_text_total, telemetry.budget_tokens,
                        )
                telemetry.tool_tokens = max(
                    0, tool_text_total - telemetry.prompt_tokens_estimate,
                )
                telemetry.prompt_tokens_estimate = tool_text_total

        # Streaming bookkeeping. ``full`` is grown in place (``+= delta``)
        # rather than re-``join``-ing a list every token: CPython amortises
        # string concatenation to linear, so the stream loop no longer pays
        # O(n^2) allocation churn on long replies (P18).
        tool_calls = sum(1 for m in messages if m.get("role") == "tool")
        lookup_requested = asks_for_lookup(cleaned_user)
        searched = any(m.get("role") == "tool" and m.get("name") == "web_search" for m in messages)
        # A dispatched tool may have supplied newer evidence or performed
        # another requested action. Let the model report its result normally.
        decision_reply = fixed_reply or telemetry.decision_reply
        if fixed_reply:
            telemetry.practical_reply_kind = "walkthrough" if step_reply else "hidden_pick"
        if (tool_calls and not fixed_reply) or not isinstance(decision_reply, str):
            decision_reply = ""
        sources = getattr(telemetry, "lookup_sources", None)
        report_lookup = (lookup_report(messages, sources)
                         if (lookup_requested or searched) and not decision_reply
                         and isinstance(sources, tuple) else None)
        if report_lookup and not report_lookup.sources:
            decision_reply = report_lookup.unresolved
            telemetry.practical_reply_kind = "lookup_unresolved"
        account = None
        if not (decision_reply or report_lookup or drafting or lookup_requested
                or getattr(telemetry, "practical_reply_kind", "")):
            account = personal_account(
                cleaned_user, messages, getattr(telemetry, "recalled_accounts", ()),
                self._db, session_key, outcome.user_message_id,
            )
            if account and not account.choice:
                decision_reply = account.answer
                telemetry.practical_reply_kind = "personal_account"
        full = body = ""
        mood: str | None = "neutral" if decision_reply else None
        ui_sent_chars = 0       # chars of meta-stripped body already sent to UI
        tts_appended_chars = 0  # chars of meta-stripped body already routed to TTS
        tts_buffer = ""         # rolling buffer of body chars not yet spoken
        aborted = False
        first_delta_seen = False
        first_token_ms: float | None = None
        t0 = time.monotonic()

        # Phase 1c: arm slow-first-token filler. Disarmed on first delta.
        # Skipped when the tool pass already announced a slow lookup: she
        # has just said "hang on, let me check", and a "Hmm," on top of it
        # sounds like two false starts rather than one held beat.
        from app.core.touch.conversation_gestures import expression_prompt, wants_wordless

        if (not decision_reply and not self._spoke_slow_tool_notice
                and not wants_wordless(cleaned_user)):
            self._filler.arm(
                on_tts_chunk,
                carry_over_reaction=self._last_reaction,
            )

        try:
            report = getattr(telemetry, "comparison_report", None)
            assessment = ""
            if not decision_reply and report_lookup:
                assessment = report_lookup.answer(
                    self._ollama, cleaned_user, model=self._model, stop_event=self._stop,
                    context_window=self._context_window,
                )
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
                mood = "neutral"
            elif not decision_reply and not tool_calls and isinstance(report, ComparisonReport):
                assessment = report.assess(
                    self._ollama, model=self._model, context_window=self._context_window,
                    stop_event=self._stop,
                )
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
                if assessment and not aborted:
                    mood = "neutral"
                    telemetry.comparison_assessed = True
            elif (not decision_reply and not tool_calls
                  and getattr(telemetry, "story_read", False) is True):
                assessment = read_story(
                    self._ollama, messages, model=self._model, stop_event=self._stop,
                    options={"temperature": self._temperature, "num_ctx": self._context_window,
                             "num_predict": min(self._max_tokens, 240)
                             if self._max_tokens > 0 else 240,
                             "prompt_cache_key": session_key},
                )
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
            elif (not aborted and not decision_reply
                  and isinstance(getattr(telemetry, "opinion_guidance", None), str)
                  and telemetry.opinion_guidance
                  and (not tool_calls or telemetry.opinion_guidance == RECALLED_CREDIT)):
                assessment = read_opinion(
                    self._ollama, messages, telemetry.opinion_guidance, model=self._model,
                    album_sources=getattr(telemetry, "album_sources", ()),
                    catalogue_cards=getattr(telemetry, "catalogue_cards", ()),
                    recalled_accounts=getattr(telemetry, "recalled_accounts", ()),
                    options={"temperature": self._temperature, "num_ctx": self._context_window,
                             "num_predict": min(self._max_tokens, 320)
                             if self._max_tokens > 0 else 320,
                             "prompt_cache_key": session_key}, stop_event=self._stop)
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
            repair = getattr(telemetry, "repair_question", "")
            if (isinstance(repair, str) and repair and not assessment and not decision_reply
                    and not aborted and not tool_calls
                    and not any(m.get("images") for m in messages)):
                from app.core.memory.detail_repair import choose_reply

                assessment = choose_reply(
                    self._ollama, messages, repair, model=self._model, stop_event=self._stop,
                    options={"temperature": self._temperature, "num_ctx": self._context_window,
                             "num_predict": min(self._max_tokens, 384)
                             if self._max_tokens > 0 else 384, "prompt_cache_key": session_key})
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
            recalled_gap = getattr(telemetry, "recalled_reference_gap", False) is True
            if (not decision_reply and not assessment and not aborted
                    and (tool_calls or recalled_gap)
                    and (notes := reference_notes(messages, cleaned_user,
                                                  recalled_gap=recalled_gap))):
                assessment = read_reference_reply(
                    self._ollama, messages, notes, question=cleaned_user, model=self._model,
                    options={"temperature": self._temperature, "num_ctx": self._context_window,
                             "num_predict": min(self._max_tokens, 384)
                             if self._max_tokens > 0 else 384,
                             "prompt_cache_key": session_key}, stop_event=self._stop,
                )
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
                mood = "neutral"
            if account and account.choice and not (decision_reply or assessment or aborted):
                end = max(i for i, m in enumerate(messages) if m.get("role") == "user")
                preference = {**messages[end], "content": account.choice +
                              " Just name your own pick in a few words."}
                pick = "".join(self._ollama.chat_stream(
                    [*messages[:end], preference], model=self._model, stop_event=self._stop,
                    surface="turn_stream",
                    options={"temperature": self._temperature, "num_ctx": self._context_window,
                             "num_predict": min(self._max_tokens, 160)
                             if self._max_tokens > 0 else 160, "prompt_cache_key": session_key},
                )).strip()
                aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
                assessment = (pick + " " + account.answer).strip()
                telemetry.practical_reply_kind = "personal_account_choice"
            receipts = active_searches.get()
            if report_lookup and receipts is not None:
                source = report_lookup.answer_source
                receipts.answer_sources = frozenset([source] if source else [])
            if aborted:
                stream = ()
            elif decision_reply or assessment:
                stream = (decision_reply or assessment,)
            else:
                reply_messages = messages
                if on_touch is not None and not tool_calls and not drafting:
                    reply_messages = expression_prompt(
                        messages, cleaned_user, blocked=telemetry.waiting_gestures,
                    )
                if not drafting and not tool_calls:
                    reply_messages = choice_recall_prompt(reply_messages, cleaned_user)
                if not drafting:
                    reply_messages = with_recall_scope(
                        reply_messages, cleaned_user,
                        concepts=getattr(telemetry, "concepts_surfaced", None),
                        recalled=bool(getattr(telemetry, "rag_tokens", 0)),
                    )
                stream = self._ollama.chat_stream(
                    reply_messages,
                    options={
                        "temperature": self._temperature,
                        "num_predict": self._max_tokens,
                        "num_ctx": self._context_window,
                        # Stable per-conversation caching hint for the Responses surface.
                        "prompt_cache_key": session_key,
                    },
                    model=self._model,
                    stop_event=self._stop,
                    surface="turn_stream",
                )
            for delta in stream:
                if not first_delta_seen:
                    first_delta_seen = True
                    first_token_ms = (time.monotonic() - t0) * 1000.0
                    # Cancel filler watchdog. If it already fired, the
                    # filler chunk is in the TTS queue and the real reply
                    # will follow it; nothing else to do.
                    self._filler.disarm()
                if self._is_stop_requested(stop_requested):
                    aborted = True
                    self._stop.set()
                    break
                full += delta

                # Strip the leading [[reaction:X]] tag once (and only once),
                # then operate on the body text afterwards. Phase 3
                # stacked reactions ``[[reaction:A+B]]`` route the
                # primary (A) into ``mood`` as before; companions (B,
                # C, ...) fire as long-duration overlay pulses on top
                # so the stacked emotional texture lands at the
                # renderer.
                if mood is None:
                    parsed_mood, companions, body_after_react = (
                        parse_reaction_stack_at_start(full)
                    )
                    if parsed_mood is not None:
                        mood = parsed_mood
                        if on_overlay is not None:
                            for companion in companions:
                                try:
                                    on_overlay(companion)
                                except Exception:
                                    log.debug(
                                        "on_overlay (reaction companion) raised",
                                        exc_info=True,
                                    )
                    body = body_after_react if parsed_mood is not None else full
                else:
                    _m, body = parse_reaction_at_start(full)
                    if _m is None:
                        body = full
                if starts_clarification(body):
                    # Only the host-rendered question reaches the final flush.
                    continue

                # Use the streaming-safe prefix so partial tokens like "[[spo"
                # never reach the UI / TTS. Anything past the last unresolved
                # `[` is held back until the next delta arrives.
                visible = safe_visible_prefix(body)

                if (on_token is not None and len(visible) > ui_sent_chars
                        and (ui_sent_chars or visible.strip())):
                    on_token(visible[ui_sent_chars:])
                    ui_sent_chars = len(visible)

                if on_tts_chunk is not None and mood is not None:
                    spoken = speech_prefix_with_pauses(body)
                    new_tts_chars = spoken[tts_appended_chars:]
                    if new_tts_chars:
                        tts_buffer += new_tts_chars
                        tts_appended_chars = len(spoken)
                        chunks, tts_buffer = drain_tts_stream_chunks(
                            tts_buffer, flush=False,
                        )
                        for chunk in chunks:
                            self._dispatch_chunk_with_earcons(
                                chunk,
                                mood=mood or "neutral",
                                on_tts_chunk=on_tts_chunk,
                                on_earcon=on_earcon,
                                on_overlay=on_overlay,
                                on_outfit=on_outfit,
                                on_motion=on_motion,
                                strip_fillers=not self._speech_texture_spoken,
                                prepare_speech=self._prepare_speech,
                            )

        except ToolMarkupOnlyError:
            from app.llm.tools.keepsake_box import keepsake_read_receipt_reply

            if self._stop.is_set() or self._is_stop_requested(stop_requested):
                aborted = True
            else:
                reply = keepsake_read_receipt_reply(messages)
                if full.strip() or not reply:
                    raise
                full = body = reply
                log.info("keepsake read receipt supplied reply after empty narration")
        except Exception as exc:
            self._filler.disarm()
            log.warning("stream failed: %s", exc)
            raise
        finally:
            # Belt-and-braces: ensure the watchdog is never left armed.
            self._filler.disarm()

        # A client may stop cooperatively without yielding another delta.
        aborted = aborted or self._stop.is_set() or self._is_stop_requested(stop_requested)
        question = clarification_question(body)
        if question is not None:
            full = "" if aborted else question
        if decision_reply:
            reason = {"decision_exchange": "quoted_exchange",
                      "reviewed_comparison": "reviewed_comparison",
                      "occasion_frequency": "occasion_frequency"}.get(
                telemetry.concepts_surfaced.get("reason"), "decision_clarification",
            )
            stream_usage = OllamaUsage(
                done_reason=telemetry.practical_reply_kind or reason,
                cached_tokens=0 if tool_usage.prompt_tokens else None,
            )
        else:
            stream_usage = self._ollama.last_usage
        outcome.finish(
            reason=stream_usage.done_reason, cancelled=aborted,
            has_answer=bool(strip_all_meta_tags(full).strip()),
        )
        if outcome.status == "empty":
            from app.core.services.response_text_service import extract_sleep_decisions
            if extract_sleep_decisions(full):
                outcome.status = "control_only"
        full_raw = full
        if mood is None:
            # Phase 3 stack form: route the primary into ``mood`` and
            # fire companions through ``on_overlay`` so the renderer
            # still gets the stacked texture even when the streaming
            # parser missed it (e.g. the tag arrived in a single
            # final delta).
            parsed_mood, companions, full_raw = parse_reaction_stack_at_start(
                full_raw,
            )
            if parsed_mood is not None:
                mood = parsed_mood
                if on_overlay is not None:
                    for companion in companions:
                        try:
                            on_overlay(companion)
                        except Exception:
                            log.debug(
                                "on_overlay (reaction companion) raised",
                                exc_info=True,
                            )
        log_turn_output(full_raw, grounded=bool(decision_reply))
        # Mood fallback: when the LLM forgets ``[[reaction:X]]`` the
        # streaming branch's ``mood is not None`` gate suppressed every
        # TTS chunk for the whole turn. Default to ``neutral`` here so
        # the final-flush path below picks up the full body in one go.
        mood_fallback = False
        if mood is None:
            mood = "neutral"
            mood_fallback = True
            log.info(
                "mood fallback: defaulting to neutral (LLM omitted "
                "[[reaction:X]] tag)",
            )
        # Side-channel dispatch from the un-stripped raw text. The
        # per-chunk path inside ``_dispatch_chunk_with_earcons`` runs
        # against ``tts_buffer`` which is filled from
        # ``safe_visible_prefix(body)`` -- and that helper already
        # strips overlay/outfit/motion tags via ``strip_all_meta_tags``
        # before the dispatcher ever sees them. End result: per-chunk
        # ``on_outfit`` / ``on_motion`` / ``on_overlay`` were silently
        # never firing, even on the happy ``[[reaction:X]]`` path. Run
        # the extraction once here against ``full_raw`` (the only copy
        # of the text that still carries the tags) so the callbacks
        # fire exactly once per tag, in stream order, regardless of
        # whether the reaction tag was emitted.
        from app.core.services.response_text_service import (
            _MOTION_TAG_PATTERN,
            _OUTFIT_TAG_PATTERN,
            _OVERLAY_TAG_PATTERN,
            _TOUCH_TAG_PATTERN,
        )

        quiet_gesture = None
        if outcome.learning_eligible:
            if on_overlay is not None:
                for match in _OVERLAY_TAG_PATTERN.finditer(full_raw):
                    try:
                        on_overlay(match.group(1).strip().lower())
                    except Exception:
                        log.debug("on_overlay raised", exc_info=True)
            if on_outfit is not None:
                for match in _OUTFIT_TAG_PATTERN.finditer(full_raw):
                    try:
                        on_outfit(match.group(1).strip().lower())
                    except Exception:
                        log.debug("on_outfit raised", exc_info=True)
            if on_motion is not None:
                for match in _MOTION_TAG_PATTERN.finditer(full_raw):
                    try:
                        on_motion(match.group(1).strip().lower())
                    except Exception:
                        log.debug("on_motion raised", exc_info=True)
        # A nonverbal reply must be a complete, standalone action. A partial
        # tag, another control (including sleep), or a failed stream is not one.
        _, _, action_body = parse_reaction_stack_at_start(full_raw)
        quiet = (outcome.status == "empty" and not allow_empty_user and not tool_calls
                 and _TOUCH_TAG_PATTERN.fullmatch(action_body.strip()) is not None)
        if quiet or outcome.learning_eligible:
            if on_touch is not None:
                from app.core.touch.conversation_gestures import (
                    asks_about_gesture, requests_physical_space,
                )

                match = _TOUCH_TAG_PATTERN.search(full_raw)
                if match and not (
                    requests_physical_space(user_text) or asks_about_gesture(user_text)
                ):
                    from app.core.touch.gesture_preferences import blocks_action, waiting_kinds

                    action = touch_command(match)
                    try:
                        blocked = set(telemetry.waiting_gestures)
                        # Another window may have set a boundary during generation.
                        if outcome.user_message_id:
                            blocked.update(waiting_kinds(
                                self._db, session_key, "", after_id=outcome.user_message_id,
                            ))
                        if not blocks_action(blocked, action.kind, action.label):
                            report = on_touch(action.kind, action.emoji, action.label)
                            if quiet and getattr(report, "dispatched", False) is True:
                                gesture = report.gesture
                                quiet_gesture = dict(kind=gesture.kind, label=gesture.label,
                                                     emoji=gesture.emoji)
                                outcome.status = "gesture_only"
                    except Exception:
                        log.debug("touch dispatch failed", exc_info=True)
        from app.core.services.memory_tags import notes_only

        private_only = (outcome.status == "empty" and not allow_empty_user and not tool_calls
                        and notes_only(action_body))
        unfinished_correction = (
            outcome.status == "empty" and not allow_empty_user and not tool_calls
            and action_body.lstrip().casefold().startswith("[[correct]]")
            and "[[/correct]]" not in action_body.casefold()
        )
        retry_words = (quiet and quiet_gesture is None) or private_only or unfinished_correction
        if retry_words and not self._stop.is_set():
            # One words-only attempt. Never repeat the tool pass or give the
            # model private text to recite. Only a completed reply can teach.
            instruction = (
                "Reply briefly to the last message in plain words. No tags, actions or "
                "claims of saving anything." if private_only or unfinished_correction else
                "The action was not delivered. Respect their boundaries. Reply briefly in "
                "plain words only, without action tags or claims that you did it."
            )
            retry = [*messages, {"role": "user", "content": instruction}]
            fallback = []
            for delta in self._ollama.chat_stream(
                retry, model=self._model, stop_event=self._stop, surface="turn_stream",
                options={"num_ctx": self._context_window, "temperature": self._temperature,
                         "num_predict": min(self._max_tokens, 128)
                         if self._max_tokens > 0 else 128, "prompt_cache_key": session_key},
            ):
                if self._stop.is_set() or self._is_stop_requested(stop_requested):
                    self._stop.set()
                    break
                fallback.append(delta)
            aborted = self._stop.is_set() or self._is_stop_requested(stop_requested)
            last = self._ollama.last_usage
            stream_usage = stream_usage.merge(last)
            full_raw = "" if aborted else strip_all_meta_tags("".join(fallback)).strip()
            outcome.finish(reason=last.done_reason, cancelled=aborted, has_answer=bool(full_raw))
            if private_only and outcome.learning_eligible:
                full_raw += action_body.strip()
        # Reconcile against the SAME normalization the streaming path used.
        # The streamed `visible` (and therefore `ui_sent_chars` /
        # `tts_appended_chars`) is derived from the reaction-parsed body,
        # and `parse_reaction_stack_at_start` does `.lstrip("\n")` on the
        # tail — so the newline after `[[reaction:X]]\n` is gone. Running
        # `strip_all_meta_tags(full_raw)` here instead would keep that
        # leading newline (the helper intentionally does not `.strip()`),
        # making `body_text` one char longer than what was streamed. The
        # catch-up flush below would then re-emit the message's final
        # character to both the UI (a doubled trailing char, e.g.
        # "later..") and the TTS buffer (a lone "." synthesized as a
        # garbled micro-utterance after a pause). Pre-stripping the
        # reaction stack keeps the offsets aligned so the flush only fires
        # for genuinely-held-back tails.
        _, _, body_after_reaction = parse_reaction_stack_at_start(full_raw)
        body_text = strip_all_meta_tags(body_after_reaction)
        spoken_text = speech_prefix_with_pauses(body_after_reaction, streaming=False)
        # Final-flush: emit any tail that the streaming holdback was sitting on
        # (e.g. a "[[" that turned out NOT to be a tag) so the UI bubble lands
        # in the same state as the persisted message.
        if on_token is not None and len(body_text) > ui_sent_chars and body_text.strip():
            on_token(body_text[ui_sent_chars:])
            ui_sent_chars = len(body_text)
        if (
            on_tts_chunk is not None
            and mood is not None
            and len(spoken_text) > tts_appended_chars
        ):
            tts_buffer += spoken_text[tts_appended_chars:]
            tts_appended_chars = len(spoken_text)
        cleaned = sanitize_assistant_text(body_text)

        # Flush any trailing TTS buffer (final sentence without terminator).
        if on_tts_chunk is not None and not aborted and tts_buffer.strip():
            chunks, _ = drain_tts_stream_chunks(tts_buffer, flush=True)
            for chunk in chunks:
                self._dispatch_chunk_with_earcons(
                    chunk,
                    mood=mood or "neutral",
                    on_tts_chunk=on_tts_chunk,
                    on_earcon=on_earcon,
                    on_overlay=on_overlay,
                    on_outfit=on_outfit,
                    on_motion=on_motion,
                    strip_fillers=not self._speech_texture_spoken,
                    prepare_speech=self._prepare_speech,
                )

        # Adaptive tokenizer calibration: the streaming pass just reported the
        # model's *true* prompt-token count for the exact ``messages`` we sent.
        # Fold the observed chars/token ratio into the estimator's slow EMA so
        # future budget maths track this model's real tokenizer. We subtract
        # per-message framing (which the model counts but our char sum does not)
        # so the ratio isn't biased by message count. Best-effort.
        try:
            stream_prompt_tokens = int(stream_usage.prompt_tokens)
            if stream_prompt_tokens > 0:
                prompt_chars = sum(
                    len(m.get("content", "") or "") for m in messages
                )
                content_tokens = stream_prompt_tokens - len(messages) * 4
                observe_actual_usage(prompt_chars, content_tokens)
        except Exception:
            log.debug("token calibration observe failed", exc_info=True)

        # Merge the tool-pass usage into the streaming-pass usage so the turn
        # totals reflect every Ollama call we made. NOTE: ``merge`` ADDS the
        # per-pass prompt tokens, so ``usage.prompt_tokens`` is the turn's
        # TOTAL billed prompt tokens — NOT the context-window occupancy.
        usage = stream_usage.merge(tool_usage)
        duration_ms = (time.monotonic() - t0) * 1000.0

        # Context-window occupancy is a PER-CALL property: the tool decision
        # pass and the streaming reply pass each re-send their own copy of the
        # (large) system prompt, so the merged sum above double-counts that
        # prefix and overstates how full the window actually got (~2x on tool
        # turns — a ~37k streaming call reads as ~68k). Use the LARGEST single
        # call for the occupancy readout + the compaction trigger.
        context_prompt_tokens = max(
            int(stream_usage.prompt_tokens),
            int(tool_usage.prompt_tokens),
        )
        if telemetry is not None:
            telemetry.context_prompt_tokens = context_prompt_tokens

        # Decide whether to schedule a proactive (background) compaction
        # because this turn left the prompt close to the limit.
        if (
            context_prompt_tokens > 0
            and self._context_window > 0
            and self._summary is not None
        ):
            prompt_pct = context_prompt_tokens / float(self._context_window)
            if prompt_pct >= self._max_prompt_tokens_pct:
                try:
                    self._summary.notify_compaction_soon(session_key)
                    log.info(
                        "prompt at %.0f%% of ctx; scheduling background compaction",
                        prompt_pct * 100.0,
                    )
                except Exception:
                    log.debug("notify_compaction_soon failed", exc_info=True)

        assistant_message_id: int | None = None
        if quiet_gesture is not None:
            # Store the badge atomically. No invented dialogue, self-tags or
            # assistant-text learning for an action with no speech.
            assistant_message_id = self._db.add_message(
                session_id=session_key, role="assistant", content="", outcome=outcome,
                token_count=stream_usage.answer_tokens or 0, gesture_only=quiet_gesture,
            )
        elif cleaned and outcome.learning_eligible:
            assistant_message_id = self._db.add_message(
                session_id=session_key,
                role="assistant",
                content=cleaned,
                token_count=(stream_usage.answer_tokens or estimate_tokens(cleaned)),
                outcome=outcome,
            )
            self._extract_self_tagged_memories(
                full_raw,
                session_key=session_key,
                assistant_message_id=assistant_message_id,
                lookup_turn=(lookup_requested or searched or (
                    isinstance(sources, (list, tuple))
                    and any(label == "Saved Wikidata entry" for label, _ in sources)
                )),
            )
            self._extract_diary_memories(
                full_raw,
                session_key=session_key,
                assistant_message_id=assistant_message_id,
            )
            self._post_turn(session_key)
        else:
            self._db.record_turn_outcome(session_key, outcome)

        # Per plan: one structured INFO line per turn so a single grep
        # (e.g. `turn=abc12345`) yields the headline metrics. The order of
        # key=value pairs is part of the contract documented in
        # AGENTS.md "Debugging via logs".
        ctx_pct = (
            (context_prompt_tokens / self._context_window) * 100.0
            if self._context_window and context_prompt_tokens
            else 0.0
        )
        listen_extensions = 0
        if self._listen_extensions_provider is not None:
            try:
                listen_extensions = int(self._listen_extensions_provider() or 0)
            except Exception:
                listen_extensions = 0
        # P1: read the embedder's per-turn counters and stamp them on
        # telemetry so the headline log line below can include them.
        # Public ``run()`` also calls ``end_turn`` in its finally as a
        # defensive cleanup -- safe because ``end_turn`` returns
        # ``(0, 0.0)`` on a thread that doesn't currently have an
        # active turn, so a double-end never inflates the numbers.
        if self._embedder is not None:
            peek_wait = getattr(self._embedder, "peek_turn_wait_stats", None)
            if callable(peek_wait):
                try:
                    telemetry.embed_waits, telemetry.embed_wait_ms = peek_wait()
                except Exception:
                    log.debug("embedder wait metrics unavailable", exc_info=True)
            try:
                embed_calls, embed_ms = self._embedder.end_turn()
            except Exception:
                log.debug("embedder.end_turn failed", exc_info=True)
                embed_calls, embed_ms = (0, 0.0)
            telemetry.embed_calls = int(embed_calls)
            telemetry.embed_ms = round(float(embed_ms), 2)
        cached_pct = usage.cached_tokens_pct
        log.info(
            "turn done: chars=%d mood=%s prompt=%d completion=%d "
            "cached=%s cached_pct=%s ctx_pct=%.1f "
            "first_token_ms=%s total_ms=%.0f eval_ms=%.0f tools=%d "
            "compactions=%d filler=%s aborted=%s mood_fallback=%s "
            "rag_prefetch=%s prebuild=%s listen_extensions=%d "
            "embed_calls=%d embed_ms=%.0f embed_waits=%d embed_wait_ms=%.0f "
            "assemble_ms=%.0f rag_lookup_ms=%.0f context_stage_ms=%s "
            "graph_stage_ms=%s tool_gate=%s tool_pass_ms=%.0f provider_failures=%s",
            len(cleaned),
            mood or "neutral",
            usage.prompt_tokens,
            usage.completion_tokens,
            usage.cached_tokens if usage.cached_tokens is not None else "unknown",
            cached_pct if cached_pct is not None else "unknown",
            ctx_pct,
            f"{first_token_ms:.0f}" if first_token_ms is not None else "-",
            duration_ms,
            usage.eval_duration_ms,
            tool_calls,
            compactions_run,
            "1" if self._filler.fired else "0",
            "1" if aborted else "0",
            "1" if mood_fallback else "0",
            telemetry.rag_prefetch_event,
            telemetry.slice_cache_event,
            listen_extensions,
            telemetry.embed_calls,
            telemetry.embed_ms,
            telemetry.embed_waits,
            telemetry.embed_wait_ms,
            telemetry.assemble_ms,
            telemetry.rag_lookup_ms,
            {name: round(ms, 1) for name, ms in telemetry.context_stage_ms.items()},
            {name: round(ms, 1) for name, ms in telemetry.graph_stage_ms.items()},
            telemetry.tool_gate_event,
            telemetry.tool_pass_ms,
            dict(provider_failures),
        )

        # P44: the same turn, in machine-readable form, in its own file.
        # Off unless ``logging.prompt_cache_log_enabled`` is set.
        self._emit_prompt_cache_record(
            session_key=session_key,
            telemetry=telemetry,
            usage=usage,
            messages=messages,
            stream_prompt_tokens=int(stream_usage.prompt_tokens),
            tool_prompt_tokens=int(tool_usage.prompt_tokens),
            context_prompt_tokens=context_prompt_tokens,
            ctx_pct=ctx_pct,
            first_token_ms=first_token_ms,
            duration_ms=duration_ms,
        )

        # Carry-over for the *next* turn's filler tone.
        if outcome.learning_eligible:
            self._last_reaction = mood or self._last_reaction

        return TurnResult(
            text=cleaned,
            reaction=mood or "neutral",
            usage=usage,
            aborted=aborted,
            duration_ms=duration_ms,
            telemetry=telemetry,
            compactions_run=compactions_run,
            first_token_ms=first_token_ms,
            filler_emitted=self._filler.fired,
            raw_text=full_raw,
            mood_fallback=mood_fallback,
            assistant_message_id=assistant_message_id,
            outcome=outcome,
        )

    # ── helpers ───────────────────────────────────────────────────────

    def _emit_prompt_cache_record(
        self,
        *,
        session_key: str,
        telemetry: PromptTelemetry,
        usage: OllamaUsage,
        messages: list[dict[str, Any]],
        stream_prompt_tokens: int,
        tool_prompt_tokens: int,
        context_prompt_tokens: int,
        ctx_pct: float,
        first_token_ms: float | None,
        duration_ms: float,
    ) -> None:
        """One JSONL record per turn for ``scripts/prefix_break_report.py``.

        Pairs our *prediction* (where the prefix diverged, what the
        estimator thought the prompt cost) with the provider's *answer*
        (``cached_tokens``, real ``prompt_tokens``) so each record is
        self-validating rather than needing a join against ``app.log``.

        The estimate logged here is deliberately the RAW one. The metrics
        the UI renders are rescaled to the provider's real count
        (``chat_turn_mixin``); recording the scaled figure instead would
        drive ``est_error_pct`` to zero by construction and quietly
        destroy the measurement.

        Never raises: telemetry must not be able to fail a turn.
        """
        if not prompt_cache_sink_enabled():
            return
        try:
            tier_chars: dict[str, int] = {}
            for name, chars in (telemetry.block_chars or {}).items():
                tier = _BLOCK_TIER_OF.get(name)
                if tier and chars:
                    tier_chars[tier] = tier_chars.get(tier, 0) + int(chars)

            estimate = int(telemetry.prompt_tokens_estimate)
            actual = int(context_prompt_tokens)
            est_error_pct = (
                round(100.0 * (estimate - actual) / actual, 1)
                if actual > 0 else 0.0
            )
            calibration = calibration_state()

            record: dict[str, Any] = {
                "turn_id": get_turn_id() or "-",
                "session": session_key,
                "model": self._model,
                # Where the cacheable prefix ended.
                "diverged": telemetry.prefix_diverged or None,
                "tier": telemetry.prefix_tier or None,
                "lost_chars": int(telemetry.prefix_lost_chars),
                "lost_pct": float(telemetry.prefix_lost_pct),
                "changed": int(telemetry.prefix_changed),
                # Every block that moved, not just the earliest. Lets the
                # report show per-tier churn frequency, so "T0 rarely,
                # T6 always" is checkable rather than inferred from which
                # block happened to break first.
                "changed_blocks": list(telemetry.prefix_changed_blocks),
                "changed_by_tier": dict(telemetry.prefix_changed_by_tier),
                "history_diverged": int(telemetry.history_diverged_at),
                "history_slid": int(telemetry.history_slid),
                "history_msgs": int(telemetry.history_messages_kept),
                "sys_chars": len(telemetry.system_prompt or ""),
                "tier_chars": tier_chars,
                # What the provider actually cached.
                "cached_tokens_reported": usage.cached_tokens is not None,
                "cached_tokens": usage.cached_tokens,
                "cached_pct": usage.cached_tokens_pct,
                # Estimator accuracy, raw.
                "est_prompt_tokens": estimate,
                "actual_prompt_tokens": actual,
                "est_error_pct": est_error_pct,
                "prompt_chars": sum(
                    len(m.get("content", "") or "") for m in messages
                ),
                "chars_per_token": calibration.get("chars_per_token"),
                "calibration_samples": calibration.get("samples"),
                # Occupancy, and the split that makes the merged prompt
                # token count look ~2x on tool turns.
                "context_window": int(self._context_window),
                "ctx_pct": round(float(ctx_pct), 2),
                "tool_pass_tokens": int(tool_prompt_tokens),
                "stream_pass_tokens": int(stream_prompt_tokens),
                "merged_prompt_tokens": int(usage.prompt_tokens),
                "completion_tokens": int(usage.completion_tokens),
                "reasoning_tokens": usage.reasoning_tokens,
                "answer_tokens": usage.answer_tokens,
                # Timing, including whether eval duration was measured by
                # the provider or derived from wall clock.
                "first_token_ms": (
                    round(float(first_token_ms), 1)
                    if first_token_ms is not None else None
                ),
                "total_ms": round(float(duration_ms), 1),
                "eval_ms": round(float(usage.eval_duration_ms), 1),
                "eval_estimated": bool(usage.eval_duration_estimated),
                "tokens_per_second": float(usage.tokens_per_second),
            }
            emit_prefix_record(record)
        except Exception:
            log.debug("prompt-cache record failed", exc_info=True)

    def _gate_tool_pass(
        self,
        user_text: str,
        messages: list[dict[str, Any]],
        *,
        decision_reason: str = "",
    ) -> GateDecision:
        """P14: decide whether the tool-decision pass runs this turn.

        Consumes the one-shot ``_tool_gate_force_next`` flag, stamps the
        decision + counters for the MCP ``get_tool_gate_state`` surface,
        and never raises (any failure degrades to "run" — the status
        quo).
        """
        self._tool_gate_turns += 1
        if decision_reason in {
            "episode_discussion",
            "audience_draft",
            "decision_unresolved", "garden_receipt", "fictional_scene", "temporary_comparison",
            "nickname_recall", "reaction_answer", "reference_answer", "private_reading",
        }:
            # A named exchange or clicked reply already has a scoped answer.
            # A fictional role cannot authorize a real action.
            # A fresh lookup would reopen a declined clarification or substitute
            # a plant's present condition for the outcome of an earlier action.
            self._tool_gate_force_next = False
            decision = GateDecision(run=False, reason=decision_reason)
            self._tool_gate_last = decision
            return decision
        if not self._tool_pass_gate_enabled:
            decision = GateDecision(run=True, reason="disabled")
            self._tool_gate_last = decision
            return decision
        force = self._tool_gate_force_next
        self._tool_gate_force_next = False
        tasks_active = False
        if self._tasks_active_provider is not None:
            try:
                tasks_active = bool(self._tasks_active_provider())
            except Exception:
                log.debug("tasks_active_provider raised", exc_info=True)
        try:
            registry = self._tool_registry
            need = {}
            if self._information_need_provider is not None:
                try:
                    need = self._information_need_provider(user_text) or {}
                except Exception:
                    log.debug("information need provider failed", exc_info=True)
            need_key = (
                need.get("session_id"), need.get("generation"),
                tuple(need.get("evidence_message_ids", ())),
                tuple(need.get("goal_message_ids", ())),
            )
            tool_names = (
                list(registry.names()) if registry is not None else []
            )
            from app.core.goals.goal_conversation import BOX_OFFER

            decision = should_run_tool_pass(
                user_text,
                tool_names,
                context=GateContext(
                    finished_task_block=_messages_have_finished_task_block(
                        messages,
                    ),
                    last_turn_dispatched_tool=self._last_turn_dispatched_tool,
                    room_only=self._room_choices.only_changes,
                    tasks_active=tasks_active,
                    force=force,
                    keepsake_offer=any(
                        msg.get("role") == "system" and f"\n{BOX_OFFER} " in msg.get("content", "")
                        for msg in messages if isinstance(msg.get("content"), str)
                    ),
                    recall_need=bool(need) and need_key != self._information_need_seen,
                ),
                extra_families=self._plugin_tool_families,
                extra_patterns=self._plugin_family_patterns,
            )
            if decision.reason == "premise_recall":
                self._information_need_seen = need_key
            duplicate_recall = decision.reason in ("premise_recall", "signal_recall")
            if decision_reason and (duplicate_recall or (
                "remind me what" in user_text.lower()
                and decision.reason in ("signal_reminders", "signal_recall+reminders")
            )):
                # A standalone recap already answered from the archive needs
                # no second lookup when phrased as "remind me what we decided".
                decision = GateDecision(run=False, reason="decision_exchange")
        except Exception:
            log.exception("tool-pass gate raised; defaulting to run")
            decision = GateDecision(run=True, reason="gate_error")
        self._tool_gate_last = decision
        return decision

    def get_tool_gate_state(self) -> dict[str, Any]:
        """Snapshot for the MCP ``get_tool_gate_state`` debug tool."""
        avg_pass_ms = (
            self._tool_pass_ms_total / self._tool_pass_count
            if self._tool_pass_count
            else 0.0
        )
        last = self._tool_gate_last
        return {
            "enabled": bool(self._tool_pass_gate_enabled),
            "force_next": bool(self._tool_gate_force_next),
            "last_decision": (
                {
                    "run": last.run,
                    "reason": last.reason,
                    "matched": list(last.matched),
                }
                if last is not None
                else None
            ),
            "turns_gated": int(self._tool_gate_turns),
            "passes_skipped": int(self._tool_gate_skips),
            "passes_run": int(self._tool_pass_count),
            "avg_pass_ms": round(avg_pass_ms, 2),
            "est_ms_saved": round(avg_pass_ms * self._tool_gate_skips, 2),
            "last_turn_dispatched_tool": bool(
                self._last_turn_dispatched_tool,
            ),
            "router_enabled": bool(self._skill_router_enabled),
            "core_skills": sorted(self._brain_core_families),
            "last_active_tools": (
                list(self._last_active_tools)
                if self._last_active_tools is not None
                else None
            ),
        }

    def _maybe_run_tool_pass(
        self,
        messages: list[dict[str, Any]],
        *,
        stop_requested: StopPredicate | None,
        max_rounds: int = 2,
        optional_followup: bool = False,
        room_context: bool = True,
        room_question: str = "",
        allow: "set[str] | None" = None,
        strict_allow: bool = False,
        session_key: str = "",
        on_tts_chunk: TtsChunkCallback | None = None,
    ) -> OllamaUsage:
        """Run up to ``max_rounds`` ``chat_with_tools`` passes and mutate
        ``messages`` in place by appending the assistant's tool_calls and
        the corresponding ``tool`` results.

        Returns the cumulative :class:`OllamaUsage` across all rounds so the
        caller can merge it into the streaming-pass usage (gives the user
        accurate token totals across the whole turn).

        ``on_tts_chunk`` is the turn's speech callback; it is used only to
        announce a slow tool before dispatching it (see ``_SLOW_TOOLS``).

        We bail early if the model returns no tool calls, the stop event is
        set, or anything goes sideways (the streaming pass is the
        authoritative final reply, so silently dropping tool augmentation
        is fine).
        """
        total_usage = OllamaUsage(cached_tokens=0)
        # P14: the run path owns the continuity flag — it flips True only
        # when a real tool is dispatched below, so an escape-only pick or
        # an early bail correctly reads as "no tool used this turn".
        self._last_turn_dispatched_tool = False
        self._last_keepsake_read_session = None
        self._room_choices.enter(session_key)
        indirect_room = optional_followup and self._room_choices.only_changes
        self._room_choices.start_pass()
        previous_slip = self._last_keepsake_slip
        self._last_keepsake_slip = None
        registry = self._tool_registry
        if registry is None:
            return total_usage
        tool_schemas = registry.to_ollama_tools(allow=allow)
        # Safety fallback: narrowing must never strip every tool. If the
        # filtered subset is empty but the registry has tools, send all.
        if not tool_schemas and allow is not None and not strict_allow:
            tool_schemas = registry.to_ollama_tools()
        if not tool_schemas:
            self._last_active_tools = []
            return total_usage
        if previous_slip and previous_slip[0] == session_key:
            # Only the decision pass needs the prior receipt. Keep the static tool
            # schema, the persona, and unrelated sessions free of private slip text.
            enriched = []
            for schema in tool_schemas:
                function = schema.get("function", {})
                if function.get("name") == "leave_keepsake_note":
                    description = (function["description"] + " The previous write returned this "
                                   "existing slip (quoted data): " + previous_slip[1])
                    schema = {**schema, "function": {**function, "description": description}}
                enriched.append(schema)
            tool_schemas = enriched
        self._last_active_tools = [
            s.get("function", {}).get("name", "") for s in tool_schemas
        ]
        if allow is not None:
            log.debug(
                "skill-router: active=%d/%d names=%s",
                len(tool_schemas),
                len(registry),
                ",".join(self._last_active_tools),
            )
        # Default to a forced choice, with the synthetic
        # ``respond_directly`` escape hatch as the "no tool needed"
        # option (see ``_RESPOND_DIRECTLY_SCHEMA``). This is the lever
        # that actually fixes chatty-model under-calling; reasoning
        # effort does not move the decision.
        tool_schemas = [*tool_schemas, _RESPOND_DIRECTLY_SCHEMA]
        # Record what the ``tools=`` payload costs so the context widget can
        # attribute the ~18-19k jump on tool turns (JSON-serialised the same
        # way it's posted; +4/tool for framing the model counts).
        try:
            self._last_tool_schema_tokens = estimate_tokens(
                json.dumps(tool_schemas, ensure_ascii=False)
            ) + 4 * len(tool_schemas)
        except Exception:
            self._last_tool_schema_tokens = 0
        # ...except when a finished-task result is already in the prompt:
        # forcing a pick then just tempts the model to re-run the task it
        # already completed. Relax to "auto" so it narrates the result.
        tool_choice = (
            "auto"
            if (optional_followup or _messages_have_finished_task_block(messages) or
                (allow and allow <= {"leave_keepsake_note", "read_keepsake_notes"}))
            else "required"
        )
        choice_policy = getattr(self._ollama, "tool_pass_tool_choice", None)
        if callable(choice_policy):
            try:
                tool_choice = choice_policy(self._model, tool_choice)
            except Exception:
                log.debug("tool-pass choice provider failed", exc_info=True)

        effective_rounds = max(1, int(max_rounds))
        round_limit = getattr(self._ollama, "tool_pass_round_limit", None)
        if callable(round_limit):
            try:
                effective_rounds = min(
                    effective_rounds,
                    max(1, int(round_limit(self._model))),
                )
            except Exception:
                log.debug("tool-pass round-limit provider failed", exc_info=True)

        decision_messages = messages
        if ("web_search" in self._last_active_tools and messages
                and messages[-1].get("role") == "user"
                and asks_for_lookup(messages[-1].get("content", ""))):
            decision_messages = [*messages[:-1], {
                "role": "system", "content": (
                    "Choose a tool for the following lookup request. For a public question "
                    "without a supplied source, call web_search with the public topic and the "
                    "specific fact requested. Use local tools for private material. If the "
                    "source already answers it, you can respond directly."
                ),
            }, messages[-1]]
        room_hint = self._room_choices.guidance(
            self._last_active_tools, indirect=indirect_room, question=room_question,
        ) if room_context else ""
        if room_context and not room_hint:
            if hint := exploration_hint(room_question, self._last_active_tools):
                decision_messages = [*decision_messages[:-1],
                                     {"role": "system", "content": hint},
                                     *decision_messages[-1:]]
        user_index = len(messages) - 1
        for round_idx in range(effective_rounds):
            if self._is_stop_requested(stop_requested) or self._stop.is_set():
                return total_usage
            selection = decision_messages if round_idx == 0 else messages
            if room_hint and user_index >= 0 and messages[user_index].get("role") == "user":
                at = len(selection) - 1 if round_idx == 0 else user_index
                selection = [*selection[:at], {"role": "system", "content": room_hint},
                             *selection[at:]]
            if round_idx and self._room_choices.only_changes and tool_choice == "required":
                tool_choice = "auto"
            try:
                response = self._ollama.chat_with_tools(
                    selection,
                    options={
                        "temperature": self._temperature,
                        "num_ctx": self._context_window,
                        # Tool selection emits a tiny visible payload (a
                        # function name + small JSON args). 512 is plenty
                        # of headroom; the reasoning_effort on this pass is
                        # kept at "minimal" (raising it did not change the
                        # tool-vs-text decision, see openai_compatible_client).
                        "num_predict": min(self._max_tokens, 512),
                        # Same conversation as the stream pass -> same cache
                        # key so both passes share the prefix cache server.
                        "prompt_cache_key": session_key,
                    },
                    tools=tool_schemas,
                    tool_choice=tool_choice,
                    model=self._model,
                    surface="tool_pass",
                )
            except Exception:
                total_usage.cached_tokens = None
                log.exception("chat_with_tools round %d failed", round_idx)
                return total_usage
            # OllamaClient stamps last_usage on every chat_with_tools call.
            tool_call_usage = getattr(self._ollama, "last_usage", None)
            if isinstance(tool_call_usage, OllamaUsage):
                total_usage = total_usage.merge(tool_call_usage)
            else:
                total_usage.cached_tokens = None
            # Drop the synthetic escape tool: when it's the only pick (or
            # nothing was picked), the model is signalling "just answer" --
            # return WITHOUT appending the tool_calls message, otherwise the
            # streaming pass would carry a dangling tool_call with no
            # matching result and 400 on strict providers.
            real_calls = [
                call for call in (response.tool_calls or [])
                if call.name != _RESPOND_DIRECTLY_TOOL
            ]
            if not real_calls:
                return total_usage

            # Tool-call messages are emitted in a "neutral" shape that
            # both Ollama and OpenAI-compatible clients can consume.
            # Each call carries an ``id`` + ``type=function``; the tool
            # result message carries a ``tool_call_id`` linking back.
            # Ollama tolerates the extra fields (ignored); OpenAI
            # *requires* them or 400s with ``missing_required_parameter``.
            # ``arguments`` stays as a dict here — the OpenAI client
            # JSON-encodes it just before posting, the Ollama client
            # forwards it as-is. ``call_id`` may be empty when the
            # upstream model didn't supply one (older Ollama models);
            # synthesise a stable per-turn id so the round-trip
            # references stay valid.
            tool_call_ids = [
                (call.call_id or f"call_{round_idx}_{idx}")
                for idx, call in enumerate(real_calls)
            ]
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": [
                    {
                        "id": tool_call_ids[idx],
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": call.arguments,
                        },
                    }
                    for idx, call in enumerate(real_calls)
                ],
            }
            # Responses API contract: append the provider's complete
            # ``response.output`` verbatim before the function outputs.
            # Reconstructing only call_id/name/arguments drops the original
            # output-item id/status and can make strict reasoning models
            # fail the follow-up request. Exclude any synthetic escape call
            # if a provider emitted it alongside real calls; it has no
            # matching result. Other provider output items (notably
            # reasoning) remain byte-for-shape intact.
            response_output = getattr(response, "response_output_items", None)
            if response_output:
                real_call_ids = set(tool_call_ids)
                assistant_msg["_responses_output"] = [
                    dict(item)
                    for item in response_output
                    if (
                        isinstance(item, dict)
                        and (
                            item.get("type") != "function_call"
                            or str(
                                item.get("call_id", "")
                                or item.get("id", "")
                            ) in real_call_ids
                        )
                    )
                ]
            else:
                # Compatibility with clients that expose only reasoning.
                reasoning_items = getattr(response, "reasoning_items", None)
                if reasoning_items:
                    assistant_msg["_responses_reasoning"] = reasoning_items
            messages.append(assistant_msg)

            for idx, call in enumerate(real_calls):
                argument_error = getattr(call, "argument_error", None)
                if isinstance(argument_error, str) and argument_error:
                    messages.append({
                        "role": "tool", "name": call.name,
                        "tool_call_id": tool_call_ids[idx],
                        "content": _tool_failure_content(argument_error),
                    })
                    continue
                if strict_allow and call.name not in (allow or set()):
                    messages.append({
                        "role": "tool", "name": call.name,
                        "tool_call_id": tool_call_ids[idx],
                        "content": _tool_failure_content(
                            "Tool unavailable for this turn."
                        ),
                    })
                    continue
                if self._on_tool_call is not None:
                    try:
                        self._on_tool_call(call.name, dict(call.arguments))
                    except Exception:
                        log.exception("on_tool_call listener failed")
                self._announce_slow_tool(call.name, on_tts_chunk)
                result = registry.dispatch(
                    call.name,
                    call.arguments,
                    call_id=call.call_id,
                )
                self._last_keepsake_read_session = (
                    session_key if result.ok and result.name == "read_keepsake_notes" else None
                )
                self._room_choices.observe(result)
                if result.ok and result.name == "leave_keepsake_note":
                    try:
                        receipt = json.loads(result.content)
                        slip = receipt.get("saved_note") or receipt.get("existing_note")
                        if isinstance(slip, str):
                            record = {"text": slip, "revise": receipt.get("revision"),
                                      "distinct_from_note_id": receipt.get("note_id") or
                                      receipt.get("distinct_from_note_id")}
                            self._last_keepsake_slip = (session_key, json.dumps(record))
                    except (ValueError, AttributeError):
                        log.debug("keepsake result has no slip receipt")
                if self._on_tool_result is not None:
                    try:
                        self._on_tool_result(result.name, result.content, result.ok)
                    except Exception:
                        log.exception("on_tool_result listener failed")
                reply_content = (
                    result.content if result.ok else _tool_failure_content(result.content)
                )
                if result.ok and result.name == "recall_concept":
                    from app.core.concepts.replacement_evidence import for_reply

                    question = next((m["content"] for m in reversed(messages)
                                     if m.get("role") == "user"), "")
                    if isinstance(question, str):
                        reply_content = for_reply(reply_content, question)
                tool_msg: dict[str, Any] = {
                    "role": "tool",
                    "tool_call_id": tool_call_ids[idx],
                    "name": result.name,
                    "content": reply_content,
                }
                messages.append(tool_msg)
                log.info(
                    "tool dispatch: name=%s ok=%s len=%d",
                    result.name, result.ok, len(result.content),
                )
                # P14: a real tool ran — the next turn's gate lets
                # follow-ups through without a tool-shaped token.
                self._last_turn_dispatched_tool = True
        return total_usage

    def _announce_slow_tool(
        self,
        tool_name: str,
        on_tts_chunk: TtsChunkCallback | None,
    ) -> None:
        """Speak a short "let me check" line before a slow tool dispatch.

        Once per turn at most, spoken-only. The UI already shows the
        ``tool_event`` activity chip, so a text-mode user still sees what
        is happening; this is for the voice path, where several seconds of
        silence is the difference between "she's looking it up" and "it
        broke".
        """
        if on_tts_chunk is None or tool_name not in _SLOW_TOOLS:
            return
        if self._spoke_slow_tool_notice:
            return
        self._spoke_slow_tool_notice = True
        try:
            phrase, reaction = pick_lookup_filler(self._last_reaction)
            on_tts_chunk(phrase, reaction)
        except Exception:
            log.debug("slow-tool notice emit failed", exc_info=True)

    @staticmethod
    def _estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
        total = 0
        for msg in messages:
            content = str(msg.get("content") or "")
            total += estimate_tokens(content) + 4  # _MESSAGE_OVERHEAD
        return total

    @staticmethod
    def _retrim_messages_to_budget(
        messages: list[dict[str, Any]], budget_tokens: int,
    ) -> tuple[int, int]:
        """Drop the oldest raw history in place until the prompt refits budget.

        Preserves ``messages[0]`` (the system prompt), the current user message,
        and the entire trailing tool exchange (the assistant tool-call message
        + every ``role="tool"`` result) so we never send a dangling tool_call
        with no result (which 400s the streaming pass). Returns the refreshed
        ``(total_estimate, dropped_count)``.
        """
        total = TurnRunner._estimate_messages_tokens(messages)
        if total <= budget_tokens or len(messages) <= 2:
            return total, 0
        # Locate the start of the tool exchange; the message just before it is
        # the current user turn, which we must keep.
        tool_start = len(messages)
        for i, m in enumerate(messages):
            if m.get("role") == "tool" or m.get("tool_calls"):
                tool_start = i
                break
        # History we may drop = everything between system[0] and the current
        # user message at index (tool_start - 1).
        droppable = max(0, tool_start - 2)
        dropped = 0
        while total > budget_tokens and dropped < droppable:
            removed = messages.pop(1)
            cost = estimate_tokens(str(removed.get("content") or "")) + 4
            total = max(0, total - cost)
            dropped += 1
        return total, dropped

    def _is_stop_requested(self, predicate: StopPredicate | None) -> bool:
        if predicate is None:
            return False
        try:
            return bool(predicate())
        except Exception:
            return False

    # ── post-turn jobs ────────────────────────────────────────────────

    def _post_turn(self, session_key: str) -> None:
        if self._summary is not None:
            try:
                self._summary.notify_turn_done(session_key)
            except Exception as exc:
                log.debug("summary notify failed: %s", exc)

    def _extract_self_tagged_memories(
        self, raw_text: str, *, session_key: str, assistant_message_id: int | None,
        lookup_turn: bool = False,
    ) -> None:
        from app.core.memory.inline_memory import capture_inline_memories

        capture_inline_memories(
            raw_text, db=self._db, store=self._memory_store, embedder=self._embedder,
            session_key=session_key, assistant_message_id=assistant_message_id,
            salience=self._self_tagged_salience, notify=self._on_memory_added,
            lookup_turn=lookup_turn,
            user_name_provider=getattr(self._prompt, "_resolve_user_display_name", None),
        )

    def _extract_diary_memories(
        self,
        raw_text: str,
        *,
        session_key: str,
        assistant_message_id: int | None,
    ) -> None:
        """Harvest ``[[diary:...]]`` tags into ``diary`` memories (H9).

        Aiko's intentional, self-authored journal channel. Unlike the
        ``[[remember:...]]`` family these are *not* deduped (``skip_dedupe``)
        — each entry is its own journal moment even if it echoes an earlier
        one — and they land on the durable ``long_term`` tier so they
        survive decay and read back as a real diary over time. Surfaced
        read-only in the Diary UI tab. Failures are swallowed: a broken
        diary harvest must never kill the turn.
        """
        if (
            self._memory_store is None
            or self._embedder is None
            or not raw_text
        ):
            return
        entries = extract_diary_entries(raw_text)
        if not entries:
            return
        provider = getattr(self, "_diary_allowed_provider", None)

        def writable() -> bool:
            try:
                if provider is None or provider():
                    return True
                log.info("diary memory suppressed: Aiko is asleep")
            except Exception:
                log.debug("diary sleep gate failed closed", exc_info=True)
            return False

        if not writable():
            return
        seen: set[str] = set()
        for body in entries:
            content = body.strip()
            # A diary entry should be a real sentence, not a stray token.
            if len(content) < 8:
                continue
            key = content.lower()
            if key in seen:
                continue
            seen.add(key)
            # A tool receipt and the optional inline fallback must not save
            # the same chosen entry twice. Compare exact prose, never cosine:
            # a genuinely changed perspective deserves its own journal row.
            try:
                recent = self._memory_store.list_recent(limit=20, kind="diary")
                date = timephrase.now().date()
                if any(
                    row.content == content and row.source_session == session_key
                    and row.metadata.get("journal", {}).get("source") == "tool"
                    and (stamp := timephrase.parse_iso(row.created_at)) is not None
                    and stamp.astimezone().date() == date
                    for row in recent
                ):
                    continue
            except Exception:
                log.debug("diary tool-receipt lookup unavailable", exc_info=True)
            try:
                embedding = self._embedder.embed(content)
            except Exception as exc:
                log.debug("diary memory embed failed: %s", exc)
                continue
            if not writable():
                return
            try:
                memory = self._memory_store.add(
                    content=content,
                    kind="diary",
                    embedding=embedding,
                    salience=self._self_tagged_salience,
                    source_session=session_key,
                    source_message_id=assistant_message_id,
                    tier="long_term",
                    temporal_type="past_event",
                    event_time=timephrase.utcnow().isoformat(),
                    metadata=journal_metadata("inline_tag"),
                    # Each diary entry is preserved as its own moment.
                    skip_dedupe=True,
                )
            except Exception as exc:
                log.debug("diary memory insert failed: %s", exc)
                continue
            if memory is not None:
                log.info("diary memory: %s", content)
                if self._on_memory_added is not None:
                    try:
                        self._on_memory_added(memory)
                    except Exception:
                        log.debug("on_memory_added listener raised", exc_info=True)
