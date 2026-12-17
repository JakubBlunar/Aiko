// Wire types shared between the FastAPI server and React.

export interface ChatMessage {
  clientSendId?: string;
  failure?: string;
  id: string;
  /** Backend SQLite ``messages.id`` when the row was loaded from history.
   * Absent for messages composed locally before the round-trip lands
   * (the UI's optimistic insertion). Required by the "mark as moment"
   * action so the API can re-fetch the canonical content + timestamp. */
  backendId?: number;
  role: "user" | "assistant" | "system";
  content: string;
  /** ISO timestamp; created when the message lands in the store. */
  createdAt: string;
  /** True while we're still receiving streaming tokens for this bubble. */
  streaming?: boolean;
  /** Optional reaction word emitted by the assistant via [[reaction:X]]. */
  reaction?: string;
  /** Subtype hint -- e.g. "proactive" for unsolicited Aiko nudges. */
  kind?: "proactive" | "live_micro";
  /** K31 / B7 soft physicality: gestures Aiko emitted via
   * ``[[touch:KIND]]`` during this turn. Painted as small badges on the
   * chat bubble footer (e.g. "🫂 Aiko gave you a hug"). Each entry is
   * either a legacy bare-``kind`` string (older DB rows) or a full
   * ``{kind,label,emoji}`` descriptor (B7) so invented custom gestures
   * render their model-supplied badge text on reload. Empty / undefined
   * when the turn fired no touches. */
  gestures?: (string | TouchGestureBadge)[];
  /** K32 reciprocity: counter per reaction kind. Empty / undefined
   * when the user hasn't reacted yet. */
  reactions?: { [kind: string]: number };
  /** D2 Part B: files the user attached to this message (images +
   * text). Rendered as chips / thumbnails on the user bubble; survives
   * a history reload via ``messages.attachments`` (schema v18). */
  attachments?: AttachmentRef[];
}

/** D2 Part B: one in-chat attachment reference. Returned by
 * ``POST /api/chat/attachments`` and echoed back on the ``chat`` WS
 * command + persisted onto the user message. ``rel_path`` is the
 * sandbox path (``Attachments:<uuid><ext>``) the workflow resolves. */
export interface AttachmentRef {
  id: string;
  filename: string;
  kind: "image" | "text";
  rel_path: string;
  bytes: number;
}

/** K31: shape of the ``avatar_touch`` WS payload after the ``type``
 * field is stripped. Mirrors :class:`TouchGesture` on the backend
 * (``app/core/touch/touch_gestures.py``) and the Python dict
 * built in ``_emit_avatar_touch``. */
export interface AvatarTouchPayload {
  kind: string;
  label: string;
  emoji: string;
  duration_ms: number;
  lean_amount: number;
  overlays: string[];
}

/** K32: a single reaction kind in the user-reaction taxonomy.
 * Mirrors :data:`REACTION_KINDS` on the backend
 * (``app/core/relationship/user_reactions.py``). */
export interface UserReactionKind {
  kind: string;
  emoji: string;
  label: string;
}

/** K32: full taxonomy carried into the UI. The chat hover tray + the
 * persona action banner both render this list verbatim. */
export const USER_REACTION_KINDS: ReadonlyArray<UserReactionKind> = [
  { kind: "heart", emoji: "💛", label: "love" },
  { kind: "hug", emoji: "🫂", label: "hug back" },
  { kind: "laugh", emoji: "😂", label: "laugh" },
  { kind: "thumbs", emoji: "👍", label: "thumbs up" },
  { kind: "rose", emoji: "🌹", label: "rose" },
  { kind: "grateful", emoji: "🙏", label: "grateful" },
  { kind: "blush", emoji: "🥰", label: "melted" },
  { kind: "eyeroll", emoji: "🙄", label: "eye-roll" },
  { kind: "moved", emoji: "🥺", label: "moved" },
  { kind: "surprise", emoji: "🫢", label: "surprise" },
];

/** K31: pretty labels + emoji for the eight touch kinds. Mirrors
 * :data:`_TOUCH_GESTURES` on the backend so the bubble badge and
 * persona banner can render even when the WS payload is missing a
 * label (e.g. legacy DB rows). */
export const TOUCH_GESTURE_LABELS: Record<string, { label: string; emoji: string }> = {
  wave: { label: "waved hi", emoji: "👋" },
  poke: { label: "poked you", emoji: "👉" },
  boop: { label: "booped your nose", emoji: "👈" },
  nudge: { label: "nudged you", emoji: "🤝" },
  high_five: { label: "high-fived you", emoji: "✋" },
  hug: { label: "gave you a hug", emoji: "🫂" },
  head_pat: { label: "patted your head", emoji: "🫳" },
  cuddle: { label: "cuddled up", emoji: "🤗" },
};

/** B7: a persisted touch-gesture badge. ``label`` / ``emoji`` are the
 * model-supplied (custom) or curated (built-in) badge fields; both are
 * optional so the renderer can fall back to {@link TOUCH_GESTURE_LABELS}
 * or a synthesized phrase. */
export interface TouchGestureBadge {
  kind: string;
  label?: string;
  emoji?: string;
}

/** B7: normalize a stored gesture (legacy bare-``kind`` string OR a
 * ``{kind,label,emoji}`` descriptor) into a renderable badge.
 *
 * Resolution order for label / emoji:
 *   1. the descriptor's own ``label`` / ``emoji`` (custom gestures),
 *   2. the curated {@link TOUCH_GESTURE_LABELS} entry (built-ins / legacy
 *      string rows),
 *   3. a synthesized fallback (humanized slug + ``✨``) so an unknown
 *      kind still renders something sensible.
 */
export function normalizeGesture(
  entry: string | TouchGestureBadge,
): { kind: string; label: string; emoji: string } {
  const raw = typeof entry === "string" ? { kind: entry } : entry;
  const kind = (raw.kind || "").trim();
  const curated = TOUCH_GESTURE_LABELS[kind];
  const label =
    (raw.label && raw.label.trim()) ||
    curated?.label ||
    (kind ? kind.replace(/_/g, " ") : "reached out");
  const emoji =
    (raw.emoji && raw.emoji.trim()) || curated?.emoji || "✨";
  return { kind, label, emoji };
}

export interface SessionRow {
  session_id: string;
  message_count: number;
  last_activity: string | null;
  /** K21 fresh-eyes thread title (or first-message fallback); "" when neither. */
  title?: string | null;
}

/** One option in the curated provider preset catalogue.
 *
 * Returned verbatim by ``GET /api/llm/presets`` and rendered as
 * tappable cards when adding a provider to the catalogue. The ``id``
 * doubles as the React key and the suggested catalogue id.
 */
export interface LlmProviderPreset {
  id: string;
  label: string;
  provider: "ollama" | "openai_compatible";
  base_url: string;
  recommended_models: string[];
  env_hint: string;
  api_key_required: boolean;
  free_tier: string;
  docs_url: string;
  /**
   * Suggested route ``context_window`` when the preset card is
   * clicked. ``null`` means "auto-detect" — leave the field blank so
   * the controller falls back to the model's ``/api/show`` value. A
   * positive integer pre-fills the field with a conservative cap for
   * cloud providers (typically 131 072 = 128 k — see the per-model
   * lookup table in ``app/llm/openai_compatible_client.py``).
   */
  default_context_window: number | null;
}

// ── Provider catalogue + role-assignment table ───────────────────
//
// The single source of truth for LLM routing. Four roles ship today:
// ``main_chat`` (the chat path), ``worker_default`` (the ~24
// background workers), ``workflow`` (the nested-workflow planner),
// and ``live_policy`` (Live presence shadow bake-off).
// Future roles (``heavy_workers`` for browser tools, the Playwright
// agent, …) can be added without a schema migration.

/** Stable identifier for an LLM role. */
export type LlmRoleId = "main_chat" | "worker_default" | "workflow" | "live_policy" | string;

/**
 * One row in the provider catalogue. ``api_key`` is intentionally
 * never echoed — the server replaces it with ``has_api_key: boolean``
 * so the raw key never round-trips through the wire.
 */
export interface LlmProvider {
  id: string;
  name: string;
  kind: "ollama" | "openai_compatible";
  base_url: string;
  has_api_key: boolean;
  api_key_env: string;
  extra_headers: Record<string, string>;
  timeout_seconds: number;
  keep_alive: string;
  /** Optional native lifecycle dialect. Generic OpenAI-compatible
   * providers leave this blank. */
  dialect: "" | "lm_studio";
  prewarm: LmStudioPrewarmSettings;
  /** Reasoning-effort hint for OpenAI Responses-API models (GPT-5 /
   * o-series). Empty = "auto" (client default). A route can override. */
  reasoning_effort: string;
  /** Which OpenAI-compatible surface to speak. ``"auto"`` routes by
   * model name (OpenAI GPT-5.x -> Responses API); ``"responses"`` forces
   * ``/v1/responses`` (xAI Grok reasoning + caching live there);
   * ``"chat_completions"`` forces the legacy endpoint. */
  api_style: "auto" | "responses" | "chat_completions";
  /** Whether the provider may keep the request + response for 30 days as
   * application state (its dashboard "Logs" tab). Defaults to false: our
   * prompts carry the persona, memories, document chunks and transcript.
   * Turn it on per provider only while debugging. */
  store: boolean;
}

export interface LmStudioPrewarmSettings {
  enabled: boolean;
  roles: string[];
  connect_timeout_seconds: number;
  load_timeout_seconds: number;
  required: boolean;
  /** Reserved for future hosts; LM Studio currently clamps this to one. */
  max_parallel_loads: number;
}

export interface LmStudioModelStatus {
  provider_id: string;
  model: string;
  context_length: number | null;
  roles: string[];
  required: boolean;
  status: "queued" | "checking" | "loading" | "ready" | "degraded" | "unreachable" | "failed";
  attempt: number;
  error: string;
  instance_id: string;
  effective_context_length: number | null;
  load_time_seconds: number | null;
}

export interface LmStudioLifecycleStatus {
  running?: boolean;
  status?: "disabled" | "loading" | "ready" | "degraded" | "unreachable" | "failed";
  models: LmStudioModelStatus[];
}

/** One row in the role-assignment table. */
export interface ModelDataRoute {
  role: string;
  provider_id: string;
  model: string;
  origin: string;
  active_origin: string;
  external: boolean;
  allowed: boolean;
  active_allowed: boolean;
  confirmed: boolean;
  requires_approval: boolean;
  restart_needed: boolean;
}

export interface LlmRoute {
  provider_id: string;
  model: string;
  context_window: number | null;
  max_tokens: number;
  temperature: number | null;
  /** Per-route override of the provider's reasoning-effort hint.
   * Empty = inherit the provider value, then the client default. */
  reasoning_effort: string;
  /** Optional VRAM contention lane. Empty = identity is the model tag. */
  contention_group?: string;
}

/** Server response shape for the test-provider endpoint. */
export interface LlmProviderTestResult {
  success: boolean;
  latency_ms?: number;
  completion_tokens?: number;
  model?: string;
  error_code?: string;
  error_message?: string;
}

/** Progress of an in-flight ``POST /api/models/pull``.
 *
 * Broadcast as ``model_pull_progress`` while Ollama downloads a model.
 * ``status`` mirrors Ollama's own phase strings ("pulling manifest",
 * "verifying sha256 digest", …) plus the two terminal values this app
 * adds: ``"done"`` and ``"error"``. Byte counts are 0 for phases that
 * don't report them, in which case ``percent`` is null.
 */
