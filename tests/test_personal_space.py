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


@pytest.mark.parametrize(("name", "value"), [
    ("warm lamp", "off"), ("fairy lights", "off"), ("window", "ajar"),
    ("curtains", "closed"), ("music player", "soft jazz"), ("plush blanket", "spread out"),
])
def test_atmosphere_saves_only_deliberate_changes(home, name, value):
    world, db = home
    _, snap = composer(db, world, None, "", 3)
    assert "home_set_atmosphere" not in snap.candidates
    actions = chat(world, name)["actions"]
    row = next(r for r in actions if r["action"] == "set_atmosphere"
               and r["parameters"]["after"] == value)
    result = world.perform_home_action(row["token"], from_chat_tool=True, relocate=True)
    assert result["atmosphere"]["after"] == value
    assert world.perform_home_action(row["token"], from_chat_tool=True)["already_applied"]
    with closing(WorldStore(world._db_path)) as reopened:
        assert chat(reopened, name, InspectItemTool)["apartment_setting"] == value
        assert not any(r["item_id"] == row["item_id"] and r["parameters"]["after"] == value
                       for r in offers(reopened, "set_atmosphere"))
        assert not reopened.ensure_home_sketchbook()


def test_light_token_expires_on_change_and_decor_cannot_impersonate_a_fixture(home):
    world, _ = home
    choices = [r for r in offers(world, "set_atmosphere") if r["item"] == "warm lamp"]
    world.perform_home_action(choices[0]["token"], autonomous=True)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(choices[1]["token"], autonomous=True)
    world.remove_item(choices[0]["item_id"])
    item = world.add_item(name="Fake lamp", kind="decor",
                          location_id=world.get_location("desk").id)[0]
    assert not any(r["item_id"] == item.id for r in offers(world, "set_atmosphere"))


def test_corner_needs_the_same_items_together_after_restart(home):
    from scripts.personal_space_replay import corner

    world, db = home
    corner(world, "together")
    first = world.find_item("Blue pebble")
    other = world.find_item("Thimble")
    action, = offers(world, "enjoy_corner")
    _, snap = composer(db, world, None, "", 3)
    assert "home_arrange_corner" not in snap.candidates
    with closing(WorldStore(world._db_path)) as reopened:
        current = chat(reopened, first.name, InspectItemTool)
        assert current["corner_with"] == other.name
        reopened.put_down(other.id, location_id=world.get_location("bed").id)
        assert not offers(reopened, "enjoy_corner")
        assert "corner_with" not in chat(reopened, first.name, InspectItemTool)
        with pytest.raises(ValueError, match="stale"):
            reopened.perform_home_action(action["token"], autonomous=True)
        perform(reopened, "release_corner")
        assert "personal_corner" not in reopened.get_item(first.id).state


def test_corner_can_keep_a_pair_on_the_desk_without_changing_their_homes(home):
    world, _ = home
    desk = world.get_location("desk")
    shelf = world.get_location("bookshelf")
    pin = world.add_item(name="Cloud pin", kind="keepsake", location_id=shelf.id)[0]
    world.put_down(pin.id, location_id=desk.id)
    row = next(r for r in offers(world, "arrange_corner")
               if r["parameters"]["other_id"] == pin.id)
    world.perform_home_action(row["token"], autonomous=True)
    assert not offers(world, "tidy_desk")
    assert world.get_item(pin.id).home_location_id == shelf.id
    perform(world, "release_corner")
    assert offers(world, "tidy_desk")


def test_mint_debits_one_real_leaf_once_and_respects_the_shared_drink(home):
    from scripts.personal_space_replay import harvest, tea

    world, _ = home
    cup = tea(world)
    assert not offers(world, "add_mint")
    mint = harvest(world, "mint_leaves", quantity=2)
    row, = offers(world, "add_mint")
    receipt = world.perform_home_action(row["token"], autonomous=True)
    assert receipt["transformation"]["remaining"] == world.get_item(mint.id).quantity == 1
    assert world.perform_home_action(row["token"], autonomous=True)["already_applied"]
    assert not offers(world, "add_mint")
    perform(world, "offer_drink", item=cup)
    assert world.get_item(cup.id).state["home_vessel"]["drink"]["name"] == "mint tea"
    from app.core.world.home_drinks import new_vessel

    world.add_item(name="Second mug", location_id=cup.location_id, kind="vessel",
                   state={"home_vessel": new_vessel("Second mug")})
    other = tea(world)
    stale, = offers(world, "add_mint")
    perform(world, "offer_drink", item=other)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(stale["token"], autonomous=True)
    assert world.get_item(mint.id).quantity == 1


