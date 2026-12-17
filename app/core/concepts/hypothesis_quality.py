"""Motivation for a guess, separate from evidence that could establish it.

A hypothesis can go beyond its inspiration. Naming that inspiration does not
add support, credence or concept evidence. It makes the leap and its usefulness
inspectable, while leaving alternatives and an ordinary way to find out.
"""
from __future__ import annotations

import math
import re
import sqlite3
from typing import Any

from app.core.infra import timephrase


VERSION = 1
FIELDS = ("useful_because", "alternative", "check_question", "raise_when")
_UNOBSERVABLE = re.compile(
    r"\b(?:subconsciously|unconsciously|secretly monitors)\b|"
    r"\b(?:keeps?|contains?|owns?)\b[^.!?]{0,100}\b(?:hidden|secret)\b|"
    r"\b(?:specific|exact)\b.{0,35}\bthreshold\b", re.I,
)
_PRECISION = re.compile(
    r"\b(?:exactly\s+)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s+(?:seconds?|minutes?|hours?|times?)\b", re.I,
)


_ROLE = re.compile(
    r"\b(?:the|a|an|their|her|his|its) (?:\w+ ){0,2}"
    r"(engineer|producer|designer|director|audience|performer|author|artist|"
    r"musician|customer|client|manager|editor|photographer|technician)s?\b", re.I,
)
_CHANGE = re.compile(
    r"\b(?:as|when|after|once|because|since|how) (?:the |their |your |her |his )?"
    r"([\w'’-]+(?: [\w'’-]+){0,2}?) (?:changed|shifted|grew|increased|decreased|got)\b",
    re.I,
)


def _assumed_experience(question, source):
    """A possible difference is fine to ask about. Don't presuppose it."""
    if re.search(r"\bwhat (?:felt|sounded|looked|seemed) different\b", question, re.I):
        if not re.search(r"\b(?:felt|sounded|looked|seemed) different\b", source, re.I):
            return True
    # A description of the choice can be paraphrased. Require support for
    # a proposed change to a physical quantity or an extra circumstance.
    for match in _CHANGE.finditer(question):
        condition = re.search(
            r"\b(?:noise|lighting|temperature|pressure|speed|volume|brightness|weather|"
            r"mood|pace|pitch|crowd|traffic|distance|cost|price|weight)\b", match[1], re.I)
        if condition and not re.search(r"\b" + condition[0] + r"\b", source, re.I):
            return True
    return False


def decode_quality(raw: str | None) -> dict[str, Any]:
    import json

    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def usable_hypothesis(row: Any) -> bool:
    """Legacy inventions need review; actual answers retain their standing.

    Outcome-led introspection already has its own grounded admission contract.
    Neither exception turns inspiration references into confirming evidence.
    """
    if int(getattr(row, "support_count", 0) or 0) > 0:
        return True
    if getattr(row, "origin", "") == "belief_outcome":
        return bool(getattr(row, "origin_refs", None))
    q = getattr(row, "quality", None)
    return (isinstance(q, dict) and q.get("version") == VERSION
            and isinstance(q.get("inspiration"), dict)
            and all(isinstance(q.get(k), str) and q[k].strip() for k in FIELDS))


