from dataclasses import asdict

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "fiction.db"
    db = ChatDatabase(path)
    world = WorldStore(path)
    try:
        world.seed_default()
        world.ensure_home_drinks()
        yield world
    finally:
        world.close()
        db._get_conn().close()


def test_kitchen_upgrade_preserves_belongings_and_is_repeatable(home):
    room = home.get_location("kitchenette")
    previous = {i.id: asdict(i) for i in home.list_items()}
    assert home.ensure_home_kitchen(renovation=True)
    assert not home.ensure_home_kitchen(renovation=True)
    assert home.get_location("kitchenette").id == room.id
    assert home.get_location("kitchenette").name == "the kitchen"
    assert all(asdict(home.get_item(i)) == row for i, row in previous.items())
    sink = home.find_item("kitchen sink")
    assert sink.state["home_kitchen"]["renovation"]
    cupboard = home.find_item("kitchen cupboard")
    for item in (sink, cupboard):
        assert not home.remove_item(item.id)
        assert not home.update_item(item.id, location_id=None)
        assert not home.take_into_hands(item.id)
    home.seed_default(force=True)
    home.reset_home_life()
    assert not home.find_item("kitchen sink").state["home_kitchen"]["renovation"]
    assert len([i for i in home.list_items() if i.state.get("kitchen_fixture")]) == 2


def options(world, verb, item=None, spot=None):
    rows = world.available_home_actions(include_placements=True)["actions"]
    return [r for r in rows if r["action"] == verb and (not item or item.id == r["item_id"])
            and (not spot or r["parameters"].get("spot") == spot)]


def execute(world, row):
    return world.perform_home_action(row["token"], relocate=True, from_chat_tool=True)


def test_separate_capacity_and_surface_history(home):
    from app.core.world.apartment_placement import describe_display

    home.ensure_home_kitchen()
    desk = home.get_location("desk")
    objects = [home.add_item(name=f"Pebble {i}", kind="keepsake", location_id=desk.id)[0]
               for i in range(4)]
    stale = options(home, "choose_home", objects[-1], "windowsill")[0]
    for obj in objects[:3]:
        execute(home, options(home, "place_for_now", obj, "windowsill")[0])
        placed = home.get_item(obj.id)
        assert placed.home_location_id == desk.id
        assert "above the sink" in describe_display(placed, home.get_item)
    assert not options(home, "choose_home", objects[-1], "windowsill")
    with pytest.raises(ValueError, match="stale"):
        execute(home, stale)
    obj = objects[0]
    execute(home, options(home, "choose_home", obj, "windowsill")[0])
    execute(home, options(home, "place_for_now", obj, "table")[0])
    placed = home.get_item(obj.id)
    assert placed.state["usual_surface"]["surface"] == "windowsill"
    assert "table" in describe_display(placed, home.get_item)
    assert options(home, "choose_home", objects[-1], "windowsill")
    execute(home, options(home, "clear_surface", obj)[0])
    assert not describe_display(home.get_item(obj.id), home.get_item)
    assert options(home, "place_for_now", obj, "desk")


def test_pot_exact_plant_with_preserved_care_and_finite_supply(home):
    from app.llm.tools.world import ToolError, _plant

    home.ensure_home_kitchen()
    basil = home.find_item("basil", kinds=("plant",))
    twin, _ = home.add_item(name=basil.name, kind="plant", location_id=basil.location_id,
                            given_by="Mira", state={**basil.state, "days_dry": 2})
    extra, _ = home.add_item(name="rosemary", kind="plant", location_id=basil.location_id,
                             state={"species": "rosemary"})
    with pytest.raises(ToolError, match="Several"):
        _plant(home, basil.name)
    assert _plant(home, f"#{twin.id}").id == twin.id
    row = options(home, "place_for_now", twin, "windowsill")[0]
    execute(home, row)
    assert execute(home, row)["already_applied"]
    placed = home.get_item(twin.id)
    assert placed.state["potted"] and placed.home_location_id == twin.location_id
    assert placed.state["days_dry"] == 2
    assert home.get_item(basil.id) == basil
    assert home.find_item("kitchen sink").state["home_kitchen"]["pots"] == 1
    execute(home, options(home, "choose_home", twin, "windowsill")[0])
    execute(home, options(home, "place_for_now", twin, "garden")[0])
    assert home.get_item(twin.id).location_id == basil.location_id
    execute(home, options(home, "place_for_now", basil, "counter")[0])
    assert not options(home, "place_for_now", extra)
    assert options(home, "place_for_now", twin, "windowsill")
    assert not options(home, "place_for_now", home.find_item("tomato", kinds=("plant",)))


