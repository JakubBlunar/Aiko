from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.personal_connection import connect, statement
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.recall_format import format_block
from scripts.home_awareness_replay import statement_fixture


@pytest.fixture
def host(tmp_path):
    path = tmp_path / "past.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield SimpleNamespace(_user_id="fiction", _chat_db=db, _memory_store=store)


def earlier(host, words="I love cobalt pencil rolls.", kind="self", key="fiction:earlier"):
    return statement_fixture(host._chat_db, host._memory_store, SimpleNamespace(
        embed=lambda text: np.ones(8, dtype=np.float32)), kind, words,
        "assistant" if kind == "self" else "user", key)


def related(host, text="I made you a cobalt pencil roll!", hits=None):
    return connect(host, RagRetriever, text, "fiction:later", hits or [])


@pytest.mark.parametrize("text", [
    "I made a cobalt scarf.", "I made a cobalt pencil roll for a friend.",
    "Imagine I made you a cobalt pencil roll.", "Cobalt pencil rolls are nice.",
    "I made a cobalt pencil roll. Anyway, let's eat.", "I never made a cobalt pencil roll.",
])
def test_weak_match_or_wrong_context(host, text):
    earlier(host)
    assert not related(host, text)


@pytest.mark.parametrize("key", ["fiction:later", "someone:earlier", "unknown"])
def test_account_and_session_boundaries(host, key):
    earlier(host, key=key)
    assert not related(host)


@pytest.mark.parametrize("kind,words,who", [
    ("self", "I want a cobalt pencil roll.", "Aiko (you)"),
    ("preference", "I love cobalt pencil rolls.", "Mira"),
    ("promise", "I'll sew you a cobalt pencil roll.", "Mira"),
    ("fact", "I wanted a cobalt pencil roll for painting.", "Mira"),
])
def test_quote_is_attributed_once_and_rechecked_after_selection(host, kind, words, who):
    memory = earlier(host, words, kind)
    original = RagRetriever._memory_to_hit(memory, score=.45)
    hits = related(host, hits=[original])
    assert len(hits) == 1 and not original.connection_owner
    assert hits[0].connection_owner == "fiction"

    def render():
        return format_block(hits, memory_store=host._memory_store, chat_db=host._chat_db,
                            user_display_name="Mira")

    text = render()
    assert who + " said" in text and text.count(words) == 1
    assert host._chat_db.update_message_content(memory.source_message_id, words + " Not anymore.")
    assert not render()
    assert not related(host)


def test_inactive_or_unverified_is_ineligible(host):
    memory = earlier(host, "I'll sew you a cobalt pencil roll.", "promise")
    for row in (replace(memory, tier="archive"), replace(memory, metadata={}),
                replace(memory, metadata={**memory.metadata, "promise_status": "fulfilled"}),
                replace(memory, metadata={**memory.metadata, "superseded_by": 28})):
        assert not statement(row, host._memory_store, host._chat_db, "fiction")
