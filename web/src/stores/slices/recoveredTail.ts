import type { ChatMessage } from "../../types";

export interface InterruptedChat {
  session: string;
  generation: number;
  lastSaved: number;
  partial?: string;
  user?: string;
  open: boolean;
  epoch?: number;
}

// A saved user row can arrive over HTTP before its WebSocket acknowledgement.
// Consume each match once so deliberate repetitions still appear separately.
export function mergeRecoveredTail(current: ChatMessage[], saved: ChatMessage[],
  gap: InterruptedChat, confirmed?: number, fullPage = false): ChatMessage[] {
  const savedIds = new Set(saved.map(row => row.backendId));
  const localById = new Map(current.filter(row => row.backendId != null).map(row => [row.backendId, row]));
  const matched = new Set<string>();
  const user = current.find(row => row.id === gap.user);
  let interruptedOwner = user?.backendId;
  const recent = saved.map(row => {
    let local = localById.get(row.backendId);
    if (!local && row.role === "user" && (row.backendId ?? 0) > gap.lastSaved) {
      local = current.find(candidate => candidate.backendId == null && candidate.role === "user" &&
        !matched.has(candidate.id) && (row.clientSendId ? row.clientSendId === candidate.clientSendId :
          !candidate.clientSendId && candidate.content === row.content));
    }
    if (!local) return row;
    matched.add(local.id);
    if (local.id === gap.user) interruptedOwner = row.backendId;
    return { ...local, ...row, id: local.id, failure: undefined, streaming: false };
  });
  const first = saved[0]?.backendId;
  const last = saved[saved.length - 1]?.backendId;
  const ownerIndex = recent.findIndex(row => row.backendId === interruptedOwner && interruptedOwner != null);
  let replaced = confirmed != null && savedIds.has(confirmed);
  const partialText = current.find(row => row.id === gap.partial)?.content.trim();
  if (!replaced && ownerIndex >= 0 && partialText) {
    for (const row of recent.slice(ownerIndex + 1)) {
      if (row.role === "user") break;
      if (row.role === "assistant" && !row.kind && (row.backendId ?? 0) > gap.lastSaved &&
          row.content.startsWith(partialText)) {
        replaced = true;
        break;
      }
    }
  }
  const older = fullPage ? current.filter(row => row.backendId != null && first != null && row.backendId < first) : [];
  const local = current.filter(row => !matched.has(row.id) && !savedIds.has(row.backendId) &&
    !(replaced && row.id === gap.partial) &&
    (row.backendId == null || row.backendId > Math.max(last ?? 0, gap.lastSaved)));
  const partial = local.findIndex(row => row.id === gap.partial);
  if (partial >= 0 && ownerIndex >= 0) recent.splice(ownerIndex + 1, 0, ...local.splice(partial, 1));
  return [...older, ...recent, ...local];
}