/** One locally-hosted model the current routes depend on. */
export interface RequiredModel {
  /** Route role that names it, or ``"embedding"``. */
  role: string;
  model: string;
  provider_id: string;
  installed: boolean;
}

/** Response from ``GET /api/models/required``: what the config needs
 *  versus what the local Ollama actually has. ``reachable`` is false
 *  when Ollama isn't running, in which case ``installed`` is empty and
 *  every requirement reads as missing. */
export interface RequiredModels {
  provider_id: string;
  base_url: string;
  reachable: boolean;
  installed: string[];
  required: RequiredModel[];
}

export interface ModelPullProgress {
  model: string;
  status: string;
  completed?: number;
  total?: number;
  percent?: number | null;
  error?: string;
}

/** Response shape from ``POST /api/llm/test-connection``.
 *
 * Always returns 200 — ``success`` distinguishes "the test ran and the
 * provider responded" from "the test ran and the provider rejected
 * us". 4xx is reserved for malformed request bodies.
 */
export interface LlmTestConnectionResult {
  success: boolean;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  model_resolved: string;
  error_code:
    | "unauthorized"
    | "not_found_model"
    | "rate_limited"
    | "network"
    | "timeout"
    | "out_of_memory"
    | "context_length"
    | "bad_response"
    | "unknown"
    | null;
  error_message: string | null;
  content_preview?: string;
}

/** Grounding-line modes (K16). ``off`` keeps every granular ambient
 * block; ``replace`` fuses them into one line; ``split`` fuses the
 * situational blocks but keeps the trend/phase ones standalone. */
export type GroundingLineMode = "off" | "replace" | "split";

/** K60 tsundere expression-mask dial. ``off`` keeps every feeling
 * expressed plainly; ``tsundere_light`` masks lonely/warm-glow with
 * frequent dere-slips; ``tsundere_full`` also masks the thaw beat
 * and spaces the slips out. */
export type ExpressionMaskMode = "off" | "tsundere_light" | "tsundere_full";

export interface CompanionSettings {
  sleep_enabled: boolean;
  sleep_naps_enabled: boolean;
  world_notice_enabled: boolean;
  world_notice_interval_seconds: number;
  world_notice_cooldown_seconds: number;
  world_notice_ttl_seconds: number;
  grounding_line_mode: GroundingLineMode;
  touch_enabled: boolean;
  user_reactions_enabled: boolean;
  persona_touch_banner_enabled: boolean;
  persona_touch_banner_duration_seconds: number;
  persona_task_banner_enabled: boolean;
  expression_mask: ExpressionMaskMode;
  /** J12 — consent ceiling on forwardness, 0 (reserved) .. 1
   * (affectionate). Hard-caps how forward Aiko gets regardless of
   * relationship stage. */
  intimacy_ceiling: number;
  /** J12 — master switch for the learned-pacing half (the user-pace
   * EMA + the "follow his pace" cue). The ceiling above works
   * regardless. */
  intimacy_pacing_enabled: boolean;
  /** Live presence posture. ``turn_based`` is Text/Speak; ``live_presence``
   * is the third UI profile. Independent of the microphone. */
  behavior_posture: "turn_based" | "live_presence";
  live_quiet: boolean;
  live_unprompted_speech: boolean;
  live_main_wake_max_per_hour: number;
  live_min_gap_after_speech_ms: number;
  live_mic_consented: boolean;
  live_impulse_bus_enabled: boolean;
}

/** Semantic Live embodiment plan. No Live2D Param IDs or motion filenames. */
export interface LiveEmbodimentPlan {
  intent: string;
  attention_target: string;
  gaze_class: string;
  body_class: string;
  breath_class: string;
  expression_class: string;
  motion_class: string;
  degrade_to_sleep: boolean;
  hold_attention?: boolean;
  cancel_reason?: string;
  reaction_tone?: string;
  reaction_intensity?: string;
  listen_posture?: "none" | "lean_in" | "give_space" | "hold_still";
  return_glance?: { id: string; remaining_ms: number } | null;
}

export interface LiveEmbodimentState {
  plan: LiveEmbodimentPlan | null;
  attention_target?: string;
  world_activity?: string;
  world_posture?: string;
  sleep_status?: string;
}

/** One entry in the TTS engine catalogue. Unavailable engines are sent
 *  too, with a `reason` naming the install command: a greyed-out row
 *  explaining what to run is more use than an option that never appears. */
export interface TtsProviderInfo {
  name: string;
  label: string;
  available: boolean;
  /** Why it cannot be used, when `available` is false. */
  reason: string;
  /** `embedding` (a saved speaker state) or `clip` (a reference wav the
   *  engine clones from). Determines what the voice list means. */
  voice_kind: string;
  devices: string[];
  notes: string;
}

export interface JournalGoal {
  id: number;
  summary: string;
  revision: string;
  archived: boolean;
  created_at: string;
  source: string | null;
  reflection_count: number;
  progress: { label: string; text: string; at: string }[];
}

export interface CalendarAppointment {
  id: string;
  title: string;
  starts_at: string;
  ends_at: string;
  notes: string;
}

export interface Reminder {
  id: number;
  text: string;
  due_at: string;
  fired_at: string | null;
  cancelled_at: string | null;
}

export interface ReminderQuietHours {
  enabled: boolean;
  start: string;
  end: string;
}

export type WaitingReminder = Pick<ReminderHistoryEntry, "id" | "text" | "fired_at" | "message_id">;

export interface ReminderHistoryEntry extends Reminder {
  message_id: number | null;
}

export interface AssistantSettings {
  settings_revision?: number;
  memory?: { enabled: boolean };
  search?: {
    provider: string;
    has_api_key?: boolean;
    key_in_file?: boolean;
    environment_key?: boolean;
    save_brain_searches: boolean;
    wikidata_enabled?: boolean;
    art_enabled?: boolean;
    art_images_enabled?: boolean;
    musicbrainz_enabled?: boolean;
    langsearch_usage?: {
      observed_tokens: number; successful_requests: number; retry_at: number | null;
      limit_reason: string;
    };
  };
  chat: {
    model: string;
    context_window: number;
    temperature: number;
    max_tokens: number;
  };
  tts: {
    provider: string;
    voice: string;
    enabled: boolean;
    /** The device actually in use, not the one requested. A CUDA request
     *  against a CPU-only torch wheel is refused by the engine, and
     *  showing the request would hide that. */
    device?: string;
    providers?: TtsProviderInfo[];
  };
  stt: {
    model: string;
    language: string | null;
  };
  audio: {
    vad_level_threshold: number;
    vad_silence_seconds: number;
    barge_in_enabled: boolean;
    /**
     * Server-side gate for stage-direction earcons (the side-channel
     * ``[[laugh]]`` / ``[[sigh]]`` tones, separate from TTS). When off,
     * ``EarconPlayer`` swallows every tone request. Toggled from the
     * Voice tab; persisted to ``config/user.json``.
     */
    earcons_enabled?: boolean;
    /** H6: play a low-volume mm / chuckle while the user is speaking. */
    backchannel_audio_enabled?: boolean;
  };
  proactive?: {
    silence_seconds: number;
    cooldown_seconds: number;
    /** Typed-mode (non-voice) proactive nudge knobs. Aiko may speak first
     * after a long quiet period in typed chat. Independent of the voice-
     * mode knobs above so the two cadences can differ. Gated client-side
     * by browser visibility / Tauri window focus so a backgrounded app
     * never gets nudged. */
    typed_enabled: boolean;
    silence_seconds_typed: number;
    cooldown_seconds_typed: number;
    /** When ``false`` (default), typed proactive disarms while every
     * Aiko window is hidden or unfocused. When ``true``, the gate
     * is skipped and the timer fires regardless of presence. The
     * voice-mode proactive path ignores presence on purpose so it
     * is unaffected. */
    typed_when_away: boolean;
  };
  /** Activity awareness (desktop opt-in). When enabled and running in
   * the Tauri shell, collector envelopes are forwarded to the backend.
   * App name always; window titles only for apps on ``title_allowlist``.
   * Off by default; browser users see the toggle but it's a no-op. */
  activity?: {
    awareness_enabled: boolean;
    title_allowlist?: string[];
    keep_days?: number;
  };
  /** Schema v7: shared moments + relationship depth. Master switch for
   * the subsystem; ``llm_enabled`` toggles only the speaking-window
   * detector. Cadence knobs cap how often the LLM runs. */
  shared_moments?: {
    enabled: boolean;
    llm_enabled: boolean;
    min_turn_gap: number;
    cooldown_seconds: number;
  };
  /** Schema v7: anniversary surfacing in the system prompt. Independent
   * of ``shared_moments.enabled`` so a historical archive can stay
   * read-only while new moments are paused, or vice versa. */
  anniversary?: {
    surfacing_enabled: boolean;
  };
  /** Schema v7: relationship axes (closeness/humor/trust/comfort). */
  relationship_axes?: {
    enabled: boolean;
  };
  /** Companion-feel knobs surfaced from config: proactive room/gift
   * nudges (world_notice_*), the K16 ambient grounding-line mode, and
   * the K31/K32 soft-physicality switches (touch / user reactions /
   * persona banner). */
  companion?: CompanionSettings;
  /** H11 weather sync snapshot (location / units / sync toggle + the
   * latest cached conditions). Present once the settings load. */
  weather?: WeatherSettingsSnapshot;
  endpointing?: {
    enabled: boolean;
    use_partial_transcript: boolean;
    phrase_silence_seconds: number;
    turn_silence_seconds: number;
    fast_close_silence_seconds: number;
    hesitation_extend_to_turn: boolean;
    barge_in_min_speech_seconds: number;
  };
  tools?: {
    enabled: boolean;
    get_time: boolean;
    recall: boolean;
    web_search: boolean;
    reminders: boolean;
    calendar?: boolean;
    available: string[];
  };
  /** Debug-log bridge knobs. When ``ui_log_enabled`` is on, the browser
   * batches WS events, channel decisions, and settings changes to
   * ``POST /api/logs/ui`` which interleaves them into ``data/app.log``
   * with a ``[ui]`` prefix. Off by default; flip via the Settings drawer
   * "Debug logging" toggle when reproducing a bug. ``ui_log_categories``
   * is the backend allow-list; entries whose ``source`` falls outside
   * are silently dropped server-side. ``ui_log_max_batch`` /
   * ``ui_log_max_payload_bytes`` bound the per-request damage from a
   * misbehaving client. */
  logging?: {
    private_text_enabled?: boolean;
    ui_log_enabled: boolean;
    ui_log_categories: string[];
    ui_log_max_batch: number;
    ui_log_max_payload_bytes: number;
  };
  voice_active?: boolean;
  session_key: string;
}

export interface LoggingSettings {
  private_text_enabled?: boolean;
  ui_log_enabled: boolean;
  ui_log_categories: string[];
  ui_log_max_batch: number;
  ui_log_max_payload_bytes: number;
}

export const DEFAULT_LOGGING_SETTINGS: LoggingSettings = {
  ui_log_enabled: false,
  ui_log_categories: ["ws", "channel", "settings", "voice"],
  ui_log_max_batch: 50,
  ui_log_max_payload_bytes: 2048,
};

