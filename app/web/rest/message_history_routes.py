"""Per-message deletion and replacement of the latest assistant response."""
from __future__ import annotations

import logging
import threading

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.session.session_text_utils import sanitize_user_text

from app.core.session.message_history import HistoryConflict, HistoryMessageNotFound

log = logging.getLogger("app.web.server")


class RetryEdit(BaseModel):
    content: str


def register(app, session, hub) -> None:
    from app.web.server import _spawn_chat_turn

    @app.post("/api/sessions/{session_id}/messages/{message_id}/work")
    def start_message_work(session_id: str, message_id: int):
        try:
            return session.start_message_work(session_id, message_id)
        except HistoryMessageNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except HistoryConflict as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.delete("/api/sessions/{session_id}/messages/{message_id}")
    def delete_message(session_id: str, message_id: int) -> JSONResponse:
        try:
            deleted = session.delete_chat_message(session_id, message_id)
        except HistoryMessageNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except HistoryConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except Exception:
            log.exception("message deletion failed: session=%s message=%d", session_id, message_id)
            raise
        return JSONResponse({"session": session_id, "message_ids": deleted})

    @app.post("/api/sessions/{session_id}/messages/{message_id}/retry")
    def retry_message(
        session_id: str, message_id: int, edit: RetryEdit | None = None,
    ) -> JSONResponse:
        replacement = sanitize_user_text(edit.content) if edit else None
        if edit and not replacement:
            raise HTTPException(422, "Enter the corrected message before resending.")
        try:
            row = session.reserve_chat_retry(session_id, message_id, replacement)
        except HistoryMessageNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except HistoryConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        try:
            _spawn_chat_turn(
                session, hub, replacement or row.content, threading.Event(), retry_message_id=row.id,
            )
        except Exception:
            session.finish_chat_retry(row.id)
            log.exception("message resend could not start: session=%s message=%d", session_id, row.id)
            raise
        return JSONResponse({"session": session_id, "message_id": row.id}, status_code=202)
