import { pairedSocket, notifyPairingRequired } from "@/desktop/pairing";
import { useCallback, useEffect, useRef } from "react";
import { notifyPluginsUpdated } from "@/features/settings/plugins/updates";
import { api } from "../api";
import { AudioOutputManager } from "../audio/AudioOutputManager";
import {
  getStoredOutputDeviceId,
  onDeviceListChange,
} from "../audio/DeviceManager";
import { addBreadcrumb } from "../crashBreadcrumbs";
import { desktop } from "../desktop/commands";
import { backendBase } from "../desktop/runtime";
import { playDone, playThinking } from "../earcons";
import { playsAudioHere, usesPlaybackMeter } from "../audio/playbackRouting";
import { debugLog } from "../log";
import { useAssistantStore } from "../store";
import { applyHistoryCleared } from "../features/sessions/historyCleared";
import { useCuePoolStore } from "../stores/useCuePoolStore";
import { useMemoryStore } from "../stores/useMemoryStore";
import { useTasksStore } from "../stores/useTasksStore";
import { useTogetherStore } from "../stores/useTogetherStore";
import { useWorldStore } from "../stores/useWorldStore";
import { useWeatherStore } from "../stores/useWeatherStore";
import type { WsClientCommand, WsServerEvent } from "../types";
import { announceReply } from "../features/chat/ReplyAnnouncement";
import { confirmDraft } from "../features/chat/sessionDraft";
import { confirmSend, pendingSends } from "../features/chat/pendingSends";
import { recordDisconnect, recoverTranscript } from "./transcriptRecovery";
import { finishTurnBubble } from "./finishTurnBubble";

/**
 * High-frequency WS event types whose full payload would drown the
 * debug log if captured verbatim. We still record that the event
 * occurred (so the timeline is complete) but strip the payload to keep
 * the line cheap.
 */
const NOISY_WS_EVENTS = new Set([
  "audio_level",
  "audio_amplitude",
  "stt_partial",
  "stt_partial_live",
  "token",
]);

const WS_PATH = "/ws";
const RECONNECT_DELAY_MS = 1500;
const PING_INTERVAL_MS = 25_000;

/** One decimal place. Connection durations are read by eye, and full
 *  float precision just makes the log line harder to scan. */
function round1(seconds: number): number {
  return Math.round(seconds * 10) / 10;
}
// How long the tool-activity strip ("aiko is searching her notebook…")
// lingers in the chat after turn_done fires. Was 0ms (immediate
// clear) -- users couldn't read the chips fast enough. The next user
// message cancels the linger early so a fresh turn starts with an
// empty strip.
const TOOL_ACTIVITY_LINGER_MS = 12_000;

function resolveWsUrl(): string {
  // In dev, Vite proxies /ws -> backend. In prod we share an origin with
  // FastAPI. Inside a Tauri webview the origin is `tauri://localhost`, so
  // we route through the configured backend host instead.
  return `${backendBase().ws}${WS_PATH}`;
}

/**
 * Single websocket client. Auto-reconnects on close. Caller gets a `send`
 * function for issuing commands plus a `sendBytes` for binary frames
 * (mic PCM); everything else lives in the Zustand store.
 */