export interface ToolEvent {
  /** Name of the tool, e.g. "get_time", "recall", "web_search". */
  name: string;
  /** "call" -- model invoked the tool. "result" -- dispatch returned. */
  event: "call" | "result";
  /** True when result was successful. Only set on "result". */
  ok?: boolean;
  /** Truncated JSON preview of the result payload. Only set on "result". */
  preview?: string;
  /** Wall-clock timestamp (ms since epoch) when this event was received. */
  at: number;
}

export type VoiceMode =
  | "off"
  | "listening"
  | "transcribing"
  | "thinking"
  | "speaking";

export type MemoryKind =
  | "fact"
  | "preference"
  | "event"
  | "relationship"
  | "self_tagged"
  | "self"
  | "open_question"
  | "callback"
  | "reflection"
  | "promise"
  | "catchphrase"
  | "shared_moment"
  | "knowledge_gap"
  | "curiosity_finding"
  | "goal"
  | "goal_progress"
  | "pre_thought"
  | "knowledge"
  | "topic_digest"
  | "diary"
  | "pursuit_note";

/**
 * Must stay in step with `VALID_KINDS` in `app/core/memory/memory_store.py`.
 * A kind missing here is invisible in the Kind dropdown while its rows are
 * still in the list, which reads as "the filter is broken".
 */
export const MEMORY_KINDS: readonly MemoryKind[] = [
  "fact",
  "preference",
  "event",
  "relationship",
  "self",
  "self_tagged",
  "callback",
  "promise",
  "reflection",
  "open_question",
  "catchphrase",
  "shared_moment",
  "knowledge_gap",
  "curiosity_finding",
  "goal",
  "goal_progress",
  "pre_thought",
  "knowledge",
  "topic_digest",
  "diary",
  "pursuit_note",
];

export type MemoryOrder = "recent" | "top";

/**
 * Schema v8: memory tiers.
 *
 * - ``scratchpad`` -- probationary lane. New auto-extracted observations
 *   land here; they decay fast and get pruned/promoted by the
 *   ``MemoryPromotionWorker``. Slightly de-prioritized in retrieval so
 *   verified anchors win ties.
 * - ``long_term`` -- the default home. Verified facts, promises,
 *   ``[[remember:...]]`` self-tags, shared moments, manual UI entries.
 *   Normal decay rate.
 * - ``archive`` -- cold history. Decays at zero; only surfaces on
 *   strong cosine matches. Pinned rows are never in here (they're
 *   coerced to ``long_term`` on save).
 */
export type MemoryTier = "scratchpad" | "long_term" | "archive";

export const MEMORY_TIERS: readonly MemoryTier[] = [
  "scratchpad",
  "long_term",
  "archive",
];

export interface MemoryCounts {
  scratchpad: number;
  long_term: number;
  archive: number;
  total: number;
}

/**
 * First-run identity surface. ``needs_onboarding`` is true exactly when
 * ``user_display_name`` has not been configured yet, gating the name
 * modal that runs before the rest of the UI. Mirrors
 * ``GET /api/settings/identity`` and the ``identity`` key on the WS
 * ``hello`` snapshot.
 */
// ── Background tasks (chunk 13/14) ────────────────────────────────
//
// One row in the ``tasks`` table, serialised by ``task_snapshot``
// in ``app/core/tasks/task_orchestrator.py``. Field set is pinned
// in ``tests/test_task_orchestrator.py::SnapshotHelperTests`` —
// adding a field here is fine, renaming / dropping one is a
// wire-protocol break.
export type TaskStatus =
  | "running"
  | "awaiting_input"
  | "paused"
  | "done"
  | "failed"
  | "cancelled"
  | "interrupted";

export const ACTIVE_TASK_STATUSES: ReadonlySet<TaskStatus> = new Set<TaskStatus>([
  "running",
  "awaiting_input",
  "paused",
]);

export const TERMINAL_TASK_STATUSES: ReadonlySet<TaskStatus> = new Set<TaskStatus>([
  "done",
  "failed",
  "cancelled",
  "interrupted",
]);

export interface TaskInputRequest {
  approval?: { tool: string; server: string; effect: string; arguments: Record<string, unknown> };
  prompt: string;
  /** Pre-defined options for click-to-answer UI. ``undefined`` /
   * empty array means the handler accepts free text. */
  options?: string[] | null;
}

export interface TaskSnapshot {
  retry_state?: "available" | "possible_write" | null;
  step_goal?: string;
  operation_name?: string;
  progress_stalled?: boolean;
  missing_capability?: string | null;
  objective_outcome?: {
    version: 1; state: string; verified: boolean; label: string;
  };
  work?: WorkState | null;
  id: number;
  user_id: string;
  handler_name: string;
  title: string;
  status: TaskStatus;
  progress: number | null;
  last_message: string | null;
  /** Schema v17: free-text per-handler phase label (e.g.
   * ``"scanning"`` -> ``"matching"``). Promoted from
   * ``state["phase"]`` so the UI can render the human-readable
   * phase next to the percent progress without parsing JSON. */
  phase?: string | null;
  initiated_by: string;
  args: Record<string, unknown>;
  input_request: TaskInputRequest | null;
  result: Record<string, unknown> | null;
  error: string | null;
  notify_aiko: boolean;
  visible_to_user: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  /** Schema v17: ISO timestamp the orchestrator bumps on every
   * emit. Stale = heartbeat sweep's "warn" target. ``null`` on
   * legacy rows that pre-date the migration. */
  heartbeat_at?: string | null;
  /** Schema v17: parent task in a single-parent tree. ``null`` for
   * top-level tasks. */
  parent_task_id?: number | null;
  metadata: Record<string, unknown> | null;
}

export interface WorkState {
  expires_at?: number;
  expired?: boolean;
  contract: { objective: string; criteria: string[]; constraints: string[] };
  profile: string;
  plan: string[];
  notes: string;
  iteration: number;
  children: number;
  active_seconds: number;
  queue_seconds?: number | null;
  context_budget?: {
    stage: string; estimated_input_tokens: number; input_limit: number;
    input_target?: number; context_window: number; actual_input_tokens?: number;
    answer_reserved: number; reasoning_reserved: number; safety_reserved: number;
  } | null;
  tokens: number;
  missing_token_usage?: boolean | null;
  continuation_allowance?: Record<string, number> | null;
  limits: Record<string, number>;
  verification?: { status: string; reason?: string } | null;
}

export interface WorkDetail {
  task: TaskSnapshot;
  children: TaskSnapshot[];
  messages: TaskEvent[];
  oldest_event_id: number | null;
  has_older: boolean;
}

export interface WorkResult {
  view?: "rendered" | "source" | "projection";
  has_source?: boolean;
  has_saved_output?: boolean;
  citations?: { task_id: number; quote: string }[];
  task_id: number;
  content: string;
  next_offset: number | null;
  revision: string;
  total_characters: number;
  truncated: boolean;
  receipt: Record<string, unknown> | null;
  error: string | null;
}

/** Patch payload carried by the ``task_progress`` WS event. The
 * frontend merges these fields on top of the current snapshot
 * instead of receiving a full re-broadcast on every percent tick. */
export interface TaskProgressPatch {
  status?: TaskStatus;
  progress?: number;
  last_message?: string;
  /** Schema v17: phase changes ride on the same progress patch so
   * the frontend doesn't need a second WS event for the label
   * column. */
  phase?: string | null;
}

export interface TasksListResponse {
  tasks: TaskSnapshot[];
  count: number;
  total: number;
  enabled: boolean;
}

/** Response for ``GET /api/tasks/{id}/children`` — the child tasks
 * (workflow steps) of a parent, ascending by spawn order. Used by
 * the Tasks tab to lazily expand a parent row. */
export interface TaskChildrenResponse {
  task_id: number;
  children: TaskSnapshot[];
  count: number;
}

/** One row of the per-task event log (schema v17). The orchestrator
 * appends one row per emit (started / progress / phase_change /
 * input_question / input_answer / completed / failed / cancelled /
 * interrupted / heartbeat_stalled / child_spawned) plus optional
 * handler-defined ``custom`` rows. */
export interface TaskEvent {
  id: number;
  task_id: number;
  type: string;
  data: Record<string, unknown> | null;
  created_at: string;
}

export interface TaskEventsResponse {
  task_id: number;
  events: TaskEvent[];
  count: number;
  total: number;
}

/** One row of the per-task input/answer history (schema v17). */
export interface TaskInput {
  id: number;
  task_id: number;
  prompt: string;
  kind: string | null;
  options: string[] | null;
  status: "pending" | "answered" | "superseded" | "cancelled";
  response: string | null;
  created_at: string;
  answered_at: string | null;
}

export interface TaskInputsResponse {
  task_id: number;
  inputs: TaskInput[];
  count: number;
}

export interface Identity {
  user_display_name: string;
  needs_onboarding: boolean;
}

export interface RagDocument {
  document_id: string;
  title: string;
  chunk_count: number;
  created_at: string;
}

export interface UploadDocumentResponse {
  document: {
    document_id: string;
    title: string;
    chunk_count: number;
    bytes_indexed: number;
    extracted_chunks: number;
    unreadable_pages: number;
  };
  documents: RagDocument[];
}

export interface Memory {
  id: number;
  content: string;
  kind: MemoryKind | string;
  salience: number;
  source_session: string | null;
  source_message_id: number | null;
  created_at: string;
  last_used_at: string | null;
  use_count: number;
  pinned: boolean;
  metadata?: Record<string, unknown>;
  /** Schema v8 memory tier. Defaults to ``"long_term"`` on rows that
   * predate v8 (the backend backfills on migration). */
  tier?: MemoryTier;
  /** Schema v8 revival score in [0, 1]; persistent positive revival
   * drifts ``salience`` up via the decay rebate. */
  revival_score?: number;
  /** Schema v9 confidence in [0, 1]. Defaults to ``0.7`` for legacy
   * rows after migration. Below ``0.5`` the RAG retriever demotes the
   * memory and the prompt assembler tags it ``(uncertain)``. F1's
   * background fact-checker pushes this up on positive verification
   * and down on contradiction (and sets ``metadata.flags.conflict``).
   */
  confidence?: number;
}

/** Closed vibe vocabulary mirrored from ``shared_moment_extractor.VIBE_VOCABULARY``. */
export type SharedMomentVibe =
  | "warm"
  | "playful"
  | "tender"
  | "proud"
  | "silly"
  | "milestone"
  | "gift"
  | "comfort"
  | "victory"
  | "creative"
  | "vulnerable"
  | "general";

export const SHARED_MOMENT_VIBES: readonly SharedMomentVibe[] = [
  "warm",
  "playful",
  "tender",
  "proud",
  "silly",
  "milestone",
  "gift",
  "comfort",
  "victory",
  "creative",
  "vulnerable",
  "general",
];

export interface SharedMoment {
  id: number;
  summary: string;
  vibe: SharedMomentVibe | string;
  when: string;
  created_at: string;
  salience: number;
  pinned: boolean;
  source: "tag" | "llm" | "manual" | string;
  confidence: number;
  source_message_ids: number[];
  last_anniversaried_at: string | null;
}

export interface SharedMomentsResponse {
  items: SharedMoment[];
  total: number;
  offset: number;
  limit: number;
}

export interface RelationshipAxes {
  last_moved?: Record<string, string>;
  user_id: string;
  closeness: number;
  humor: number;
  trust: number;
  comfort: number;
  updated_at: string;
  enabled?: boolean;
}