def test_sprig_can_only_be_used_once_and_competing_use_expires(home):
    from scripts.personal_space_replay import harvest

    world, _ = home
    material = harvest(world, "lavender_sprigs")
    pot = world.add_item(name="Pot", kind="decor", location_id=world.get_location("bed").id,
                         state={"home_origin": {"product": "plant_pot"}})[0]
    stale, = offers(world, "press_sprig")
    perform(world, "arrange_sprig")
    assert world.get_item(material.id) is None
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(stale["token"], autonomous=True)
    with closing(WorldStore(world._db_path)) as reopened:
        assert reopened.get_item(pot.id).state["sprig"]["material_id"] == material.id


def test_bookmark_preserves_the_original_without_counting_a_passage(home):
    world, _ = home
    print_edition(world, "Blossom")
    row, = offers(world, "make_bookmark")
    book = world.get_item(row["item_id"])
    perform(world, "make_bookmark")
    state = world.get_item(book.id).state
    assert state["illustrated_bookmark"]["material"] == "Blossom"
    assert state.get("progress") == book.state.get("progress")
    assert offers(world, "frame_print") and not offers(world, "make_bookmark")


def test_only_emptied_open_package_supplies_one_card_and_reusable_box(home):
    world, _ = home
    parcel = world.prepare_package({
        "name": "Sky parcel", "request_key": "sky-1234", "contents": [
            {"name": "Oak bead", "kind": "keepsake"}],
        "location_id": world.get_location("window_seat").id,
    })
    assert not offers(world, "reuse_wrapping")
    perform(world, "open_box")
    assert not offers(world, "reuse_wrapping")
    perform(world, "take_from_box")
    receipt = perform(world, "reuse_wrapping")
    card, = receipt["created_item_ids"]
    assert world.get_item(card).state["source_box_id"] == parcel["id"]
    assert not world.get_item(parcel["id"]).state.get("gift_wrapping")
    assert not offers(world, "reuse_wrapping") and offers(world, "put_in_box")
    assert world.perform_home_action(receipt["token"], autonomous=True)["already_applied"]


def test_history_is_specific_to_the_possession_and_favorites_are_deliberate(home):
    from scripts.personal_space_replay import possession

    world, db = home
    possession(world, "used")
    _, snap = composer(db, world, None, "", 3)
    assert "home_keep_item" not in snap.candidates
    used = world.find_item("Ash cushion")
    other = world.find_item("Ash grey cushion")
    assert not used.state.get("home_favorite")
    assert not other.state.get("object_history")
    world.put_down(used.id, location_id=world.get_location("desk").id)
    receipt = perform(world, "keep_item", item=used)
    world.perform_home_action(receipt["token"], autonomous=True)
    with closing(WorldStore(world._db_path)) as reopened:
        report = chat(reopened, used.name, InspectItemTool)
        history = report["object_history"]
        assert [h["action"] for h in history] == ["rest_with_item", "keep_item"]
        assert history[0]["spot"] == world.get_location("window_seat").name
        assert report["location_slug"] == "desk" and report["given_by"] == "user"
        assert not any(h.get("reason") for h in history)
        assert not chat(reopened, other.name, InspectItemTool).get("object_history")


def test_object_history_is_bounded_and_unattributed_moves_stay_unattributed(home):
    from app.core.world.object_history import LIMIT, context

    world, _ = home
    lamp = world.find_item("warm lamp")
    for _ in range(LIMIT + 2):
        row = next(r for r in offers(world, "set_atmosphere") if r["item_id"] == lamp.id)
        world.perform_home_action(row["token"], relocate=True)
    item = world.get_item(lamp.id)
    assert len(item.state["object_history"]) == LIMIT
    assert context(item, timephrase.utcnow()) == []
    assert item.state["object_history"][-1]["actor"] == "unknown"