export function useAssistantSocket(): {
  send: (cmd: WsClientCommand) => void;
  sendBytes: (frame: Uint8Array) => void;
  audioOutput: AudioOutputManager;
} {
  const socketRef = useRef<WebSocket | null>(null);
  /** Wall clock of the last close, so the next open can report the gap.
   *  Outlives individual sockets, unlike the per-socket timers below. */
  const lastCloseAt = useRef<number>(0);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const pingIntervalRef = useRef<number | null>(null);
  const closedByUser = useRef(false);
  // Pending deferred-clear timer for the tool-activity strip. See
  // ``TOOL_ACTIVITY_LINGER_MS`` -- nulled out whenever a new user
  // message arrives (so the next turn starts with a fresh strip) or
  // when the component unmounts.
  const toolClearTimerRef = useRef<number | null>(null);
  const audioOutputRef = useRef<AudioOutputManager | null>(null);
  if (audioOutputRef.current === null) {
    audioOutputRef.current = new AudioOutputManager({
      sinkId: getStoredOutputDeviceId(),
    });
    // Recheck on each sample so a queued frame respects a mute or handoff.
    audioOutputRef.current.setLipsyncListener((level) => {
      const state = useAssistantStore.getState();
      if (usesPlaybackMeter(state, audioOutputRef.current?.hasPlaybackMeter ?? false)) {
        state.setAudioAmplitude(level);
      }
    });
  }
  // Set true on the first successful ``open`` event. Until then we
  // suppress the brief "disconnected" flash that the WS lifecycle
  // would otherwise emit on every failed connect attempt while the
  // backend is still booting — the user sees a stable "connecting"
  // amber pill instead of a strobe between amber and red.
  const hasEverConnected = useRef(false);
  const gap = useRef<ReturnType<typeof recordDisconnect>>(null);
  const recoverySerial = useRef(0);
  const reloadGap = (confirmed?: number) => {
    const interrupted = gap.current;
    if (!interrupted) return;
    const serial = ++recoverySerial.current;
    const socket = socketRef.current;
    return recoverTranscript(interrupted, () =>
      socketRef.current === socket && recoverySerial.current === serial, confirmed);
  };

  const setConnection = useAssistantStore((s) => s.setConnection);

  const handleEvent = useCallback((evt: WsServerEvent) => {
    const store = useAssistantStore.getState();
    // High-churn domains live in standalone stores (phase 4a). Bind their
    // getState snapshots once per event so the dispatch cases below route to
    // the right store. Actions are stable, so this is cheap.
    const memory = useMemoryStore.getState();
    const cuePool = useCuePoolStore.getState();
    const tasks = useTasksStore.getState();
    const together = useTogetherStore.getState();
    const world = useWorldStore.getState();
    const weather = useWeatherStore.getState();

    // Tap every WS event into the debug log so the entire dispatch
    // stream is recoverable from ``app.log``. ``debugLog.log`` is a
    // no-op when the toggle is off, so this is essentially free in
    // the normal case. The noisy types (amplitude at 30 Hz, one frame
    // per streamed token, mic level) are recorded as a *run* rather
    // than a line each: stripping their payload was not enough, since
    // what made them unreadable was their count, not their size.
    if (NOISY_WS_EVENTS.has(evt.type)) {
      debugLog.logBurst("ws", evt.type);
    } else if (["message", "user_message_saved", "turn_done"].includes(evt.type)
      && !useAssistantStore.getState().loggingSettings.private_text_enabled) {
      debugLog.log({ source: "ws", kind: evt.type });
    } else {
      debugLog.log({ source: "ws", kind: evt.type, payload: evt });
    }

    // Acknowledgements for a previous session can settle its draft while another is open.
    if ((evt.type === "message" || evt.type === "user_message_saved") && evt.client_send_id && evt.session) {
      confirmDraft(evt.session, evt.client_send_id);
      if (evt.type === "user_message_saved" && evt.session !== store.sessionKey) confirmSend(evt.session, evt.client_send_id);
    }
    if (
      ["message", "turn_started", "user_message_saved", "messages_deleted", "reply_replacing",
        "token", "turn_done", "status", "error"].includes(evt.type) &&
      "session" in evt && evt.session !== undefined && evt.session !== store.sessionKey
    ) return;

    switch (evt.type) {
      case "presence_state":
        store.setPresence({ present: evt.present, manual_away: evt.manual_away });
        return;
      case "hello":
        store.setPresence(evt.presence ?? null);
        if (gap.current?.session === evt.session) {
          gap.current.epoch = evt.epoch;
          void reloadGap();
          if (evt.turn_in_progress) {
            gap.current.open = true;
            store.setTurnInProgress(true);
            store.setStatus("Reconnecting to reply...");
          } else if (evt.turn_in_progress === false || !gap.current.open) {
            gap.current = null;
          }
        } else { gap.current = null; }
        hasEverConnected.current = true;
        store.setConnection({ status: "connected", lastError: null });
        store.setSessionKey(evt.session);
        store.setModel(evt.model);
        store.setTtsEnabled(evt.tts_enabled);
        if (evt.sleep) {
          store.setSleep(evt.sleep);
        }
        if (typeof evt.client_id === "string") {
          store.setClientId(evt.client_id);
        }
        store.setVoiceOwnerId(
          typeof evt.voice_owner_id === "string" ? evt.voice_owner_id : null,
        );
        store.setAudioOwnerId(
          typeof evt.audio_owner_id === "string" ? evt.audio_owner_id : null,
        );
        if (evt.context_window) {
          store.setContextInfo(
            evt.context_window,
            evt.context_source ?? "fallback",
          );
        }
        store.setVoiceMode(evt.voice_active ? "listening" : "off");
        // The hello frame includes the avatar payload; on a stale
        // backend that doesn't, fall back to a /api/avatar fetch so
        // the renderer hydrates anyway.
        if (evt.avatar) {
          store.setAvatar(evt.avatar);
        } else {
          api.getAvatar()
            .then((res) => store.setAvatar(res.avatar))
            .catch(() => {
              /* avatar endpoint missing or backend offline -- ignore */
            });
        }
        // Non-empty when the chat route names a local model that isn't
        // installed; the onboarding model step offers to pull it.
        store.setMissingChatModel(
          typeof evt.missing_chat_model === "string"
            ? evt.missing_chat_model
            : "",
        );
        // Identity (first-run onboarding gate). Stale backends omit
        // it; in that case fall back to GET /api/settings/identity so
        // we never miss the onboarding modal trigger.
        if (evt.identity) {
          store.setIdentity(evt.identity);
        } else {
          api.getIdentity()
            .then((next) => store.setIdentity(next))
            .catch(() => {
              /* identity endpoint missing -- treat as already configured */
            });
        }
        // Companion soft-physicality flags for the persona overlay (I5).
        if (evt.companion) {
          store.setCompanionSettings(evt.companion);
        }
        // K68: prime the avatar's body-energy amplitude so she starts at
        // the right droop on connect (sleepy at night, perky midday).
        if (evt.vitality && typeof evt.vitality === "object") {
          store.setVitality(evt.vitality);
        }
        if (evt.live_embodiment && evt.live_embodiment.plan) {
          store.setLiveEmbodiment(evt.live_embodiment);
        }
        // One-shot boot notices (I7): destructive LanceDB rebuild, etc.
        // Surfaced as toasts; warnings stick around longer.
        if (Array.isArray(evt.notices)) {
          for (const notice of evt.notices) {
            if (!notice || typeof notice.text !== "string") continue;
            const kind =
              notice.kind === "warning" ||
              notice.kind === "error" ||
              notice.kind === "memory"
                ? notice.kind
                : "info";
            const ttl = kind === "warning" || kind === "error" ? 30000 : 12000;
            store.pushToast(kind, notice.text, ttl);
          }
        }
        break;

      case "session_changed":
        gap.current = null;
        ++recoverySerial.current;
        store.setSessionKey(evt.session);
        store.clearMessages();
        break;

      case "history_cleared":
        if (evt.session === store.sessionKey) {
          gap.current = null;
          ++recoverySerial.current;
        }
        applyHistoryCleared(evt.session, evt.clear_id);
        store.bumpSessionListSignal();
        break;
      case "table_game_updated":
        window.dispatchEvent(new CustomEvent("aiko-table-game", { detail: evt.board }));
        break;
      case "walkthrough_changed":
        window.dispatchEvent(new CustomEvent("aiko-walkthrough", { detail: evt.session }));
        break;

      case "turn_started":
        gap.current = null;
        store.setTurnInProgress(true);
        store.setStatus("Preparing reply...");
        break;

      case "user_message_saved":
        if (evt.client_send_id) {
          store.receiveUserSend(evt.client_send_id, evt.text, evt.attachments, evt.message_id);
          confirmSend(evt.session, evt.client_send_id);
        } else store.stampUserBackendId(evt.message_id, evt.text);
        break;

      case "messages_deleted":
        store.removeMessages(evt.message_ids);
        window.dispatchEvent(new CustomEvent("aiko-messages-deleted", { detail: evt.message_ids }));
        window.dispatchEvent(new CustomEvent("aiko-walkthrough", { detail: evt.session }));
        break;

      case "reply_replacing":
        store.replaceReplyAfter(evt.user_message_id, evt.content);
        store.clearToolActivity();
        break;

      case "message":
        // System messages (status events from background workers, etc.)
        // are pushed inline. User messages from the backend's
        // _notify_message hook (typed input or voice STT result) are
        // appended as user bubbles. Streamed assistant turns arrive via
        // the "token" event, so we drop the trailing "message" envelope
        // for them to avoid duplicating the bubble.
        // Exception: proactive nudges aren't streamed -- they arrive as a
        // single complete assistant message and need to be appended here.
        if (evt.role === "system") {
          store.pushSystemMessage(evt.content, evt.message_id);
        } else if (evt.role === "user") {
          if (evt.client_send_id) {
            if (!pendingSends(store.sessionKey).some(row => row.client_send_id === evt.client_send_id)) {
              store.receiveUserSend(evt.client_send_id, evt.content, evt.attachments, evt.message_id);
            }
          } else store.appendUserMessage(evt.content);
          // New user message = new turn boundary. Cancel any pending
          // tool-activity linger timer from the previous turn and
          // clear the strip so the next turn's chips render fresh.
          if (toolClearTimerRef.current !== null) {
            window.clearTimeout(toolClearTimerRef.current);
            toolClearTimerRef.current = null;
          }
          store.clearToolActivity();
        } else if (
          evt.role === "assistant" &&
          (evt.kind === "proactive" || evt.kind === "live_micro")
        ) {
          // K32: carry the persisted id so reactions work on the
          // proactive / Live-micro bubble immediately.
          store.appendProactiveMessage(evt.content, evt.message_id, evt.kind);
          announceReply(evt.content);
        }
        break;

      case "user_attachments":
        // D2 Part B: stamp the just-appended user bubble with the
        // attachments the client uploaded for this turn so the chips /
        // thumbnails render live (history reloads pick them up from
        // ``messages.attachments``).
        store.attachLastUserAttachments(evt.attachments);
        break;

      case "token":
        if (gap.current?.open) break;
        if (store.streamingDraft === null) {
          store.setTurnInProgress(true);
          store.appendAssistantBubble();
        }
        store.appendAssistantToken(evt.chunk);
        break;

      case "turn_done": {
        const recovering = gap.current?.session === store.sessionKey;
        const repaired = recovering ? reloadGap(evt.assistant_message_id ?? undefined) : undefined;
        gap.current = null;
        const completedText = store.streamingDraft?.content;
        const presentation = finishTurnBubble(store, evt, !recovering);
        if (completedText) announceReply(completedText);
        if (presentation) {
          const receivedOn = socketRef.current;
          const { deliveryId, messageId } = presentation;
          void Promise.resolve(repaired).then(() => requestAnimationFrame(() => requestAnimationFrame(() => {
            if (typeof IntersectionObserver === "undefined") return;
            const element = document.querySelector(`[data-delivery-message="${messageId}"]`);
            if (!element || document.visibilityState !== "visible") return;
            const observer = new IntersectionObserver((entries) => {
              if (socketRef.current !== receivedOn || receivedOn?.readyState !== WebSocket.OPEN) {
                observer.disconnect();
                return;
              }
              if (document.visibilityState !== "visible") return;
              if (!entries.some((entry) => entry.isIntersecting && entry.intersectionRatio >= 1)) return;
              receivedOn.send(JSON.stringify({
                type: "delivery_receipt", delivery_id: deliveryId, state: "text_presented",
              }));
              observer.disconnect();
            }, { threshold: 1 });
            observer.observe(element);
            window.setTimeout(() => observer.disconnect(), 1000);
          })));
        }
        store.setMetrics(evt.metrics || {});
        if (evt.metrics?.context_window) {
          store.setContextInfo(
            evt.metrics.context_window,
            String(evt.metrics.context_source ?? "fallback"),
          );
        }
        store.setTurnInProgress(false);
        store.setStatus("");
        // Keep the tool-activity strip on screen for a few extra
        // seconds after the turn ends so the user can actually read
        // the chips before they vanish. Cancelled early when the next
        // user message lands (see the "message" case above).
        if (toolClearTimerRef.current !== null) {
          window.clearTimeout(toolClearTimerRef.current);
        }
        toolClearTimerRef.current = window.setTimeout(() => {
          toolClearTimerRef.current = null;
          const current = useAssistantStore.getState();
          if (!current.toolActivity.some((event) => event.ok === false)) current.clearToolActivity();
        }, TOOL_ACTIVITY_LINGER_MS);
        break;
      }

      case "metrics_update":
        store.mergeMetrics(evt.metrics || {});
        break;

      case "context_window":
        store.setContextInfo(evt.context_window, evt.context_source);
        store.setModel(evt.model);
        break;

      case "model_changed":
        store.setModel(evt.model);
        break;

      case "llm_settings_changed":
        // Broadcast after any write to /api/llm/providers or
        // /api/llm/routes. The CustomEvent is kept for drawer code that
        // listens on the window for "settings reload, please".
        if (evt.providers !== undefined) {
          store.setLlmProviders(evt.providers);
        }
        if (evt.routes !== undefined) {
          store.setLlmRoutes(evt.routes);
        }
        if (typeof window !== "undefined") {
          window.dispatchEvent(new CustomEvent("aiko:llm-settings-changed"));
        }
        break;

      case "model_pull_progress":
        store.setModelPullProgress({
          model: evt.model,
          status: evt.status,
          completed: evt.completed,
          total: evt.total,
          percent: evt.percent,
          error: evt.error,
        });
        break;

      case "tts_state":
        store.setTtsState(
          evt.event === "start" ? "speaking" : "idle",
          evt.text ?? "",
          evt.reaction ?? "neutral",
        );
        // P25: audio is scheduled here, not on the server, so a server-side
        // stop() only silences what hasn't been sent yet -- whatever this
        // client already buffered keeps playing. On barge-in that means Aiko
        // talks over the user for the length of the buffer. ``aborted`` is
        // only set by ``TtsQueue.stop``, so a natural end still plays out.
        if (evt.event !== "start" && evt.aborted) {
          audioOutputRef.current?.flush();
        }
        // Voice-mode "speaking" follows server start; "listening" and the
        // done chirp wait for client playback_drained (H7) so the floor
        // does not return while the speaker still has audio.
        if (store.voiceMode !== "off" && evt.event === "start") {
          store.setVoiceMode("speaking");
        }
        break;

      case "stt_partial":
        store.setStatus(`Listening: ${evt.text}`);
        break;

      case "stt_partial_live":
        // Single transient line above the chat input — the latest partial
        // we're hearing right now. Replaces any previous partial in place.
        store.setCurrentPartial(evt.text);
        break;

      case "stt_final":
        store.setLastTranscript(evt.text);
        // Clear the live partial so the transient line vanishes the
        // instant the real transcript lands.
        store.setCurrentPartial("");
        store.setStatus("");
        break;

      case "voice_state": {
        const previous = store.voiceMode;
        store.setVoiceMode(evt.state);
        if (evt.state === "off") {
          store.setAudioLevel(0);
        }
        // Voice mode transitions are the entry point for several
        // avatar cascades (the cry-bug came from "thinking" mapping
        // to "concerned"). Log the from/to pair explicitly so the
        // backend ``app.log`` shows the transition next to whatever
        // backend event drove it (filler injection, tool dispatch,
        // STT final, etc.).
        if (previous !== evt.state) {
          debugLog.log({
            source: "voice",
            kind: "modeChanged",
            payload: { from: previous, to: evt.state },
          });
        }
        // Earcon when Aiko transitions into the thinking state from a
        // user-driven listening or transcribing state. Skip if voice mode
        // was already off (suppresses spurious chirps from history hydration).
        if (
          evt.state === "thinking" &&
          previous !== "thinking" &&
          previous !== "off"
        ) {
          playThinking();
        }
        break;
      }

      case "audio_level":
        store.setAudioLevel(evt.level);
        break;

      case "status":
        store.setStatus(evt.message);
        break;

      case "error": {
        const reason = evt.message.replace(/\s+/g, " ").trim().slice(0, 320) || "Unknown error";
        if (evt.scope === "request") {
          store.pushToast("warning", reason);
          break;
        }
        store.finishAssistantBubble(`Reply failed: ${reason}`);
        announceReply(`Reply failed: ${reason}`, true);
        store.setStatus("");
        store.setTurnInProgress(false);
        break;
      }

      case "memory_added": {
        memory.applyMemoryAdded(evt.memory);
        // Keep the toast readable but don't chop a memory mid-thought:
        // show up to ~220 chars and mark truncation with an ellipsis so
        // it's clear there's more in the Memory tab.
        const raw = (evt.memory.content || "").trim();
        const text = raw.length > 220 ? `${raw.slice(0, 219).trimEnd()}…` : raw;
        store.pushToast(
          "memory",
          text ? `Aiko remembered: ${text}` : "Aiko remembered something",
        );
        break;
      }

      case "memory_updated":
        memory.applyMemoryUpdated(evt.memory);
        break;

      case "plugins_updated":
        notifyPluginsUpdated();
        break;

      case "memory_deleted":
        memory.applyMemoryDeleted(evt.id);
        break;

      case "cue_pool_updated":
        cuePool.applyCuePoolUpdated(evt.cue);
        break;

      case "belief_added":
        store.applyBeliefAdded(evt.belief);
        break;

      case "belief_updated":
        store.applyBeliefUpdated(evt.belief);
        break;

      case "belief_deleted":
        store.applyBeliefDeleted(evt.id);
        break;

      case "agenda_updated":
        store.applyAgendaUpdated(evt.item);
        break;

      case "world_updated":
        world.applyWorldPatch(evt.patch);
        break;

      case "sleep_state_changed":
        store.setSleep(evt.snapshot);
        break;

      case "live_embodiment":
        store.setLiveEmbodiment(
          evt.plan
            ? {
                plan: evt.plan,
                attention_target: evt.attention_target,
                world_activity: evt.world_activity,
                world_posture: evt.world_posture,
                sleep_status: evt.sleep_status,
              }
            : null,
        );
        break;

      case "weather_updated":
        weather.setWeather(evt.snapshot);
        break;

      case "weather_settings_changed":
        weather.setWeatherSettings(evt.weather);
        break;

      case "thread_note_updated":
        // K21: a fresh-eyes note was upserted; nudge the sidebar to
        // refetch its session list so the new title shows up.
        store.bumpSessionListSignal();
        break;

      case "shared_moment_updated": {
        // Patch is exactly one of {moment} (create/update) or
        // {deleted_moment_id} (delete). Both keep the Together tab
        // timeline + total in sync without a refetch.
        if (evt.patch.moment) {
          together.upsertSharedMoment(evt.patch.moment);
        } else if (typeof evt.patch.deleted_moment_id === "number") {
          together.removeSharedMoment(evt.patch.deleted_moment_id);
        }
        break;
      }

      case "vitality_changed":
        // K68: body-energy moved -> update the avatar gesture/breath
        // amplitude multiplier (and the optional energy/band readout).
        store.setVitality({
          energy: evt.energy,
          expressiveness_mult: evt.expressiveness_mult,
          band: evt.band,
        });
        break;

      case "relationship_axes_updated":
        together.setRelationshipAxes(evt.axes);
        break;

      case "avatar_settings_changed":
        store.setAvatarSettings(evt.settings);
        // Server now inlines resolved_outfit + circadian_period so the
        // cross-fade reacts immediately to LLM [[outfit:X]] directives
        // and to the user flipping ``auto_outfit`` via the panel
        // (instead of waiting for the next mood_state broadcast).
        if (evt.circadian_period !== undefined || evt.resolved_outfit !== undefined) {
          store.updateAvatarWorldState({
            circadian_period: evt.circadian_period,
            resolved_outfit: evt.resolved_outfit,
          });
        }
        break;

      case "identity_changed":
        // The onboarding name has been saved, possibly in another window.
        // Pushed by ``PUT /api/settings/identity`` server-side.
        store.setIdentity({
          user_display_name: evt.user_display_name,
          needs_onboarding: Boolean(evt.needs_onboarding),
        });
        break;

      case "avatar_overlay":
        store.setAvatarOverlay({
          name: evt.name,
          expiresAt: Date.now() + Math.max(150, evt.duration_ms),
        });
        break;

      case "avatar_motion":
        store.setAvatarMotion({
          name: evt.name,
          group: evt.group,
          index: evt.index,
          firedAt: Date.now(),
          priority: evt.priority,
        });
        break;

      case "avatar_touch":
        // K31 soft physicality: stamp the gesture badge on the
        // currently-streaming assistant bubble AND fan out to the
        // Live2D engine (lean-in animation) AND to the persona
        // action banner. The store reducers do all the routing.
        store.pushAvatarTouch({
          kind: String(evt.kind ?? ""),
          label: String(evt.label ?? ""),
          emoji: String(evt.emoji ?? ""),
          duration_ms: Number(evt.duration_ms ?? 0),
          lean_amount: Number(evt.lean_amount ?? 0),
          overlays: Array.isArray(evt.overlays)
            ? evt.overlays.map((s: unknown) => String(s))
            : [],
        });
        if (evt.kind) {
          // B7: pass the full descriptor so invented custom gestures
          // keep their model-supplied label / emoji on the bubble badge.
          store.appendGestureToCurrentTurn({
            kind: String(evt.kind),
            label: evt.label != null ? String(evt.label) : undefined,
            emoji: evt.emoji != null ? String(evt.emoji) : undefined,
          });
        }
        break;

      case "message_reaction_updated": {
        // K32 reciprocity: a reaction click landed (either from
        // this window or another tab); merge the new counter map
        // onto the matching message so both surfaces stay in sync.
        const mid = Number(evt.message_id ?? 0) | 0;
        if (mid > 0 && evt.reactions && typeof evt.reactions === "object") {
          const reactions: Record<string, number> = {};
          for (const [k, v] of Object.entries(
            evt.reactions as Record<string, unknown>,
          )) {
            const n = Number(v);
            if (Number.isFinite(n) && n > 0) {
              reactions[String(k)] = n | 0;
            }
          }
          store.applyMessageReactions(mid, reactions);
        }
        break;
      }

      case "task_started":
        // Chunk 14: a new task row landed. The strip prepends the
        // chip; the tasks tab prepends to history when the user is
        // on page 0 with a matching status filter. The
        // ``visible_to_user=false`` filter is enforced server-side
        // in ``app/web/server.py`` so anything reaching us is
        // safe to surface.
        tasks.applyTaskStarted(evt.task);
        break;

      case "task_progress":
        // Progress events are UI-only by hard rule (see
        // ``docs/brain-orchestration.md`` § "Progress events are
        // UI-only"). They never park a prompt cue; the strip
        // just moves the bar.
        tasks.applyTaskProgress(evt.task_id, evt.patch || {});
        break;

      case "task_input_needed":
        // The handler emitted ``TaskInputNeeded``; status flips to
        // ``awaiting_input`` and ``input_request`` carries the
        // prompt + click-options. The chat-first answer path
        // (Aiko asks naturally in her next turn) is unaffected
        // by this — the strip is the optional click-fallback.
        tasks.applyTaskInputNeeded(evt.task);
        break;

      case "task_updated":
        tasks.applyTaskUpdated(evt.task);
        break;

      case "task_completed":
        // Terminal transition — ``status`` is one of
        // ``done`` / ``failed`` / ``cancelled``. The strip keeps
        // the chip visible briefly; the sweep helper drops it
        // after ``TASK_STRIP_FADE_MS``.
        tasks.applyTaskCompleted(evt.task);
        break;

      case "audio_amplitude": {
        if (!usesPlaybackMeter(store, audioOutputRef.current?.hasPlaybackMeter ?? false)) {
          store.setAudioAmplitude(evt.level);
        }
        break;
      }

      case "tool_event":
        store.pushToolEvent({
          name: evt.payload.name,
          event: evt.event,
          ok: evt.payload.ok,
          preview: evt.payload.preview,
          at: Date.now(),
        });
        break;

      case "mood_state":
        store.setMood({
          label: evt.label,
          intensity: evt.intensity,
          valence: evt.valence,
          arousal: evt.arousal,
        });
        if (evt.circadian_period || evt.resolved_outfit) {
          store.updateAvatarWorldState({
            circadian_period: evt.circadian_period,
            resolved_outfit: evt.resolved_outfit,
          });
        }
        break;

      case "backchannel":
        store.pushBackchannel(evt.hint);
        break;

      case "logging_settings_changed":
        // Another tab (or the user via this one) flipped the
        // ``ui_log_enabled`` toggle. Mirror into the store + flip the
        // batcher so this tab's debug bridge matches the backend.
        store.setLoggingSettings({
          private_text_enabled: Boolean(evt.logging.private_text_enabled),
            ui_log_enabled: Boolean(evt.logging.ui_log_enabled),
          ui_log_categories: Array.isArray(evt.logging.ui_log_categories)
            ? evt.logging.ui_log_categories.map((token) => String(token))
            : [],
          ui_log_max_batch: Number(evt.logging.ui_log_max_batch) || 50,
          ui_log_max_payload_bytes:
            Number(evt.logging.ui_log_max_payload_bytes) || 2048,
        });
        debugLog.setEnabled(Boolean(evt.logging.ui_log_enabled));
        break;

      case "companion_settings_changed":
        // A companion knob changed in another window; mirror the
        // persona-banner / touch flags so the overlay reconciles live.
        store.setCompanionSettings(evt.companion);
        break;

      case "voice_owner_changed": {
        // P25: taking the mic means the user wants the floor. Any TTS this
        // window has already buffered would otherwise keep playing over
        // them -- the server-side stop can't reach audio that has already
        // crossed the wire.
        const tookTheMic =
          evt.owner_id !== null &&
          evt.owner_id === store.clientId &&
          store.voiceOwnerId !== evt.owner_id;
        store.setVoiceOwnerId(evt.owner_id ?? null);
        if (tookTheMic && store.ttsState === "speaking") {
          audioOutputRef.current?.flush();
        }
        break;
      }

      case "audio_owner_changed": {
        // Losing playback ownership has to be immediate: the new owner
        // starts scheduling the same stream, and two windows playing the
        // same clip a few hundred ms apart is the audible failure.
        const lostPlayback =
          evt.owner_id !== null &&
          evt.owner_id !== store.clientId &&
          store.audioOwnerId === store.clientId;
        store.setAudioOwnerId(evt.owner_id ?? null);
        if (lostPlayback) {
          audioOutputRef.current?.flush();
        }
        break;
      }

      case "pong":
        break;

      case "activity_request":
        desktop.requestActivitySnapshot(evt.request_id);
        break;
    }
  }, []);

  const connect = useCallback(() => {
    if (socketRef.current && socketRef.current.readyState <= WebSocket.OPEN) {
      return;
    }
    setConnection({ status: "connecting" });
    const ws = pairedSocket(resolveWsUrl());
    ws.binaryType = "arraybuffer";
    socketRef.current = ws;

    // React StrictMode (and HMR) double-invoke the mount effect, so the
    // FIRST socket's ``open`` / ``message`` / ``close`` events can fire
    // *after* the second mount has installed a fresh socket. Without
    // this guard the orphaned socket would (a) dispatch its messages
    // through ``handleEvent`` — duplicating every streamed token in the
    // chat — and (b) when its ``close`` fires, null out the active
    // socket ref and schedule a reconnect, leaving us with two live
    // connections forever. Bail out unless the listener fired on the
    // socket that's still the canonical one.
    const isCurrent = () => socketRef.current === ws;

    // Liveness bookkeeping for the close diagnostic below. Per-socket, so
    // an orphaned socket's numbers can't contaminate the live one's.
    let openedAt = 0;
    let lastInboundAt = 0;

    ws.addEventListener("open", () => {
      if (!isCurrent()) return;
      addBreadcrumb("ws", "open");
      openedAt = Date.now();
      lastInboundAt = openedAt;
      const downMs = lastCloseAt.current ? openedAt - lastCloseAt.current : 0;
      debugLog.log({
        source: "ws",
        kind: "open",
        // How long we were dark. A gap far longer than the fixed
        // RECONNECT_DELAY_MS means the retry timer never fired, i.e. the
        // page was frozen rather than the backend being unreachable.
        payload: { downSeconds: round1(downMs / 1000) },
      });
      // The application handshake confirms that this is a working backend.
      if (pingIntervalRef.current) {
        window.clearInterval(pingIntervalRef.current);
      }
      pingIntervalRef.current = window.setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, PING_INTERVAL_MS);
    });

    ws.addEventListener("message", (event) => {
      if (!isCurrent()) return;
      lastInboundAt = Date.now();
      // Binary frames carry TTS / earcon PCM; pass them straight to
      // the audio output manager. Text frames are JSON envelopes.
      if (event.data instanceof ArrayBuffer) {
        const out = audioOutputRef.current;
        if (out && playsAudioHere(useAssistantStore.getState())) {
          out.handleFrame(event.data);
        }
        return;
      }
      try {
        const parsed = JSON.parse(event.data) as WsServerEvent;
        handleEvent(parsed);
      } catch {
        // ignore malformed frames
      }
    });

    const scheduleReconnect = () => {
      if (closedByUser.current) {
        return;
      }
      if (reconnectTimeoutRef.current !== null) {
        return;
      }
      reconnectTimeoutRef.current = window.setTimeout(() => {
        reconnectTimeoutRef.current = null;
        connect();
      }, RECONNECT_DELAY_MS);
    };

    ws.addEventListener("close", (event: CloseEvent) => {
      if (event.code === 1006 || event.code === 1008) notifyPairingRequired();
      if (!isCurrent()) return;
      addBreadcrumb("ws", "close", { code: event.code, reason: event.reason });
      // Why the socket died, recorded where it can be read later. A drop
      // costs the phone every word Aiko speaks until it reconnects (the
      // server sends TTS only to the elected audio owner and never
      // replays it), so "the voice disappeared" is usually this event —
      // but the three plausible causes need different fixes and look
      // identical from the server, which only sees the socket go away:
      //
      //   hidden + any code        -> the OS suspended the page
      //   visible + long silence   -> the link died quietly and the
      //                               server's ws_ping_timeout hung up
      //   visible + short silence  -> the connection was reset outright
      //
      // Breadcrumbs alone were not enough: they only ship attached to a
      // crash report, so a clean disconnect left no trace anywhere.
      const now = Date.now();
      lastCloseAt.current = now;
      debugLog.log({
        source: "ws",
        kind: "close",
        payload: {
          code: event.code,
          reason: event.reason || undefined,
          wasClean: event.wasClean,
          upSeconds: openedAt ? round1((now - openedAt) / 1000) : null,
          silentSeconds: lastInboundAt
            ? round1((now - lastInboundAt) / 1000)
            : null,
          visibility:
            typeof document !== "undefined"
              ? document.visibilityState
              : "unknown",
          online: typeof navigator !== "undefined" ? navigator.onLine : null,
        },
      });
      // Suppress the "offline" flash during the initial boot window:
      // until we've successfully opened a WS at least once, every
      // failed attempt stays in "connecting" state so the user sees
      // one stable indicator while Python is warming up. After the
      // first real connection, dropouts ARE meaningful and we
      // surface them as "disconnected" (red pill) so the user knows.
      const nextStatus = hasEverConnected.current
        ? "disconnected"
        : "connecting";
      if (hasEverConnected.current) {
        const disconnected = recordDisconnect();
        if (disconnected && (!gap.current?.open || disconnected.partial ||
            disconnected.session !== gap.current.session)) gap.current = disconnected;
        ++recoverySerial.current;
      }
      setConnection({ status: nextStatus });
      if (pingIntervalRef.current) {
        window.clearInterval(pingIntervalRef.current);
        pingIntervalRef.current = null;
      }
      socketRef.current = null;
      scheduleReconnect();
    });

    ws.addEventListener("error", () => {
      if (!isCurrent()) return;
      addBreadcrumb("ws", "error");
      // Same flash-suppression rationale as the ``close`` handler:
      // a pre-first-connection error stays "connecting" because we
      // ARE about to retry; only show "disconnected" once the
      // connection has been real at least once.
      const nextStatus = hasEverConnected.current
        ? "disconnected"
        : "connecting";
      setConnection({
        status: nextStatus,
        ...(hasEverConnected.current && !useAssistantStore.getState().connection.lastError
          ? { lastError: "WebSocket connection interrupted" } : {}),
      });
    });
  }, [handleEvent, setConnection]);

  useEffect(() => {
    closedByUser.current = false;
    hasEverConnected.current = false;
    let cancelled = false;
    // Show "connecting" immediately so the UI doesn't briefly flash
    // "offline" while the bootstrap gate is polling for the backend.
    // This also keeps the placeholder text honest during the initial
    // boot window (``npm run desktop`` starts the API and the UI in
    // parallel, so the UI is up well before Python finishes
    // importing the ML stack).
    setConnection({ status: "connecting" });
    // Inside a Tauri webview, gate the WS dial on the backend sidecar
    // being up. ``ensureBackendRunning`` resolves immediately in the
    // browser (where the user runs ``python -m app.web`` themselves)
    // and after a poll loop inside the desktop app where the Rust side
    // may need to spawn the venv first.
    //
    // Failure of the gate is **not** terminal: ``npm run desktop`` on
    // Windows spawns the backend via ``concurrently`` (the Tauri
    // sidecar is a no-op there), so the gate may time out even when
    // the backend is on its way up in a sibling terminal. Fall
    // through to ``connect()`` regardless; the WS close-event
    // reconnect loop keeps retrying every RECONNECT_DELAY_MS until
    // the backend answers.
    void desktop.ensureBackendRunning().then((result) => {
      if (cancelled) return;
      if (!result.ok) {
        setConnection({
          status: "connecting",
          lastError: result.error || null,
        });
      }
      connect();
    });
    return () => {
      cancelled = true;
      closedByUser.current = true;
      if (reconnectTimeoutRef.current !== null) {
        window.clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }
      if (pingIntervalRef.current !== null) {
        window.clearInterval(pingIntervalRef.current);
        pingIntervalRef.current = null;
      }
      if (toolClearTimerRef.current !== null) {
        window.clearTimeout(toolClearTimerRef.current);
        toolClearTimerRef.current = null;
      }
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [connect, setConnection]);

  const send = useCallback((cmd: WsClientCommand) => {
    const ws = socketRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      console.warn("WS not ready; dropping command", cmd);
      return;
    }
    ws.send(JSON.stringify(cmd));
  }, []);

  const sendBytes = useCallback((frame: Uint8Array) => {
    const ws = socketRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    ws.send(frame);
  }, []);

  useEffect(() => {
    const out = audioOutputRef.current;
    if (!out) return;
    out.setPlaybackDrainedListener(() => {
      send({ type: "playback_drained" });
      const current = useAssistantStore.getState();
      if (current.voiceMode === "speaking") {
        current.setVoiceMode("listening");
        playDone();
      }
    });
    out.setDeliveryListener((delivery_id, state) => {
      send({ type: "delivery_receipt", delivery_id, state });
    });
    return () => {
      out.setPlaybackDrainedListener(null);
      out.setDeliveryListener(null);
    };
  }, [send]);

  // Keep the server's per-client mute in sync with the persisted local
  // toggle. Fires whenever the toggle flips AND on every (re)connect
  // (the server forgets mute state across reconnects -- each socket is a
  // fresh client_id defaulting to unmuted -- so a persisted ``muted``
  // must be re-announced once the link is back up).
  const connectionStatus = useAssistantStore((s) => s.connection.status);
  const audioMuted = useAssistantStore((s) => s.audioMuted);
  useEffect(() => {
    if (connectionStatus !== "connected") return;
    send({ type: "audio_mute", muted: audioMuted });
  }, [connectionStatus, audioMuted, send]);

  // Re-route audio when the OS adds / removes devices (eg. plug in
  // headphones while the app is open). We keep the cached deviceId
  // around because the browser may reassign ids on re-enumeration;
  // if the previous device is gone the manager falls back to the
  // system default automatically.
  useEffect(() => {
    const out = audioOutputRef.current;
    if (!out) return;
    const stored = getStoredOutputDeviceId();
    if (stored) {
      void out.setSinkId(stored).catch(() => {
        /* sink missing — fall back to default */
      });
    }
    return onDeviceListChange(() => {
      const next = getStoredOutputDeviceId();
      if (next) {
        void out.setSinkId(next).catch(() => {
          /* ignore */
        });
      }
    });
  }, []);

  // Pre-warm the AudioContext on the first user gesture. Creating an
  // AudioContext blocks the main thread for 50-150 ms (sample-rate
  // negotiation, sink probing) and used to land on the very first
  // ``audio_start`` frame — which was almost always a short filler
  // ("Okay, okay,", "Let me see —"). The avatar's render loop
  // would stutter visibly during that one clip even though every
  // subsequent clip ran smooth. Doing the work eagerly here pays
  // the cost during a typed keystroke or a mouse click instead.
  // Browser autoplay policies require the gesture anyway, so this
  // also unlocks ``ctx.resume()`` for the first incoming clip.
  // Publish the manager instance + live lock state to the store so the
  // Settings "Enable sound" control can resume the context from a real
  // tap and reflect whether audio is actually unlocked.
  useEffect(() => {
    const out = audioOutputRef.current;
    if (!out) return;
    const store = useAssistantStore.getState();
    store.setAudioOutput(out);
    out.setStateListener((state) => {
      useAssistantStore.getState().setAudioUnlocked(state === "running");
    });
    return () => {
      out.setStateListener(null);
      useAssistantStore.getState().setAudioOutput(null);
    };
  }, []);

  useEffect(() => {
    const out = audioOutputRef.current;
    if (!out) return;
    // Resume on EVERY gesture, not just the first. iOS (and PWAs
    // especially) re-suspend the AudioContext whenever the app is
    // backgrounded or another app grabs the audio session (a YouTube
    // video, a phone call). A one-shot unlock leaves the context dead
    // after any such interruption, so TTS stays silent until a fresh
    // gesture. ``resume()`` is a cheap no-op once the context is already
    // running, and the 50-150 ms context-creation cost is still paid only
    // once (the first ``_ensureContext``).
    const unlock = () => {
      void out.resume().catch(() => {
        /* still locked — the next gesture retries */
      });
    };
    const events: (keyof WindowEventMap)[] = [
      "pointerdown",
      "keydown",
      "touchstart",
    ];
    for (const evt of events) {
      window.addEventListener(evt, unlock, { passive: true });
    }
    // On returning to the foreground, drop anything that was scheduled
    // before we left (so a stale backlog doesn't burst out) and re-unlock.
    // On leaving, release the keep-alive loop and the lipsync RAF, which
    // otherwise hold the audio endpoint and a 60 Hz wakeup open for as
    // long as the tab exists — the single biggest idle cost on a phone
    // that is not even showing the app.
    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        void out.onForeground().catch(() => {
          /* still locked — a gesture will retry */
        });
      } else {
        out.onBackground();
      }
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      for (const evt of events) {
        window.removeEventListener(evt, unlock);
      }
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return { send, sendBytes, audioOutput: audioOutputRef.current };
}
