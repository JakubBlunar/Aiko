"""User-uploaded document ingestion pipeline.

Accepts ``.md``, ``.txt``, and ``.pdf`` files; chunks them into ~1k char
windows with light overlap; embeds each chunk through the shared
:class:`Embedder`; and stores the embeddings in the ``documents`` LanceDB
table via :class:`RagStore`.

Surface area is narrow on purpose: one ``ingest()`` entry point, plus
``list_documents()`` / ``delete_document()`` / ``ensure_storage_dir()``.
The web layer (``app/web/server.py``) wraps these in REST endpoints.

Original document files are persisted under ``data/documents/<doc_id>/``
so we can support re-indexing on embedding-model swap (Phase C wipes the
RagStore tables when the dim changes; documents are then rebuilt on demand
from the source files).
"""
from __future__ import annotations

import hashlib
import logging
import re
import shutil
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Iterable
from app.core.infra import timephrase

if TYPE_CHECKING:
    from app.core.rag.rag_store import RagStore
    from app.llm.embedder import Embedder


log = logging.getLogger("app.document_ingestor")


SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf"}

# Tunable. ~1k chars per chunk strikes a balance between embedding quality
# (longer = more context per vector) and retrieval granularity (shorter =
# higher chance an irrelevant paragraph isn't surfaced).
_CHUNK_SIZE = 1000
_CHUNK_OVERLAP = 120


@dataclass(slots=True)
class IngestResult:
    document_id: str
    title: str
    chunk_count: int
    bytes_indexed: int
    extracted_chunks: int
    unreadable_pages: int


class DocumentIngestor:
    def __init__(
        self,
        rag: "RagStore",
        embedder: "Embedder",
        *,
        storage_root: Path,
    ) -> None:
        self._rag = rag
        self._embedder = embedder
        self._storage = Path(storage_root)
        self._storage.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        for marker in self._storage.glob(".writing-doc_*"):
            document_id = marker.name.removeprefix(".writing-")
            source = self._storage / document_id
            if source.is_dir() and not self._rag.has_document(document_id):
                shutil.rmtree(source)
            marker.unlink()
        # A stopped process may leave a source parked during a vector transaction.
        for backup in self._storage.glob(".retired-doc_*"):
            document_id = backup.name.removeprefix(".retired-")
            if self._rag.has_document(document_id):
                backup.rename(self._storage / document_id)
            else:
                shutil.rmtree(backup)

    # ── public API ───────────────────────────────────────────────────────

    def _prepare(self, filename: str, data: bytes) -> tuple[str, list[str], int]:
        if not filename:
            raise ValueError("filename is required")
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file type {suffix!r}; allowed: "
                + ", ".join(sorted(SUPPORTED_EXTENSIONS))
            )
        if not data:
            raise ValueError("file is empty")

        title = Path(filename).stem.strip() or "untitled"
        text, unreadable = _extract_text(suffix, data, filename)
        chunks = list(_chunk_text(text))
        if not chunks:
            raise ValueError("extracted no readable text from file")
        return title, chunks, unreadable

    def preview(self, *, filename: str, data: bytes) -> dict:
        title, chunks, unreadable = self._prepare(filename, data)
        return {
            "title": title, "first_chunk": chunks[0], "extracted_chunks": len(chunks),
            "unreadable_pages": unreadable, "documents": self.list_documents(),
        }

    def ingest(
        self, *, filename: str, data: bytes, replace_id: str | None = None,
        keep_both: bool = True,
    ) -> IngestResult:
        title, chunks, unreadable = self._prepare(filename, data)
        doc_id = _generate_document_id(filename, data)
        embedded = []
        stored_bytes = 0
        for idx, chunk in enumerate(chunks):
            try:
                vector = self._embedder.embed(chunk)
            except Exception:
                log.warning("embedder failed for %s/%d", doc_id, idx, exc_info=True)
                continue
            embedded.append((idx, chunk, vector))
            stored_bytes += len(chunk.encode("utf-8"))
        if not embedded:
            raise ValueError(f"No chunks could be indexed (0 of {len(chunks)}).")
        if replace_id and (len(embedded) != len(chunks) or unreadable):
            raise ValueError("Incomplete coverage. The original document is still indexed.")

        with self._lock:
            matches = {
                doc["document_id"] for doc in self.list_documents()
                if str(doc["title"]).casefold() == title.casefold()
            }
            if replace_id and replace_id not in matches:
                raise ValueError("The selected document is no longer available for replacement.")
            if matches and not replace_id and not keep_both:
                raise ValueError("That title is already indexed. Preview again to choose a copy.")
            doc_dir = self._storage / doc_id
            marker = self._storage / (".writing-" + doc_id)
            marker.touch(exist_ok=False)
            try:
                doc_dir.mkdir()
                (doc_dir / Path(filename).name).write_bytes(data)
                with self._retire_source(replace_id):
                    self._rag.store_document(doc_id, title, embedded, replace_id=replace_id)
            except Exception:
                if doc_dir.exists():
                    shutil.rmtree(doc_dir)
                raise
            finally:
                marker.unlink(missing_ok=True)
        return IngestResult(doc_id, title, len(embedded), stored_bytes, len(chunks), unreadable)

    @contextmanager
    def _retire_source(self, document_id: str | None):
        source = self._storage / document_id if document_id else None
        if source is None or not source.exists():
            yield
            return
        backup = source.with_name(".retired-" + source.name)
        source.rename(backup)
        try:
            yield
        except Exception:
            backup.rename(source)
            raise
        # The index has committed. A locked retired file can be cleaned at restart.
        try:
            shutil.rmtree(backup)
        except OSError:
            log.warning("Deferred cleanup of %s", backup, exc_info=True)

    def list_documents(self) -> list[dict[str, object]]:
        with self._lock:
            return self._rag.list_documents()

    def delete_document(self, document_id: str) -> bool:
        with self._lock:
            if not re.fullmatch(r"doc_[0-9a-f]{10}_[0-9a-f]{8}", document_id):
                return False
            if not self._rag.has_document(document_id):
                return False
            with self._retire_source(document_id):
                self._rag.delete_document(document_id)
            return True


