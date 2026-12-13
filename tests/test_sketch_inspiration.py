from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_actions_mixin import RECEIPTS_KEY
from app.core.world.home_sketches import inspect_sketch, render_sketch_svg
from app.core.world.idle_life_context import IdleLifeContext
from app.core.world.sketch_inspiration import inspiration, rim
from app.core.world.world_store import WorldStore
from app.llm.tools.world import InspectItemTool
from scripts.cup_sketch_replay import composer, prepare


DRAW = {"title": "Horizon", "strokes": [{"points": [[200, 150], [312, 150]]}]}


def plan(db, world, use=True, drawing=DRAW, creation=None):
    option = next(row for row in world.available_home_actions()["actions"]
                  if row["action"] == "new_sketch")
    client = Mock()
    client.chat_json.return_value = (json.dumps({
        "home_action_token": option["token"], "drawing": drawing, "creation": creation,
        "inspired_by": ["cup_rim"] if use else [],
    }), {})
    worker, snap = composer(db, world, client, "test", 71)
    result = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                      context=worker._activity_context(snap))
    return worker, result, client.chat_json.call_args.args[0][-1]["content"]


def read(world, revision=1):
    return json.loads(InspectItemTool(SimpleNamespace(_world_store=world)).run({
        "item": "sketchbook", "page": 1, "revision": revision}))["sketch"]


@pytest.mark.parametrize("case", ["offer", "mention", "sip"])
def test_cannot_infer_a_stroke_from_an_offer_or_from_interest(tmp_path, case):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(db, world, case)
        worker, choice, prompt = plan(db, world, use=case != "sip")
        assert ("cup_rim" in prompt) == (case == "sip")
        assert not choice.sip_source
        worker._apply_world_mutation(choice)
        page = read(world)
        assert "inspiration" not in page
        assert len(page["drawing"]["strokes"]) == 1


@pytest.mark.parametrize("drawing,creation,ok", [
    (None, DRAW, True), (DRAW, DRAW, True), (DRAW, dict(DRAW, title="Other"), False),
    (DRAW, {"form": "poem", "body": "rain"}, False),
    (None, dict(DRAW, strokes=[{"points": [[0, 0], [512, 321]]}]), False),
    (DRAW, dict(DRAW, strokes=[{"points": [[200, 150], [312, 150]], "shade": False}]), False),
])
def test_one_supported_effect_even_if_model_put_art_in_creation(tmp_path, drawing, creation, ok):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(db, world, "sip")
        before = world.home_action_receipts()
        worker, choice, _ = plan(db, world, drawing=drawing, creation=creation)
        assert bool(choice) == ok
        if ok:
            assert not choice.creation
            worker._apply_world_mutation(choice)
            assert len(read(world)["drawing"]["strokes"]) == 2
        assert len(world.home_action_receipts()) == len(before) + int(ok)


def test_reopen_revise_and_withdraw_only_attribution(tmp_path):
    path = tmp_path / "book.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        event = prepare(db, world, "coffee")
        now = timephrase.utcnow()
        assert not inspiration(world, now + timedelta(hours=25))
        assert not IdleLifeContext().offer_rim(world, now)[1]
        assert not IdleLifeContext(sampled=True, token_cap=10).offer_rim(world, now)[1]
        worker, choice, prompt = plan(db, world)
        assert choice.sip_source == event["token"] and "cup_rim" in prompt
        receipt = worker._apply_world_mutation(choice)
        assert receipt["sip_source"] == event["token"]
        assert worker._apply_world_mutation(choice)["already_applied"]
        assert not inspiration(world, now)
    with closing(WorldStore(path)) as world:
        art = read(world)
        assert "sipped" in art["inspiration"]
        strokes = art["drawing"]["strokes"]
        assert len(strokes) == 2 and strokes[0] == rim()
        assert strokes[0]["points"][0] == strokes[0]["points"][-1]
        svg = render_sketch_svg(art["drawing"])
        update = next(row for row in world.available_home_actions()["actions"]
                      if row["action"] == "revise_sketch")
        world.perform_home_action(update["token"], drawing=DRAW, autonomous=True)
        assert "inspiration" not in read(world, 2)
        assert read(world)["inspiration"] == art["inspiration"]
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        events = json.loads(db.kv_get(RECEIPTS_KEY))
        keep = [e for e in events if e["token"] != event["token"]]
        db.kv_set(RECEIPTS_KEY, json.dumps(keep))
        assert not any(e["token"] == event["token"] for e in json.loads(db.kv_get(RECEIPTS_KEY)))
    with closing(WorldStore(path)) as world:
        assert "inspiration" not in read(world)
        assert render_sketch_svg(read(world)["drawing"]) == svg
        assert read(world, 2)["drawing"]["title"] == "Horizon"


def test_invalid_or_stale_plan_leaves_no_page_or_link(tmp_path):
    path = tmp_path / "empty.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(db, world, "sip")
        assert not plan(db, world, drawing={"title": "No strokes"})[1]
        worker, choice, _ = plan(db, world)
        db.kv_set(RECEIPTS_KEY, "[]")
        with pytest.raises(ValueError, match="reference"):
            worker._apply_world_mutation(choice)
        assert not inspect_sketch(world.find_item("sketchbook"))["pages"]
        assert not world.home_action_receipt(choice.home_action_token)
