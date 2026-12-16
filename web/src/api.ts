import { notifyPairingRequired, pairedFetch } from "./desktop/pairing";
// Thin REST wrapper over the FastAPI endpoints.

import type { IdleLifeHistory, IdleLifeSummary } from "./features/settings/world/idleLifeTypes";
import { addBreadcrumb } from "./crashBreadcrumbs";
import type { PluginRow, PluginsSnapshot, PluginUpdate } from "./features/settings/plugins/types";
import { backendBase } from "./desktop/runtime";
import type { ArchiveQuery, ArchiveResponse } from "./features/settings/archive/types";
import type { ProviderUsage } from "./features/settings/providerUsage";
import type {
  AccessoryCatalogue,
  AgendaItem,
  AgendaResponse,
  AssistantSettings,
  AttachmentRef,
  AvatarProfile,
  AvatarResponse,
  AvatarSettingsKnobs,
  Belief,
  BeliefsResponse,
  ChatMessage,
  CuePoolResponse,
  Identity,
  LlmProvider,
  LlmProviderPreset,
  LlmProviderTestResult,
  LlmRoute,
  ModelDataRoute,
  LlmTestConnectionResult,
  Memory,
  MemoriesResponse,
  TaskChildrenResponse,
  TaskEventsResponse,
  TaskInputsResponse,
  TasksListResponse,
  TaskSnapshot,
  TaskStatus,
  MemoryConflictsResponse,
  MemoryCounts,
  MemoryCreatePayload,
  MemoryCreateResponse,
  MemoryOrder,
  LeadFollowSnapshot,
  MemoryUpdatePatch,
  MetricsResponse,
  LastSystemPromptResponse,
  PersonaRegressionSnapshot,
  RagDocument,
  CalendarAppointment,
  JournalGoal,
  Reminder,
  ReminderHistoryEntry,
  ReminderQuietHours,
  WaitingReminder,
  RequiredModels,
  SessionRow,
  SharedMoment,
  SharedMomentsResponse,
  TogetherSummary,
  TableGameBoard,
  TableGameAction,
  TopicGraphSnapshot,
  ConceptDriftState,
  ConceptLearningFeed,
  EvolutionDiaryFeed,
  HypothesisShelf,
  HypothesisVerdictResult,
  SelfHistoryArc,
  ConceptProvenance,
  ConceptQualityReport,
  ConceptsSnapshot,
  ConceptTimeline,
  UploadDocumentResponse,
  WorldItem,
  HomeHouseholdSnapshot,
  KeepsakeNote,
  KeepsakeNotesPage,
  WorldItemPayload,
  WorldLocation,
  WorldLocationPayload,
  WorldScene,
  WorldScenePayload,
  WorldSnapshot,
  WorldStatePatch,
} from "./types";

/** Build a fully-qualified URL for a backend ``/api`` (or other root-relative)
 * path. In a normal browser context this just prefixes the same origin; in
 * a Tauri webview this routes through the absolute backend URL configured
 * in ``desktop/runtime.ts``. */
function backendUrl(path: string): string {
  const base = backendBase().http;
  if (!base) return path;
  return path.startsWith("/") ? `${base}${path}` : `${base}/${path}`;
}

interface SessionListResponse {
  active: string;
  sessions: SessionRow[];
}

interface RawMessage {
  client_send_id?: string;
  id?: number;
  role: ChatMessage["role"];
  content: string;
  created_at: string;
  /** K32: persisted user-reaction counts, restored on history reload. */
  reactions?: Record<string, number> | null;
  /** K31: persisted touch-gesture kinds Aiko emitted on this message. */
  gestures?: string[] | null;
  /** D2 Part B: persisted in-chat attachments restored on reload. */
  attachments?: AttachmentRef[] | null;
  /** Live micro-utterance rows stamp ``dialogue_act=live_micro``. */
  dialogue_act?: string | null;
}

/** Map raw server message rows into store ``ChatMessage`` objects.
 * Shared by the initial history load (``SessionSidebar``) and the
 * "load older" pagination (``ChatView``) so both restore reactions /
 * gestures / attachments identically. The client ``id`` is keyed on the
 * backend row id when present (stable + collision-free across pages, so
 * prepended older pages never clash with already-loaded rows); rows
 * without an id (shouldn't happen for persisted history) fall back to a
 * timestamp+index key. */
export function mapRawMessages(rows: RawMessage[]): ChatMessage[] {
  return rows.map((row, idx) => ({
    id: row.id != null ? `hist_${row.id}` : `hist_${row.created_at}_${idx}`,
    backendId: typeof row.id === "number" ? row.id : undefined,
    ...(row.client_send_id ? { clientSendId: row.client_send_id } : {}),
    role:
      row.role === "user" || (row.role === "assistant" && row.dialogue_act !== "reminder")
        ? row.role
        : "system",
    content: row.content,
    ...(row.reactions ? { reactions: row.reactions } : {}),
    ...(row.gestures && row.gestures.length > 0
      ? { gestures: row.gestures }
      : {}),
    ...(row.attachments && row.attachments.length > 0
      ? { attachments: row.attachments }
      : {}),
    ...(row.dialogue_act === "live_micro" ? { kind: "live_micro" as const } : {}),
    createdAt: row.created_at,
  }));
}

/** Path portion of whatever ``jsonFetch`` was handed, for breadcrumbs.
 * Query strings are dropped: they can carry message text and we don't
 * want that sitting in a crash payload. */
function breadcrumbPath(input: RequestInfo): string {
  try {
    const raw = typeof input === "string" ? input : (input as Request).url;
    return String(raw).split("?")[0] ?? "";
  } catch {
    return "";
  }
}

async function jsonFetch<T>(input: RequestInfo, init?: RequestInit): Promise<T> {
  const url =
    typeof input === "string" && input.startsWith("/")
      ? backendUrl(input)
      : input;
  const method = init?.method ?? "GET";
  let response: Response;
  try {
    response = await pairedFetch(url, init);
  } catch (err) {
    // Backend down, offline, CORS. The UI mostly renders these as an
    // empty panel, so without a breadcrumb the eventual crash looks
    // like a data bug rather than a connectivity one.
    addBreadcrumb("api", `${method} ${breadcrumbPath(input)} failed`, err);
    throw err;
  }
  if (!response.ok) {
    if (response.status === 401 && response.headers.get("WWW-Authenticate")?.includes("Aiko")) {
      notifyPairingRequired();
    }
    let body = "";
    try {
      body = await response.text();
    } catch {
      // ignore
    }
    addBreadcrumb(
      "api",
      `${method} ${breadcrumbPath(input)} → ${response.status}`,
      body,
    );
    throw new Error(
      `${response.status} ${response.statusText}${body ? ` - ${body}` : ""}`,
    );
  }
  return (await response.json()) as T;
}

export type WalkthroughCard = {
  opening_id: number; version: number; step: number; total: number; line: string;
};
export type WalkthroughAction = "back" | "again" | "next" | "end";

