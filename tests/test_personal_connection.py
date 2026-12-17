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


def test_paraphrase_reuses_current_vector_and_preserves_receipt(host):
    memory = earlier(host, "I love watching the stars through a telescope.")
    text = "I got you a scope for observing the night sky."
    hits = connect(host, RagRetriever, text, "fiction:later", [], embedding=memory.embedding)
    assert len(hits) == 1 and hits[0].connection_owner == "fiction"
    assert host._chat_db.update_message_content(memory.source_message_id, "I changed my mind.")
    assert not connect(host, RagRetriever, text, "fiction:later", [], embedding=memory.embedding)


@pytest.mark.parametrize("query", [np.zeros(8), np.ones(7), np.eye(8)[0], np.full(8, np.nan)])
def test_unreliable_or_weak_vectors_cannot_suggest_a_connection(host, query):
    earlier(host)
    assert not connect(host, RagRetriever, "I got you a blue drawing case.",
                       "fiction:later", [], embedding=query)


def test_contextual_query_does_not_leak_into_current_turn(host):
    from unittest.mock import Mock

    memory = earlier(host)
    host._embedder = Mock()
    host._embedder.embed.return_value = np.eye(8)[0]
    original = RagRetriever._memory_to_hit(memory, score=.91)
    text = "I got you a telescope for the night sky."
    assert related(host, text, [original]) == [original]
    assert not original.connection_owner
    host._embedder.embed.assert_called_once_with(text)
    host._embedder.embed.side_effect = TimeoutError
    assert not related(host, text)


def test_only_eligible_news_needs_semantic_matching(host):
    from unittest.mock import Mock

    host._embedder = Mock()
    assert not related(host, "I got you a blue drawing case.")
    earlier(host)
    for text in ("Just thinking about drawing.", "I could give you a blue drawing case.",
                 "I got her a gift for a friend.", "I got a case. Anyway, let's eat.",
                 "You can no longer sketch with the blue pen."):
        assert not related(host, text)
    assert related(host)
    assert not connect(host, RagRetriever, "I made a blue drawing case.",
                       "fiction:noremember", [])
    host._embedder.embed.assert_not_called()


def test_stricter_configured_floor_is_respected(host):
    earlier(host)
    host._memory_settings = SimpleNamespace(score_threshold=.95)
    assert not connect(host, RagRetriever, "I made a blue drawing case.",
                       "fiction:later", [], embedding=np.array([1.] * 5 + [0.] * 3))


def competing(host):
    rows = []
    for i, subject in enumerate(("birds", "boats")):
        embedder = SimpleNamespace(embed=lambda text, i=i: np.eye(8, dtype=np.float32)[i])
        rows.append(statement_fixture(
            host._chat_db, host._memory_store, embedder, "self",
            f"I love drawing {subject} with colored pencils.", "assistant", key=f"fiction:old{i}",
        ))
    assert all(rows)
    return rows


def test_tie_preserves_ordinary_hits_but_specific_detail_wins(host):
    birds, boats = competing(host)
    hits = [RagRetriever._memory_to_hit(m, score=.6) for m in (boats, birds)]
    assert related(host, "I got you some colored pencils!", hits) is hits
    chosen = related(host, "I got you colored pencils for drawing birds!", hits)
    assert chosen[0].connection_owner == "fiction"
    assert chosen[0].record.id == str(birds.id)
    assert chosen[1] is hits[0]
    assert all(not hit.connection_owner for hit in hits)


def test_tiny_semantic_lead_and_stale_competitor(host):
    birds, boats = competing(host)
    news = "I made a watercolor kit for painting wildlife."
    query = np.array([.718, .696] + [0.] * 6)
    assert not connect(host, RagRetriever, news, "fiction:later", [], embedding=query)
    assert host._chat_db.update_message_content(boats.source_message_id, "I changed my mind.")
    winner, = connect(host, RagRetriever, news, "fiction:later", [], embedding=query)
    assert winner.record.id == str(birds.id)