def test_comparison_only_uses_later_actions_on_this_object(home):
    from app.core.world.object_history import comparison
    from scripts.personal_space_replay import rethink

    world, _ = home
    rethink(world, "elsewhere")
    item = world.find_item("Sage cushion")
    report = comparison(item, timephrase.utcnow())
    assert world.get_location("window_seat").name in report["decision"]
    assert all(world.get_location("beanbag").name in step for step in report["later_use"])
    assert "reason" not in report and "preference" not in report
    row = next(r for r in offers(world, "choose_home") if r["item_id"] == item.id)
    world.perform_home_action(row["token"], autonomous=True)
    assert comparison(world.get_item(item.id), timephrase.utcnow()) is None


def test_acquisition_is_not_a_use_or_a_preference(home):
    from datetime import timedelta

    from app.core.world.object_history import comparison

    world, _ = home
    now = timephrase.utcnow()
    origin = {"product": "cushion", "acquired_at": (now - timedelta(days=2)).isoformat()}
    item = world.add_item(name="Slate cushion", kind="toy", given_by="aiko",
                          location_id=world.get_location("bed").id,
                          state={"soft_furnishing": True, "home_origin": origin})[0]
    assert comparison(item, now) is None
    perform(world, "rest_with_item", item=item)
    used = world.get_item(item.id)
    assert comparison(used, now)["decision"] == "acquired it"
    assert not used.state.get("home_favorite")


@pytest.mark.parametrize("decision", ["keep", "decline"])
def test_notes_are_immutable_discoveries_and_only_the_recipient_can_respond(home, decision):
    from app.core.conversation.handoff_status import handoff_status
    from scripts.personal_space_replay import writing

    world, db = home
    saved = writing(world)
    print_edition(world, "Marsh")
    gift, = offers(world, "offer_gift")
    action, = offers(world, "leave_note")
    receipt = world.perform_home_action(action["token"], autonomous=True)
    key = receipt["note_id"]
    assert key == saved["text_sha256"]
    assert world.perform_home_action(action["token"], autonomous=True)["already_applied"]
    assert not offers(world, "offer_gift")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(gift["token"], autonomous=True)
    assert world.gift_drawing(key) is None
    assert "haven't taken" in handoff_status("Did I take your note?", db).reply
    assert not handoff_status("Did I take your drawing?", db).reply
    with closing(WorldStore(world._db_path)) as reopened:
        note, = reopened.snapshot()["shared_gifts"]
        assert note["spot"] == reopened.get_location("desk").name
        assert note["text"].startswith("Night ferry")
        assert "your note" in reopened.render_block(user_display_name="Mira")
        assert not reopened.respond_to_offer(decision, key)["already_applied"]
        assert reopened.respond_to_offer(decision, key)["already_applied"]
        assert bool(reopened.snapshot()["shared_gifts"]) == (decision == "keep")
        assert not offers(reopened, "leave_note")
        perform(reopened, "offer_gift")
        answer = handoff_status("Did I take the note?", db).reply
        assert ("took a copy" if decision == "keep" else "turned it down") in answer
        assert "Marsh" in handoff_status("Did I take your drawing?", db).reply


def test_changed_draft_cannot_be_substituted_and_private_text_is_not_offered(home):
    from scripts.personal_space_replay import writing

    world, _ = home
    saved = writing(world)
    action, = offers(world, "leave_note")
    item = world.get_item(saved["item_id"])
    state = item.state
    state["revisions"][0]["text"] = "Changed without a matching revision."
    world.update_item(item.id, state=state)
    assert not offers(world, "leave_note")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(action["token"], autonomous=True)
    assert world.snapshot()["shared_gifts"] == []


