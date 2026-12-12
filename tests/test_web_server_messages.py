"""Tests for ``GET /api/sessions/{id}/messages`` pagination (I6).

The endpoint has two modes:

  - default (no ``before_id``): the most-recent ``limit`` rows, via
    ``ChatDatabase.get_messages`` — the existing initial-load contract.
  - ``before_id`` given: up to ``limit`` rows immediately older than
    that id, via ``ChatDatabase.get_messages_before`` — the keyset
    "load older" page.

We assert the routing + serialisation shape with a mocked ``_chat_db``;
the DB behaviour itself is covered in ``tests/test_chat_database.py``.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.web.server import create_web_app
from web_fake_session import FakeSession


def _row(mid: int, content: str):
    return SimpleNamespace(
        id=mid,
        role="user",
        content=content,
        created_at="2026-06-28T00:00:00Z",
        reactions=None,
        gestures=None,
        attachments=None,
    )


def _build_client() -> tuple[TestClient, MagicMock]:
    chat_db = MagicMock()
    session = FakeSession()
    session._chat_db = chat_db
    app = create_web_app(session)
    return TestClient(app), chat_db


class SessionMessagesPaginationTests(unittest.TestCase):
    def test_default_uses_get_messages_newest_page(self) -> None:
        client, chat_db = _build_client()
        chat_db.get_messages.return_value = [_row(1, "a"), _row(2, "b")]
        response = client.get("/api/sessions/s1/messages?limit=50")
        self.assertEqual(response.status_code, 200, response.text)
        chat_db.get_messages.assert_called_once_with("s1", limit=50)
        chat_db.get_messages_before.assert_not_called()
        body = response.json()
        self.assertEqual([r["content"] for r in body], ["a", "b"])
        self.assertEqual(body[0]["id"], 1)

    def test_before_id_uses_keyset_path(self) -> None:
        client, chat_db = _build_client()
        chat_db.get_messages_before.return_value = [_row(3, "older")]
        response = client.get("/api/sessions/s1/messages?limit=100&before_id=7")
        self.assertEqual(response.status_code, 200, response.text)
        chat_db.get_messages_before.assert_called_once_with(
            "s1", before_id=7, limit=100,
        )
        chat_db.get_messages.assert_not_called()
        self.assertEqual(response.json()[0]["content"], "older")

    def test_after_cursor_and_conflicting_cursors(self) -> None:
        client, chat_db = _build_client()
        chat_db.get_messages_after.return_value = [_row(9, "newer")]
        response = client.get("/api/sessions/s1/messages?limit=1&after_id=7")
        self.assertEqual([r["id"] for r in response.json()], [9])
        chat_db.get_messages_after.assert_called_once_with("s1", after_id=7, limit=1)
        conflict = client.get("/api/sessions/s1/messages?before_id=5&after_id=3")
        self.assertEqual(conflict.status_code, 400)

    def test_limit_is_capped(self) -> None:
        client, chat_db = _build_client()
        chat_db.get_messages.return_value = []
        client.get("/api/sessions/s1/messages?limit=99999")
        chat_db.get_messages.assert_called_once_with("s1", limit=1000)


def test_confirmed_clear_rejects_stale_session_and_broadcasts_one_receipt(tmp_path):
    from fastapi import FastAPI

    from app.core.infra.chat_database import ChatDatabase
    from app.web.rest.sessions_settings_routes import register
    from tests.test_voice_merge import _make_controller

    db = ChatDatabase(tmp_path / "clear.db")
    session = _make_controller(db)
    app = FastAPI()
    hub = MagicMock()
    register(app, session, hub, lambda: None, None)
    for key in ("u1:s1", "u1:s2"):
        db.add_message(key, "user", "A fictional note", 4)
    with TestClient(app) as client:
        stale = client.post("/api/sessions/clear", params={"expected_session": "u1:s2"})
        assert stale.status_code == 409
        hub.broadcast.assert_not_called()
        assert len(db.get_messages("u1:s1")) == len(db.get_messages("u1:s2")) == 1
        response = client.post("/api/sessions/clear", params={"expected_session": "u1:s1"})
        assert response.status_code == 200
        receipt = response.json()
        assert receipt["cleared"] == "u1:s1" and receipt["clear_id"]
        hub.broadcast.assert_called_once_with({
            "type": "history_cleared", "session": "u1:s1", "clear_id": receipt["clear_id"],
        })
        assert not db.get_messages("u1:s1") and len(db.get_messages("u1:s2")) == 1
        assert client.post("/api/sessions/clear").status_code == 200


if __name__ == "__main__":
    unittest.main()
