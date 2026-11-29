import { useCallback, useState } from "react";
import { api } from "../../../api";
import { useAsyncResource } from "@/hooks/useAsyncResource";

export function KnowledgePanel() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const load = useCallback(() => api.listPublicKnowledge(query, offset), [query, offset]);
  const { data, loading, error } = useAsyncResource(load, { items: [], total: 0 });
  return (
    <section className="space-y-3 text-sm">
      <input aria-label="Search public knowledge" placeholder="Search claims, questions or sources"
        className="w-full rounded border border-white/10 bg-transparent p-2"
        value={query} onChange={event => { setQuery(event.target.value); setOffset(0); }} />
      {error && <p role="alert">{String(error)}</p>}
      {loading ? <p>Loading knowledge…</p> : <p>{data.total} findings</p>}
      {data.items.map(row => (
        <article className="space-y-1 border-b border-white/10 pb-2" key={row.id}>
          {row.question && <p className="text-ink-100/60">{row.question}</p>}
          <p>{row.claim}</p>
          <p className="text-xs">{[row.status, row.evidence, row.scope,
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
