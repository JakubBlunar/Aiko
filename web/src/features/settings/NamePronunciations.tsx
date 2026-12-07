import { useEffect, useRef, useState } from "react";
import { api } from "@/api";

type Entries = Record<string, string>;
const field = "w-full rounded border border-white/15 bg-ink-950 px-2 py-1";
const button = "rounded border border-white/20 px-2 py-1 disabled:opacity-40";

export function SpellingEditor({ name: initialName, spoken: initialSpoken = "", sentence: initialSentence,
  onSaved, onClose, editing = false }: {
  name: string; spoken?: string; sentence: string; onSaved: (entries: Entries) => void;
  onClose: () => void; editing?: boolean;
}) {
  const [name, setName] = useState(initialName);
  const [spoken, setSpoken] = useState(initialSpoken);
  const [sentence, setSentence] = useState(initialSentence);
  const [clip, setClip] = useState("");
  const [heard, setHeard] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip); }, [clip]);
  function invalidate() { setClip(""); setHeard(false); setError(""); }
  async function preview() {
    invalidate();
    setBusy(true);
    const controller = new AbortController();
    request.current = controller;
    try {
      const blob = await api.previewPronunciation(name, spoken, sentence, controller.signal);
      if (!controller.signal.aborted) setClip(URL.createObjectURL(blob));
    } catch (e) { if (!controller.signal.aborted) setError(String(e)); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function save() {
    setBusy(true);
    try { onSaved(await api.savePronunciation(name, spoken)); }
    catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  return <fieldset disabled={busy} className="my-2 grid max-w-md gap-2 rounded border border-white/15 p-3 text-xs">
    <legend>Name pronunciation</legend>
    <label>Written name<input className={field} value={name} readOnly={editing} maxLength={80}
      onChange={e => { invalidate(); setName(e.target.value); }} /></label>
    <label>Spoken spelling<input className={field} value={spoken} maxLength={80}
      onChange={e => { invalidate(); setSpoken(e.target.value); }} /></label>
    <label>Preview sentence<textarea className={field} value={sentence} maxLength={600}
      onChange={e => { invalidate(); setSentence(e.target.value); }} /></label>
    <div className="flex flex-wrap gap-2">
      <button type="button" className={button} disabled={!name.trim() || !spoken.trim() || !sentence.trim()}
        onClick={() => void preview()}>Preview sentence</button>
      <button type="button" className={button} disabled={!heard}
        onClick={() => void save()}>Save pronunciation</button>
      <button type="button" className={button} onClick={onClose}>Cancel</button>
    </div>
    {clip && <audio src={clip} controls autoPlay aria-label="Pronunciation preview"
      onPlaying={() => setHeard(true)} />}
    {error && <p role="alert">{error}</p>}
  </fieldset>;
}

export function NamePronunciations() {
  const [entries, setEntries] = useState<Entries>({});
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.pronunciations().then(rows => { if (active) setEntries(rows); })
      .catch(e => { if (active) setError(String(e)); });
    return () => { active = false; };
  }, []);
  return <section className="mt-4 grid gap-2 text-xs" aria-label="Saved name pronunciations">
    <h3 className="font-medium">Name pronunciations</h3>
    {Object.entries(entries).map(([name, spoken]) =>
      <div key={name} className="flex items-center gap-2">
        <span>{name} · {spoken}</span>
        <button type="button" className={button} aria-label={`Edit ${name}`}
          onClick={() => setEditing(name)}>Edit</button>
        <button type="button" className={button} aria-label={`Remove ${name}`}
          onClick={async () => {
            try { setEntries(await api.removePronunciation(name)); setEditing(null); }
            catch (e) { setError(String(e)); }
          }}>Remove</button>
      </div>)}
    {editing === null ? <button type="button" className={button} onClick={() => setEditing("")}>
      Add a name</button> : <SpellingEditor key={editing} name={editing} spoken={entries[editing]}
        sentence={editing ? `I was talking to ${editing}.` : ""} editing={Boolean(editing)}
        onClose={() => setEditing(null)} onSaved={rows => { setEntries(rows); setEditing(null); }} />}
    {error && <p role="alert">{error}</p>}
  </section>;
}
