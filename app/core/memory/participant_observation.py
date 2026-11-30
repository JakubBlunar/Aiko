"""Observation-only pilot for participants in a single directly reported action."""
import re

from app.core.memory.observation_receipts import receipt_sources_current


# Deliberately bounded English frames. Only transfer verbs license a recipient.
_TRANSFER = "gave handed sent lent passed mailed returned delivered".split()
_PAST = (
    "fixed repaired mended polished painted cleaned washed packed folded copied updated upgraded"
).split()
_PASSIVE = [v for v in _PAST + _TRANSFER if v != "gave"] + ["given"]
_PERSON = r"[A-Z][^\W\d_]*(?:[-’'][A-Z][^\W\d_]*)?"
_OBLIQUE = rf"(?:{_PERSON}|me|you|him|her|them|us|someone|somebody)"
_DETERMINER = r"(?i:my|your|her|his|their|our|the|an?)"
_ITEM = r"(?P<item>[a-z][a-z-]*(?: [a-z][a-z-]*){0,3}?)"
_OBJECT = rf"(?:(?P<owner>{_PERSON})['’]s |(?P<det>{_DETERMINER}) ){_ITEM}"
_ACTIVE = re.compile(
    rf"(?P<actor>{_PERSON}) (?P<action>{'|'.join(_PAST + _TRANSFER)}) {_OBJECT}"
    rf"(?: to (?P<recipient>{_OBLIQUE}))?"
)
_PASSIVE_FRAME = re.compile(
    rf"{_OBJECT} (?:was|were) (?P<action>{'|'.join(_PASSIVE)})"
    rf"(?: to (?P<recipient>{_OBLIQUE}))?(?: by (?P<actor>{_OBLIQUE}))?"
)
_OPEN_REF = frozenset(
    "he she they we it him them us someone somebody nobody everyone everybody who whoever one "
    "his her their our this that these those hers theirs yours mine ours nothing".split()
)
_NON_ITEM = frozenset(
    "and or but if unless when while because after before with without for at from by in on of "
    "to which who that instead except only not never nor as then out up down away back yet "
    "again too already once twice yesterday today tomorrow here there own".split()
)


def _fields(quote):
    sentence = quote.strip().rstrip(".!").rstrip()
    match = _ACTIVE.fullmatch(sentence) or _PASSIVE_FRAME.fullmatch(sentence)
    if (match is None or match["item"].casefold() in _OPEN_REF
            or _NON_ITEM.intersection(match["item"].split()) or match["item"].endswith("ly")):
        return {}
    if (match["actor"] or "").casefold() in {"nobody", "nothing", "who", "whoever"}:
        return {}
    if match["recipient"] and match["action"] not in (*_TRANSFER, "given"):
        return {}
    start = len(quote) - len(quote.lstrip())
    fields = {}
    for role in ("actor", "action", "item", "owner", "recipient"):
        group = role
        if role == "owner" and not match["owner"]:
            if (match["det"] or "").casefold() not in {"my", "your"}:
                continue
            group = "det"
        value = match[group]
        if not value or value.casefold() in _OPEN_REF:
            continue
        lo, hi = match.span(group)
        fields[role] = [start + lo, start + hi]
    return fields


def observe_participants(source, message):
    """Offsets address the existing verbatim claim receipt, including its perspective."""
    quote = source["quote"]
    if (len(quote) > 240 or quote not in message
            or message.strip().rstrip(".!").rstrip() != quote.strip().rstrip(".!").rstrip()):
        return None
    fields = _fields(quote)
    if not fields:
        return None
    return {"version": 1, "message_id": source["message_id"], "revision": source["revision"],
            "spans": fields}


def review_participants(memory, store):
    """Render current source spans for the pilot. Ordinary chat does not call this."""
    meta = memory.metadata or {}
    observed = meta.get("participant_observation")
    fidelity = meta.get("claim_fidelity") or {}
    if not isinstance(observed, dict) or not receipt_sources_current(fidelity, store):
        return {}
    source = fidelity["sources"][0]
    quote = source["quote"]
    if (observed.get("version") != 1 or observed.get("message_id") != source["message_id"]
            or observed.get("revision") != source["revision"]
            or observed.get("spans") != _fields(quote)):
        return {}
    return {role: quote[lo:hi] for role, (lo, hi) in observed["spans"].items()}
