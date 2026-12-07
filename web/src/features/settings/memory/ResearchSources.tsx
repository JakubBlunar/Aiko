import type { Memory } from "../../../types";

function sourceHref(url: string): string | undefined {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? url : undefined;
  } catch {
    return undefined;
  }
}

export function ResearchSources({ metadata, citationLabel }: {
  metadata: Memory["metadata"];
  citationLabel?: string;
}) {
  const evidence = Array.isArray(metadata?.research_evidence) ? metadata.research_evidence : [];
  const urls = Array.isArray(metadata?.source_urls) ? metadata.source_urls
    : typeof metadata?.source_url === "string" ? [metadata.source_url] : [];
  const indices = metadata?.supporting_source_indices;
  const sources: Array<{ title: string; url: string; snippet: string }> = [];
  for (const [index, raw] of evidence.entries()) {
    if (!raw || typeof raw !== "object") continue;
    const item = raw as Record<string, unknown>;
    const title = typeof item.title === "string" ? item.title : "";
    const url = typeof item.url === "string" ? item.url : "";
    if (citationLabel && (!urls.includes(url) || !sourceHref(url)
        || (Array.isArray(indices) && !indices.includes(index)))) continue;
    const snippet = typeof item.snippet === "string" ? item.snippet : "";
    if (title || url || snippet) sources.push({ title, url, snippet });
  }
  for (const url of urls) {
    if (typeof url === "string" && url && (!citationLabel || sourceHref(url))
        && !sources.some((source) => source.url === url)) {
      sources.push({ title: "", url, snippet: "" });
    }
  }
  if (citationLabel && sources.length === 0) return null;
  return (
    <details className="mt-2 text-[11px] text-ink-100/65">
      <summary className="cursor-pointer">{citationLabel ?? "Research sources"} ({sources.length})</summary>
      <p className="mt-1">
        {evidence.length > 0 || metadata?.evidence_type === "search_excerpt"
          ? "Search excerpts only — not verified full pages."
          : "Saved source links; no search excerpts recorded."}
      </p>
      {sources.length === 0 ? <p>No source details recorded.</p> : (
        <ul className="mt-1 space-y-2">
          {sources.map((source, index) => {
            const href = sourceHref(source.url);
            return (
              <li key={index} className="break-words">
                {source.title ? <p className="font-medium">{source.title}</p> : null}
                {source.url ? (
                  href ? (
                    <a href={href} target="_blank" rel="noopener noreferrer" className="underline">
                      {source.url}
                    </a>
                  ) : <p>{source.url}</p>
                ) : null}
                {source.snippet ? (
                  <blockquote className="mt-0.5 whitespace-pre-wrap">{source.snippet}</blockquote>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </details>
  );
}

export function MemorySources({ metadata }: { metadata: Memory["metadata"] }) {
  const receipt = metadata?.fact_check_evidence;
  return <>
    <ResearchSources metadata={metadata} citationLabel="Research links" />
    {receipt && typeof receipt === "object" && !Array.isArray(receipt)
      ? <ResearchSources metadata={receipt as Record<string, unknown>} citationLabel="Fact-check citations" />
      : null}
  </>;
}
