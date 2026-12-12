"""Local reminder management for the web and desktop clients."""
from __future__ import annotations

from fastapi import HTTPException

def register(app, session) -> None:
    @app.get("/api/reminders")
    def list_reminders(include_history: bool = False) -> dict:
        result = {"reminders": session.reminder_store.list_pending()}
        if include_history:
            result["history"] = session.reminder_store.list_history()
            result["quiet_hours"] = session.reminder_store.quiet_hours()
            result["waiting"] = session.reminder_store.list_waiting()
        return result

    @app.put("/api/reminders/quiet-hours")
    def set_quiet_hours(payload: dict) -> dict:
        try:
            return session.reminder_store.set_quiet_hours(
                payload.get("enabled"), payload.get("start"), payload.get("end"),
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/reminders/{reminder_id}/acknowledge")
    def acknowledge(reminder_id: int) -> dict:
        session.reminder_store.acknowledge(reminder_id)
        return {"acknowledged": True}

    @app.post("/api/reminders")
    def set_reminder(payload: dict) -> dict:
        try:
            reminder = session.reminder_store.create(
                payload.get("text"), payload.get("due_at"),
                source_session=session.session_key,
            )
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"reminder": reminder}

    @app.delete("/api/reminders/{reminder_id}")
    def cancel_reminder(reminder_id: int) -> dict:
        try:
            reminder = session.reminder_store.cancel(reminder_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        return {"reminder": reminder}
