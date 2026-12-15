import { useState } from "react";
import { api } from "@/api";
import type { WorldItem } from "@/types";
import { useWorldStore } from "@/stores/useWorldStore";

function passages(item: WorldItem): string[] {
  return Array.isArray(item.state.chapters) ? item.state.chapters.filter(
    (part): part is string => typeof part === "string" && !!part.trim(),
  ) : [];
}

export function BookPassages({ item }: { item: WorldItem }) {
  const [original, edit] = useState<WorldItem | null>(null);
  if (item.state.library_book) return <span className="text-xs text-ink-100/70">
    Private library · {Number(item.state.progress)} of {Number(item.state.total)} passages read
  </span>;
  return original ? <Editor original={original} close={() => edit(null)} /> :
    <button className="text-xs underline" type="button" onClick={() => edit(item)}>
      Edit book text ({passages(item).length} passages)
    </button>;
}

function Editor({ original, close }: { original: WorldItem; close: () => void }) {
  const before = passages(original);
  const [parts, setParts] = useState(before.length ? before : [""]);
  const [unit, setUnit] = useState(String(original.state.text_unit ?? (before.length ? "chapter" : "passage")));
  const [credit, setCredit] = useState(() => Object.fromEntries(
    ["author", "source_url", "rights"].map(key => [key, String(original.state[key] ?? "")]),
  ));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    setBusy(true);
    setError("");
    const chapters = parts.map(p => p.trim()).filter(Boolean);
    const previous = Number(original.state.progress) || 0;
    const retained = previous <= chapters.length && previous <= before.length &&
      before.slice(0, previous).every((part, i) => part.trim() === chapters[i]);
    const progress = retained ? previous : 0;
    const state: Record<string, unknown> = { ...original.state, ...credit, chapters, text_unit: unit,
      title: original.state.title || original.name, progress, total: chapters.length };
    if (!retained || !before.length) {
      delete state.last_read_excerpt;
      delete state.last_read_at;
    }
    state.status = progress === 0 ? "unread" : progress === chapters.length ? "finished" : "reading";
    try {
      const result = await api.updateWorldItem(original.id, { state, expected_updated_at: original.updated_at });
      useWorldStore.getState().applyWorldPatch(result);
      close();
    } catch (e) {
      setError(String(e).includes("409") ? "This book changed. Cancel and reopen it to edit the latest text."
        : "Could not save the book text. Your edits are still here.");
    } finally { setBusy(false); }
  }
  return <fieldset disabled={busy} className="mt-2 space-y-2 text-xs">
    <legend>Book text</legend>
    <p>Aiko can read and quote these passages during idle life.</p>
    <label>Text unit <select value={unit} onChange={e => setUnit(e.target.value)}>
      <option value="chapter">Chapter</option><option value="passage">Passage</option>
    </select></label>
    {parts.map((part, i) => <label key={i} className="block">Passage {i + 1}
      <textarea className="block w-full rounded bg-black/40 p-2" value={part}
        onChange={e => setParts(parts.map((old,j) => i === j ? e.target.value : old))} />
    </label>)}
    <button type="button" className="underline" onClick={() => setParts([...parts, ""])}>Add passage</button>
    {Object.entries({author:"Author", source_url:"Source URL", rights:"Rights"}).map(([key,label]) =>
      <label key={key} className="block">{label} <input className="rounded bg-black/40 p-1"
        value={credit[key]} onChange={e => setCredit({...credit, [key]:e.target.value})} /></label>)}
    <div className="flex gap-3"><button type="button" onClick={() => void save()}>Save book text</button>
      <button type="button" onClick={close}>Cancel</button></div>
    {error && <p role="alert">{error}</p>}
  </fieldset>;
}
