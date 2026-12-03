"""Count available dialogue per concept family in a read-only archive snapshot."""
import argparse
from collections import Counter, defaultdict, deque
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.dialogue_evidence import dialogue_packet
from app.core.memory.memory_relations import SqlMemoryReader
from scripts.review_concept_cohort import select_sample


def _premises(cid, assess, skipped):
    seen, memories = set(), {}
    queue = deque([cid])
    while queue and len(seen) < 16 and len(memories) < 16:
        child = queue.popleft()
        if child in seen:
            continue
        seen.add(child)
        report = assess(child)
        if not report["tracked"] or not report["viable"]:
            skipped["untracked" if not report["tracked"] else "no_viable_set"] += 1
            continue
        for index in report["valid_sets"]:
            for kind, ident, _ in report["support_sets"][index]:
                if kind == "concept":
                    queue.append(int(ident))
                elif kind in {"cluster", "memory", "moment"}:
                    # The historic cluster anchor identifies its representative memory only.
                    memories.setdefault(int(ident), None)
    if queue or len(memories) > 16:
        skipped["traversal_limit"] += 1
    return list(memories)[:16]


def review(conn, since, until, *, limit=100):
    def kv_get(key):
        row = conn.execute("SELECT value FROM kv_meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    store = ConceptStore(SimpleNamespace(_get_conn=lambda: conn, kv_get=kv_get))
    store.load_all()
    assess = lru_cache(maxsize=256)(store.dependencies.assess)
    memory = lru_cache(maxsize=256)(SqlMemoryReader(conn).get)
    cursor = conn.execute(
        "SELECT id,subject,kind,status FROM concepts "
        "WHERE julianday(created_at)>=julianday(?) AND julianday(created_at)<julianday(?) "
        "AND status IN ('active','candidate')", (since, until),
    )
    fields = [col[0] for col in cursor.description]
    rows = [dict(zip(fields, row, strict=True)) for row in cursor]
    families = defaultdict(Counter)
    skips = Counter()
    for row in select_sample(rows, limit=limit):
        counts = families[f"{row['subject']}/{row['kind']}"]
        counts["reviewed"] += 1
        mids = _premises(row["id"], assess, skips)
        inputs = [m for mid in mids if (m := memory(mid)) is not None]
        packet = dialogue_packet(conn, inputs)
        skips.update(packet.skipped)
        counts["with_exchange"] += bool(packet.exchanges)
        counts["exchanges"] += len(packet.exchanges)
        counts["message_reads"] += packet.message_reads
    totals = sum(families.values(), Counter())
    return {"eligible": len(rows), "reviewed": totals["reviewed"], "totals": dict(totals),
            "families": dict(families), "omissions": dict(skips)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/chat_sessions.db"))
    parser.add_argument("--since", required=True, help="inclusive UTC ISO date or timestamp")
    parser.add_argument("--until", required=True, help="exclusive UTC ISO date or timestamp")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    def utc_arg(text):
        try:
            stamp = datetime.fromisoformat(text)
        except ValueError:
            parser.error("Choose ISO dates or timestamps for the review window")
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).astimezone(
            timezone.utc).isoformat()

    since, until = utc_arg(args.since), utc_arg(args.until)
    if since >= until or not 1 <= args.limit <= 1000:
        parser.error("Choose an increasing UTC window and a sample size from 1 to 1000")
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        print(json.dumps(review(conn, since, until, limit=args.limit), indent=2))


if __name__ == "__main__":
    main()
