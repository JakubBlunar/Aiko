"""Inspect a SQLite snapshot of topic placements. No model calls or writes."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import numpy as np

from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.conversation.topic_label_worker import label_drift
from app.core.conversation.topic_memory_policy import topic_member_eligible
from app.core.infra import timephrase
from app.core.memory.memory_relations import SqlMemoryReader
from app.core.memory.pattern_accounting import PREFIX


def placements(db, limit=20, neighbors=5):
    """Compare assigned topics with local support, excluding the point itself.

    This measures current structure, not the exact state at original insertion.
    Count one vote per source message. Never change a memory's assignment.
    """
    limit, neighbors = max(1, min(100, limit)), max(1, min(20, neighbors))
    rows = db.execute(
        "SELECT m.id,a.cluster_id,m.source_message_id,m.embedding "
        "FROM memory_topic_assignments a JOIN memories m ON m.id=a.memory_id "
        "ORDER BY m.created_at DESC,m.id DESC").fetchall()
    results = []
    for width in {len(row[3] or b"") for row in rows[:limit]}:
        if not width or width % 4:
            continue
        cohort = [row for row in rows if len(row[3] or b"") == width]
        vectors = np.stack([np.frombuffer(row[3], dtype="<f4") for row in cohort])
        norms = np.linalg.norm(vectors, axis=1)
        valid = np.isfinite(norms) & (norms > 0)
        vectors[~valid] = 0
        vectors[valid] /= norms[valid, None]
        sums = {}
        for (_, cid, _, _), vec in zip(cohort, vectors, strict=True):
            sums[cid] = sums.get(cid, 0) + vec
        recent = {row[0] for row in rows[:limit]}
        for i, (mid, cid, source, _) in enumerate(cohort):
            if mid not in recent or not valid[i]:
                continue
            vec = vectors[i]
            scores = {}
            for key, total in sums.items():
                other = total - vec if key == cid else total
                length = np.linalg.norm(other)
                if length > 1e-6:
                    scores[key] = round(float(other @ vec / length), 4)
            sims = vectors @ vec
            seen = {source} if source is not None else set()
            votes = Counter()
            nearest = []
            for j in np.argsort(-sims, kind="stable"):
                ident, topic, origin, _ = cohort[j]
                if i == j or not valid[j] or origin in seen:
                    continue
                if origin is not None:
                    seen.add(origin)
                nearest.append((ident, topic, round(float(sims[j]), 4)))
                votes[topic] += 1
                if len(nearest) == neighbors:
                    break
            rivals = [key for key in scores if key != cid]
            rival = max(rivals, key=scores.get, default=None)
            majority = next((key for key, n in votes.items()
                             if n >= 2 and n * 2 > len(nearest)), None)
            results.append(dict(memory_id=mid, topic=cid, centroid=scores.get(cid),
                                rival=rival, rival_score=scores.get(rival), nearest=nearest,
                                same_topic_votes=votes[cid], majority=majority,
                                disagreement=majority is not None and majority != cid))
    order = {row[0]: i for i, row in enumerate(rows[:limit])}
    return sorted(results, key=lambda item: order[item["memory_id"]])


def _object(raw):
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _snapshot(db):
    # The cold dependency reader does not load expiry or ranking. Populate
    # its cache from SQLite directly. No embeddings or chat bodies here.
    reader = SqlMemoryReader(db)
    members = defaultdict(list)
    totals = Counter()
    fields = ("id", "content", "kind", "metadata", "source_message_id", "source_session",
              "created_at", "event_time", "temporal_type", "provenance", "salience",
              "use_count", "relevance_until")
    result = db.execute(
        "SELECT m." + ",m.".join(fields) + ",length(m.embedding),a.cluster_id "
        "FROM memories m LEFT JOIN memory_topic_assignments a ON a.memory_id=m.id ORDER BY m.id")
    for *values, width, cid in result:
        row = SimpleNamespace(**dict(zip(fields, values, strict=True)))
        row.metadata = _object(row.metadata)
        reader.cached[row.id] = row
        if not width or not topic_member_eligible(row):
            totals["ineligible_assigned"] += int(cid is not None)
            continue
        totals["eligible"] += 1
        if cid is None:
            totals["unassigned"] += 1
        else:
            totals["assigned"] += 1
            members[cid].append(row)
    return reader, members, totals


def _groups(db):
    intake, outcomes, kinds, checks = Counter(), Counter(), Counter(), Counter()
    live = delta = observed = 0
    for raw, in db.execute("SELECT value FROM kv_meta WHERE key GLOB ?", (PREFIX + "*",)):
        intake.update({k[6:]: v for k, v in _object(raw).items()
                       if k.startswith("links_") and type(v) is int})
    for raw, in db.execute("SELECT receipt FROM concept_selection_shadow"):
        group = _object(raw).get("memory_groups")
        if not isinstance(group, dict):
            continue
        outcomes[group.get("status", "unknown")] += 1
        if group.get("version") == 2:
            observed += 1
            checks.update(group.get("anchor_checks", []))
            live += group.get("live_linked", 0)
            delta += group.get("linked_delta", 0)
            if group.get("status") in {"would_add", "would_replace"}:
                kinds[group["candidate_kind"]] += 1
    return dict(collector=intake, shadow_outcomes=outcomes, comparisons_v2=observed,
                anchor_checks=checks, live_linked=live, linked_delta=delta, changes_by_kind=kinds)


def health(db, *, minimum):
    """Report separate populations for assignments, worker inputs and readable summaries."""
    now = timephrase.utcnow()
    reader, members, totals = _snapshot(db)
    kv = {key: _object(raw) for key, raw in db.execute(
        "SELECT key,value FROM kv_meta WHERE key GLOB 'aiko.topic_*'")}
    mapping = kv.get("aiko.topic_digest_map", {})
    labels = dict(db.execute("SELECT cluster_id,label FROM topic_clusters"))
    coverage, inputs, names, failures = Counter(), Counter(), Counter(), Counter()
    affected = []
    for key, mid in mapping.items():
        row = reader.cached.get(mid) if type(mid) is int else None
        if not row or row.kind != "topic_digest":
            state = "missing"
        elif current_digest_text(row, reader, now, require_all=True):
            state = "full"
        elif current_digest_text(row, reader, now):
            state = "partial"
        else:
            state = "unusable"
        coverage[state] += 1
        if state != "full" and key.isdecimal():
            affected.append(int(key))
    for cid, rows in members.items():
        head = max(rows, key=lambda row: (row.salience, row.use_count))
        cluster = SimpleNamespace(member_ids=[r.id for r in rows], representative_id=head.id)
        title = labels.get(cid)
        cached = kv.get(f"aiko.topic_label.{head.id}", {})
        if cached.get("user_pinned"):
            names["pinned"] += 1
        elif not title:
            names["untitled"] += 1
        else:
            sample = capture_sources(cluster, reader, limit=8)
            names[label_drift(title, sample) or "unflagged"] += 1
        if len(rows) < minimum:
            continue
        packet = capture_sources(cluster, reader, digest_at=now)
        inputs["dense"] += 1
        if packet.member_count < minimum:
            inputs["thin_after_filtering"] += 1
            continue
        if head.id not in packet.ids:
            inputs["alternative_sources"] += 1
        cached = kv.get(f"aiko.topic_digest.{head.id}", {})
        if str(cid) not in mapping:
            inputs["unmapped_with_sources"] += 1
        if cached.get("retry_fingerprint") == packet.fingerprint:
            due = timephrase.parse_iso(cached.get("retry_at"))
            failures[cached.get("retry_reason") or "legacy_unknown"] += 1
            inputs["cooling" if due and due > now else "retry_due"] += 1
            if (cached.get("retry_count") or 0) > 1:
                inputs["repeated_failures"] += 1
    return dict(as_of=now.isoformat(), topics=len(labels), assignment=totals, labels=names,
                digest_minimum=minimum, digest_inputs=inputs, digest_mapped=len(mapping),
                digest_coverage=coverage, check_topics=sorted(affected), retries=failures,
                groups=_groups(db))


def review(db, limit=20, *, minimum=6):
    details = placements(db, limit)
    return dict(checked=len(details), disagreements=sum(d["disagreement"] for d in details),
                placements=details, **health(db, minimum=max(2, minimum)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/chat_sessions.db"))
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--digest-minimum", type=int, default=6,
                        help="Set to the worker's minimum topic size (default 6)")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        print(json.dumps(review(db, args.limit, minimum=args.digest_minimum), indent=2))


if __name__ == "__main__":
    main()
