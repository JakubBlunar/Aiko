"""Read a directly replaced request from its cited user messages."""
from __future__ import annotations

import json
import re

from app.core.concepts.concept_applicability import (
    applicability_state, reported_preference_current, reported_preference_receipt,
    scope_key, scope_sources_valid,
)
from app.core.concepts.concept_support import memory_revision
from app.core.infra import timephrase
from app.core.memory.recall_records import owned, source_state


def _request_source(citation, memories, db, user_id):
    if not isinstance(citation, dict) or type(citation.get("memory_id")) is not int:
        return None
    memory = memories.get(citation["memory_id"])
    quote = citation.get("quote")
    if (memory is None or not isinstance(quote, str) or not quote.strip()
            or not owned(memory.source_session, user_id)):
        return None
    if source_state(memory, memories, db, user_id) not in {"receipts_present", "untracked"}:
        return None
    # A qualifier can be just "during rehearsal". Recover the speaker's full
    # statement so a condition or negation outside that span survives the read.
    receipt = reported_preference_receipt(memory)
    if receipt:
        if not reported_preference_current(memory, memories, db, user_id):
            return None
        candidates = [(s["message_id"], s["quote"]) for s in receipt["sources"]]
    else:
        candidates = [(memory.source_message_id, memory.content)]
    for mid, text in candidates:
        if "message_id" in citation and citation["message_id"] != mid:
            continue
        if not mid or quote not in text or len(text) > 400:
            continue
        row = db.get_message_row(mid)
        if (row and row.session_id == memory.source_session and row.role == "user"
                and len(row.content.strip()) <= 400
                and (receipt or row.content.strip() == text.strip())):
            return {"memory_id": memory.id, "revision": memory_revision(memory),
                    "message_id": mid, "said_at": row.created_at, "quote": row.content.strip()}
    return None


def previous_request(concepts, memories, db, current, bundle, user_id):
    """Project one explicit, effective replacement. Similarity establishes no chronology."""
    unknown = {"status": "insufficient_evidence",
               "meaning": "The selected concept is the later request. "
                          "The earlier request cannot be verified; leave it open."}
    scope = bundle.get("applicability")
    if (bundle.get("applicability_state") != "unknown_context" or current.status != "active"
            or not bundle["support_validity"].get("viable") or memories is None or db is None):
        return None
    ledger = concepts.applicability
    ids = ledger.predecessors(current.concept_id)
    if not ids:
        from app.core.concepts.request_evidence import immediate_sources

        supported = _supporting_memories(concepts, current)
        paired = []
        for context in scope["contexts"]:
            mid = context["memory_id"]
            memory = memories.get(mid) if mid in supported else None
            if memory and (memory.metadata or {}).get("request_change"):
                pair = immediate_sources(memory)
                if not pair:
                    return unknown
                quotes = [_request_source({**s, "memory_id": mid}, memories,
                                          db, user_id or current.user_id) for s in pair]
                if not all(quotes):
                    return unknown
                paired.append(quotes)
        if len(paired) == 1:
            return {"status": "directly_replaced", "earlier": paired[0][0],
                    "replacement": paired[0][1], "coverage": "Two requests in one exchange, "
                    "in order. Whether either action happened is unknown."}
        if paired:
            return unknown
        return None
    if len(ids) != 1 or ids[0] == current.concept_id:
        return unknown
    prior = concepts.get(ids[0])
    old_scope = ledger.get(ids[0])
    owner = user_id or current.user_id
    if not prior or (owner and prior.user_id not in (None, owner)):
        return None
    if (prior.subject != current.subject or prior.kind != current.kind
            or not old_scope or old_scope.get("superseded_by") != current.concept_id
            or scope_key(old_scope)[:2] != scope_key(scope)[:2]
            or applicability_state(old_scope, set()) != "superseded"
            or not scope_sources_valid(old_scope, memories)):
        return unknown
    if (ledger.predecessors(prior.concept_id) or any(
        (getattr(memories.get(c["memory_id"]), "metadata", None) or {}).get("request_change")
        for c in old_scope["contexts"]
    )):
        # A single-step receipt cannot establish which request began a longer chain.
        return unknown
    correction = _request_source(old_scope.get("supersession"), memories, db, owner)
    if not correction or correction["memory_id"] not in _supporting_memories(concepts, current):
        return unknown
    correction_at = timephrase.parse_iso(correction["said_at"])
    supported = _supporting_memories(concepts, prior)
    for citation in old_scope["contexts"]:
        if citation.get("memory_id") not in supported:
            continue
        earlier = _request_source(citation, memories, db, owner)
        earlier_at = timephrase.parse_iso(earlier["said_at"]) if earlier else None
        if (earlier_at and correction_at and (earlier_at, earlier["message_id"])
                < (correction_at, correction["message_id"])):
            return {"status": "directly_replaced", "previous_concept_id": prior.concept_id,
                    "coverage": "Two things the user asked for, in order. Attribute both to "
                                "the speaker. Whether either action happened is unknown.",
                    "earlier": earlier, "replacement": correction}
    return unknown


