"""Inspect a SQLite snapshot of topic placements. No model calls or writes."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np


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


def review(db, limit):
    details = placements(db, limit)
    return dict(checked=len(details), disagreements=sum(d["disagreement"] for d in details),
                placements=details)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/chat_sessions.db"))
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        print(json.dumps(review(db, args.limit), indent=2))


if __name__ == "__main__":
    main()
