"""The shared keepsake box and its signed paper notes."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from difflib import SequenceMatcher
from hashlib import sha256
from typing import Any

from app.core.infra import timephrase

KEEPSAKE_BOX_SLUG = "shared_keepsake_box"
NOTE_MAX_LENGTH = 600
NOTE_PAGE_SIZE = 10


class ProtectedKeepsakeBox(ValueError):
    def __init__(self) -> None:
        super().__init__("Our keepsake box is protected and stays on the bookshelf.")


class KeepsakeBoxUnavailable(LookupError):
    pass


def is_keepsake_box(item: Any) -> bool:
    return item.slug == KEEPSAKE_BOX_SLUG and item.given_by == "household"


def _note(row: tuple) -> dict[str, Any]:
    note_id, author, text, created_at = row
    return {"id": note_id, "author": author, "text": text, "created_at": created_at}


def slip_revision(note: dict) -> str:
    digest = sha256(note["text"].encode("utf-8")).hexdigest()[:12]
    return f"{note['id']}-{digest}"


def _validated_text(text):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= NOTE_MAX_LENGTH:
        raise ValueError(f"Write a note of 1 to {NOTE_MAX_LENGTH} characters.")
    return text.strip()


def _slip_words(text):
    return [w for w in re.findall(r"[\w']+", text.casefold()) if w not in {"a", "an", "the"}]


def _similar_slip(words, previous):
    if min(len(words), len(previous)) < 6:
        return False
    if SequenceMatcher(None, previous, words).ratio() >= .72:
        return True
    shared = set(words) & set(previous)
    return len(shared) >= 6 and len(shared) / len(set(words) | set(previous)) >= .68


class KeepsakeBoxMixin:
    def keepsake_box_item(self):
        with self._lock:
            return next((item for item in self._items.values() if is_keepsake_box(item)), None)

    def ensure_keepsake_box(self) -> bool:
        """Add the fixture to an existing apartment or restore it after a reset."""
        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                shelf = conn.execute(
                    "SELECT l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
                    "WHERE s.origin='builtin' AND l.slug='bookshelf'",
                ).fetchone()
                if shelf is None or conn.execute(
                    "SELECT 1 FROM world_items WHERE slug=? AND given_by='household'",
                    (KEEPSAKE_BOX_SLUG,),
                ).fetchone():
                    return False
                latest_id = conn.execute("SELECT max(id) FROM world_keepsake_notes").fetchone()[0]
                state = json.dumps({"home_essential": True, "keepsake_latest_note_id": latest_id})
                at = timephrase.utcnow().isoformat()
                conn.execute(
                    "INSERT INTO world_items (slug,name,description,kind,location_id,"
                    "home_location_id,state_json,given_by,created_at,updated_at) "
                    "VALUES (?,?,?,'decor',?,?,?,'household',?,?)",
                    (KEEPSAKE_BOX_SLUG, "Our keepsake box",
                     "A small box for notes about our moments.",
                     shelf[0], shelf[0], state, at, at),
                )
            self._reload_mirror()
        return True

    def _keepsake_box_id(self, conn, item_id: int | None) -> int:
        row = conn.execute(
            "SELECT id FROM world_items WHERE slug=? AND given_by='household' "
            "AND (? IS NULL OR id=?)",
            (KEEPSAKE_BOX_SLUG, item_id, item_id),
        ).fetchone()
        if row is None:
            raise KeepsakeBoxUnavailable("The shared keepsake box is unavailable.")
        return row[0]

    def read_keepsake_notes(
        self, *, before_id: int | None = None, item_id: int | None = None,
        limit: int = NOTE_PAGE_SIZE,
    ) -> dict[str, Any]:
        if type(limit) is not int or not 1 <= limit <= NOTE_PAGE_SIZE:
            raise ValueError(f"limit must be between 1 and {NOTE_PAGE_SIZE}.")
        if before_id is not None and (
            type(before_id) is not int or not 0 < before_id <= 2**63 - 1
        ):
            raise ValueError("before_id must be a positive note ID.")
        conn = self._get_conn()
        query = "SELECT id,author,text,created_at FROM world_keepsake_notes"
        params = (limit + 1,)
        if before_id is not None:
            query += " WHERE id < ?"
            params = (before_id, *params)
        with self._home_action_lock:
            self._keepsake_box_id(conn, item_id)
            rows = conn.execute(query + " ORDER BY id DESC LIMIT ?", params).fetchall()
        return {
            "notes": [_note(row) for row in rows[:limit]],
            "next_before_id": rows[limit - 1][0] if len(rows) > limit else None,
        }

    def keepsake_note_counts(self) -> dict[str, int]:
        """Count signed slips across the whole box, independently of the page or chat turn."""
        counts = {"aiko": 0, "user": 0}
        conn = self._get_conn()
        self._keepsake_box_id(conn, None)
        counts.update(conn.execute(
            "SELECT author, count(*) FROM world_keepsake_notes GROUP BY author"
        ).fetchall())
        return {"total": sum(counts.values()), **counts}

    def revise_latest_aiko_note(self, text: str, revision: str) -> dict[str, Any]:
        """Replace only the last slip she signed, provided she saw this wording."""
        text = _validated_text(text)
        if not isinstance(revision, str) or not re.fullmatch(
            r"[1-9]\d{0,18}-[a-f0-9]{12}", revision
        ):
            raise ValueError("Read the latest Aiko slip and use its revision to edit it.")
        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                box_id = self._keepsake_box_id(conn, None)
                latest = conn.execute(
                    "SELECT id,author,text,created_at FROM world_keepsake_notes "
                    "WHERE author='aiko' ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if latest is None or str(latest[0]) != revision.partition("-")[0]:
                    raise ValueError("Only your latest signed slip can be revised. Read the box.")
                note = _note(latest)
                if note["text"] == text:
                    return {**note, "already_saved": True}
                if slip_revision(note) != revision:
                    raise ValueError("That slip has changed. Read it again before revising.")
                conn.execute("UPDATE world_keepsake_notes SET text=? WHERE id=?",
                             (text, note["id"]))
                at = timephrase.utcnow().isoformat()
                conn.execute("UPDATE world_items SET updated_at=?, state_json=json_set("
                             "state_json,'$.keepsake_last_edit',?,'$.keepsake_edited_note_id',?) "
                             "WHERE id=?", (at, at, note["id"], box_id))
            with self._lock:
                box = self._items.get(box_id)
                if box is not None:
                    box.state = {**box.state, "keepsake_last_edit": at,
                                 "keepsake_edited_note_id": note["id"]}
                    box.updated_at = at
        return {**note, "text": text, "revised": True}

    def add_keepsake_note(self, text: str, *, author: str, request_key: str | None = None,
                          item_id: int | None = None, review_similar: bool = False,
                          distinct_from: int | None = None) -> dict[str, Any]:
        text = _validated_text(text)
        if request_key is not None and (
            not isinstance(request_key, str) or not 1 <= len(request_key) <= 128
        ):
            raise ValueError("Invalid note request key.")
        at = timephrase.utcnow().isoformat()
        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                box_id = self._keepsake_box_id(conn, item_id)
                if review_similar and author == "aiko":
                    existing = conn.execute(
                        "SELECT id,author,text,created_at FROM world_keepsake_notes "
                        "WHERE author=? AND request_key=?", (author, request_key),
                    ).fetchone()
                    if existing:
                        if existing[2] != text:
                            # Chat keys include the hash of the original inscription.
                            # An old retry must not undo a subsequent edit.
                            digest = sha256(text.encode("utf-8")).hexdigest()
                            if not request_key.endswith(":" + digest):
                                raise ValueError("That request key already saved a different note.")
                            return {**_note(existing), "already_saved": True}
                        return _note(existing)
                    since = (timephrase.utcnow() - timedelta(minutes=10)).isoformat()
                    recent = conn.execute(
                        "SELECT id,author,text,created_at FROM world_keepsake_notes "
                        "WHERE author=? AND (created_at>=? OR id=("
                        "SELECT json_extract(state_json,'$.keepsake_edited_note_id') "
                        "FROM world_items WHERE id=? AND json_extract("
                        "state_json,'$.keepsake_last_edit')>=?)) ORDER BY id DESC LIMIT 10",
                        (author, since, box_id, since),
                    ).fetchall()
                    words = _slip_words(text)
                    for row in recent:
                        previous = _slip_words(row[2])
                        if text.casefold() == row[2].casefold() or (words and previous == words):
                            return {**_note(row), "already_saved": True}
                    if recent and distinct_from != recent[0][0]:
                        similar = _similar_slip(words, _slip_words(recent[0][2]))
                        return {**_note(recent[0]), "review": (
                            "review_similar_note" if similar else "review_recent_note")}
                cursor = conn.execute(
                    "INSERT INTO world_keepsake_notes (author,text,created_at,request_key) "
                    "VALUES (?,?,?,?) ON CONFLICT(author,request_key) DO NOTHING",
                    (author, text, at, request_key),
                )
                if cursor.rowcount == 0:
                    saved = _note(conn.execute(
                        "SELECT id,author,text,created_at FROM world_keepsake_notes "
                        "WHERE author=? AND request_key=?", (author, request_key),
                    ).fetchone())
                    if saved["text"] != text:
                        raise ValueError("That request key already saved a different note.")
                    return saved
                note_id = cursor.lastrowid
                conn.execute(
                    "UPDATE world_items SET state_json=json_set(state_json,"
                    "'$.keepsake_latest_note_id',?), updated_at=? WHERE id=?",
                    (note_id, at, box_id),
                )
            with self._lock:
                box = self._items.get(box_id)
                if box is not None:
                    box.state = {**box.state, "keepsake_latest_note_id": note_id}
                    box.updated_at = at
        return _note((note_id, author, text, at))
