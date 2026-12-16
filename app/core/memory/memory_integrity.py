"""Shared source/scope checks for insert, rewrite and consolidation."""
from dataclasses import asdict
import re

from app.core.infra import timephrase
from app.core.memory.activity_reports import reason_report
from app.core.memory.merge_details import details_allow_merge
from app.core.memory.memory_origin import MemoryOrigin, memory_origin, reference_boundary
from app.core.memory.participant_observation import (
    participant_source_current, participants_allow_merge,
)
from app.core.memory.request_wording import ADDITION, CHANGE, request_activity


def merge_source_key(memory):
    """Ephemeral full source check, without upgrading historical support hashes."""
    from app.core.concepts.concept_support import memory_revision, revision_hash

    metadata = getattr(memory, "metadata", None) or {}
    return revision_hash([memory_revision(memory),
                          getattr(memory, "temporal_type", None),
                          getattr(memory, "provenance", None),
                          getattr(memory, "tier", None),
                          getattr(memory, "pinned", False),
                          metadata.get("admission"), metadata.get("consolidated_into"),
                          metadata.get("source_ids"), metadata.get("source_revisions"),
                          metadata.get("consolidation_lineage"),
                          metadata.get("participant_observation"),
                          reference_boundary(memory)])


def participant_survivor_current(store, memory_id, committed_key):
    if committed_key is None:
        return True
    survivor = store.get(memory_id)
    return (survivor is not None and merge_source_key(survivor) == committed_key
            and participant_source_current(survivor, store))


# Two preference claims can describe different choices, or one can scope
# the other. Keep that distinction through both insertion and consolidation.
_PREFERENCE_DETAIL = re.compile(
    r"\b(?:I (?:still |usually )?prefer|only|except|unless|because|"
    r"another reason|other than|was wrong about|no longer)\b", re.I)


def _preference_change(memory, *, compare_details):
    preference = getattr(memory, "kind", "") == "preference"
    if not preference and not compare_details:
        return ()
    metadata = getattr(memory, "metadata", None) or {}
    fidelity = metadata.get("claim_fidelity") or {}
    if not isinstance(fidelity, dict) or fidelity.get("basis") != "reported":
        return ()
    sources = fidelity.get("sources")
    if not isinstance(sources, list):
        return ()
    if preference and metadata.get("request_change"):
        return tuple((s.get("session_id"), s.get("message_id"), s.get("revision"))
                     for s in sources if isinstance(s, dict))
    distinctions = []
    for source in sources:
        if not isinstance(source, dict) or source.get("role") != "user":
            continue
        quote = source.get("quote")
        if not isinstance(quote, str):
            continue
        # A specific purpose may be stored as a fact, even alongside a
        # near-identical description of the action alone.
        if ((compare_details and reason_report(quote))
                or preference and (CHANGE.search(quote)
                                   or compare_details and _PREFERENCE_DETAIL.search(quote)
                                   or ADDITION.search(quote) and request_activity(quote))):
            distinctions.append(" ".join(quote.casefold().split()).rstrip(".!"))
    return tuple(distinctions)


def compatible_memories(first, second, *, consolidation=False):
    a, b = memory_origin(first), memory_origin(second)
    if a.subject == "unknown" or b.subject == "unknown":
        return False
    if (a.subject, a.mode, a.domain) != (b.subject, b.mode, b.domain):
        return False
    # Separate observations of the same self preference can establish recurrence.
    # A later reversal must survive even a near-identical embedding.
    if a.subject == "aiko" and a.mode == "declaration":
        dates = [(getattr(m, "metadata", None) or {}).get("taste_source_at")
                 for m in (first, second)]
        if any(dates) and (consolidation or first.content != second.content
                           or str(dates[0])[:10] != str(dates[1])[:10]):
            return False
    # Rewriting would let a new claim inherit the survivor's source. During
    # insertion even identical embeddings can describe different works or
    # distinct publications. An exact repeat of the same evidence is still safe.
    left, right = reference_boundary(first), reference_boundary(second)
    if left or right:
        if (consolidation or left != right or first.kind != second.kind
                or first.content != second.content):
            return False
        sources = ("source_url", "source_urls", "supporting_quote", "public_relation",
                   "source_message_ids", "reflective_derivation", "pursuit_evidence")
        if any((first.metadata or {}).get(key) != (second.metadata or {}).get(key)
               for key in sources):
            return False
    if consolidation and a.mode not in {"observation", "declaration"}:
        return False
    if getattr(first, "provenance", "inferred") != getattr(second, "provenance", "inferred"):
        return False
    # Only compare detailed source wording between two cited reports. A provisional
    # notebook entry can still earn its first citation via recovered_evidence.
    cited = all((getattr(m, "metadata", None) or {}).get("claim_fidelity")
                for m in (first, second))
    if (_preference_change(first, compare_details=cited)
            != _preference_change(second, compare_details=cited)):
        return False
    from app.core.memory.observation_receipts import facet_scope

    if facet_scope(first) != facet_scope(second):
        return False
    if getattr(first, "temporal_type", "durable") != getattr(second, "temporal_type", "durable"):
        return False
    first_time, second_time = (getattr(m, "event_time", None) for m in (first, second))
    if (getattr(first, "temporal_type", "durable") == "future_plan"
            and not first_time and not second_time):
        recorded = [timephrase.parse_iso(getattr(m, "created_at", None)) for m in (first, second)]
        if (None in recorded or abs((recorded[0] - recorded[1]).total_seconds()) > 6 * 3600):
            return False
    if getattr(first, "temporal_type", "durable") in {"past_event", "ongoing"}:
        # Two writers can quote the very same undated event. Never use this
        # exception to merge identical words spoken on a different occasion.
        same_report = (not consolidation and cited and first.temporal_type == "past_event"
                       and _same_event_receipt(first, second))
        if (not first_time or not second_time) and not same_report:
            return False
    if any(value and timephrase.parse_iso(value) is None for value in (first_time, second_time)):
        return False
    if timephrase.parse_iso(first_time) != timephrase.parse_iso(second_time):
        return False
    if not details_allow_merge(first.content, second.content):
        return False
    if not participants_allow_merge(first, second, keep_first=not consolidation):
        return False
    if getattr(first, "kind", "") == "promise" or getattr(second, "kind", "") == "promise":
        return all((getattr(first, "metadata", None) or {}).get(key)
                   == (getattr(second, "metadata", None) or {}).get(key)
                   for key in ("promise_who", "promise_status", "promise_deadline"))
    return True


