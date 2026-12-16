"""Short-form synthesis proposals for a complete, explicitly scoped user request."""
from __future__ import annotations

import re

from app.core.concepts.concept_applicability import (
    context_names, parse_applicability, reported_preference_receipt, scope_key,
)
from app.core.concepts.concept_support import revision_hash
from app.core.infra import timephrase
from app.core.memory.request_wording import CHANGE, change_in_activity, request_activity


# Direct reports have a communication object and one named activity. Keep
# the user's wording intact rather than asking for a second paraphrase.
_STYLE = (
    r"I (?:now )?(?:prefer|like|love|want|need|would like) "
    r"(?P<style>(?:[\w-]+ ){0,4}(?:answers|replies|explanations|examples|"
    r"feedback|questions|suggestions|instructions|hints|summaries|responses))"
)
_SCOPE = r"(?P<context>(?:during|while|when|for) (?P<activity>[a-z][a-z -]{1,55}?))"
_END = (
    r"(?:,? (?P<exception>except (?:during |while |when |for )?"
    r"(?P<excluded>[a-z][a-z -]{1,55})))?[.!]?"
)
_REPORTS = (
    re.compile(_STYLE + " " + _SCOPE + r"(?: instead)?" + _END, re.I),
    re.compile(_SCOPE + ", " + _STYLE + r"(?: instead)?" + _END, re.I),
)


def style_report(quote):
    if (len(quote) > 160 or timephrase.has_relative_deictic(quote)
            or re.search(r"\b(?:unless|until|if|before|after|only|not|never|"
                         r"this|next|last|instead of|and|or|but|sometimes|maybe)\b", quote, re.I)):
        return None
    match = next((m for pattern in _REPORTS if (m := pattern.fullmatch(quote))), None)
    if not match or (match["exception"] and CHANGE.search(quote)):
        return None
    for part in (match["style"], match["activity"], match["excluded"] or ""):
        if re.search(r"\b(?:when|while|during|for|except|instead)\b", part, re.I):
            return None
    return match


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
            or getattr(memory, "temporal_type", "durable") not in {
                "durable", "ongoing", "preference",
            }):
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
    report = None if pair else style_report(quote)
    if report:
        activity = report["activity"].lower()
        scoped_quote = report["context"]
    if not activity:
        return None
    canonical = context_names(activity)
    citation = {"memory_id": memory.id, "quote": scoped_quote,
                "name": canonical.pop() if len(canonical) == 1 and len(activity.split()) == 1
                else activity}
    qualifiers = {"contexts": [citation]}
    if report and report["exception"]:
        qualifiers["exceptions"] = [{"name": report["excluded"].lower(),
                                     "quote": report["exception"], "memory_id": memory.id}]
    scope = parse_applicability(qualifiers, {memory.id: memory})
    if scope and scope_key(scope)[0] == scope_key(scope)[1]:
        return None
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
    if scope["exceptions"] and not change:
        # A qualification can be selected as a report, never as a replacement.
        old = None
    if old is not None and (type(old) is not int or old not in peers or not change):
        return {}
    if change and peers and old is None:
        return {}
    citation = {"memory_id": ident, "quote": quote}
    context = scope["contexts"][0]
    label = (f'{user_name} said, “{quote}”' if style_report(quote) else
             f'{user_name} asked: "{quote}"' if context["quote"] == quote else
             f'{context["quote"]}, {user_name} asked: "{quote}"')
    proposal = {"label": label, "rationale": "Directly requested.",
                "confidence": .9, "evidence_memory_ids": [ident],
                "applicability": {"contexts": [context], "exceptions": scope["exceptions"]}}
    if old is not None:
        proposal.update(supersedes_id=old, correction=citation)
    return proposal
