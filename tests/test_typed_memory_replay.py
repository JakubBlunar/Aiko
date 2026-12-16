"""Exercise the controls without depending on an installed model."""
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.typed_memory_replay import CASES, retrieve, save


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_group_control_has_the_intended_sources(tmp_path, case):
    path = tmp_path / "topic.db"
    db = ChatDatabase(path)
    embedder = SimpleNamespace(embed=lambda _: np.array([1., 0.], dtype=np.float32))
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        first = save(db, store, embedder, case)
        second = save(db, store, embedder, case, prior=first)
        _, _, live, ideal = retrieve(db, store, embedder, case, first, second)
        assert [int(hit.record.id) for hit in live] == (
            [1, 2] if case.together else [2] if case.reverse else [1])
        assert len(ideal) == (2 if case.link else 1)
        assert first.use_count == second.use_count == 0
