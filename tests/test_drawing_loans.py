from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolError
from app.llm.tools.home_actions import DrawingLoanTool
from app.llm.tools.world import LookAroundTool
from app.web.rest import apartment_routes


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_sketchbook()
        yield world, path


def test_participants_handoff_by_id_with_real_apartment_controls(home):
    world, _ = home
    app = FastAPI()
    session = SimpleNamespace(world_store=world, _world_store=world, _notify_world=lambda _: None)
    tool = DrawingLoanTool(session)
    apartment_routes.register(app, session)
    with TestClient(app) as client:
        url = "/api/world/apartment/loans"
        panel = client.get("/api/world/apartment").json()
        assert panel["can_offer_personal_set"]
        kit, = panel["loans"]
        assert kit["actions"] == ["request"]
        request = client.post(url, json={"action": "request", "item_id": kit["id"], "version": 0})
        assert request.json()["holder"] == "aiko"
        pending, = json.loads(LookAroundTool(session).run({}))["pending_drawing_loans"]
        assert pending["id"] == kit["id"] and pending["actions"] == ["accept", "decline"]
        accept = {"action": "accept", "item_id": kit["id"], "version": 1}
        assert client.post(url, json={**accept, "actor": "aiko"}).status_code == 400
        token = next(r["token"] for r in world.available_home_actions()["actions"]
                     if r["action"] == "new_sketch")
        assert json.loads(tool.run(accept))["holder"] == "user"
        assert "pending_drawing_loans" not in json.loads(LookAroundTool(session).run({}))
        assert world.get_item(kit["id"]) is None
        assert world.take_into_hands(kit["id"]) is None
        assert world.update_item(kit["id"], name="wrong") is None
        with pytest.raises(ValueError, match="stale"):
            world.perform_home_action(token, relocate=True,
                                      drawing={"title": "Clouds", "strokes": [
                                          {"points": [[0, 0], [20, 20]]}]})
        offer = {"action": "offer_personal_set"}
        other = client.post(url, json=offer).json()["id"]
        assert not client.get("/api/world/apartment").json()["can_offer_personal_set"]
        assert client.post(url, json=offer).json()["id"] == other != kit["id"]
        assert world.get_item(other) is None
        tool.run({"action": "accept", "item_id": other, "version": 1})
        assert world.get_item(other) and world.get_item(kit["id"]) is None
        assert not world.remove_item(other)
        assert world.update_item(other, kind="food") is None
        assert world.consume_item(other)[1] == 0
        tool.run({"action": "return", "item_id": other, "version": 2})
        assert world.get_item(other) is None
        returned = {"action": "return", "item_id": kit["id"], "version": 2}
        assert client.post(url, json=returned).json()["holder"] == "aiko"
        assert client.post(url, json=returned).json()["already_applied"]
        assert [i.id for i in world.list_items(kind="art_supply")] == [kit["id"]]


def test_rejected_cancelled_and_stale_requests_never_transfer_a_set(home):
    world, _ = home
    iid = world.drawing_loans("user")[0]["id"]
    tool = DrawingLoanTool(SimpleNamespace(_world_store=world, _notify_world=lambda _: None))
    world.act_on_loan("aiko", iid, 0, "offer")
    with pytest.raises(ToolError):
        tool.run({"action": "accept", "item_id": iid, "version": 1})
    assert world.act_on_loan("user", iid, 1, "decline")["holder"] == "aiko"
    world.act_on_loan("user", iid, 2, "request")
    assert world.act_on_loan("user", iid, 3, "cancel")["proposed_by"] is None
    world.act_on_loan("aiko", iid, 4, "offer")
    with pytest.raises(ValueError, match="changed"):
        world.act_on_loan("user", iid, 1, "accept")
    assert world.get_item(iid)


def test_identically_named_sets_and_private_contents(home):
    world, _ = home
    original, = world.drawing_loans("user")
    desk = world.get_location("desk").id
    spare, _ = world.add_item(name=original["name"], slug="spare", kind="art_supply",
                              location_id=desk)
    box, _ = world.add_item(name="Opaque box", kind="container", location_id=desk)
    with world._get_conn() as conn:
        conn.execute("INSERT INTO world_box_contents(item_id,box_id) VALUES (?,?)",
                     (spare.id, box.id))
    assert [r["id"] for r in world.drawing_loans("aiko")] == [original["id"]]
    with world._get_conn() as conn:
        conn.execute("DELETE FROM world_box_contents WHERE item_id=?", (spare.id,))
    world.act_on_loan("user", spare.id, 0, "request")
    world.act_on_loan("aiko", spare.id, 1, "accept")
    assert world.get_item(original["id"]) and world.get_item(spare.id) is None
    assert any(r["action"] == "new_sketch" for r in world.available_home_actions()["actions"])


def test_competing_decisions_and_old_exposure_view_after_restart(home):
    world, path = home
    iid = world.drawing_loans("user")[0]["id"]
    world.act_on_loan("aiko", iid, 0, "offer")

    def accept():
        with closing(WorldStore(path)) as other:
            return other.act_on_loan("user", iid, 1, "accept")["already_applied"]

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(accept) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [False, True]
    with world._get_conn() as conn:
        conn.execute("DROP VIEW world_exposed_items")
        conn.execute("CREATE VIEW world_exposed_items AS SELECT * FROM world_items")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as reopened:
        assert reopened.get_item(iid) is None
        assert reopened.act_on_loan("user", iid, 2, "return")["holder"] == "aiko"
        assert reopened.get_item(iid)
