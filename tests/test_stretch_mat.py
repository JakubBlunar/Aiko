"""An optional piece of equipment for the existing stretch activity."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.idle_continuity import completed
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import AvailableHomeActionsTool, PerformHomeActionTool
from scripts.creative_continuity_replay import composer, execute
from scripts.stretch_mat_replay import prepare


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "mat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(world, True)
        # Other household items expose time-dependent as_of values in snapshots.
        now = timephrase.utcnow()
        with timephrase.scoped_now(lambda: now):
            yield world, db, world.find_item("padded stretching mat")


def choices(world, action="stretch_on_mat"):
    return [row for row in world.available_home_actions()["actions"] if row["action"] == action]


def test_chat_walks_to_mat_and_receipt_survives_reopen_and_retry(home, tmp_path):
    world, _, mat = home
    assert mat.location_id == world.get_location("mirror_corner").id
    assert not world.ensure_home_stretch_mat()
    assert "last_stretched_at" not in mat.state["home_stretch_mat"]
    session = SimpleNamespace(_world_store=world, _notify_world=Mock())
    options = json.loads(AvailableHomeActionsTool(session).run({"item": mat.name}))
    token = next(row["token"] for row in options["actions"] if row["action"] == "stretch_on_mat")
    with pytest.raises(ValueError, match="Move"):
        world.perform_home_action(token)
    tool = PerformHomeActionTool(session)
    receipt = json.loads(tool.run({"token": token, "walk_to_action": True}))
    assert receipt["actor"] == "aiko" and receipt["via"] == "chat"
    assert completed([], world, timephrase.utcnow())[-1][1:] == ("home_stretch_on_mat", "chat")
    with closing(WorldStore(tmp_path / "mat.db")) as again:
        assert not again.ensure_home_stretch_mat()
        assert again.perform_home_action(token)["already_applied"]
        assert again.get_state().activity == "stretching"
        assert again.get_state().location_id == mat.location_id
        saved = again.get_item(mat.id).state["home_stretch_mat"]
        assert saved["last_stretched_at"] == receipt["at"]
        assert len(choices(again)) == 1 and choices(again)[0]["token"] != token


def test_mat_is_floor_equipment_and_reset_restores_one(home):
    world, _, mat = home
    assert world.update_item(mat.id, location_id=None).location_id == mat.home_location_id
    world.remove_item(mat.id)
    assert not world.ensure_home_stretch_mat()
    world.seed_default(force=True)
    world.reset_home_life()
    assert len(choices(world)) == 1


@pytest.mark.parametrize("reason", ["stored", "discarded", "scene", "missing", "moved"])
def test_only_available_mat_can_be_used(home, reason):
    world, _, mat = home
    token = choices(world)[0]["token"]
    if reason in ("stored", "discarded"):
        verb = "store_item" if reason == "stored" else "discard_item"
        action = next(a for a in choices(world, verb) if a["item_id"] == mat.id)
        world.perform_home_action(action["token"], autonomous=True)
    elif reason == "scene":
        world.set_state(scene_id=world.add_scene(name="Studio", description="Elsewhere").id)
    elif reason == "moved":
        world.update_item(mat.id, location_id=world.get_location("window_seat").id)
    else:
        world.remove_item(mat.id)
        assert not world.ensure_home_stretch_mat()
    before = world.snapshot()
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(token, autonomous=True)
    assert world.snapshot() == before
    assert bool(choices(world)) == (reason == "moved")


@pytest.mark.parametrize("use", [True, False])
def test_idle_stretch_can_choose_equipment_or_go_without(home, use):
    world, db, mat = home
    client = Mock()

    def respond(messages, **kwargs):
        prompt = messages[-1]["content"]
        menu = json.loads(prompt.split("Available household actions (data): ")[1].splitlines()[0])
        entry = next(row for row in menu if row["action"] == "stretch_on_mat")
        assert entry["spot"] == "mirror_corner"
        return json.dumps({"activity": entry["choice"] if use else "stretching",
                           "location_slug": "desk", "posture": "standing"}), {}

    client.chat_json.side_effect = respond
    worker, snap = composer(db, world, client, "test", 193)
    assert "stretching" in snap.candidates and "home_stretch_on_mat" not in snap.candidates
    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
    assert plan and plan.activity == "stretching"
    receipt = execute(worker, plan)
    assert bool(receipt) == use
    assert ("mat" in load_journal(db.kv_get)[-1]["summary"]) == use
    assert ("last_stretched_at" in world.get_item(mat.id).state["home_stretch_mat"]) == use
    assert (world.get_state().location_id == mat.location_id) == use
