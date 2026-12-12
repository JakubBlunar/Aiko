import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { Memory } from "../../types";
import { MemoryTab } from "./MemoryTab";

function renderMemory(metadata?: Memory["metadata"]) {
  const action = vi.fn();
  const draft = { content: "", kind: "fact", salience: 0.5 };
  const item: Memory = {
    id: 8, content: "Fictional orchard note", kind: "fact", salience: 0.8, metadata,
    source_session: null, source_message_id: null, created_at: "2026-01-03T08:00:00Z",
    last_used_at: null, use_count: 0, pinned: false,
  };
  return renderToStaticMarkup(<MemoryTab
    view={{ items: [item], total: 1, cap: 0, page: 0, pageSize: 20, query: "",
      kindFilter: null, tierFilter: null, order: "recent", counts: null }}
    enabled busy={false} error={null} pageCount={1} rangeLabel="1 of 1" editingId={null}
    draft={draft} setDraft={action} newOpen={false} setNewOpen={action}
    newDraft={draft} setNewDraft={action} search="" onSetSearch={action}
    onSetKindFilter={action} onSetTierFilter={action} onSetOrder={action} onSetPage={action}
    onRefresh={action} onStartEdit={action} onCancelEdit={action} onSaveEdit={action}
    onPin={action} onArchive={action} onDelete={action} onCreate={action}
  />);
}

describe("sources on a memory row", () => {
  it("distinguishes the original research link from the fact-checker's cited excerpt", () => {
    const url = "https://example.org/handbook";
    const html = renderMemory({
      source_url: "https://example.org/original",
      fact_check_evidence: { source_urls: [url], supporting_source_indices: [1],
        research_evidence: [
          { title: "Unrelated excerpt", url, snippet: "A different orchard." },
          { title: "Orchard handbook", url, snippet: "The variety blooms in spring." },
        ], available_source_urls: ["https://example.org/uncited", url] },
    });
    expect(html).toContain("Research links (1)");
    expect(html).toContain('href="https://example.org/original"');
    expect(html).toContain("Fact-check citations (1)");
    expect(html).toContain('href="https://example.org/handbook"');
    expect(html).toContain("The variety blooms in spring.");
    expect(html).not.toContain("Unrelated excerpt");
    expect(html).not.toContain("https://example.org/uncited");
  });

  it("omits unlinked, unattributed and malformed evidence", () => {
    for (const metadata of [undefined, { fact_check_evidence: "old" },
      { source_urls: ["javascript:alert(1)", 4], fact_check_evidence: {
        research_evidence: [{ url: "https://example.org/uncited", snippet: "Search hit" }],
        supporting_source_indices: [], source_urls: [] } }]) {
      const html = renderMemory(metadata);
      expect(html).not.toMatch(/Research links|Fact-check citations|Search hit|javascript:alert/);
    }
  });
});
