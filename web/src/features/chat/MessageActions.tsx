import { useState } from "react";
import { api } from "@/api";
import { useAssistantStore } from "@/store";
import { useWorkStore } from "../tasks/useWorkStore";

export function MessageActions({
  backendId,
  content,
  isUser,
}: {
  backendId: number;
  content: string;
  isUser: boolean;
}): React.JSX.Element {
  const sessionKey = useAssistantStore((s) => s.sessionKey);
  const turnInProgress = useAssistantStore((s) => s.turnInProgress);
  const connected = useAssistantStore(
    (s) => s.connection.status === "connected",
  );
  const latestUserId = useAssistantStore((s) => {
    for (let i = s.messages.length - 1; i >= 0; i -= 1) {
      if (s.messages[i].role === "user") return s.messages[i].backendId;
    }
    return undefined;
  });
  const [edit, setEdit] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState<"delete" | "retry" | "work" | null>(null);
  const disabled = busy !== null || turnInProgress || !connected;

  async function act(action: "delete" | "retry", replacement?: string): Promise<void> {
    if (disabled) return;
    setBusy(action);
    try {
      if (action === "delete") {
        const result = await api.deleteChatMessage(sessionKey, backendId);
        const store = useAssistantStore.getState();
        if (store.sessionKey === result.session)
          store.removeMessages(result.message_ids);
      } else {
        await api.retryChatMessage(sessionKey, backendId, replacement);
        setEdit(null);
      }
      setConfirmDelete(false);
    } catch (err) {
      useAssistantStore
        .getState()
        .pushToast(
          "warning",
          `${action === "delete" ? "Could not delete message" : "Could not resend message"}: ${
            err instanceof Error ? err.message : String(err)
          }`,
        );
    } finally {
      setBusy(null);
    }
  }

  async function startWork() {
    if (busy || !connected) return;
    setBusy("work");
    try {
      const job = await api.startMessageWork(sessionKey, backendId);
      if (useAssistantStore.getState().sessionKey === sessionKey) useWorkStore.getState().show(job.task_id);
    } catch (e) {
      useAssistantStore.getState().pushToast("warning", e instanceof Error ? e.message : "Could not start work.");
    } finally { setBusy(null); }
  }

  const buttonClass =
    "rounded px-1.5 py-0.5 text-[10px] hover:bg-white/10 disabled:opacity-40 select-none";

  return (
    <span className="ml-2 inline-flex flex-wrap items-center gap-1">
      {confirmDelete ? (
        <>
          <span>Delete this message?</span>
          <button
            type="button"
            className={buttonClass}
            disabled={disabled}
            onClick={() => void act("delete")}
          >
            {busy === "delete" ? "Deleting..." : "Delete"}
          </button>
          <button
            type="button"
            className={buttonClass}
            disabled={busy !== null}
            onClick={() => setConfirmDelete(false)}
          >
            Cancel
          </button>
        </>
      ) : (
        <button
          type="button"
          className={buttonClass}
          disabled={disabled}
          onClick={() => setConfirmDelete(true)}
          title="Delete this message from the conversation"
        >
          Delete
        </button>
      )}
      {isUser && <button type="button" className={buttonClass} disabled={busy !== null || !connected}
        onClick={() => void startWork()}>{busy === "work" ? "Opening work…" : "Have her do this"}</button>}
      {isUser && latestUserId === backendId && (edit === null ? (
        <button type="button" className={buttonClass} disabled={disabled}
          onClick={() => setEdit(content)}>Edit latest</button>
      ) : <span className="flex flex-wrap items-center gap-1">
        <textarea autoFocus aria-label="Corrected message" value={edit}
          className="rounded bg-ink-900 p-2 text-sm text-ink-100" disabled={busy !== null}
          onChange={event => setEdit(event.target.value)} />
        <button type="button" className={buttonClass} disabled={disabled || !edit.trim()}
          onClick={() => void act("retry", edit)}>Save and resend</button>
        <button type="button" className={buttonClass} disabled={busy !== null}
          onClick={() => setEdit(null)}>Cancel edit</button>
      </span>)}
      {isUser && latestUserId === backendId && edit === null ? (
        <button
          type="button"
          className={buttonClass}
          disabled={disabled}
          onClick={() => void act("retry")}
          title="Replace Aiko's reply to this message. Your message and attachments stay unchanged."
        >
          {busy === "retry" ? "Resending..." : "Resend latest"}
        </button>
      ) : null}
    </span>
  );
}
