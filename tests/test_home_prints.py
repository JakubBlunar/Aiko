from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_prints import DRYING_TIME, print_rack_view
from app.core.world.home_sketchbook_mixin import PRINT_SEED_KEY
from app.core.world.world_store import WorldStore
from app.llm.tools.world import InspectItemTool
from scripts.print_drying_replay import replay_print

NOW = datetime(2026, 11, 12, 9, tzinfo=timezone.utc)
DRAWING = {"title": "Willow", "strokes": [{"points": [[4, 9], [32, 11]]}]}


@pytest.fixture
def world(tmp_path):
    path = tmp_path / "home.db"
    with closing(ChatDatabase(path)._get_conn()), closing(WorldStore(path)) as store:
        store.seed_default()
        store.ensure_home_sketchbook()
        store.set_state(location_id=store.get_location("desk").id)
        yield store


def offers(world, action, now=NOW):
    return [row for row in world.available_home_actions(now=now)["actions"]
            if row["action"] == action]


def test_existing_household_gets_empty_rack_without_replacing_sketch(world):
    world.perform_home_action(offers(world, "new_sketch")[0]["token"], drawing=DRAWING)
    book = world.find_item("sketchbook")
    world.remove_item(world.find_item("print drying rack").id)
    conn = world._get_conn()
    conn.execute("DELETE FROM kv_meta WHERE key=?", (PRINT_SEED_KEY,))
    conn.commit()
    assert world.ensure_home_sketchbook() and not world.ensure_home_sketchbook()
    assert print_rack_view(world.find_item("print drying rack"))["stage"] == "empty"
    assert world.get_item(book.id).state == book.state


def test_hang_requires_reachable_current_art_and_signing_remains_independent(world):
    assert not offers(world, "hang_print")
    first = offers(world, "new_sketch")[0]
    world.perform_home_action(first["token"], drawing=DRAWING, now=NOW)
    old = offers(world, "hang_print")[0]
    world.perform_home_action(offers(world, "revise_sketch")[0]["token"],
                              drawing={**DRAWING, "title": "Two willows"}, now=NOW)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(old["token"], now=NOW)
    current = offers(world, "hang_print")[0]
    world.update_item(first["item_id"], location_id=world.get_location("bed").id)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(current["token"], now=NOW)
    world.update_item(first["item_id"], location_id=world.get_location("desk").id)
    hung = world.perform_home_action(offers(world, "hang_print")[0]["token"], now=NOW)
    world.remove_item(first["item_id"])
    assert hung["print"]["title"] == "Two willows" and hung["print"]["revision"] == 2
    ready = NOW + DRYING_TIME
    sign = offers(world, "sign_print", ready)[0]
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(sign["token"], now=ready - timedelta(microseconds=1))
    with timephrase.scoped_now(lambda: ready):
        inspect = InspectItemTool(SimpleNamespace(_world_store=world))
        rack = json.loads(inspect.run({"item": "print drying rack"}))["state"]["home_print_rack"]
        assert rack["stage"] == "dry_unsigned" and rack["latest"] == hung["print"]
    signed = world.perform_home_action(sign["token"], now=ready)
    assert signed["print"]["source_sha256"] == hung["print"]["source_sha256"]
    assert signed["print"]["signed_at"] == ready.isoformat()
    assert world.perform_home_action(sign["token"], now=ready)["already_applied"]
    assert not offers(world, "sign_print", ready)


def test_only_one_unsigned_print_and_completed_work_survives_the_next_print(world):
    for title in ("First willow", "Second willow"):
        world.perform_home_action(offers(world, "new_sketch")[0]["token"],
                                  drawing={**DRAWING, "title": title}, now=NOW)
    first, second = offers(world, "hang_print")
    world.perform_home_action(first["token"], now=NOW)
    ready = NOW + DRYING_TIME
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(second["token"], now=ready)
    world.perform_home_action(offers(world, "sign_print", ready)[0]["token"], now=ready)
    remaining, = offers(world, "hang_print", ready)
    world.perform_home_action(remaining["token"], now=ready)
    rack = world.get_item(first["item_id"])
    archived, latest = rack.state["home_print_rack"]["prints"]
    assert archived["title"] == "First willow" and archived["signed_at"] == ready.isoformat()
    assert latest["title"] == "Second willow" and print_rack_view(rack, ready)["stage"] == "wet"


def test_idle_print_replay(tmp_path):
    embedding = SimpleNamespace(embed=lambda _: np.ones(4, dtype=np.float32))
    assert replay_print(tmp_path, 71, embedding)["controlled_return"] == "signed"
