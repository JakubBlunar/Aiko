"""Immutable, role-balanced inputs and receipts for one topic summary."""
from collections import defaultdict, deque
from copy import deepcopy
from dataclasses import asdict, dataclass
import re
from types import SimpleNamespace

from app.core.concepts.concept_support import memory_revision, revision_hash
from app.core.conversation.digest_fidelity import claim_fields_valid, current_state_fresh
from app.core.conversation.digest_relations import grounded_relation, needs_grounding
from app.core.conversation.reference_reply import REFERENCE_GAP, REFERENCE_QUESTION
from app.core.conversation.topic_memory_policy import topic_member_eligible
from app.core.infra import timephrase
from app.core.memory import promise_lifecycle, public_knowledge
from app.core.memory.memory_origin import memory_origin, origin_annotation, research_derivative
from app.core.memory.observation_receipts import longitudinal_sources_current
from app.core.memory.plan_timing import historical_plan
from app.core.memory.reflective_evidence import eligible


@dataclass(frozen=True)
class DigestSources:
    rows: tuple
    fingerprint: str
    member_count: int
    revisions: tuple

    @property
    def ids(self):
        return [row.id for row in self.rows]

    def render(self, *, max_chars, now):
        return "\n".join(self.render_rows(now=now))

    def render_rows(self, *, now):
        lines = []
        for row in self.rows:
            # The old soft target clipped trailing exceptions. Capture bounds
            # whole records instead; never show a qualification-free prefix.
            lines.append(f"ID {row.id} " + timephrase.format_memory_line(row, now)
                         + " [" + origin_annotation(row) + "]")
        return lines


def _source_revision(row, store):
    if not topic_member_eligible(row) or not eligible(row) or not 0 < len(row.content) <= 1000:
        return None
    origin = memory_origin(row)
    if research_derivative(row) or public_knowledge.research_only(row):
        return None
    if (origin.subject == "unknown"
            or origin.mode in {"hypothetical", "question", "summary", "unknown"}
            or not longitudinal_sources_current(row, store)):
        return None
    # Keep the signature format shared with receipts from existing digests.
    return revision_hash([memory_revision(row), asdict(origin),
                          getattr(row, "temporal_type", "durable"),
                          getattr(row, "provenance", "inferred"), True])


def _account_key(row, role):
    """Prefer actual citations over the shared input window of a collector pass."""
    meta = row.metadata if isinstance(row.metadata, dict) else {}
    admission = meta.get("admission")
    ids = (admission.get("source_message_ids") if isinstance(admission, dict)
           else meta.get("source_message_ids"))
    if not ids and row.source_message_id:
        ids = [row.source_message_id]
    if (isinstance(ids, (list, tuple)) and ids
            and all(type(mid) is int and mid > 0 for mid in ids)):
        return role, row.source_session, frozenset(ids)
    return None


def _spread_accounts(ordered, limit):
    """Offer different accounts first. Keep other details available as backfill."""
    if limit <= 0:
        return []
    seen, copies, wording = set(), set(), set()
    first, rest = [], []
    for row in ordered:
        origin = memory_origin(row)
        role = origin.subject, origin.mode, origin.domain
        key = _account_key(row, role)
        detail = (role, row.kind, row.temporal_type, row.event_time, row.provenance,
                  row.relevance_until, row.content.strip())
        if key is not None and (key, detail) in copies:
            continue
        if key is not None:
            copies.add((key, detail))
        if len(ordered) > limit and (key in seen or detail in wording):
            rest.append(row)
        else:
            first.append(row)
            if len(first) == limit:
                break
            wording.add(detail)
            if key is not None:
                seen.add(key)
    return (first + rest)[:limit]


def capture_sources(cluster, store, *, limit=16, digest_at=None):
    """Keep archival evidence for labels. Digest inputs must pass recall's expiry gate."""
    rows, signatures = [], []
    for mid in sorted({int(mid) for mid in cluster.member_ids}):
        memory = store.get(mid)
        if memory is None:
            continue
        row = SimpleNamespace(**{key: deepcopy(getattr(memory, key, default)) for key, default in (
            ("id", mid), ("content", ""), ("kind", ""), ("metadata", {}), ("created_at", ""),
            ("source_session", None), ("source_message_id", None),
            ("event_time", None), ("temporal_type", "durable"), ("provenance", "inferred"),
            ("salience", .5),
            ("relevance_until", None),
        )})
        if digest_at is not None and not _source_live(row, "history", digest_at):
            continue
        signature = _source_revision(row, store)
        if signature is not None:
            signatures.append((mid, signature))
            if row.content.strip():
                rows.append(row)

    def rank(row):
        stamp = timephrase.parse_iso(row.created_at)
        return (-(stamp.timestamp() if stamp else 0), -float(row.salience), row.id)

    ordered = sorted(rows, key=rank)
    groups = defaultdict(deque)
    picked = []
    for row in ordered:
        if row.id == cluster.representative_id:
            picked.append(row)
        else:
            origin = memory_origin(row)
            groups[(origin.subject, origin.mode, origin.domain)].append(row)
    while groups:
        for key in list(groups):
            picked.append(groups[key].popleft())
            if not groups[key]:
                del groups[key]
    selected = tuple(_spread_accounts(picked, limit))
    # Keep unaffected worker caches warm. A displaced record needs a new
    # input receipt even if the cluster itself has not changed.
    version = "scope_clauses_v1"
    if {r.id for r in selected} != {r.id for r in picked[:limit]}:
        version = ["distinct_accounts_v1", sorted(r.id for r in selected)]
    by_id = dict(signatures)
    revisions = tuple((row.id, by_id[row.id]) for row in selected)
    return DigestSources(selected, revision_hash([version, signatures]),
                         len(rows), revisions)


