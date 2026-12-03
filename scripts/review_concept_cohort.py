"""Export a reproducible, source-linked concept review without changing live state.

Private output belongs outside tracked fixtures. Missing or model-authored evidence
remains explicit; the export does not certify support, independence or quality.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict, deque
from itertools import islice
from pathlib import Path

from app.core.infra import timephrase

FIELDS = ("supported", "distinct", "scope_correct", "natural_register")


def _interleave(groups):
    remaining = deque(iter(group) for group in groups)
    while remaining:
        group = remaining.popleft()
        try:
            row = next(group)
        except StopIteration:
            continue
        yield row
        remaining.append(group)


def select_sample(rows, *, limit=24, seed="ordinary-use-v1", sampling="subject-first"):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["subject"], row["kind"], row["status"])].append(dict(row))
    for group in groups.values():
        group.sort(key=lambda row: hashlib.sha256(f"{seed}:{row['id']}".encode()).hexdigest())
    strata = sorted(groups)
    if sampling == "legacy":
        stream = _interleave(groups[key] for key in strata)
    elif sampling == "subject-first":
        by_subject = defaultdict(list)
        for key in strata:
            by_subject[key[0]].append(groups[key])
        stream = _interleave(_interleave(group) for group in by_subject.values())
    else:
        raise ValueError(f"Unknown sampling method: {sampling}")
    return list(islice(stream, max(0, limit)))


def _source(conn, kind, ident):
    if kind == "memory":
        row = conn.execute(
            "SELECT id,content,kind,created_at,source_message_id,metadata,provenance,"
            "temporal_type,event_time FROM memories WHERE id=?", (ident,),
        ).fetchone()
        if row is None:
            return {"type": kind, "id": ident, "missing": True}
        record = dict(row)
        meta = json.loads(record.pop("metadata") or "{}")
        ids = [record["source_message_id"]] if record["source_message_id"] else []
        ids += list(meta.get("admission", {}).get("source_message_ids", []))
        messages = []
        for mid in list(dict.fromkeys(ids))[:4]:
            message = conn.execute(
                "SELECT id,role,content,created_at FROM messages WHERE id=?", (mid,),
            ).fetchone()
            messages.append(dict(message) if message else {"id": mid, "missing": True})
        record["messages"] = messages
        record["source_authority"] = meta.get("source_authority", "unknown")
        return {"type": kind, **record}
    if kind == "concept":
        row = conn.execute(
            "SELECT id,label,rationale,status,subject,kind FROM concepts WHERE id=?", (ident,),
        ).fetchone()
    elif kind == "cluster":
        # Evidence edges use representative MEMORY ids, not database cluster ids.
        # Cached labels are descriptive only; a current cluster cannot recreate
        # the historical membership that supported an earlier claim.
        cached = conn.execute("SELECT value FROM kv_meta WHERE key=?",
                              (f"aiko.topic_label.{ident}",)).fetchone()
        label = json.loads(cached[0]) if cached else {}
        return {"type": kind, "id": ident, "label": label.get("label", ""),
                "representative": _source(conn, "memory", ident),
                "historical_membership": "not_reconstructed"}
    else:
        row = None
    return {"type": kind, **dict(row)} if row else {"type": kind, "id": ident, "missing": True}


def score_annotations(sample, annotations):
    sampled = {str(row["id"]) for row in sample}
    report = {}
    for field in FIELDS:
        values = [row.get(field) for key, row in annotations.items() if key in sampled]
        if any(value is not None and type(value) is not bool for value in values):
            raise ValueError("annotation values must be true, false or null")
        judged = [value for value in values if value is not None]
        report[field] = {"judged": len(judged), "passed": sum(judged),
                         "rate": sum(judged) / len(judged) if judged else None}
    return report


def compare_concepts(conn, left_id, right_id):
    """Compare direct premises on the current snapshot before judging a possible duplicate."""
    if left_id == right_id:
        raise ValueError("Choose two different concept IDs")
    concepts = []
    supports = []
    for ident in (left_id, right_id):
        row = conn.execute(
            "SELECT id,subject,kind,status,label,rationale,created_at,promoted_at "
            "FROM concepts WHERE id=?", (ident,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown concept ID: {ident}")
        concepts.append(dict(row))
        supports.append(set(tuple(r) for r in conn.execute(
            "SELECT src_type,src_id FROM concept_edges WHERE dst_type='concept' "
            "AND dst_id=? AND relation='evidence'", (str(ident),),
        )))
    left, right = supports
    result = {"concepts": concepts, "scope": "current direct evidence edges"}
    for name, refs in (("shared", left & right), ("left_only", left - right),
                       ("right_only", right - left)):
        result[name] = {"count": len(refs), "truncated": len(refs) > 8,
                        "examples": [_source(conn, *ref) for ref in sorted(refs)[:8]]}
    return result


def collect(conn, *, since, until=None, limit=24, seed="ordinary-use-v1", annotations=None,
            sampling="subject-first"):
    until = until or timephrase.utcnow().isoformat()
    rows = conn.execute(
        "SELECT id,label,rationale,subject,kind,status,created_at,promoted_at,"
        "confidence,distinct_source_count FROM concepts "
        "WHERE julianday(created_at)>=julianday(?) AND julianday(created_at)<=julianday(?) "
        "AND status IN ('active','candidate')",
        (since, until),
    ).fetchall()
    sample = select_sample(rows, limit=limit, seed=seed, sampling=sampling)
    for row in sample:
        edges = conn.execute(
            "SELECT src_type,src_id FROM concept_edges WHERE dst_type='concept' "
            "AND dst_id=? AND relation='evidence' ORDER BY src_type,src_id LIMIT 9",
            (str(row["id"]),),
        ).fetchall()
        row["evidence_truncated"] = len(edges) > 8
        row["evidence"] = [_source(conn, edge["src_type"], edge["src_id"])
                           for edge in edges[:8]]
        row["review_flags"] = ["relative_time"] if timephrase.has_relative_deictic(
            row["label"],
        ) else []
        row["annotation"] = (annotations or {}).get(str(row["id"]),
                                                   {field: None for field in FIELDS})
    return {
        "since": since, "until": until, "seed": seed,
        "eligible": len(rows), "sampled": len(sample),
        "strata": dict(Counter(f"{r['subject']}/{r['kind']}/{r['status']}" for r in sample)),
        "sampling": sampling,
        "eligible_subjects": dict(Counter(r["subject"] for r in rows)),
        "sampled_subjects": dict(Counter(r["subject"] for r in sample)),
        "selection": "deterministic stratified sample; not prevalence-weighted",
        "scoreboard": score_annotations(sample, annotations or {}),
        "limits": "Direct evidence only; excerpts and cluster labels are not proof of entailment "
                  "or independent support. No unjudged item is scored as correct.",
        "sample": sample,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/chat_sessions.db"))
    parser.add_argument("--since", required=True)
    parser.add_argument("--until")
    parser.add_argument("--limit", type=int, default=24)
    parser.add_argument("--seed", default="ordinary-use-v1")
    parser.add_argument("--sampling", choices=("subject-first", "legacy"), default="subject-first")
    parser.add_argument("--compare-concepts", nargs=2, type=int, metavar=("LEFT", "RIGHT"),
                        help="Also inspect the shared and separate evidence of two known claims")
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    annotations = (
        json.loads(args.annotations.read_text(encoding="utf-8")) if args.annotations else {}
    )
    conn = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        report = collect(conn, since=args.since, until=args.until,
                         limit=max(1, min(args.limit, 100)),
                         seed=args.seed, annotations=annotations, sampling=args.sampling)
        if args.compare_concepts:
            try:
                report["comparison"] = compare_concepts(conn, *args.compare_concepts)
            except ValueError as exc:
                parser.error(str(exc))
    finally:
        conn.close()
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"sample", "comparison"}},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
