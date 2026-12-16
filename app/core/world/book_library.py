"""Opt-in whole books. Keep text out of room snapshots and select one passage by position."""
import hashlib
import json

from app.core.infra import timephrase
from app.core.world.reading_privacy import PRIVATE_PHRASE_WORDS, _words


def receipt_hash(state):
    fields = ("edition", "title", "progress", "total", "last_read_excerpt")
    return hashlib.sha256(json.dumps([state.get(k) for k in fields]).encode()).hexdigest()


def _prepare(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS world_book_pages (
            item_id INTEGER NOT NULL REFERENCES world_items(id) ON DELETE CASCADE,
            number INTEGER NOT NULL, body TEXT NOT NULL,
            PRIMARY KEY(item_id, number)
        ) WITHOUT ROWID
    """)
    # Index normalized phrases across passage boundaries once, at explicit import.
    conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS world_book_search
                    USING fts5(words, credits, tokenize='ascii')""")
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS world_book_remove AFTER DELETE ON world_items
        WHEN OLD.slug LIKE 'library_%'
        BEGIN
            DELETE FROM world_book_search WHERE rowid = OLD.id;
        END
    """)


def page(conn, item_id, number):
    found = conn.execute("SELECT body FROM world_book_pages WHERE item_id=? AND number=?",
                         (item_id, number)).fetchone()
    if not found:
        raise ValueError("Missing library passage")
    return found[0]


def next_page(conn, item):
    state = item["state"]
    if state.get("library_book"):
        return page(conn, item["id"], state["progress"] + 1)
    return None


class BookLibraryMixin:
    def import_book(self, book, shelf):
        from app.core.world.world_store import _now_iso

        conn = self._get_conn()
        title = book["title"]
        slug = "library_" + book["edition"]
        pages = book["passages"]
        state = dict(library_book=True, private_reading=True, title=title, author=book["author"],
                     edition=book["edition"], text_unit="passage", total=len(pages),
                     progress=0, status="unread")
        words = " ".join(_words(" ".join(pages)))
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                if not conn.execute("SELECT 1 FROM world_locations WHERE id=? AND slug='bookshelf'",
                                    (shelf,)).fetchone():
                    raise ValueError("Choose your bookshelf.")
                if conn.execute("SELECT 1 FROM world_items WHERE slug=?", (slug,)).fetchone():
                    raise ValueError("This file is already in the library. Progress was kept.")
                _prepare(conn)
                now = _now_iso()
                item_id = conn.execute("""
                    INSERT INTO world_items (slug,name,description,kind,consumable,quantity,
                        location_id,home_location_id,state_json,created_at,updated_at)
                    VALUES (?,?,'','book',0,1,?,?,?,?,?)
                """, (slug, title, shelf, shelf, json.dumps(state), now, now)).lastrowid
                conn.executemany("INSERT INTO world_book_pages VALUES (?,?,?)",
                                 ((item_id, i, body) for i, body in enumerate(pages, 1)))
                credits = " ".join(_words(" ".join((title, book["author"], book["edition"]))))
                conn.execute("INSERT INTO world_book_search(rowid,words,credits) VALUES (?,?,?)",
                             (item_id, words, credits))
            self._reload_mirror()
            return self.get_item(item_id)

    def book_page(self, item_id, number):
        return page(self._get_conn(), item_id, number)

    def private_book_match(self, words):
        conn = self._get_conn()
        if not words or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='world_book_pages'"
        ).fetchone():
            return False
        # A book inside a closed box is absent from the exposed room mirror.
        # Its credits still need to remain private.
        if len(words) > 256:
            return True
        labels = ['credits : "' + w + '"' for w in set(words) if len(w) >= 5]
        # FTS only receives pre-tokenized words inside quoted phrases.
        width = min(len(words), PRIVATE_PHRASE_WORDS)
        phrases = ['"' + " ".join(words[i:i + width]) + '"'
                   for i in range(len(words) - width + 1)] + labels
        return any(conn.execute(
            "SELECT 1 FROM world_book_search WHERE world_book_search MATCH ? LIMIT 1",
            (" OR ".join(phrases[i:i + 32]),)
        ).fetchone() for i in range(0, len(phrases), 32))

    def advance_library_book(self, item):
        """Guard idle progress against another reader or a stale plan."""
        from app.core.world.room_evolution import available_book_step

        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT state_json FROM world_exposed_items WHERE id=? AND location_id IS ?",
                    (item.id, item.location_id)).fetchone()
                if not row:
                    return None
                state = json.loads(row[0])
                if state != item.state or state["progress"] >= state["total"]:
                    return None
                step = available_book_step(state, page(conn, item.id, state["progress"] + 1))
                if not step:
                    return None
                updated = step[0]
                updated["last_read_at"] = timephrase.utcnow().isoformat()
                updated["home_action_revision"] = state.get("home_action_revision", 0) + 1
                conn.execute("UPDATE world_items SET state_json=?,updated_at=? WHERE id=?",
                             (json.dumps(updated), updated["last_read_at"], item.id))
            self._reload_mirror()
            return self.get_item(item.id)
