"""Viewer confirmation of series numbering and matching local dialogue."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.conversation.media_thread import MediaThreadStore
from app.core.conversation.show_sources import ShowSources, network_allowed


class SourceChange(BaseModel):
    action: Literal["pin", "remove", "clear", "lines", "forget_lines",
                    "enable_auto", "disable_auto"]
    bookmark: int | None = Field(default=None, gt=0, strict=True)
    show: int | None = Field(default=None, gt=0, le=9999999, strict=True)
    season: int | None = Field(default=None, gt=0, le=999, strict=True)
    data: str = Field(default="", max_length=500000)


def register(app, session):
    def sources():
        owner = session.user_id
        store = MediaThreadStore(session._chat_db, session.session_key, user_id=owner)
        return ShowSources(store, lambda: network_allowed(session, owner))

    @app.get("/api/knowledge/shows")
    def shows():
        return sources().snapshot()

    @app.post("/api/knowledge/shows")
    def change(event: SourceChange):
        try:
            return sources().change(**event.model_dump())
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
