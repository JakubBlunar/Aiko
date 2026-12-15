import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pytest

from app.core.goals.reminders import ReminderStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase


@pytest.fixture
def reminders(tmp_path, monkeypatch):
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 9, 30, tzinfo=timezone.utc))
    return ReminderStore(ChatDatabase(tmp_path / "reminders.db"), "owner")


def test_reminder_persists_normalizes_and_is_user_scoped(reminders):
    created = reminders.create("  Check   dentist ", "2026-10-01T10:00:00+02:00")
    assert created["due_at"] == "2026-10-01T08:00:00+00:00"
    assert created["text"] == "Check dentist"
    assert reminders.create("Check dentist", "2026-10-01T08:00:00Z")["id"] == created["id"]
    assert ReminderStore(reminders.db, "other").get(created["id"]) is None
    assert ReminderStore(ChatDatabase(reminders.db._db_path), "owner").get(created["id"]) == created


@pytest.mark.parametrize("text, due_at", [
    ("", "2026-10-01T08:00:00Z"), ("x", "tomorrow"),
    ("x", "2026-10-01T08:00:00"), ("x", "2026-09-29T08:00:00Z"),
])
def test_reminder_rejects_invalid_or_ambiguous_requests(reminders, text, due_at):
    with pytest.raises(ValueError):
        reminders.create(text, due_at)


def test_reminder_cancel_is_idempotent_and_scoped(reminders):
    created = reminders.create("Check dentist", "2026-10-01T08:00:00Z")
    with pytest.raises(ValueError):
        ReminderStore(reminders.db, "other").cancel(created["id"])
    cancelled = reminders.cancel(created["id"])
    assert cancelled["cancelled_at"] and reminders.cancel(created["id"]) == cancelled
    assert reminders.list_pending() == []


def test_reminder_tool_honours_the_explicit_clock_in_the_request(reminders):
    import json

    from app.llm.tools.reminders import RemindersTool

    from app.core.session.session_text_utils import sanitize_user_text

    tool = RemindersTool(reminders.db, "owner", "chat")
    for day, zone, expected in (
        (7, "(+05:30)", "2026-10-07T08:30:00+00:00"),
        (8, "(-04:00)", "2026-10-08T18:00:00+00:00"),
        (9, "local time", datetime(2026, 10, 9, 14).astimezone(timezone.utc).isoformat()),
    ):
        message = (f"Please remind me at 14:00 on October {day}, 2026 {zone} "
                   "to check the 16:00 train.")
        assert sanitize_user_text(message) == message
        reminders.db.add_message("chat", "user", sanitize_user_text(message))
        result = json.loads(tool.run({"action": "set", "text": "Check the train",
                                     "due_at": f"2026-10-0{day}T14:00:00Z"}))
        assert result["result"]["due_at"] == expected


@pytest.mark.parametrize("line", [
    "Remind me at 14:00 (+02:00) to call.",  # Already converted to noon UTC.
    "Remind me at noon to check the train at 12:00 (+01:00).",
    "They asked me at 12:00 (+02:00) to call.",
    "Remind me at 12:00 or 15:00 local time to call.",
])
def test_reminder_tool_preserves_other_and_already_converted_times(line):
    from app.llm.tools.reminders import requested_clock

    assert requested_clock(line, "2026-10-07T12:00:00Z") == "2026-10-07T12:00:00Z"


def test_reminder_tool_and_router(reminders):
    import json

    from app.core.session.tool_pass_gate import (
        GateContext, select_active_tool_names, should_run_tool_pass,
    )
    from app.llm.tools.base import ToolError
    from app.llm.tools.reminders import RemindersTool

    tool = RemindersTool(reminders.db, "owner", "chat")
    decision = should_run_tool_pass(
        "Remind me about the dentist tomorrow", ["reminders", "get_time"],
        context=GateContext(),
    )
    assert decision.run and "reminders" in select_active_tool_names(
        decision, ["reminders", "get_time"], router_enabled=True,
    )
    created = json.loads(tool.run({
        "action": "set", "text": "Dentist", "due_at": "2026-10-01T10:00:00+02:00",
    }))["result"]
    assert json.loads(tool.run({"action": "list"}))["result"][0]["id"] == created["id"]
    assert json.loads(tool.run({"action": "cancel", "reminder_id": created["id"]}))["result"][
        "cancelled_at"
    ]
    with pytest.raises(ToolError):
        tool.run({"action": "set", "text": "Dentist", "due_at": "tomorrow"})


