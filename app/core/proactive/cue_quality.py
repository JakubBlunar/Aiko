"""Admission for generated exploratory cues, without overriding curated moves."""
from __future__ import annotations

import re


def draft_contrast_text(payload: dict) -> str:
    """Render the two excerpts the worker verified against Aiko's saved drafts."""
    match (payload.get("quality") or {}).get("drafts"):
        case {"title": str(title), "before": {"quote": str(before)},
              "after": {"quote": str(after)}}:
            if title.strip() and all(len(q.strip().rstrip(".!?")) >= 4 for q in (before, after)):
                return (f"Your two versions of the same passage in {title!r}: "
                        f"Earlier draft: {before!r}. Revised draft: {after!r}.")
    return ""


def seed_motivation(payload):
    """Keep the worker's conjecture out of a question anchored to a quoted report."""
    quality = payload.get("quality") or {}
    if (payload.get("source") == "llm" and quality.get("version") == 1
            and quality.get("inspiration") == "conversation" and payload.get("why")
            and payload.get("prompt_text")):
        return ""
    return quality.get("useful_because")


def seed_origin_label(payload):
    """Only conversation seeds have a worker-verified quote from the summary."""
    quality = payload.get("quality")
    if payload.get("source") == "llm" and isinstance(quality, dict):
        if quality.get("version") == 1 and quality.get("inspiration") == "conversation":
            return "Earlier conversation summary"
        if quality.get("inspiration") in ("persona", "interest"):
            return "Reason you wondered"
    return "Connection"


def draft_excerpt_shared(drafts: dict, reply: str) -> bool:
    """Look for a sourced phrase in the spoken reply, allowing a changed terminal stop."""
    for version in ("before", "after"):
        quote = drafts[version]["quote"].strip().rstrip(".!?")
        if re.search(r"(?<!\w)" + re.escape(quote) + r"(?!\w)", reply, re.I):
            return True
    return False


def seed_usable(payload: dict) -> bool:
    # After an actual ask, only answer settlement still needs the row.
    # This also prevents a derived want reviving an expired question.
    if payload.get("ask_verified"):
        return False
    # The seed worker has always stamped source=llm. Manually queued topics
    # remain curated inputs; they need not impersonate a generated record.
    if payload.get("source") != "llm":
        return True
    quality = payload.get("quality")
    return (isinstance(quality, dict) and quality.get("version") == 1
            and isinstance(quality.get("useful_because"), str)
            and bool(quality["useful_because"].strip()))


def connection_usable(payload: dict) -> bool:
    if "connection" not in payload:
        return True  # An explicitly queued move, not the wander worker's output.
    value = payload.get("useful_because")
    return isinstance(value, str) and bool(value.strip())


def inventory_demand(producer, admissible, *, needs_llm=False):
    """Let a full legacy shelf receive a normal cleanup/replenishment run.

    Admission is read-only. Without this, unusable stock could suppress its
    own replacement until TTL even though delivery correctly refuses it.
    """
    signal = producer.demand(needs_llm=needs_llm)
    if signal is None or signal.pressure > 0:
        return signal
    if any(not admissible(row.payload) for row in producer.stock_rows(limit=200)):
        from app.core.proactive.idle_worker import WorkSignal

        return WorkSignal(pressure=0.2, reason="unreviewed_stock", needs_llm=needs_llm)
    return signal