def _supporting_memories(concepts, concept):
    return {int(edge.src_id) for edge in concepts.evidence_of(concept.concept_id)[:64]
            if edge.src_type == "memory" and str(edge.src_id).isdecimal()
            and edge.polarity > 0 and edge.strength > 0}


def additional_request(concepts, memories, db, current, bundle, user_id):
    """Return one independently stored addition from the same short exchange."""
    from app.core.memory.request_wording import CHANGE, request_activity

    scope = bundle.get("applicability") or {}
    contexts = scope.get("contexts", [])
    if (current.kind != "communication_style" or current.status != "active"
            or bundle.get("applicability_state") != "unknown_context"
            or not bundle["support_validity"].get("viable") or len(contexts) != 1
            or scope.get("exceptions") or not memories or not db or not user_id
            or concepts.applicability.predecessors(current.concept_id)):
        return None
    mid = contexts[0]["memory_id"]
    if mid not in _supporting_memories(concepts, current):
        return None
    base = memories.get(mid)
    receipt = reported_preference_receipt(base)
    if not receipt or len(receipt["sources"]) != 1:
        return None
    source = _request_source(contexts[0], memories, db, user_id)
    if not source or CHANGE.search(source["quote"]):
        return None
    activity = request_activity(source["quote"])
    if not activity:
        return None
    session = base.source_session
    addition = re.compile(r"\b(?:please also|you to also)\b|\b(?:as well|too)[.!]?$", re.I)
    if addition.search(source["quote"]):
        nearby = reversed(db.get_messages_before(session, before_id=source["message_id"], limit=2))
        first = False
    else:
        nearby = db.get_messages_after(session, after_id=source["message_id"], limit=2)
        first = True
    other = next((row for row in nearby if row.role == "user"), None)
    if (not other or request_activity(other.content) != activity or CHANGE.search(other.content)
            or bool(addition.search(other.content)) != first):
        return None
    for peer in memories.list_recent(kind="preference", q=activity, limit=16):
        if peer.source_session != session or peer.source_message_id != other.id:
            continue
        cited = reported_preference_receipt(peer)
        if not cited or len(cited["sources"]) != 1:
            continue
        peer_source = _request_source({"memory_id": peer.id, "message_id": other.id,
                                       "quote": other.content}, memories, db, user_id)
        if peer_source:
            return {"requests": [source, peer_source] if first else [peer_source, source],
                    "coverage": "Two separate requests for this activity. The second adds "
                                "to the first. Whether either happened is unknown."}
    return None


_EARLIER = re.compile(
    r"\b(?:original(?:ly)?|initial(?:ly)?|used to|before (?:I|we) "
    r"(?:changed|switched|revised)|prior to the change|at first)\b", re.I,
)
_ALSO_CURRENT = re.compile(
    r"\b(?:now|current(?:ly)?|new|latest|both|compare|after(?:ward)?|this time|"
    r"what changed|(?:and|or) (?:what|how|which)|switch(?:ed)? to|what .{0,30}instead)\b", re.I,
)


def for_reply(content, question):
    """Keep the replacement out of a historical-only answer with no earlier source."""
    if not _EARLIER.search(question) or _ALSO_CURRENT.search(question):
        return content
    try:
        packet = json.loads(content)
    except (ValueError, TypeError):
        return content
    if not isinstance(packet, dict):
        return content
    history = packet.get("previous_request")
    if not isinstance(history, dict) or history.get("status") != "insufficient_evidence":
        return content
    return json.dumps({"status": "insufficient_evidence", "earlier_request": None,
                       "coverage": "The activity is clear. I remember a change, but I don't "
                                   "have the original request to tell you what it was.",
                       "clarification": "If asking for the missing request, use "
                                        "[[clarify:earlier_request]].",
                       "later_concept_id": (packet.get("concept") or {}).get("concept_id")})
