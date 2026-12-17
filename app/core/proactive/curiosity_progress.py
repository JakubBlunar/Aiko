"""Carry only verified, per-question evidence across turns on the original seed."""
import re

from app.core.concepts.concept_support import revision_hash
from app.core.proactive.curiosity_answer import answered_parts, question_parts


def original(row):
    return str(row.payload.get("prompt_text") or row.text)


def _revision(row, message):
    return revision_hash([row.id, row.subject, original(row), message.session_id,
                          message.id, message.role, message.content])


def _source(row, db, session, mid):
    if (type(mid) is not int or not isinstance(session, str)
            or not session.startswith(row.user_id + ":") or not hasattr(db, "get_message_row")):
        return None
    message = db.get_message_row(mid)
    if message and message.role == "user" and message.session_id == session:
        return message
    return None


def current(row, db, session):
    """No answer text copied into the cue. A missing or changed turn loses its vote."""
    saved = row.payload.get("answer_parts")
    if not isinstance(saved, dict):
        return {}
    result = {}
    for kind in question_parts(original(row)):
        evidence = saved.get(kind)
        if isinstance(evidence, dict):
            source = _source(row, db, session, evidence.get("id"))
            if source and evidence.get("revision") == _revision(row, source):
                result[kind] = evidence
    return result


_RETRACT = re.compile(
    r"\b(?:not (?:yet )?(?:known|confirmed|sure)|unknown|undecided|unconfirmed|"
    r"changed|undetermined|wrong|to be confirmed|up in the air)\b", re.I)
_FIELDS = {"time": r"time|date|start time", "place": r"location|venue|place|room",
           "count": r"count|number", "color": r"colou?r", "material": r"material",
           "reason": r"reason"}


def _withdrawn(kind, subject, text):
    # Withhold a previously answered property if the speaker explicitly
    # reopens that property for the same subject. Don't infer a new value.
    target = re.escape(subject.split(" of ")[-1].strip())
    field = _FIELDS[kind]
    return any(_RETRACT.search(line) and re.search(
        rf"\b(?:{target}(?:['’]s)? (?:{field})|(?:{field}) (?:of|for) {target})\b",
        line, re.I) for line in re.split(r"[.!?;]", text))


def record(row, store, db, session, mid, text, verdict):
    """Return whether separate reports now answer the entire coordinated question."""
    parts = question_parts(original(row))
    if not parts or not verdict.echoed or not text:
        return False
    source = _source(row, db, session, mid)
    if not source or source.content.strip() != text.strip():
        return False
    answered = answered_parts(row.subject, parts, text, verdict)
    known = current(row, db, session)
    for kind in parts:
        if kind in known and known[kind]["id"] > mid:
            continue
        if kind in answered:
            known[kind] = {"id": mid, "revision": _revision(row, source)}
        elif kind in known and _withdrawn(kind, row.subject, text):
            del known[kind]
    if known != row.payload.get("answer_parts", {}):
        if not store.patch_payload(row.id, {"answer_parts": known}):
            return False
        # Stage A can also witness a spontaneous ask in this same reply.
        # Verify it against the narrowed direction, not the pre-turn copy.
        row.payload["answer_parts"] = known
    return bool(answered) and known.keys() == parts.keys()


def remaining(row, session):
    """Project a single open direction only while its other half is still supported."""
    if not row.payload.get("answer_parts") or session is None:
        return ""
    known = current(row, getattr(session, "_chat_db", None), getattr(session, "session_key", None))
    if len(known) != 1:
        return ""
    return next((part for kind, part in question_parts(original(row)).items()
                 if kind not in known), "")


def covers_question(row, session, asked, text, verdict):
    """A delivered follow-up answers only its own part. Recheck earlier evidence."""
    from app.core.proactive.curiosity_answer import specific_ask, volunteered_answer

    question = original(row)
    if not question_parts(question) or volunteered_answer(row.subject, question, text, verdict):
        return True
    direction = remaining(row, session)
    if not direction or not specific_ask(direction, asked, subject=row.subject):
        return False
    return not any(_withdrawn(kind, row.subject, text)
                   for kind, part in question_parts(question).items() if part != direction)
