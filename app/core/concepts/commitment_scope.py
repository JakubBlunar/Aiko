"""Local-day scope for time-bound commitments in the conversational concept lane."""
from datetime import date
import re

from app.core.infra import timephrase

_DAY = re.compile(r"\b(?:tonight|today|tomorrow)\b", re.I)
_DATE = re.compile(r"\b(on|until|by|through|before) (\d{4}-\d\d-\d\d)\b", re.I)
_PLAN = re.compile(
    r"\b(?:promis(?:e[ds]?|ing)|commit(?:s|ted|ment)?|plans?|planned|intend(?:s|ed)?|"
    r"agreed|will|going to|tonight['’]s)\b|['’]ll\b", re.I)
_ACTION = re.compile(
    r"^(?:I|we|\w+)(?:['’]ll| (?:will|promis(?:e[ds]?) to|agreed to|plans? to|"
    r"intend(?:s|ed)? to)) (.{2,160}?) (tonight|today|tomorrow)[.!]?$", re.I)
_WITHDRAW = re.compile(
    r"^(?:I (?:withdraw|retract|take back) my|we (?:withdraw|retract|take back) our) "
    r"(?P<kind>promise|commitment|plan|agreement) to "
    r"(?P<action>.{2,160}?) (?P<day>tonight|today|tomorrow)[.!]?$", re.I)
_UNCLEAR = re.compile(
    r"\b(?:if|maybe|might|unless|never|not|instead|possibly|could|would)\b|[?;]", re.I)


def _renewed(host, concept, owner, now):
    """Only direct original wording can ground a moving day. No similarity search."""
    store = getattr(host, "_concept_store", None)
    db = getattr(host, "_chat_db", None)
    action = _ACTION.fullmatch(concept.label.strip())
    if not action or _UNCLEAR.search(concept.label) or not store or not db:
        return False
    subject = getattr(concept, "subject", "")
    speaker = {"user": "user", "aiko": "assistant", "relationship": "user"}.get(subject)
    name = {"user": getattr(host, "user_display_name", ""), "aiko": "I",
            "relationship": "we"}.get(subject)
    if not name or not re.match(re.escape(name) + r"\b", concept.label, re.I):
        return False
    edges = store.evidence_of(concept.concept_id)
    if len(edges) > 12:
        return False
    latest = None
    renewed = False
    pronoun = "we" if subject == "relationship" else "I"
    for edge in edges:
        if not str(edge.src_id).isdecimal() or edge.strength <= 0:
            continue
        mid = int(edge.src_id)
        if edge.src_type in ("memory", "moment"):
            memory_store = getattr(host, "_memory_store", None)
            memory = memory_store.get(mid) if memory_store else None
            if not memory or not memory.source_message_id:
                continue
            mid = memory.source_message_id
        elif edge.src_type != "message":
            continue
        row = db.get_message_row(mid)
        if (not row or row.role != speaker or not row.session_id.startswith(f"{owner}:")
                or row.session_id.endswith(":noremember")):
            continue
        stamp = timephrase.parse_iso(row.created_at)
        if not stamp or stamp > now or stamp.astimezone(now.tzinfo).date() != now.date():
            continue
        content = row.content.strip()
        if not re.match(pronoun + r"\b", content, re.I):
            continue
        order = stamp, int(mid)
        if latest is not None and order <= latest:
            continue
        withdrawal = _WITHDRAW.fullmatch(content)
        source = withdrawal or _ACTION.fullmatch(content)
        if not source or tuple(s.casefold() for s in source.groups()[-2:]) != tuple(
                s.casefold() for s in action.groups()):
            continue
        if withdrawal:
            kind = withdrawal["kind"].casefold()
            if "promis" in concept.label.casefold() and kind != "promise":
                continue
            if "agreed" in concept.label.casefold() and kind != "agreement":
                continue
            latest, renewed = order, False
            continue
        if edge.polarity <= 0:
            continue
        if "promis" in concept.label.lower() and not re.match(
                r"(?:I|we) promise to\b", content, re.I):
            continue
        if "agreed" in concept.label.lower() and not re.match(
                r"(?:I|we) agreed to\b", content, re.I):
            continue
        latest, renewed = order, True
    return renewed


def relative_commitment(concept):
    label = getattr(concept, "label", "") or ""
    return (getattr(concept, "kind", None) != "boundary"
            and bool(_DAY.search(label) and _PLAN.search(label)))


def commitment_current(host, concept, owner):
    """Withhold ungrounded current promises without aging a separate routine."""
    label = getattr(concept, "label", "") or ""
    if getattr(concept, "kind", None) == "boundary" or not _PLAN.search(label):
        return True
    if _DAY.search(label):
        return _renewed(host, concept, owner, timephrase.now())
    dates = _DATE.findall(label)
    if len(dates) != 1:
        return not dates
    qualifier, raw = dates[0]
    try:
        until = date.fromisoformat(raw)
    except ValueError:
        return False
    today = timephrase.now().date()
    return today < until if qualifier.casefold() in {"until", "before"} else today <= until


def commitment_heading(subject, name):
    """Make the speaker explicit even when the nearby habit belongs to both."""
    if subject == "user":
        return (f"{name} (the person asking) made this commitment. Say 'you' for {name}. "
                "Use only what was promised here. Habits are separate:")
    if subject == "aiko":
        return ("Your own commitment for this occasion. Speak as 'I'. "
                "A shared habit alone makes no commitment for the other person:")
    return (f"A shared commitment reported by {name} for this occasion. "
            "Keep the scope of the direct statement separate from any habit:")
