"""Deliberate brain notes with optional literal, owner-bound conversation support."""
from __future__ import annotations

import json
import logging

from app.core.memory.memory_admission import admit_source_note
from app.core.infra import timephrase
from app.core.memory.memory_store import VALID_TEMPORAL_TYPES
from app.core.memory.observation_receipts import receipt_sources_current
from app.core.services.memory_tags import REMEMBER_TAG_RE

log = logging.getLogger("app.inline_memory")


def memory_awareness(enabled: bool, user_name: str = "the user") -> str:
    if not enabled:
        return ""
    name = user_name or "the user"
    user_example = json.dumps({
        "content": f"{name} asks for a pause between clues during games.",
        "quote": "please pause between clues during games",
        "temporal_type": "preference",
    })
    self_example = json.dumps({
        "content": "I prefer making rough models before drawing.",
        "quote": "I prefer making rough models before drawing.",
        "temporal_type": "preference",
    })
    return (
        "Your private memory notebook. When something matters beyond this turn, you can "
        "actually keep it by appending an invisible tag to your reply. Especially consider "
        "a new personal milestone, correction, recurring communication need or boundary, "
        "an explicit request to remember, and decisions of your own. Choose zero to two. "
        "Skip routine actions, passing banter and one-off instructions. Speak naturally. "
        "Don't claim you saved anything.\n"
        f"Who said it? Use these formats even if earlier examples omit the quote.\n"
        f"1. {name} tells you something or asks you to do something. Write about {name}, "
        f"even if you agree. Copy exact words from their current or previous message. "
        f"Example after ‘please pause between clues during games’:\n[[remember:{user_example}]]\n"
        "2. You independently decide something about yourself AND say so in this reply "
        "or either of your preceding two. Only then may you quote your own exact words "
        f"in a self note. Example after you say ‘I prefer making rough models before "
        f"drawing.’:\n[[remember:self:{self_example}]]\n"
        "Keep conditions, exceptions and purpose. A proposal isn't adoption, a plan isn't "
        "a result, describing a creation doesn't establish authorship. Quoting someone else "
        "doesn't make their words yours. Optional temporal_type is durable, preference, "
        "ongoing, past_event or future_plan. For content only (quote stays verbatim): "
        + timephrase.STORED_TEXT_TIME_RULE
    )


def _candidate(body: str, kind: str, rows) -> dict:
    if not body.startswith("{"):
        return {"content": body, "kind": kind, "temporal_type": "durable"}
    try:
        value = json.loads(body)
    except (ValueError, TypeError):
        raise ValueError("invalid_note_json") from None
    if not isinstance(value, dict) or set(value) - {"content", "quote", "temporal_type"}:
        raise ValueError("invalid_note_fields")
    content, quote = value.get("content"), value.get("quote")
    temporal = value.get("temporal_type", "durable")
    if (not isinstance(content, str) or not 4 <= len(content.strip()) <= 2000
            or not isinstance(quote, str) or not 3 <= len(quote.strip()) <= 1000
            or not isinstance(temporal, str) or temporal not in VALID_TEMPORAL_TYPES):
        raise ValueError("invalid_note_fields")
    if timephrase.has_relative_deictic(content) or "[[" in content or "]]" in content:
        raise ValueError("unstable_note_text")
    role = "assistant" if kind == "self" else "user"
    source = next((row for row in reversed(rows)
                   if row.role == role and quote in row.content), None)
    if source is None:
        raise ValueError("quote_not_in_owner_turn")
    return {"content": content.strip(), "kind": kind, "temporal_type": temporal,
            "evidence": [{"message_id": source.id, "quote": quote}]}


def capture_inline_memories(raw_text, *, db, store, embedder, session_key,
                            assistant_message_id, salience, notify=None, lookup_turn=False,
                            user_name_provider=None):
    if store is None or embedder is None or not raw_text or not assistant_message_id:
        return
    try:
        rows = list(db.get_messages_before(session_key, before_id=assistant_message_id, limit=4))
        current = db.get_message_row(assistant_message_id)
        if (current is None or current.session_id != session_key
                or current.role != "assistant"):
            return
        rows.append(current)
    except Exception:
        log.debug("inline memory source read failed", exc_info=True)
        return
    seen = set()
    for match in REMEMBER_TAG_RE.finditer(raw_text):
        body = match["body"].strip()
        kind = "self" if (match["kind"] or "").lower() == "self" else "self_tagged"
        try:
            candidate = _candidate(body, kind, rows)
        except ValueError as exc:
            log.info("inline memory refused: reason=%s", exc)
            continue
        if len(candidate["content"]) < 4:
            continue
        key = (kind, candidate["content"].casefold())
        if key in seen:
            continue
        candidate, admission = admit_source_note(
            candidate, rows, session_key=session_key, writer="inline",
            proposal_message_id=assistant_message_id, lookup_turn=lookup_turn,
            user_name=user_name_provider() if user_name_provider else "the user",
        )
        if not admission.accepted:
            log.info("inline memory refused: reason=%s",
                     admission.metadata.get("claim_fidelity_refusal", "invalid_evidence"))
            continue
        seen.add(key)
        if len(seen) > 2:
            break
        try:
            embedding = embedder.embed(candidate["content"])
            if not receipt_sources_current(admission.metadata.get("claim_fidelity"), store):
                log.info("inline memory refused: reason=source_changed")
                continue
            memory = store.add(
                content=candidate["content"], kind=kind, embedding=embedding, salience=salience,
                source_session=session_key, source_message_id=admission.source_message_id,
                metadata=admission.metadata, tier=admission.tier,
                confidence=0.85 if admission.provenance == "stated" or kind == "self" else 0.5,
                temporal_type=candidate["temporal_type"], provenance=admission.provenance,
            )
        except Exception:
            log.debug("inline memory write failed", exc_info=True)
            continue
        if memory is not None:
            log.info("inline memory saved: kind=%s memory_id=%s cited=%s fallback=%s",
                     kind, getattr(memory, "id", None),
                     bool(admission.metadata.get("claim_fidelity")),
                     admission.metadata.get("source_note_fallback"))
        if memory is not None and notify is not None:
            try:
                notify(memory)
            except Exception:
                log.debug("inline memory notification failed", exc_info=True)
