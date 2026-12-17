"""An existing fictional apartment, including pre-renovation mistakes."""
import json
from types import SimpleNamespace

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolError
from app.llm.tools.world_carry import PutItemTool


@pytest.fixture
def flat(tmp_path):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    world = WorldStore(path)
    try:
        world.seed_default(user_display_name="Mira")
        world.ensure_home_bathroom()
        world.ensure_home_drinks()
        world.ensure_home_sketchbook()
        world.ensure_home_stretch_mat()
        world.ensure_home_lifecycle()
        world.ensure_home_kitchen()
        world.ensure_keepsake_box()
        yield world
    finally:
        world.close()
        db._get_conn().close()


def test_only_held_objects_can_be_put_down_and_legacy_kit_is_repaired(flat):
    bed = flat.get_location("bed").id
    flat.set_state(location_id=bed)
    kit = flat.find_item("bathroom fixtures")
    assert kit.home_location_id != bed
    conn = flat._get_conn()
    with conn:
        conn.execute("UPDATE world_items SET location_id=? WHERE id=?", (bed, kit.id))
    assert flat.ensure_home_bathroom()
    assert not flat.ensure_home_bathroom()
    assert flat.get_item(kit.id).state == kit.state
    assert flat.get_item(kit.id).location_id == kit.home_location_id
    tool = PutItemTool(SimpleNamespace(_world_store=flat))
    with pytest.raises(ToolError):
        tool.run({"item": "hairbrush"})
    assert not flat.put_down(kit.id)
    assert not flat.update_item(kit.id, location_id=bed)
    book = flat.find_item("scifi_paperback")
    with pytest.raises(ToolError):
        tool.run({"item": book.slug})
    flat.take_into_hands(book.id)
    assert json.loads(tool.run({"item": book.slug}))["ok"]
    assert flat.get_item(book.id).location_id == bed


def test_harvest_stacks_keep_individual_locations(flat):
    for slug in ("kitchenette", "bed"):
        flat.add_item(name="test herb", kind="food", consumable=True,
                      state={"from_plant": "herb"}, location_id=flat.get_location(slug).id)
    flat.consolidate_consumables()
    assert len([i for i in flat.list_items() if i.name == "test herb"]) == 2


def choices(flat, verb, item=None, **params):
    rows = flat.available_home_actions(include_placements=True)["actions"]
    return [row for row in rows if row["action"] == verb and (not item or row["item_id"] == item.id)
            and all(row.get("parameters", {}).get(k) == v for k, v in params.items())]


def act(flat, verb, item=None, **params):
    rows = choices(flat, verb, item, **params)
    assert rows, (verb, item, params)
    return flat.perform_home_action(rows[0]["token"], relocate=True, from_chat_tool=True)


def test_reading_corner_keeps_custom_labels_and_existing_seat_elsewhere(flat):
    corner = flat.get_location("beanbag")
    with flat._get_conn() as conn:
        conn.execute("UPDATE world_locations SET name='Book fort', description='A blue rug' "
                     "WHERE id=?", (corner.id,))
    desk = flat.get_location("desk").id
    chair, _ = flat.add_item(name="My armchair", kind="furniture", location_id=desk)
    assert flat.ensure_furnished_home()
    assert flat.get_location("beanbag").name == "Book fort"
    assert flat.get_location("beanbag").description == "A blue rug"
    assert flat.find_location("reading corner").id == corner.id
    assert [i.id for i in flat.list_items() if "armchair" in i.name] == [chair.id]
    assert choices(flat, "sit_down", chair)


def test_compact_details_are_local_or_requested_and_never_a_visit(flat):
    from app.core.world.home_awareness import compact_layout

    flat.ensure_furnished_home(renovation=True)
    flat.set_state(location_id=flat.get_location("desk").id)
    assert "drawing board" in compact_layout(flat, "")
    assert "reading light" not in compact_layout(flat, "I was reading a book.")
    assert "reading light" in compact_layout(flat, "How about your reading corner?")
    assert "windowsill" in compact_layout(flat, "What's above the sink?")
    assert "windowsill" not in compact_layout(flat, "A sinking feeling.")
    assert choices(flat, "explore_room", area="beanbag")
    flat.travel_to_scene(flat.add_scene(name="Bus stop").id)
    assert not compact_layout(flat, "kitchen")