export const api = {
  saveSearchKey: (key: string) => jsonFetch<NonNullable<AssistantSettings["search"]>>(
    "/api/settings/search-credentials", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: key }),
    }),
  readiness: () => jsonFetch<{
    ready: boolean; reasons: string[]; missing_chat_model: string; warmup: string; build_id?: string;
  }>("/api/ready"),
  walkthrough: (session: string) =>
    jsonFetch<WalkthroughCard | null>(`/api/sessions/${encodeURIComponent(session)}/walkthrough`),
  navigateWalkthrough: (session: string, card: WalkthroughCard, action: WalkthroughAction) =>
    jsonFetch<WalkthroughCard | null>(`/api/sessions/${encodeURIComponent(session)}/walkthrough`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ opening_id: card.opening_id, version: card.version, action }),
    }),
  pronunciations: () => jsonFetch<Record<string, string>>("/api/voice/pronunciations"),
  savePronunciation: (name: string, spoken: string) =>
    jsonFetch<Record<string, string>>("/api/voice/pronunciations", { method: "PUT",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, spoken }) }),
  removePronunciation: (name: string) => jsonFetch<Record<string, string>>(
    `/api/voice/pronunciations?name=${encodeURIComponent(name)}`, { method: "DELETE" }),
  previewPronunciation: async (name: string, spoken: string, sentence: string, signal: AbortSignal) => {
    const response = await pairedFetch(backendUrl("/api/voice/pronunciations/preview"), { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, spoken, sentence }), signal });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === "string" ? error.detail : "Could not preview this spelling.");
    }
    return response.blob();
  },
  sessionCapabilities: () => jsonFetch<{
    families: string[];
    search_provider: string | null;
    chat: { host: string | null; local: boolean | null };
    plugins_known: boolean;
    browser_connected: boolean;
    folders: Array<{ name: string; path: string; mode: string; scope?: string[] }>;
  }>("/api/session-capabilities"),
  getPlugins: () => jsonFetch<PluginsSnapshot>("/api/plugins"),
  setPluginsEnabled: (enabled: boolean) => jsonFetch<PluginsSnapshot>("/api/plugins", {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }),
  }),
  updatePlugin: (id: string, patch: PluginUpdate) => jsonFetch<PluginRow>(`/api/plugins/${encodeURIComponent(id)}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch),
  }),
  retryPlugin: (id: string, revision: string) => jsonFetch<PluginRow>(`/api/plugins/${encodeURIComponent(id)}/retry`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ revision }),
  }),
  getCalendar: (startsAfter: string, startsBefore: string, page: number) => {
    const params = new URLSearchParams({
      starts_after: startsAfter, starts_before: startsBefore, page: String(page),
    });
    return jsonFetch<{ events: CalendarAppointment[]; has_more: boolean }>(`/api/calendar?${params}`);
  },
  createAppointment: (fields: Omit<CalendarAppointment, "id">) =>
    jsonFetch<{ event: CalendarAppointment }>("/api/calendar", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fields),
    }),
  cancelAppointment: (id: string) =>
    jsonFetch<{ event: CalendarAppointment }>(`/api/calendar/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getReminders: () => jsonFetch<{
    reminders: Reminder[]; history?: ReminderHistoryEntry[];
    quiet_hours?: ReminderQuietHours; waiting?: WaitingReminder[];
  }>(
    "/api/reminders?include_history=true",
  ),
  saveReminderQuietHours: (hours: ReminderQuietHours) =>
    jsonFetch<ReminderQuietHours>("/api/reminders/quiet-hours", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(hours),
    }),
  acknowledgeReminder: (id: number) =>
    jsonFetch<{ acknowledged: boolean }>(`/api/reminders/${id}/acknowledge`, { method: "POST" }),
  setReminder: (text: string, due_at: string) =>
    jsonFetch<{ reminder: Reminder }>("/api/reminders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, due_at }),
    }),
  cancelReminder: (id: number) =>
    jsonFetch<{ reminder: Reminder }>(`/api/reminders/${id}`, { method: "DELETE" }),
  listSessions: () => jsonFetch<SessionListResponse>("/api/sessions"),
  getArchive: (query: ArchiveQuery) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(query)) {
      if (value != null && value !== "") params.set(key, String(value));
    }
    return jsonFetch<ArchiveResponse>(`/api/archive?${params}`);
  },
  requestArchiveSummary: (day: string, timezone: string, cancel = false) =>
    jsonFetch<{ status: string }>("/api/archive/summary", {
      method: cancel ? "DELETE" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ day, timezone }),
    }),
  newSession: () =>
    jsonFetch<{ session_id: string; session_key: string }>(
      "/api/sessions/new",
      { method: "POST" },
    ),
  switchSession: (session_id: string) =>
    jsonFetch<{ session_key: string }>("/api/sessions/switch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id }),
    }),
  exportTranscript: (session: string) =>
    jsonFetch<{ role: string; content: string; created_at: string }[]>(
      `/api/sessions/${encodeURIComponent(session)}/export`),
  deleteSession: (session_id: string, memories = false, diary = false, activeOnly = false) =>
    jsonFetch<{ deleted: string; clear_id: string }>(
      `/api/sessions/${encodeURIComponent(session_id)}?memories=${memories}&diary=${diary}&active_only=${activeOnly}`,
      { method: "DELETE" },
    ),
  clearActive: (session: string) =>
    jsonFetch<{ cleared: string; clear_id: string }>(
      `/api/sessions/clear?expected_session=${encodeURIComponent(session)}`, { method: "POST" },
    ),
  getMessages: (session_id: string, limit = 200, beforeId?: number, afterId?: number) => {
    const params = new URLSearchParams({ limit: String(limit) });
    // Keyset "load older" pagination: ask for rows immediately older than
    // ``beforeId`` (the oldest message currently in the transcript).
    if (beforeId != null) params.set("before_id", String(beforeId));
    if (afterId != null) params.set("after_id", String(afterId));
    return jsonFetch<RawMessage[]>(
      `/api/sessions/${encodeURIComponent(session_id)}/messages?${params.toString()}`,
    );
  },
  clearDiagnosticFiles: () => jsonFetch<{ cleared: number }>("/api/logs/diagnostic-files", { method: "DELETE" }),
  getSettings: () => jsonFetch<AssistantSettings>("/api/settings"),
  patchSettings: (patch: Partial<AssistantSettings> | Record<string, unknown>) =>
    jsonFetch<AssistantSettings>("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  listModels: (refresh = false, provider?: string) => {
    const params = new URLSearchParams();
    if (refresh) params.set("refresh", "true");
    if (provider) params.set("provider", provider);
    const qs = params.toString();
    return jsonFetch<string[]>(`/api/models${qs ? `?${qs}` : ""}`);
  },
  listVoices: () => jsonFetch<string[]>("/api/voices"),
  /** Which locally-hosted models the current routes need, and whether
   *  each one is actually downloaded. Backs the first-run model step. */
  getRequiredModels: () => jsonFetch<RequiredModels>("/api/models/required"),
  /** Start downloading a model onto an Ollama provider. Returns as
   *  soon as the download starts (202); watch ``model_pull_progress``
   *  events for progress and the terminal done/error frame. */
  pullModel: (payload: { model: string; provider_id?: string }) =>
    jsonFetch<{ status: string; model: string }>("/api/models/pull", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  // ── LLM provider catalogue + routes ──────────────────────────────
  /** Curated provider preset catalogue. Read-only; renders the
   *  picker cards when adding a provider. */
  getLlmPresets: () =>
    jsonFetch<{ presets: LlmProviderPreset[] }>("/api/llm/presets"),
  /** Dry-run: ping the candidate provider with a one-token chat call.
   *  Never persists the supplied creds; returns 200 with success=false
   *  on auth/model failure so the UI can show the provider's error. */
  testLlmConnection: (payload: {
    provider: "ollama" | "openai_compatible";
    base_url: string;
    api_key: string;
    model: string;
    reasoning_effort?: string;
    api_style?: "auto" | "responses" | "chat_completions";
    extra_headers?: Record<string, string>;
  }) =>
    jsonFetch<LlmTestConnectionResult>("/api/llm/test-connection", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  /** List the saved provider catalogue with credentials masked. */
  listLlmProviders: () =>
    jsonFetch<{ providers: LlmProvider[] }>("/api/llm/providers"),
  getProviderUsage: (providerId: string, days: number) =>
    jsonFetch<ProviderUsage>(`/api/llm/providers/${encodeURIComponent(providerId)}/usage?days=${days}`),
  /** Create a new provider entry. ``template_id`` (optional) seeds
   *  from a row of ``_PROVIDER_PRESETS``; ``draft`` overrides any
   *  field. 409 when the id is taken. */
  addLlmProvider: (payload: {
    template_id?: string;
    draft: Partial<LlmProvider> & { id?: string; api_key?: string };
  }) =>
    jsonFetch<LlmProvider>("/api/llm/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  /** Edit non-credential fields on a saved provider. The api_key is
   *  stripped server-side as a safety net — use ``updateLlmProviderCredentials``
   *  for that path. */
  updateLlmProvider: (
    providerId: string,
    patch: Partial<Omit<LlmProvider, "id" | "has_api_key">>,
  ) =>
    jsonFetch<LlmProvider>(
      `/api/llm/providers/${encodeURIComponent(providerId)}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      },
    ),
  /** Replace the api_key / api_key_env on a saved provider. Validated:
   *  api_key must be whitespace-free. */
  updateLlmProviderCredentials: (
    providerId: string,
    payload: { api_key?: string; api_key_env?: string },
  ) =>
    jsonFetch<LlmProvider>(
      `/api/llm/providers/${encodeURIComponent(providerId)}/credentials`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    ),
  /** Delete a saved provider. 409 when still referenced by a route. */
  deleteLlmProvider: (providerId: string) =>
    jsonFetch<{ ok: boolean; deleted: string }>(
      `/api/llm/providers/${encodeURIComponent(providerId)}`,
      { method: "DELETE" },
    ),
  /** Run a one-token probe against a saved provider. ``model`` and
   *  ``context_window`` are optional overrides for testing a typed
   *  combobox value before saving. */
  testLlmProvider: (
    providerId: string,
    overrides?: { model?: string; context_window?: number | null },
  ) =>
    jsonFetch<LlmProviderTestResult>(
      `/api/llm/providers/${encodeURIComponent(providerId)}/test`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(overrides ?? {}),
      },
    ),
  /** Snapshot of asynchronous LM Studio state checks and model loads. */
  getLlmLifecycle: () =>
    jsonFetch<import("./types").LmStudioLifecycleStatus>(
      "/api/llm/lifecycle",
    ),
  /** Explicitly re-check and prewarm one LM Studio provider. */
  prewarmLlmProvider: (providerId: string) =>
    jsonFetch<import("./types").LmStudioLifecycleStatus>(
      `/api/llm/providers/${encodeURIComponent(providerId)}/prewarm`,
      { method: "POST" },
    ),
  /** List role -> provider assignments. */
  listLlmRoutes: () =>
    jsonFetch<{ routes: Record<string, LlmRoute> }>("/api/llm/routes"),
  modelDataRoutes: () => jsonFetch<{
    routes: ModelDataRoute[]; destinations: Record<string, { origin: string; local: boolean }>;
  }>("/api/llm/data-routes"),
  setModelDataRoute: (role: string, patch: {
    provider_id: string; origin: string; model: string; confirmed: boolean;
  }) => jsonFetch<{ routes: ModelDataRoute[] }>(`/api/llm/data-routes/${role}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch),
  }),
  /** Set ``llm.routes[role]`` from a partial draft. Roles with live
   *  clients behind them are rebuilt immediately, then
   *  ``llm_settings_changed`` is broadcast. */
  updateLlmRoute: (role: string, patch: Partial<LlmRoute>) =>
    jsonFetch<LlmRoute>(
      `/api/llm/routes/${encodeURIComponent(role)}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      },
    ),
  listMemories: (
    options: {
      limit?: number;
      offset?: number;
      order?: MemoryOrder;
      kind?: string | null;
      /** Schema v8 tier filter (scratchpad / long_term / archive). */
      tier?: string | null;
      /**
       * Text search over memory content. Every whitespace-separated term
       * must match, case-insensitively, in any order; `*` and `?` are
       * wildcards. Filters server-side and is reflected in `total`.
       */
      q?: string | null;
    } = {},
  ) => {
    const limit = options.limit ?? 50;
    const offset = options.offset ?? 0;
    const order = options.order ?? "recent";
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
      order,
    });
    if (options.kind) params.set("kind", options.kind);
    if (options.tier) params.set("tier", options.tier);
    if (options.q) params.set("q", options.q);
    return jsonFetch<MemoriesResponse>(`/api/memories?${params.toString()}`);
  },
  /** Schema v8: per-tier memory totals for the Memory tab header. */
  getMemoryCounts: () =>
    jsonFetch<MemoryCounts>("/api/memories/counts"),
  /** H9: Aiko's diary — paginated, newest-first journal-flavoured memories. */
  getDiary: (
    options: { limit?: number; offset?: number; kind?: string | null; q?: string; day?: string } = {},
  ) => {
    const params = new URLSearchParams({
      limit: String(options.limit ?? 50),
      offset: String(options.offset ?? 0),
    });
    if (options.kind) params.set("kind", options.kind);
    if (options.q?.trim()) params.set("q", options.q.trim());
    if (options.day) {
      const start = new Date(options.day + "T00:00:00");
      const end = new Date(start);
      end.setDate(end.getDate() + 1);
      params.set("start_at", start.toISOString());
      params.set("end_at", end.toISOString());
    }
    return jsonFetch<{
      entries: Memory[];
      count: number;
      total: number;
      enabled: boolean;
    }>(`/api/diary?${params.toString()}`);
  },
  deleteMemory: (id: number) =>
    jsonFetch<{ deleted: number }>(`/api/memories/${id}`, {
      method: "DELETE",
    }),
  updateMemory: (id: number, patch: MemoryUpdatePatch) =>
    jsonFetch<{ memory: Memory }>(`/api/memories/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  createMemory: (payload: MemoryCreatePayload) =>
    jsonFetch<MemoryCreateResponse>("/api/memories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  pinMemory: (id: number, pinned: boolean) =>
    jsonFetch<{ memory: Memory }>(`/api/memories/${id}/pin`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pinned }),
    }),
  deleteChatMessage: (sessionKey: string, messageId: number) =>
    jsonFetch<{ session: string; message_ids: number[] }>(
      `/api/sessions/${encodeURIComponent(sessionKey)}/messages/${messageId}`,
      { method: "DELETE" },
    ),
  retryChatMessage: (sessionKey: string, messageId: number, content?: string) =>
    jsonFetch<{ session: string; message_id: number }>(
      `/api/sessions/${encodeURIComponent(sessionKey)}/messages/${messageId}/retry`,
      { method: "POST", ...(content === undefined ? {} : {
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }),
      }) },
    ),
  // ── Knowledge gaps (F2) ──────────────────────────────────────────
  showSources: (change?: { action: "pin" | "remove" | "clear" | "lines" | "forget_lines"
      | "enable_auto" | "disable_auto";
    bookmark?: number; show?: number; season?: number; data?: string }) =>
    jsonFetch<{
      current: { title: string; season: number | null; episode: number; position: string;
        bookmark: number; minutes: number | null; excerpt: boolean; suggested: number | null } | null;
      network: boolean; automatic: boolean;
      pins: { title: string; show: number; season: number; automatic?: boolean }[];
    }>("/api/knowledge/shows", change ? { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(change) } : undefined),
  listPublicKnowledge: (query: string, offset: number) =>
    jsonFetch<{ items: {
      id: number; claim: string; question: string; sources: string[]; status: string;
      evidence: string; retrieved: string; as_of: string; passage: string; scope: string;
      region: string; version: string;
    }[]; total: number }>(`/api/knowledge?q=${encodeURIComponent(query)}&offset=${offset}`),
  listKnowledgeGaps: (includeResolved: boolean = false) =>
    jsonFetch<{ gaps: Memory[]; total: number }>(
      `/api/knowledge-gaps?include_resolved=${includeResolved ? "true" : "false"}`,
    ),
  deleteKnowledgeGap: (id: number) =>
    jsonFetch<{ deleted: number }>(`/api/knowledge-gaps/${id}`, {
      method: "DELETE",
    }),
  resolveKnowledgeGap: (id: number, answer?: string) =>
    jsonFetch<{ gap: Memory }>(`/api/knowledge-gaps/${id}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(answer !== undefined ? { answer } : {}),
    }),
  // ── Cue pool ─────────────────────────────────────────────────────
  /**
   * One page of the cue pool plus the per-type scoreboard.
   *
   * Terminal rows are never deleted, so ``state`` is the interesting
   * filter here: ``used`` is what Aiko actually spent, ``expired`` is
   * what she was offered and never took.
   */
  listCuePool: (
    options: {
      limit?: number;
      offset?: number;
      cueType?: string | null;
      state?: string | null;
    } = {},
  ) => {
    const params = new URLSearchParams({
      limit: String(options.limit ?? 50),
      offset: String(options.offset ?? 0),
    });
    if (options.cueType) params.set("cue_type", options.cueType);
    if (options.state) params.set("state", options.state);
    return jsonFetch<CuePoolResponse>(`/api/cue-pool?${params.toString()}`);
  },
  // ── Curiosity seeds (K9) ─────────────────────────────────────────
  /**
   * Trigger one CuriositySeedWorker.run() on the server. Used by the
   * Memory tab "Regenerate now" button so a tester can confirm the
   * worker's output without waiting for the next idle tick. The
   * returned ``result`` object contains the worker's run summary
   * (``wrote``, ``checked``, etc.).
   */
  runCuriositySeedWorker: () =>
    jsonFetch<{ result: Record<string, unknown> }>(
      "/api/curiosity-seeds/run",
      { method: "POST" },
    ),
  listGoals: () => jsonFetch<{ goals: JournalGoal[] }>("/api/goals"),
  changeGoal: (id: number, revision: string, change: { summary: string } | { archived: boolean }) =>
    jsonFetch<{ id: number }>(`/api/goals/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ revision, ...change }),
    }),
  runGoalWorker: () =>
    jsonFetch<{ result: Record<string, unknown> }>(
      "/api/goals/run",
      { method: "POST" },
    ),
  // ── Memory conflicts (F5) ────────────────────────────────────────
  listMemoryConflicts: (
    options: {
      limit?: number;
      offset?: number;
      status?: string;
      includeRecent?: boolean;
    } = {},
  ) => {
    const limit = options.limit ?? 50;
    const offset = options.offset ?? 0;
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
      include_recent: options.includeRecent === false ? "false" : "true",
    });
    if (options.status) params.set("status", options.status);
    return jsonFetch<MemoryConflictsResponse>(
      `/api/memory-conflicts?${params.toString()}`,
    );
  },
  resolveMemoryConflict: (
    pairId: number,
    payload: { winner_id: number; action?: "demote" | "delete" },
  ) =>
    jsonFetch<{
      pair_id: number;
      winner_id: number;
      loser_id: number;
      action: string;
      status?: string;
      deleted?: boolean;
    }>(`/api/memory-conflicts/${pairId}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  dismissMemoryConflict: (pairId: number) =>
    jsonFetch<{ dismissed: number }>(
      `/api/memory-conflicts/${pairId}/dismiss`,
      { method: "POST" },
    ),
  // ── Topic-graph browser (K9) + cluster management (F10l) ─────────
  getTopicGraph: () => jsonFetch<TopicGraphSnapshot>("/api/topic-graph"),
  renameTopicCluster: (clusterId: number, label: string) =>
    jsonFetch<{ cluster_id: number; summary: string }>(
      `/api/topic-graph/clusters/${clusterId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label }),
      },
    ),
  pinTopicCluster: (clusterId: number, pinned: boolean) =>
    jsonFetch<{ cluster_id: number; pinned: boolean; affected: number }>(
      `/api/topic-graph/clusters/${clusterId}/pin`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pinned }),
      },
    ),
  forgetTopicCluster: (clusterId: number) =>
    jsonFetch<{ cluster_id: number; archived: number; skipped_pinned: number }>(
      `/api/topic-graph/clusters/${clusterId}/forget`,
      { method: "POST" },
    ),
  // ── Higher-order concepts (L1/L2 debug) ──────────────────────────
  getConcepts: (params?: {
    limit?: number;
    offset?: number;
    status?: string;
    subject?: string;
    kind?: string;
    /**
     * Text search over label + rationale. Same matching rules as
     * `listMemories`' `q`: all terms required, any order, `*` / `?`
     * wildcards. Filters server-side so paging walks the matches.
     */
    q?: string;
  }) => {
    const search = new URLSearchParams();
    if (params?.limit != null) search.set("limit", String(params.limit));
    if (params?.offset != null) search.set("offset", String(params.offset));
    if (params?.status) search.set("status", params.status);
    if (params?.subject) search.set("subject", params.subject);
    if (params?.kind) search.set("kind", params.kind);
    if (params?.q) search.set("q", params.q);
    const qs = search.toString();
    return jsonFetch<ConceptsSnapshot>(`/api/concepts${qs ? `?${qs}` : ""}`);
  },
  getConceptQuality: () =>
    jsonFetch<ConceptQualityReport>("/api/concepts/quality"),
  runConceptSynthesis: () =>
    jsonFetch<{ result: Record<string, unknown> }>("/api/concepts/run", {
      method: "POST",
    }),
  deleteConcept: (conceptId: number) =>
    jsonFetch<{ deleted: number }>(`/api/concepts/${conceptId}`, {
      method: "DELETE",
    }),
  getConceptTimeline: (params?: {
    limit?: number;
    subject?: string;
    beforeId?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.limit != null) q.set("limit", String(params.limit));
    if (params?.subject) q.set("subject", params.subject);
    if (params?.beforeId != null) q.set("before_id", String(params.beforeId));
    const qs = q.toString();
    return jsonFetch<ConceptTimeline>(
      `/api/concepts/timeline${qs ? `?${qs}` : ""}`,
    );
  },
  // ── L17: concept evolution (history of thought) ──────────────────
  getConceptLearning: (params?: {
    limit?: number;
    subject?: string;
    shape?: string;
    conceptId?: number;
    minSalience?: number;
    beforeId?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.limit != null) q.set("limit", String(params.limit));
    if (params?.subject) q.set("subject", params.subject);
    if (params?.shape) q.set("shape", params.shape);
    if (params?.conceptId != null)
      q.set("concept_id", String(params.conceptId));
    if (params?.minSalience != null)
      q.set("min_salience", String(params.minSalience));
    if (params?.beforeId != null) q.set("before_id", String(params.beforeId));
    const qs = q.toString();
    return jsonFetch<ConceptLearningFeed>(
      `/api/concepts/learning${qs ? `?${qs}` : ""}`,
    );
  },
  getConceptProvenance: (conceptId: number) =>
    jsonFetch<ConceptProvenance>(`/api/concepts/${conceptId}/provenance`),
  getConceptDriftState: () =>
    jsonFetch<ConceptDriftState>("/api/concepts/drift"),
  runConceptDrift: () =>
    jsonFetch<{ enabled: boolean; stats?: Record<string, unknown> }>(
      "/api/concepts/drift/run",
      { method: "POST" },
    ),
  // ── L19: self-history (what she would say about her past) ────────
  getSelfHistory: (params?: { subject?: string; eras?: number }) => {
    const q = new URLSearchParams();
    if (params?.subject) q.set("subject", params.subject);
    if (params?.eras != null) q.set("eras", String(params.eras));
    const qs = q.toString();
    return jsonFetch<SelfHistoryArc>(
      `/api/concepts/self-history${qs ? `?${qs}` : ""}`,
    );
  },
  // ── L17f: the evolution diary ────────────────────────────────────
  getEvolutionDiary: (params?: { limit?: number; beforeId?: number }) => {
    const q = new URLSearchParams();
    if (params?.limit != null) q.set("limit", String(params.limit));
    if (params?.beforeId != null) q.set("before_id", String(params.beforeId));
    const qs = q.toString();
    return jsonFetch<EvolutionDiaryFeed>(
      `/api/concepts/evolution-diary${qs ? `?${qs}` : ""}`,
    );
  },
  runEvolutionDiary: () =>
    jsonFetch<{ enabled: boolean; stats?: Record<string, unknown> }>(
      "/api/concepts/evolution-diary/run",
      { method: "POST" },
    ),
  // ── L30: hypotheses (what she is unsure about) ───────────────────
  // The debug shelf, not ``/api/concepts/hypotheses``: that read is
  // Aiko-facing and hides the closed and linked rows, which are exactly
  // the ones that explain why nothing is happening.
  getHypothesisShelf: (params?: { subject?: string; status?: string }) => {
    const q = new URLSearchParams();
    if (params?.subject) q.set("subject", params.subject);
    if (params?.status) q.set("status", params.status);
    const qs = q.toString();
    return jsonFetch<HypothesisShelf>(
      `/api/concepts/hypothesis-shelf${qs ? `?${qs}` : ""}`,
    );
  },
  runHypothesisProposer: () =>
    jsonFetch<{ result: Record<string, unknown> }>(
      "/api/concepts/hypotheses/run",
      { method: "POST" },
    ),
  runHypothesisAsk: () =>
    jsonFetch<{ result: Record<string, unknown> }>(
      "/api/concepts/hypotheses/ask",
      { method: "POST" },
    ),
  /** Record a manual verdict. Confirmations require answer text. */
  forceHypothesisVerdict: (
    hypothesisId: number,
    verdict: string,
    text: string,
  ) =>
    jsonFetch<HypothesisVerdictResult>(
      `/api/concepts/hypotheses/${hypothesisId}/verdict`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ verdict, text }),
      },
    ),
  deleteHypothesis: (hypothesisId: number) =>
    jsonFetch<{ deleted: number }>(
      `/api/concepts/hypotheses/${hypothesisId}`,
      { method: "DELETE" },
    ),
  // ── Persona regression (K10) ─────────────────────────────────────
  getPersonaDrift: () =>
    jsonFetch<PersonaRegressionSnapshot>("/api/persona-drift"),
  runPersonaDrift: () =>
    jsonFetch<PersonaRegressionSnapshot>("/api/persona-drift/run", {
      method: "POST",
    }),
  // ── Lead/follow metrics (K90) ────────────────────────────────────
  getLeadFollow: () => jsonFetch<LeadFollowSnapshot>("/api/lead-follow"),
  // ── Theory-of-mind beliefs (K2) ──────────────────────────────────
  listBeliefs: (
    options: {
      limit?: number;
      include_legacy?: boolean;
      offset?: number;
      kind?: "mood" | "opinion";
      status?: "active" | "confirmed" | "contradicted" | "stale";
    } = {},
  ) => {
    const limit = options.limit ?? 50;
    const offset = options.offset ?? 0;
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (options.include_legacy !== undefined) params.set("include_legacy", String(options.include_legacy));
    if (options.kind) params.set("kind", options.kind);
    if (options.status) params.set("status", options.status);
    return jsonFetch<BeliefsResponse>(`/api/beliefs?${params.toString()}`);
  },
  createBelief: (payload: {
    kind: "mood" | "opinion";
    topic: string;
    predicted_state: string;
    confidence?: number;
  }) =>
    jsonFetch<{ belief: Belief }>(`/api/beliefs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateBelief: (
    id: number,
    payload: {
      predicted_state?: string;
      confidence?: number;
      situation?: string;
      uncertainty?: string;
      status?: "active" | "confirmed" | "contradicted" | "stale";
    },
  ) =>
    jsonFetch<{ belief: Belief }>(`/api/beliefs/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteBelief: (id: number) =>
    jsonFetch<{ deleted: number }>(`/api/beliefs/${id}`, {
      method: "DELETE",
    }),
  // ── Agenda (Phase 4a, I3) ────────────────────────────────────────
  listAgenda: (options: { status?: string; limit?: number } = {}) => {
    const params = new URLSearchParams({
      limit: String(options.limit ?? 50),
    });
    if (options.status) params.set("status", options.status);
    return jsonFetch<AgendaResponse>(`/api/agenda?${params.toString()}`);
  },
  createAgenda: (payload: {
    goal: string;
    importance?: number;
    due_at?: string | null;
  }) =>
    jsonFetch<{ item: AgendaItem }>(`/api/agenda`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateAgenda: (
    id: number,
    payload: {
      status?: "open" | "done" | "dropped" | "snoozed";
      importance?: number;
      goal?: string;
      due_at?: string | null;
    },
  ) =>
    jsonFetch<{ item: AgendaItem }>(`/api/agenda/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  // ── Fact-checker status (F1) ─────────────────────────────────────
  factCheckerStatus: () =>
    jsonFetch<{
      enabled: boolean;
      pending: number;
      queue_total: number;
      last_verified_at: string | null;
      hour_used: number;
      hour_cap: number;
      day_used: number;
      day_cap: number;
    }>("/api/fact-checker/status"),
  getAvatar: () => jsonFetch<AvatarResponse>("/api/avatar"),
  patchAvatarSettings: async (
    patch: Partial<AvatarSettingsKnobs>,
  ): Promise<AvatarProfile> => {
    const result = await jsonFetch<AvatarResponse>("/api/avatar", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    return result.avatar;
  },
  // Phase 4 (expression overhaul): accessory catalogue + PATCH.
  // ``getAvatarAccessories`` returns one row per known accessory
  // with the current value, the rig's availability flag, and the
  // outfit gate. ``patchAvatarAccessories`` accepts a partial merge
  // (any subset of keys) and the backend persists + broadcasts.
  getAvatarAccessories: () =>
    jsonFetch<AccessoryCatalogue>("/api/avatar/accessories"),
  patchAvatarAccessories: async (
    patch: Record<string, string | boolean>,
  ): Promise<AccessoryCatalogue> => {
    return jsonFetch<AccessoryCatalogue>("/api/avatar/accessories", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
  },
  listDocuments: () =>
    jsonFetch<{ documents: RagDocument[] }>("/api/documents"),
  previewDocument: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return jsonFetch<{
      title: string; first_chunk: string; extracted_chunks: number;
      unreadable_pages: number; documents: RagDocument[];
    }>("/api/documents/preview", { method: "POST", body: form });
  },
  uploadDocument: async (
    file: File, replaceId?: string, keepBoth = true,
  ): Promise<UploadDocumentResponse> => {
    const form = new FormData();
    form.append("file", file);
    const query = new URLSearchParams({ keep_both: String(keepBoth) });
    if (replaceId) query.set("replace_id", replaceId);
    return jsonFetch<UploadDocumentResponse>(`/api/documents/upload?${query}`, {
      method: "POST",
      body: form,
    });
  },
  deleteDocument: (document_id: string) =>
    jsonFetch<{ deleted: string; documents: RagDocument[] }>(
      `/api/documents/${encodeURIComponent(document_id)}`,
      { method: "DELETE" },
    ),
  // ── In-chat attachments (D2 Part B) ──────────────────────────────
  uploadAttachment: async (file: File): Promise<AttachmentRef> => {
    const form = new FormData();
    form.append("file", file);
    const res = await jsonFetch<{ attachment: AttachmentRef }>(
      "/api/chat/attachments",
      { method: "POST", body: form },
    );
    return res.attachment;
  },
  deleteAttachment: (rel_path: string) => {
    // rel_path is "Attachments:<uuid><ext>"; the endpoint takes the
    // stored name (everything after the colon).
    const storedName = rel_path.includes(":")
      ? rel_path.split(":").slice(1).join(":")
      : rel_path;
    return jsonFetch<{ deleted: boolean; stored_name: string }>(
      `/api/chat/attachments/${encodeURIComponent(storedName)}`,
      { method: "DELETE" },
    );
  },
  // ── World (Aiko's room) ──────────────────────────────────────────
  getWorld: () => jsonFetch<WorldSnapshot>("/api/world"),
  receiveFromAiko: (verb: string, token: string) => jsonFetch<WorldSnapshot>("/api/world/receive", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ verb, token }),
  }),
  getIdleLifeHistory: (hours = 72, beforeId?: number, worker = "", kind = "", actor = "") => {
    const query = new URLSearchParams({ hours: String(hours), worker, kind, actor });
    if (beforeId != null) query.set("before_id", String(beforeId));
    return jsonFetch<IdleLifeHistory>(`/api/world/idle-life?${query}`);
  },
  getIdleLifeSummary: (hours = 72) =>
    jsonFetch<IdleLifeSummary>(`/api/world/idle-life/summary?hours=${hours}`),
  getIdleLifeEvent: (eventId: number) =>
    jsonFetch<import("./features/settings/world/idleLifeTypes").IdleLifeEvent>(
      `/api/world/idle-life/events/${eventId}`),
  getIdleLifeDecision: (runId: string) =>
    jsonFetch<{ events: import("./features/settings/world/idleLifeTypes").IdleLifeEvent[] }>(
      `/api/world/idle-life/decisions/${encodeURIComponent(runId)}`),
  patchWorldState: (patch: WorldStatePatch) =>
    jsonFetch<{ state: WorldSnapshot["state"] }>("/api/world/state", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  createWorldLocation: (payload: WorldLocationPayload) =>
    jsonFetch<{ location: WorldLocation }>("/api/world/locations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateWorldLocation: (
    id: number,
    patch: { name?: string; description?: string; position?: number },
  ) =>
    jsonFetch<{ location: WorldLocation }>(`/api/world/locations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  deleteWorldLocation: (id: number) =>
    jsonFetch<{ deleted_location_id: number }>(`/api/world/locations/${id}`, {
      method: "DELETE",
    }),
  createWorldScene: (payload: WorldScenePayload) =>
    jsonFetch<{ scene: WorldScene }>("/api/world/scenes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateWorldScene: (
    id: number,
    patch: { name?: string; description?: string },
  ) =>
    jsonFetch<{ scene: WorldScene }>(`/api/world/scenes/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  deleteWorldScene: (id: number) =>
    jsonFetch<{ deleted_scene_id: number }>(`/api/world/scenes/${id}`, {
      method: "DELETE",
    }),
  travelWorldScene: (id: number) =>
    jsonFetch<{
      scene: WorldScene;
      state: WorldSnapshot["state"];
      location: WorldLocation | null;
    }>(`/api/world/scenes/${id}/travel`, { method: "POST" }),
  homeHousehold: () => jsonFetch<HomeHouseholdSnapshot>("/api/world/home"),
  apartment: () => jsonFetch<{
    surface_choices: { item_id: number; fixture_id?: number; spot: string; needs_pot: boolean; token: string }[];
    can_offer_personal_set: boolean;
    loans: { id: number; name: string; owner: "aiko" | "user"; holder: "aiko" | "user";
      proposed_by: "aiko" | "user" | null; version: number;
      actions: ("request" | "offer" | "accept" | "decline" | "return" | "cancel")[] }[];
    season: { enabled: boolean; start: string; end: string };
    boxes: { id: number; name: string; scene_id: number; contents: { id: number; name: string }[] }[];
    packages: { id: number; name: string; deliver_on: string; delivered_at: string | null;
      opened_at: string | null; cancelled_at: string | null;
      contents: { name: string; text: string | null }[] }[];
  }>("/api/world/apartment"),
  arrangeSurface: (token: string) =>
    jsonFetch("/api/world/apartment/surface", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }) }),
  changeDrawingLoan: (action: string, item_id?: number, version?: number) =>
    jsonFetch("/api/world/apartment/loans", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, item_id, version }) }),
  rearrangeBoxes: (source_id: number, destination_id: number, item_id: number) =>
    jsonFetch("/api/world/apartment/rearrange", { method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_id, destination_id, item_id }) }),
  cancelPackage: (id: number) =>
    jsonFetch<{ cancelled: boolean }>(`/api/world/apartment/packages/${id}`, { method: "DELETE" }),
  preparePackage: (payload: { name: string; tag: string; location_id: number; deliver_on: string;
    request_key: string; together: boolean; under_tree: boolean;
    contents: { kind: string; name: string; text: string; description: string }[] }) =>
    jsonFetch("/api/world/apartment/packages", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  setApartmentSeason: (season: { enabled: boolean; start: string; end: string }) =>
    jsonFetch("/api/world/apartment/season", { method: "PUT",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(season) }),
  readKeepsakeNotes: (itemId: number, beforeId: number | null, signal: AbortSignal) =>
    jsonFetch<KeepsakeNotesPage>(
      `/api/world/items/${itemId}/keepsake-notes${beforeId === null ? "" : `?before_id=${beforeId}`}`,
      { signal },
    ),
  leaveKeepsakeNote: (itemId: number, text: string, requestKey: string) =>
    jsonFetch<{ note: KeepsakeNote }>(`/api/world/items/${itemId}/keepsake-notes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, request_key: requestKey }),
    }),
  roomActivities: () => jsonFetch<{ actions: {
    token: string; action: string; item: string; summary: string;
  }[] }>("/api/world/home/activities"),
  performRoomAction: (token: string) => jsonFetch<{ already_applied?: boolean; summary: string }>(
    "/api/world/home/action", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }),
    }),
  restoreHomePossession: (token: string) => jsonFetch<{ already_applied: boolean }>(
    "/api/world/home/action", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    },
  ),
  previewBook: (file: File, offset: number) => {
    const extension = encodeURIComponent(file.name.split(".").pop()?.toLowerCase() || "");
    return jsonFetch<{
      title: string; author: string; edition: string; total: number;
      offset: number; passages: string[];
    }>(`/api/world/book-preview/${extension}?offset=${offset}`, {
      method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
    });
  },
  importBook: (file: File, details: {
    title: string; author: string; shelf: number; edition: string; total: number;
  }) => {
    const extension = encodeURIComponent(file.name.split(".").pop()?.toLowerCase() || "");
    return jsonFetch<{ item: WorldItem }>(`/api/world/book-library/${extension}`, {
      method: "POST", body: new Blob([JSON.stringify(details), "\n", file]),
      headers: { "Content-Type": "application/octet-stream" },
    });
  },
  createWorldItem: (payload: WorldItemPayload) =>
    jsonFetch<{ item: WorldItem }>("/api/world/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateWorldItem: (
    id: number,
    patch: Partial<WorldItemPayload> & { state?: Record<string, unknown>; expected_updated_at?: string },
  ) =>
    jsonFetch<{ item: WorldItem }>(`/api/world/items/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  deleteWorldItem: (id: number) =>
    jsonFetch<{ deleted_item_id: number }>(`/api/world/items/${id}`, {
      method: "DELETE",
    }),
  consumeWorldItem: (id: number, amount = 1) =>
    jsonFetch<
      | { item: WorldItem; consumed: number }
      | { deleted_item_id: number; consumed: number }
    >(`/api/world/items/${id}/consume`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ amount }),
    }),
  /** "Give Aiko a cookie" shortcut. Drops an item into the kitchenette
   * (or the location matching ``location_id`` if you pass one) attributed
   * to ``given_by="user"``. The give is silent — Aiko only notices on
   * her next turn through the world prompt block. */
  giveItem: (
    payload: Omit<WorldItemPayload, "given_by"> & { name: string },
  ) =>
    jsonFetch<{ item: WorldItem }>("/api/world/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, given_by: "user" }),
    }),
  reseedWorld: (force = false) =>
    jsonFetch<WorldSnapshot>(
      `/api/world/seed${force ? "?force=true" : ""}`,
      { method: "POST" },
    ),
  // ── Shared moments + Together tab (schema v7) ─────────────────────
  getTogether: () => jsonFetch<TogetherSummary>("/api/together"),
  tableGame: () => jsonFetch<TableGameBoard>("/api/together/tic-tac-toe"),
  playTableGame: (version: number, action: TableGameAction, square?: number) =>
    jsonFetch<TableGameBoard>("/api/together/tic-tac-toe", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version, action, square }),
    }),
  listSharedMoments: (
    offset = 0,
    limit = 20,
    vibe?: string | null,
  ) => {
    const params = new URLSearchParams({
      offset: String(offset),
      limit: String(limit),
    });
    if (vibe) params.set("vibe", vibe);
    return jsonFetch<SharedMomentsResponse>(
      `/api/shared-moments?${params.toString()}`,
    );
  },
  sharedMomentOrigin: (id: number, signal: AbortSignal) =>
    jsonFetch<{ message_id: number; role: "user" | "assistant"; created_at: string;
      excerpt: string; truncated: boolean }>(
      `/api/shared-moments/${id}/origin`, { signal, cache: "no-store" },
    ),
  createSharedMoment: (payload: {
    summary: string;
    vibe?: string;
    when?: string | null;
  }) =>
    jsonFetch<{ moment: SharedMoment }>("/api/shared-moments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateSharedMoment: (
    id: number,
    patch: {
      summary?: string;
      vibe?: string;
      when?: string;
      pinned?: boolean;
    },
  ) =>
    jsonFetch<{ moment: SharedMoment }>(`/api/shared-moments/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  deleteSharedMoment: (id: number) =>
    jsonFetch<{ deleted_moment_id: number }>(`/api/shared-moments/${id}`, {
      method: "DELETE",
    }),
  markMessageAsMoment: (messageId: number, vibe = "general") =>
    jsonFetch<{ moment: SharedMoment }>(
      `/api/chat/messages/${messageId}/mark-moment`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vibe }),
      },
    ),
  /** K32 reciprocity: register one click on a user-reaction kind
   * (``heart`` / ``hug`` / ``laugh`` / ``thumbs`` / ``rose`` /
   * ``surprise``). Returns the new full reactions map for the
   * message so the caller can optimistically update before the WS
   * broadcast lands. */
  addReaction: (messageId: number, kind: string) =>
    jsonFetch<{ message_id: number; reactions: Record<string, number> }>(
      `/api/chat/messages/${messageId}/reactions`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind }),
      },
    ),
  /** K32 reciprocity: undo one previously-registered reaction.
   * Decrements the counter; does NOT subtract the relationship-
   * axes nudge (the original act of expressing care still
   * counted). Returns the new full reactions map. */
  removeReaction: (messageId: number, kind: string) =>
    jsonFetch<{ message_id: number; reactions: Record<string, number> }>(
      `/api/chat/messages/${messageId}/reactions/${encodeURIComponent(kind)}`,
      {
        method: "DELETE",
      },
    ),
  getMetrics: () => jsonFetch<MetricsResponse>("/api/metrics"),
  getLastSystemPrompt: () =>
    jsonFetch<LastSystemPromptResponse>("/api/debug/last-prompt"),
  // Identity (first-run onboarding). The frontend reads ``needs_onboarding``
  // from the WS hello on connect; the modal submits the one-time choice here.
  getIdentity: () => jsonFetch<Identity>("/api/settings/identity"),
  setIdentity: (user_display_name: string) =>
    jsonFetch<Identity>("/api/settings/identity", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_display_name }),
    }),

  // ── Background tasks (chunk 13/14) ──────────────────────────────
  //
  // Read-mostly: list / get / cancel / answer. There's deliberately
  // no spawn endpoint — tasks are created exclusively from inside a
  // turn via Aiko's ``start_*`` tools or system code. See
  // ``docs/brain-orchestration.md`` for the design rationale.
  listTasks: (
    options: {
      limit?: number;
      offset?: number;
      status?: TaskStatus | null;
      rootsOnly?: boolean;
    } = {},
  ) => {
    const limit = options.limit ?? 50;
    const offset = options.offset ?? 0;
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (options.status) params.set("status", options.status);
    if (options.rootsOnly) params.set("roots_only", "true");
    return jsonFetch<TasksListResponse>(`/api/tasks?${params.toString()}`);
  },
  getTask: (id: number) =>
    jsonFetch<{ task: TaskSnapshot }>(`/api/tasks/${id}`),
  listWork: (offset = 0) =>
    jsonFetch<{ tasks: TaskSnapshot[]; has_more: boolean }>(`/api/work?offset=${offset}`),
  getWork: (id: number, before?: number) =>
    jsonFetch<import("@/types").WorkDetail>(`/api/tasks/${id}/work${before == null ? "" : `?before=${before}`}`),
  deleteWorkSource: (id: number, revision: string) => jsonFetch<{ deleted: boolean }>(
    `/api/tasks/${id}/result/source?revision=${encodeURIComponent(revision)}`, { method: "DELETE" }),
  getWorkResult: (id: number, offset = 0, revision?: string, view: "rendered" | "source" | "saved" = "rendered") =>
    jsonFetch<import("@/types").WorkResult>(`/api/tasks/${id}/result?offset=${offset}&reading=${view !== "saved"}&view=${view === "saved" ? "rendered" : view}${revision ? `&revision=${encodeURIComponent(revision)}` : ""}`),
  postWorkMessage: (id: number, content: string, mode: string, clientId: string) =>
    jsonFetch(`/api/tasks/${id}/work/messages`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, mode, client_id: clientId }),
    }),
  startMessageWork: (session: string, id: number) => jsonFetch<{ task_id: number; created: boolean }>(
    `/api/sessions/${encodeURIComponent(session)}/messages/${id}/work`, { method: "POST" }),
  workSettings: () => jsonFetch<{ enabled: boolean; running: boolean }>("/api/work/settings"),
  setWorkEnabled: (enabled: boolean) => jsonFetch<{ enabled: boolean; running: boolean }>("/api/work/settings", {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }),
  }),
  workGrants: () => jsonFetch<{ grants: string[] }>("/api/work/approval-grants"),
  revokeWorkGrant: (grant: string) => jsonFetch<{ grants: string[] }>("/api/work/approval-grants/revoke", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ grant }),
  }),
  retryWork: (id: number) => jsonFetch<{ task_id: number }>(`/api/tasks/${id}/work/retry`, { method: "POST" }),
  controlWork: (id: number, action: "pause" | "resume" | "close_expired") =>
    jsonFetch(`/api/tasks/${id}/work/control`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    }),
  /** Schema v17 task tree: the child tasks (workflow steps) of a
   * parent, ascending by spawn order. Fetched lazily when the user
   * expands a parent row in the Tasks tab. */
  listTaskChildren: (id: number) =>
    jsonFetch<TaskChildrenResponse>(`/api/tasks/${id}/children`),
  cancelTask: (id: number) =>
    jsonFetch<{ task_id: number; cancelled: boolean }>(
      `/api/tasks/${id}/cancel`,
      { method: "POST" },
    ),
  /** Resolve an ``awaiting_input`` task with the user's answer. The
   * REST endpoint forgivingly accepts ``input`` or ``answer`` as the
   * body field name; we always send ``input`` to match the canonical
   * docs. */
  answerTask: (id: number, input: string) =>
    jsonFetch<{ task_id: number; accepted: boolean }>(
      `/api/tasks/${id}/answer`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input }),
      },
    ),
  /** Schema v17: per-task event log. ``order`` defaults to
   * chronological replay; pass ``"desc"`` for newest-first. */
  listTaskEvents: (
    id: number,
    options: { limit?: number; offset?: number; order?: "asc" | "desc" } = {},
  ) => {
    const limit = options.limit ?? 100;
    const offset = options.offset ?? 0;
    const order = options.order ?? "asc";
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
      order,
    });
    return jsonFetch<TaskEventsResponse>(
      `/api/tasks/${id}/events?${params.toString()}`,
    );
  },
  /** Schema v17: per-task input/answer history. No pagination —
   * per-task volume is bounded. */
  listTaskInputs: (id: number) =>
    jsonFetch<TaskInputsResponse>(`/api/tasks/${id}/inputs`),
};
