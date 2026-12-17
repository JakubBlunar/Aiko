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


def _verified(row, db, session):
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
                result[kind] = (evidence, source)
    return result


def current(row, db, session):
    return {kind: evidence for kind, (evidence, _) in _verified(row, db, session).items()}


_RETRACT = re.compile(
    r"\b(?:not (?:yet )?(?:known|confirmed|sure)|unknown|undecided|unconfirmed|"
    r"changed|undetermined|wrong|to be confirmed|up in the air)\b", re.I)
_FIELDS = {"time": r"time|date|start time", "place": r"location|venue|place|room",
           "count": r"count|number", "color": r"colou?r", "material": r"material",
           "reason": r"reason"}


def _denied_value(kind, target, text, prior):
    """Match the value, not just another negation about the same subject."""
    if kind not in {"time", "place"} or not prior:
        return False
    from app.core.proactive.curiosity_answer import _TIME, _has_location

    # Keep a complete short complement. A different room in the same building
    # or a different clock on the same day isn't a withdrawal of our evidence.
    for line in re.split(r"(?<=[.!?;])\s+", text):
        denial = re.fullmatch(
            rf"(?:actually,? )?{target} (?:isn['’]t|is not|is no longer|won['’]t be|"
            r"will no longer be|doesn['’]t start|no longer starts) "
            r"((?:at|in|on|inside|near|outside) [\w:’' -]{1,70}?)(?: after all| anymore)?[.!;]?",
            line.strip(), re.I)
        if not denial:
            continue
        value = denial[1]
        if not (_TIME.search(value) if kind == "time" else _has_location(value)):
            continue
        if re.search(rf"(?:^|[.!?;]\s+)(?:actually,? )?{target} "
                     rf"(?:is|starts|will be|will start) {re.escape(value)}(?=[.!;]|$)",
                     prior.content.strip(), re.I):
            return True
    return False


def _withdrawn(kind, subject, text, prior):
    # Withhold a previously answered property if the speaker explicitly
    # reopens that property for the same subject. Don't infer a new value.
    target = re.escape(subject.split(" of ")[-1].strip())
    if _denied_value(kind, target, text, prior):
        return True
    field = _FIELDS[kind]
    for line in re.findall(r"[^.!?;]+[.!?;]?", text):
        if line.endswith("?"):
            continue
        # A question or explicit denial of a change preserves the receipt.
        statement = re.sub(
            r"\b(?:not|never|\w+n['’]t) (?:been )?(?:changed|wrong|unknown)\b",
            "", line, flags=re.I)
        if _RETRACT.search(statement) and re.search(
                rf"\b(?:{target}(?:['’]s)? (?:{field})|(?:{field}) (?:of|for) {target})\b",
                statement, re.I):
            return True
    return False


def record(row, store, db, session, mid, text, verdict):
    """Return whether separate reports now answer the entire coordinated question."""
    parts = question_parts(original(row))
    if not parts or not verdict.echoed or not text:
        return False
    source = _source(row, db, session, mid)
    if not source or source.content.strip() != text.strip():
        return False
    answered = answered_parts(row.subject, parts, text, verdict)
    verified = _verified(row, db, session)
    known = {kind: evidence for kind, (evidence, _) in verified.items()}
    for kind in parts:
        if kind in known and known[kind]["id"] > mid:
            continue
        if kind in answered:
            known[kind] = {"id": mid, "revision": _revision(row, source)}
        elif kind in known and _withdrawn(kind, row.subject, text, verified[kind][1]):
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
    known = _verified(row, getattr(session, "_chat_db", None),
                      getattr(session, "session_key", None))
    if len(known) != 1:
        return False
    kind, (_, prior) = next(iter(known.items()))
    direction = next(part for key, part in question_parts(question).items() if key != kind)
    return bool(specific_ask(direction, asked, subject=row.subject)
                and not _withdrawn(kind, row.subject, text, prior))
