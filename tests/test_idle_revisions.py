"""An autonomous decision can finish without spending a revision or a second call."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import compose, composer, setup, source_plan


@pytest.fixture
def room(tmp_path):
    path = tmp_path / "draft.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        setup(world)
        yield db, world, Mock(), SimpleNamespace(model="test", seed=71)


def proposal(room, medium, *, new=False):
    _, world, _, _ = room
    old = source_plan(world, medium, "omit")
    _, receipt, _ = compose(*room, fixture=old)
    if medium == "art":
        verb = "new_sketch" if new else "revise_sketch"
        options = world.available_home_actions()["actions"]
        old["home_action_token"] = next(a["token"] for a in options if a["action"] == verb)
        if new:
            old["drawing"]["title"] = "Another title for the same strokes"
    elif not new:
        old["creation"].update(item_id=receipt["item_id"], base_revision=1)
    return old


@pytest.mark.parametrize("medium,new", [
    ("art", False), ("art", True), ("writing", False), ("writing", True), ("leave", False),
])
def test_pause_costs_one_choice_without_save_fallback_or_success(room, medium, new):
    db, world, client, args = room
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now - timedelta(hours=4)):
        response = proposal(room, "art" if medium == "leave" else medium, new=new)
    if medium == "leave":
        response = {"activity": "leave_as_is"}
    if medium == "writing":
        response["creation"]["text"] = response["creation"]["text"].upper().replace(" ", "  ")
    client.supports_open_object_schema = True
    client.chat_json.return_value = json.dumps(response), {}
    worker, _ = composer(db, world, client, args.model, args.seed)
    worker._cooldown_seconds = 600
    worker._llm_activity_ratio = 1
    worker._episode_ratio = worker._in_progress_ratio = 0
    before, journal = world.snapshot(), load_journal(db.kv_get)
    receipts = world.home_action_receipts()
    with patch.object(worker, "_today_intention", return_value=None):
        assert worker.run() == {"fired": 0, "reason": "creative_pause"}
        assert worker.run()["skipped_cooldown"]
        assert client.chat_json.call_count == 1
        assert world.snapshot() == before and world.home_action_receipts() == receipts
        assert load_journal(db.kv_get) == journal
        assert "leave_as_is" in json.dumps(client.chat_json.call_args.kwargs["json_schema"])
        rest = {"activity": "idle", "location_slug": "desk"}
        client.chat_json.return_value = json.dumps(rest), {}
        for minutes in (11, 22):
            with timephrase.scoped_now(lambda minutes=minutes: now + timedelta(minutes=minutes)):
                assert worker.run()["key"] == "nap"
                prompt = client.chat_json.call_args.args[0][-1]["content"]
                assert ("matched saved work" in prompt) == (medium != "leave" and minutes == 11)


@pytest.mark.parametrize("medium,field", [
    ("art", "title"), ("art", "note"), ("writing", "title"), ("writing", "form"),
])
def test_descriptive_changes_are_real_but_leave_content_alone(room, medium, field):
    db, _, _, _ = room
    response = proposal(room, medium)
    data = response["drawing" if medium == "art" else "creation"]
    data[field] = "short_scene" if field == "form" else "Around the bend"
    plan, receipt, _ = compose(*room, fixture=response)
    assert receipt and field in plan.summary
    assert ("kept the strokes" if medium == "art" else "kept the words") in plan.summary
    assert plan.summary in load_journal(db.kv_get)[-1]["summary"]


def test_direct_repeat_does_not_spend_a_revision_or_invalidate_the_token(room):
    _, world, _, _ = room
    response = proposal(room, "art")
    token, art = response["home_action_token"], response["drawing"]
    with pytest.raises(ValueError, match="already saved"):
        world.perform_home_action(token, drawing=art)
    art["strokes"][0]["shade"] = 1
    assert world.perform_home_action(token, drawing=art)["drawing_sha256"]
    assert world.perform_home_action(token, drawing=art)["already_applied"]
    assert len(world.home_action_receipts()) == 2
