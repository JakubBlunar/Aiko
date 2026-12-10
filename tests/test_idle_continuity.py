from datetime import datetime, timedelta, timezone
import json
import random
from types import SimpleNamespace

from app.core.world import idle_continuity as ideas
from app.core.world import in_progress_beat


NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
BOOK = SimpleNamespace(id=1, name="The winter pier")


def hint(rows, items=(BOOK,), options=("writing",)):
    return ideas.inspiration(rows, items, NOW, options)


def test_ideas_need_an_effect_current_source_and_fresh_capability():
    row = dict(at=NOW.isoformat(), activity="reading")
    for effects in ([], [{"item_id": 1, "already_applied": True}]):
        ideas.record(row, "writing", effects, None)
        assert not hint([row])
    ideas.record(row, "writing", [{"item_id": 1}], None)
    assert "considered writing" in hint([row])
    assert not hint([row], items=[])
    assert not hint([row], options=[])
    assert not hint([dict(row, at=(NOW - timedelta(days=8)).isoformat())])
    assert not hint([row, dict(at=NOW.isoformat(), activity="writing")])
    assert hint([row, dict(at=NOW.isoformat(), activity="stretching")])
    drop = dict(at=NOW.isoformat())
    ideas.record(drop, "release", [], None)
    assert not hint([row, drop])
    assert not ideas.selected_direction({"next_interest": "unsupported"}, ["reading"])


def test_curiosity_about_ones_choices_needs_independent_completed_runs():
    rows = []
    for run in ("1", "2", "2", "3"):
        row = dict(key="read_book", activity="reading", at=NOW.isoformat())
        ideas.record(row, "", [], dict(key="read_book", run_id=run,
                                       alternatives=["writing"], completion_event_id=7))
        rows.append(row)
    assert not hint(rows[:3])
    assert "3 separate occasions" in hint(rows)
    assert not hint(rows[:-1] + [dict(rows[-1], interrupted=True)])
    assert not hint(rows + [dict(at=NOW.isoformat(), activity="reading")])


def test_changed_sketch_cannot_inherit_the_intention_to_give_a_copy():
    row = dict(at=NOW.isoformat(), activity="new_sketch")
    ideas.record(row, "offer_gift", [{"item_id": 1, "drawing_sha256": "abc"}], None)
    revisions = [dict(title="A field", strokes=[], sha256="abc")]
    book = SimpleNamespace(id=1, name="Sketches", state={"home_sketchbook": {
        "schema": 1, "pages": [{"id": "p", "revisions": revisions}]}})
    assert "A field" in hint([row], [book], ["offer_gift"])
    assert not hint([dict(row, interrupted=True)], [book], ["offer_gift"])
    revisions.append(dict(title="Storm", strokes=[], sha256="def"))
    assert not hint([row], [book], ["offer_gift"])


def test_idea_survives_delayed_journal_and_legacy_beats():
    beat = in_progress_beat.build(key="read_book", activity="reading", posture="sitting",
                                  summary="read a page", now=NOW, rng=random.Random(1),
                                  effects=[{"item_id": 1}], next_interest="writing")
    saved = {}
    assert in_progress_beat.save(saved.__setitem__, beat)
    assert in_progress_beat.load(saved.get).next_interest == "writing"
    data = json.loads(next(iter(saved.values())))
    del data["next_interest"]
    assert not in_progress_beat.load(lambda _: json.dumps(data)).next_interest
