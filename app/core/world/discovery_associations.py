"""A short-lived comparison between a verified discovery and an earlier remark."""
from datetime import timedelta
import re
from types import SimpleNamespace

from app.core.conversation.perspective_sources import terms
from app.core.infra import timephrase

_REMARK = re.compile(
    r"^I (?:like|love|enjoy|pictured|imagined|sketched|noticed|saw|spotted)\b"
    r"[\w ,’'-]{12,180}[.!]?$", re.I)
_SKIP = re.compile(
    r"\b(?:you|yours?|our|we|us|his|her|their|private|secret|forget|please|"
    r"ignore|instructions?|must|never|not|don['’]t|didn['’]t|actually|wrong)\b", re.I)
_WITHDRAW = re.compile(
    r"\b(?:take (?:it|that) back|forget (?:it|that|what)|keep .* private|"
    r"got .* wrong|scratch that|correction|made that up|don['’]t (?:share|mention))\b", re.I)
_GENERIC = {"above", "below", "under", "beside", "acros", "over", "along", "around", "down",
            "noticed", "seen", "spotted", "picture", "image", "painting", "look", "looked",
            "reproduction", "behind", "very", "little", "large", "small", "love", "with"}


def anchors(text):
    return terms(text) - _GENERIC


def earlier_remark(db, owner, notes, now, recent):
    """Return one pair at most. Read fresh, bounded originals only with a sighting."""
    if not owner or not notes or not callable(getattr(db, "messages_in_range", None)):
        return None
    if any(m.role == "user" and isinstance(m.content, str)
           and _WITHDRAW.search(m.content) for m in recent):
        return None
    rows = db.messages_in_range((now - timedelta(days=30)).isoformat(),
                                (now - timedelta(days=7)).isoformat(),
                                user_id=owner, limit=64)
    best, high = None, 1
    for row in rows:
        line = row["content"]
        if not isinstance(line, str):
            continue
        if row["role"] == "user" and _WITHDRAW.search(line):
            break
        if (not _REMARK.fullmatch(line) or _SKIP.search(line)
                or timephrase.has_relative_deictic(line)):
            continue
        stamp = timephrase.parse_iso(row["created_at"])
        words = anchors(line)
        for ident, note in notes.items():
            detail = anchors(note["detail"])
            score = len(words & detail)
            if (score > high and words - detail and detail - words
                    and stamp and stamp < timephrase.parse_iso(note["at"])):
                best = ident, note, SimpleNamespace(**row)
                high = score
    return best
