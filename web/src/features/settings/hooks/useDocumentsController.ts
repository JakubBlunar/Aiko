import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api";
import type { RagDocument } from "@/types";

/**
 * Owns the RAG documents state + REST handlers for the SettingsDrawer's
 * Knowledge tab: the document list, upload / delete actions, the file
 * input ref (cleared after a successful upload), and the load-once-on-open
 * effect. Extracted (phase 4c).
 */
export function useDocumentsController(open: boolean) {
  const [documents, setDocuments] = useState<RagDocument[]>([]);
  const [documentsBusy, setDocumentsBusy] = useState(false);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [documentsLoaded, setDocumentsLoaded] = useState(false);
  const documentFileRef = useRef<HTMLInputElement | null>(null);

  const [pending, setPending] = useState<{
    file: File; preview: Awaited<ReturnType<typeof api.previewDocument>>;
  } | null>(null);
  const [coverage, setCoverage] = useState("");

  const refreshDocuments = useCallback(async () => {
    setDocumentsBusy(true);
    setDocumentsError(null);
    try {
      const res = await api.listDocuments();
      setDocuments(res.documents);
      setDocumentsLoaded(true);
    } catch (err) {
      setDocumentsError(String(err));
    } finally {
      setDocumentsBusy(false);
    }
  }, []);

  useEffect(() => {
    if (open && !documentsLoaded) {
      void refreshDocuments();
    }
  }, [open, documentsLoaded, refreshDocuments]);

  const onPreviewDocument = async (file: File) => {
    setPending(null);
    setCoverage("");
    setDocumentsBusy(true);
    setDocumentsError(null);
    try {
      const preview = await api.previewDocument(file);
      setDocuments(preview.documents);
      setPending({ file, preview });
    } catch (err) {
      setDocumentsError(String(err));
    } finally {
      setDocumentsBusy(false);
      if (documentFileRef.current) documentFileRef.current.value = "";
    }
  };

  const onUploadDocument = async (replaceId?: string, keepBoth = false) => {
    if (!pending) return;
    setDocumentsBusy(true);
    setDocumentsError(null);
    try {
      const result = await api.uploadDocument(pending.file, replaceId, keepBoth);
      setDocuments(result.documents);
      const doc = result.document;
      const skipped = doc.unreadable_pages ? ` Pages without readable text: ${doc.unreadable_pages}.` : "";
      setCoverage(`${doc.title}: indexed ${doc.chunk_count} of ${doc.extracted_chunks} chunks.${skipped}`);
      setPending(null);
    } catch (err) {
      setDocumentsError(String(err));
    } finally {
      setDocumentsBusy(false);
    }
  };

  const onDeleteDocument = async (document_id: string) => {
    setDocumentsBusy(true);
    setDocumentsError(null);
    try {
      const result = await api.deleteDocument(document_id);
      setDocuments(result.documents);
    } catch (err) {
      setDocumentsError(String(err));
    } finally {
      setDocumentsBusy(false);
    }
  };

  return {
    documents,
    documentsBusy,
    documentsError,
    documentFileRef,
    pending, coverage, onPreviewDocument, onCancelPreview: () => setPending(null),
    onUploadDocument,
    onDeleteDocument,
  };
}
