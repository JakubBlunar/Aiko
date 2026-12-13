"""Resolve the particular earlier request a speaker dates, without replaying it."""
from datetime import datetime, timedelta, timezone
import re

from app.core.infra import timephrase


_DAY = (r"(?:yesterday|today|(?:on )?(?:\d{4}-\d{2}-\d{2}|(?:last )?(?:Monday|Tuesday|"
        r"Wednesday|Thursday|Friday|Saturday|Sunday)))")
_DATED = re.compile(rf"^when I asked(?: you)? (?P<day>{_DAY}),\s*(?P<request>.+)$", re.I)
_EFFECT = re.compile(
    r"\s+Did you (?:actually )?see (?:what happened (?:next|afterwards?)|the result)"
    r"(?:,? or (?:did you )?(?:just )?imagine it)?\?$", re.I)


def dated_request(text):
    match = _DATED.fullmatch(text.strip())
    if not match:
        return None
    request = match["request"]
    return match["day"], _EFFECT.sub("", request), bool(_EFFECT.search(request))


def prior_request(db, session, before, day, verb, target):
    if not before or not session or session.endswith(":noremember"):
        return None
    local = timephrase.parse_loose_datetime(day, past_weekday=True)
    if local is None or local.date() > timephrase.now().astimezone().date():
        return None
    # Local midnight at each end independently handles daylight-saving changes.
    midnight = datetime.combine(local.date(), datetime.min.time())
    bounds = [day.astimezone(timezone.utc).isoformat()
              for day in (midnight, midnight + timedelta(days=1))]
    rows = db.execute_fetchall(
        "SELECT id, content FROM messages WHERE session_id=? AND role='user' AND id < ? "
        "AND created_at >= ? AND created_at < ? ORDER BY created_at, id LIMIT 201",
        (session, before, *bounds))
    if len(rows) > 200:
        return None
    item = re.escape(target)
    requested = re.compile(
        rf"(?:please |(?:can|could|will|would) you (?:please )?|would you like to |"
        rf"you (?:can|could) ){verb} (?:the |our |my |your )?{item}"
        r"(?: for me| if you (?:like|feel like it))?[?!.]*(?: Up to you[.!]?)?", re.I)
    hits = [mid for mid, text in rows if requested.fullmatch(text.strip())]
    return hits[0] if len(hits) == 1 else None


def recorded_intention(db, session, source, before, verb, target):
    rows = db.get_messages_after(session, after_id=source, limit=1)
    if not rows or rows[0].role != "assistant" or rows[0].id >= before:
        return "", False
    text = rows[0].content
    action = rf"{verb} (?:it|(?:the |our |your |my )?{re.escape(target)})[.!]"
    choice = re.match(r"(?:I decided to |I chose to |I['’]ll )" + action, text, re.I)
    offer = re.match(r"(?:I could |I can offer to |I'd be happy to )" + action, text, re.I)
    statement = choice or offer
    if not statement:
        return "", False
    rest = text[statement.end():].strip()
    imagined = bool(re.fullmatch(
        rf"I (?:pictured|imagined|was imagining) (?:it|the {re.escape(target)}) "
        r"[^.!?;]+[.!]?", rest, re.I))
    if rest and not imagined:
        # A qualification or retraction can change the meaning of the first sentence.
        return "", False
    return ("I chose to" if choice else "I offered to") + f" {verb} it.", imagined
