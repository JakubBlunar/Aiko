"""A provisional notebook entry must not swallow a stronger source during deduplication."""
import re

from app.core.memory.reflective_evidence import eligible


_TASTE = re.compile(r"I (prefer|like|love|enjoy|dislike|want|need) ([\w '-]{2,160})[.!]?")


def _quoted_claim(incoming):
    """A complete attributed quote can embed quite differently from a short notebook tag."""
    meta = incoming.metadata or {}
    admission = meta.get("admission")
    if (incoming.kind not in {"preference", "fact"} or not isinstance(admission, dict)
            or admission.get("writer") != "extractor" or not incoming.source_message_id
            or admission.get("supersedes_memory_id") or incoming.event_time
            or incoming.temporal_type not in {"durable", "preference"}
            or any(meta.get(k) for k in ("observation", "follow_through", "contextual_relation",
                                         "item_context", "pursuit_evidence"))):
        return None
    who = admission.get("subject_name")
    prefix = f'{who} said, “'
    if not who or not incoming.content.startswith(prefix) or not incoming.content.endswith("”"):
        return None
    match = _TASTE.fullmatch(incoming.content[len(prefix):-1])
    return f"{who} {match[1]}s {match[2]}" if match else None


def quoted_notebook_id(incoming, store):
    """Nominate a single possible match. The locked update rechecks the note and live source."""
    claim = _quoted_claim(incoming)
    if claim is None:
        return None
    matches = [
        m.id for m in store.list_recent(kind="self_tagged", limit=32, pinned_first=False)
        if m.source_session == incoming.source_session and m.content.rstrip(".!") == claim
        and uncited_note(m) and incoming.source_message_id in m.metadata["admission"].get(
            "input_message_ids", [])
    ]
    return matches[0] if len(matches) == 1 else None


def uncited_note(memory):
    admission = memory.metadata.get("admission") or {}
    return (isinstance(admission, dict) and memory.kind == "self_tagged"
            and memory.source_message_id is None
            and admission.get("writer") == "inline" and admission.get("subject") == "user"
            and not admission.get("evidence") and not memory.metadata.get("claim_fidelity"))


def recovered_evidence(memory, incoming, conn):
    """Match the whole user statement in the original window, never vector similarity."""
    if (not uncited_note(memory) or not eligible(memory) or memory.pinned
            or memory.tier != "scratchpad"
            or incoming.kind not in {"preference", "fact"}
            or memory.source_session != incoming.source_session
            or memory.temporal_type != "durable"
            or incoming.temporal_type not in {"preference", "durable"}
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
    match = _TASTE.fullmatch(row[0])
    if not match:
        return None
    who, _, rest = memory.content.rstrip(".!").partition(" ")
    verb = match[1] + "s "
    if who != admission.get("subject_name") or rest != verb + match[2]:
        return None
    quoted = (_quoted_claim(incoming) == memory.content.rstrip(".!")
              and incoming.content == f'{who} said, “{row[0]}”')
    paraphrase = (incoming.temporal_type == "durable"
                  and incoming.content.startswith(who + " " + verb)
                  and incoming.content.rstrip(".!").removeprefix(who + " " + verb) in {
                      match[2], "her " + match[2], "his " + match[2], "their " + match[2]})
    if not (quoted or paraphrase):
        return None
    return {"claim_fidelity": fidelity,
            "admission": {**original, "evidence": [{"message_id": mid, "quote": row[0]}],
                          "source_message_ids": [mid], "evidence_writer": "extractor"}}
