from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.conversation.handoff_status import handoff_status
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import PerformHomeActionTool
from app.web.rest.memory_world_routes import register


@pytest.fixture
def table(tmp_path):
    path = tmp_path / "table.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_drinks()
        world.ensure_home_sketchbook()
        world.set_state(location_id=world.get_location("kitchenette").id)
        yield world, path


def action(world, kind, recipe=""):
    return next(row for row in world.available_home_actions()["actions"]
                if row["action"] == kind and row["recipe"] == recipe)


def test_room_activity_controls_require_and_apply_real_actions(table):
    world, _ = table
    app = FastAPI()
    register(app, MagicMock(world_store=world), MagicMock(), MagicMock(), None)
    client = TestClient(app)
    url = "/api/world/home/activities"
    post = "/api/world/home/action"
    book, _ = world.add_item(name="Letterpress notes", kind="book",
                             location_id=world.get_location("desk").id)
    assert not any(row["item_id"] == book.id for row in client.get(url).json()["actions"])
    assert client.patch("/api/world/state", json={"activity": "reading"}).status_code == 409
    world.update_item(book.id, state={"chapters": ["The blue press."], "title": book.name})
    token = next(row["token"] for row in client.get(url).json()["actions"]
                 if row["item_id"] == book.id)
    world.update_item(book.id, name="Letterpress journal")
    assert client.post(post, json={"token": token}).status_code == 409
    token = next(row["token"] for row in client.get(url).json()["actions"]
                 if row["item_id"] == book.id)
    assert client.post(post, json={"token": token}).json()["passage"] == "The blue press."
    assert client.post(post, json={"token": token}).json()["already_applied"]
    assert world.get_item(book.id).state["progress"] == 1
    assert "reading Letterpress notes" in world.render_block()
    station = next(item for item in world.list_items() if "home_drink_station" in item.state)
    initial = station.state["home_drink_station"]["supplies"]["tea"]
    tea = next(row for row in client.get(url).json()["actions"] if row["recipe"] == "tea")
    assert client.post(post, json={"token": tea["token"]}).status_code == 200
    assert client.post(post, json={"token": tea["token"]}).json()["already_applied"]
    state = world.get_item(station.id).state
    assert state["home_drink_station"]["supplies"]["tea"] == initial - 1
    state["home_drink_station"]["supplies"]["tea"] = 0
    world.update_item(station.id, state=state)
    assert not any(row["recipe"] == "tea" for row in client.get(url).json()["actions"])


def choices(world, iid):
    return world.get_item(iid).to_dict()["home_drink"]["choices"]


@pytest.mark.parametrize("recipe", ["tea", "coffee", "water", "juice", "hot_chocolate"])
def test_recipient_holds_drinks_and_finishes_without_acting_as_aiko(table, recipe):
    world, path = table
    prep = action(world, "prepare_drink", recipe)
    iid = prep["item_id"]
    session = MagicMock(_world_store=world)
    receipt = json.loads(PerformHomeActionTool(session).run(
        {"token": prep["token"], "for_user": True}))
    assert receipt["for_user"]
    assert not world.take_into_hands(iid)
    assert not any(row["item_id"] == iid for row in world.available_home_actions()["actions"])
    before = world.get_state().to_dict()
    take = choices(world, iid)["take"]
    assert world.respond_to_offer("take", take)["consumed_ml"] == 0
    assert world.respond_to_offer("take", take)["already_applied"]
    sip = choices(world, iid)["sip"]
    with pytest.raises(ValueError):
        world.perform_home_action(sip)
    with pytest.raises(ValueError):
        world.respond_to_offer("finish", sip)
    assert world.respond_to_offer("sip", sip)["remaining_ml"] == 175
    assert "Robin sipped 75 ml" in world.render_block(user_display_name="Robin")
    with closing(WorldStore(path)) as reopened:
        assert reopened.respond_to_offer("sip", sip)["already_applied"]
        end = reopened.respond_to_offer("finish", choices(reopened, iid)["finish"])
        assert end["consumed_ml"] == 175
        assert "Robin finished the last 175 ml" in reopened.render_block(user_display_name="Robin")
        assert not choices(reopened, iid)
        assert reopened.get_state().to_dict() == before
        assert action(reopened, "wash_vessel")["item_id"] == iid
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        name = recipe.replace("_", " ")
        status = handoff_status(f"Did I drink any of the {name}? How much is left?", db)
        assert "250 ml" in status.reply and " 0 ml left" in status.reply
        assert not handoff_status(f"Did I drink the {name}? Please make more.", db).reply


def test_old_cup_take_stale_action_and_two_windows(table):
    world, path = table
    prep = action(world, "prepare_drink", "tea")
    world.perform_home_action(prep["token"])
    iid = prep["item_id"]
    user_take = choices(world, iid)["take"]
    aiko_sip = action(world, "sip_drink")["token"]
    world.respond_to_offer("take", user_take)
    with pytest.raises(ValueError):
        world.perform_home_action(aiko_sip)
    sip = choices(world, iid)["sip"]

    def click(_):
        with closing(WorldStore(path)) as other:
            return other.respond_to_offer("sip", sip)

    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(click, range(2)))
    assert sum(bool(row.get("already_applied")) for row in replies) == 1
    with closing(WorldStore(path)) as reopened:
        reopened.respond_to_offer("return", choices(reopened, iid)["return"])
        assert action(reopened, "sip_drink")["home_drink"]["remaining_ml"] == 175
        assert all(r["action"] != "offer_drink"
                   for r in reopened.available_home_actions()["actions"])


@pytest.mark.parametrize("verb", ["keep", "decline"])
def test_gift_is_a_saved_copy_with_explicit_uptake(table, verb):
    world, path = table
    drawing = {"title": "Willow", "strokes": [{"points": [[4, 9], [32, 11]]}]}
    world.perform_home_action(action(world, "new_sketch")["token"], drawing=drawing, relocate=True)
    offer = action(world, "offer_gift")
    row = world.perform_home_action(offer["token"], autonomous=True)["gift"]
    assert row["status"] == "offered"
    assert "hasn't responded" in world.render_block()
    world.perform_home_action(action(world, "revise_sketch")["token"],
                              drawing={**drawing, "title": "Riverbank"})
    assert world.gift_drawing(row["id"])["title"] == "Willow"
    session = MagicMock(world_store=world)
    app = FastAPI()
    register(app, session, MagicMock(), MagicMock(), None)
    with TestClient(app) as client:
        url = "/api/world/receive"
        data = {"verb": verb, "token": row["id"]}
        assert client.post(url, json=data).status_code == 200
        assert client.post(url, json=data).status_code == 200
        session._notify_world.assert_called_once()
        opposite = "decline" if verb == "keep" else "keep"
        assert client.post(url, json=dict(data, verb=opposite)).status_code == 409
        assert client.post(url, json=dict(data, verb="sip")).status_code == 409
        assert "Willow" in client.get(f"/api/world/gifts/{row['id']}/drawing.svg").text
    with closing(WorldStore(path)) as reopened:
        assert bool(reopened.snapshot()["shared_gifts"]) == (verb == "keep")
        expected = "took" if verb == "keep" else "declined"
        assert f"Robin {expected} the copy" in reopened.render_block(user_display_name="Robin")
