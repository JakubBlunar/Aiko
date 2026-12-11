import { useEffect, useState, type FormEvent } from "react";

import { api } from "@/api";
import { formatDateTime, localMinuteDate } from "@/lib/time";
import type { CalendarAppointment } from "@/types";
import { Section } from "./SettingsSection";

const inputClass = "mt-1 block w-full min-w-0 rounded border border-white/20 bg-transparent px-2 py-1.5";
const buttonClass = "rounded border border-white/20 px-3 py-1.5 text-xs disabled:opacity-50";

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export function calendarMonthBounds(month: string) {
  const first = new Date(`${month}-01T00:00`);
  if (!Number.isFinite(first.getTime())) return null;
  const next = new Date(first);
  next.setMonth(next.getMonth() + 1, 1);
  next.setHours(0, 0, 0, 0);
  return [first.toISOString(), next.toISOString()] as const;
}

export function CalendarPanel() {
  const [month, setMonth] = useState(currentMonth);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ events: CalendarAppointment[]; has_more: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    const bounds = calendarMonthBounds(month);
    setResult(null);
    setError("");
    if (bounds) {
      void api.getCalendar(bounds[0], bounds[1], page).then((value) => {
        if (current) setResult(value);
      }).catch((reason) => { if (current) setError(String(reason)); });
    }
    return () => { current = false; };
  }, [month, page, revision]);

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const startText = String(fields.get("starts_at") ?? "");
    const start = localMinuteDate(startText);
    const end = localMinuteDate(String(fields.get("ends_at") ?? ""));
    if (!start || !end || end <= start) {
      setError("Choose valid local times with the end after the start.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.createAppointment({
        title: String(fields.get("title") ?? ""), notes: String(fields.get("notes") ?? ""),
        starts_at: start.toISOString(), ends_at: end.toISOString(),
      });
      form.reset();
      setMonth(startText.slice(0, 7));
      setPage(1);
      setRevision((n) => n + 1);
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  async function cancel(id: string) {
    setBusy(true);
    setError("");
    try {
      await api.cancelAppointment(id);
      setPage(1);
      setRevision((n) => n + 1);
    } catch (reason) { setError(String(reason)); }
    finally { setBusy(false); }
  }

  return <Section title="Local calendar">
    <form className="space-y-2 text-xs" onSubmit={(event) => void add(event)}>
      <label className="block">Appointment
        <input className={inputClass} name="title" maxLength={160} required />
      </label>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="min-w-0">Starts
          <input className={inputClass} name="starts_at" type="datetime-local" required />
        </label>
        <label className="min-w-0">Ends
          <input className={inputClass} name="ends_at" type="datetime-local" required />
        </label>
      </div>
      <label className="block">Notes (optional)
        <input className={inputClass} name="notes" maxLength={500} />
      </label>
      <button className={buttonClass} type="submit" disabled={busy}>Add appointment</button>
    </form>
    <div className="flex flex-wrap items-end gap-2 pt-3">
      <label className="text-xs">Appointments starting in
        <input className={inputClass} type="month" value={month}
          onChange={(event) => { setMonth(event.target.value); setPage(1); }} />
      </label>
      <button className={buttonClass} type="button" onClick={() => setRevision((n) => n + 1)}>Refresh</button>
    </div>
    {error && <p role="alert" className="text-xs text-rose-300">{error}</p>}
    {!result && month && !error && <p role="status" className="text-xs">Loading appointments…</p>}
    {result && (result.events.length ? (
      <ul className="divide-y divide-white/10">
        {result.events.map((item) => <li key={item.id} className="flex items-start gap-3 py-2 text-xs">
          <div className="min-w-0 flex-1 break-words">
            <p className="font-medium">{item.title}</p>
            <p className="text-ink-100/70">{formatDateTime(item.starts_at)} – {formatDateTime(item.ends_at)}</p>
            {item.notes && <p>{item.notes}</p>}
          </div>
          <button type="button" className="text-rose-300" disabled={busy}
            aria-label={`Cancel ${item.title}`} onClick={() => void cancel(item.id)}>Cancel</button>
        </li>)}
      </ul>
    ) : <p className="text-xs text-ink-100/60">No appointments on this page.</p>)}
    {(page > 1 || result?.has_more) && <div className="flex gap-2">
      <button className={buttonClass} disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
      <button className={buttonClass} disabled={!result?.has_more} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </Section>;
}