/** K68 embodied vitality snapshot (WS ``hello.vitality`` +
 * ``vitality_changed``). ``energy`` is null when the feature is off. */
export interface VitalitySnapshot {
  energy: number | null;
  expressiveness_mult: number;
  band: string;
}

export type SleepStatus = "awake" | "winding_down" | "asleep" | "woken";
export type SleepKind = "overnight" | "nap";

export interface SleepEpisodeSnapshot {
  id: number;
  kind: SleepKind;
  reason_code: string;
  reason_text: string;
  started_at: string;
  ended_at: string | null;
  outcome: string;
  interruptions: Array<Record<string, unknown>>;
  dream_memory_id: number | null;
  diary_memory_id: number | null;
}

export interface SleepSnapshot {
  status: SleepStatus;
  generation: number;
  entered_at: string;
  updated_at: string;
  duration_seconds: number;
  current_episode_id: number | null;
  sleep_kind: SleepKind | null;
  reason_code: string;
  reason_text: string;
  interruption_count: number;
  enabled?: boolean;
  episode: SleepEpisodeSnapshot | null;
}

export interface MilestoneEntry {
  label: string;
  human: string;
  crossed: boolean;
  crossed_at: string | null;
}

export interface AnniversaryTodayPayload {
  moment_id: number;
  summary: string;
  vibe: SharedMomentVibe | string;
  days_ago: number;
  window_label: string;
}

export interface SharedRitual {
  key: string;
  label: string;
  cadence: string;
  shape: string;
  shape_label: string;
  weeks_seen: number;
  share?: number;
  first_seen?: string;
  acknowledged: boolean;
}

export interface TableGameBoard {
  version: number;
  cells: string;
  status: "idle" | "playing" | "paused" | "user_won" | "aiko_won" | "draw" | "resigned";
  last_aiko: number | null;
}

export type TableGameAction = "new" | "move" | "pause" | "resume" | "resign";

export interface TogetherSummary {
  phase: string;
  days_known: number;
  total_turns: number;
  total_sessions: number;
  first_seen_at: string | null;
  milestones: MilestoneEntry[];
  axes: RelationshipAxes;
  anniversary_today: AnniversaryTodayPayload | null;
  recent_moments_count: number;
  /** K73 dyadic shared rituals ("our Friday-evening wind-downs"). */
  shared_rituals?: SharedRitual[];
}

export interface MemoriesResponse {
  memories: Memory[];
  count: number;
  total: number;
  cap: number;
  enabled: boolean;
}

export interface MemoryUpdatePatch {
  content?: string;
  kind?: MemoryKind | string;
  salience?: number;
  /** Schema v8: explicit tier override. Pinned rows are coerced back
   * to ``"long_term"`` server-side regardless of what's sent. */
  tier?: MemoryTier;
}

export interface MemoryCreatePayload {
  content: string;
  kind?: MemoryKind | string;
  salience?: number;
  /** Schema v8: defaults to ``"long_term"`` server-side when omitted. */
  tier?: MemoryTier;
}

/** Server response for ``POST /api/memories``. Either ``memory`` (a brand
 * new row was created) or ``deduped_into`` (the new content collapsed into
 * an existing near-duplicate whose salience was bumped). */
export interface MemoryCreateResponse {
  memory?: Memory;
  deduped_into?: Memory;
}

// ── Memory conflicts (F5) ───────────────────────────────────────────

/** One ``memory_conflicts`` row. The two memory snapshots are inlined
 * so the side-by-side card can render without a second round trip. */
export interface MemoryConflictPair {
  id: number;
  memory_a_id: number;
  memory_b_id: number;
  memory_a: Memory | null;
  memory_b: Memory | null;
  similarity: number;
  confidence_delta: number;
  heuristic_label: "definite" | "borderline" | "no";
  heuristic_signals: string[];
  llm_verdict: "YES" | "NO" | "UNRELATED" | null;
  llm_reason: string | null;
  status: "open" | "auto_resolved" | "user_resolved" | "dismissed";
  winner_id: number | null;
  loser_id: number | null;
  resolution_action: "demote" | "delete" | "dismiss" | null;
  flagged_by: "auto" | "aiko";
  detected_at: string;
  resolved_at: string | null;
}

export interface MemoryConflictsResponse {
  open: MemoryConflictPair[];
  recently_auto_resolved: MemoryConflictPair[];
  counts: {
    open: number;
    auto_resolved: number;
    user_resolved: number;
    dismissed: number;
  };
}

// ── K9 topic-graph browser ──────────────────────────────────────────

export interface TopicGraphMember {
  id: number;
  content: string;
  kind: string;
  salience: number;
  tier: string;
}

export interface TopicGraphCluster {
  cluster_id: number;
  summary: string;
  size: number;
  representative_id: number;
  kind_counts: Record<string, number>;
  members: TopicGraphMember[];
}

export interface TopicGraphSnapshot {
  enabled: boolean;
  total_memories: number;
  total_clusters: number;
  clustered_memories: number;
  similarity: number;
  min_cluster_size: number;
  filter_threshold: number;
  // Persistence telemetry (v20). ``persistent`` flips true once the
  // cluster store is wired; cluster management (rename / pin / forget) is
  // only available in that mode.
  persistent?: boolean;
  pending_unclustered?: number;
  algorithm?: string;
  neighbors_k?: number;
  resolution?: number;
  clusters: TopicGraphCluster[];
}

// ── Higher-order concepts (L1/L2 debug surface) ─────────────────────

export interface ConceptEvidence {
  src_type: string; // "memory" | "cluster" | "concept"
  src_id: string;
  relation: string;
  polarity: number;
  strength: number;
  ordinal: number | null;
  // Resolved, full-text label (memory content / cluster summary / concept
  // label). Empty when the target row is gone. Never truncated.
  label: string;
}

export interface ConceptRow {
  id: number;
  label: string;
  kind: string;
  subject: string; // "user" | "aiko" | "relationship"
  evidence_model: string;
  status: string; // "candidate" | "active" | "dormant" | "retired" | ...
  confidence: number;
  plasticity: number;
  /**
   * L32 importance: how much the belief *matters*, a separate axis from
   * how likely it is to be true. Derived at read time from the kind's
   * stake prior plus the emotional charge of the topics it stands on, so
   * it is absent on older payloads and whenever the affect maps are
   * unreadable. `importance_prior` is the bare kind stake and
   * `importance_charge` the lift on top, kept apart so the panel can show
   * which of the two produced the number.
   */
  importance?: number;
  importance_prior?: number;
  importance_charge?: number;
  evidence_count: number;
  distinct_source_count: number;
  rationale: string;
  created_at: string;
  first_evidence_at: string | null;
  last_reinforced_at: string | null;
  promoted_at: string | null;
  dim: number;
  evidence: ConceptEvidence[];
}

export interface ConceptsSnapshot {
  enabled: boolean;
  /** Concepts in the whole store, whatever the filter and page. */
  total: number;
  /** Concepts the current status/subject/kind/search filter selects —
   *  what paging divides. Absent on responses from an older backend. */
  matched?: number;
  offset?: number;
  limit?: number;
  /** Always tallied over the whole store, so the filter pills show real
   *  counts on any page — including while a narrower filter is active,
   *  which is what makes it possible to navigate back out of one. */
  counts: {
    by_status: Record<string, number>;
    by_subject: Record<string, number>;
    by_kind?: Record<string, number>;
  };
  concepts: ConceptRow[];
}

/** L30 — one guess Aiko invented and has not established, as the debug
 *  shelf reports it. Distinct from a concept in the two fields that
 *  matter: `credence` is *asserted* by the proposer and never recomputed
 *  (a concept's confidence is derived from evidence and re-derived every
 *  L3 tick), and `status` runs its own lifecycle. See
 *  `docs/hypotheses.md`. */
export interface HypothesisRow {
  hypothesis_id: number;
  statement: string;
  kind: string;
  subject: string;
  rationale: string;
  quality?: {
    version?: number;
    inspiration?: { type?: string; id?: number; text?: string; quote?: string; created_at?: string | null };
    useful_because?: string;
    alternative?: string;
    check_question?: string;
    raise_when?: string;
  };
  origin: string;
  origin_refs: number[];
  /** `open` | `supported` | `refuted` | `expired` | `merged` | `graduated`. */
  status: string;
  credence: number;
  support_count: number;
  refute_count: number;
  asked_count: number;
  unsettled: number;
  /** `open` or `supported` — the two statuses that count against the cap. */
  live: boolean;
  /** Set once a confirmation matched a concept that already held the
   *  belief. A linked row goes quiet everywhere by design. */
  linked_concept_id: number | null;
  graduated_concept_id: number | null;
  graduated_memory_id: number | null;
  answer_memory_ids: number[];
  created_at: string;
  last_tested_at: string | null;
  closed_at: string | null;
}

/** The grounded half: a candidate concept the L30a lane can draw from.
 *  It has no row of its own — this shape is derived on read, which is why
 *  it carries `confidence` rather than `credence` and cannot be given a
 *  verdict here. */
export interface GroundedHypothesisRow {
  origin: string;
  concept_id: number;
  statement: string;
  kind: string;
  subject: string;
  rationale: string;
  confidence: number;
  distinct_source_count: number;
  unsettled: number;
  created_at: string;
}

/** Shelf stock against the caps. Answers the question an empty lane
 *  raises: is the shelf bare, or full of rows nothing will surface? */
export interface HypothesisStateInfo {
  invention_enabled: boolean;
  ask_enabled: boolean;
  store: boolean;
  live: number;
  linked?: number;
  by_status: Record<string, number>;
  max_open: number | null;
  ttl_hours: number | null;
  graduate_min_support: number | null;
  graduate_min_credence: number | null;
}

export interface HypothesisShelf {
  state: HypothesisStateInfo;
  invented: HypothesisRow[];
  grounded: GroundedHypothesisRow[];
  forceable_verdicts: string[];
}

/** What a forced verdict did. Reported as a diff because the write goes
 *  through the live post-turn path, which returns nothing. */
export interface HypothesisVerdictResult {
  verdict: string;
  answer_memory_id: number | null;
  before: HypothesisVerdictSnapshot;
  after: HypothesisVerdictSnapshot | null;
}

export interface HypothesisVerdictSnapshot {
  status: string;
  credence: number;
  support_count: number;
  refute_count: number;
  statement: string;
  linked_concept_id: number | null;
  graduated_concept_id: number | null;
  graduated_memory_id: number | null;
}

/** Where a cue is in its life. ``used`` means Aiko actually said the
 *  thing (post-turn matching found its subject in the transcript), not
 *  merely that the block reached her prompt — that's `surfaced`. */
export type CueState =
  | "pending"
  | "surfaced"
  | "awaiting"
  | "used"
  | "expired"
  | "superseded";

export const CUE_STATES: readonly CueState[] = [
  "pending",
  "surfaced",
  "awaiting",
  "used",
  "expired",
  "superseded",
];

/** One row of ``cue_pool`` — a conversational move Aiko is holding.
 *  ``surfaced_count`` counts turns she was shown it and didn't take it;
 *  ``ask_count`` counts times she asked and got no answer. */
