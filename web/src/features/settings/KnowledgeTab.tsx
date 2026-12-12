import { useState } from "react";
import type { useDocumentsController } from "./hooks/useDocumentsController";
import { Section } from "./SettingsSection";

export interface KnowledgeTabProps extends ReturnType<typeof useDocumentsController> {
  onGoToMemory: () => void;
}

/**
 * The "Knowledge" settings tab: RAG document upload/list plus a pointer to
 * the dedicated Memory tab. Extracted from SettingsDrawer (phase 4c).
 */
export function KnowledgeTab({
  documents,
  documentsError,
  documentsBusy,
  documentFileRef, pending, coverage, onPreviewDocument, onCancelPreview,
  onUploadDocument,
  onDeleteDocument,
  onGoToMemory,
}: KnowledgeTabProps) {
  const [removeId, setRemoveId] = useState<string | null>(null);
  const matches = documents.filter(doc =>
    doc.title.toLowerCase() === pending?.preview.title.toLowerCase(),
  );
  return (
    <>
      <Section title="Documents (RAG)">
        <p className="text-[11px] text-ink-100/50">
          Choose a text, Markdown or PDF file to preview it before adding it to Aiko’s knowledge.
        </p>
        {documentsError ? (
          <div className="rounded-md border border-rose-400/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {documentsError}
          </div>
        ) : null}
        <div className="flex items-center gap-2">
          <input
            ref={documentFileRef}
            aria-label="Preview a document"
            type="file"
            accept=".md,.markdown,.txt,.pdf"
            disabled={documentsBusy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void onPreviewDocument(f);
            }}
            className="block w-full text-xs text-ink-100/70 file:mr-3 file:rounded file:border file:border-white/10 file:bg-white/5 file:px-2 file:py-1 file:text-xs file:text-ink-100"
          />
        </div>
        {coverage && <p role="status" className="text-xs">{coverage}</p>}
        {pending && (
          <fieldset disabled={documentsBusy} className="space-y-2 rounded border border-white/15 p-3 text-xs">
            <legend>Preview of {pending.file.name}</legend>
            <p className="max-h-32 overflow-auto whitespace-pre-wrap break-words">{pending.preview.first_chunk}</p>
            <p>{pending.preview.extracted_chunks} chunks available to index.</p>
            {pending.preview.unreadable_pages > 0 && <p>Pages without readable text: {pending.preview.unreadable_pages}.</p>}
            {matches.length > 0 && <p>Choose the copy to replace, or keep both.</p>}
            <div className="flex flex-wrap gap-2">
              {matches.map(doc => (
                <button key={doc.document_id} className="rounded border px-2 py-1" type="button"
                  onClick={() => void onUploadDocument(doc.document_id)}>
                  Replace {doc.title} · {new Date(doc.created_at).toLocaleString()} · {doc.document_id.slice(-8)}
                </button>
              ))}
              <button type="button" className="rounded border px-2 py-1"
                onClick={() => void onUploadDocument(undefined, matches.length > 0)}>
                {matches.length ? "Keep both" : "Index document"}
              </button>
              <button type="button" onClick={onCancelPreview}>Cancel preview</button>
            </div>
          </fieldset>
        )}
        {documents.length === 0 ? (
          <p className="rounded-md border border-white/5 bg-white/[0.02] px-3 py-2 text-xs text-ink-100/50">
            No documents uploaded yet.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {documents.map((doc) => (
              <li
                key={doc.document_id}
                className="flex items-start justify-between gap-2 rounded-md border border-white/5 bg-white/[0.03] px-3 py-2 text-xs text-ink-100/80"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{doc.title}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] uppercase tracking-wide text-ink-100/40">
                    <span>{doc.chunk_count} chunks</span>
                    <span>Indexed {new Date(doc.created_at).toLocaleString()}</span>
                    <span className="font-mono">{doc.document_id}</span>
                  </div>
                </div>
                {removeId === doc.document_id ? (
                  <div className="space-y-1">
                    <p>Remove this source file and its indexed chunks?</p>
                    <button type="button" disabled={documentsBusy} className="mr-3 underline"
                      onClick={() => { setRemoveId(null); void onDeleteDocument(doc.document_id); }}>
                      Confirm removal
                    </button>
                    <button type="button" onClick={() => setRemoveId(null)}>Cancel</button>
                  </div>
                ) : <button
                  type="button"
                  disabled={documentsBusy}
                  onClick={() => setRemoveId(doc.document_id)}
                  className="shrink-0 rounded border border-white/10 px-2 py-0.5 text-[11px] text-ink-100/60 hover:border-rose-400/60 hover:text-rose-200"
                  aria-label={`Remove document ${doc.title}`}
                >
                  remove
                </button>}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Long-term memories">
        <p className="text-[11px] text-ink-100/50">
          Memories live in their own tab. Switch to{" "}
          <button
            type="button"
            onClick={onGoToMemory}
            className="underline decoration-dotted underline-offset-2 hover:text-ink-100"
          >
            Memory
          </button>{" "}
          to inspect, edit, pin, or add memories.
        </p>
      </Section>
    </>
  );
}
