import type { AttachmentRef, WsClientCommand } from "@/types";

export type PendingSend = Extract<WsClientCommand, { type: "chat" }> & {
  session: string;
  client_send_id: string;
};
const cache = new Map<string, PendingSend[]>();
const watchers = new Set<() => void>();
const empty: PendingSend[] = [];

export function pendingSends(session: string): PendingSend[] {
  if (!session) return empty;
  if (!cache.has(session)) {
    let rows = empty;
    try {
      const loaded = JSON.parse(sessionStorage.getItem("aiko.pending-sends:" + session) ?? "[]");
      if (Array.isArray(loaded)) rows = loaded.filter(item => item?.session === session &&
        item.type === "chat" && typeof item.client_send_id === "string" && typeof item.text === "string");
    } catch { /* The in-memory copy still works when storage is unavailable. */ }
    cache.set(session, rows);
  }
  return cache.get(session)!;
}

function update(session: string, rows: PendingSend[]) {
  cache.set(session, rows);
  try {
    const key = "aiko.pending-sends:" + session;
    if (rows.length) sessionStorage.setItem(key, JSON.stringify(rows));
    else sessionStorage.removeItem(key);
  } catch { /* Keep unsaved sends available in the open window. */ }
  for (const listener of watchers) listener();
}

export function watchPending(listener: () => void) {
  watchers.add(listener);
  return () => { watchers.delete(listener); };
}

export function retainSend(session: string, text: string, attachments: AttachmentRef[]): PendingSend {
  const request: PendingSend = {
    type: "chat", session, text, client_send_id: crypto.getRandomValues(new Uint32Array(4)).join("-"),
    ...(attachments.length ? { attachments: [...attachments] } : {}),
  };
  update(session, [...pendingSends(session), request]);
  return request;
}

export function confirmSend(session: string, id: string) {
  const rows = pendingSends(session);
  if (rows.some(row => row.client_send_id === id)) update(session, rows.filter(row => row.client_send_id !== id));
}
