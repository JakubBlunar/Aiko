"""Retain the day answer with the named occasion, independent of the assistant's guess."""
from datetime import timedelta
import re

from app.core.infra import timephrase

_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_OPEN = re.compile(
    r"about ((?:my|our|the) [\w'-]+(?: [\w'-]+){0,6}?) (?:last|this) week(?:\.{1,3}|…)", re.I)
_CHECK = re.compile(
    rf"(?:was (?:it|that) {_DAY}|(?:it|that) was {_DAY},? wasn['’]t it|{_DAY})\?", re.I)
_ANSWER = re.compile(
    rf"(?P<day>(?:it was |maybe |I think it was ){_DAY}(?:, not {_DAY})?[.!]"
    r"(?: I['’]m not sure (?:which|what) day\.)?) "
    r"(?:(?P<aside>It (?:hurts|bothers me|upsets me) that you (?:keep )?"
    r"(?:getting it wrong|got it wrong|forgetting)\.) )?"
    r"(?P<story>[\w ’'-]{5,130}[.!])", re.I)


_TOPIC = r"(?:my|our|the) [\w'-]+(?: [\w'-]+){0,5}"
_UPDATE = re.compile(rf"(?P<event>{_TOPIC})\. (?P<body>.+)", re.I)
_ORIGINAL = re.compile(
    rf"(?P<event>{_TOPIC}) was (?:on )?(?P<day>{_DAY})\. (?P<story>[\w ’'-]{{4,110}}[.!])",
    re.I)


def day_details(words):
    """Keep a whole date claim, including uncertainty, alongside its own story."""
    if len(words) > 225 or timephrase.has_relative_deictic(words):
        return None
    if first := _ORIGINAL.fullmatch(words):
        return first["event"], first["day"], first["story"]
    if update := _UPDATE.fullmatch(words):
        topic, body = update["event"], update["body"]
        if body.startswith(topic + " was "):
            body = "It" + body[len(topic):]
        if (match := _ANSWER.fullmatch(body)) and not match["aside"]:
            return topic, match["day"], match["story"]
    return None


def named_day(words):
    details = day_details(words)
    return details[0] if details else ""


def unsupported_next_event(content, source):
    """Uncertainty about an occasion's day does not introduce another occurrence."""
    if not re.search(r"\b(?:next|upcoming|forthcoming|scheduled|planned|booked)\b", content, re.I):
        return False
    event = named_day(source)
    if not event or re.search(
            r"\b(?:next|upcoming|forthcoming|scheduled|planned|booked|will|going to|coming)\b"
            r"|['’]ll\b", source, re.I):
        return False
    name = event.partition(" ")[2]
    return bool(re.search(
        rf"\b(?:next|upcoming|forthcoming) {re.escape(name)}\b"
        rf"|\b{re.escape(name)} (?:is |has been )?(?:scheduled|planned|booked) for\b",
        content, re.I))


def day_parts(words):
    """Quote each span separately if the answer includes feedback about the mistake."""
    match = _ANSWER.fullmatch(words)
    if not match:
        return ()
    return (match["day"], match["story"]) if match["aside"] else (words,)


def day_note(item, rows, session_key, user_name):
    if (item.get("kind") not in {"event", "fact"}
            or item.get("basis", "reported") not in {"reported", "stated", "explicit correction"}
            or item.get("destination", "memory") != "memory"
            or item.get("temporal_type") not in {"past_event", "durable"}
            or any(item.get(k) is not None for k in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "event_time", "event_time_evidence", "item_context"))):
        return item
    evidence = item.get("evidence")
    if (not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int):
        return item
    cite = evidence[0]
    for i, row in enumerate(rows):
        if row.id != cite["message_id"]:
            continue
        quote = cite.get("quote")
        # Salvage only an entire, literal date correction. Never use the
        # model's label to infer a correction or admit its paraphrase.
        correction = item.get("basis") == "explicit correction"
        if correction:
            if (item["temporal_type"] != "past_event" or not isinstance(quote, str)
                    or quote != row.content or not (parts := day_details(quote))
                    or not re.fullmatch(rf"It was {_DAY},? not {_DAY}[.!]", parts[1], re.I)):
                return item
        if (row.role == "user" and row.session_id == session_key and named_day(row.content)
                and isinstance(quote, str) and len(quote) >= 6 and quote in row.content
                and (correction or item.get("basis", "reported") == "reported")):
            return dict(content=f'{user_name} said, “{row.content}”', kind="event",
                        temporal_type="past_event", basis="reported",
                        salience=item.get("salience", .5),
                        evidence=[dict(message_id=row.id, quote=row.content)])
        if correction or i < 2 or item["temporal_type"] != "past_event":
            return item
        first, check = rows[i - 2:i]
        if ((first.role, check.role, row.role) != ("user", "assistant", "user")
                or any(r.session_id != session_key for r in (first, check, row))
                or first.id + 1 != check.id or check.id + 1 != row.id
                or not (start := _OPEN.fullmatch(first.content))
                or not _CHECK.fullmatch(check.content)
                or not (answer := _ANSWER.fullmatch(row.content))
                or cite.get("quote") not in (row.content, answer["story"])
                or timephrase.has_relative_deictic(row.content + " " + start[1])):
            return item
        times = [timephrase.parse_iso(getattr(r, "created_at", None)) for r in (first, check, row)]
        if (not all(times) or not times[0] <= times[1] <= times[2]
                or times[2] - times[0] > timedelta(minutes=15)):
            return item
        wording = " Then ".join(f'“{span}”' for span in day_parts(row.content))
        return dict(content=f'{user_name} mentioned “{start[1]}” and said {wording}',
                    kind="event", temporal_type="past_event", basis="reported",
                    salience=item.get("salience", .5),
                    evidence=[dict(message_id=first.id, quote=start[1]),
                              dict(message_id=row.id, quote=row.content)])
    return item