def test_collection_has_one_real_inventory_and_survives_reopen(home):
    from app.llm.tools.home_actions import PerformHomeActionTool
    from scripts.personal_space_replay import fill_tin

    world, db = home
    tin = fill_tin(world)
    option, = [r for r in chat(world, tin.name)["actions"] if r["action"] == "name_collection"]
    token = option["token"]
    for value in (None, " ", "a"*49, "[[remember:fiction]]", "two\nlines", 12):
        with pytest.raises(ValueError):
            world.perform_home_action(token, autonomous=True, collection_name=value)
    session = SimpleNamespace(_world_store=world, _notify_world=lambda _: None)
    args = {"token": token, "walk_to_action": True, "collection_name": "Evening lights"}
    result = json.loads(PerformHomeActionTool(session).run(args))
    assert result["actor"] == "aiko" and "Evening lights" in result["summary"]
    assert json.loads(PerformHomeActionTool(session).run(args))["already_applied"]
    with pytest.raises(ValueError, match="different"):
        world.perform_home_action(token, autonomous=True, collection_name="Different")
    assert not offers(world, "name_collection")
    _, snap = composer(db, world, None, "", 3)
    assert not {"home_take_from_box", "home_visit_collection",
                "home_retire_collection", "home_put_in_box"}.intersection(snap.candidates)
    visit, = offers(world, "visit_collection")
    with pytest.raises(ValueError, match="only"):
        world.perform_home_action(visit["token"], autonomous=True, collection_name="Another")
    perform(world, "close_box", item=tin)
    assert not offers(world, "visit_collection")
    assert "Star pin" not in json.dumps(chat(world, tin.name))
    perform(world, "open_box", item=tin)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(visit["token"], autonomous=True)
    with closing(WorldStore(world._db_path)) as reopened:
        assert perform(reopened, "visit_collection")["collection"] == result["collection"]
        perform(reopened, "take_from_box", item=tin)
        before = offers(reopened, "take_from_box")
        assert len(before) == 1
        retired = perform(reopened, "retire_collection")
        assert "collection_name" not in reopened.get_item(tin.id).state["box"]
        assert retired["collection"]["members"] == result["collection"]["members"][1:]
        after, = offers(reopened, "take_from_box")
        assert after["parameters"]["child_id"] == before[0]["parameters"]["child_id"]
        perform(reopened, "take_from_box", item=tin)
        assert not offers(reopened, "name_collection")


def test_collection_limit_rechecked_at_commit_and_released_by_retirement(home):
    from scripts.personal_space_replay import fill_tin

    world, _ = home
    for i in range(4):
        fill_tin(world, f"Box {i}")
    options = offers(world, "name_collection")
    assert len(options) == 4
    for i, row in enumerate(options[:3]):
        world.perform_home_action(row["token"], autonomous=True, collection_name=f"Group {i}")
    assert not offers(world, "name_collection")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(options[3]["token"], autonomous=True, collection_name="Fourth")
    first = world.get_item(options[0]["item_id"])
    for _ in range(2):
        perform(world, "take_from_box", item=first)
    for verb in ("visit_collection", "store_item", "discard_item"):
        assert not any(row["item_id"] == first.id for row in offers(world, verb))
    perform(world, "retire_collection", item=first)
    assert offers(world, "name_collection")[0]["item_id"] == options[3]["item_id"]


def test_closed_collection_only_refreshes_after_a_real_open(home):
    from scripts.personal_space_replay import collection

    world, _ = home
    collection(world, "visit")
    tin = world.find_item("Sky tin")
    before = tin.state["box"]["last_seen"]
    perform(world, "close_box", item=tin)
    other, _ = world.add_item(name="Another box", kind="container", location_id=tin.location_id)
    world.rearrange_boxes(tin.id, other.id, before[0]["id"])
    assert chat(world, tin.name, InspectItemTool)["state"]["box"]["last_seen"] == before
    assert not offers(world, "visit_collection")
    assert perform(world, "open_box", item=tin)["contents"] == before[1:]
    refreshed = perform(world, "visit_collection")
    assert refreshed["collection"] == {"name": "Small skies", "members": before[1:]}


def test_only_explicit_apartment_reset_reprovisions_personal_fixtures(home):
    world, _ = home
    slugs = {"folio_frame", "home_music", "home_window", "home_curtains"}
    assert not world.ensure_home_sketchbook()
    world.seed_default(force=True)
    world.reset_home_life()
    assert not world.ensure_home_sketchbook()
    assert sorted(i.slug for i in world.list_items() if i.slug in slugs) == sorted(slugs)
    assert not world.find_item("wall frame").state.get("gallery")
    assert offers(world, "set_atmosphere")
