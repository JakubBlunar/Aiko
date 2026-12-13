"""One fictional apartment per test, using real catalogue tokens and journal writes."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import room_arrangement
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.idle_shop_replay import composer, prepare


NOW = datetime(2026, 12, 14, 11, tzinfo=timezone.utc)


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "apartment.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world, timephrase.scoped_now(
        lambda: NOW
    ):
        prepare(world)
        yield world, db


def add(world, name, spot="bookshelf", kind="keepsake", **kwargs):
    return world.add_item(name=name, kind=kind, location_id=world.get_location(spot).id,
                          **kwargs)[0]


def rows(world, action, at=NOW):
    return [row for row in world.available_home_actions(now=at)["actions"]
            if row["action"] == action]


def test_empty_and_immovable_are_quiet_and_mixed_records_only_moved_items(home):
    world, db = home
    assert not rows(world, "tidy_desk")
    desk = world.get_location("desk").id
    cloud = add(world, "Cloud", kind="decor")
    world.put_down(cloud.id, location_id=desk)
    worker, snap = composer(db, world, None, "", 7)
    assert "tidy_desk" not in snap.candidates
    for name in ("Amber", "Shell"):
        pin = add(world, name)
        world.put_down(pin.id, location_id=desk)
    worker.force_activity("tidy_desk")
    result = worker.run()
    receipt = result["item_effect"]
    assert len(receipt["moves"]) == 2
    assert world.get_item(cloud.id).location_id == desk
    summary = load_journal(db.kv_get)[0]["summary"]
    assert "Amber" in summary and "Shell" in summary and "Cloud" not in summary
    assert world.perform_home_action(receipt["token"], autonomous=True)["already_applied"]
    assert not rows(world, "tidy_desk")


def test_full_destination_cancels_the_tidy(home):
    world, _ = home
    pin = add(world, "Amber")
    world.put_down(pin.id, location_id=world.get_location("desk").id)
    choice, = rows(world, "tidy_desk")
    for n in range(5):
        add(world, f"Shell {n}")
    assert not rows(world, "tidy_desk")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(choice["token"], autonomous=True)


@pytest.mark.parametrize("race", ["moved", "already_done"])
def test_worker_cannot_claim_a_stale_or_repeated_tidy(home, race):
    world, db = home
    pin = add(world, "Amber")
    world.put_down(pin.id, location_id=world.get_location("desk").id)
    worker, snap = composer(db, world, None, "", 7)
    plan = snap.candidates["tidy_desk"]
    if race == "moved":
        world.put_down(pin.id, location_id=world.get_location("window_seat").id)
    else:
        world.perform_home_action(plan.home_action_token, autonomous=True)
    with patch.object(worker, "_choose_plan", return_value=plan):
        result = worker.run()
    assert result["fired"] == 0 and not result.get("closed_intention")
    assert not load_journal(db.kv_get)


def placement(world, item, spot, action="place_for_now", **kwargs):
    choices = world.available_home_actions(include_placements=True, **kwargs)["actions"]
    return next(row for row in choices if row["action"] == action and row["item_id"] == item.id
                and row["parameters"]["spot"] == spot)


@pytest.mark.parametrize("permanent", [False, True])
def test_personal_placement_survives_restart_and_tidy(home, permanent):
    world, db = home
    cushion = add(world, "Linen cushion", "bed", "toy", state={"soft_furnishing": True})
    worker, snap = composer(db, world, None, "", 7)
    assert not {"home_place_for_now", "home_choose_home"}.intersection(snap.candidates)
    verb = "choose_home" if permanent else "place_for_now"
    action = placement(world, cushion, "window_seat", verb)
    receipt = world.perform_home_action(action["token"], autonomous=True)
    window = world.get_location("window_seat").id
    expected = window if permanent else world.get_location("bed").id
    assert receipt["moves"][0]["home_after"] == expected
    assert world.get_state().location_id == window
    with closing(WorldStore(world._db_path)) as reopened:
        saved = reopened.get_item(cushion.id)
        assert saved.location_id == window and saved.home_location_id == expected
    world.put_down(cushion.id, location_id=world.get_location("desk").id)
    worker.force_activity("tidy_desk")
    assert worker.run()["key"] == "tidy_desk"
    assert world.get_item(cushion.id).location_id == expected


def test_choose_an_already_tried_spot_through_chat_and_reject_a_stale_move(home):
    from app.llm.tools.home_actions import AvailableHomeActionsTool

    world, _ = home
    pin = add(world, "Clover pin")
    chat = AvailableHomeActionsTool(SimpleNamespace(_world_store=world))
    old = placement(world, pin, "bed", "choose_home")
    trial = placement(world, pin, "window_seat")
    world.perform_home_action(trial["token"], relocate=True, from_chat_tool=True)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(old["token"], autonomous=True)
    choices = json.loads(chat.run({"item": "Clover pin"}))["actions"]
    keep = next(a for a in choices if a["action"] == "choose_home"
                and a["parameters"]["spot"] == "window_seat")
    world.perform_home_action(keep["token"], from_chat_tool=True)
    assert world.get_item(pin.id).home_location_id == world.get_location("window_seat").id


def test_full_spot_stale_and_protected_items_stay_out_of_placement(home):
    world, _ = home
    prop = add(world, "Moon", state={"display": {"anchor_id": 88}})
    pin = add(world, "Pin")
    token = placement(world, pin, "window_seat", "choose_home")["token"]
    for i in range(5):
        add(world, f"Shell {i}", "window_seat")
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(token, autonomous=True)
    for row in world.available_home_actions(include_placements=True)["actions"]:
        if row["action"] in {"place_for_now", "choose_home"}:
            item = world.get_item(row["item_id"])
            assert item.id != prop.id and not item.state.get("home_essential")
            assert item.kind not in {"vessel", "art_supply", "sketchbook"}


def box_choice(world, verb, box, child):
    return next(row for row in world.available_home_actions(include_placements=True)["actions"]
                if row["action"] == verb and row["parameters"]["child_id"] == child.id
                and row["parameters"].get("box_id", row["item_id"]) == box.id)


def test_open_box_only_bring_then_decide_and_preserve_original_home(home):
    world, _ = home
    tin = add(world, "Sky tin", "window_seat", "container", state={"box": {"open": True}})
    other = add(world, "Sea tin", "window_seat", "container", state={"box": {"open": True}})
    leaf = add(world, "Gold leaf pin")
    plain = add(world, "Gold pin", "window_seat")
    shelf = leaf.location_id
    with pytest.raises(StopIteration):
        box_choice(world, "put_in_box", tin, leaf)
    bring = box_choice(world, "bring_to_box", tin, leaf)
    result = world.perform_home_action(bring["token"], autonomous=True)
    assert result["box_id"] == tin.id
    assert world.get_item(leaf.id).location_id is None
    assert world.get_state().location_id == tin.location_id
    assert not world.get_item(tin.id).state["box"].get("last_seen")
    with closing(WorldStore(world._db_path)) as reopened:
        put = box_choice(reopened, "put_in_box", tin, leaf)
        result = reopened.perform_home_action(put["token"], autonomous=True)
        assert result["contents"] == [{"id": leaf.id, "name": leaf.name}]
        assert reopened.get_item(plain.id) and reopened.get_item(leaf.id) is None
        assert not reopened.get_item(other.id).state["box"].get("last_seen")
        take = box_choice(reopened, "take_from_box", tin, leaf)
        reopened.perform_home_action(take["token"], autonomous=True)
        assert reopened.get_item(leaf.id).home_location_id == shelf


def test_bring_checks_hands_and_rechecks_open_box(home):
    world, _ = home
    tin = add(world, "Sky tin", "window_seat", "container", state={"box": {"open": True}})
    leaf = add(world, "Gold pin")
    plan = box_choice(world, "bring_to_box", tin, leaf)
    close, = rows(world, "close_box")
    world.perform_home_action(close["token"], autonomous=True)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(plan["token"], autonomous=True)
    opening, = rows(world, "open_box")
    world.perform_home_action(opening["token"], autonomous=True)
    for name in ("Blue", "Green"):
        world.take_into_hands(add(world, name).id)
    with pytest.raises(StopIteration):
        box_choice(world, "bring_to_box", tin, leaf)


def test_full_box_has_no_put_or_bring_and_gives_no_duplicate_receipt(home):
    world, _ = home
    tin = add(world, "Sky tin", "window_seat", "container", state={"box": {"open": True}})
    waiting = add(world, "Waiting pin")
    for n in range(8):
        pin = add(world, f"Shell {n}", "window_seat")
        put = box_choice(world, "put_in_box", tin, pin)
        world.perform_home_action(put["token"], autonomous=True)
    assert world.perform_home_action(put["token"], autonomous=True)["already_applied"]
    with pytest.raises(StopIteration):
        box_choice(world, "bring_to_box", tin, waiting)
    assert not rows(world, "put_in_box") and len(rows(world, "take_from_box")) == 8


def test_recent_storage_leaves_retrieval_to_a_deliberate_choice(home):
    world, db = home
    kit = add(world, "Pastels", "desk", "art_supply")
    store = next(row for row in rows(world, "store_item") if row["item_id"] == kit.id)
    world.perform_home_action(store["token"], autonomous=True)
    with closing(WorldStore(world._db_path)) as reopened:
        worker, snap = composer(db, reopened, None, "", 23)
        assert "home_retrieve_item" not in snap.candidates
        later = worker._build_candidates("Mira", NOW + timedelta(hours=12))
        assert "home_retrieve_item" in later.candidates
        take, = rows(reopened, "retrieve_item")
        assert not room_arrangement.reconsiders(
            take, room_arrangement.recent_moves(reopened, NOW - timedelta(seconds=1)))
        reopened.perform_home_action(take["token"], from_chat_tool=True, relocate=True)
        assert reopened.get_item(kit.id).location_id == kit.location_id
        again = next(row for row in rows(reopened, "store_item") if row["item_id"] == kit.id)
        assert room_arrangement.reconsiders(again, room_arrangement.recent_moves(reopened, NOW))


def test_a_project_can_stay_out_and_a_different_spot_is_fine(home):
    world, db = home
    pin = add(world, "Pin")
    world.perform_home_action(placement(world, pin, "desk")["token"], autonomous=True)
    worker, snap = composer(db, world, None, "", 9)
    assert "tidy_desk" not in snap.candidates
    assert "tidy_desk" in worker._build_candidates("Mira", NOW + timedelta(days=1)).candidates
    changes = room_arrangement.recent_moves(world, NOW)
    assert room_arrangement.reconsiders(placement(world, pin, "bookshelf"), changes)
    assert not room_arrangement.reconsiders(placement(world, pin, "bed"), changes)
    tidy, = rows(world, "tidy_desk")
    world.perform_home_action(tidy["token"], from_chat_tool=True, relocate=True)
    assert world.get_item(pin.id).location_id == pin.location_id


def test_reversal_tracks_exact_object_and_box(home):
    world, _ = home
    tin, other = (add(world, name, "window_seat", "container", state={"box": {"open": True}})
                  for name in ("Tin", "Other tin"))
    pin = add(world, "Pin", "window_seat")
    twin = add(world, "Other pin", "window_seat")
    put = box_choice(world, "put_in_box", tin, pin)
    world.perform_home_action(put["token"], autonomous=True)
    take = box_choice(world, "take_from_box", tin, pin)
    assert room_arrangement.reconsiders(take, room_arrangement.recent_moves(world, NOW))
    world.perform_home_action(take["token"], autonomous=True)
    recent = room_arrangement.recent_moves(world, NOW)
    assert room_arrangement.reconsiders(box_choice(world, "put_in_box", tin, pin), recent)
    assert not room_arrangement.reconsiders(box_choice(world, "put_in_box", tin, twin), recent)
    assert not room_arrangement.reconsiders(box_choice(world, "put_in_box", other, pin), recent)


def choose_placement(world, db, *, aim="", reason="own_interest"):
    from scripts.idle_revision_replay import decide

    def choose(messages, **kwargs):
        prompt = messages[-1]["content"].split("Available household actions (data): ")[1]
        menu, _ = json.JSONDecoder().raw_decode(prompt)
        trial = next(row for row in menu if row["action"] == "place_for_now")
        return json.dumps({"activity": trial["choice"], "choice_reason": reason}), {}

    client = SimpleNamespace(chat_json=choose)
    worker, _ = composer(db, world, client, "fixture", 419)
    result, prompt = decide(worker, client, aim)
    assert result.get("key") == "home_place_for_now"
    return result["item_effect"], prompt


def test_independent_planner_choices_with_real_alternatives_and_no_self_reinforcement(home):
    world, db = home
    add(world, "Linen cushion", "bed", "toy")
    for days in (3, 2, 1):
        with timephrase.scoped_now(lambda days=days: NOW - timedelta(days=days)):
            receipt, prompt = choose_placement(world, db)
            move, = receipt["moves"]
            assert ('"familiar_spot": true' in prompt) == (days == 1)
            if days > 1:
                assert len(set(receipt["placement_options"])) >= 2
                assert move["to"] in receipt["placement_options"]
            else:
                assert "placement_options" not in receipt
            world.put_down(move["item_id"], location_id=move["from"])
    with closing(WorldStore(world._db_path)) as reopened:
        receipts = reopened.home_action_receipts()
        item_id = move["item_id"]
        assert room_arrangement.familiar_place(receipts, item_id, NOW) == move["to"]
        assert room_arrangement.familiar_place(receipts, item_id, NOW + timedelta(days=12)) is None
        assert room_arrangement.familiar_place(receipts, item_id + 1, NOW) is None


@pytest.mark.parametrize("aim,reason", [("move my Linen cushion", "own_interest"), ("", "context")])
def test_directed_placements_are_not_habit_evidence(home, aim, reason):
    world, db = home
    add(world, "Linen cushion", "bed", "toy")
    receipt, _ = choose_placement(world, db, aim=aim, reason=reason)
    assert "placement_options" not in receipt


def test_only_independent_days_and_available_distinct_spots_count(home):
    world, _ = home
    pin = add(world, "Pin")
    trial = placement(world, pin, "window_seat")
    usual = placement(world, pin, "window_seat", "choose_home")
    window = world.get_location("window_seat").id
    assert room_arrangement.destinations([trial, usual], pin.id) == [window]
    choice = world.perform_home_action(trial["token"], autonomous=True,
                                       placement_options=(window, world.get_location("bed").id))
    earlier = dict(choice, at=(NOW - timedelta(days=1)).isoformat())
    familiar = room_arrangement.familiar_place
    assert familiar([choice, choice], pin.id, NOW) is None
    assert familiar([earlier, choice], pin.id, NOW) == window
    for changes in ({"via": "chat"}, {"actor": "user"}, {"placement_options": [window, window]},
                    {"action": "tidy_desk"}, {"placement_options": []}):
        assert familiar([dict(earlier, **changes), choice], pin.id, NOW) is None
    world.perform_home_action(placement(world, pin, "bed", "choose_home")["token"],
                              relocate=True, from_chat_tool=True)
    assert familiar([earlier, choice, world.home_action_receipts()[-1]], pin.id, NOW) is None