def _same_event_receipt(first, second):
    if first.content != second.content:
        return False
    for row in (first, second):
        fidelity = row.metadata.get("claim_fidelity")
        if (row.kind not in {"event", "self_tagged", "fact"}
                or not isinstance(fidelity, dict) or fidelity.get("basis") != "reported"
                or any(row.metadata.get(k) for k in ("contextual_relation", "follow_through",
                                                      "content_versions", "memory_repair"))):
            return False
        sources = fidelity.get("sources")
        if (not isinstance(sources, list) or len(sources) != 1
                or not isinstance(sources[0], dict) or not sources[0].get("revision")
                or sources[0].get("role") != "user" or not sources[0].get("quote")
                or not row.source_message_id or not row.source_session
                or sources[0].get("message_id") != row.source_message_id
                or sources[0].get("session_id") != row.source_session):
            return False
    return (first.metadata["claim_fidelity"]["sources"]
            == second.metadata["claim_fidelity"]["sources"])


def normalize_memory_time(content, temporal_type, event_time, recorded_at):
    """Classify stale wording without inventing an unknown event date."""
    event = timephrase.parse_iso(event_time)
    if event_time and event is None:
        event_time = None
    direction = timephrase.deictic_direction(content)
    if temporal_type in {"durable", "preference"} and direction:
        temporal_type = "future_plan" if direction == timephrase.FUTURE else "past_event"
    written = timephrase.parse_iso(recorded_at)
    if (temporal_type == "past_event" and event is not None
            and written is not None and event > written):
        temporal_type = "future_plan"
    return temporal_type, event_time


def conflict_scope_compatible(first, second):
    """Different actors, purposes or episodes are not factual contradictions."""
    a, b = memory_origin(first), memory_origin(second)
    factual = {"observation", "declaration", "interpretation", "world_fact"}
    if a.subject == "unknown" or (a.subject, a.domain) != (b.subject, b.domain):
        return False
    if a.mode not in factual or b.mode not in factual:
        return False
    from app.core.memory.memory_relations import context_scope

    if context_scope(first) != context_scope(second):
        return False
    scope = getattr(first, "temporal_type", "durable")
    if scope != getattr(second, "temporal_type", "durable"):
        return False
    if scope not in {"durable", "preference"}:
        dates = [timephrase.parse_iso(getattr(m, "event_time", None)) for m in (first, second)]
        return dates[0] is not None and dates[0] == dates[1]
    return True


def rewrite_metadata(memory, metadata, *, at, curated=False):
    """Retain bounded old wording; a synthesis does not inherit verbatim authority."""
    from app.core.concepts.concept_support import memory_revision

    result = dict(metadata)
    result.pop("participant_observation", None)
    previous = (memory.metadata or {}).get("content_versions", [])
    versions = ([v for v in previous if isinstance(v, dict)][-1:]
                if isinstance(previous, list) else [])
    version = {"content": memory.content[:4000], "truncated": len(memory.content) > 4000,
               "revision": memory_revision(memory), "provenance": memory.provenance,
               "kind": memory.kind, "temporal_type": memory.temporal_type,
               "event_time": memory.event_time, "replaced_at": at}
    versions.append(version)
    original = (memory.metadata or {}).get("original_content")
    result["original_content"] = dict(original) if isinstance(original, dict) else dict(version)
    result["content_versions"] = versions
    origin = memory_origin(memory)
    mode = origin.mode
    writer = "manual_edit" if curated else "content_rewrite"
    if result.get("memory_repair") and not (memory.metadata or {}).get("memory_repair"):
        writer = "memory_repair"
    elif result.get("memory_repair_ask"):
        result.pop("memory_repair", None)
        result.pop("memory_repair_ask", None)
    if not curated and mode in {"observation", "declaration"}:
        mode = "interpretation"
    result["memory_origin"] = asdict(MemoryOrigin(
        origin.subject, mode, writer, origin.domain,
    ))
    if not curated and isinstance(result.get("admission"), dict):
        result["admission"] = {**result["admission"], "reason": "derived_rewrite"}
    return result
