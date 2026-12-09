"""Resolve a short purchase follow-up against the worker's actual transcript window."""
import re

from app.core.memory.participant_observation import item_action
from app.core.memory.shared_shorthand import source_receipt


_PURCHASE = re.compile(
    r"(?:so |then )?I (?:finally |actually |just )?"
    r"(?:(bought|purchased)|ended up buying) it(?: after all)?[.!]?", re.I)
_ACK = re.compile(
    r"(?:nice|great|lovely|okay|ok|cool|thanks|got it|sounds (?:good|nice)|"
    r"good to hear|how (?:do you like|was|is) it|what (?:do|did) you think(?: of it)?|"
    r"(?:I'm )?glad you (?:liked|loved) it|did you like it|do you like it|"
    r"tell me more|what happened next|and then)[.!?]*", re.I)
_CONTINUATION = re.compile(
    r"(?:I (?:really )?(?:like|love|liked|loved|enjoyed|tried|used) it|"
    r"it (?:really )?(?:fits?|works?|worked|looks?|looked|sounds?|feels?|felt|"
    r"is|was)(?: \w+){1,6})[.!]?", re.I)
_SHIFT = re.compile(
    r"\b(?:an?|another|other|instead|also|but|and|than|or|new|different|my|your|like)\b", re.I)


def _item(row):
    if row.role != "user":
        return None
    fields = item_action(row.content)
    if not fields or row.content[slice(*fields["action"])] in {"bought", "purchased"}:
        return None
    return row.content[slice(*fields["item"])]


def _referent(history):
    # More than one item stays ambiguous even if the latest noun is closer.
    items = [(row, item) for row in history if (item := _item(row))]
    if len(items) != 1:
        return None
    source, item = items[0]
    for row in history:
        if row.id <= source.id:
            continue
        line = row.content.strip()
        if _ACK.fullmatch(line):
            continue
        if not _CONTINUATION.fullmatch(line) or (
                line.lower().startswith("it ") and _SHIFT.search(line)):
            return None
    return source, item


def _event(row, content, salience):
    return {"content": content, "kind": "event", "temporal_type": "past_event",
            "basis": "reported", "salience": salience, "destination": "memory",
            "evidence": [{"message_id": row.id, "quote": row.content}]}


def prepare_item_references(candidates, rows, context_rows, session_key, user_name):
    """Split combined proposals and bind only a NEW purchase to the earlier item."""
    offered = {r.id: r for r in [*context_rows, *rows] if r.session_id == session_key}
    new = {r.id for r in rows if r.session_id == session_key}
    purchases = {r.id: match for r in rows if r.role == "user" and r.id in offered
                 and (match := _PURCHASE.fullmatch(r.content.strip()))}
    if not purchases:
        return candidates
    # A model may propose the loan both separately and as part of the purchase.
    singles = {c["evidence"][0]["message_id"] for c in candidates
               if isinstance(c.get("evidence"), list) and len(c["evidence"]) == 1
               and isinstance(c["evidence"][0], dict)
               and type(c["evidence"][0].get("message_id")) is int}
    prepared = []
    emitted = set()
    for candidate in candidates:
        evidence = candidate.get("evidence")
        if (not isinstance(evidence, list) or not evidence or len(evidence) > 4
                or not all(isinstance(s, dict) and type(s.get("message_id")) is int
                           for s in evidence)):
            prepared.append(candidate)
            continue
        ids = {s["message_id"] for s in evidence}
        hits = ids & purchases.keys()
        if not hits:
            prepared.append(candidate)
            continue
        if (len(hits) != 1 or candidate["kind"] not in {"fact", "event"}
                or candidate.get("destination") != "memory" or candidate.get("basis") != "reported"
                or not ids <= offered.keys() or any(
                    offered[s["message_id"]].role != "user" or not isinstance(s.get("quote"), str)
                    or not s["quote"].strip() or s["quote"] not in offered[s["message_id"]].content
                    for s in evidence)):
            continue
        mid = next(iter(hits))
        if mid in emitted or not any(s["message_id"] == mid and
                                     _PURCHASE.fullmatch(s["quote"].strip()) for s in evidence):
            continue
        history = [offered[key] for key in sorted(offered) if key < mid][-8:]
        for row in history:
            if (row.id in ids and row.id in new and row.id not in singles and _item(row)
                    and any(s["message_id"] == row.id and s["quote"] == row.content
                            for s in evidence)):
                prepared.append(_event(row, user_name + row.content.strip()[1:],
                                       candidate["salience"]))
                singles.add(row.id)
        match = _referent(history)
        if not match:
            continue
        source, item = match
        if ids - {mid, source.id}:
            continue
        emitted.add(mid)
        verb = (purchases[mid][1] or "bought").lower()
        purchase = _event(offered[mid], f"{user_name} {verb} the {item}.", candidate["salience"])
        purchase["item_context"] = {**source_receipt(source, source.content),
                                    "source_at": str(source.created_at), "context_only": True}
        prepared.append(purchase)
    return prepared
