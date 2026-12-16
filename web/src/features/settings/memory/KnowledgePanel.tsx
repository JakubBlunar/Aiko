import { useEffect, useState } from "react";
import { api } from "../../../api";
import type { AssistantSettings } from "../../../types";
import { MuseumSettings } from "./MuseumSettings";
import { MusicSettings } from "./MusicSettings";
import { ShowSettings } from "./ShowSettings";

export function KnowledgePanel() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Awaited<ReturnType<typeof api.listPublicKnowledge>>>({
    items: [], total: 0,
  });
  const [search, setSearch] = useState<AssistantSettings["search"]>();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [listError, setListError] = useState("");
  useEffect(() => {
    let active = true;
    api.getSettings().then(settings => { if (active) setSearch(settings.search); })
      .catch(err => { if (active) setError(String(err)); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    api.listPublicKnowledge(query, offset)
      .then(result => { if (active) { setData(result); setListError(""); } })
      .catch(err => { if (active) { setData({ items: [], total: 0 }); setListError(String(err)); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [query, offset]);
  async function changeMusic(contact: string) {
    setError("");
    setSaving(true);
    try {
      await api.patchSettings({ search: { musicbrainz_contact: contact } });
      setSearch(previous => previous && { ...previous, musicbrainz_enabled: Boolean(contact) });
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  }
  async function changeSaving(enabled: boolean, key: "save_brain_searches" | "wikidata_enabled" | "art_enabled" | "art_images_enabled" = "save_brain_searches") {
    setError("");
    setSaving(true);
    try {
      await api.patchSettings({ search: { [key]: enabled } });
      setSearch(previous => previous && { ...previous, [key]: enabled });
    } catch (err) {
      setError(String(err));
    } finally {
      setSaving(false);
    }
  }
  const usage = search?.langsearch_usage;
  return (
    <section className="space-y-3 text-sm">
      {search && <label className="flex items-center gap-2">
        <input type="checkbox" checked={search.save_brain_searches} disabled={saving}
          onChange={event => void changeSaving(event.target.checked)} />
        Save supported answers from conversation searches
      </label>}
      {search && <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={search.wikidata_enabled === true}
          disabled={saving} onChange={event => void changeSaving(event.target.checked, "wikidata_enabled")} />
        <span>Check Wikidata for public credits and relationships
          <span className="block text-xs">Sends the public subject to Wikidata after privacy checks.
            If there’s no clear match, the usual search provider handles the question.
            A credit alone tells Aiko nothing about how a piece sounds.</span>
        </span>
      </label>}
      {search && <MuseumSettings enabled={search.art_enabled === true}
        images={search.art_images_enabled === true}
        onImages={enabled => void changeSaving(enabled, "art_images_enabled")}
        saving={saving} onChange={enabled => void changeSaving(enabled, "art_enabled")} />}
      {search && <MusicSettings enabled={search.musicbrainz_enabled === true}
        saving={saving} onChange={contact => void changeMusic(contact)} />}
      <ShowSettings />
      {search?.provider === "langsearch" && usage && <p className="text-xs">
        LangSearch · {usage.observed_tokens.toLocaleString()} tokens observed by Aiko this UTC day
        {usage.retry_at && ` · ${usage.limit_reason} until ${new Date(usage.retry_at * 1000).toLocaleString()}`}
      </p>}
      <input aria-label="Search public knowledge" placeholder="Search claims, questions or sources"
        className="w-full rounded border border-white/10 bg-transparent p-2"
        value={query} onChange={event => { setQuery(event.target.value); setOffset(0); }} />
      {(error || listError) && <p role="alert">{error || listError}</p>}
      {loading ? <p>Loading knowledge…</p> : <p>{data.total} findings</p>}
      {data.items.map(row => (
        <article className="space-y-1 border-b border-white/10 pb-2" key={row.id}>
          {row.question && <p className="text-ink-100/60">{row.question}</p>}
          <p>{row.claim}</p>
          <p className="text-xs">{[row.status, row.evidence, row.scope, row.region, row.version,
            row.as_of && `as of ${row.as_of}`, row.retrieved && `retrieved ${row.retrieved.slice(0, 10)}`]
            .filter(Boolean).join(" · ")}</p>
          {row.passage && <blockquote>{row.passage}</blockquote>}
          {row.sources.map(url => <a key={url} className="block break-all underline" href={url}
            target="_blank" rel="noreferrer">{url}</a>)}
        </article>
      ))}
      {offset > 0 && <button onClick={() => setOffset(offset - 30)}>Previous</button>}
      {offset + 30 < data.total && <button onClick={() => setOffset(offset + 30)}>Next</button>}
    </section>
  );
}
