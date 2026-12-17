"""Review completed concept-selection comparisons in a read-only chat database."""
import argparse
from collections import Counter
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
from statistics import median


def review(db, *, limit=100, examples=5, session=None, version=None):
    rows = db.execute(
        "SELECT s.assistant_id, s.receipt, u.id, u.content, a.content, a.created_at "
        "FROM concept_selection_shadow s JOIN messages a ON s.assistant_id=a.id "
        "JOIN messages u ON s.user_message_id=u.id WHERE (? IS NULL OR a.session_id=?) "
        "AND (? IS NULL OR json_extract(s.receipt, '$.version')=?) "
        "ORDER BY a.id DESC LIMIT ?", (session, session, version, version, limit),
    ).fetchall()
    changes = {name: 0 for name in ("ranking", "seeding", "continuity")}
    cases = []
    unchanged = None
    elapsed = []
    walks = 0
    seed_choices = 0
    compatible = 0
    retained = 0
    prefix_comparison = Counter()
    skipped = Counter()
    membership = Counter()
    versions = Counter()
    outcomes = Counter()
    walk_reasons = Counter()
    group_results = Counter()
    group_kinds = Counter()
    checked = Counter()
    changes_by_kind = Counter()
    live_covered = extra_covered = token_delta = 0
    group_ms = []
    group_examples = []
    for aid, raw, uid, question, reply, stamp in rows:
        rec = json.loads(raw)
        versions[rec["version"]] += 1
        if group := rec.get("memory_groups"):
            group_results[group["status"]] += 1
            group_kinds.update(group.get("kinds", []))
            checked.update(group.get("anchor_checks", []))
            live_covered += group.get("live_linked", 0)
            extra_covered += group.get("linked_delta", 0)
            token_delta += group.get("token_delta", 0)
            if group.get("candidate_kind") and group["status"] in {"would_add", "would_replace"}:
                changes_by_kind[group["candidate_kind"]] += 1
            if "elapsed_ms" in group:
                group_ms.append(group["elapsed_ms"])
            if group["status"] in {"would_add", "would_replace"} and len(group_examples) < examples:
                group_examples.append({"messages": [uid, aid], **group})
        if "skipped" in rec:
            skipped[rec["skipped"]] += 1
            continue
        arms = [rec[name] for name in ("live", "ranked", "seeded", "combined")]
        changed = []
        for name, old, new in zip(changes, arms[:-1], arms[1:], strict=True):
            if old != new:
                changes[name] += 1
                changed.append(name)
                membership[name] += set(old) != set(new)
        walks += rec["extra_walk"]
        if "selection_outcome" in rec:
            outcomes[rec["selection_outcome"]] += 1
        if "walk_reason" in rec:
            walk_reasons[rec["walk_reason"]] += 1
        seed_choices += 0 < len(rec["live_seeds"]) < rec["seed_candidates"]
        compatible += rec["follow_up"]
        retained += bool(rec["eligible_carry"])
        prefixes = rec["common_leading_flex_ids"]
        if prefixes:
            difference = prefixes["combined"] - prefixes["live"]
            outcome = "longer" if difference > 0 else "shorter" if difference < 0 else "same"
            prefix_comparison[outcome] += 1
        elapsed.append(rec["elapsed_ms"])
        if len(cases) < examples and (changed or rec["live_neighbors"] != rec["shadow_neighbors"]):
            cases.append({"time": stamp, "messages": [uid, aid], "user": question,
                          "actual_reply": reply, "changed": changed, **rec})
        elif (examples and unchanged is None and not changed and arms[0]
              and rec["live_neighbors"] == rec["shadow_neighbors"]):
            unchanged = {"time": stamp, "messages": [uid, aid], "user": question,
                         "actual_reply": reply, **rec}
    return {"recorded_turns": len(rows), "compared_turns": len(elapsed), "skipped": dict(skipped),
            "changed_order_or_membership": changes, "changed_membership": dict(membership),
            "alternate_graph_walks": walks, "walk_reasons": dict(walk_reasons),
            "receipt_versions": dict(versions),
            "selection_outcomes": dict(outcomes),
            "turns_with_alternative_seed_choices": seed_choices,
            "compatible_followups": compatible, "followups_with_reusable_concepts": retained,
            "adjacent_turn_leading_flex_ids_vs_live": dict(prefix_comparison),
            "median_shadow_ms": median(elapsed) if elapsed else None,
            "memory_groups": {"outcomes": dict(group_results), "kinds": dict(group_kinds),
                              "anchor_checks": dict(checked),
                              "changes_by_kind": dict(changes_by_kind),
                              "live_linked": live_covered, "linked_delta": extra_covered,
                              "estimated_token_delta": token_delta,
                              "p95_ms": sorted(group_ms)[math.ceil(len(group_ms) * .95) - 1]
                              if group_ms else None, "examples": group_examples},
            "examples": cases, "unchanged_control": unchanged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/chat_sessions.db"))
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--examples", type=int, default=5)
    parser.add_argument("--session")
    parser.add_argument("--version", type=int, help="Compare one shadow policy version only.")
    args = parser.parse_args()
    uri = args.db.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE name='concept_selection_shadow'")
        if not table.fetchone():
            parser.exit(message="No shadow records yet. Start the updated backend first.\n")
        result = review(db, limit=max(1, min(args.limit, 512)), examples=max(0, args.examples),
                        session=args.session, version=args.version)
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
