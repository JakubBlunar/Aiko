"""Short-form synthesis proposals for a complete, explicitly scoped user request."""
from __future__ import annotations

from app.core.concepts.concept_applicability import (
    context_names, parse_applicability, reported_preference_receipt, scope_key,
)
from app.core.concepts.concept_support import revision_hash
from app.core.memory.request_wording import CHANGE, change_in_activity, request_activity


def immediate_sources(memory):
    receipt = reported_preference_receipt(memory)
    link = (getattr(memory, "metadata", None) or {}).get("request_change")
    if not receipt or not isinstance(link, dict) or len(receipt["sources"]) != 2:
        return None
    earlier, later = receipt["sources"]
    if (link != {"earlier": earlier["message_id"], "replacement": later["message_id"]}
            or earlier["message_id"] >= later["message_id"]
            or earlier.get("session_id") != later.get("session_id")
            or not change_in_activity(earlier["quote"], later["quote"])):
        return None
    if all(s.get("revision") == revision_hash(["user", s["quote"], s.get("session_id")])
           for s in (earlier, later)):
        return earlier, later
    return None


def literal_request(memory):
    receipt = reported_preference_receipt(memory)
    if (not receipt
            or getattr(memory, "temporal_type", "durable") not in {"durable", "ongoing"}):
        return None
    pair = immediate_sources(memory)
    if len(receipt["sources"]) != 1 and not pair:
        return None
    source = pair[1] if pair else receipt["sources"][0]
    quote = source["quote"]
    if source.get("revision") != revision_hash(["user", quote, source.get("session_id")]):
        return None
    scoped_quote = (pair[0]["quote"].partition(",")[0] if pair and not request_activity(quote)
                    else quote)
    activity = request_activity(pair[0]["quote"] if pair else quote)
    if not activity:
        return None
    canonical = context_names(activity)
    citation = {"memory_id": memory.id, "quote": scoped_quote,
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
    context = scope["contexts"][0]
    label = (f'{user_name} asked: "{quote}"' if context["quote"] == quote
             else f'{context["quote"]}, {user_name} asked: "{quote}"')
    proposal = {"label": label, "rationale": "Directly requested.",
                "confidence": .9, "evidence_memory_ids": [ident],
                "applicability": {"contexts": [context]}}
    if old is not None:
        proposal.update(supersedes_id=old, correction=citation)
    return proposal
