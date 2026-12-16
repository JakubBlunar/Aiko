"""TG5: exercise the derived memberships independently of geometric clustering."""
from contextlib import closing
import sqlite3
from time import perf_counter
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.conversation.topic_cluster_store import ClusterRow, TopicClusterStore
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.typed_groups import groups_for
from scripts.typed_memory_replay import CASES, save


VECTOR = np.array([1., 0.], dtype=np.float32)
EMBEDDER = SimpleNamespace(embed=lambda _: VECTOR.copy())


def lookup(db, store, mid):
    return groups_for(mid, store=store, db=db, owner="fiction")


@pytest.mark.parametrize("case", [CASES[0], CASES[5]], ids=lambda c: c.name)
def test_reload_rebuild_pin_rename_merge_split_and_remove(tmp_path, case):
    path = tmp_path / "topics.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        first = save(db, store, EMBEDDER, case)
        second = save(db, store, EMBEDDER, case, prior=first)
        expected = lookup(db, store, first.id)
        assert expected.groups and not expected.partial

    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        def verify():
            for mid in (first.id, second.id):
                assert lookup(db, store, mid) == expected
                assert not groups_for(mid, store=store, db=db, owner="someone").groups
                assert store.get(mid).use_count == 0

        verify()
        clusters = TopicClusterStore(db)
        graph = TopicGraph(store, min_cluster_size=2, cluster_store=clusters)
        assert graph.rebuild() == 1
        verify()
        cid = graph.cluster_id_for(first.id)
        assert graph.set_cluster_label(cid, "A new label")
        assert store.set_pinned(first.id, True).pinned
        verify()
        assert not store.set_pinned(first.id, False).pinned
        # Simulate the resulting assignments of a split and merge on disk.
        for left, right in ((10, 11), (20, 20)):
            assignments = {first.id: left, second.id: right}
            clusters.replace_all([
                ClusterRow(k, "Reused label", VECTOR, list(assignments.values()).count(k))
                for k in set(assignments.values())
            ], assignments)
            assert clusters.load_all()[1] == assignments
            verify()
        assert store.delete(first.id)
        assert not lookup(db, store, second.id).groups
        assert not lookup(db, store, first.id).groups


def reverse_bytes(conn):
    """Count pages freed only on a disposable in-memory snapshot (no dbstat needed)."""
    with closing(sqlite3.connect(":memory:")) as copy:
        conn.backup(copy)
        size = copy.execute("PRAGMA page_size").fetchone()[0]
        before = copy.execute("PRAGMA freelist_count").fetchone()[0]
        copy.execute("DROP INDEX idx_memories_plan_report")
        copy.execute("DROP INDEX idx_memories_contextual_relation")
        return (copy.execute("PRAGMA freelist_count").fetchone()[0] - before) * size


def test_incremental_reports_need_no_group_maintenance(tmp_path):
    path = tmp_path / "measure.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        conn = store._get_conn()
        initial = reverse_bytes(conn)
        sample = []
        writes = []
        for i in range(64):
            case = CASES[5 if i % 2 else 1]
            first = save(db, store, EMBEDDER, case)
            start = perf_counter()
            second = save(db, store, EMBEDDER, case, prior=first)
            writes.append((perf_counter() - start) * 1000)
            sample.extend((first.id, second.id))
        before = conn.total_changes
        reads = []
        for mid in sample:
            start = perf_counter()
            view = lookup(db, store, mid)
            reads.append((perf_counter() - start) * 1000)
            assert len(view.groups) == 1 and not view.partial
        assert conn.total_changes == before
        final = reverse_bytes(conn)
        assert final >= initial > 0
        print("rows", len(sample), "reverse index bytes", initial, final,
              "p95 ms for full update fixture", float(np.percentile(writes, 95)),
              "p95 ms for one lookup", float(np.percentile(reads, 95)))
