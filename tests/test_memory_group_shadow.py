from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.selection_shadow import record_completed
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from scripts.review_concept_shadow import review
from scripts.typed_memory_replay import CASES, compare_visible, retrieve, save


@pytest.fixture
def pair(tmp_path):
    path = tmp_path / "shadow.db"
    db = ChatDatabase(path)
    embedder = SimpleNamespace(embed=lambda _: np.array([1., 0., 0., 0.], dtype=np.float32))
    case = CASES[0]
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        first = save(db, store, embedder, case)
        second = save(db, store, embedder, case, prior=first)
        rag, query, hits, _ = retrieve(db, store, embedder, case, first, second)
        yield db, store, first, second, rag, query, hits


def test_one_missing_report_can_only_spend_a_spare_slot_or_replace_a_weaker_sibling(pair):
    db, store, first, second, rag, query, hits = pair

    def compare(**kwargs):
        return compare_visible(rag, store, db, query, hits, **kwargs)

    assert compare()["candidate"] == second.id
    assert compare(spare=0)["status"] == compare(slot=False)["status"] == "keep_selection"
    distractor = store.add("An unrelated report.", "event", query, skip_dedupe=True)
    hit = rag._memory_to_hit(distractor, score=.6, expansion=True)
    hits.append(hit)
    assert compare(spare=0)["status"] == "keep_selection"
    assert compare()["displaced"] == distractor.id
    hit.score = 1.
    assert compare()["status"] == "keep_selection"
    hit.score = .6
    hit.memory_pinned = True
    assert compare()["status"] == "keep_selection"
    hit.memory_pinned = False
    hit.expansion = False
    assert compare(slot=False)["status"] == "keep_selection"
    assert not first.use_count and not second.use_count and not distractor.use_count


def test_low_relevance_or_edit_does_not_replace_anything(pair):
    db, store, first, _, rag, query, hits = pair
    assert compare_visible(rag, store, db, -query, hits)["status"] == "low_similarity"
    store.update(first.id, content="A different activity.")
    assert compare_visible(rag, store, db, query, hits)["status"] == "anchor_changed"


def test_finished_turn_only_compares_visible_hits_without_changing_the_prompt(pair, tmp_path):
    from tests.test_context_budget import RegionBuilderTests

    db, store, first, second, rag, _, hits = pair
    host, _ = RegionBuilderTests()._host()
    host._memory_settings.enabled = True
    host.session_key, host._user_id, host._chat_db = "fiction:chat", "fiction", db
    host._concept_store = ConceptStore(db)
    host._memory_store = store
    host._rag_retriever = rag
    persona = tmp_path / "persona.txt"
    persona.write_text("You are Mira's companion.", encoding="utf-8")
    asm = PromptAssembler(db, persona_path=persona)
    asm.set_relevant_context_provider(host.build_relevant_context)
    question = CASES[0].question
    uid = db.add_message(host.session_key, "user", question)
    arms = []
    with patch.object(rag, "candidates", return_value=hits):
        for enabled in (False, True):
            host._memory_settings.concept_selection_shadow_enabled = enabled
            messages, telemetry = asm.assemble_with_budget(
                host.session_key, question, context_window=32768, response_budget=512,
                current_user_message_id=uid, preview=not enabled)
            assert bool(telemetry.concept_shadow) == enabled
            arms.append(messages)
    assert arms[0] == arms[1]
    # The ordinary day anchor can itself be a Thursday.
    assert "rescheduled the pottery workshop" not in str(arms)
    assert "to Thursday" not in str(arms)
    assert review(db._get_conn())["recorded_turns"] == 0
    before = first.use_count, second.use_count
    aid = db.add_message(host.session_key, "assistant", "I remember Monday.")
    record_completed(host, telemetry, uid, aid, question)
    assert (first.use_count, second.use_count) == before
    group = review(db._get_conn())["memory_groups"]
    assert group["outcomes"] == {"would_add": 1}
    assert group["changes_by_kind"] == {"plan": 1}
    assert group["live_linked"] == 0 and group["linked_delta"] == 1
    assert group["estimated_token_delta"] > 0
    example, = group["examples"]
    assert example["anchor"] == first.id and example["candidate"] == second.id
    assert "Thursday" not in json.dumps(group)
    assert not review(db._get_conn(), examples=0)["memory_groups"]["examples"]


def test_strong_direct_fallback_and_ordinary_coverage(pair):
    db, store, first, second, rag, query, hits = pair
    other = store.add("An unrelated observation.", "event", query, skip_dedupe=True)
    hits.insert(0, rag._memory_to_hit(other, score=.98))
    result = compare_visible(rag, store, db, query, hits)
    assert result["anchor_checks"] == ["incomplete", "linked"]
    assert result["anchor"] == first.id and result["candidate"] == second.id
    assert result["linked_delta"] == 1 and result["token_delta"] > 0
    hits.append(rag._memory_to_hit(second, score=.75, expansion=True))
    result = compare_visible(rag, store, db, query, hits)
    assert result["live_linked"] == result["live_siblings"] == 1
    assert not result["alternatives"] and "candidate" not in result
    assert not first.use_count and not second.use_count


def test_second_anchor_is_the_limit(pair):
    db, store, _, _, rag, query, hits = pair
    for i in range(2):
        other = store.add(f"Different observation {i}.", "event", query, skip_dedupe=True)
        hits.insert(0, rag._memory_to_hit(other, score=.99))
    result = compare_visible(rag, store, db, query, hits)
    assert result["anchor_checks"] == ["incomplete", "incomplete"]
    assert "candidate" not in result
