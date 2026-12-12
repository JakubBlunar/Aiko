"""Tests for DocumentIngestor: chunking, ingestion, and rejection paths."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from app.core.rag.document_ingestor import DocumentIngestor, _chunk_text
from app.core.rag.rag_store import RagStore


class FakeEmbedder:
    DIM = 8

    def __init__(self) -> None:
        self.model = "fake"
        self.calls = 0

    def embed(self, text: str) -> np.ndarray:
        self.calls += 1
        rng = np.random.default_rng(seed=abs(hash(text)) % (2**31))
        v = rng.normal(size=self.DIM).astype(np.float32)
        v /= max(1e-6, float(np.linalg.norm(v)))
        return v


class ChunkerTests(unittest.TestCase):
    def test_short_text_yields_one_chunk(self) -> None:
        chunks = list(_chunk_text("hello world"))
        self.assertEqual(chunks, ["hello world"])

    def test_paragraphs_grouped_under_size(self) -> None:
        text = "Para one.\n\nPara two.\n\nPara three."
        chunks = list(_chunk_text(text))
        # All three short paragraphs fit comfortably in one chunk.
        self.assertEqual(len(chunks), 1)
        self.assertIn("Para one.", chunks[0])
        self.assertIn("Para three.", chunks[0])

    def test_long_paragraph_uses_sliding_window(self) -> None:
        # 3000-char monolithic paragraph; should split into multiple windows.
        big = "x " * 1500
        chunks = list(_chunk_text(big))
        self.assertGreater(len(chunks), 1)
        # Each chunk should be near the configured window size.
        for c in chunks:
            self.assertLessEqual(len(c), 1100)

    def test_empty_input(self) -> None:
        self.assertEqual(list(_chunk_text("")), [])
        self.assertEqual(list(_chunk_text("   \n\n   ")), [])


class _IngestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="aiko-ingest-"))
        self.embedder = FakeEmbedder()
        self.store = RagStore(
            self.tmp / "lancedb",
            embedding_model="fake",
            vector_dim=FakeEmbedder.DIM,
        )
        self.ingestor = DocumentIngestor(
            self.store,
            self.embedder,
            storage_root=self.tmp / "documents",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


class IngestHappyPathTests(_IngestBase):
    def test_ingest_text_file(self) -> None:
        body = b"# Notes\n\nAiko likes long walks.\n\nShe was born in winter."
        result = self.ingestor.ingest(filename="my_notes.md", data=body)
        self.assertGreater(result.chunk_count, 0)
        self.assertEqual(result.title, "my_notes")
        listing = self.ingestor.list_documents()
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["chunk_count"], result.chunk_count)

    def test_reupload_replaces_chunks(self) -> None:
        body_v1 = b"first version of the document\n\nwith two paragraphs"
        self.ingestor.ingest(filename="doc.txt", data=body_v1)
        # Same filename + body -> new uuid suffix, but the *previous* doc
        # remains because the id is unique-per-upload. List should now show
        # two documents.
        self.ingestor.ingest(filename="doc.txt", data=body_v1)
        listing = self.ingestor.list_documents()
        self.assertEqual(len(listing), 2)

    def test_preview_and_selected_replacement(self) -> None:
        def add(text, **kwargs):
            return self.ingestor.ingest(filename="Notes.txt", data=text, **kwargs).document_id

        chosen = add(b"obsolete")
        sibling = add(b"keep this edition")
        before = self.embedder.calls
        preview = self.ingestor.preview(filename="Notes.md", data=b"new edition")
        self.assertEqual(preview["first_chunk"], "new edition")
        self.assertEqual(self.embedder.calls, before)
        root = self.tmp / "documents"
        self.assertEqual({p.name for p in root.iterdir()}, {chosen, sibling})
        with self.assertRaisesRegex(ValueError, "already indexed"):
            add(b"new edition", keep_both=False)
        new = add(b"new edition", replace_id=chosen)
        self.assertEqual({p.name for p in root.iterdir()}, {new, sibling})
        rows = self.store._documents.to_arrow().to_pylist()
        self.assertEqual({r["content"] for r in rows}, {"new edition", "keep this edition"})
        with self.assertRaisesRegex(ValueError, "no longer available"):
            add(b"stale choice", replace_id=chosen)

    def test_partial_index_and_failed_replacement_preserve_earlier_copy(self) -> None:
        original = self.ingestor.ingest(filename="notes.txt", data=b"original")
        root = self.tmp / "documents"
        vec = self.embedder.embed("example")
        data = b"x" * 1700
        with patch.object(self.embedder, "embed", side_effect=[vec, RuntimeError()]):
            partial = self.ingestor.ingest(filename="partial.txt", data=data)
        self.assertEqual((partial.chunk_count, partial.extracted_chunks), (1, 2))
        self.assertEqual(partial.bytes_indexed, 1000)
        with patch.object(self.embedder, "embed", side_effect=[vec, RuntimeError()]):
            with self.assertRaisesRegex(ValueError, "Incomplete coverage"):
                self.ingestor.ingest(
                    filename="notes.txt", data=data, replace_id=original.document_id,
                )
        with patch.object(self.store, "store_document", side_effect=RuntimeError("index failed")):
            with self.assertRaisesRegex(RuntimeError, "index failed"):
                self.ingestor.ingest(
                    filename="notes.txt", data=b"new", replace_id=original.document_id,
                )
        self.assertEqual(
            {p.name for p in root.iterdir()}, {original.document_id, partial.document_id},
        )
        self.assertEqual((root / original.document_id / "notes.txt").read_bytes(), b"original")
        self.assertTrue(self.store.has_document(original.document_id))

    def test_document_upload_routes(self) -> None:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.web.rest.tasks_files_routes import register

        app = FastAPI()
        session = MagicMock(document_ingestor=self.ingestor)
        register(app, session, MagicMock(), MagicMock(), MagicMock())
        with TestClient(app) as client:
            files = {"file": ("sample.md", b"sample passage", "text/markdown")}
            preview = client.post("/api/documents/preview", files=files)
            self.assertEqual(preview.json()["first_chunk"], "sample passage")
            self.assertEqual(self.embedder.calls, 0)
            first = client.post("/api/documents/upload?keep_both=false", files=files)
            doc = first.json()["document"]
            self.assertEqual(doc["chunk_count"], doc["extracted_chunks"])
            self.assertEqual(client.post(
                "/api/documents/upload?keep_both=false", files=files,
            ).status_code, 400)
            second = client.post("/api/documents/upload", params={"replace_id": doc["document_id"]},
                                 files=files).json()["documents"]
            self.assertEqual(len(second), 1)
            self.assertTrue(second[0]["created_at"])
            self.assertNotEqual(second[0]["document_id"], doc["document_id"])
            self.assertEqual(client.delete("/api/documents/" + doc["document_id"]).status_code, 404)
            self.assertEqual(client.delete(
                "/api/documents/" + second[0]["document_id"],
            ).json()["documents"], [])

    def test_startup_recovers_interrupted_source_changes(self) -> None:
        result = self.ingestor.ingest(filename="Notes.txt", data=b"original")
        root = self.tmp / "documents"
        old = root / result.document_id
        old.rename(root / (".retired-" + old.name))
        pending = root / "doc_0123456789_01234567"
        pending.mkdir()
        (root / (".writing-" + pending.name)).touch()
        DocumentIngestor(self.store, self.embedder, storage_root=root)
        self.assertEqual(list(root.iterdir()), [old])
        self.assertEqual((old / "Notes.txt").read_bytes(), b"original")

    def test_delete_removes_listing(self) -> None:
        body = b"a small text\n\nfor cleanup tests"
        result = self.ingestor.ingest(filename="cleanup.txt", data=body)
        self.assertTrue(self.ingestor.delete_document(result.document_id))
        self.assertEqual(self.ingestor.list_documents(), [])


class IngestRejectionTests(_IngestBase):
    def test_unsupported_extension(self) -> None:
        with self.assertRaises(ValueError):
            self.ingestor.ingest(filename="picture.png", data=b"\x89PNG\r\n")

    def test_empty_file(self) -> None:
        with self.assertRaises(ValueError):
            self.ingestor.ingest(filename="empty.md", data=b"")

    def test_missing_filename(self) -> None:
        with self.assertRaises(ValueError):
            self.ingestor.ingest(filename="", data=b"hello")

    def test_malformed_pdf_rejected_cleanly(self) -> None:
        with self.assertRaises(ValueError):
            # Garbage bytes; pypdf raises which we re-raise as ValueError.
            self.ingestor.ingest(
                filename="broken.pdf", data=b"not really a pdf",
            )


if __name__ == "__main__":
    unittest.main()