def test_changes_only_report_a_visit_after_the_matching_action(flat):
    from app.core.world.home_awareness import overview

    question = "Which rooms have you explored in your rebuilt appartment?"
    flat.ensure_furnished_home(renovation=True)
    assert "No personal discoveries" in overview(flat.list_items(), question)
    act(flat, "explore_room", area="beanbag")
    text = overview(flat.list_items(), question)
    seen, pending = text.split("Changed but not yet explored")
    assert "Reading corner" in seen and "Bedroom" in pending
    assert "Bedroom" not in seen and "Reading corner" not in pending
    assert not overview(flat.list_items(), "The new album is lovely!")
    assert not overview(flat.list_items(), "I'm home from my new job.")
    assert not overview(flat.list_items(), "My apartment got a new window.")
    assert not overview(flat.list_items(), "I have a new flat tire.")
    flat.seed_default(force=True)
    flat.reset_home_life()
    assert "No remodel" in overview(flat.list_items(), question)


def test_rooms_additive_with_independent_discovery(flat):
    chair, _ = flat.add_item(name="Floral armchair", kind="furniture", given_by="user",
                             location_id=flat.get_location("beanbag").id)
    assert flat.ensure_furnished_home(renovation=True)
    assert not flat.ensure_furnished_home(renovation=True)
    assert flat.get_item(chair.id) == chair
    assert flat.find_item("reading_beanbag")
    assert len([i for i in flat.list_items() if "armchair" in i.name]) == 1
    assert choices(flat, "explore_room", area="bed")
    result = act(flat, "explore_room", area="beanbag")
    assert "side table" in result["discovery"]
    assert not choices(flat, "explore_room", area="beanbag")
    assert choices(flat, "explore_room", area="bed")
    drawer = flat.find_item("bedside_drawer")
    assert not flat.take_into_hands(drawer.id)
    assert not flat.remove_item(drawer.id)
    assert "bedside" in act(flat, "open_box", drawer)["discovery"]
    assert "discovery" not in act(flat, "close_box", drawer)
    flat.seed_default(force=True)
    flat.reset_home_life()
    assert not choices(flat, "explore_room")
    assert flat.find_item("reading_armchair")


def test_reading_corner_seats_support_real_passages_moves_and_stale_books(flat):
    flat.ensure_furnished_home()
    desk = flat.get_location("desk").id
    book = flat.add_item(name="The Lantern", kind="book", location_id=desk,
                         state={"chapters": ["A fox appeared.", "Two bells rang."]})[0]
    assert not choices(flat, "read_in_seat", flat.find_item("scifi_paperback"))
    bag = flat.find_item("reading_beanbag")
    chair = flat.find_item("reading_armchair")
    first = choices(flat, "read_in_seat", book, seat_id=bag.id)[0]
    assert act(flat, "read_in_seat", book, seat_id=chair.id)["passage"] == "A fox appeared."
    assert flat.get_state().posture == "sitting"
    with pytest.raises(ValueError):
        flat.perform_home_action(first["token"], autonomous=True)
    act(flat, "move_furniture", bag, spot="window_seat")
    assert act(flat, "read_in_seat", book, seat_id=bag.id)["passage"] == "Two bells rang."
    assert flat.get_state().location_id == flat.get_location("window_seat").id
    assert flat.get_item(book.id).location_id == flat.get_state().location_id
    assert flat.get_item(chair.id).location_id == flat.get_location("beanbag").id
    corner = flat.find_location("reading corner")
    assert corner.id == flat.get_location("beanbag").id
    flat.set_state(location_id=corner.id)
    assert "reading armchair" in flat.render_block()
    assert "beanbag" not in flat.render_block()
    assert flat.find_location("the studio").id == desk
    assert flat.find_location("library").id == flat.get_location("bookshelf").id
    act(flat, "make_bed")
    assert not choices(flat, "make_bed")
    act(flat, "turn_down_bed")
    act(flat, "set_atmosphere", flat.find_item("bedside_lamp"), after="dim")
    act(flat, "place_for_now", flat.find_item("plush_blanket"), spot="blanket_rail")


