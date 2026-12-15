"""Action witnesses keep operation, occurrence and actor separate from interpretation."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.concepts.choice_observations import observation, observed_choices
from app.core.concepts.generalization_reviews import _ReviewSnapshot
from app.core.infra import timephrase
from app.core.memory.pursuit_evidence import build
from app.core.world.idle_choice_review import execution_digest
from app.core.world.pursuit_activities import pursuit_label
from tests.test_generalization_concepts import _add_active
from tests.test_generalization_reviews import harness


def note(i):
    stamp = f"2026-03-0{i}T12:00:00+00:00"
    choice = dict(key="tea", alternatives=["nap"], run_id=f"run{i}", occurred_at=stamp,
                  choice_event_id=i * 2, completion_event_id=i * 2 + 1)
    effect = dict(effect="pour_tea", item_id=6)
    choice["execution"] = execution_digest(choice, effect)
    meta = dict(source="away_beat", topic="tea", keys=["tea"], activity_choice=choice,
                clauses=[dict(activity="tea", mode="simulated")], world_receipts=[effect])
    episode, origin, _ = build("away_beat", "tea", stamp, meta, None)
    meta.update(memory_origin=origin, pursuit_evidence=episode)
    return SimpleNamespace(id=i, kind="pursuit_note", content="I love gardening.", metadata=meta)


@pytest.mark.parametrize("change", ["effect", "actor", "legacy", "prompt", "target", "time",
                                    "reflection", "clause", "run", "alternative"])
def test_changed_or_unbound_completion(change):
    row = note(1)
    assert observation(row, "making tea").target == 6
    assert observation(row, "tending plants") is None
    meta = row.metadata
    choice = meta["activity_choice"]
    if change == "effect":
        meta["world_receipts"][0]["effect"] = "water_plant"
    elif change == "target":
        meta["world_receipts"][0]["item_id"] = 7
    elif change == "actor":
        meta["memory_origin"]["subject"] = "user"
    elif change == "legacy":
        del choice["execution"]
    elif change == "prompt":
        meta["closed_intention"] = True
    elif change == "reflection":
        meta["pursuit_evidence"]["activity_mode"] = "idea"
    elif change == "clause":
        meta["clauses"][0]["mode"] = "imagined"
    elif change == "run":
        choice["run_id"] = "another"
    elif change == "alternative":
        choice["alternatives"] = ["tea"]
    else:
        choice["occurred_at"] = "2026-03-25"
    assert observation(row, "making tea") is None


def test_only_independent_executions_with_explicit_enjoyment_count():
    from app.core.concepts.chosen_tastes import groups

    notes = [note(i) for i in range(1, 4)]
    for m in notes:
        m.tier, m.confidence = "long_term", .8
        choice = m.metadata["activity_choice"]
        choice["enjoy_activity"] = True
        assert not groups(notes, [])
        choice["execution"] = execution_digest(choice, m.metadata["world_receipts"][0])
    assert groups(notes, []) == {"making tea": notes}
    withdrawn = SimpleNamespace(content="I no longer enjoy making tea.",
                                created_at="2026-03-02T18:00:00+00:00")
    assert not groups(notes, [withdrawn])
    assert not groups([notes[0], notes[0], notes[1]], [])
    notes[2].metadata["activity_choice"].pop("enjoy_activity")
    assert not groups(notes, [])


def test_repeated_telling_and_incomplete_dependencies_do_not_add_occurrences():
    rows = {i: note(i) for i in range(1, 4)}
    groups = [[("memory", str(i), "")] for i in rows]
    assert len(observed_choices(groups, rows, "making tea")) == 3
    assert not observed_choices([*groups[:2], groups[0] + groups[2]], rows, "making tea")
    rows[3] = rows[2]
    assert not observed_choices(groups, rows, "making tea")


def test_review_only_receives_verified_operation_and_rechecks_after_withdrawal():
    h = harness(lambda *_: {"concepts": []})
    cid = _add_active(h.store, subject="aiko", kind="pursuit", label=pursuit_label("making tea"))
    concept = h.store.get(cid)
    concept.rationale = "I love gardening."
    rows = {i: note(i) for i in range(1, 4)}
    groups = [[("memory", str(i), "")] for i in rows]
    assessment = dict(viable=True, support_sets=groups, valid_sets=[0, 1, 2])
    snapshot = _ReviewSnapshot(assessments={cid: assessment})

    def review():
        return h.worker._review_premise(concept, "aiko", 1, snapshot, timephrase.utcnow())

    with patch.object(h.worker, "_memory_store", rows):
        base, before = review()
        assert len(base.source_roots) == 3
        assert "tea" in base.rationale and "gardening" not in base.rationale
        rows.pop(1)
        updated, after = review()
        assert not updated.source_roots and before != after
