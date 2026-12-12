"""End-to-end tests for the Together / Shared-moments REST surface."""
from __future__ import annotations

import unittest
from typing import Any, Callable
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.web.server import create_web_app


class _TogetherState:
    """In-memory stand-in for the shared-moments + axes section of
    ``SessionController``. Persists rows in a plain dict so the REST
    handlers exercise the happy + error paths."""

    def __init__(self) -> None:
        self.moments: dict[int, dict[str, Any]] = {}
        self._next = 1
        self._axes = {
            "user_id": "jacob",
            "closeness": 0.4,
            "humor": 0.2,
            "trust": 0.3,
            "comfort": 0.2,
            "updated_at": "2026-05-27T12:00:00+00:00",
        }
        self._moment_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._axes_listeners: list[Callable[[dict[str, Any]], None]] = []

    # listeners
    def add_shared_moment_listener(
        self, listener: Callable[[dict[str, Any]], None]
    ) -> None:
        self._moment_listeners.append(listener)

    def add_relationship_axes_listener(
        self, listener: Callable[[dict[str, Any]], None]
    ) -> None:
        self._axes_listeners.append(listener)

    def _broadcast_moment(self, patch: dict[str, Any]) -> None:
        for listener in list(self._moment_listeners):
            listener(patch)

    # together summary
    def get_together_summary(self) -> dict[str, Any]:
        return {
            "phase": "anchored",
            "days_known": 42,
            "total_turns": 999,
            "total_sessions": 17,
            "axes": dict(self._axes),
            "milestones": [
                {
                    "id": "first_week", "label": "first week",
                    "reached_at": "2026-04-01T00:00:00Z",
                },
            ],
            "anniversary_today": None,
            "recent_moments_count": len(self.moments),
        }

    # moments CRUD
    def list_shared_moments(
        self, *, offset: int = 0, limit: int = 20, vibe: str | None = None,
    ) -> dict[str, Any]:
        rows = list(self.moments.values())
        if vibe:
            rows = [r for r in rows if r["vibe"] == vibe]
        rows.sort(key=lambda r: -r["id"])
        return {"moments": rows[offset : offset + limit], "total": len(rows)}

    def add_shared_moment(
        self, *, summary: str, vibe: str = "general", when: str | None = None,
    ) -> dict[str, Any] | None:
        cleaned = summary.strip()
        if not cleaned:
            return None
        row = {
            "id": self._next,
            "summary": cleaned,
            "vibe": vibe,
            "when": when or "2026-05-27T12:00:00+00:00",
            "created_at": "2026-05-27T12:00:00+00:00",
            "salience": 0.7,
            "pinned": True,
            "source": "manual",
            "confidence": 1.0,
            "source_message_ids": [],
            "last_anniversaried_at": None,
        }
        self.moments[self._next] = row
        self._next += 1
        self._broadcast_moment({"action": "created", "moment": row})
        return row

    def update_shared_moment(self, moment_id: int, **fields: Any) -> dict[str, Any] | None:
        row = self.moments.get(int(moment_id))
        if row is None:
            return None
        for key, value in fields.items():
            if key in row:
                row[key] = value
        self._broadcast_moment({"action": "updated", "moment": row})
        return dict(row)

    def delete_shared_moment(self, moment_id: int) -> bool:
        row = self.moments.pop(int(moment_id), None)
        if row is None:
            return False
        self._broadcast_moment({"action": "deleted", "moment_id": int(moment_id)})
        return True

    def mark_message_as_moment(
        self, message_id: int, *, vibe: str = "general",
    ) -> dict[str, Any] | None:
        if message_id == 0:
            return None
        return self.add_shared_moment(
            summary=f"message {message_id} marked",
            vibe=vibe,
        )


def _build_client() -> tuple[TestClient, _TogetherState]:
    state = _TogetherState()
    session = MagicMock()
    session.add_shared_moment_listener.side_effect = state.add_shared_moment_listener
    session.add_relationship_axes_listener.side_effect = (
        state.add_relationship_axes_listener
    )
    session.get_together_summary.side_effect = state.get_together_summary
    session.list_shared_moments.side_effect = state.list_shared_moments
    session.add_shared_moment.side_effect = state.add_shared_moment
    session.update_shared_moment.side_effect = state.update_shared_moment
    session.delete_shared_moment.side_effect = state.delete_shared_moment
    session.mark_message_as_moment.side_effect = state.mark_message_as_moment
    app = create_web_app(session)
    return TestClient(app), state


class TogetherEndpointTests(unittest.TestCase):
    def test_get_together_returns_summary(self) -> None:
        client, _ = _build_client()
        response = client.get("/api/together")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["phase"], "anchored")
        self.assertEqual(body["days_known"], 42)
        self.assertIn("axes", body)
        self.assertIn("milestones", body)


