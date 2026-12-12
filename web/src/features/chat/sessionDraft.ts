import type { AttachmentRef } from "@/types";

interface SessionDraft {
  text: string;
  attachments: AttachmentRef[];
  waitingFor?: string;
  // A submitted attachment may already be referenced by a saved message.
  submittedPaths: string[];
  uploading: number;
  error: string | null;
}

const blank: SessionDraft = { text: "", attachments: [], submittedPaths: [], uploading: 0, error: null };
const drafts = new Map<string, SessionDraft>();
const listeners = new Set<() => void>();

export function watchDrafts(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function sessionDraft(session: string): SessionDraft {
  if (!session) return blank;
  if (!drafts.has(session)) {
    let draft = blank;
    try {
      const row = JSON.parse(sessionStorage.getItem("aiko.draft:" + session) ?? "null");
      if (row && typeof row.text === "string" && Array.isArray(row.attachments)) {
        draft = { ...blank, text: row.text, attachments: row.attachments,
          waitingFor: row.waitingFor, submittedPaths: row.submittedPaths ?? [] };
      }
    } catch { /* Continue with an in-memory draft if storage is unavailable. */ }
    drafts.set(session, draft);
  }
  return drafts.get(session)!;
}

export function updateDraft(session: string, patch: Partial<SessionDraft>) {
  if (!session) return;
  const previous = sessionDraft(session);
  const updated = { ...previous, ...patch };
  if ("text" in patch || "attachments" in patch) updated.waitingFor = undefined;
  drafts.set(session, updated);
  if ("text" in patch || "attachments" in patch || "waitingFor" in patch) {
    const { text, attachments, waitingFor, submittedPaths } = updated;
    try {
      if (text || attachments.length || waitingFor) {
        sessionStorage.setItem("aiko.draft:" + session, JSON.stringify({ text, attachments, waitingFor, submittedPaths }));
      } else sessionStorage.removeItem("aiko.draft:" + session);
    } catch { /* Keep the draft available in this tab. */ }
  }
  for (const listener of listeners) listener();
}

export function draftSent(session: string, id: string) {
  const draft = sessionDraft(session);
  updateDraft(session, { waitingFor: id, submittedPaths: draft.attachments.map(a => a.rel_path) });
}

export function confirmDraft(session: string, id: string) {
  if (sessionDraft(session).waitingFor === id) updateDraft(session, { ...blank });
}
