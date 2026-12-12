"""User-requested, one-shot reminders; independent of calendar appointments."""
from __future__ import annotations

import json
import re

from app.core.goals.calendar import absolute_time
from app.core.infra import timephrase


_FIELDS = (
    "id", "user_id", "text", "due_at", "fired_at", "cancelled_at", "source_session", "created_at",
)


class ReminderStore:
    def __init__(self, db, user_id: str) -> None:
        if not user_id:
            raise ValueError("A reminder owner is required.")
        self.db = db
        self.user_id = user_id

    def get(self, reminder_id: int) -> dict | None:
        row = self.db.execute_fetchone(
            f"SELECT {', '.join(_FIELDS)} FROM reminders WHERE user_id=? AND id=?",
            (self.user_id, reminder_id),
        )
        return dict(zip(_FIELDS, row, strict=True)) if row else None

    def create(self, text: str, due_at: str, *, source_session: str = "") -> dict:
        if not isinstance(text, str) or not (clean := " ".join(text.split())) or len(clean) > 500:
            raise ValueError("Reminder text must contain 1-500 characters.")
        due = absolute_time(due_at)
        if due <= timephrase.utcnow().isoformat(timespec="seconds"):
            raise ValueError("Reminder must be due in the future.")
        self.db.execute_commit(
            "INSERT OR IGNORE INTO reminders (user_id, text, due_at, source_session, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (self.user_id, clean, due, source_session,
             timephrase.utcnow().isoformat(timespec="seconds")),
        )
        row = self.db.execute_fetchone(
            "SELECT id FROM reminders WHERE user_id=? AND text=? AND due_at=? "
            "AND fired_at IS NULL AND cancelled_at IS NULL ORDER BY id DESC LIMIT 1",
            (self.user_id, clean, due),
        )
        return self.get(row[0])

    def list_pending(self, *, limit: int = 100) -> list[dict]:
        rows = self.db.execute_fetchall(
            f"SELECT {', '.join(_FIELDS)} FROM reminders WHERE user_id=? "
            "AND fired_at IS NULL AND cancelled_at IS NULL ORDER BY due_at, id LIMIT ?",
            (self.user_id, max(1, min(int(limit), 100))),
        )
        return [dict(zip(_FIELDS, row, strict=True)) for row in rows]

    def list_history(self, *, limit: int = 100) -> list[dict]:
        fields = (*_FIELDS, "message_id")
        rows = self.db.execute_fetchall(
            f"SELECT {', '.join(fields)} FROM reminders WHERE user_id=? "
            "AND (fired_at IS NOT NULL OR cancelled_at IS NOT NULL) "
            "ORDER BY COALESCE(fired_at, cancelled_at) DESC, id DESC LIMIT ?",
            (self.user_id, max(1, min(int(limit), 100))),
        )
        return [dict(zip(fields, row, strict=True)) for row in rows]

    def quiet_hours(self) -> dict:
        saved = self.db.kv_get(f"reminders.quiet:{self.user_id}")
        return json.loads(saved) if saved else {"enabled": False, "start": "22:00", "end": "07:00"}

    def set_quiet_hours(self, enabled: bool, start: str, end: str) -> dict:
        clock_time = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
        if type(enabled) is not bool or not all(
            isinstance(t, str) and re.fullmatch(clock_time, t) for t in (start, end)
        ):
            raise ValueError("Choose local start and end times in 24-hour format.")
        if enabled and start == end:
            raise ValueError("Choose different start and end times.")
        hours = {"enabled": enabled, "start": start, "end": end}
        self.db.kv_set(f"reminders.quiet:{self.user_id}", json.dumps(hours))
        return hours

    def list_waiting(self) -> list[dict]:
        fields = ("id", "text", "fired_at", "message_id")
        rows = self.db.execute_fetchall(
            "SELECT id, text, fired_at, message_id FROM reminder_waiting "
            "JOIN reminders ON id=reminder_id WHERE user_id=? ORDER BY fired_at, id LIMIT 100",
            (self.user_id,),
        )
        return [dict(zip(fields, row, strict=True)) for row in rows]

    def acknowledge(self, reminder_id: int) -> None:
        self.db.execute_commit(
            "DELETE FROM reminder_waiting WHERE reminder_id=? AND reminder_id IN "
            "(SELECT id FROM reminders WHERE user_id=?)", (reminder_id, self.user_id),
        )

    def deliver_next(self, session_id: str):
        if not session_id:
            raise ValueError("An active session is required to deliver a reminder.")
        hours = self.quiet_hours()
        now = timephrase.now().strftime("%H:%M")
        start, end = hours["start"], hours["end"]
        inside = start <= now < end if start <= end else now >= start or now < end
        return self.db.deliver_due_reminder(
            self.user_id, session_id, timephrase.utcnow().isoformat(timespec="seconds"),
            quiet=hours["enabled"] and inside,
        )

    def cancel(self, reminder_id: int) -> dict:
        if self.get(reminder_id) is None:
            raise ValueError("Reminder not found for this user.")
        self.db.execute_commit(
            "UPDATE reminders SET cancelled_at=? WHERE id=? AND user_id=? "
            "AND cancelled_at IS NULL AND fired_at IS NULL",
            (timephrase.utcnow().isoformat(timespec="seconds"), reminder_id, self.user_id),
        )
        return self.get(reminder_id)
