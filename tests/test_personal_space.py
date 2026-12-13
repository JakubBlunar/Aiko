"""Personal apartment choices in isolated, seeded homes."""
from contextlib import closing
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import AvailableHomeActionsTool
from app.llm.tools.world import InspectItemTool
from scripts.idle_shop_replay import composer, prepare
from scripts.personal_space_replay import offers, perform, print_edition


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world, timephrase.scoped_now(
        lambda: datetime(2026, 12, 14, 11, tzinfo=timezone.utc)
    ):
        prepare(world)
        yield world, db


def chat(world, name, tool=AvailableHomeActionsTool):
    return json.loads(tool(SimpleNamespace(_world_store=world)).run({"item": name}))


def test_folio_choice_uses_the_printed_revision_across_restarts(home):
    world, db = home
    assert not world.ensure_home_sketchbook()
    assert not offers(world, "frame_print")
    print_edition(world, "Daybreak", hours=9)
    print_edition(world, "Nightfall", revise=True)
    _, snap = composer(db, world, None, "", 3)
    assert "home_frame_print" not in snap.candidates
    frames = [r for r in chat(world, "wall frame")["actions"] if r["action"] == "frame_print"]
    assert {r["parameters"]["piece"]["revision"] for r in frames} == {1, 2}
    first, second = frames
    receipt = world.perform_home_action(first["token"], from_chat_tool=True, relocate=True)
    assert receipt["gallery"]["after"]["title"] == "Daybreak"
    assert world.perform_home_action(first["token"], from_chat_tool=True)["already_applied"]
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(second["token"], autonomous=True)
    change = perform(world, "frame_print")["gallery"]
    assert change["before"]["revision"] == 1 and change["after"]["revision"] == 2
    with closing(WorldStore(world._db_path)) as reopened:
        assert chat(reopened, "wall frame", InspectItemTool)["state"]["gallery"] == change["after"]
        assert perform(reopened, "clear_display")["gallery"]["after"] is None
        assert len(offers(reopened, "frame_print")) == 2


def test_only_signed_editions_and_one_display_per_impression(home):
    world, _ = home
    print_edition(world, "Dunes", sign=False)
    assert not offers(world, "frame_print")
    perform(world, "sign_print")
    world.add_item(name="Frame", kind="decor", location_id=world.get_location("desk").id,
                   state={"home_origin": {"product": "frame"}})
    assert len(offers(world, "frame_print")) == 2
    perform(world, "frame_print", item=world.find_item("Frame"))
    assert not offers(world, "frame_print")
    assert not any(r["item"] == "Frame" for r in offers(world, "store_item"))


def test_memento_stays_on_display_until_taken_down(home):
    world, _ = home
    card = world.add_item(name="Lake card", kind="keepsake",
                          location_id=world.get_location("bookshelf").id)[0]
    world.put_down(card.id, location_id=world.get_location("desk").id)
    perform(world, "display_memento", item=card)
    assert not offers(world, "tidy_desk")
    assert not any(r["item_id"] == card.id for r in offers(world, "place_for_now"))
    perform(world, "clear_display", item=card)
    assert offers(world, "tidy_desk")
