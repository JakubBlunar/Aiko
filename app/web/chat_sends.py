"""Deduplicate deliberate sends while they wait for the single chat consumer."""
from __future__ import annotations

import re
import threading


class ChatSends:
    def __init__(self) -> None:
        self._active: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def reserve(self, session, command: dict, busy: bool):
        key = command.get("session"), command.get("client_send_id")
        if key[0] != session.session_key:
            raise ValueError("This send belongs to another conversation.")
        if not isinstance(key[1], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", key[1]):
            raise ValueError("Invalid message send ID.")
        with self._lock:
            saved = session.find_chat_send(*key)
            if saved:
                return None, saved
            if key in self._active:
                return None, None
            if busy:
                raise ValueError("Wait for the current reply to finish before retrying.")
            self._active.add(key)
            return key, None

    def finish(self, key: tuple[str, str]) -> None:
        with self._lock:
            self._active.discard(key)
