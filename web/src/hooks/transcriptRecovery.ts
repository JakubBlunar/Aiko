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
    const rows = await api.getMessages(gap.session, INITIAL_HISTORY_LIMIT);
    const store = useAssistantStore.getState();
    if (!current() || store.sessionKey !== gap.session || store.historyGeneration !== gap.generation) return;
    store.recoverMessages(mapRawMessages(rows), gap, confirmed, rows.length >= INITIAL_HISTORY_LIMIT);
    store.setHistoryHasMore(rows.length >= INITIAL_HISTORY_LIMIT);
  } catch (reason) {
    if (current()) useAssistantStore.getState().pushToast("warning", "Could not reload chat history: " + String(reason));
  }
}
