"""Erase a transcript and only the durable entries selected by their message citations."""
from __future__ import annotations

import json

MESSAGE_KEYS = {"message_id", "source_message_id", "proposal_message_id", "assistant_message_id"}


def _cited(value, wanted):
    if isinstance(value, list):
        return any(_cited(item, wanted) for item in value)
    if not isinstance(value, dict):
        return False
    for key, item in value.items():
        if key in MESSAGE_KEYS:
            if type(item) is int and item in wanted:
                return True
        elif key in {"source_message_ids", "message_ids"} and isinstance(item, list):
            if any(type(mid) is int and mid in wanted for mid in item):
                return True
        elif _cited(item, wanted):
            return True
    return False


def cited_entries(conn, session_id, *, memories, diary):
    if not (memories or diary):
        return []
    wanted = {row[0] for row in conn.execute(
        "SELECT id FROM messages WHERE session_id=?", (session_id,))}
    if not wanted:
        return []
    owner = session_id.partition(":")[0]
    selected = []
    for mid, kind, source_session, direct, meta in conn.execute(
        "SELECT id, kind, source_session, source_message_id, metadata FROM memories "
        "WHERE source_message_id IS NOT NULL OR metadata IS NOT NULL"
    ):
        selected_kind = diary if kind == "diary" else memories
        if not selected_kind:
            continue
        if source_session and ":" in source_session and source_session.partition(":")[0] != owner:
            continue
        if direct in wanted:
            selected.append(mid)
            continue
        try:
            if meta and _cited(json.loads(meta), wanted):
                selected.append(mid)
        except (ValueError, TypeError):
            continue
    return selected


def delete_transcript(db, session_id, *, memories=False, diary=False):
    conn = db._get_conn()
    with conn:
        # Capture citations and remove their sources within the same writer transaction.
        conn.execute("BEGIN IMMEDIATE")
        retired = cited_entries(conn, session_id, memories=memories, diary=diary)
        for mid in retired:
            conn.execute("INSERT OR IGNORE INTO erased_vectors VALUES ('memory', '', ?)", (mid,))
            conn.execute("DELETE FROM memories WHERE id=?", (mid,))
        head = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='messages'").fetchone()
        if head:
            conn.execute("INSERT OR IGNORE INTO erased_vectors VALUES ('chat', ?, ?)",
                         (session_id, head[0]))
        count = conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,)).rowcount
        conn.execute("DELETE FROM session_summaries WHERE session_id=?", (session_id,))
        conn.execute("DELETE FROM thread_notes WHERE session_id=?", (session_id,))
        db._bump_history_edit_revision(session_id)
    return count, retired


def clean_vectors(db, rag):
    if rag is None:
        return
    conn = db._get_conn()
    for kind, session_id, upper in conn.execute(
        "SELECT kind, session_id, upper_id FROM erased_vectors"
    ).fetchall():
        if kind == "chat":
            rag.delete_messages_for_session(session_id, through_id=upper)
        else:
            rag.delete_memory(str(upper))
        with conn:
            conn.execute("DELETE FROM erased_vectors WHERE kind=? AND session_id=? AND upper_id=?",
                         (kind, session_id, upper))
