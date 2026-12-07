"""Together's single local board, shared by the connected clients."""
from dataclasses import asdict
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.relationship.table_game import apply_action, current


class BoardAction(BaseModel):
    version: int = Field(ge=0, strict=True)
    action: Literal["new", "move", "pause", "resume", "resign"]
    square: int | None = Field(default=None, ge=0, le=8, strict=True)


def register(app, session, hub):
    @app.get("/api/together/tic-tac-toe")
    def board():
        return current(session._chat_db)

    @app.post("/api/together/tic-tac-toe")
    def play(event: BoardAction):
        try:
            state, changed = apply_action(session._chat_db, event.version, event.action,
                                          event.square)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if changed:
            hub.broadcast({"type": "table_game_updated", "board": asdict(state)})
        return state