export interface CueRow {
  id: number;
  cue_type: string;
  subject: string;
  text: string;
  payload: Record<string, unknown>;
  state: CueState;
  surfaced_count: number;
  ask_count: number;
  last_surfaced_at: string | null;
  last_asked_at: string | null;
  not_before: string | null;
  created_at: string;
  expires_at: string | null;
  used_at: string | null;
  /** How the match was made, e.g. ``lexical:0.67`` / ``answered/cosine:0.81``
   *  — or the reason it died (``max_surfacings/...``, ``unanswered``). */
  used_evidence: string | null;
}

/** Per-type scoreboard. The mean is the number that says whether a cue
 *  type earns its keep: one that routinely needs showing twice is one
 *  whose framing isn't landing. */
export interface CueTypeStats {
  cue_type: string;
  total: number;
  asks: number;
  mean_surfacings_before_use: number | null;
  pending: number;
  surfaced: number;
  awaiting: number;
  used: number;
  expired: number;
  superseded: number;
}

export interface CuePoolResponse {
  cues: CueRow[];
  count: number;
  total: number;
  stats: CueTypeStats[];
  types: string[];
  enabled: boolean;
}

/** One (kind, subject) row of the L22 label-register readout. Always read
 *  per kind: a high `top_lead_pct` is correct for `value` ("Jacob values
 *  ...") and a collapse for `identity` ("Jacob treats the ..."). */
export interface ConceptRegisterEntry {
  n: number;
  frame_pct: number;
  jargon_pct: number;
  top_lead_ngram: string;
  top_lead_pct: number;
}

/** L22 quality scoreboard — whether the concept *layer* is healthy, as
 *  opposed to what it currently believes. Advisory only. */
export interface ConceptQualityReport {
  enabled: boolean;
  generated_at: string;
  thresholds: Record<string, number>;
  totals: {
    total: number;
    by_status: Record<string, number>;
    by_subject: Record<string, number>;
    by_kind: Record<string, number>;
    by_kind_subject: Record<string, number>;
  };
  flow: {
    window_days?: number;
    concepts_per_day?: number | null;
    events?: Record<string, number>;
    promotion_rate_pct?: number;
    reinforced_events?: number;
    merged_events?: number;
    contradicted_events?: number;
    demotion_events?: number;
  };
  confidence: {
    by_status?: Record<
      string,
      { n: number; min: number; mean: number; max: number }
    >;
    high_confidence_pct?: number;
    high_confidence_threshold?: number;
  };
  evidence: {
    promote_min_sources?: number;
    active_below_bar?: number;
    active_zero_source?: number;
    single_cluster_active?: number;
    weak_memory_active?: number;
    distinct_source_histogram?: Record<string, number>;
  };
  duplicates: {
    band?: { floor: number; ceiling: number };
    pair_count: number;
    pairs: {
      kind: string;
      subject: string;
      cosine: number;
      a: { id: number; label: string };
      b: { id: number; label: string };
    }[];
  };
  register: Record<string, ConceptRegisterEntry>;
  pruning: {
    active?: number;
    unreinforced_since_promotion?: number;
    unreinforced_pct?: number;
    median_engaged_days_to_dormant?: number | null;
    // Flow figures. The stock counts above move only as fast as decay
    // (tens of conversation hours), so these are what actually responds to
    // a promotion-threshold change.
    promotions_per_day?: number | null;
    recent_window_days?: number;
    promoted_recent?: number;
    promotions_per_day_recent?: number;
    unreinforced_recent?: number;
    unreinforced_recent_pct?: number;
  };
}

// One entry in Aiko's concept discovery timeline -- an "aha!" moment.
export interface ConceptEvent {
  id: number;
  concept_id: number | null; // soft ref; may be null if concept deleted
  event_type: string; // "discovered" (v1) | "reinforced" | "promoted" | ...
  kind: string;
  subject: string; // "user" | "aiko" | "relationship"
  label: string; // snapshot of the concept label at event time
  confidence: number;
  novelty: number; // 1 - cosine to nearest prior concept (1.0 = first)
  evidence_count: number;
  distinct_source_count: number;
  source_kinds: string; // comma-joined, e.g. "cluster" / "memory"
  reason: string; // generated, factual one-liner
  created_at: string;
}

export interface ConceptTimeline {
  enabled: boolean;
  total: number;
  events: ConceptEvent[];
}

// ── L17: concept evolution (how a belief changed, and why) ──────────
// The causal record, as distinct from ConceptEvent's raw lifecycle log:
// only movement the L17b classifier judged to be real learning.
export interface ConceptLearningEvent {
  id: number;
  fingerprint: string;
  // "succession" | "relabel" | "emergence" | "loss" | "revival"
  shape: string;
  concept_id: number | null;
  prior_concept_id: number | null; // the belief this one succeeded
  kind: string;
  subject: string;
  old_label: string;
  new_label: string;
  because: string;
  resolution: string;
  salience: number;
  plasticity: number;
  confidence_delta: number;
  cosine: number | null; // succession only
  decisive_event_id: number;
  trigger_event_ids: number[];
  evidence_refs: [string, string][];
  evidence_labels: string[]; // resolved at detection time; survives pruning
  created_at: string;
}

export interface ConceptLearningFeed {
  enabled: boolean;
  total: number;
  counts: Record<string, number>;
  events: ConceptLearningEvent[];
}

export interface ConceptLifecyclePoint {
  id: number;
  event_type: string;
  label: string;
  confidence: number;
  reason: string;
  created_at: string;
}

export interface ConceptProvenance {
  enabled: boolean;
  concept_id: number;
  resolved_id?: number; // differs when the concept was merged away
  exists?: boolean;
  label?: string;
  kind?: string;
  subject?: string;
  status?: string;
  alias_chain?: number[];
  absorbed?: {
    absorbed_id: number;
    absorbed_label: string;
    merged_at: string;
  }[];
  prior_labels?: string[]; // every wording this belief has worn
  generalization_reviews?: {
    target_depth: number;
    lane: "reviews" | "reconsiderations";
    completed_at: string;
    premises: Record<string, string>; // offered concept ID to input revision
    policy_version: number;
    outcome: string | { proposals: number; added: number; reinforced: number };
  }[];
  learning_events?: ConceptLearningEvent[];
  lifecycle?: ConceptLifecyclePoint[];
}

export interface ConceptDriftState {
  enabled: boolean;
  watermark?: number;
  latest_event_id?: number;
  pending?: {
    fingerprint: string;
    shape: string;
    subject: string;
    old: string;
    new: string;
    because: string;
    salience: number;
  }[];
  recorded?: number;
  by_shape?: Record<string, number>;
  // Cold-start backfill: the highest concept id the sweep has walked.
  sweep_cursor?: number;
  sweep_done?: boolean;
}

// ── L19 self-history (the autobiography traversal) ───────────────────

export type SelfHistoryChange =
  | "flipped"
  | "faded"
  | "revived"
  | "born"
  | "settled";

export interface SelfHistoryEntry {
  concept_id: number;
  label: string;
  kind: string;
  status: string;
  change: SelfHistoryChange;
  at: string;
  because?: string;
  prior_label?: string; // what it used to be, when flipped
  learning_event_ids?: number[];
  absorbed_labels?: string[];
}

export interface SelfHistoryEra {
  label: string;
  start: string;
  end: string;
  entries: SelfHistoryEntry[];
  truncated?: number;
}

export interface RecordedChoiceSource {
  run_id: string;
  choice_event_id: number | null;
  completion_event_id: number;
  recorded_at: string;
}

export interface RecordedChoiceHistory {
  from: string;
  to: string;
  truncated: boolean;
  coverage: { reviewed_runs: number; missing_cue_receipts: number };
  finding: {
    statement: string;
    earlier?: RecordedChoiceSource[];
    later: RecordedChoiceSource[];
  } | null;
}

export interface SelfHistoryArc {
  enabled: boolean;
  subject: string;
  // True when the trail is too sparse to narrate: Aiko is expected to say
  // she has no record rather than fill the gap.
  thin_record: boolean;
  span_days: number;
  first_evidence_at: string;
  total_concepts: number;
  counts: Record<string, number>;
  eras: SelfHistoryEra[];
  choice_history?: RecordedChoiceHistory;
}

// ── L17f evolution diary (the periodic "how I've changed" log) ───────

export interface EvolutionDiaryEntry {
  id: number;
  entry: string;
  period_start: string;
  period_end: string;
  event_watermark: number;
  // The provenance behind the paragraph: hand these to
  // getConceptProvenance to check a line against its evidence.
  learning_event_ids: number[];
  concept_ids: number[];
  shape_counts: Record<string, number>;
  salience_max: number;
  created_at: string;
}

export interface EvolutionDiaryFeed {
  enabled: boolean;
  total: number;
  watermark?: number;
  entries: EvolutionDiaryEntry[];
}

// ── K10 persona regression (golden-turn drift eval) ─────────────────

export interface PersonaRegressionResult {
  id: string;
  scope: string;
  passed: boolean;
  failures: string[];
  reply_preview: string;
}

export interface PersonaRegressionSnapshot {
  ran_at?: string;
  model?: string;
  ran_ms?: number;
  total?: number;
  passed?: number;
  failed?: number;
  results?: PersonaRegressionResult[];
  error?: string;
}

// ── K90 lead/follow metrics ─────────────────────────────────────────

export interface LeadFollowBlock {
  block: string;
  fired: number;
  rate: number;
  per_hundred_turns: number;
  avg_chars: number;
}

export interface LeadFollowBlocks {
  available: boolean;
  /** Why there is nothing to show — block firing is not retroactive. */
  reason: string;
  turns: number;
  blocks: LeadFollowBlock[];
}

export interface LeadFollowCohort {
  /** Days back; null is the whole log. */
  window_days: number | null;
  turns: number;
  question_end_rate: number;
  avg_questions: number;
  mean_words: number;
  median_words: number;
  anaphoric_opener_rate: number;
  mean_opener_echo: number;
  opener_echo_turns: number;
  mean_own_material: number;
  own_material_turns: number;
  top_openers: { opener: string; count: number }[];
  blocks: LeadFollowBlocks;
}

export interface LeadFollowSnapshot {
  generated_at?: string;
  total_assistant_turns?: number;
  history_messages?: number;
  cohorts?: LeadFollowCohort[];
  error?: string;
}

// ── K2 theory-of-mind beliefs ───────────────────────────────────────

export type BeliefKind = "mood" | "opinion";
export type BeliefStatus = "active" | "confirmed" | "contradicted" | "stale";
export type BeliefSource = "self_tag" | "worker" | "manual";

export interface Belief {
  id: number;
  user_id: string;
  kind: BeliefKind;
  topic: string;
  predicted_state: string;
  confidence: number;
  /** Mood beliefs only; null for opinions. */
  valence: number | null;
  /** Mood beliefs only; null for opinions. */
  arousal: number | null;
  source: BeliefSource;
  source_message_id: number | null;
  observed_at: string;
  last_checked_at: string | null;
  status: BeliefStatus;
  /** Stamp of the last detected mismatch with the live signal. */
  gap_seen_at: string | null;
  metadata: Record<string, unknown>;
}

export interface BeliefsResponse {
  beliefs: Belief[];
  counts?: {
    active: number;
    confirmed: number;
    contradicted: number;
    stale: number;
  };
  enabled: boolean;
}

// ── Phase 4a agenda (I3) ────────────────────────────────────────────

export type AgendaStatus = "open" | "done" | "dropped" | "snoozed";

