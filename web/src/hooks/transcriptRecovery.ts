import { api, mapRawMessages } from "../api";
import { useAssistantStore } from "../store";
import type { InterruptedChat } from "../stores/slices/recoveredTail";
import { INITIAL_HISTORY_LIMIT } from "./useSessionHistory";

export function recordDisconnect(): InterruptedChat | null {
  const store = useAssistantStore.getState();
  if (!store.sessionKey) return null;
  const open = store.turnInProgress || !!store.streamingDraft;
  const partial = store.streamingDraft?.id;
  if (partial) store.finishAssistantBubble("Connection lost during this reply.");
  if (open) {
    store.setTurnInProgress(false);
    store.setStatus("");
    store.clearToolActivity();
  }
  return {
    session: store.sessionKey, generation: store.historyGeneration, open, partial,
    lastSaved: store.messages.reduce((max, row) => Math.max(max, row.backendId ?? 0), 0),
    user: [...store.messages].reverse().find(row => row.role === "user")?.id,
  };
}

export async function recoverTranscript(gap: InterruptedChat, current: () => boolean, confirmed?: number) {
  try {
    const incremental = gap.epoch !== undefined && gap.open && gap.lastSaved > 0;
    let cursor = incremental ? gap.lastSaved : undefined;
    const saved: ReturnType<typeof mapRawMessages> = [];
    while (true) {
      const rows = await api.getMessages(gap.session, INITIAL_HISTORY_LIMIT, undefined, cursor);
      const store = useAssistantStore.getState();
      if (!current() || store.sessionKey !== gap.session || store.historyGeneration !== gap.generation) return;
      saved.push(...mapRawMessages(rows));
      if (cursor === undefined || rows.length < INITIAL_HISTORY_LIMIT) break;
      const next = rows[rows.length - 1].id;
      if (next == null || next <= cursor) throw new Error("Chat history cursor did not advance.");
      cursor = next;
    }
    const store = useAssistantStore.getState();
    if (incremental) {
      const prefix = store.messages.filter(row => row.backendId != null && row.backendId <= gap.lastSaved);
      store.recoverMessages([...prefix, ...saved], gap, confirmed);
    } else {
      store.recoverMessages(saved, gap, confirmed, saved.length >= INITIAL_HISTORY_LIMIT);
      store.setHistoryHasMore(saved.length >= INITIAL_HISTORY_LIMIT);
    }
  } catch (reason) {
    if (current()) useAssistantStore.getState().pushToast("warning", "Could not reload chat history: " + String(reason));
  }
}
