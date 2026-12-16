from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.typed_groups import _INCOMING, groups_for
from scripts.typed_memory_replay import CASES, save


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "groups.db"
    db = ChatDatabase(path)
    embedder = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        def add(case, prior=None):
            return save(db, store, embedder, case, prior=prior)

        def lookup(row, owner="fiction"):
            return groups_for(row.id, store=store, db=db, owner=owner)

        yield db, store, add, lookup


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_direct_links_in_both_directions(history, case):
    db, store, add, lookup = history
    first = add(case)
    second = add(case, first)
    before = db._get_conn().total_changes
    view = lookup(first)
    assert view == lookup(second)
    assert not view.partial
    if not case.link:
        assert not view.groups
        return
    group, = view.groups
    assert group.root.memory_id == first.id
    member, = group.updates
    assert member.memory_id == second.id
    assert member.role == case.link
    assert member.message_id == second.source_message_id
    assert second.use_count == first.use_count == 0
    assert db._get_conn().total_changes == before
    for sql in _INCOMING.values():
        plan = db._get_conn().execute("EXPLAIN QUERY PLAN " + sql, (first.id, 9)).fetchall()
        assert any("SEARCH memories USING INDEX" in row[3] for row in plan)


def test_one_memory_in_multiple_groups_without_transitive_membership(history):
    _, _, add, lookup = history
    case = next(c for c in CASES if c.name == "context")
    root = add(case)
    situation = add(case, root)
    revision = add(replace(case, link="changed_preference",
                           update="I now prefer long answers when tired instead."), root)
    groups = {g.kind: g for g in lookup(root).groups}
    assert sorted(groups) == ["contrast", "revision"]
    assert groups["contrast"].root.role == "example"
    assert groups["revision"].root.role == "original"
    for row in (situation, revision):
        group, = lookup(row).groups
        assert group.root.memory_id == root.id
        assert [m.memory_id for m in group.updates] == [row.id]


@pytest.mark.parametrize("change", ["other_owner", "missing_owner", "prior", "source",
                                     "report", "absorbed", "expiry", "receipt", "withdrawn"])
def test_withhold_stale_or_out_of_scope_link(history, change):
    db, store, add, lookup = history
    case = CASES[1]
    first = add(case)
    second = add(case, first)
    assert lookup(first).groups
    if change in {"other_owner", "missing_owner"}:
        assert not lookup(first, "" if change == "missing_owner" else "other").groups
        return
    if change == "prior":
        store.update(first.id, content="Mira planned a walking trip.")
    elif change == "report":
        store.update(second.id, content="Mira reported another plan.")
    elif change in {"source", "withdrawn"}:
        with db._get_conn() as conn:
            if change == "source":
                conn.execute("UPDATE messages SET content='Different plan' WHERE id=?",
                             (first.source_message_id,))
            else:
                conn.execute("DELETE FROM messages WHERE id=?", (second.source_message_id,))
    elif change == "expiry":
        store.update(second.id, relevance_until="2000-01-01T00:00:00Z")
    elif change == "receipt":
        receipt = dict(second.metadata["follow_through"], subject="aiko")
        store.update(second.id, metadata={"follow_through": receipt}, metadata_merge=True)
    else:
        store.update(second.id, metadata={"consolidated_into": first.id}, metadata_merge=True)
    assert not lookup(first).groups
    assert not lookup(second).groups


def test_bounded_incoming_reports(history):
    _, _, add, lookup = history
    case = CASES[2]
    first = add(case)
    for n in range(10):
        add(replace(case, update=f"I started the cedar bench section {n}."), first)
    view = lookup(first)
    assert view.partial
    assert len(view.groups[0].updates) == 8
