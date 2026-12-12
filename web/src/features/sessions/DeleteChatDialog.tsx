import { useEffect, useRef, useState } from "react";
import { api } from "@/api";

interface Props {
  session: string;
  title: string;
  activeOnly: boolean;
  onClose: () => void;
  onDeleted: (session: string, clearId: string) => void;
}

export function DeleteChatDialog({ session, title, activeOnly, onClose, onDeleted }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const [memories, setMemories] = useState(false);
  const [diary, setDiary] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    cancel.current?.focus();
    return () => { dialog?.close(); };
  }, []);

  async function download(markdown: boolean) {
    setBusy(true);
    setError("");
    try {
      const rows = await api.exportTranscript(session);
      const content = markdown
        ? rows.map(row => `## ${row.role} · ${row.created_at}\n\n${row.content}`).join("\n\n")
        : JSON.stringify(rows, null, 2);
      const url = URL.createObjectURL(new Blob([content], { type: markdown ? "text/markdown" : "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `chat-${session.replace(/[^\w-]/g, "_")}.${markdown ? "md" : "json"}`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function erase() {
    setBusy(true);
    setError("");
    try {
      const { deleted, clear_id } = await api.deleteSession(session, memories, diary, activeOnly);
      onDeleted(deleted, clear_id);
    } catch (e) { setError(String(e)); setBusy(false); }
  }

  return (
    <dialog ref={ref} aria-labelledby="delete-chat-title" onCancel={e => {
      e.preventDefault(); if (!busy) onClose();
    }} className="m-auto w-[min(26rem,92vw)] rounded-lg border border-white/15 bg-ink-900 p-5 text-sm text-ink-100 backdrop:bg-black/65">
      <h2 id="delete-chat-title" className="mb-3 break-words font-semibold">Delete chat “{title}”?</h2>
      <p>The transcript, its search results, summaries and daily outlines that quote it will be removed.</p>
      <fieldset disabled={busy} className="my-4 space-y-2">
        <legend className="mb-1 font-medium">Also remove</legend>
        <label className="flex items-start gap-2"><input type="checkbox" checked={memories}
          onChange={e => setMemories(e.target.checked)} /> Memories that cite messages in this chat</label>
        <label className="flex items-start gap-2"><input type="checkbox" checked={diary}
          onChange={e => setDiary(e.target.checked)} /> Diary entries that cite messages in this chat</label>
      </fieldset>
      <p className="text-xs text-ink-100/70">Other memories, diary entries, uploaded files and existing diagnostic logs stay on this device.</p>
      <div className="my-4 flex flex-wrap items-center gap-3">
        <span>Save a copy</span>
        <button disabled={busy} className="underline" onClick={() => void download(false)}>JSON</button>
        <button disabled={busy} className="underline" onClick={() => void download(true)}>Markdown</button>
      </div>
      {error && <p role="alert" className="mb-3 text-rose-200">{error}</p>}
      <div className="flex justify-end gap-3">
        <button ref={cancel} disabled={busy} onClick={onClose}>Cancel</button>
        <button disabled={busy} className="rounded bg-rose-900 px-3 py-2 text-white" onClick={() => void erase()}>Delete chat</button>
      </div>
    </dialog>
  );
}
