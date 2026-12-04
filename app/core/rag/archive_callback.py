"""Use the closest active topic as independent evidence for a cold-memory callback."""
from dataclasses import replace

from app.core.concepts.concept_support import memory_revision
from app.core.conversation.long_arc_callback import candidates_from_hits
from app.core.conversation.topic_memory_policy import topic_member_eligible
from app.core.memory.memory_origin import memory_origin
from app.core.memory.recall_records import owned
from app.core.memory.observation_receipts import (
    earlier_observation_current, longitudinal_sources_current,
)
from app.core.proactive.topic_match import cosine


def current(row, store, now, owner):
    from app.core.rag.rag_retriever import _temporal_filter_drops

    return (topic_member_eligible(row) and owned(row.source_session, owner)
            and not (row.metadata or {}).get("superseded_reason")
            and not _temporal_filter_drops(row, now)
            and earlier_observation_current(row, store)
            and longitudinal_sources_current(row, store))


def _personal_observation(row):
    origin = memory_origin(row)
    return (origin.domain == "conversation" and origin.subject in {"user", "relationship"}
            and origin.mode in {"observation", "declaration"})


def grounded_candidates(hits, store, *, now, min_age_days, min_cosine, recall_floor, allowed_kinds,
                        owner):
    rows = store.get_many(hit.record.id for hit in hits)
    usable = []
    anchor = None
    active = []
    for hit in hits:
        row = rows.get(int(hit.record.id))
        if (not current(row, store, now, owner) or row.content != hit.record.content
                or row.kind != hit.record.kind):
            continue
        similarity = hit.search_similarity if hit.search_similarity is not None else hit.score
        floor = recall_floor if row.tier == "archive" else min_cosine
        if similarity >= floor:
            usable.append(hit)
        if row.tier != "archive" and _personal_observation(row):
            active.append(row)
            if anchor is None and similarity >= min_cosine:
                anchor = row

    out = []
    for candidate in candidates_from_hits(usable, now=now, min_age_days=min_age_days,
                                          allowed_kinds=allowed_kinds):
        row = rows[candidate.memory_id]
        if row.tier == "archive":
            # Turn-to-note affinity alone can be one shared object. The best
            # active subject of this turn must independently fit the old note.
            if anchor is None or not _personal_observation(row):
                continue
            same_message = (row.source_message_id is not None
                            and anchor.source_message_id == row.source_message_id)
            if anchor.content == row.content or same_message:
                continue
            alignment = cosine(anchor.embedding, row.embedding)
            if alignment is None or alignment < min_cosine:
                continue
            if all((cosine(peer.embedding, row.embedding) or 0) <= alignment
                   for peer in active if peer.id != anchor.id):
                out.append(replace(candidate, archive_revision=memory_revision(row)))
        else:
            out.append(candidate)
    return out


def retry_current(payload, store, now, owner):
    revision = payload.get("archive_revision")
    if store is None or not payload.get("memory_id"):
        return not revision
    row = store.get(payload["memory_id"])
    if not current(row, store, now, owner):
        return False
    if payload.get("repair_revision"):
        from app.core.memory.fact_check_queue import claim_revision

        if claim_revision(row) != payload["repair_revision"]:
            return False
    if not revision:
        # Older pool entries did not verify an archive nomination.
        return getattr(row, "tier", None) != "archive"
    return memory_revision(row) == revision