def test_sink_counter_can_and_cupboard(home):
    home.ensure_home_kitchen()
    spot = home.get_location("kitchenette").id
    assert not options(home, "wipe_counter")
    assert not options(home, "water_pot")
    basil = home.find_item("basil", kinds=("plant",))
    home.update_item(basil.id, state={**basil.state, "last_watered_at": None})
    execute(home, options(home, "place_for_now", basil, "windowsill")[0])
    execute(home, options(home, "fill_watering_can")[0])
    assert home.get_state().location_id == spot
    assert not options(home, "fill_watering_can")
    execute(home, options(home, "water_pot", basil)[0])
    assert home.get_item(basil.id).state["last_watered_by"] == "aiko"
    assert not home.find_item("watering can").state["can_full"]
    execute(home, options(home, "fill_watering_can")[0])
    assert not options(home, "water_pot")
    leaves, _ = home.add_item(name="Leaves", kind="food", consumable=True, location_id=spot,
                              state={"from_plant": "basil", "harvested_at": "batch1"})
    execute(home, options(home, "rinse_harvest", leaves)[0])
    assert not options(home, "rinse_harvest", leaves)
    execute(home, options(home, "wipe_counter")[0])
    assert not options(home, "wipe_counter")
    execute(home, options(home, "prepare_drink")[0])
    assert options(home, "wipe_counter")
    cupboard = home.find_item("kitchen cupboard")
    execute(home, options(home, "open_box", cupboard)[0])
    stone = home.add_item(name="Stone", kind="keepsake", location_id=spot)[0]
    execute(home, next(row for row in options(home, "put_in_box", cupboard)
                       if row["parameters"]["child_id"] == stone.id))
    assert not options(home, "place_for_now", stone)
    assert options(home, "take_from_box", cupboard)


def test_kitchen_breaks_have_no_invented_view_or_repeat_pressure(home):
    from app.core.infra import timephrase
    from app.core.world.apartment_objects import idle_home_choices

    home.ensure_home_kitchen()
    assert "Kitchen layout" not in home.render_block()
    assert "Kitchen layout" in home.render_block(user_text="How's the kitchen?")
    result = execute(home, options(home, "look_out_window")[0])
    assert result["summary"] == "looked out of the kitchen window above the sink"
    assert not list(idle_home_choices(options(home, "look_out_window"), timephrase.utcnow()))
    execute(home, options(home, "sit_at_table")[0])
    assert home.get_state().posture == "sitting"
    assert "kitchen table: clear" in home.render_block()


def test_first_visit_belongs_to_aiko_and_survives_reload(home):
    home.ensure_home_kitchen(renovation=True)
    spot = home.get_location("kitchenette").id
    assert not home.notice_kitchen_on_arrival(spot)
    assert options(home, "explore_kitchen")
    home.set_state(location_id=spot)
    assert "has changed" in home.render_block()
    assert "windowsill" in home.notice_kitchen_on_arrival(spot)
    home._reload_mirror()
    assert not home.notice_kitchen_on_arrival(spot)
    assert not options(home, "explore_kitchen")
    assert "has changed" not in home.render_block()
    assert "discovery" not in execute(home, options(home, "sit_at_table")[0])


def test_existing_kitchen_action_discovers_change_once(home):
    from app.core.world.home_awareness import discoveries

    home.ensure_home_kitchen(renovation=True)
    assert not discoveries(home.list_items(), "kitchen")
    row = options(home, "prepare_drink")[0]
    with pytest.raises(ValueError):
        home.perform_home_action(row["token"], from_chat_tool=True)
    assert options(home, "explore_kitchen")
    first = execute(home, row)
    assert "renovated" in first["discovery"]
    assert execute(home, row)["already_applied"]
    assert not options(home, "explore_kitchen")
    assert "discovery" not in execute(home, options(home, "wipe_counter")[0])
    home._reload_mirror()
    event, = discoveries(home.list_items(), "What did you notice above the sink?")
    assert event.area == "Kitchen" and event.noticed >= event.installed
    assert not discoveries(home.list_items(), "What did you notice about the weather?")
    home.seed_default(force=True)
    home.reset_home_life()
    assert not discoveries(home.list_items(), "kitchen")
    assert not options(home, "explore_kitchen")