/** Mirrors ``AgendaItem.to_dict()`` on the backend. */
export interface AgendaItem {
  id: number;
  goal: string;
  status: AgendaStatus;
  importance: number;
  created_at: string;
  due_at: string | null;
  last_groomed_at: string | null;
}

export interface AgendaResponse {
  items: AgendaItem[];
  enabled: boolean;
}

// ── One-shot boot notices surfaced as toasts (I7) ───────────────────

export interface StartupNotice {
  /** Mapped to a ToastKind on the client; unknown falls back to info. */
  kind: "memory" | "info" | "warning" | "error";
  text: string;
  /** Stable machine code (e.g. "embedding_rebuild") for dedupe/testing. */
  code?: string;
  detail?: unknown;
}

// ── Live2D avatar (fixed Alexia bundle) ─────────────────────────────

export interface ExpressionRef {
  name: string;
  file: string;
}

export interface MotionRef {
  name: string;
  file: string;
}

/** Single overlay binding (sweat / blush / dizzy / question / ...). */
export interface OverlayBinding {
  /**
   * Either a real Live2D parameter id (drives the param directly) or
   * a synthetic ``"expr:<name>"`` value pointing at an expression
   * file the renderer can call ``model.expression(name)`` on.
   */
  param_id: string;
  on_value: number;
  decay_ms: number;
  label_en: string;
}

/** One parameter contribution inside a multi-param outfit binding. */
export interface OutfitParam {
  param_id: string;
  on_value: number;
}

/** One parameter contribution inside an expression file binding.
 * Mirrors :class:`app.core.persona.avatar_profile.ExpressionParam` and is
 * consumed by the renderer's ExpressionChannel arousal-scaler so a
 * single ``cheerful`` reaction reads quieter at low arousal. */
export interface ExpressionParam {
  param_id: string;
  on_value: number;
}

/** Outfit binding (day clothes / pajamas). Composed of one-or-more
 * parameter contributions because real Cubism rigs almost always
 * encode an outfit as a *combination* (clothes body + hood + pose
 * flag), not a single toggle. */
export interface OutfitBinding {
  params: OutfitParam[];
  label_en: string;
  /** Other outfit names this one excludes (e.g. ``["day_clothes"]``). */
  mutex_with: string[];
}

export interface CdiParameter {
  id: string;
  name: string;
  group_id?: string;
}

export interface CdiPart {
  id: string;
  name: string;
}

export interface AvatarSettingsKnobs {
  scale_multiplier: number;
  /**
   * Body-language intensity multiplier consumed by the renderer.
   * ``0.0`` mutes every mood-driven amplitude (breath sway, body
   * tilts, expression strength, sass burst, ...); ``1.0`` is the
   * authored default; ``1.5`` exaggerates within safe rig limits.
   * Backend clamps to [0.0, 1.5] in ``AppSettings.avatar``.
   */
  expressiveness: number;
  /**
   * Outfit selection mode. Mirrors the Python ``OUTFIT_MODES``
   * allow-list in ``app/core/infra/settings.py`` -- update both sides in
   * lockstep when adding a new outfit.
   *  - ``auto``           -> circadian-driven (pajamas at night)
   *  - ``day``            -> always day clothes (baseline)
   *  - ``pajamas``        -> always pajamas (no sleeping cap)
   *  - ``pajamas_hooded`` -> always pajamas with sleeping cap
   */
  auto_outfit: "auto" | "day" | "pajamas" | "pajamas_hooded";
  /**
   * K45 mood inertia: when true, the renderer damps non-mouth
   * expression params proportionally to the gap between the fresh
   * reaction tag's implied affect and the smoothed mood. Mouth
   * params (lipsync ids + mouth-overlay grin) are never damped.
   * Optional in the wire payload so older backends keep working.
   */
  mood_inertia_damping?: boolean;
  /**
   * Phase 4 (expression overhaul) persistent accessory state. Keys
   * are accessory capability stems from the loaded rig
   * (``lollipop`` / ``eyeglasses`` / ``head_sunglasses`` /
   * ``crossed_arms`` / ``eye_color``). Boolean values are toggles;
   * ``eye_color`` is the only enum
   * (``default | both_purple | left_purple | right_purple``).
   * Optional in the wire payload so older backends keep working.
   */
  accessory_state?: Record<string, string | boolean>;
}

/** Phase 4 accessory states for the ``eye_color`` enum accessory.
 * Mirrors :data:`app.core.infra.settings.EYE_COLOR_STATES` — update both
 * sides in lockstep. */
export type EyeColorState =
  | "default"
  | "both_purple"
  | "left_purple"
  | "right_purple";

/** A single accessory catalogue entry as returned by
 * ``GET /api/avatar/accessories``. The SettingsDrawer renders one
 * row per entry; ``available`` controls visibility and
 * ``allowed_outfits`` controls the row's enabled / disabled state
 * against the current outfit. */
export interface AccessoryCatalogueEntry {
  key: string;
  kind: "toggle" | "enum";
  available: boolean;
  /** Outfit capability names this accessory renders under
   * (``["day_clothes"]`` for crossed_arms). Empty list = no
   * outfit constraint, the row is always enabled. */
  allowed_outfits: string[];
  value: string | boolean;
  /** Present only for enum accessories (today: ``eye_color``). */
  options?: string[];
  default?: string;
}

export interface AccessoryCatalogue {
  accessories: AccessoryCatalogueEntry[];
  /** ``"day"`` / ``"pajamas"`` / ``"pajamas_hooded"`` / ``""`` —
   * the renderer's current outfit, used to gate accessories whose
   * ``allowed_outfits`` excludes it. */
  active_outfit: ResolvedOutfit;
}

export interface AvatarProfile {
  display_name: string;
  /** Filename within /avatar/. Empty for the standalone 3D profile. */
  entry_filename: string;
  rig_revision?: string;
  cubism_version: number;
  expressions: ExpressionRef[];
  motions: Record<string, MotionRef[]>;
  /** Mapping from reaction (cheerful/sad/...) to expression.name. */
  reaction_mapping: Record<string, string>;
  idle_motion_group: string | null;
  talk_motion_group: string | null;
  lip_sync_ids?: string[];
  eye_blink_ids?: string[];
  parameters: CdiParameter[];
  parts: CdiPart[];
  /** Capability flags keyed by ``has_<name>`` (has_pajamas, has_blush, ...). */
  capabilities: Record<string, boolean>;
  overlays: Record<string, OverlayBinding>;
  outfits: Record<string, OutfitBinding>;
  /** Expression-file → list of (Param ID, Value) bindings parsed from
   * each rig's ``.exp3.json``. The ExpressionChannel reads this to
   * arousal-scale the same params the rig's ``expressionManager`` is
   * Add-blending each frame, so a single ``cheerful`` reaction reads
   * quieter at low arousal. Optional for forward compatibility with
   * minimal rigs / older cached payloads. */
  expression_params?: Record<string, ExpressionParam[]>;
  /** Param IDs that paint a stylised mouth-shape overlay on top of
   * the rig's real lip-synced mouth (e.g. ``Param54`` "Grin" on
   * Alexia). When non-empty, ``ExpressionChannel`` tapers any
   * expression-param write whose id is in this list against the
   * live audio amplitude — so the grin fades out while Aiko is
   * speaking and snaps back in as soon as she falls silent.
   * Optional for backwards compatibility with cached payloads. */
  mouth_overlay_param_ids?: string[];
  /** Expression filenames whose param list intersects
   * ``mouth_overlay_param_ids`` — i.e. firing them would paint a
   * stylised mouth overlay competing with lip-sync. For Alexia this
   * is ``["lzx"]``. Pre-computed on the backend so the channel
   * doesn't re-walk ``expression_params`` every dispatch. Optional
   * for backwards compatibility with cached payloads. */
  mouth_blocking_expressions?: string[];
  /** Expression filenames that only render correctly when the active
   * outfit is in the listed capability set. For Alexia this is
   * ``{"zs1": ["day_clothes"]}`` because the crossed-arms pose's
   * exp3 explicitly zeroes the pajamas envelope params. The channel
   * consults this in ``_applyTarget`` and falls back through the
   * neighbour chain when the gate fails. Optional for backwards
   * compatibility. */
  outfit_gated_expressions?: Record<string, string[]>;
  /** K45 mood inertia: reaction tag → implied ``[valence, arousal]``
   * target derived server-side from the affect impulse table.
   * ``ExpressionChannel`` compares the fresh reaction's target
   * against the smoothed mood and damps non-mouth expression params
   * proportionally to the gap. Directionless reactions (neutral /
   * thoughtful) are absent. Optional for backwards compatibility
   * with cached payloads — missing map disables damping. */
  reaction_affect_targets?: Record<string, [number, number]>;
  /** All cat-tail param IDs in declaration order. Empty when the
   * loaded model isn't a cat-girl rig. */
  cat_tail_param_ids: string[];
  /** All cat-ear segment param IDs in declaration order. Empty when
   * the model has no per-side ear segments addressable. */
  cat_ear_param_ids: string[];
  /** User-tunable runtime knobs layered on top of the immutable profile. */
  settings: AvatarSettingsKnobs;
  /** False = the bundle directory was missing on disk at boot. */
  loaded: boolean;
  /** Latest circadian period (drives auto-outfit). */
  circadian_period?: CircadianPeriod;
  /** Resolved outfit ("pajamas"/"day"/""), recomputed server-side. */
  resolved_outfit?: ResolvedOutfit;
}

export interface AvatarResponse {
  avatar: AvatarProfile;
}

/** Transient overlay pulse driven by ``[[overlay:X]]`` tags from the LLM. */
export interface AvatarOverlayState {
  name: string;
  /** Wall-clock ms (Date.now() + duration_ms) when the pulse fades out. */
  expiresAt: number;
}

/** One-shot motion playback driven by ``[[motion:X]]`` tags from the LLM.
 * The renderer subscribes by reference identity (a fresh object indicates a
 * new motion to play) and calls ``model.motion(group, index)``. */
export interface AvatarMotionState {
  name: string;
  group: string;
  index: number;
  /** Wall-clock ms when the directive arrived; used as a debounce key. */
  firedAt: number;
  /** Optional priority lane the renderer should enqueue this motion on:
   *   - ``idle`` (B2 listening micro-cues): low priority, pre-empted
   *     by any ``normal`` motion that lands during the same listening
   *     window;
   *   - ``normal`` (default): the LLM-driven gesture path;
   *   - ``force``: bypasses the lane and stops whatever is playing.
   * Backwards-compatible: payloads without this field are treated as
   * ``normal``. */
  priority?: "idle" | "normal" | "force";
}

