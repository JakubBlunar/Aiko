"""A provisional notebook entry must not swallow a stronger source during deduplication."""
import re


def uncited_note(memory):
    admission = memory.metadata.get("admission") or {}
    return (isinstance(admission, dict) and memory.kind == "self_tagged"
            and memory.source_message_id is None
            and admission.get("writer") == "inline" and admission.get("subject") == "user"
            and not admission.get("evidence") and not memory.metadata.get("claim_fidelity"))


def recovered_evidence(memory, incoming, conn):
    """Match the whole user statement in the original window, never vector similarity."""
    if (not uncited_note(memory) or memory.pinned or memory.tier != "scratchpad"
            or incoming.kind not in {"preference", "fact"}
            or memory.source_session != incoming.source_session
            or memory.temporal_type != "durable" or incoming.temporal_type != "durable"
            or memory.metadata.get("content_versions") or memory.metadata.get("memory_repair")):
        return None
    original = memory.metadata["admission"]
    admission = incoming.metadata.get("admission") or {}
    fidelity = incoming.metadata.get("claim_fidelity") or {}
    mid = incoming.source_message_id
    if not isinstance(admission, dict) or not isinstance(fidelity, dict):
        return None
    sources = fidelity.get("sources") or []
    if (not isinstance(sources, list)
            or admission.get("writer") != "extractor" or admission.get("subject") != "user"
            or not isinstance(mid, int) or mid not in original.get("input_message_ids", [])
            or fidelity.get("basis") != "reported" or fidelity.get("version") != 1
            or fidelity.get("event_time") or len(sources) != 1
            or not isinstance(sources[0], dict) or sources[0].get("message_id") != mid
            or sources[0].get("role") != "user"
            or sources[0].get("session_id") != memory.source_session):
        return None
    from app.core.concepts.concept_support import revision_hash

    row = conn.execute(
        "SELECT content, created_at FROM messages WHERE id=? AND session_id=? AND role='user'",
        (mid, memory.source_session),
    ).fetchone()
    if (not row or row[0] != sources[0].get("quote")
            or str(row[1]) != sources[0].get("source_at")
            or revision_hash(["user", row[0], memory.source_session])
            != sources[0].get("revision")):
        return None
    # Compare one complete statement. A new qualifier, different verb or another
    # person's name cannot be normalized into evidence for the original note.
    match = re.fullmatch(r"I (prefer|like|love|enjoy|dislike|want|need) ([\w '-]{2,160})[.!]?",
                         row[0])
    if not match:
        return None
    who, _, rest = memory.content.rstrip(".!").partition(" ")
    verb = match[1] + "s "
    if (who != admission.get("subject_name") or rest != verb + match[2]
            or not incoming.content.startswith(who + " " + verb)
            or incoming.content.rstrip(".!").removeprefix(who + " " + verb) not in {
                match[2], "her " + match[2], "his " + match[2], "their " + match[2]}):
        return None
    return {"claim_fidelity": fidelity,
            "admission": {**original, "evidence": [{"message_id": mid, "quote": row[0]}],
                          "source_message_ids": [mid], "evidence_writer": "extractor"}}
