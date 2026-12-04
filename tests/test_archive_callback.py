from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.conversation.long_arc_callback import ALLOWED_KINDS
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.rag.archive_callback import grounded_candidates, retry_current


@pytest.fixture
def history(tmp_path):
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    path = tmp_path / "archive.db"
    db = ChatDatabase(path)
    store = MemoryStore(path)

    def add(text, vector, age=0, tier="long_term"):
        with timephrase.scoped_now(lambda: now - timedelta(days=age)):
            return store.add(text, "event", np.asarray(vector, dtype=np.float32), tier=tier,
                             provenance="stated", skip_dedupe=True, source_session="mira:craft")

    try:
        paper = add("Mira has started folding maps again.", [1, 0])
        clothing = add("Mira is sewing a new pocket.", [0, 1])
        old = add("Mira mended a folded map with a scrap from a pocket.", [.9, .1], 70, "archive")
        yield store, now, paper, clothing, old
    finally:
        store.close()
        db._get_conn().close()


def pick(history, scored, *, owner="mira"):
    store, now, *_ = history
    hits = [SimpleNamespace(record=row, score=score, search_similarity=score)
            for row, score in scored]
    return grounded_candidates(hits, store, now=now, min_age_days=21, min_cosine=.55,
                               recall_floor=.4, allowed_kinds=ALLOWED_KINDS, owner=owner)


def test_archived_callback_requires_agreement_about_the_current_activity(history):
    _, _, paper, clothing, old = history
    # Weaker direct match than a conventional callback, but both identify map folding.
    assert [c.memory_id for c in pick(history, [(paper, .8), (old, .46), (clothing, .3)])] == [
        old.id]
    assert not pick(history, [(clothing, .8), (old, .65), (paper, .3)])
    assert not pick(history, [(old, .8)])
    assert not pick(history, [(paper, .8), (old, .39)])
    assert not pick(history, [(paper, .8), (old, .65)], owner="someone_else")


def test_salience_cannot_push_an_archive_hit_over_the_recall_floor(history):
    store, now, paper, _, old = history
    hits = [SimpleNamespace(record=paper, score=.78, search_similarity=.8),
            SimpleNamespace(record=old, score=.41, search_similarity=.39)]
    assert not grounded_candidates(hits, store, now=now, min_age_days=21, min_cosine=.55,
                                   recall_floor=.4, allowed_kinds=ALLOWED_KINDS, owner="mira")


@pytest.mark.parametrize("change", ["edit", "supersede", "expire", "delete"])
def test_source_change_withholds_old_callback_and_released_cue(history, change):
    store, now, paper, _, old = history
    hits = [(paper, .8), (old, .7)]
    candidate, = pick(history, hits)
    payload = {"memory_id": old.id, "archive_revision": candidate.archive_revision}
    assert retry_current(payload, store, now, "mira")
    assert not retry_current({"memory_id": old.id}, store, now, "mira")
    if change == "edit":
        store.update(old.id, content="Mira used the scrap to mark a page.")
    elif change == "supersede":
        store.update(old.id, metadata={"superseded_by": paper.id})
    elif change == "expire":
        store.update(old.id, temporal_type="past_event", relevance_until="2026-10-10")
    else:
        store.delete(old.id)
    assert not pick(history, hits)
    assert not retry_current(payload, store, now, "mira")