def test_studio_copies_keep_exact_version_and_never_erase_original(flat):
    flat.ensure_furnished_home()
    assert not choices(flat, "pin_draft")
    row = choices(flat, "new_sketch")[0]
    draft = {"title": "Stone bridge", "strokes": [{"points": [[1, 2], [9, 3]]}]}
    flat.perform_home_action(row["token"], drawing=draft, autonomous=True)
    act(flat, "leave_draft")
    rev = choices(flat, "revise_sketch")[0]
    flat.perform_home_action(rev["token"], drawing={**draft, "title": "Bridge in rain"},
                             autonomous=True)
    act(flat, "discard_draft")
    act(flat, "recover_draft")
    board = flat.find_item("studio_board")
    paper = board.state["studio_papers"][0]
    assert paper["revision"] == 1 and paper["title"] == "Stone bridge"
    act(flat, "pin_draft", paper=paper)
    act(flat, "file_draft")
    act(flat, "clear_copy")
    assert not flat.get_item(board.id).state["studio_papers"]
    assert len(flat.get_item(row["item_id"]).state["home_sketchbook"]["pages"][0]["revisions"]) == 2


def test_shelves_respect_shared_box_and_actual_books(flat):
    flat.ensure_furnished_home(renovation=True)
    box = flat.find_item("shared_keepsake_box")
    assert not choices(flat, "place_for_now", box)
    assert not choices(flat, "choose_home", box)
    book = flat.find_item("scifi_paperback")
    assert not choices(flat, "feature_book", book)
    act(flat, "choose_home", book, spot="book_row")
    act(flat, "feature_book", book)
    assert flat.get_item(book.id).state["display"]["face_out"]
    assert "own nook" in flat.render_block()
    act(flat, "place_for_now", book, spot="showcase")
    assert not choices(flat, "feature_book", book)
    assert flat.get_item(book.id).state["usual_surface"]["surface"] == "book_row"
    assert flat.get_item(box.id) == box


def test_window_has_independent_plant_space_and_no_imagined_weather(flat):
    from app.core.infra import timephrase
    from app.core.world.rooms import weather_context

    flat.ensure_furnished_home()
    herb = flat.find_item("basil", kinds=("plant",))
    act(flat, "place_for_now", herb, spot="herb_rail")
    assert flat.find_item("kitchen_sink").state["home_kitchen"]["pots"] == 1
    act(flat, "place_for_now", herb, spot="windowsill")
    assert flat.find_item("kitchen_sink").state["home_kitchen"]["pots"] == 1
    assert "rain" not in act(flat, "pause_by_window")["summary"]
    at = timephrase.utcnow()
    assert not weather_context(None, at)
    assert not weather_context(lambda: {"condition": "rain", "fetched_at": "2000-01-01"}, at)
    weather = weather_context(lambda: {"condition": "rain", "fetched_at": at.isoformat(),
                                       "location": "Private town"}, at)
    assert "rain" in weather and "Private" not in weather


def test_brush_moves_without_sink_and_care_requires_supplies(flat):
    flat.ensure_furnished_home()
    bath = flat.find_item("home_bathroom_kit")
    brush = flat.find_item("hairbrush")
    assert brush.kind == "accessory"
    assert flat.take_into_hands(brush.id)
    flat.set_state(location_id=flat.get_location("bed").id)
    PutItemTool(SimpleNamespace(_world_store=flat)).run({"item": "hairbrush"})
    assert flat.get_item(bath.id).location_id == flat.get_location("bathroom").id
    assert not choices(flat, "brush_hair")
    act(flat, "place_for_now", brush, spot="vanity_top")
    act(flat, "brush_at_vanity")
    assert not choices(flat, "brush_at_vanity")
    paste = flat.find_item("toothpaste tube")
    cabinet = flat.find_item("bathroom_cabinet")
    act(flat, "open_box", cabinet)
    act(flat, "put_in_box", cabinet, child_id=paste.id)
    assert not choices(flat, "brush_teeth")
    assert not choices(flat, "restock_bathroom")
    act(flat, "take_from_box", cabinet, child_id=paste.id)
    act(flat, "brush_teeth")
    act(flat, "roll_mat")
    assert not choices(flat, "stretch_on_mat")
    act(flat, "unroll_mat")
    assert choices(flat, "stretch_on_mat")


