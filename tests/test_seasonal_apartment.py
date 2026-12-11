"""Replay the same physical items through authoring, chat, idle time and calendar turnover."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.apartment_objects import idle_home_choices
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import AvailableHomeActionsTool, PerformHomeActionTool
from app.llm.tools.world import InspectItemTool, LookAroundTool

START = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setattr(timephrase, "utcnow", lambda: START)
    db = ChatDatabase(tmp_path / "pilot.db")
    world = WorldStore(tmp_path / "pilot.db")
    world.seed_default()
    world.ensure_home_lifecycle()
    yield world
    world.close()
    db._get_conn().close()


def package(world, **overrides):
    return {"name": "Striped parcel", "request_key": "test-key", "tag": "For Aiko",
            "location_id": world.get_location("bookshelf").id, "contents": [
                {"kind": "card", "name": "Cobalt motet", "text": "The viola plays at dawn."},
                {"kind": "soft_furnishing", "name": "Marigold cushion"}], **overrides}


def options(world, verb, iid=None, **params):
    return [row for row in world.available_home_actions()["actions"] if row["action"] == verb
            and (iid is None or row["item_id"] == iid)
            and all(row.get("parameters", {}).get(k) == v for k, v in params.items())]


def use(world, verb, iid=None, **params):
    token = options(world, verb, iid, **params)[0]["token"]
    tool = PerformHomeActionTool(SimpleNamespace(_world_store=world, _notify_world=lambda _: None))
    return json.loads(tool.run({"token": token, "walk_to_action": True}))


def test_cancel_before_delivery_keeps_package_private_across_restart_and_retry(room):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.web.rest.apartment_routes import register

    app = FastAPI()
    events = []
    register(app, SimpleNamespace(
        world_store=room, note_gift_received=lambda: events.append("gift"),
        _notify_world=events.append,
    ))
    request = package(room, deliver_on="2026-12-05")
    base = "/api/world/apartment"
    with TestClient(app) as client:
        parcel = client.post(base + "/packages", json=request).json()
        url = f"{base}/packages/{parcel['id']}"
        assert client.delete(url).json() == {"cancelled": True}
        row, = client.get(base).json()["packages"]
        assert row["cancelled_at"] and not row["delivered_at"]
        assert client.delete(url).is_success
        assert client.get(base).json()["packages"] == [row]
        assert client.post(base + "/packages", json=request).status_code == 400
        assert client.delete(base + "/packages/99999").status_code == 404
        assert events == []
        later = START + timedelta(days=2)
        reopened = WorldStore(room._db_path)
        try:
            reopened.reconcile_apartment(now=later)
            assert not reopened.apartment_due(later)
            assert reopened.get_item(parcel["id"]) is None
            assert "Cobalt motet" not in str(reopened.snapshot())
            assert reopened.authored_packages() == [row]
        finally:
            reopened.close()

        delivered = client.post(base + "/packages", json=package(room, request_key="new")).json()
        assert delivered["delivered"]
        assert client.delete(f"{base}/packages/{delivered['id']}").status_code == 409
        assert room.get_item(delivered["id"]) is not None


def test_existing_scheduled_parcel_can_be_cancelled_after_schema_upgrade(room):
    from app.core.world.apartment_schema import install_apartment_schema

    parcel = room.prepare_package(package(room, deliver_on="2026-12-05"))
    conn = room._get_conn()
    conn.execute("ALTER TABLE world_packages DROP COLUMN cancelled_at")
    install_apartment_schema(conn)
    assert room.cancel_package(parcel["id"])
    assert room.authored_packages()[0]["cancelled_at"]


def test_private_delivery_open_read_reuse_and_disposal(room):
    request = package(room, deliver_on="2026-12-05", together=True)
    iid = room.prepare_package(request)["id"]
    assert room.prepare_package(request)["already_prepared"]
    with pytest.raises(ValueError):
        room.prepare_package({**request, "tag": "different"})
    assert room.get_item(iid) is None
    assert "Cobalt motet" in str(room.authored_packages())
    later = START + timedelta(days=1)
    assert room.apartment_due(later)
    assert room.reconcile_apartment(now=later)
    assert not room.reconcile_apartment(now=later)
    session = SimpleNamespace(_world_store=room)
    exterior = json.loads(InspectItemTool(session).run({"item": "Striped parcel"}))
    surfaces = [room.render_block(), room.available_home_actions(), room.home_household_snapshot(),
                LookAroundTool(session).run({}), exterior, room.summarize_available()]
    for surface in surfaces:
        assert "Cobalt motet" not in str(surface) and "viola" not in str(surface)
    assert room.find_item("Cobalt motet") is None
    search = AvailableHomeActionsTool(session)
    assert not json.loads(search.run({"item": "Cobalt motet"}))["actions"]
    assert all(r["item_id"] == iid for r in json.loads(
        search.run({"item": "Striped parcel"}))["actions"])
    opening = options(room, "open_box", iid)[0]
    assert not list(idle_home_choices([opening], later))
    with pytest.raises(ValueError, match="together"):
        room.perform_home_action(opening["token"], autonomous=True)
    assert not room.remove_item(iid)
    with pytest.raises(ValueError, match="blocked"):
        room.perform_home_action(opening["token"], admit=lambda: False, relocate=True)
    assert not room.get_item(iid).state["box"]["open"]
    result = use(room, "open_box", iid)
    assert [c["name"] for c in result["contents"]] == ["Cobalt motet", "Marigold cushion"]
    assert "viola" not in str(result)
    assert room.perform_home_action(opening["token"])["already_applied"]
    card, cushion = (c["id"] for c in result["contents"])
    use(room, "take_from_box", iid, child_id=card)
    assert room.get_item(card).state["gift_origin"]["giver"] == "user"
    assert "viola" not in InspectItemTool(session).run({"item": "Cobalt motet"})
    assert use(room, "read_card", card)["text"] == "The viola plays at dawn."
    use(room, "take_from_box", iid, child_id=cushion)
    assert use(room, "rest_with_item", cushion)["item_id"] == cushion
    use(room, "put_in_box", iid, child_id=card)
    use(room, "close_box", iid)
    assert not options(room, "discard_item", iid)
    assert room.get_item(card) is None
    room._reload_mirror()
    assert room.get_item(card) is None
    assert room.get_item(iid).state["box"]["last_seen"][0]["id"] == card
    use(room, "open_box", iid)
    use(room, "take_from_box", iid, child_id=card)
    use(room, "discard_item", iid)
    assert not options(room, "discard_item", card)
    use(room, "restore_item", iid)
    assert room.find_item("Striped parcel").id == iid


def test_concurrent_chat_and_idle_open_one_parcel(room):
    iid = room.prepare_package(package(room))["id"]
    token = options(room, "open_box", iid)[0]["token"]

    def open_it(autonomous):
        try:
            return room.perform_home_action(token, autonomous=autonomous, relocate=True)
        finally:
            room.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(open_it, (False, True)))
    assert sorted(row["already_applied"] for row in results) == [False, True]
    assert results[0]["contents"] == results[1]["contents"]


def test_closed_box_observation_and_carry_survive_real_restart(room):
    source = room.prepare_package(package(room))["id"]
    shelf = room.get_location("bookshelf").id
    tin, _ = room.add_item(name="Copper tin", kind="container", location_id=shelf)
    with pytest.raises(ValueError):
        room.rearrange_boxes(source, tin.id, 123)
    result = use(room, "open_box", source)
    card = result["contents"][0]
    use(room, "close_box", source)
    room.rearrange_boxes(source, tin.id, card["id"])
    room.rearrange_boxes(source, tin.id, card["id"])
    assert room.get_item(source).state["box"]["last_seen"][0] == card
    assert not room.get_item(tin.id).state.get("box")
    assert card not in use(room, "open_box", source)["contents"]
    assert room.consume_item(tin.id)[1] == 0
    assert not room.remove_item(tin.id)
    assert room.update_item(tin.id, kind="food") is None
    assert room.take_into_hands(tin.id).location_id is None
    scene = room.add_scene(name="Studio")
    room.travel_to_scene(scene.id)
    spot = room.get_state().location_id
    room.put_down(tin.id, location_id=spot)
    room.close()
    reopened = WorldStore(room._db_path)
    try:
        assert reopened.get_item(card["id"]) is None
        assert use(reopened, "open_box", tin.id)["contents"] == [card]
        use(reopened, "take_from_box", tin.id, child_id=card["id"])
        assert reopened.get_item(card["id"]).location_id == spot
    finally:
        reopened.close()


def test_season_restarts_and_keeps_personal_gift_and_saved_layout(room):
    assert room.reconcile_apartment(config={"enabled": True})
    tree = room.get_location("window_seat")
    star = room.find_item("christmas_star")
    use(room, "arrange_decoration", star.id, destination_id=tree.id,
        anchor_id=room.find_item("christmas_tree").id)
    iid = room.prepare_package(package(room, under_tree=True))["id"]
    session = SimpleNamespace(_world_store=room)
    assert "under the Christmas tree" in InspectItemTool(session).run({"item": "Striped parcel"})
    assert "under the Christmas tree" in room.render_block()
    keepsake, _ = room.add_item(name="Wooden bird charm", kind="keepsake", location_id=tree.id,
                                state={"home_favorite": True})
    use(room, "display_belonging", keepsake.id)
    assert room.get_item(iid).state["display"]["relation"] == "under"
    room._reload_mirror()
    assert not room.reconcile_apartment()
    assert room.reconcile_apartment(now=START + timedelta(days=50))
    assert room.get_item(star.id) is None
    assert room.get_item(keepsake.id).state["home_favorite"]
    assert "display" not in room.get_item(keepsake.id).state
    assert room.get_item(iid).location_id == tree.id and "display" not in room.get_item(iid).state
    assert room.get_item(iid).state["box"].get("first_seen_at") is None
    assert room.reconcile_apartment(now=START.replace(year=2027))
    assert room.find_item("christmas_star").state["display"]["anchor_id"] == (
        room.find_item("christmas_tree").id)
    assert not room.reconcile_apartment(now=START.replace(year=2027))


def test_moving_a_support_leaves_personal_objects_on_their_surface(room):
    room.reconcile_apartment(config={"enabled": True})
    tree = room.find_item("christmas_tree")
    iid = room.prepare_package(package(room, under_tree=True))["id"]
    surface = tree.location_id
    room.update_item(tree.id, location_id=room.get_location("desk").id)
    assert room.get_item(iid).location_id == surface
    assert "display" not in room.get_item(iid).state
    use(room, "display_belonging", iid)
    assert room.remove_item(tree.id)
    assert "display" not in room.get_item(iid).state


def test_pencils_stay_put_and_marked_text_is_contextual(room):
    room.ensure_home_sketchbook()
    pencil = next(i for i in room.list_items() if i.state.get("home_drawing_tools"))
    book = next(i for i in room.list_items() if i.state.get("home_sketchbook"))
    desk = room.get_location("desk").id
    room.update_item(book.id, location_id=desk)
    room.update_item(pencil.id, location_id=room.get_location("bookshelf").id)
    use(room, "set_out_pencils", pencil.id)
    room.restore_strays_at(desk)
    assert room.get_item(pencil.id).home_location_id == desk == room.get_item(pencil.id).location_id
    assert room.get_item(book.id).state["home_sketchbook"]["pages"] == []
    title = "The Copper Oar"
    story, _ = room.add_item(name=title, kind="book", location_id=desk, state={
        "chapters": ["A rook followed the ferry."], "title": title, "progress": 1,
        "last_read_at": START.isoformat()})
    use(room, "mark_passage", story.id)
    assert "A rook followed" in room.render_block(user_text="Anything you want to share?")
    assert "A rook followed" not in room.render_block(user_text="I got the festival tickets!")
    assert "A rook followed" in room.render_block(user_text="Back to The Copper Oar.")
    room.update_item(story.id, state={**story.state, "chapters": ["A revised line."]})
    assert "Your saved bookmark" not in room.render_block(user_text="Back to The Copper Oar.")


def test_scheduled_parcel_resolves_tree_at_delivery_and_rejects_stale_arrangement(room):
    room.reconcile_apartment(config={"enabled": True})
    tree = room.find_item("christmas_tree")
    deadline = "2027-01-07"
    spot = room.get_location("bookshelf").id
    iid = room.prepare_package(package(room, under_tree=True, deliver_on=deadline))["id"]
    star = room.find_item("christmas_star")
    offered = options(room, "arrange_decoration", star.id)
    use(room, "arrange_decoration", star.id, anchor_id=tree.id)
    with pytest.raises(ValueError, match="stale"):
        room.perform_home_action(offered[0]["token"], relocate=True)
    room.close()
    reopened = WorldStore(room._db_path)
    try:
        assert not reopened.reconcile_apartment(now=START.replace(year=2027, month=1, day=6))
        assert reopened.get_item(tree.id) and reopened.get_item(iid) is None
        assert reopened.reconcile_apartment(now=START.replace(year=2027, month=1, day=7))
        assert reopened.get_item(tree.id) is None
        parcel = reopened.get_item(iid)
        assert parcel.location_id == spot and "display" not in parcel.state
        assert not reopened.reconcile_apartment(now=START.replace(year=2027, month=1, day=7))
    finally:
        reopened.close()


def test_giver_routes_keep_private_contents_out_of_world_events(room):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.web.rest.apartment_routes import register

    events = []
    app = FastAPI()
    register(app, SimpleNamespace(world_store=room, note_gift_received=lambda: None,
                                  _notify_world=events.append))
    with TestClient(app) as client:
        route = "/api/world/apartment"
        request = package(room)
        assert client.post(route + "/packages", json=request).json()["delivered"]
        assert client.post(route + "/packages", json=request).json()["already_prepared"]
        assert len(events) == 1 and "viola" not in str(events) and "Cobalt motet" not in str(events)
        assert "viola" in client.get(route).text
        assert client.put(route + "/season", json={"enabled": True}).json()["enabled"]
        bad_season = {"enabled": True, "end": "13-02"}
        assert client.put(route + "/season", json=bad_season).status_code == 400
        assert client.post(route + "/rearrange", json={}).status_code == 400
        bad = {**request, "request_key": "uncommitted", "contents": [
            {"kind": "card", "name": "First", "text": "valid"}, {"kind": "card", "name": "Second"}]}
        assert client.post(route + "/packages", json=bad).status_code == 400
        assert len(client.get(route).json()["packages"]) == 1