# ── helpers ─────────────────────────────────────────────────────────────────


def _generate_document_id(filename: str, data: bytes) -> str:
    """Stable per-content id with a uuid suffix to allow re-uploads.

    Same content + filename hashes to the same prefix, but uniqueness is
    guaranteed by the uuid suffix so a re-upload doesn't silently overwrite
    a previous one.
    """
    h = hashlib.sha1()
    h.update(filename.encode("utf-8", errors="ignore"))
    h.update(b"\x00")
    h.update(data[: 64 * 1024])  # first 64KB is plenty for fingerprint
    short = h.hexdigest()[:10]
    return f"doc_{short}_{uuid.uuid4().hex[:8]}"


def _extract_text(suffix: str, data: bytes, filename: str) -> tuple[str, int]:
    if suffix in (".md", ".markdown", ".txt"):
        return _decode_text(data), 0
    if suffix == ".pdf":
        return _extract_pdf_text(data, filename)
    return "", 0


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf_text(data: bytes, filename: str) -> tuple[str, int]:
    try:
        from io import BytesIO

        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover -- missing optional dep
        raise ValueError(
            "pypdf is required to ingest PDF files; install with `pip install pypdf`"
        ) from exc
    try:
        reader = PdfReader(BytesIO(data))
    except Exception as exc:
        raise ValueError(f"could not open PDF {filename!r}: {exc}") from exc
    parts: list[str] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            parts.append(text)
    return "\n\n".join(parts), len(reader.pages) - len(parts)


def _chunk_text(text: str) -> Iterable[str]:
    """Split into ~_CHUNK_SIZE-character windows with overlap.

    We try to break on paragraph / sentence boundaries first so chunks make
    semantic sense. If a single paragraph is huge we fall back to a fixed
    sliding-window split.
    """
    cleaned = _normalize_whitespace(text)
    if not cleaned:
        return []
    paragraphs = [p for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks: list[str] = []
    buffer = ""
    for para in paragraphs:
        candidate = (buffer + "\n\n" + para).strip() if buffer else para
        if len(candidate) <= _CHUNK_SIZE:
            buffer = candidate
            continue
        # Flush the existing buffer (if any) before starting a new chunk.
        if buffer:
            chunks.append(buffer)
            buffer = ""
        # If the paragraph itself is too big, slide a window over it with
        # overlap so embeddings still capture connecting context.
        if len(para) > _CHUNK_SIZE:
            chunks.extend(_sliding_window(para, _CHUNK_SIZE, _CHUNK_OVERLAP))
            buffer = ""
        else:
            buffer = para
    if buffer:
        chunks.append(buffer)
    return chunks


def _sliding_window(text: str, size: int, overlap: int) -> Iterable[str]:
    if size <= 0:
        return
    step = max(1, size - max(0, overlap))
    n = len(text)
    i = 0
    while i < n:
        yield text[i : i + size]
        if i + size >= n:
            return
        i += step


def _normalize_whitespace(text: str) -> str:
    # Collapse Windows line endings and trailing spaces, but keep paragraph
    # breaks (used by the chunker).
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _now_iso() -> str:
    return timephrase.utcnow().isoformat()
