"""Short-form synthesis proposals for a complete, explicitly scoped user request."""
from __future__ import annotations

from app.core.concepts.concept_applicability import (
    context_names, parse_applicability, reported_preference_receipt, scope_key,
)
from app.core.concepts.concept_support import revision_hash
from app.core.memory.request_wording import CHANGE, request_activity


def literal_request(memory):
    receipt = reported_preference_receipt(memory)
    if (not receipt or len(receipt["sources"]) != 1
            or getattr(memory, "temporal_type", "durable") not in {"durable", "ongoing"}):
        return None
    source = receipt["sources"][0]
    quote = source["quote"]
    if source.get("revision") != revision_hash(["user", quote, source.get("session_id")]):
        return None
    activity = request_activity(quote)
    if not activity:
        return None
    canonical = context_names(activity)
    citation = {"memory_id": memory.id, "quote": quote,
                "name": canonical.pop() if len(canonical) == 1 and len(activity.split()) == 1
                else activity}
    scope = parse_applicability({"contexts": [citation]}, {memory.id: memory})
    return (quote, scope) if scope else None


def request_item(item, requests, existing, user_name):
    """Expand only a model-selected original or same-activity replacement."""
    ident = item.get("request_memory_id")
    if type(ident) is not int or ident not in requests:
        return {}
    quote, scope = requests[ident]
    peers = {row.id: row for row in existing if row.reinforce and
             scope_key(row.applicability)[:2] == scope_key(scope)[:2]}
    if any(c.get("memory_id") == ident for row in existing
           for c in (row.applicability or {}).get("contexts", [])):
        return {}
    old = item.get("supersedes_id")
    change = CHANGE.search(quote)
    if old is not None and (type(old) is not int or old not in peers or not change):
        return {}
    if change and peers and old is None:
        return {}
    citation = {"memory_id": ident, "quote": quote}
    proposal = {"label": f'{user_name} asked: "{quote}"', "rationale": "Directly requested.",
                "confidence": .9, "evidence_memory_ids": [ident],
                "applicability": {"contexts": [dict(citation, name=scope["contexts"][0]["name"])]}}
    if old is not None:
        proposal.update(supersedes_id=old, correction=citation)
    return proposal
