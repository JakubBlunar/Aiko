"""Compare ledger expiry policies on temporary SQLite backups.

Run python -m scripts.telemetry_retention_trial DATABASE --anchor 2026-12-04T00:00:00Z
with an optional --keep-days window (default 90).
The source is opened read-only. Only aggregate comparisons leave the scratch directory.
"""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_store import ConceptStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.cue_decision_store import CueDecisionStore
from app.core.memory.surfacing_outcome_store import SurfacingOutcomeStore
from app.core.memory.turn_prompt_block_store import TurnPromptBlockStore


TABLES = ("surfacing_outcomes", "cue_decisions", "turn_prompt_blocks")


class SnapshotDatabase(ChatDatabase):
    """Use production read helpers on a backup without running startup migrations."""

    def __init__(self, conn):
        self.connection = conn

    def _get_conn(self):
        return self.connection


def pages(conn):
    return {key: conn.execute(f"PRAGMA {key}").fetchone()[0]
            for key in ("page_size", "page_count", "freelist_count")}


def measure(conn):
    # Use the store read paths without running application startup or migrations.
    db = SnapshotDatabase(conn)
    outcomes = SurfacingOutcomeStore(db)
    cues = CueDecisionStore(db)
    blocks = TurnPromptBlockStore(db)
    concepts = ConceptStore(db)
    concepts.load_all()
    state = {}
    worker = ConceptLifecycleWorker(
        concept_store=concepts, memory_settings=SimpleNamespace(), agent_settings=SimpleNamespace(),
        surfacing_outcome_store_provider=lambda: outcomes, kv_get=state.get,
        kv_set=state.__setitem__,
    )
    standing = worker._maybe_refresh_standing(timephrase.utcnow())
    if not standing["standing_refreshed"]:
        raise RuntimeError("Standing refresh did not run")
    reports = {}
    for window in (7, 90, None):
        reach, declines = cues.reach_and_declines(window_days=window)
        reports[str(window or "lifetime")] = {
            "lanes": outcomes.lane_breakdown(window_days=window),
            "echo": outcomes.echo_breakdown(window_days=window),
            "floors": outcomes.semantic_floor_candidates(window_days=window),
            "cue_reach": reach, "cue_declines": declines,
            "block_rates": blocks.firing_rates(window_days=window),
            "block_turns": blocks.turns_recorded(window_days=window),
        }
    return {
        "counts": {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                   for table in TABLES},
        "pending": set(conn.execute(
            "SELECT id, assistant_message_id FROM surfacing_outcomes WHERE settled_at IS NULL")),
        "standing": (standing, state),
        "reports": reports,
    }


def trial(source, anchor, keep_days=90):
    if keep_days < 1:
        raise ValueError("The retention window must be at least one day")
    if anchor.tzinfo is None:
        raise ValueError("The cutoff anchor needs a timezone")
    anchor = anchor.astimezone(timezone.utc)
    cutoff = (anchor - timedelta(days=keep_days)).isoformat()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    result = {"anchor": anchor.isoformat(), "cutoff": cutoff, "keep_days": keep_days}
    with TemporaryDirectory(prefix="retention-", dir=scratch) as root, \
            timephrase.scoped_now(lambda: anchor), \
            closing(sqlite3.connect(Path(root) / "baseline.db")) as base:
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
            src.backup(base)
        base.execute("PRAGMA journal_mode=DELETE")
        before = measure(base)
        result["oldest_entry"] = {
            table: base.execute(f"SELECT MIN(created_at) FROM {table}").fetchone()[0]
            for table in TABLES
        }
        eligible = {table: base.execute(f"SELECT COUNT(*) FROM {table} WHERE created_at < ?",
                                        (cutoff,)).fetchone()[0] for table in TABLES}
        old_pending = base.execute("SELECT COUNT(*) FROM surfacing_outcomes WHERE created_at < ? "
                                   "AND settled_at IS NULL", (cutoff,)).fetchone()[0]
        result.update(before=before["counts"], eligible=eligible, pending=len(before["pending"]),
                      old_pending=old_pending, standing=before["standing"][0],
                      lifetime_block_turns=before["reports"]["lifetime"]["block_turns"],
                      initial_pages=pages(base))
        # A compacted control isolates the policy saving from pre-existing fragmentation.
        with closing(sqlite3.connect(Path(root) / "compact.db")) as control:
            base.backup(control)
            control.execute("VACUUM")
            compact = pages(control)
        result["compacted_control"] = compact
        for policy in ("age_only", "keep_pending"):
            with closing(sqlite3.connect(Path(root) / f"{policy}.db")) as conn:
                base.backup(conn)
                db = SnapshotDatabase(conn)
                if policy == "age_only":
                    SurfacingOutcomeStore(db).prune(keep_days)
                else:
                    conn.execute("DELETE FROM surfacing_outcomes WHERE created_at < ? "
                                 "AND settled_at IS NOT NULL", (cutoff,))
                    conn.commit()
                CueDecisionStore(db).prune(keep_days)
                TurnPromptBlockStore(db).prune(keep_days)
                after = measure(conn)
                removed = {k: v - after["counts"][k] for k, v in before["counts"].items()}
                expected = dict(eligible)
                if policy == "keep_pending":
                    expected["surfacing_outcomes"] -= old_pending
                if removed != expected:
                    raise RuntimeError(f"Unexpected pruning result for {policy}")
                deleted_pages = pages(conn)
                conn.execute("VACUUM")
                compact_after = pages(conn)
                result[policy] = {
                    "removed": removed, "pending_lost": len(before["pending"] - after["pending"]),
                    "standing_equal": before["standing"] == after["standing"],
                    "changed_reports": {
                        window: [k for k, v in rows.items() if after["reports"][window][k] != v]
                        for window, rows in before["reports"].items()
                    },
                    "lifetime_block_turns": after["reports"]["lifetime"]["block_turns"],
                    "after_delete": deleted_pages, "compacted": compact_after,
                    "saved_compacted_bytes": ((compact["page_count"] - compact_after["page_count"])
                                              * compact["page_size"]),
                }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--anchor", required=True, type=datetime.fromisoformat)
    parser.add_argument("--keep-days", type=int, default=90)
    args = parser.parse_args()
    print(json.dumps(trial(args.database, args.anchor, args.keep_days), indent=2))


if __name__ == "__main__":
    main()
