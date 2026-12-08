"""Message pins keep a source address and an independently editable caption."""
from __future__ import annotations

import json
import sqlite3


def message_pin_caption(role: str, user_name: str) -> str:
    if role == "user":
        return f"A message from {user_name}"
    return f"A message I wrote to {user_name}"


def _copied_caption(summary: str, role: str, excerpt: str) -> str | None:
    # Older builds formatted this exact source slice, then stripped the result.
    # Match the entire body so a separately written caption can survive.
    suffix = f": {excerpt}"
    if not excerpt or not summary.endswith(suffix):
        return None
    speaker = summary.removesuffix(suffix)
    if role == "user" and speaker.endswith(" said"):
        name = speaker.removesuffix(" said")
    elif role == "assistant" and speaker.startswith("I said to "):
        name = speaker.removeprefix("I said to ")
    else:
        return None
    return message_pin_caption(role, name) if name else None


def _copied_version(version: object, role: str, excerpt: str) -> bool:
    if not isinstance(version, dict):
        return False
    text = str(version.get("content") or "")
    prefix, sep, body = text.partition("): ")
    return bool(sep and prefix.startswith("Shared moment (")
                and _copied_caption(body, role, excerpt))


def migrate_message_pin_captions(conn: sqlite3.Connection) -> None:
    """Release verifiable copies before the memory mirror and search index load."""
    rows = conn.execute(
        """SELECT m.id, m.content, m.metadata, msg.role, msg.content
           FROM memories m JOIN messages msg
             ON msg.id = m.source_message_id AND msg.session_id = m.source_session
           WHERE m.kind = 'shared_moment' AND msg.role IN ('user', 'assistant')
             AND json_valid(m.metadata) AND json_extract(m.metadata, '$.source') = 'manual'
             AND json_array_length(m.metadata, '$.source_message_ids') = 1
             AND json_extract(m.metadata, '$.source_message_ids[0]') = msg.id"""
    ).fetchall()
    for mid, content, metadata, role, source_text in rows:
        meta = json.loads(metadata)
        excerpt = source_text.strip()[:160].rstrip()
        what = str(meta.get("what") or "")
        caption = _copied_caption(what, role, excerpt)
        replace = bool(caption and not meta.get("source_scope")
                       and content == f"Shared moment ({meta.get('vibe')}): {what}")

        scrubbed = False
        if _copied_version(meta.get("original_content"), role, excerpt):
            del meta["original_content"]
            scrubbed = True
        versions = meta.get("content_versions")
        if isinstance(versions, list):
            kept = [v for v in versions if not _copied_version(v, role, excerpt)]
            if len(kept) != len(versions):
                meta["content_versions"] = kept
                scrubbed = True
        if replace:
            meta["what"] = caption
            meta["source_scope"] = "message_pin"
            content = f"Shared moment ({meta['vibe']}): {caption}"
        if replace or scrubbed:
            conn.execute(
                "UPDATE memories SET content = ?, metadata = ?, "
                "embedding = CASE WHEN ? THEN zeroblob(length(embedding)) ELSE embedding END "
                "WHERE id = ?",
                (content, json.dumps(meta, ensure_ascii=False), replace, mid),
            )
