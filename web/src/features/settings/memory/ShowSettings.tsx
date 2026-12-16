import { useState } from "react";
import { api } from "../../../api";

type Snapshot = Awaited<ReturnType<typeof api.showSources>>;
type Change = Parameters<typeof api.showSources>[0];

export function ShowSettings() {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [series, setSeries] = useState("");
  const [season, setSeason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const current = snapshot?.current;
  async function update(change?: Change) {
    setBusy(true);
    setError("");
    try {
      const result = await api.showSources(change);
      const pin = result.pins.find(item =>
        item.title.toLowerCase() === result.current?.title.toLowerCase());
      setSnapshot(result);
      setSeries(String(pin?.show ?? result.current?.suggested ?? ""));
      setSeason(String(result.current?.season ?? pin?.season ?? ""));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function supply(file: File, bookmark: number) {
    if (file.size > 500000) return setError("Choose subtitles smaller than 500 KB.");
    try {
      await update({ action: "lines", bookmark, data: await file.text() });
    } catch (e) { setError(String(e)); }
  }
  const link = "underline underline-offset-2";
  const input = "block w-full rounded border border-white/20 bg-transparent p-2";
  const valid = /^[1-9]\d{0,6}$/.test(series) && /^[1-9]\d{0,2}$/.test(season);
  return <details onToggle={event => {
    if (event.currentTarget.open && !busy) void update();
  }} className="space-y-2 border-y border-white/10 py-2">
    <summary className="cursor-pointer">Shows and episode sources</summary>
    <p className="text-xs">Tell Aiko which episode you’re watching in chat. You can also
      let her check an excerpt for a finished episode when you ask about it.
      This sends the series ID, season and episode number to{" "}
      <a className={link} href="https://www.tvmaze.com/" target="_blank" rel="noreferrer">TVmaze</a>{" "}
      (CC BY-SA). No account or API key needed.</p>
    <p className="text-xs">Automatic matching can send the anime title to TVmaze to find
      a series, then check seasons by ID. Aiko can ask which version or season you mean.
      Turning it off removes automatic matches and keeps manual ones.</p>
    {busy && <p role="status">Updating…</p>}
    {error && <p role="alert">{error}</p>}
    {snapshot && <fieldset disabled={busy} className="min-w-0 space-y-3">
      {!snapshot.network && <p>Online lookups are off. Conversation web search must be enabled.</p>}
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={snapshot.automatic}
          onChange={event => void update({
            action: event.target.checked ? "enable_auto" : "disable_auto",
          })} />
        Match anime automatically
      </label>
      {current?.bookmark ? <>
        <p className="break-words">{current.title} · {current.position}</p>
        <div className="grid grid-cols-2 gap-2">
          <label>TVmaze series ID<input className={input} inputMode="numeric"
            value={series} onChange={e => setSeries(e.target.value.trim())} /></label>
          <label>Season<input className={input} inputMode="numeric"
            disabled={current.season !== null}
            value={season} onChange={e => setSeason(e.target.value.trim())} /></label>
        </div>
        <p className="text-xs">Check the adaptation and episode numbering
          {valid && <> on <a className={link} target="_blank" rel="noreferrer"
            href={`https://www.tvmaze.com/shows/${series}`}>the series page</a></>}.
          TVmaze pages can contain spoilers. Leave unmatched editions unlinked.</p>
        <button type="button" className={link} disabled={!valid || !snapshot.network}
          onClick={() => void update({ action: "pin", bookmark: current.bookmark,
            show: Number(series), season: Number(season) })}>Allow this series and season</button>
        {current.minutes && <div className="space-y-1">
          <label className="block">Supply matching subtitles for this pause
            <input type="file" className="block w-full text-xs" accept=".srt,.vtt"
              onChange={e => {
                const file = e.target.files?.[0];
                if (file) void supply(file, current.bookmark);
                e.target.value = "";
              }} /></label>
          <p className="text-xs">Choose the same cut with no timing offset or previews.
            Aiko’s server keeps only two recent lines at most. Those lines can reach
            your chat model. The file stays out of document search.</p>
          {current.excerpt && <button type="button" className={link}
            onClick={() => void update({ action: "forget_lines" })}>Forget dialogue</button>}
        </div>}
      </> : <p>No current episode reported.</p>}
      {snapshot.pins.map(item => <div key={item.show} className="flex flex-wrap gap-2">
        <span className="min-w-0 break-words">{item.title} · #{item.show} · season {item.season}
          {item.automatic && " · automatic"}</span>
        <button type="button" className={link}
          onClick={() => void update({ action: "remove", show: item.show })}>Disconnect</button>
      </div>)}
      <button type="button" className={link}
        onClick={() => void update({ action: "clear" })}>
        Turn off matching, disconnect all and forget dialogue</button>
    </fieldset>}
  </details>;
}