export interface MetricsSnapshot {
  user_message_id?: number;
  mode?: string;
  capture_ms?: number;
  stt_ms?: number;
  llm_ms?: number;
  tts_ms?: number;
  total_ms?: number;
  // Token totals (combined streaming + tool-pass).
  prompt_tokens?: number;
  // Largest single Ollama call's prompt tokens = true context-window
  // occupancy. ``prompt_tokens`` above is the summed cost across both
  // passes and double-counts the system prompt on tool turns.
  context_tokens?: number;
  completion_tokens?: number;
  reasoning_tokens?: number | null;
  answer_tokens?: number | null;
  total_tokens?: number;
  // Ollama timing breakdown.
  total_duration_ms?: number;
  eval_duration_ms?: number;
  prompt_eval_duration_ms?: number;
  tokens_per_second?: number;
  // Context fill.
  context_window?: number;
  context_source?: "config" | "client" | "ollama_show" | "fallback" | string;
  prompt_pct?: number;
  // Prompt-assembly telemetry.
  system_tokens?: number;
  summary_tokens?: number;
  rag_tokens?: number;
  history_tokens?: number;
  user_tokens?: number;
  tool_tokens?: number;
  tool_schema_tokens?: number;
  history_messages_kept?: number;
  history_dropped_count?: number;
  summary_active?: boolean;
  summary_messages?: number;
  // Compaction state.
  compaction_triggered?: boolean;
  compactions_total?: number;
  // Phase 1c: time-to-first-stream-delta + slow-token filler.
  first_token_ms?: number;
  filler_emitted?: boolean;
  // P16: post-turn inner-life cascade wall time. Runs after the reply
  // has finished streaming, so it is not included in ``total_ms``.
  post_turn_ms?: number;
  post_turn_embed_calls?: number;
  post_turn_embed_ms?: number;
  post_turn_embed_wait_ms?: number;
  post_turn_stage_ms?: Record<string, number>;
  post_turn_unattributed_ms?: number;
}

export interface MetricsConfig {
  model: string;
  context_window: number;
  context_source: string;
  max_prompt_tokens_pct: number;
  summary_idle_seconds: number;
  summary_min_unsummarized_messages: number;
  summary_target_tokens: number;
}

export interface MetricsResponse {
  last: MetricsSnapshot;
  average: MetricsSnapshot & { window?: number };
  config: MetricsConfig;
}

/** On-demand snapshot of the last turn's assembled system prompt
 * (``GET /api/debug/last-prompt``). ``prompt`` is empty before the
 * first turn; ``captured_at`` is epoch seconds (or ``null``). */
export interface LastSystemPromptResponse {
  prompt: string;
  system_tokens: number;
  context_tokens: number;
  mode: string;
  captured_at: number | null;
}

// ── WebSocket message envelopes ──────────────────────────────────────

/** Phase 2b: mood_state — a continuous valence/arousal/named-mood snapshot. */
export interface MoodState {
  label: string;
  intensity: number;
  valence: number;
  arousal: number;
}

export type CircadianPeriod =
  | "late_night"
  | "early_morning"
  | "morning"
  | "midday"
  | "afternoon"
  | "evening"
  | "night"
  | "";

/** Resolved outfit name. ``""`` means the avatar has no outfit toggles at all. */
export type ResolvedOutfit = "pajamas" | "pajamas_hooded" | "day" | "";

/** Phase 1a: backchannel hint derived from a stt_partial transcript. */
export type BackchannelHint =
  | "agreement"
  | "disagreement"
  | "surprise"
  | "amusement"
  | "concern"
  | "confused"
  | "thinking";

// ── Aiko's room (virtual world) ────────────────────────────────────

export type WorldKind =
  | "food"
  | "book"
  | "gadget"
  | "furniture"
  | "toy"
  | "keepsake"
  | "decor"
  | "plant"
  | "seed"
  | "vessel"
  | "art_supply"
  | "sketchbook"
  | "accessory"
  | "container"
  | "other";

export const WORLD_KINDS: readonly WorldKind[] = [
  "food",
  "book",
  "gadget",
  "toy",
  "keepsake",
  "decor",
  "furniture",
  "plant",
  "seed",
  "vessel",
  "art_supply",
  "sketchbook",
  "accessory",
  "container",
  "other",
];

export const WORLD_PORTABLE_KINDS: readonly WorldKind[] = [
  "food",
  "book",
  "toy",
  "keepsake",
  "seed",
  "vessel",
  "art_supply",
  "sketchbook",
  "accessory",
  "container",
];

export function isWorldPortableKind(kind: string): boolean {
  return (WORLD_PORTABLE_KINDS as readonly string[]).includes(kind);
}

export type WorldPosture =
  | "lying"
  | "sitting"
  | "standing"
  | "curled_up"
  | "leaning";

export const WORLD_POSTURES: readonly WorldPosture[] = [
  "sitting",
  "lying",
  "standing",
  "curled_up",
  "leaning",
];

export type WorldActivity =
  | "idle"
  | "reading"
  | "tinkering"
  | "napping"
  | "watching_screens"
  | "thinking"
  | "snacking"
  | "stretching"
  | "looking_outside"
  | "doodling";

export const WORLD_ACTIVITIES: readonly WorldActivity[] = [
  "idle",
  "watching_screens",
  "reading",
  "tinkering",
  "thinking",
  "snacking",
  "napping",
  "stretching",
  "looking_outside",
  "doodling",
];