def digest_expired(memory, now):
    receipt = (getattr(memory, "metadata", None) or {}).get("summary_claims")
    if not isinstance(receipt, dict):
        return False
    saved = receipt.get("valid_until")
    until = timephrase.parse_iso(saved)
    return saved is not None and (until is None or until < now)


def digest_relations_current(memory, sources):
    """Revisit just cached digests with unsupported links on normal worker runs."""
    receipt = (getattr(memory, "metadata", None) or {}).get("summary_claims") or {}
    claims = receipt.get("claims") if isinstance(receipt, dict) else None
    if not needs_grounding(memory.content) and not (
        isinstance(claims, list) and any(isinstance(c, dict) and c.get("relation") for c in claims)
    ):
        return True
    if not isinstance(claims, list) or not claims or receipt.get("text") != memory.content:
        return False
    rows = {r.id: r for r in sources.rows}
    return all(
        claim_fields_valid(c) and all(mid in rows for mid in c["source_ids"])
        and grounded_relation(c, [rows[mid] for mid in c["source_ids"]])
        for c in claims
    )


_PERSONAL_HISTORY = re.compile(
    r"\bdid (?:i|we) (?:see|hear|watch|try|get|receive|find|buy|choose|use|visit|do|say|tell)\b"
    r"|\bwhat happened (?:when (?:i|we)|(?:on|during) (?:my|our))\b"
    r"|\b(?:my|our) (?:own )?(?:visit|experience|trip)\b", re.I)
_GENERAL_ACCOUNT = re.compile(r"\b(?:in general|generally speaking)\b", re.I)


def draft_recallable(content, metadata, store, now):
    """New summaries must survive the same projection as a retrieved row, in full."""
    candidate = SimpleNamespace(kind="topic_digest", content=content, metadata=metadata)
    return bool(current_digest_text(candidate, store, now, require_all=True))


def current_digest_text(memory, store, now, *, source_allowed=None, query="", require_all=False):
    """Project complete, currently supported clauses from the canonical receipt."""
    if getattr(memory, "kind", None) != "topic_digest" or not eligible(memory):
        return None
    now = timephrase.to_aware(now)
    until = timephrase.parse_iso(getattr(memory, "relevance_until", None))
    if (until and until < now) or digest_expired(memory, now):
        return None
    meta = getattr(memory, "metadata", None) or {}
    receipt, revisions = meta.get("summary_claims"), meta.get("source_revisions")
    offered = meta.get("source_ids")
    if (not isinstance(receipt, dict) or receipt.get("version") != 1
            or receipt.get("text") != memory.content
            or not isinstance(revisions, dict) or not isinstance(offered, list)
            or not 1 <= len(offered) <= 16 or any(type(mid) is not int for mid in offered)):
        return None
    claims = receipt.get("claims")
    if not isinstance(claims, list) or not 1 <= len(claims) <= 4:
        return None

    personal = bool(_PERSONAL_HISTORY.search(query))
    general = bool(REFERENCE_QUESTION.search(query) or _GENERAL_ACCOUNT.search(query))
    sources, supported = {}, []
    has_external_reference = False
    for claim in claims:
        if not claim_fields_valid(claim):
            continue
        ids = claim["source_ids"]
        for mid in ids:
            if mid in sources:
                continue
            source = store.get(mid) if mid in offered else None
            saved = revisions.get(str(mid), revisions.get(mid))
            sources[mid] = (source if source is not None and saved
                            and (source_allowed is None or source_allowed(source))
                            and public_knowledge.source_applies(source, query, now=now)
                            and _source_revision(source, store) == saved else None)
        scope = claim["scope"]
        rows = [sources[mid] for mid in ids]
        if not all(row is not None and _source_live(row, scope, now) for row in rows):
            continue
        if not grounded_relation(claim, rows):
            continue
        origins = [memory_origin(row) for row in rows]
        domains = ", ".join(sorted({origin.domain for origin in origins}))
        cited = ", ".join(str(mid) for mid in ids)
        text = " ".join(claim["text"].split())
        line = (f"[subject={claim['subject']}; scope={scope}; domain={domains}; "
                f"sources={cited}] {text}")
        preferred = False
        if general:
            external = (scope == "world_knowledge" and claim["subject"] == "world"
                        and all(o.subject == "world" and o.domain == "external"
                                and o.mode == "world_fact" for o in origins))
            has_external_reference |= external
            preferred = external and not personal
        elif personal:
            preferred = (scope == "history" and claim["subject"] in {"user", "relationship"}
                         and all(o.subject in {"user", "relationship"}
                                 and o.domain == "conversation" and o.mode == "observation"
                                 for o in origins))
        supported.append((preferred, line))
    # Stable ties preserve the stored order, including for neutral or mixed questions.
    lines, length = [], 0
    if general and supported and not has_external_reference:
        lines.append(REFERENCE_GAP)
        length = len(REFERENCE_GAP) + 1
    for _, line in sorted(supported, key=lambda entry: entry[0], reverse=True):
        if length + len(line) <= 1200:
            lines.append(line)
            length += len(line) + 1
    if require_all and (len(supported) != len(claims) or len(lines) != len(claims)):
        return None
    return "\n".join(lines) or None


def _source_live(row, scope, now):
    until = timephrase.parse_iso(getattr(row, "relevance_until", None))
    if until and until < now:
        return False
    if scope == "current_state":
        return current_state_fresh(row, now)
    if scope == "intention":
        if row.kind == "promise" and promise_lifecycle.promise_status(row) in {
            promise_lifecycle.STATUS_DROPPED, promise_lifecycle.STATUS_FULFILLED,
        }:
            return False
        return not historical_plan(row, now)
    return True
