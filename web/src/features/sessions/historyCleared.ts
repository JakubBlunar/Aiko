import { useAssistantStore } from "@/store";

// The initiating window can receive the same receipt over HTTP and WebSocket in either order.
const recentReceipts: string[] = [];

export function applyHistoryCleared(session: string, receipt?: string) {
  if (receipt) {
    if (recentReceipts.includes(receipt)) return;
    recentReceipts.push(receipt);
    if (recentReceipts.length > 64) recentReceipts.shift();
  }
  const store = useAssistantStore.getState();
  if (store.sessionKey !== session) return;
  store.clearMessages();
  store.setHistoryHasMore(false);
  store.pushSystemMessage("History cleared.");
}