export interface WorldScene {
  id: number;
  slug: string;
  name: string;
  description: string;
  origin: "builtin" | "custom" | string;
  locked: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorldLocation {
  id: number;
  slug: string;
  name: string;
  description: string;
  position: number;
  scene_id: number;
  locked: boolean;
}

export interface WorldItem {
  id: number;
  slug: string;
  name: string;
  description: string;
  kind: WorldKind | string;
  consumable: boolean;
  quantity: number;
  location_id: number | null;
  home_location_id?: number | null;
  state: Record<string, unknown>;
  given_by: string | null;
  created_at: string;
  updated_at: string;
  home_drink?: {
    handoff?: "offered" | "held" | "returned" | null;
    choices?: Partial<Record<"take" | "return" | "open" | "sip" | "finish", string>>;
    recipe: string | null;
    name: string | null;
    remaining_ml: number;
    temperature_band: string;
    clean: boolean;
    has_lid: boolean;
    lid_closed: boolean;
    as_of: string;
  };
  home_bathroom?: {
    as_of: string;
    bath_phase: string;
    bath_ready_to_finish: boolean;
    bath_ready_at: string | null;
    water_temperature_band: string;
    towel: string;
    last_brushed_teeth_at: string | null;
  };
}

export interface WorldState {
  location_id: number | null;
  scene_id: number | null;
  posture: WorldPosture | string;
  activity: WorldActivity | string;
  canonical_activity?: WorldActivity;
  mood_note: string;
  updated_at: string;
}

export interface SharedGift {
  kind?: "note";
  text?: string;
  spot?: string;
  id: string;
  title: string;
  status: "offered" | "kept";
  at: string;
  answered_at?: string;
}

export interface WorldSnapshot {
  shared_gifts?: SharedGift[];
  state: WorldState;
  scenes: WorldScene[];
  locations: WorldLocation[];
  items: WorldItem[];
  enabled: boolean;
}

export interface KeepsakeNote {
  id: number;
  author: "user" | "aiko";
  text: string;
  created_at: string;
}

export interface KeepsakeNotesPage {
  notes: KeepsakeNote[];
  next_before_id: number | null;
}

export interface HomeHouseholdSnapshot {
  enabled: boolean;
  catalogue: { id: string; name: string; kind: string }[];
  orders: { id: string; product: string; status: string; arrives_at: string }[];
  wishlist?: string[];
  stored: { id: number; name: string; lifecycle: { expires_at?: string } }[];
  bin: { id: number; name: string; lifecycle: { expires_at?: string } }[];
  capacity?: number;
  active_space_used?: number;
  actions: { token: string; action: string; item_id: number; summary: string }[];
}

/** Surgical patch broadcast over WS after every world write. The reducer
 * applies whichever discriminator field is present. */
export type WorldPatch =
  | { state: WorldState }
  | { location: WorldLocation }
  | { scene: WorldScene }
  | { item: WorldItem }
  | { deleted_location_id: number }
  | { deleted_item_id: number }
  | { deleted_scene_id: number }
  | {
      snapshot: {
        shared_gifts?: SharedGift[];
        state: WorldState;
        locations: WorldLocation[];
        items: WorldItem[];
        scenes?: WorldScene[];
      };
    };

export interface WorldStatePatch {
  location_id?: number | null;
  scene_id?: number | null;
  posture?: WorldPosture | string;
  activity?: WorldActivity | string;
  mood_note?: string;
}

export interface WorldLocationPayload {
  name: string;
  description?: string;
  slug?: string;
  scene_id?: number;
}

export interface WorldScenePayload {
  name: string;
  description?: string;
  slug?: string;
}

export interface WorldItemPayload {
  name: string;
  kind?: WorldKind | string;
  description?: string;
  slug?: string;
  location_id?: number | null;
  consumable?: boolean;
  quantity?: number;
  state?: Record<string, unknown>;
  given_by?: string;
}

// ── H11 weather sync ──────────────────────────────────────────────────

/** One coarse weather condition bucket driving the persona overlay. */
export type WeatherCondition =
  | "clear"
  | "cloudy"
  | "fog"
  | "rain"
  | "snow"
  | "storm";

/** Normalized current-conditions snapshot (mirrors the backend
 * ``WeatherSnapshot.to_dict``). */
export interface WeatherSnapshot {
  condition: WeatherCondition | string;
  description: string;
  temperature: number;
  apparent_temperature: number;
  humidity: number;
  wind_speed: number;
  is_day: boolean;
  weather_code: number;
  season: string;
  units: string;
  temp_unit: string;
  location_label: string;
  fetched_at: string;
}

/** Masked weather settings snapshot from ``GET /api/settings``. */
export interface WeatherSettingsSnapshot {
  sync_enabled: boolean;
  provider?: string;
  geocoder?: string;
  location_name: string;
  latitude?: number | null;
  longitude?: number | null;
  round_coordinates?: boolean;
  units: string;
  refresh_interval_minutes?: number;
  has_api_key?: boolean;
  api_key_env?: string;
  current?: WeatherSnapshot | null;
  last_failed_at?: string | null;
}

export interface UserPresence { present: boolean; manual_away: boolean }

export type WsServerEvent =
  | ({ type: "presence_state" } & UserPresence)
  | { type: "plugins_updated"; plugin_id: string }
  | {
      type: "hello";
      settings_revision?: number;
      presence?: UserPresence;
      turn_in_progress?: boolean;
      epoch?: number;
      session: string;
      model: string;
      tts_enabled: boolean;
      voice_active?: boolean;
      context_window?: number;
      context_source?: string;
      avatar?: AvatarProfile;
      /** First-run identity. Optional only for backwards compatibility
       * with older backends; missing falls back to a REST fetch. */
      identity?: Identity;
      /** Model named by the ``main_chat`` route that isn't installed on
       * its local Ollama. Empty / absent when the model is ready. */
      missing_chat_model?: string;
      /** Server-assigned id for this WebSocket. Used to determine
       * whether we currently own the microphone in multi-client mode. */
      client_id?: string;
      /** Current voice owner id, if any. */
      voice_owner_id?: string | null;
      /** Client elected to play TTS / earcon audio. Only this window
       * plays PCM so a hidden persona webview can't echo the stream. */
      audio_owner_id?: string | null;
      /** One-shot boot notices surfaced as toasts (I7): e.g. a
       * destructive LanceDB rebuild after an embedding-model swap.
       * Optional for backwards compatibility with older backends. */
      notices?: StartupNotice[];
      /** Companion knobs so the persona overlay and Live header toggle
       * honour master switches on connect. Optional for backwards
       * compatibility. */
      companion?: Pick<
        CompanionSettings,
        | "touch_enabled"
        | "user_reactions_enabled"
        | "persona_touch_banner_enabled"
        | "persona_touch_banner_duration_seconds"
        | "persona_task_banner_enabled"
        | "behavior_posture"
        | "live_quiet"
        | "live_unprompted_speech"
        | "live_mic_consented"
      >;
      /** K68: current body-energy snapshot so the avatar starts at the
       * right gesture/breath amplitude on connect. */
      vitality?: VitalitySnapshot;
      sleep?: SleepSnapshot;
      live_embodiment?: LiveEmbodimentState | null;
    }
  | {
      type: "voice_owner_changed";
      owner_id: string | null;
    }
  | {
      type: "audio_owner_changed";
      owner_id: string | null;
    }
  | { type: "turn_started"; session: string }
  | { type: "user_message_saved"; session: string; message_id: number; text: string; client_send_id?: string; attachments?: AttachmentRef[] }
  | { type: "messages_deleted"; session: string; message_ids: number[] }
  | { type: "reply_replacing"; session: string; user_message_id: number; content?: string }
  | { type: "token"; chunk: string; session?: string }
  | {
      type: "turn_done";
      session?: string;
      metrics: MetricsSnapshot;
      delivery_id?: string;
      /** K32: persisted SQLite ``messages.id`` of the assistant reply,
       * so the client can stamp the live bubble's ``backendId`` and
       * enable the reaction tray. Null on empty/aborted turns. */
      assistant_message_id?: number | null;
    }
  | { type: "metrics_update"; metrics: MetricsSnapshot }
  | {
      type: "context_window";
      context_window: number;
      context_source: string;
      model: string;
    }
  | { type: "model_changed"; model: string }
  | {
      type: "llm_settings_changed";
      // Carries the new catalogue so the store can sync without a
      // follow-up fetch; the reducer falls back to
      // ``GET /api/llm/{providers,routes}`` when they're absent.
      providers?: LlmProvider[];
      routes?: Record<string, LlmRoute>;
    }
  | ({ type: "model_pull_progress" } & ModelPullProgress)
  | {
      type: "tts_state";
      event: "start" | "end";
      text?: string;
      reaction?: string;
      // P25: set only when the speech was cut off (barge-in, explicit
      // stop, TTS disabled mid-utterance) rather than finishing. The
      // client drops its scheduled audio buffer on this; a natural end
      // must be allowed to play out.
      aborted?: boolean;
    }
  | { type: "stt_partial"; text: string }
  | { type: "stt_partial_live"; text: string }
  | { type: "stt_final"; text: string }
  | { type: "voice_state"; state: VoiceMode }
  | { type: "audio_level"; level: number }
  | {
      type: "message";
      client_send_id?: string;
      attachments?: AttachmentRef[];
      session?: string;
      role: string;
      speaker: string;
      content: string;
      /** Subtype hint -- e.g. "proactive" for unsolicited Aiko nudges. */
      kind?: "proactive" | "live_micro";
      /** K32: persisted SQLite ``messages.id`` for proactive bubbles
       * (which bypass the streamed ``turn_done`` path) so reactions
       * work on them immediately. */
      message_id?: number;
    }
  | {
      /** D2 Part B: attachments for the user bubble just created by the
       * preceding ``message`` event. Sent as a separate frame because
       * the generic message broadcast has no attachment channel; the
       * store patches them onto the most recent user message. */
      type: "user_attachments";
      attachments: AttachmentRef[];
    }
  | { type: "session_changed"; session: string }
  | { type: "history_cleared"; session: string; clear_id?: string }
  | { type: "walkthrough_changed"; session: string }
  | { type: "table_game_updated"; board: TableGameBoard }
  | { type: "status"; message: string; session?: string }
  | { type: "error"; message: string; session?: string; scope?: "request" }
  | { type: "memory_added"; memory: Memory }
  | { type: "memory_updated"; memory: Memory }
  | { type: "memory_deleted"; id: number }
  | {
      /** A cue was written by a worker, or just flipped to ``used``
       *  because Aiko actually said the thing. Both are an upsert. */
      type: "cue_pool_updated";
      cue: CueRow;
    }
  | { type: "belief_added"; belief: Belief }
  | { type: "belief_updated"; belief: Belief }
  | { type: "belief_deleted"; id: number }
  | { type: "agenda_updated"; item: AgendaItem }
  | { type: "world_updated"; patch: WorldPatch }
  | { type: "sleep_state_changed"; snapshot: SleepSnapshot }
  | {
      /** H11. Fresh weather snapshot from the WeatherWorker (or an
       * immediate post-reconfigure fetch). Drives the persona backdrop. */
      type: "weather_updated";
      snapshot: WeatherSnapshot;
    }
  | {
      /** H11. Weather settings changed (location / units / sync toggle). */
      type: "weather_settings_changed";
      weather: WeatherSettingsSnapshot;
    }
  | {
      /** K21. Fresh-eyes thread note upserted; sidebar refetches its
       * session list to pick up the new title. */
      type: "thread_note_updated";
      payload: {
        session_id: string;
        title: string;
        note: string;
        messages_at: number;
      };
    }
  | {
      /** Schema v7. ``patch.moment`` is the typed row dict for a create
       * or update; ``patch.deleted_moment_id`` is the numeric id on
       * delete. Exactly one of the two keys is populated. */
      type: "shared_moment_updated";
      patch: {
        moment?: SharedMoment;
        deleted_moment_id?: number;
      };
    }
  | {
      /** Schema v7. Server-side debounced — only fires when at least
       * one axis crossed a 0.05 step from the last broadcast. */
      type: "relationship_axes_updated";
      axes: RelationshipAxes;
    }
  | ({ type: "vitality_changed" } & VitalitySnapshot)
  | {
      type: "avatar_settings_changed";
      settings: AvatarSettingsKnobs;
      resolved_outfit?: ResolvedOutfit;
      circadian_period?: CircadianPeriod;
    }
  | {
      /** Pushed by ``PUT /api/settings/identity``. The frontend uses
       * this to dismiss the first-run modal (when ``needs_onboarding``
       * flips to false). */
      type: "identity_changed";
      user_display_name: string;
      needs_onboarding: boolean;
    }
  | { type: "avatar_overlay"; name: string; duration_ms: number }
  | {
      type: "avatar_motion";
      name: string;
      group: string;
      index: number;
      /** Optional priority lane (B2 listening micro-cues use ``"idle"``).
       * Backwards-compatible: payloads without this field are
       * treated as the default normal lane. */
      priority?: "idle" | "normal" | "force";
    }
  | {
      /** K31: one Aiko-to-user gesture fired this turn. Mirrors
       * the dict ``_emit_avatar_touch`` broadcasts. */
      type: "avatar_touch";
      /** Present on typed and voice replies, including a gesture with no tokens. */
      session?: string;
      kind: string;
      label: string;
      emoji: string;
      duration_ms: number;
      lean_amount: number;
      overlays: string[];
    }
  | {
      /** K32: per-bubble reaction-counter map after one
       * add/remove. ``reactions`` is the full canonical map for
       * the message (the WS broadcast is not a diff). */
      type: "message_reaction_updated";
      message_id: number;
      reactions: Record<string, number>;
    }
  | {
      /** Chunk 13: a new task row landed (visible_to_user=true).
       * The strip + tasks tab prepend the snapshot immediately. */
      type: "task_started";
      task: TaskSnapshot;
    }
  | {
      /** Chunk 13: handler emitted TaskProgress. ``task_id`` is the
       * row id; ``patch`` carries only the changed fields so the
       * frontend can merge cheaply on every percent tick. */
      type: "task_progress";
      task_id: number;
      patch: TaskProgressPatch;
    }
  | {
      /** Chunk 13: handler emitted TaskInputNeeded. The full
       * snapshot is carried so ``status`` and ``input_request``
       * land in the store in one pass. */
      type: "task_input_needed";
      task: TaskSnapshot;
    }
  | {
      /** Chunk 13: terminal transition — ``status`` on the snapshot
       * is one of ``done`` / ``failed`` / ``cancelled``. The strip
       * keeps the chip visible for a short grace window so the
       * user can see "done" before it slides out. */
      type: "task_completed" | "task_updated";
      task: TaskSnapshot;
    }
  | { type: "audio_amplitude"; level: number }
  | {
      type: "tool_event";
      event: "call" | "result";
      payload: {
        name: string;
        ok?: boolean;
        preview?: string;
        arguments?: Record<string, unknown>;
      };
    }
  | ({
      type: "mood_state";
      circadian_period?: CircadianPeriod;
      resolved_outfit?: ResolvedOutfit;
    } & MoodState)
  | { type: "backchannel"; hint: BackchannelHint; partial: string }
  | {
      /** Broadcast by ``PATCH /api/settings`` when the
       * ``logging.ui_log_enabled`` toggle (or one of the related
       * bounds) changes. Lets every connected tab flip its debug-log
       * bridge without a follow-up REST fetch. */
      type: "logging_settings_changed";
      logging: LoggingSettings;
    }
  | {
      /** Broadcast on a successful ``companion`` PATCH so every window —
       * notably the persona overlay reading the touch-banner flags —
       * reconciles live. */
      type: "companion_settings_changed";
      companion: CompanionSettings;
    }
  | { type: "pong" }
  /** C7: ask the desktop collector for a forced sample. JS must not
   * await an OS poll; the sample returns on ``user_activity``. */
  | { type: "activity_request"; request_id: string }
  | {
      type: "live_embodiment";
      plan: LiveEmbodimentPlan | null;
      attention_target?: string;
      world_activity?: string;
      world_posture?: string;
      sleep_status?: string;
    };

export interface ActivityEnvelope {
  v: number;
  at: string;
  source: string;
  tier: string;
  subject?: {
    app?: string | null;
    title?: string | null;
    surface_id?: string | null;
  };
  signal?: { kind?: string };
  payload?: Record<string, unknown>;
  request_id?: string;
}

export type WsClientCommand =
  | { type: "chat"; text: string; attachments?: AttachmentRef[]; client_send_id?: string; session?: string }
  | { type: "stop" }
  | { type: "switch_session"; session_id: string }
  | { type: "new_session" }
  | { type: "clear" }
  | { type: "voice_start" }
  | { type: "voice_stop" }
  | { type: "ping" }
  /** Single boolean carrying both browser tab visibility AND Tauri
   * window focus; the client AND-folds them so the backend doesn't
   * need to know which signal flipped. Gates the typed-mode
   * proactive-silence timer so a backgrounded UI never gets nudged. */
  | { type: "presence"; visible: boolean }
  | { type: "set_presence_away"; away: boolean }
  /** Per-device audio mute. When ``true`` the server drops this client
   * from the audio-owner election so another device keeps playing (or
   * everything goes silent if every device is muted). Unmuting marks
   * the device active so it takes over playback. Persisted per-device
   * in ``localStorage`` and re-sent on every (re)connect. */
  | { type: "audio_mute"; muted: boolean }
  /** Collector envelope (preferred) or the legacy app-name frame.
   * Desktop-only. Backend drops both when awareness is off. Never
   * resets the idle gate — coding-not-chatting must look idle. */
  | { type: "user_activity"; app?: string | null; envelope?: ActivityEnvelope }
  /** Typing edge for Live. Never includes draft text. */
  | { type: "composing"; active: boolean; surface: "chat" | "persona" }
  /** H7: this client finished playing the last TTS buffer. */
  | { type: "playback_drained" }
  | {
      type: "delivery_receipt";
      delivery_id: string;
      state: "played" | "interrupted" | "text_presented";
    };