def test_pinned_origins_survive_restart_and_resolve_only_the_exact_source(tmp_path):
    from contextlib import closing, contextmanager
    from types import SimpleNamespace

    import numpy as np
    from fastapi import FastAPI

    from app.core.infra.chat_database import ChatDatabase
    from app.core.memory.memory_store import MemoryStore
    from app.core.relationship.shared_moments import SharedMomentsStore
    from app.core.session.message_history import MessageHistoryMixin
    from app.core.session.world_mixin import WorldMixin
    from app.web.rest.tasks_files_routes import register

    class Host(MessageHistoryMixin, WorldMixin):
        session_key = "robin:studio"
        _user_id = "robin"
        user_display_name = "Robin"

    @contextmanager
    def open_session():
        db = ChatDatabase(tmp_path / "chat.db")
        with closing(db._get_conn()), closing(MemoryStore(tmp_path / "chat.db")) as memories:
            host = Host()
            host._chat_db = db
            host._shared_moment_listeners = []
            host._shared_moments_store = SharedMomentsStore(
                memory_store=memories, embedder=SimpleNamespace(embed=lambda _: np.ones(4)))
            session = MagicMock(wraps=host)
            for name in ("mark_message_as_moment", "update_shared_moment", "delete_shared_moment",
                         "shared_moment_origin"):
                setattr(session, name, getattr(host, name))
            app = FastAPI()
            register(app, session, MagicMock(), MagicMock(), MagicMock())
            with TestClient(app) as client:
                yield host, db, client

    with open_session() as (host, db, client):
        one = db.add_message(host.session_key, "user", "I folded a paper moth.")
        two = db.add_message(host.session_key, "assistant", "I folded a paper fox. " + "x" * 1400)
        other = db.add_message("jules:studio", "user", "Private rehearsal notes.")
        internal = db.add_message(host.session_key, "system", "Internal scratchpad.")
        for mid in (other, internal):
            assert client.post(f"/api/chat/messages/{mid}/mark-moment").status_code == 404
        pins = []
        for mid in (one, two):
            response = client.post(f"/api/chat/messages/{mid}/mark-moment")
            assert response.status_code == 200
            moment = response.json()["moment"]
            assert moment["summary"] == ("A message from Robin" if mid == one
                                         else "A message I wrote to Robin")
            pin = moment["id"]
            assert client.patch(f"/api/shared-moments/{pin}",
                                json={"summary": "Paper animals"}).status_code == 200
            pins.append(pin)
        assert pins[0] != pins[1]
        moments = host._shared_moments_store
        assert client.post("/api/shared-moments", json={
            "summary": "A date typo", "when": "on Blursday",
        }).status_code == 400
        assert client.patch(f"/api/shared-moments/{pins[0]}", json={
            "when": "on Blursday",
        }).status_code == 400
        tag = moments.add(summary="We found an owl", source="tag", vibe="warm",
                          source_session=host.session_key, source_message_id=two)
        assert client.get(f"/api/shared-moments/{tag.id}/origin").json()["message_id"] == two
        inferred = moments.add(summary="The folded moth", source="llm", vibe="warm",
                               source_session=host.session_key, source_message_ids=[other, one])
        assert client.get(f"/api/shared-moments/{inferred.id}/origin").json()["message_id"] == one
        extra = db.add_message(host.session_key, "user", "I kept the blue seal.")
        extra_pin = client.post(f"/api/chat/messages/{extra}/mark-moment").json()["moment"]["id"]
    with open_session() as (host, db, client):
        host.session_key = "robin:another-session"
        first, second = [f"/api/shared-moments/{pin}/origin" for pin in pins]
        assert client.get(first).json()["excerpt"] == "I folded a paper moth."
        response = client.get(second)
        origin = response.json()
        assert response.headers["cache-control"] == "no-store"
        assert origin["message_id"] == two and origin["role"] == "assistant"
        assert origin["truncated"] and len(origin["excerpt"]) == 1200
        host._user_id, host.session_key = "jules", "jules:studio"
        assert client.get(second).status_code == 404
        host._user_id, host.session_key = "robin", "robin:studio"
        assert client.delete(f"/api/shared-moments/{pins[0]}").status_code == 200
        assert client.get(first).status_code == 404
        assert db.get_message_row(one).content == "I folded a paper moth."
        assert client.get(second).status_code == 200
        assert db.delete_message_rows(host.session_key, [two]) == [two]
        assert client.get(second).status_code == 404
        store = host._shared_moments_store
        assert store.get(pins[1]).summary == "Paper animals"
        assert client.patch(f"/api/shared-moments/{extra_pin}", json={
            "summary": "A message from Robin", "vibe": "warm",
        }).status_code == 200
        assert db.update_message_content(extra, "I kept the red envelope.")
        extra_origin = f"/api/shared-moments/{extra_pin}/origin"
        assert client.get(extra_origin).json()["excerpt"] == "I kept the red envelope."
        db.clear_messages(host.session_key)
        assert client.get(extra_origin).status_code == 404
        assert store.get(extra_pin).summary == "A message from Robin"
        assert not store._memory_store.get(extra_pin).embedding.any()
        assert store._memory_store.get(pins[1]).embedding.any()
        raw = db.execute_fetchone("SELECT content, metadata FROM memories WHERE id = ?",
                                  (extra_pin,))
        assert all("blue seal" not in value and "red envelope" not in value for value in raw)


