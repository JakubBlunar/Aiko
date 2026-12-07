"""Tap controls for the active chat's hands-free walkthrough."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.conversation.walkthrough import current_card, tap


class Tap(BaseModel):
    opening_id: int = Field(gt=0)
    version: int = Field(gt=0)
    action: Literal["again", "back", "next", "end"]


def register(app, session, hub):
    def active_db(key):
        if key != session.session_key:
            raise HTTPException(409, "The active chat has changed.")
        return session._chat_db

    @app.get("/api/sessions/{key}/walkthrough")
    def card(key: str):
        return current_card(active_db(key), key)

    @app.post("/api/sessions/{key}/walkthrough")
    def navigate(key: str, event: Tap):
        state, reply = tap(active_db(key), key, event.opening_id, event.version, event.action)
        if reply:
            hub.broadcast({"type": "walkthrough_changed", "session": key})
            if key == session.session_key:
                session.speak_text(reply)
        return state
