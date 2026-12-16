"""L94 self-patterns share one generalization review and its dependency ledger."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from app.core.concepts.proposers.base import ExistingConcept, ProposerContext, TensionBase
from app.core.concepts.proposers.generalization_aiko import SPEC
from app.core.concepts.proposers.self_patterns import meta_subtype
from app.core.concepts.concept_synthesis_routing import _match_output
from tests.test_concept_synthesis_worker import MemStub
from tests.test_generalization_concepts import _add_active
from tests.test_generalization_reviews import harness


PROBE = {"rival": "similar subject", "contrast": "a new subject with the same detail"}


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
    replies = iter([[pattern([1, 2])], [{**PROBE, **verdict}]])
    ctx = ProposerContext(call_llm=lambda *_: next(replies))
    assert bool(SPEC.propose(ctx, concepts=bases)) == accepted


def test_mixed_batch_compares_claims_once_without_borrowing_another_verdict():
    bases = [TensionBase(i, "aiko", kind, str(i), source_roots=(str(i),))
             for i, kind in enumerate(("taste", "taste", "value", "value"), 1)]
    replies = iter([[pattern([1, 2]), pattern([3, 4])],
                    [{**PROBE, "index": 2, "relation": "same", "supports": [3, 4]},
                     {**PROBE, "index": 1, "relation": "same", "supports": [3, 4]}]])
    ctx = ProposerContext(call_llm=lambda *_: next(replies))
    only, = SPEC.propose(ctx, concepts=bases)
    assert only.evidence == [("concept", "3"), ("concept", "4")]


def test_pasting_both_examples_is_not_a_method_even_if_each_is_true():
    left = "I keep a spare copy of the map before changing routes"
    right = "I keep a backup of the draft before editing the ending"
    bases = [TensionBase(i, "aiko", "pursuit", label, source_roots=(str(i),))
             for i, label in enumerate([left, right], 1)]
    pasted = left + " and " + right[2:]
    replies = iter([[{**pattern([1, 2]), "label": pasted}],
                    [{**PROBE, "method": pasted, "actions": {"1": left, "2": right},
                      "relation": "same", "supports": [1, 2]}]])
    assert not SPEC.propose(ProposerContext(call_llm=lambda *_: next(replies)), concepts=bases)


def _method_review(**changes):
    bases = [TensionBase(i, "aiko", "pursuit", label, source_roots=(str(i),))
             for i, label in enumerate(["I copy the photo.", "I duplicate the draft."], 1)]
    draft = {**pattern([1, 2]), "label": "I make backups to save time.",
             "rationale": "I need speed.", "compared_to": 9}
    vote = {**PROBE, "relation": "same", "supports": [1, 2], "method": "I make backups.",
            "actions": {"1": "copy the photo", "2": "duplicate the draft"}}
    existing = []
    if "target" in changes:
        existing = [ExistingConcept(7, changes.pop("target"))]
        draft["reinforces_id"] = 7
    vote.update(changes)

    def respond(system, user):
        if "Check proposed common ground" not in system:
            return [draft]
        assert "save time" not in user and "speed" not in user
        return [vote]

    ctx = ProposerContext(call_llm=respond)
    return SPEC.propose(ctx, concepts=bases, existing=existing), draft


def test_method_recovered_without_seeing_the_draft_retains_routing():
    (proposal,), draft = _method_review()
    assert proposal.label == "I make backups."
    assert proposal.rationale == "I copy the photo. / I duplicate the draft."
    assert _match_output(proposal, [draft])["compared_to"] == 9
    assert _method_review(target="I make backups")[0]
    assert not _method_review(target="I make backups to save time.")[0]
    assert _method_review(method="I make backups before moving to the next version.")[0]
    assert _method_review(method="I make an extra copy of the original before editing "
                                  "the working version.")[0]
    assert not _method_review(method="I make an extra copy of the original before editing "
                                      "the working version for every single project.")[0]


def test_cosine_match_cannot_reinforce_a_stronger_claim():
    h = harness(lambda *_: {"concepts": []})
    cid = _add_active(h.store, subject="aiko", kind="generalization",
                      label="I make backups to save time.")
    (proposal,), _ = _method_review()
    with patch.object(h.worker, "_defer_proposal") as defer:
        h.worker._reinforce(h.store.get(cid), proposal, {}, cosine=0.99)
    defer.assert_called_once_with(proposal, "uncertain_match")


@pytest.mark.parametrize("change", [
    {"actions": None}, {"method": None}, {"actions": {"1": "copy the photo"}},
    {"method": "I make backups to save time."},
    {"method": "I protect myself by making backups."},
    {"method": "I make backups because I love speed."},
    {"actions": {"2": "copy the photo", "1": "duplicate the draft"}},
    {"actions": {"1": "save time", "2": "duplicate the draft"}}, {"relation": "different"},
])
def test_method_requires_a_shared_operation_and_literal_source_phrases(change):
    assert not _method_review(**change)[0]


@pytest.mark.parametrize("left,right,visible", [
    ("I sketch flowers because I need a break.", "I sketch buildings.", False),
    ("I sketch flowers, but not to take a break.", "I sketch buildings to take a break.", False),
    ("I sketch flowers because I need a break.", "I sketch buildings because I need a break.",
     True),
])
def test_local_reason_is_kept_with_its_source(left, right, visible):
    bases = [TensionBase(i, "aiko", "pursuit", label, source_roots=(str(i),))
             for i, label in enumerate([left, right], 1)]

    def respond(system, user):
        if "Check proposed common ground" not in system:
            return [pattern([1, 2])]
        assert ("break" in user) == visible
        return [{**PROBE, "method": "I make sketches.", "supports": [1, 2], "relation": "same",
                 "actions": {"1": "sketch flowers", "2": "sketch buildings"}}]

    proposal, = SPEC.propose(ProposerContext(respond), concepts=bases)
    assert proposal.label == "I make sketches."
    assert proposal.rationale == left + " / " + right


@pytest.mark.parametrize("method,keep", [
    ("I photograph trees and bridges.", True),
    ("I photograph bridges and trees.", True),
    ("I photograph trees and paint bridges.", False),
    ("I photograph trees and buildings.", False),
])
def test_same_action_with_two_objects_stays_within_the_observed_scope(method, keep):
    bases = [TensionBase(i, "aiko", "pursuit", label, source_roots=(str(i),))
             for i, label in enumerate(["I photograph trees.", "I photograph bridges."], 1)]
    replies = iter([[pattern([1, 2])], [{**PROBE, "method": method, "relation": "same",
                    "supports": [1, 2], "actions": {"1": "trees", "2": "bridges"}}]])
    assert bool(SPEC.propose(ProposerContext(lambda *_: next(replies)), concepts=bases)) == keep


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
            return [{**PROBE, "index": 1, "relation": "same", "supports": [3, 4],
                     "method": "I make backups.", "actions": {"3": "First", "4": "Second"}}]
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


@pytest.mark.parametrize("shared, kind", [(False, "taste"), (True, "taste"), (False, "pursuit")])
def test_worker_tracks_origins_through_storage_and_invalidation(shared, kind):
    ids = []
    calls = []

    def respond(system, user):
        calls.append(system)
        if "Check proposed common ground" in system:
            return {"concepts": [{**PROBE, "index": 1, "relation": "same", "supports": ids,
                                  "method": "I make backups.",
                                  "preference": "I like hints of life beyond the frame.",
                                  "actions": dict(zip(map(str, ids), labels, strict=True))}]}
        if kind == "pursuit":
            return {"concepts": [{**pattern(ids), "label": "I make backups to save time.",
                                  "rationale": "Speed matters."}]}
        return {"concepts": [pattern(ids)]}

    h = harness(respond)
    labels = (["I copy a photo before editing.", "I duplicate drafts before rewriting."]
              if kind == "pursuit" else ["I like the apron.", "I like a bike by the door."])
    for i, label in enumerate(labels):
        cid = _add_active(h.store, subject="aiko", kind=kind, label=label)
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
        subtype = "preference_pattern" if kind == "taste" else "pursuit_pattern"
        assert subtype in calls[0]
        parent, = parents
        assert meta_subtype(h.store, parent) == subtype
        if kind == "pursuit":
            assert parent.label == "I make backups."
            assert parent.rationale == " / ".join(labels)
        assert parent.status == "candidate"
        assert {int(e.src_id) for e in h.store.evidence_of(parent.concept_id)} == set(ids)
        assert h.store.dependencies.assess(parent.concept_id)["viable"]
        h.store.delete(ids[0])
        assert not h.store.dependencies.assess(parent.concept_id)["viable"]
        assert h.store.get(ids[1]).status == "active"


@pytest.mark.parametrize("change", ["rival", "contrast", "shared", "unknown", "motive", "same"])
def test_mixed_pattern_requires_an_independent_discriminating_comparison(change):
    bases = [TensionBase(1, "aiko", "value", "I keep the original score.", source_roots=("a",)),
             TensionBase(2, "aiko", "pursuit", "I duplicate the image before editing.",
                         source_roots={"shared": ("a",), "unknown": ()}.get(change, ("b",)))]
    label = "I preserve originals" + (" because I fear failure" if change == "motive" else "")
    draft = {**pattern([1, 2]), "label": label, "rationale": "I must fear failure."}
    vote = {**PROBE, "relation": "same", "supports": [1, 2]}
    if change in {"rival", "contrast"}:
        vote[change] = ""
    responses = iter([[draft], [vote]])
    actual = SPEC.propose(ProposerContext(lambda *_: next(responses)), concepts=bases)
    assert bool(actual) == (change == "same")
    if actual:
        assert actual[0].rationale == " / ".join(c.label for c in bases)
        assert _match_output(actual[0], [draft]) == draft


def test_abstracting_a_choice_cannot_assign_the_work_to_the_other_person():
    bases = [TensionBase(i, "aiko", kind, text, source_roots=(str(i),))
             for i, (kind, text) in enumerate((
                 ("value", "I value keeping handwritten notes intact."),
                 ("pursuit", "I always work on a photocopy.")), 1)]
    draft = {**pattern([1, 2]), "label": "I preserve Finn's originals."}
    vote = {**PROBE, "relation": "same", "supports": [1, 2]}
    responses = iter([[draft], [vote]])
    ctx = ProposerContext(lambda *_: next(responses), user_name="Finn")
    assert not SPEC.propose(ctx, concepts=bases)


def test_passing_taste_stays_local_until_there_are_two_durable_premises():
    h = harness(lambda *_: {"concepts": []})
    ids = [_add_active(h.store, subject="aiko", kind="taste", label=label) for label in (
        "I love pauses in a comedy routine.", "I like silence for this concert only.",
    )]
    with patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", [SPEC]):
        assert h.worker.run(force=True)["llm_calls"] == 0
        assert h.store.get(ids[1]).status == "active"
        _add_active(h.store, subject="aiko", kind="value", label="I value room to think.")
        batch = h.worker._select_review_batch("aiko", 1, {}, True)
        assert len(batch[0]) == 2 and ids[0] in {row.id for row in batch[0]}
        assert ids[1] not in {row.id for row in batch[0]}


@pytest.mark.parametrize("unsupported", [[], ["indoor"], "indoor", None])
def test_a_shared_feature_does_not_clear_a_restriction_from_one_scene(unsupported):
    from scripts.self_pattern_replay import CASES

    left, right = CASES["wear"][:2]
    bases = [TensionBase(i, "aiko", "taste", label, source_roots=(str(i),))
             for i, label in enumerate((left, right), 1)]
    label = "I like visible wear from years of use."
    narrow = "I like indoor objects with visible wear from years of use."
    calls = []

    def respond(system, user):
        calls.append((system, user))
        if len(calls) == 1:
            return [{**pattern([1, 2]), "label": narrow}]
        return [{**PROBE, "relation": "same", "supports": [1, 2], "preference": label,
                 "comparison": "visible wear", "unsupported": unsupported}]

    proposals = SPEC.propose(ProposerContext(call_llm=respond), concepts=bases)
    assert len(calls) == 2
    assert "swapping the setting" in calls[0][0]
    assert "least similar" in calls[1][0] and narrow not in calls[1][1]
    if unsupported != []:
        assert not proposals
    else:
        assert proposals[0].label == label
        assert proposals[0].rationale == f"{left} / {right}"
        draft = {**pattern([1, 2]), "label": narrow}
        assert _match_output(proposals[0], [draft]) == draft


@pytest.mark.parametrize("case", ["open", "surface", "direction", "interest"])
def test_declared_tastes_compare_appeal_across_media(case):
    from scripts.preference_learning_replay import SERIES

    labels = SERIES[case]
    ids = list(range(1, len(labels) + 1))
    bases = [TensionBase(i, "aiko", "taste", label, source_roots=(str(i),))
             for i, label in enumerate(labels, 1)]
    calls = []
    claim = ("I like maps for safety or memory." if case == "surface"
             else "I like filling in missing details myself.")

    def respond(system, user):
        calls.append(user)
        if len(calls) == 1:
            return [{**pattern(ids), "label": claim}]
        return [{**PROBE, "relation": "same", "supports": ids, "preference": claim}]

    proposals = SPEC.propose(ProposerContext(call_llm=respond), concepts=bases)
    if case in {"direction", "interest"}:
        assert not calls
    if case != "open":
        assert not proposals
        return
    proposal, = proposals
    assert len(calls) == 2 and "sketches" not in calls[1] and claim not in calls[1]
    assert all(label.split(" because ")[1] in calls[1] for label in labels)
    assert proposal.label == claim
    assert proposal.rationale == " / ".join(labels)
    assert proposal.evidence == [("concept", str(i)) for i in ids]


@pytest.mark.parametrize("unsupported", [[], ["imagined benefit"]])
def test_direct_observations_can_preserve_a_combination_without_the_draft(unsupported):
    observations = ["I enjoy dim self-paced exhibits.", "I like dim self-paced workshops."]
    children = [TensionBase(i, "aiko", "taste", text, source_roots=(str(i),))
                for i, text in enumerate(observations, 1)]
    calls = []

    def respond(system, user):
        calls.append((system, user))
        if len(calls) == 1:
            return [{**pattern([1, 2]), "label": "I cultivate solitude to concentrate."}]
        return [{**PROBE, "relation": "same", "supports": [1, 2],
                 "preference": "I like dim self-paced activities.", "unsupported": unsupported}]

    result = SPEC.propose(ProposerContext(call_llm=respond), concepts=children)
    assert len(calls) == 2 and "solitude" not in calls[1][1]
    assert all(line in calls[1][1] for line in observations)
    expected = [] if unsupported else ["I like dim self-paced activities."]
    assert [p.label for p in result] == expected


@pytest.mark.parametrize("label,accepted", [
    ("I like the contrast.", False),
    ("I like bright light.", False),
    ("I like bright accents against muted ones.", True),
])
def test_common_contrast_cannot_lose_either_quality(label, accepted):
    import json

    observations = ["I enjoy bright yarn with muted wool because I love the contrast.",
                    "I like bright borders around muted paintings because I like the contrast."]
    bases = [TensionBase(i, "aiko", "taste", text, source_roots=(str(i),))
             for i, text in enumerate(observations, 1)]
    calls = []

    def respond(system, user):
        calls.append(user)
        if len(calls) == 1:
            return [pattern([1, 2])]
        return [{**PROBE, "relation": "same", "supports": [1, 2], "preference": label}]

    result = SPEC.propose(ProposerContext(call_llm=respond), concepts=bases)
    assert json.loads(calls[1])["1"]["shared_words"] == ["bright", "muted"]
    assert [p.label for p in result] == ([label] if accepted else [])


def test_partial_support_shows_both_reasons_and_their_full_context():
    import json

    from scripts.pattern_contrast_replay import CASES

    observations, _ = CASES["half"]
    bases = [TensionBase(i, "aiko", "taste", text, source_roots=(str(i),))
             for i, text in enumerate(observations, 1)]
    calls = []

    def respond(system, user):
        calls.append((system, user))
        if len(calls) == 1:
            return [pattern([1, 2])]
        return [{**PROBE, "relation": "same", "supports": [1], "unsupported": [],
                 "preference": "I like a mix of familiarity and surprise."}]

    assert not SPEC.propose(ProposerContext(call_llm=respond), concepts=bases)
    check = json.loads(calls[1][1])["1"]
    assert check["reasons"] == {str(i): s.split(" because ")[1]
                                for i, s in enumerate(observations, 1)}
    assert list(check["observations"].values()) == list(observations)
    assert "claim" not in check


def test_comparison_views_preserve_conditions_and_shared_specifics():
    from app.core.concepts.proposers.self_patterns import _appeal_views
    from scripts.self_pattern_replay import CASES

    def sources(key):
        return dict(enumerate(CASES[key][:2], 1))

    views = _appeal_views(sources("taste"))
    assert views[1] == "the half-packed stall hinting someone just left"
    assert views[2] == "the unfinished dough hinting someone was here"
    assert _appeal_views(sources("specific")) == sources("specific")
    assert _appeal_views(sources("contrast")) == sources("contrast")
    discussion = {1: "you enjoy talking about stories for their suspense",
                  2: "you like games for their suspense"}
    assert _appeal_views(discussion) == discussion
    rows = {1: "I like the dark print for the white spot amid the shadows.",
            2: "I like the quiet room for the lone bell."}
    assert _appeal_views(rows) == rows
    for line in ("I like one painting.", "I like soup for lunch.",
                 "I like posters only for the lettering.", "I like pine when it rains."):
        rows = {**sources("taste"), 1: line}
        assert _appeal_views(rows) == rows


@pytest.mark.parametrize("reply", [
    None, "I like a pause for rest or suspense.", "I like tulips because I fear winter.",
    "I like the variety of colour and the texture of bright paint.",
    "I like Robin's art.", "I like roses.\nI like rain.", "I like [[remember:the flowers]]",
])
def test_bad_independent_read_cannot_fall_back_to_the_proposal(reply):
    draft = pattern([1, 2])
    bases = [TensionBase(i, "aiko", "taste", text, source_roots=(str(i),))
             for i, text in enumerate(("I like tulips for the colour.",
                                       "I like murals for the bright paint."), 1)]
    vote = {**PROBE, "relation": "same", "supports": [1, 2], "preference": reply}
    responses = iter([[draft], [vote]])
    ctx = ProposerContext(lambda *_: next(responses), user_name="Robin")
    assert not SPEC.propose(ctx, concepts=bases)


@pytest.mark.parametrize("restrictions,accepted", [
    ([], True), (["a profession"], False), (None, False),
])
def test_value_review_can_reject_a_qualifier_despite_matching_the_tradeoff(restrictions, accepted):
    from scripts.self_pattern_replay import CASES

    observations = CASES["value_privacy"][:2]
    bases = [TensionBase(i, "aiko", "value", line, source_roots=(str(i),))
             for i, line in enumerate(observations, 1)]
    draft = {**pattern([1, 2]), "label": "I value a say in publication even at a delay."}
    vote = {**PROBE, "relation": "same", "supports": [1, 2], "unsupported": restrictions,
            "value": "I value letting people veto publication even at a delay."}
    calls = []

    def respond(system, user):
        calls.append((system, user))
        return [draft if len(calls) == 1 else vote]

    proposals = SPEC.propose(ProposerContext(call_llm=respond), concepts=bases)
    assert len(calls) == 2 and "For a value" in calls[1][0]
    assert draft["label"] not in calls[1][1]
    assert bool(proposals) == accepted
    if accepted:
        assert proposals[0].rationale == " / ".join(observations)
        assert proposals[0].label == vote["value"]
