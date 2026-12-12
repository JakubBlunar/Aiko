"""L94 self-patterns share one generalization review and its dependency ledger."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from app.core.concepts.proposers.base import ExistingConcept, ProposerContext, TensionBase
from app.core.concepts.proposers.generalization_aiko import SPEC
from app.core.concepts.proposers.self_patterns import meta_subtype
from tests.test_concept_synthesis_worker import MemStub
from tests.test_generalization_concepts import _add_active
from tests.test_generalization_reviews import harness


def pattern(ids):
    return {"label": "I like scenes that hint at life beyond the frame.",
            "evidence_concept_ids": ids, "confidence": 0.8,
            "rationale": "The apron and the bike imply someone nearby. Bare clutter would not."}


@pytest.mark.parametrize("verdict,accepted", [
    ({"relation": "same", "supports": ["1", "2"]}, True),
    ({"index": 2, "relation": "same", "supports": [1, 2]}, False),
    ({"relation": "different", "supports": [1, 2]}, False),
    ({"relation": "same", "supports": [1]}, False),
    ({"relation": "same", "supports": [1, 2, 4]}, False),
    ({"relation": "unclear", "supports": [1, 2]}, False),
])
def test_review_must_support_the_whole_claim(verdict, accepted):
    bases = [TensionBase(i, "aiko", "taste", str(i), source_roots=(str(i),)) for i in [1, 2]]
    replies = iter([[pattern([1, 2])], [verdict]])
    ctx = ProposerContext(call_llm=lambda *_: next(replies))
    assert bool(SPEC.propose(ctx, concepts=bases)) == accepted


def test_mixed_batch_compares_claims_once_without_borrowing_another_verdict():
    bases = [TensionBase(i, "aiko", kind, str(i), source_roots=(str(i),))
             for i, kind in enumerate(("taste", "taste", "value", "value"), 1)]
    replies = iter([[pattern([1, 2]), pattern([3, 4])],
                    [{"index": 2, "relation": "same", "supports": [3, 4]},
                     {"index": 1, "relation": "same", "supports": [3, 4]}]])
    ctx = ProposerContext(call_llm=lambda *_: next(replies))
    only, = SPEC.propose(ctx, concepts=bases)
    assert only.evidence == [("concept", "3"), ("concept", "4")]


def test_pasting_both_examples_is_not_a_method_even_if_each_is_true():
    left = "I keep a spare copy of the map before changing routes"
    right = "I keep a backup of the draft before editing the ending"
    bases = [TensionBase(i, "aiko", "pursuit", label, source_roots=(str(i),))
             for i, label in enumerate([left, right], 1)]
    replies = iter([[{**pattern([1, 2]), "label": left + " and " + right[2:]}]])
    assert not SPEC.propose(ProposerContext(call_llm=lambda *_: next(replies)), concepts=bases)


@pytest.mark.parametrize("unsupported", [None, ["saving time"], []])
def test_method_needs_explicit_review_of_the_inferred_motive(unsupported):
    bases = [TensionBase(i, "aiko", "pursuit", str(i), source_roots=(str(i),)) for i in [1, 2]]
    replies = iter([[{**pattern([1, 2]), "label": "I make backups to save time."}],
                    [{"relation": "same", "supports": [1, 2], "unsupported": unsupported}]])
    ctx = ProposerContext(call_llm=lambda *_: next(replies))
    assert bool(SPEC.propose(ctx, concepts=bases)) == (unsupported == [])


def test_reinforcement_compares_existing_label_even_if_model_supplies_an_easier_one():
    bases = [TensionBase(i, "aiko", "taste", str(i), source_roots=(str(i),)) for i in [1, 2]]
    existing = ExistingConcept(7, "I like evidence of someone just out of sight.")
    prompts = []

    def respond(system, user):
        prompts.append(user)
        if len(prompts) == 1:
            return [{**pattern([1, 2]), "reinforces_id": 7, "label": "I like rooms."}]
        return [{"relation": "different", "supports": []}]

    ctx = ProposerContext(call_llm=respond)
    assert not SPEC.propose(ctx, concepts=bases, existing=[existing])
    assert existing.label in prompts[1] and "I like rooms" not in prompts[1]


@pytest.mark.parametrize("kind,subtype", [
    ("taste", "preference_pattern"), ("value", "value_pattern"), ("pursuit", "pursuit_pattern"),
])
def test_specialization_requires_separate_sources_and_preserves_depth(kind, subtype):
    left = TensionBase(3, "aiko", kind, "First", source_roots=("a",))
    right = TensionBase(4, "aiko", kind, "Second", source_roots=("b",))
    prompts = []

    def respond(system, user):
        prompts.append(system)
        if "Check proposed common ground" in system:
            return [{"index": 1, "relation": "same", "supports": [3, 4], "unsupported": []}]
        return [pattern([3, 4])]

    ctx = ProposerContext(call_llm=respond)
    proposal, = SPEC.propose(ctx, concepts=[left, right])
    assert len(prompts) == 2 and subtype in prompts[0]
    assert proposal.kind == "generalization" and proposal.evidence_model == "meta"
    assert proposal.evidence == [("concept", "3"), ("concept", "4")]
    for changed in [replace(right, source_roots=()), replace(right, source_roots=("a", "b")),
                    replace(right, subject="user")]:
        assert not SPEC.propose(ctx, concepts=[left, changed])
    SPEC.propose(ctx, concepts=[left, right], target_depth=2)
    assert subtype not in prompts[-1]


@pytest.mark.parametrize("shared", [False, True])
def test_worker_tracks_origins_through_storage_and_invalidation(shared):
    ids = []
    calls = []

    def respond(system, user):
        calls.append(system)
        if "Check proposed common ground" in system:
            return {"concepts": [{"index": 1, "relation": "same", "supports": ids}]}
        return {"concepts": [pattern(ids)]}

    h = harness(respond)
    for i, label in enumerate(["I like the abandoned apron.", "I like a bike by the door."]):
        cid = _add_active(h.store, subject="aiko", kind="taste", label=label)
        ids.append(cid)
        if not i or not shared:
            mid = h.db.add_message("a:session", "assistant", label)
        h.db.execute_commit(
            "INSERT INTO memories (id,content,kind,embedding,created_at,source_message_id) "
            "VALUES (?, ?, 'fact', ?, '2026-11-01', ?)", (101+i, label, b"", mid),
        )
        memory = MemStub(101+i, label, "fact", 0.8)
        memory.source_message_id = mid
        h.mem._by_id[101+i] = memory
        h.store.dependencies.add(cid, [[("memory", str(101+i))]])
    with patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", [SPEC]):
        h.worker.run(force=True)
        assert len(calls) == (0 if shared else 2)
        h.worker.run()
        assert len(calls) == (0 if shared else 2)
        parents = h.store.list_by(subject="aiko", kind="generalization")
        if shared:
            assert not parents
            return
        assert "preference_pattern" in calls[0]
        parent, = parents
        assert meta_subtype(h.store, parent) == "preference_pattern"
        assert parent.status == "candidate"
        assert {int(e.src_id) for e in h.store.evidence_of(parent.concept_id)} == set(ids)
        assert h.store.dependencies.assess(parent.concept_id)["viable"]
        h.store.delete(ids[0])
        assert not h.store.dependencies.assess(parent.concept_id)["viable"]
        assert h.store.get(ids[1]).status == "active"
