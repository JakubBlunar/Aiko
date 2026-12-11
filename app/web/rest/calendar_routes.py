"""Owner-scoped manual access to Aiko's local calendar."""
from fastapi import HTTPException, Query

from app.core.goals.calendar import CalendarStore


def register(app, session) -> None:
    def calendar() -> CalendarStore:
        return CalendarStore(session._chat_db, session.user_id)

    @app.get("/api/calendar")
    def list_events(starts_after: str, starts_before: str, page: int = Query(1, ge=1)) -> dict:
        page_size = 25
        try:
            rows = calendar().list_events(
                starts_after, starts_before, offset=(page - 1) * page_size, limit=page_size + 1,
            )
        except (ValueError, OverflowError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"events": rows[:page_size], "has_more": len(rows) > page_size}

    @app.post("/api/calendar")
    def create_event(payload: dict) -> dict:
        try:
            event = calendar().create(
                title=payload.get("title"), starts_at=payload.get("starts_at"),
                ends_at=payload.get("ends_at"), notes=payload.get("notes", ""),
                source_session=session.session_key,
            )
        except (ValueError, OverflowError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"event": event}

    @app.delete("/api/calendar/{event_id}")
    def cancel_event(event_id: str) -> dict:
        store = calendar()
        if store.get(event_id) is None:
            raise HTTPException(404, "Calendar event not found.")
        try:
            return {"event": store.update(event_id, cancel=True)}
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