class SharedMomentsListTests(unittest.TestCase):
    def test_list_paginates(self) -> None:
        client, state = _build_client()
        for i in range(5):
            state.add_shared_moment(summary=f"moment {i}", vibe="warm")
        response = client.get("/api/shared-moments?limit=2&offset=1")
        body = response.json()
        self.assertEqual(body["total"], 5)
        self.assertEqual(len(body["moments"]), 2)

    def test_vibe_filter(self) -> None:
        client, state = _build_client()
        state.add_shared_moment(summary="a warm one", vibe="warm")
        state.add_shared_moment(summary="a playful one", vibe="playful")
        state.add_shared_moment(summary="another warm one", vibe="warm")
        response = client.get("/api/shared-moments?vibe=warm")
        body = response.json()
        self.assertEqual(body["total"], 2)
        for row in body["moments"]:
            self.assertEqual(row["vibe"], "warm")


class SharedMomentsCreateTests(unittest.TestCase):
    def test_post_creates_moment(self) -> None:
        client, state = _build_client()
        response = client.post(
            "/api/shared-moments",
            json={"summary": "we cooked dinner together", "vibe": "warm"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["moment"]["summary"], "we cooked dinner together")
        self.assertEqual(body["moment"]["vibe"], "warm")
        self.assertEqual(len(state.moments), 1)

    def test_post_empty_summary_rejected(self) -> None:
        client, _ = _build_client()
        response = client.post("/api/shared-moments", json={"summary": "   "})
        self.assertEqual(response.status_code, 400)

    def test_post_missing_summary_rejected(self) -> None:
        client, _ = _build_client()
        response = client.post("/api/shared-moments", json={})
        self.assertEqual(response.status_code, 400)


class SharedMomentsPatchTests(unittest.TestCase):
    def test_patch_updates_summary(self) -> None:
        client, state = _build_client()
        row = state.add_shared_moment(summary="first", vibe="warm")
        response = client.patch(
            f"/api/shared-moments/{row['id']}",
            json={"summary": "edited", "vibe": "tender"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["moment"]["summary"], "edited")
        self.assertEqual(body["moment"]["vibe"], "tender")

    def test_patch_empty_body_rejected(self) -> None:
        client, state = _build_client()
        row = state.add_shared_moment(summary="x", vibe="warm")
        response = client.patch(f"/api/shared-moments/{row['id']}", json={})
        self.assertEqual(response.status_code, 400)

    def test_patch_unknown_id_returns_404(self) -> None:
        client, _ = _build_client()
        response = client.patch("/api/shared-moments/99999", json={"summary": "ok"})
        self.assertEqual(response.status_code, 404)

    def test_patch_pinned_must_be_bool(self) -> None:
        client, state = _build_client()
        row = state.add_shared_moment(summary="x", vibe="warm")
        response = client.patch(
            f"/api/shared-moments/{row['id']}", json={"pinned": "yes"},
        )
        self.assertEqual(response.status_code, 400)


class SharedMomentsDeleteTests(unittest.TestCase):
    def test_delete_removes_row(self) -> None:
        client, state = _build_client()
        row = state.add_shared_moment(summary="x", vibe="warm")
        response = client.delete(f"/api/shared-moments/{row['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["deleted_moment_id"], row["id"])
        self.assertNotIn(row["id"], state.moments)

    def test_delete_unknown_id_returns_404(self) -> None:
        client, _ = _build_client()
        response = client.delete("/api/shared-moments/99999")
        self.assertEqual(response.status_code, 404)


class MarkMomentEndpointTests(unittest.TestCase):
    def test_mark_creates_moment(self) -> None:
        client, state = _build_client()
        response = client.post(
            "/api/chat/messages/42/mark-moment",
            json={"vibe": "tender"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("moment", body)
        self.assertEqual(body["moment"]["vibe"], "tender")
        self.assertEqual(len(state.moments), 1)

    def test_mark_unknown_message_returns_404(self) -> None:
        client, _ = _build_client()
        response = client.post(
            "/api/chat/messages/0/mark-moment",
            json={"vibe": "warm"},
        )
        self.assertEqual(response.status_code, 404)

    def test_mark_defaults_to_general_vibe(self) -> None:
        client, _ = _build_client()
        response = client.post("/api/chat/messages/7/mark-moment")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["moment"]["vibe"], "general")


class WSBroadcastTests(unittest.TestCase):
    """The web app registers a shared-moments listener on boot. We
    verify a CRUD round-trip drives a broadcast through the registered
    callback."""

    def test_create_triggers_broadcast(self) -> None:
        client, state = _build_client()
        # ``_build_client`` already called ``create_web_app`` which in
        # turn called ``add_shared_moment_listener`` with the broadcaster.
        # Verify the listener list has at least one entry.
        self.assertGreaterEqual(len(state._moment_listeners), 1)

        received: list[dict] = []
        state._moment_listeners.append(received.append)

        # POST creates a row -> state._broadcast_moment fires.
        client.post("/api/shared-moments", json={"summary": "hi", "vibe": "warm"})
        self.assertTrue(received)
        self.assertEqual(received[-1]["action"], "created")


if __name__ == "__main__":
    unittest.main()