def test_reminder_registry_toggle(reminders):
    from types import SimpleNamespace

    from app.core.infra.settings import ToolsSettings
    from app.core.session.tools_registry_mixin import ToolsRegistryMixin

    host = ToolsRegistryMixin()
    host._settings = SimpleNamespace(tools=ToolsSettings(
        reminders=False, web_search=False, weather=False, activity=False,
    ))
    host._chat_db, host._user_id, host.session_key = reminders.db, "owner", "chat"
    host.rebuild_tool_registry()
    assert "reminders" not in host.available_tool_names()
    host._settings.tools.reminders = True
    host.rebuild_tool_registry()
    assert "reminders" in host.available_tool_names()


def test_due_delivery_is_persistent_once_and_scoped(reminders, monkeypatch):
    from app.core.goals.reminder_dispatcher import ReminderDispatcher

    created = reminders.create("Dentist", "2026-10-01T08:00:00Z")
    delivered = []
    dispatcher = ReminderDispatcher(reminders, lambda: "owner:chat", delivered.append)
    assert dispatcher.run_due() == 0
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 10, 1, 8, tzinfo=timezone.utc))
    assert dispatcher.run_due() == 1
    assert dispatcher.run_due() == 0
    assert reminders.get(created["id"])["fired_at"]
    assert reminders.list_pending() == []
    assert delivered[0].content == "Reminder: Dentist"
    assert reminders.db.get_messages("owner:chat")[-1].content == delivered[0].content
    assert ReminderDispatcher(
        ReminderStore(ChatDatabase(reminders.db._db_path), "owner"),
        lambda: "owner:chat", delivered.append,
    ).run_due() == 0


def test_idle_poll_needs_no_write_lock_and_busy_delivery_retries_once(reminders, monkeypatch):
    from app.core.goals.reminder_dispatcher import ReminderDispatcher

    delivered = []
    dispatcher = ReminderDispatcher(reminders, lambda: "owner:chat", delivered.append)
    conn = reminders.db._get_conn()
    conn.execute("PRAGMA busy_timeout=0")
    with closing(sqlite3.connect(reminders.db._db_path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        assert dispatcher.run_due() == 0
        writer.rollback()

        due = reminders.create("Dentist", "2026-10-01T08:00:00Z")
        ReminderStore(reminders.db, "other").create("Lunch", "2026-10-01T07:00:00Z")
        now = datetime(2026, 10, 1, 7, tzinfo=timezone.utc)
        monkeypatch.setattr(timephrase, "utcnow", lambda: now)
        writer.execute("BEGIN IMMEDIATE")
        assert dispatcher.run_due() == 0  # Only another user's reminder is due.
        now = now.replace(hour=8)
        with pytest.raises(sqlite3.OperationalError, match="database is locked"):
            dispatcher.run_due()
        assert reminders.get(due["id"])["fired_at"] is None
        assert not delivered

    assert dispatcher.run_due() == 1
    assert dispatcher.run_due() == 0
    assert [row.content for row in delivered] == ["Reminder: Dentist"]
    assert reminders.list_history()[0]["message_id"] == delivered[0].id


def test_cancellation_between_poll_and_write_wins(reminders, monkeypatch):
    due = reminders.create("Dentist", "2026-10-01T08:00:00Z")
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 10, 1, 8, tzinfo=timezone.utc))
    conn = reminders.db._get_conn()
    with closing(sqlite3.connect(reminders.db._db_path, timeout=0)) as other:
        def cancel_before_lock(sql):
            if sql == "BEGIN IMMEDIATE":
                other.execute("UPDATE reminders SET cancelled_at=due_at WHERE id=?", (due["id"],))
                other.commit()

        conn.set_trace_callback(cancel_before_lock)
        try:
            assert reminders.deliver_next("owner:chat") is None
        finally:
            conn.set_trace_callback(None)
    assert reminders.get(due["id"])["cancelled_at"]
    assert not reminders.db.get_messages("owner:chat")


