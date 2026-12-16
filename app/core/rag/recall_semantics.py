"""Preserve source meaning when SQLite memories become recall context."""
import logging

from app.core.memory.memory_origin import MemoryOrigin, memory_origin

log = logging.getLogger("app.rag_retriever")


def recall_cost(rag, hit, user_display_name, estimate_tokens):
    try:
        rendered = rag.format_hits([hit], user_display_name=user_display_name)
    except Exception:
        log.debug("recall candidate formatting failed", exc_info=True)
        return 0
    # Each standalone heading conservatively covers shared-section overhead.
    return estimate_tokens(rendered) + 3 if rendered else 0


def recall_context(memory):
    from app.core.memory.hypothesis_memory import answer_context
    from app.core.memory.notebook_evidence import uncited_note
    from app.core.memory.observation_receipts import observation_context
    from app.core.memory.plan_reports import report_annotation
    from app.core.memory.pursuit_evidence import context

    meta = getattr(memory, "metadata", None) or {}
    observation = meta.get("observation")
    repair = ""
    if meta.get("memory_repair_ask"):
        repair = ("Their reply clarified the detail. Attribute a reason for the choice only "
                  "if they gave one." if meta.get("memory_repair") else
                  "You already asked about this uncertain detail. Treat a tentative answer "
                  "as a possibility. Leave it open and follow their lead. A known detail for "
                  "another project applies only to that project.")
    earlier = isinstance(observation, dict) and observation.get("earlier_context") is True
    return " ".join(part for part in (
        "Unverified notebook impression. Defer to the speaker's own words."
        if getattr(memory, "kind", "") == "self_tagged" and meta and uncited_note(memory) else "",
        repair, answer_context(memory), context(memory), report_annotation(memory),
        observation_context(memory) if earlier else "",
    ) if part)


def user_outcome(memory, store):
    """Give weight to a user report whose original wording is still available."""
    from app.core.memory.observation_receipts import longitudinal_sources_current
    from app.core.memory.reflective_evidence import eligible

    metadata = getattr(memory, "metadata", None) or {}
    receipt = metadata.get("claim_fidelity") or {}
    report = metadata.get("follow_through") or {}
    if (getattr(memory, "temporal_type", None) != "past_event"
            or memory_origin(memory).subject != "user"
            or not eligible(memory)):
        return False
    sources = receipt.get("sources", [])
    reported = receipt.get("basis") == "reported" and any(
        source.get("role") == "user" and source.get("quote") for source in sources
    )
    linked = report.get("status") in {"reported_action", "reported_completed", "cancelled"}
    return bool((reported or linked) and longitudinal_sources_current(memory, store))


def recall_origin(hit) -> MemoryOrigin:
    origin = getattr(hit, "memory_origin", None)
    if isinstance(origin, MemoryOrigin):
        return origin
    record = hit.record
    # A vector record has no metadata. Its kind alone cannot stand in for
    # a failed/missing authoritative join. Whole SQLite records can resolve
    # their legacy contract through the same seam as evidence admission.
    if isinstance(getattr(record, "metadata", None), dict):
        return memory_origin(record)
    return MemoryOrigin("unknown", "unknown", "unresolved_recall")


def recall_scope(hit) -> str:
    origin = recall_origin(hit)
    label = f"subject={origin.subject}; source={origin.mode}; domain={origin.domain}"
    if origin.subject == "aiko" and origin.mode == "reflection":
        label += "; your own impression. Use the user's words to establish what they agreed to"
    if getattr(hit.record, "kind", "") == "catchphrase":
        label += "; recurring quotation, not a personal claim; authorship unproven"
    if getattr(hit, "memory_context", ""):
        label += "; " + hit.memory_context
    return f"[{label}] "


SELF_RECALL_HEADER = "Things you've shared / decided about yourself:"


def recall_groups(lines, user_display_name):
    headers = {
        "user": f"What you know about {user_display_name} (long-term memory):",
        "aiko": SELF_RECALL_HEADER,
        "relationship": "Memories about your shared relationship:",
        "world": "Learned world knowledge (not personal user testimony):",
        "unknown": "Memories with unresolved subject or source (do not assume personal facts):",
    }
    return [(headers[subject], lines[subject])
            for subject in headers if lines.get(subject)]