def test_garden_is_a_real_destination_and_drying_takes_time(flat):
    from datetime import timedelta
    from app.core.infra import timephrase

    flat.ensure_furnished_home()
    bench = flat.find_item("garden_seat")
    act(flat, "sit_down", bench)
    assert "outside" in flat.render_block()
    assert not choices(flat, "move_furniture", bench)
    herb = flat.find_item("basil", kinds=("plant",))
    act(flat, "label_plant", herb)
    assert str(herb.id) in flat.get_item(herb.id).state["garden_marker"]
    leaves = flat.add_item(name="Fresh mint", kind="food", consumable=True,
                           location_id=flat.get_location("garden").id,
                           state={"from_plant": "mint", "species": "mint_leaves"})[0]
    act(flat, "place_for_now", leaves, spot="drying_hooks")
    assert not choices(flat, "collect_dried")
    future = timephrase.utcnow() + timedelta(hours=13)
    with timephrase.scoped_now(lambda: future):
        act(flat, "collect_dried", leaves)
        assert not choices(flat, "place_for_now", leaves, spot="drying_hooks")
        act(flat, "place_for_now", leaves, spot="harvest_basket")
        act(flat, "carry_basket")
        assert flat.get_item(leaves.id).location_id == flat.get_location("kitchenette").id
        assert flat.get_item(leaves.id).state["dried_at"]


def test_hall_separates_outgoing_from_sealed_deliveries(flat):
    flat.ensure_furnished_home(renovation=True)
    hall = flat.get_location("entrance")
    assert hall.locked
    keys = flat.find_item("apartment keys")
    act(flat, "place_for_now", keys, spot="key_bowl")
    assert not choices(flat, "place_for_now", keys, spot="coat_hooks")
    assert not choices(flat, "check_outgoing")
    book = flat.find_item("scifi_paperback")
    act(flat, "place_for_now", book, spot="outgoing")
    assert book.name in act(flat, "check_outgoing")["summary"]
    request = {"request_key": "hall-parcel", "name": "Indigo parcel",
               "location_id": hall.id, "together": True,
               "contents": [{"kind": "card", "name": "Hidden finch", "text": "Blue raft"}]}
    package = flat.prepare_package(request)
    assert package["delivered"]
    parcel = flat.get_item(package["id"])
    assert parcel.location_id == hall.id
    action = choices(flat, "open_box", parcel)[0]
    with pytest.raises(ValueError):
        flat.perform_home_action(action["token"], autonomous=True)
    assert "Hidden finch" not in flat.render_block()
    assert "Blue raft" not in str(flat.available_home_actions())


def test_only_first_person_placement_can_record_an_explicit_purpose(flat):
    import random
    from app.core.infra import timephrase
    from app.core.world import rooms

    flat.ensure_furnished_home()
    pillow = flat.find_item("cat_pillow")
    row = choices(flat, "place_for_now", pillow, spot="window_cushions")[0]
    flat.perform_home_action(row["token"], autonomous=True, placement_purpose="comfort")
    context = rooms.focus(flat.list_items(), flat.list_locations(), "window cushions",
                          timephrase.utcnow(), random.Random(1))
    assert "comfort" in context and "cat pillow" in context
    row = choices(flat, "place_for_now", pillow, spot="pillow_side")[0]
    flat.perform_home_action(row["token"], user_surface=True, placement_purpose="display")
    event = flat.get_item(pillow.id).state["object_history"][-1]
    assert event["actor"] == "user" and "purpose" not in event
    row = choices(flat, "choose_home", pillow, spot="pillow_side")[0]
    flat.perform_home_action(row["token"], autonomous=True)
    assert "purpose" not in flat.get_item(pillow.id).state["object_history"][-1]
