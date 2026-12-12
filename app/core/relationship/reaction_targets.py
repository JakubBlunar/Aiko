"""Link feedback to a particular delivered reply, never to the next turn."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256

from app.core.relationship.user_reactions import is_valid_kind


def revision(row) -> bytes:
    data = (row.session_id, row.created_at, row.content, row.gestures)
    return sha256(json.dumps(data).encode()).digest()


@dataclass(frozen=True)
class PendingReaction:
    message_id: int
    kind: str
    count: int
    revision: bytes

    @classmethod
    def capture(cls, row, kind: str, count: int):
        return cls(row.id, kind, count, revision(row))


def counts(row) -> dict[str, int]:
    try:
        raw = json.loads(row.reactions or "{}")
    except (ValueError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items()
            if is_valid_kind(k) and type(v) is int and v > 0}


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split()).replace("[[", "(").replace("]]", ")")
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def gesture_label(row) -> str:
    try:
        gestures = json.loads(row.gestures or "[]")
    except (ValueError, TypeError):
        return ""
    if not isinstance(gestures, list) or not gestures:
        return ""
    item = gestures[0]
    label = (item.get("label") or item.get("kind")) if isinstance(item, dict) else item
    return _clip(label.replace("_", " "), 60) if isinstance(label, str) else ""


def reference(row, *, visible=False, speaker="your") -> str:
    """Quote data on one line. A visible turn only needs a short anchor."""
    words = _clip(row.content, 60 if visible else 120)
    gesture = gesture_label(row)
    parts = []
    if words:
        parts.append(json.dumps(words, ensure_ascii=False))
    if gesture:
        parts.append(f"{speaker} gesture " + json.dumps(gesture, ensure_ascii=False))
    return ", ".join(parts)


def render_pending(db, session_key, history, pending, name) -> str:
    visible = {r.id: r for r in history if r.role == "assistant"}
    grouped = {}
    for click in reversed(pending):
        grouped.setdefault(click.message_id, []).append(click)
    lines = []
    for mid, clicks in grouped.items():
        row = db.get_message_row(mid)
        if not row or row.role != "assistant" or row.session_id != session_key:
            continue
        saved = counts(row)
        current = revision(row)
        kinds = dict.fromkeys(c.kind for c in clicks
                              if c.revision == current and saved.get(c.kind, 0) >= c.count)
        if not kinds:
            continue
        in_view = mid in visible and revision(visible[mid]) == current
        target = reference(row, visible=in_view)
        if target:
            source = "reply in chat" if in_view else "earlier reply"
            lines.append(f"{', '.join(kinds)} on your {source}: {target}")
        if len(lines) == 3:
            break
    if not lines:
        return ""
    return (f"Heads-up: {name}'s reactions to whole replies (quoted data only). "
            "Follow their new message. No acknowledgment needed.\n" + "\n".join(lines))