def test_delivery_after_switch_goes_only_to_origin_and_survives_reload(reminders, monkeypatch):
    from app.core.goals.reminder_dispatcher import ReminderDispatcher
    from app.core.session.proactive_presence_mixin import ProactivePresenceMixin

    origin, active = "owner:music", "owner:books"
    reminders.db.execute_commit(
        "INSERT INTO messages(session_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
        (origin, "Practice tomorrow", timephrase.utcnow().isoformat()),
    )
    created = reminders.create("Bring tuner", "2026-10-01T08:00:00Z", source_session=origin)
    host = ProactivePresenceMixin()
    host.session_key = active
    host._live_voice_session_active = True
    host._turn_in_progress = False
    events, speech = [], []
    host._history_listeners = [events.append]
    host.speak_text = speech.append
    dispatcher = ReminderDispatcher(reminders, lambda: active, host._on_reminder_delivered)
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 10, 2, tzinfo=timezone.utc))
    assert dispatcher.run_due() == 1
    assert dispatcher.run_due() == 0
    reopened = ReminderStore(ChatDatabase(reminders.db._db_path), "owner")
    assert reopened.db.get_messages(active) == []
    rows = reopened.db.get_messages(origin)
    notice, = rows[1:]
    assert (notice.content, notice.dialogue_act) == ("Reminder: Bring tuner", "reminder")
    assert not events and not speech
    history = reopened.list_history()
    assert [(r["id"], r["message_id"]) for r in history] == [(created["id"], rows[1].id)]
    import json

    from app.llm.tools.conversation_history import ConversationHistoryTool

    archive = ConversationHistoryTool(reopened.db, "owner", "UTC")
    source = json.loads(archive.run({"mode": "message", "message_id": history[0]["message_id"]}))
    assert source["message"]["text"] == rows[1].content
    assert source["message"]["session_id"] == origin
    reopened.db.delete_session(origin)
    assert reopened.list_history()[0]["message_id"] is None


@pytest.mark.parametrize("origin", ["owner:chat", "owner:deleted", "other:chat"])
def test_foreground_delivery_and_missing_origin_fallback(reminders, monkeypatch, origin):
    from app.core.goals.reminder_dispatcher import ReminderDispatcher
    from app.core.session.proactive_presence_mixin import ProactivePresenceMixin

    reminders.db.execute_commit(
        "INSERT INTO messages(session_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
        ("other:chat", "Another person's chat", timephrase.utcnow().isoformat()),
    )
    reminders.create("Bring tuner", "2026-10-01T08:00:00Z", source_session=origin)
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 10, 2, tzinfo=timezone.utc))
    host = ProactivePresenceMixin()
    host.session_key = "owner:chat"
    host._live_voice_session_active = True
    host._turn_in_progress = False
    events, speech = [], []
    host._history_listeners = [events.append]
    host.speak_text = speech.append
    dispatcher = ReminderDispatcher(
        reminders, lambda: host.session_key, host._on_reminder_delivered,
    )
    assert dispatcher.run_due() == 1
    assert dispatcher.run_due() == 0
    row, = reminders.db.get_messages(host.session_key)
    expected = "Reminder: Bring tuner"
    if origin != host.session_key:
        expected += " (Original chat unavailable.)"
    assert row.content == expected
    assert events == [{
        "type": "message", "role": "system", "speaker": "Reminder",
        "session": host.session_key, "message_id": row.id, "content": expected,
    }]
    assert speech == [expected]
    assert len(reminders.db.get_messages("other:chat")) == 1


def test_v54_reminders_keep_history_without_guessing_a_message_link(reminders):
    old = reminders.create("Call back", "2026-10-01T08:00:00Z")
    reminders.db.execute_commit("UPDATE reminders SET fired_at = due_at WHERE id=?", (old["id"],))
    reminders.db.execute_commit("ALTER TABLE reminders DROP COLUMN message_id")
    reminders.db.execute_commit("UPDATE schema_version SET version=54")
    migrated = ReminderStore(ChatDatabase(reminders.db._db_path), reminders.user_id)
    row, = migrated.list_history()
    assert row["id"] == old["id"] and row["message_id"] is None


def test_delivery_retries_after_insert_failure(reminders, monkeypatch):
    created = reminders.create("Dentist", "2026-10-01T08:00:00Z")
    monkeypatch.setattr(timephrase, "utcnow", lambda: datetime(2026, 10, 1, 8, tzinfo=timezone.utc))
    conn = reminders.db._get_conn()
    conn.execute(
        "CREATE TRIGGER reject_reminder_message BEFORE INSERT ON messages "
        "WHEN NEW.content LIKE 'Reminder:%' "
        "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
    )
    with pytest.raises(Exception, match="test failure"):
        reminders.deliver_next("owner:chat")
    assert reminders.get(created["id"])["fired_at"] is None
    conn.execute("DROP TRIGGER reject_reminder_message")
    assert reminders.deliver_next("owner:chat").content == "Reminder: Dentist"


