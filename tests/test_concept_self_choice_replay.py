"""Equal activity counts can support different accounts of Aiko's choices."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import sqlite3
import sys

import pytest

from app.core.concepts.concept_learning_event_store import ConceptLearningEventStore
from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.concepts.self_history import build_self_history
from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.session.memory_facade_mixin import MemoryFacadeMixin
from app.core.world.idle_life_store import IdleLifeStore
from app.llm.tools.builtins import RecallSelfHistoryTool
from scripts.review_self_choices import EpisodeReview, compare_choices, main, review_snapshot


_SKETCH = "home_new_sketch"
_READ = "read_book"
_REST = "nap"


@pytest.fixture
def replay(tmp_path):
    db = ChatDatabase(tmp_path / "self-choice-replay.db")
    try:
        yield db, IdleLifeStore(db)
    finally:
        db._get_conn().close()


def _episode(
    store, run_id, *, picked=_SKETCH, route="model", unprompted=True, episode_id=None,
    eligible=(_SKETCH, _READ, _REST), completed=True, fallback=False,
    options=None, choice_reason="own_interest",
):
    def record(kind, payload):
        assert store.record(kind, "away_activity", payload, run_id=run_id)

    record("candidates", {"eligible": [{"key": key} for key in eligible]})
    if options is not None:
        record("model_options", options)
        record("context_attribution", {"choice_reason": choice_reason})
    if fallback:
        record("planning_fallback", {"reason": "model_failed_or_invalid_plan"})
    record("choice", {"key": picked, "route": route})
    if completed:
        record("step_completed", {"key": picked})
    return EpisodeReview(run_id, episode_id or run_id, unprompted)


@pytest.mark.parametrize(("case", "repeated", "changed"), [
    ("assigned", False, False),
    ("voluntary", True, False),
    ("changed", True, True),
])
def test_equal_sketch_counts_support_different_choice_histories(replay, case, repeated, changed):
    db, store = replay
    earlier = tuple(
        _episode(store, f"early-{i}", picked=_READ, unprompted=case == "changed")
        for i in range(2)
    )
    later = tuple(
        _episode(store, f"late-{i}", unprompted=case != "assigned") for i in range(3)
    )
    report = compare_choices(store, _SKETCH, earlier=earlier, later=later)
    assert len(report["later"]["completed"]) == 3
    assert report["repeated_return"] is repeated
    assert report["changed_choice_pattern"] is changed

    # The current Memory Story can show a standing belief about the activity,
    # but idle receipts alone produce no existing concept learning event.
    concepts = ConceptStore(db)
    concepts.add(Concept(
        user_id="replay", kind="narrative", subject="aiko", status="active",
        label="I have been sketching", confidence=0.9, evidence_count=3,
        first_evidence_at="2026-11-01T12:00:00+00:00",
    ))
    arc = build_self_history(
        concept_store=concepts, learning_store=ConceptLearningEventStore(db),
    )
    assert arc.thin_record
    assert [entry.change for era in arc.eras for entry in era.entries] == ["settled"]


def test_resume_and_cued_fallback_or_unfinished_actions_never_add_returns(replay):
    _, store = replay
    reviews = (
        _episode(store, "start", episode_id="same"),
        _episode(store, "resume", episode_id="same"),
        _episode(store, "cued", unprompted=False),
        _episode(store, "weighted", route="weighted"),
        _episode(store, "fallback", fallback=True),
        _episode(store, "only-option", eligible=(_SKETCH,)),
        _episode(store, "incomplete", completed=False),
    )
    report = compare_choices(store, _SKETCH, earlier=(), later=reviews)
    assert report["later"]["returns"] == ["same"]
    assert not report["repeated_return"]
    with pytest.raises(ValueError, match="one comparison window"):
        compare_choices(store, _SKETCH, earlier=reviews[:1], later=reviews[1:])
    with pytest.raises(ValueError, match="only be reviewed once"):
        compare_choices(store, _SKETCH, earlier=(), later=(reviews[0], reviews[0]))
    with pytest.raises(ValueError, match="chronological and disjoint"):
        compare_choices(store, _SKETCH, earlier=reviews[-1:], later=reviews[:1])


def test_review_groups_starts_and_edits_without_counting_a_print_or_an_assigned_edit(replay):
    _, store = replay
    edit = "home_revise_sketch"
    actions = [_SKETCH, edit, "home_hang_print"]

    def choose(run, picked, *, offered=actions, eligible=(_READ,), cued=False, episode=None):
        options = {
            "choice_inputs": {"version": 1, "optional_inspiration": cued,
                              "daily_intention": False, "ongoing_interest": False},
            "offered": [{"action": key.removeprefix("home_")} for key in offered],
        }
        return _episode(store, run, picked=picked, eligible=eligible, unprompted=None,
                        options=options, episode_id=episode)

    earlier = [choose("book", _READ), choose("print", "home_hang_print")]
    later = [
        choose("start", _SKETCH), choose("edit", edit, offered=[edit]),
        choose("again", edit, episode="edit"), choose("asked", edit, cued=True),
        choose("same family", edit, offered=[_SKETCH, edit], eligible=()),
        choose("unavailable", _READ, offered=[]),
    ]
    report = compare_choices(store, "sketching", earlier=earlier, later=later)
    assert report["changed_choice_pattern"]
    assert report["earlier"]["chose_alternative"] == ["book", "print"]
    assert report["later"]["returns_by_action"] == {_SKETCH: ["start"], edit: ["edit"]}
    assert report["later"]["completed"] == ["asked", "edit", "same family", "start"]
    assert report["later"]["returns"] == ["edit", "start"]
    assert not compare_choices(store, _SKETCH, earlier=earlier, later=later)["repeated_return"]
    later.append(choose("switched", _READ, episode="edit"))
    mixed = compare_choices(store, "sketching", earlier=earlier, later=later)
    assert mixed["later"]["mixed_choices"] == ["edit"]
    assert mixed["later"]["returns_by_action"][edit] == []
    assert not mixed["repeated_return"]


def test_choice_reviews_use_actual_model_options_and_reject_cues(replay):
    _, store = replay
    inputs = {"version": 1, "optional_inspiration": False,
              "daily_intention": False, "ongoing_interest": False}
    options = {"choice_inputs": inputs, "offered": [{"action": "new_sketch"}]}

    def run(name, **overrides):
        return _episode(store, name, **{
            "options": options, "unprompted": None, "eligible": (_READ, _REST), **overrides,
        })

    earlier = [run(f"read-{i}", picked=_READ) for i in range(2)]
    later = [run(f"sketch-{i}") for i in range(2)]
    for field in ("optional_inspiration", "daily_intention", "ongoing_interest"):
        cued = {**options, "choice_inputs": {**inputs, field: True}}
        later.append(run(field, options=cued, unprompted=True))
    later.extend([
        run("old", options=None),
        run("continuing", choice_reason="continue_work"),
        run("no-alternatives", eligible=()),
        run("not-shown", options={**options, "offered": []}, eligible=(_SKETCH, _REST)),
        run("reviewer-veto", unprompted=False),
    ])

    review = compare_choices(store, _SKETCH, earlier=earlier, later=later)
    assert review["earlier"]["chose_alternative"] == ["read-0", "read-1"]
    assert review["later"]["returns"] == ["sketch-0", "sketch-1"]
    assert len(review["later"]["completed"]) == len(later)
    assert review["changed_choice_pattern"]


def test_snapshot_review_reports_retained_choices_and_gaps_without_writing(
    replay, tmp_path, monkeypatch, capsys,
):
    db, store = replay
    stamp = "2026-11-19T10:00:00+00:00"
    monkeypatch.setattr("app.core.world.idle_life_store.real_stamp", lambda: stamp)
    options = {
        "choice_inputs": {"version": 1, "optional_inspiration": False,
                          "daily_intention": False, "ongoing_interest": False},
        "offered": [{"action": "new_sketch"}],
    }

    def run(run_id, start, picked, *, end=None, actor="autonomous"):
        nonlocal stamp
        stamp = start
        store.record("run_started", "away_activity", {}, run_id=run_id, actor=actor)
        _episode(store, run_id, picked=picked, options=options, unprompted=None)
        if end is not None:
            stamp = end
            store.record("run_finished", "away_activity", {}, run_id=run_id, actor=actor)

    for i in range(2):
        early = f"2026-11-19T10:0{i}:00+00:00"
        run(f"early-{i}", early, _READ, end=early)
    for i in range(2):
        late = f"2026-11-20T11:0{i}:00+00:00"
        run(f"late-{i}", late, _SKETCH, end=late)
    run("unfinished", "2026-11-20T11:18:00+00:00", _SKETCH)
    run("boundary", "2026-11-20T11:59:00+00:00", _SKETCH, end="2026-11-20T12:00:00+00:00")
    run("debug", "2026-11-20T11:58:00+00:00", _SKETCH,
        end="2026-11-20T11:58:00+00:00", actor="direct_worker")

    snapshot = tmp_path / "backup.db"
    with closing(sqlite3.connect(snapshot)) as backup:
        db._get_conn().backup(backup)
    original = snapshot.read_bytes()
    earlier = ("2026-11-19T11:00:00+01:00", "2026-11-19T12:00:00+01:00")
    later = ("2026-11-20T11:00:00Z", "2026-11-20T12:00:00Z")
    monkeypatch.setattr(sys, "argv", [
        "review_self_choices", "--snapshot", str(snapshot), "--target", _SKETCH,
        "--earlier", *earlier, "--later", *later,
    ])
    main()
    report = json.loads(capsys.readouterr().out)
    assert report["target"] == _SKETCH
    assert report["changed_choice_pattern"] is True
    assert report["earlier"]["chose_alternative"] == ["early-0", "early-1"]
    assert report["later"]["returns"] == ["late-0", "late-1"]
    assert report["later"]["coverage"] == {
        "included_runs": 2, "incomplete_runs": 1, "boundary_runs": 1, "eligible_episodes": 2,
    }

    empty = review_snapshot(
        snapshot, _SKETCH, earlier=earlier,
        later=("2026-11-21T11:00:00Z", "2026-11-21T12:00:00Z"),
    )
    assert empty["later"]["coverage"]["included_runs"] == 0
    assert empty["repeated_return"] is None
    assert empty["changed_choice_pattern"] is None
    assert snapshot.read_bytes() == original


@pytest.mark.parametrize(("case", "kind"), [
    ("legacy", "completed_activity"),
    ("cued", "completed_activity"),
    ("voluntary", "repeated_choice"),
    ("changed", "changed_choice_pattern"),
    ("counterexample", "repeated_choice"),
])
def test_story_and_tool_share_only_the_supported_choice_finding(replay, monkeypatch, case, kind):
    db, store = replay
    now = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
    moment = now
    monkeypatch.setattr(timephrase, "real_now", lambda: moment)

    def run(run_id, *, days_ago, picked=_SKETCH, cues=False, route="model", finish=True):
        nonlocal moment
        moment = now - timedelta(days=days_ago)
        store.record("run_started", "away_activity", {}, run_id=run_id)
        options = None if case == "legacy" else {
            "choice_inputs": {"version": 1, "optional_inspiration": False,
                              "daily_intention": False, "ongoing_interest": cues},
            "offered": [{"action": "new_sketch"}],
        }
        _episode(store, run_id, picked=picked, options=options, route=route, unprompted=None)
        if finish:
            store.record("run_finished", "away_activity", {}, run_id=run_id)

    for i in range(2):
        run(f"before-{i}", days_ago=10 - i, picked=_READ, cues=case == "voluntary")
        run(f"after-{i}", days_ago=5 - i, cues=case == "cued")
    if case == "counterexample":
        run("later-reading", days_ago=3, picked=_READ)
    run("expired", days_ago=15)
    run("unfinished-trace", days_ago=2, finish=False)
    run("forced", days_ago=1, route="debug_forced")
    moment = now

    host = MemoryFacadeMixin()
    host._user_id = "replay"
    host._concept_store = ConceptStore(db)
    host._concept_learning_store = ConceptLearningEventStore(db)
    host._idle_life_store = store
    tool = RecallSelfHistoryTool(host.self_history, host.understanding_history)
    changes = db._get_conn().total_changes
    story = host.self_history()
    timeline = json.loads(tool.run({}))
    history = story["choice_history"]
    assert story["thin_record"] and timeline["thin_record"]
    assert timeline["choice_history"] == history
    assert history["coverage"]["incomplete_runs"] == 1
    finding = history["finding"]
    assert finding["kind"] == kind
    assert [source["run_id"] for source in finding["later"]] == ["after-0", "after-1"]
    assert "like" not in finding["statement"]
    for source in finding["later"]:
        assert store.event(source["completion_event_id"])["payload"]["key"] == _SKETCH
        choice_id = source["choice_event_id"]
        if kind == "completed_activity":
            assert choice_id is None
        else:
            assert store.event(choice_id)["payload"] == {"route": "model", "key": _SKETCH}
    if case == "changed":
        assert [source["run_id"] for source in finding["earlier"]] == ["before-0", "before-1"]
    else:
        assert "earlier" not in finding
    assert "choice_history" not in json.loads(tool.run({"subject": "user"}))
    assert "choice_history" not in json.loads(tool.run({"query": "writing"}))
    assert db._get_conn().total_changes == changes
