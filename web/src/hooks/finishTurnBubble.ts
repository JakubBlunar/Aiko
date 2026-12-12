import type { useAssistantStore } from "../store";
import type { WsServerEvent } from "../types";

type TurnDone = Extract<WsServerEvent, { type: "turn_done" }>;

export function attachTurnGesture(
  store: ReturnType<typeof useAssistantStore.getState>,
  evt: Extract<WsServerEvent, { type: "avatar_touch" }>,
) {
  if (!evt.kind) return;
  // A quiet reply has no token event to open the draft. Debug and
  // proactive touches are unscoped and keep their previous behavior.
  if (evt.session !== undefined && !store.streamingDraft) store.appendAssistantBubble();
  store.appendGestureToCurrentTurn({
    kind: String(evt.kind),
    label: evt.label != null ? String(evt.label) : undefined,
    emoji: evt.emoji != null ? String(evt.emoji) : undefined,
  });
}

export function finishTurnBubble(store: ReturnType<typeof useAssistantStore.getState>, evt: TurnDone, stampReply = true) {
  store.finishAssistantBubble();
  if (typeof evt.metrics?.user_message_id === "number") {
    store.stampUserBackendId(evt.metrics.user_message_id);
  }
  const messageId = evt.assistant_message_id;
  if (stampReply) store.stampAssistantBackendId(messageId);
  if (evt.delivery_id && typeof messageId === "number" && Number.isInteger(messageId)) {
    return { messageId, deliveryId: evt.delivery_id };
  }
}
