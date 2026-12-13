"""One fictional apartment per test, using real catalogue tokens and journal writes."""
from contextlib import closing
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.idle_shop_replay import composer, prepare


NOW = datetime(2026, 12, 14, 11, tzinfo=timezone.utc)


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "apartment.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world, timephrase.scoped_now(
        lambda: NOW
    ):
        prepare(world)
        yield world, db


def add(world, name, spot="bookshelf", kind="keepsake", **kwargs):
    return world.add_item(name=name, kind=kind, location_id=world.get_location(spot).id,
                          **kwargs)[0]


def rows(world, action, at=NOW):
    return [row for row in world.available_home_actions(now=at)["actions"]
            if row["action"] == action]


def test_empty_and_immovable_are_quiet_and_mixed_records_only_moved_items(home):
    world, db = home
    assert not rows(world, "tidy_desk")
    desk = world.get_location("desk").id
    cloud = add(world, "Cloud", kind="decor")
    world.put_down(cloud.id, location_id=desk)
    worker, snap = composer(db, world, None, "", 7)
    assert "tidy_desk" not in snap.candidates
    for name in ("Amber", "Shell"):
        pin = add(world, name)
        world.put_down(pin.id, location_id=desk)
    worker.force_activity("tidy_desk")
    result = worker.run()
    receipt = result["item_effect"]
    assert len(receipt["moves"]) == 2
    assert world.get_item(cloud.id).location_id == desk
    summary = load_journal(db.kv_get)[0]["summary"]
    assert "Amber" in summary and "Shell" in summary and "Cloud" not in summary
    assert world.perform_home_action(receipt["token"], autonomous=True)["already_applied"]
    assert not rows(world, "tidy_desk")


def test_full_destination_cancels_the_tidy(home):
    world, _ = home
    pin = add(world, "Amber")
    world.put_down(pin.id, location_id=world.get_location("desk").id)
    choice, = rows(world, "tidy_desk")
    for n in range(5):
        add(world, f"Shell {n}")
    assert not rows(world, "tidy_desk")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(choice["token"], autonomous=True)


@pytest.mark.parametrize("race", ["moved", "already_done"])
def test_worker_cannot_claim_a_stale_or_repeated_tidy(home, race):
    world, db = home
    pin = add(world, "Amber")
    world.put_down(pin.id, location_id=world.get_location("desk").id)
    worker, snap = composer(db, world, None, "", 7)
    plan = snap.candidates["tidy_desk"]
    if race == "moved":
        world.put_down(pin.id, location_id=world.get_location("window_seat").id)
    else:
        world.perform_home_action(plan.home_action_token, autonomous=True)
    with patch.object(worker, "_choose_plan", return_value=plan):
        result = worker.run()
    assert result["fired"] == 0 and not result.get("closed_intention")
    assert not load_journal(db.kv_get)
