from contextlib import closing
from datetime import timedelta

import pytest

from app.core.conversation.occasion_review import compare_accounts
from app.core.conversation.topic_cluster_store import TopicClusterStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.group_occasion_replay import CASES, arrange, baseline, invalidate, read_pair
from tests.test_memory_extractor_watermark import _FakeEmbedder


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "occasions.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_cross_topic_delayed_retelling_and_withdrawal(history, case, index):
    db, store = history
    ids = arrange(db, store, _FakeEmbedder(), case)
    before = db._get_conn().total_changes
    accounts = read_pair(db, store, ids)
    first, later = accounts
    assert first.topic_id != later.topic_id
    elapsed = timephrase.parse_iso(later.recorded_at) - timephrase.parse_iso(first.recorded_at)
    assert elapsed == timedelta(days=30)
    review = baseline(case[2], accounts)
    result = compare_accounts(*read_pair(db, store, ids), review)
    assert result["account_count"] == 2
    assert result["relation"] == case[4]
    assert result["occasion_count"] == {"same": 1, "distinct": 2}.get(case[4])
    assert db._get_conn().total_changes == before
    assert all(store.get(mid).use_count == 0 for mid in ids)
    invalidate(db, store, ids, review, index)


def test_same_message_other_owner_or_regrouping_cannot_reuse_a_count(history):
    db, store = history
    case = CASES[2]
    ids = arrange(db, store, _FakeEmbedder(), case)
    review = baseline(case[2], read_pair(db, store, ids))
    assert review is not None
    for accounts in (
        read_pair(db, store, ids, owner="other"),
        read_pair(db, store, ids[::-1]),
        read_pair(db, store, (ids[0], ids[0])),
    ):
        assert baseline(case[2], accounts) is None
        assert compare_accounts(*accounts, review)["occasion_count"] is None
    TopicClusterStore(db).set_assignment(ids[1], 1)
    reread = read_pair(db, store, ids)
    assert baseline(case[2], reread) is None
    assert compare_accounts(*reread, review)["review_stale"]
