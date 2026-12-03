"""Replay distinct corrections through the normal single-writer lifecycle."""
import json
import os

import numpy as np
import pytest

from app.core.concepts.concept_contradiction import ConceptContradictionDetector
from app.core.concepts.concept_store import ConceptEdge, ConceptStore
from tests.test_concept_contradiction import (
    _Hit, _IN_BAND, _Mem, _MemoryStore, _Ollama, _RateLimiter,
)
from tests.test_concept_lifecycle_worker import _add, _harness, _iso


def _replay(client, model):
    # Fixed in-band vectors isolate adjudication from nearest-neighbour variation.
    first = _Hit(_Mem(41, "Mira owns 2 canoes.", _IN_BAND))
    other = _Hit(_Mem(42, "Mira owns 2 paddles for her canoes.", _IN_BAND))
    fresh = _Hit(_Mem(43, "Mira owns 3 canoes.", _IN_BAND))
    memories = _MemoryStore([first])
    detector = ConceptContradictionDetector(memory_store=memories, ollama=client,
                                            chat_model=model, rate_limiter=_RateLimiter())
    h = _harness(detector=detector)
    concept = _add(h.store, label="Mira owns 5 canoes.", status="active", confidence=0.95,
                   plasticity=0.5, embedding=np.array([1., 0.]), last_lifecycle_at=_iso(1),
                   last_lifecycle_engagement=0., last_reinforced_at=_iso(5), promoted_at=_iso(9))
    try:
        hits = []
        confidence = []
        for rows in ([first], [first], [first, other], [first, fresh]):
            memories._hits = rows
            hits.append(h.worker.run()["contradiction_hits"])
            confidence.append(round(h.store.get(concept.concept_id).confidence, 5))
        return {"hits": hits, "confidence": confidence,
                "ids": sorted(h.store.support.applied_disproof_ids(concept.concept_id)),
                "events": sum(e.event_type == "contradicted" for e in h.events.list())}
    finally:
        h.db._get_conn().close()


class _Verifier(_Ollama):
    def chat_stream(self, messages, **kwargs):
        self.calls += 1
        yield json.dumps({"verdict": "NO" if "paddles" in messages[-1]["content"] else "YES"})


def _check(result):
    assert result["hits"] == [1, 0, 0, 1], result
    first, repeat, other, fresh = result["confidence"]
    assert first == repeat == other and fresh < first
    assert result["events"] == 2 and result["ids"] == [41, 43]


def test_repeated_disproof_does_not_spend_a_vote_or_hide_the_next_correction():
    verifier = _Verifier("")
    _check(_replay(verifier, "fixture"))
    assert verifier.calls == 3


def test_reopened_store_preserves_legacy_edges_and_receipts_after_edge_loss():
    h = _harness()
    try:
        concept = _add(h.store).concept_id
        h.store.support.remember_disproof(concept, 40)
        h.store.add_edge(ConceptEdge(src_type="concept", src_id=str(concept), dst_type="memory",
                                     dst_id="41", relation="contradicts", polarity=-1))
        store = ConceptStore(h.db)
        assert store.support.applied_disproof_ids(concept) == {40, 41}
        assert not store.support.applied_disproof_ids(_add(store).concept_id)
    finally:
        h.db._get_conn().close()


@pytest.mark.skipif(os.environ.get("AIKO_REPLAY_DISPROOF") != "1", reason="local model opt-in")
def test_local_model_disproof_replay():
    import requests

    from scripts.companion_pattern_replay import BASE
    from scripts.live_scenarios import require_local_model
    from scripts.story_perspective_replay import ReplayClient

    model = "baytout3/qwen3.5-uncensored:9b"
    with requests.Session() as session:
        client = ReplayClient(session, model, 71)
        require_local_model(session, BASE, model)
        result = _replay(client, model)
    print(json.dumps(result))
    _check(result)