def validate_proposal(candidate: dict[str, Any], offered: dict) -> tuple[dict, str]:
    """Validate authored fields and the actual offered inspiration receipt."""
    from app.core.concepts.concept_kinds import CONCEPT_KINDS

    if not isinstance(candidate.get("kind"), str) or candidate["kind"] not in CONCEPT_KINDS:
        return {}, "kind"
    if (not isinstance(candidate.get("subject"), str)
            or candidate["subject"] not in {"user", "aiko", "relationship", "world"}):
        return {}, "subject"
    limits = {"statement": 300, "rationale": 400, **dict.fromkeys(FIELDS, 300)}
    for key, cap in limits.items():
        value = candidate.get(key)
        if not isinstance(value, str) or not 8 <= len(value.strip()) <= cap:
            return {}, "incomplete"
        if timephrase.has_relative_deictic(value):
            return {}, "relative_time"
    if len(candidate["statement"].split()) < 4:
        return {}, "fragment"
    readings = (candidate["statement"], candidate["alternative"])
    if any(_UNOBSERVABLE.search(reading) for reading in readings):
        return {}, "unobservable"
    seed = candidate.get("inspiration")
    if (not isinstance(seed, dict) or seed.get("type") not in ("memory", "topic")
            or type(seed.get("id")) is not int):
        return {}, "inspiration_required"
    receipt = offered.get((seed["type"], seed["id"]))
    if receipt is None:
        return {}, "unoffered_inspiration"
    quote = seed.get("quote")
    if not isinstance(quote, str) or not 8 <= len(quote) <= 200 or quote not in receipt["text"]:
        return {}, "inspiration_quote"
    # A verbatim observation is already known. A competing explanation needs
    # to say something different even after punctuation and case are removed.
    statement_words = re.findall(r"\w+", candidate["statement"].casefold())
    source_words = re.findall(r"\w+", receipt["text"].casefold())
    alternative_words = re.findall(r"\w+", candidate["alternative"].casefold())
    source = f" {' '.join(source_words)} "
    if any(f" {' '.join(words)} " in source for words in (statement_words, alternative_words)):
        return {}, "restated_source"
    if statement_words == alternative_words:
        return {}, "repeated_alternative"
    for reading in readings:
        for match in _PRECISION.finditer(reading):
            if match.group().lower() not in receipt["text"].lower():
                return {}, "invented_precision"
    if "?" not in candidate["check_question"]:
        return {}, "not_checkable"
    for field in (*readings, candidate["check_question"]):
        if any(m[1].casefold() not in source for m in _ROLE.finditer(field)):
            return {}, "unreported_role"
    if _assumed_experience(candidate["check_question"], receipt["text"]):
        return {}, "assumed_experience"
    try:
        credence = float(candidate.get("credence", 0.4))
    except (ValueError, TypeError):
        return {}, "credence"
    if not math.isfinite(credence):
        return {}, "credence"
    return {"version": VERSION, "inspiration": {**receipt, "quote": quote},
            **{key: candidate[key].strip() for key in FIELDS}}, ""


def motivation_lines(quality: dict[str, Any]) -> str:
    """Give chat the basis and alternatives; the example question stays on the cue
    for recognizing an actual ask without putting its wording in Aiko's mouth.
    """
    if quality.get("version") != VERSION:
        return ""
    lines = []
    inspiration = quality.get("inspiration")
    if isinstance(inspiration, dict):
        quote = inspiration.get("quote")
        source = inspiration.get("text")
        if isinstance(source, str) and isinstance(quote, str) and 8 <= len(quote) <= 200:
            if quote in source:
                lines.append(f'Earlier note that prompted the guess: "{quote}"')
    lines.extend(f"{title}: {quality[key]}" for key, title in (
        ("useful_because", "Why finding out could help"),
        ("alternative", "Another possibility"),
        ("raise_when", "Worth exploring only in a context like this"),
    ) if isinstance(quality.get(key), str) and quality[key])
    return "\n".join(lines)


def cue_target_valid(
    payload: dict, *, concepts: Any, hypotheses: Any, label: str = "", answering: bool = False,
) -> bool:
    """Check the current owner before asking about or learning from a cue."""
    if "target_id" not in payload:
        return not answering  # A curated cue may surface without a learning target.
    try:
        target_type = payload.get("target_type") or "concept"
        if target_type not in ("hypothesis", "concept"):
            return False
        invented = target_type == "hypothesis"
        store = hypotheses if invented else concepts
        target_id = int(payload.get("target_id") or 0)
        row = store.get(target_id) if store is not None and target_id > 0 else None
        if row is None:
            return False
        current = row.statement if invented else row.label
        if current != str(payload.get("label") or label):
            return False
        if invented:
            return (row.is_live and row.linked_concept_id is None
                    and (answering or (row.asked_count <= 0 and usable_hypothesis(row))))
        if row.status != "candidate" and not (answering and row.status == "active"):
            return False
        dependencies = getattr(store, "dependencies", None)
        return dependencies is None or dependencies.is_viable(target_id)
    except (AttributeError, TypeError, ValueError, sqlite3.Error):
        return False
