import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "@/api";
import { formatDateTime, localMinuteDate } from "@/lib/time";
import type { Reminder, ReminderHistoryEntry, ReminderQuietHours, WaitingReminder } from "@/types";
import { Section } from "./SettingsSection";
import { SourceReader } from "./archive/ArchiveContent";

export function ReminderHistory({ history }: { history: ReminderHistoryEntry[] }) {
  const [source, setSource] = useState<number | null>(null);
  if (!history.length) return null;
  return (
    <details>
      <summary className="cursor-pointer text-xs text-ink-100/70">Recent reminder history</summary>
      <ul className="divide-y divide-white/10">
        {history.map((item) => (
          <li key={item.id} className="flex flex-wrap items-baseline gap-2 py-2 text-xs">
            <span className="min-w-0 flex-1 break-words">{item.text}</span>
            <span>{item.fired_at ? "Delivered" : "Cancelled"}</span>
            <time dateTime={item.fired_at ?? item.cancelled_at ?? undefined}>
              {formatDateTime(item.fired_at ?? item.cancelled_at ?? "")}
            </time>
            {item.message_id != null && (
              <button type="button" className="underline" onClick={() => setSource(item.message_id)}>
                Open message
              </button>
            )}
          </li>
        ))}
      </ul>
      {source != null && <SourceReader id={source} speaker="Reminder" onClose={() => setSource(null)} />}
    </details>
  );
}

export function RemindersPanel() {
  const [items, setItems] = useState<Reminder[]>([]);
  const [history, setHistory] = useState<ReminderHistoryEntry[]>([]);
  const [hours, setHours] = useState<ReminderQuietHours | null>(null);
  const [edit, setEdit] = useState<ReminderQuietHours | null>(null);
  const [waiting, setWaiting] = useState<WaitingReminder[]>([]);
  const request = useRef(0);
  const form = edit ?? hours;
  const [text, setText] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const version = ++request.current;
      const result = await api.getReminders();
      if (version !== request.current) return;
      setHours(result.quiet_hours ?? null);
      setWaiting(result.waiting ?? []);
      setItems(result.reminders);
      setHistory(result.history ?? []);
      setError("");
    } catch (reason) {
      setError(String(reason));
    }
  }

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  async function saveHours(event: FormEvent) {
    event.preventDefault();
    if (!edit) return;
    setBusy(true);
    try {
      const updated = await api.saveReminderQuietHours(edit);
      ++request.current;
      setHours(updated);
      setEdit(null);
      setError("");
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  async function acknowledge(id: number) {
    setBusy(true);
    try {
      await api.acknowledgeReminder(id);
      await refresh();
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const date = localMinuteDate(dueAt);
    if (!date || date.getTime() <= Date.now()) {
      setError("Choose a future local date and time.");
      return;
    }
    setBusy(true);
    try {
      await api.setReminder(text.trim(), date.toISOString());
      setText("");
      setDueAt("");
      await refresh();
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id: number) {
    setBusy(true);
    try {
      await api.cancelReminder(id);
      await refresh();
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Reminders">
      <form onSubmit={(event) => void add(event)} className="flex flex-wrap items-end gap-2">
        <label className="min-w-[12rem] flex-1 text-xs text-ink-100/70">
          Reminder
          <input
            className="mt-1 w-full rounded border border-white/20 bg-transparent px-2 py-1.5 text-ink-100"
            value={text} onChange={(event) => setText(event.target.value)}
            maxLength={500} required
          />
        </label>
        <label className="text-xs text-ink-100/70">
          Date and time
          <input
            type="datetime-local"
            className="mt-1 block rounded border border-white/20 bg-transparent px-2 py-1.5 text-ink-100"
            value={dueAt} onChange={(event) => setDueAt(event.target.value)} required
          />
        </label>
        <button
          type="submit" disabled={busy}
          className="rounded border border-white/20 px-3 py-1.5 text-xs text-ink-100 disabled:opacity-50"
        >
          Add
        </button>
      </form>
      {error ? <p role="alert" className="text-xs text-rose-300">{error}</p> : null}
      {items.length === 0 ? (
        <p className="text-xs text-ink-100/50">No pending reminders.</p>
      ) : (
        <ul className="divide-y divide-white/10">
          {items.map((item) => (
            <li key={item.id} className="flex items-center gap-3 py-2 text-xs">
              <span className="min-w-0 flex-1 break-words text-ink-100">{item.text}</span>
              <time className="shrink-0 font-mono text-ink-100/60" dateTime={item.due_at}>
                {formatDateTime(item.due_at)}
              </time>
              <button
                type="button" disabled={busy} onClick={() => void cancel(item.id)}
                className="shrink-0 text-rose-300 disabled:opacity-50"
              >
                Cancel
              </button>
            </li>
          ))}
        </ul>
      )}
      {form && <form onSubmit={saveHours} className="space-y-2 border-t border-white/10 py-2 text-xs">
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.enabled}
          onChange={e => setEdit({ ...form, enabled: e.target.checked })} />Reminder quiet hours</label>
        <p>During quiet hours on Aiko’s computer, reminders arrive silently and wait here for you.</p>
        <div className="flex flex-wrap items-end gap-3">
          {(["start", "end"] as const).map(key => <label key={key}>{key === "start" ? "From" : "Until"}
            <input type="time" required value={form[key]} className="block rounded bg-ink-900 p-1"
              onChange={e => setEdit({ ...form, [key]: e.target.value })} /></label>)}
          <button type="submit" className="rounded border border-white/20 px-2 py-1"
            disabled={busy || !edit}>Save quiet hours</button>
        </div>
      </form>}
      {waiting.length > 0 && <section aria-label="Waiting reminders" className="space-y-2 text-xs">
        <h4>Waiting from quiet hours</h4>
        {waiting.map(item => <div key={item.id} className="flex items-baseline gap-2">
          <span className="min-w-0 flex-1 break-words">{item.text}</span>
          <button type="button" className="underline" disabled={busy}
            onClick={() => void acknowledge(item.id)}>Mark seen</button>
        </div>)}
      </section>}
      <ReminderHistory history={history} />
    </Section>
  );
}