@pytest.mark.parametrize(("start", "end", "local_hour", "quiet"), [
    ("22:00", "07:00", 22, True), ("22:00", "07:00", 6, True),
    ("22:00", "07:00", 7, False), ("12:00", "14:00", 13, True),
    ("12:00", "14:00", 14, False),
])
def test_quiet_delivery_after_restart_is_persisted_once_and_waits_for_review(
    reminders, monkeypatch, start, end, local_hour, quiet,
):
    from app.core.goals.reminder_dispatcher import ReminderDispatcher
    from app.core.session.proactive_presence_mixin import ProactivePresenceMixin
    from app.web.rest import reminders_routes
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    host = ProactivePresenceMixin()
    host.session_key = "owner:chat"
    host._live_voice_session_active, host._turn_in_progress = True, False
    events, speech = [], []
    host._history_listeners = [events.append]
    host.speak_text = speech.append
    host._reminder_dispatcher = ReminderDispatcher(
        reminders, lambda: host.session_key, host._on_reminder_delivered,
    )
    app = FastAPI()
    reminders_routes.register(app, host)
    client = TestClient(app)
    created = client.post("/api/reminders", json={
        "text": "Bring the tuner", "due_at": "2026-10-01T08:00:00Z",
    }).json()["reminder"]
    url = "/api/reminders/quiet-hours"
    assert client.put(url, json={"enabled": True, "start": start, "end": start}).status_code == 400
    assert client.put(url, json={"enabled": True, "start": start, "end": end}).status_code == 200
    reopened = ReminderStore(ChatDatabase(reminders.db._db_path), reminders.user_id)
    host._reminder_dispatcher.store = reopened
    now = datetime(2026, 10, 2, local_hour, tzinfo=timezone.utc)
    monkeypatch.setattr(timephrase, "utcnow", lambda: now)
    monkeypatch.setattr(timephrase, "now", lambda: now)
    assert host._reminder_dispatcher.run_due() == 1
    row, = reopened.db.get_messages(host.session_key)
    assert row.role == ("system" if quiet else "assistant")
    assert row.dialogue_act == "reminder"
    assert len(events) == 1 and events[0]["role"] == "system"
    read = "/api/reminders?include_history=true"
    result = client.get(read).json()
    assert result["history"][0]["message_id"] == row.id
    assert [r["id"] for r in result["waiting"]] == ([created["id"]] if quiet else [])
    other = ReminderStore(reopened.db, "someone-else")
    other.acknowledge(created["id"])
    assert not other.list_waiting() and not other.quiet_hours()["enabled"]
    assert client.put(url, json={"enabled": False, "start": start, "end": end}).status_code == 200
    assert host._reminder_dispatcher.run_due() == 0
    assert speech == ([] if quiet else [row.content])
    assert len(client.get(read).json()["waiting"]) == int(quiet)
    assert client.post(f"/api/reminders/{created['id']}/acknowledge").status_code == 200
    assert not client.get(read).json()["waiting"]
    assert reopened.db.get_messages(host.session_key) == [row]


def test_reminder_rest_routes_are_user_scoped(reminders):
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.web.rest import reminders_routes

    app = FastAPI()
    session = SimpleNamespace(reminder_store=reminders, session_key="owner:chat")
    reminders_routes.register(app, session)
    client = TestClient(app)
    assert client.get("/api/reminders").json() == {"reminders": []}
    invalid = client.post("/api/reminders", json={"text": "Dentist", "due_at": "tomorrow"})
    assert invalid.status_code == 400
    result = client.post("/api/reminders", json={
        "text": "Dentist", "due_at": "2026-10-01T08:00:00Z",
    })
    assert result.status_code == 200
    reminder_id = result.json()["reminder"]["id"]
    assert client.get("/api/reminders").json()["reminders"][0]["id"] == reminder_id
    session.reminder_store = ReminderStore(reminders.db, "other")
    assert client.get("/api/reminders").json()["reminders"] == []
    assert client.delete(f"/api/reminders/{reminder_id}").status_code == 404
    session.reminder_store = reminders
    assert client.delete(f"/api/reminders/{reminder_id}").json()["reminder"]["cancelled_at"]
    assert client.get("/api/reminders").json()["reminders"] == []
    history = client.get("/api/reminders?include_history=true").json()["history"]
    assert [(r["id"], r["message_id"]) for r in history] == [(reminder_id, None)]
    session.reminder_store = ReminderStore(reminders.db, "other")
    assert client.get("/api/reminders?include_history=true").json()["history"] == []
