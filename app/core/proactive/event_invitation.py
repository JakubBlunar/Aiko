"""Control whether to offer an optional check-in about a dated plan."""
import re
import sqlite3

from app.core.memory.plan_reports import CLOSED, _action_words, plan_progress


_RESERVED = re.compile(
    r"(?:^|[.!?]\s+)(?:please[ ,]+)?(?:"
    r"I(?:['’]ll| will) (?:tell you|let you know|bring it up|share (?:it|the news)) "
    r"(?:myself|(?:if|when|once) I(?:['’]m| am) ready|in my own time)|"
    r"(?:don['’]t|do not) ask(?: me)? (?:about (?:it|that)|how it went)|"
    r"let me (?:bring it up|tell you) (?:myself|when I['’]m ready))"
    r"[.!]?(?:\s|$)", re.I)


_ASKED = re.compile(
    r"(?:^|[.!?]\s+)(?:please |you can |can you |could you )?ask me "
    r"(?:how (?:it|that) went|about it (?:later|afterwards))[.!?]?\s*$", re.I)


def invitation(memory, store, owner):
    """Check original speaker turns even if the summary left out their boundary."""
    metadata = memory.metadata or {}
    if metadata.get("superseded_by") or metadata.get("consolidated_into"):
        return ""
    if plan_progress(memory, store)["status"] in CLOSED:
        return ""
    session = getattr(memory, "source_session", None)
    if not session:
        return "optional"
    if session.endswith(":noremember") or (":" in session and session.split(":", 1)[0] != owner):
        return ""
    admission = metadata.get("admission") or {}
    ids = {getattr(memory, "source_message_id", None)}
    if isinstance(admission, dict):
        ids.update(i for i in admission.get("source_message_ids") or () if type(i) is int)
    ids = sorted(i for i in ids if type(i) is int)
    if not ids:
        return "optional"
    if len(ids) > 16:
        return ""
    try:
        db = store._get_conn()
        asked = False
        for mid in ids:
            row = db.execute(
                "SELECT role,content FROM messages WHERE session_id=? AND id=?",
                (session, mid)).fetchone()
            if not row or (row[0] == "user" and _RESERVED.search(row[1])):
                return ""
            if row[0] == "user" and _ASKED.search(row[1]):
                asked = True
        return "asked" if asked else "optional"
    except sqlite3.Error:
        return ""


def invitation_open(memory, store, owner):
    return bool(invitation(memory, store, owner))


def offer_still_open(cue, store, chat_db, key, owner):
    """Check a pending cue again. A volunteered update can precede extraction."""
    if store is None:
        return True
    try:
        source = store.get(int(cue["source_id"]))
        if source is None or not invitation_open(source, store, owner):
            return False
        if (key or "").endswith(":noremember"):
            return False
        if key and hasattr(chat_db, "get_latest_user_message_id"):
            mid = chat_db.get_latest_user_message_id(key)
            latest = chat_db.get_message_row(mid) if mid else None
            if latest and (_RESERVED.search(latest.content)
                           or _action_words(latest.content) & _action_words(source.content)):
                return False
        return True
    except (AttributeError, TypeError, KeyError, ValueError, sqlite3.Error):
        return False