def test_surface_panel_records_user_without_moving_aiko_or_claiming_discovery(home):
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.web.rest.apartment_routes import register

    home.ensure_home_kitchen(renovation=True)
    basil = home.find_item("basil", kinds=("plant",))
    before = asdict(home.get_state())
    app = FastAPI()
    updates = []
    register(app, SimpleNamespace(world_store=home, _notify_world=updates.append))
    path = "/api/world/apartment"
    with TestClient(app) as client:
        rows = client.get(path).json()["surface_choices"]
        move = next(r for r in rows if r["item_id"] == basil.id and r["spot"] == "windowsill")
        assert move["needs_pot"]
        for verb in ("choose_home", "explore_kitchen", "prepare_drink"):
            other = options(home, verb)[0]
            assert client.post(path + "/surface", json=other).status_code == 409
        result = client.post(path + "/surface", json=move).json()
        assert result["actor"] == "user"
        assert client.post(path + "/surface", json=move).json()["already_applied"]
        assert updates and asdict(home.get_state()) == before
        with pytest.raises(ValueError):
            execute(home, move)
        placed = home.get_item(basil.id)
        assert placed.state["object_history"][-1]["actor"] == "user"
        assert "usual_surface" not in placed.state
        assert options(home, "explore_kitchen")
        clear = next(r for r in client.get(path).json()["surface_choices"]
                     if r["item_id"] == basil.id and r["spot"] == "clear")
        assert client.post(path + "/surface", json=clear).status_code == 200
        assert "display" not in home.get_item(basil.id).state


def test_tidy_respects_exact_usual_spot_and_free_slots(home):
    home.ensure_home_kitchen()
    desk = home.get_location("desk").id
    other = home.get_location("bookshelf").id
    stones = [home.add_item(name=f"Stone {n}", kind="keepsake", location_id=other)[0]
              for n in range(3)]
    for obj in stones[:2]:
        execute(home, options(home, "choose_home", obj, "table")[0])
        home.update_item(obj.id, location_id=desk)
    execute(home, options(home, "place_for_now", stones[2], "table")[0])
    execute(home, options(home, "tidy_desk")[0])
    placed = home.get_item(stones[0].id)
    assert placed.state["display"] == placed.state["usual_surface"]
    assert home.get_item(stones[1].id).location_id == desk
    assert home.take_into_hands(placed.id)
    assert home.restore_home(placed.id).state["display"]["surface"] == "table"
    assert "display" not in home.restore_home(stones[1].id).state


def test_potted_perennial_harvest_stays_on_surface(home):
    home.ensure_home_kitchen()
    plant = home.find_item("basil", kinds=("plant",))
    home.update_item(plant.id, state={**plant.state, "stage": "mature"})
    execute(home, options(home, "choose_home", plant, "windowsill")[0])
    result = home.harvest_plant(plant.id)
    assert result["plant"]["reset"]
    assert options(home, "rinse_harvest")
    after = home.get_item(plant.id)
    assert after.state["stage"] == "growing"
    assert after.state["display"]["surface"] == "windowsill"


def test_inspection_keeps_exact_plant_reference_through_watering(home):
    import json
    from types import SimpleNamespace
    from app.llm.tools.world import InspectItemTool, ToolError, WaterPlantTool

    home.ensure_home_kitchen()
    basil = home.find_item("basil", kinds=("plant",))
    twin, _ = home.add_item(name=basil.name, kind="plant", given_by="Mira",
                            location_id=basil.location_id, state=dict(basil.state))
    execute(home, options(home, "place_for_now", twin, "windowsill")[0])
    home.set_state(location_id=basil.location_id)
    session = SimpleNamespace(_world_store=home, _notify_world=lambda _: None,
                              update_world_state=home.set_state)
    with pytest.raises(ToolError, match="Several"):
        InspectItemTool(session).run({"item": basil.name})
    info = json.loads(InspectItemTool(session).run({"item": f"#{twin.id}"}))
    call = info["if_you_choose_to_water"]["arguments"]
    assert call == {"plant": f"#{twin.id}", "walk_to": "kitchenette"}
    assert json.loads(WaterPlantTool(session).run(call))["item_id"] == twin.id
    assert home.get_item(twin.id).state["last_watered_by"] == "aiko"
    assert home.get_item(basil.id) == basil
