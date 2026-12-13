"""An idle purchase is a deliberate, grounded desk choice with durable limits."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from unittest.mock import Mock

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_shop
from app.core.world.home_belongings import PRODUCTS
from app.core.world.home_drinks import new_vessel, temperature
from app.core.world.shared_table import gifts
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import BrowseHomeCatalogueTool
from scripts.creative_continuity_replay import execute
from scripts.idle_shop_replay import MULTIPLE, TEA, composer, inspiration, prepare


NOW = datetime(2026, 12, 14, 11, tzinfo=timezone.utc)
DAY = timedelta(days=1)
ORDER_FLASK = "order_preserve_drink_temperature"
WISH_FLASK = "wish_preserve_drink_temperature"
ORDER_MARKERS = "order_mark_book_pages"
ORDER_FRAME = "order_decorate_with_frame"


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "shop.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world, timephrase.scoped_now(
        lambda: NOW
    ):
        prepare(world)
        yield world, db


def actions(world, at=NOW, *, idle=True):
    return world.available_home_actions(now=at, idle_shopping=idle)["actions"]


def shop(world, at=NOW):
    return idle_shop.options(actions(world, at))


def perform(world, name, at, **filters):
    row = next(a for a in actions(world, at) if a["action"] == name
               and all(a.get(k, a.get("parameters", {}).get(k)) == v for k, v in filters.items()))
    return world.perform_home_action(row["token"], autonomous=True, now=at)


def choose(home, decision, case="tea", *, labels=TEA, structured=True, intention=""):
    world, db = home
    model = Mock(supports_open_object_schema=structured)
    model.chat_json.return_value = json.dumps(decision), {}
    worker, snap = composer(db, world, model, "fixture", 7)
    if case != "none":
        worker._context_provider = inspiration(db, 7, labels, case)
    assert not ({"home_" + a for a in idle_shop.VISIT | {"cancel_home_order"}}
                & set(snap.candidates))
    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                    context=worker._activity_context(snap), intention=intention)
    call = model.chat_json.call_args
    return worker, plan, call.args[0][-1]["content"], call.kwargs.get("json_schema")


def visit(selection=ORDER_FLASK):
    return {"activity": "home_shop", "selection": selection, "inspired_by": ["concept:3"],
            "purpose": TEA, "need": "keep tea hot",
            "fit": "just_looking" if selection == "browse" else "useful"}


@pytest.mark.parametrize("selection", ["browse", WISH_FLASK, ORDER_FLASK])
def test_choice_grounded_seated_and_optional(home, selection):
    world, _ = home
    worker, plan, prompt, schema = choose(home, visit(selection))
    assert ORDER_FLASK in prompt and ORDER_MARKERS in prompt
    assert "order_draw_on_paper" not in prompt and "order_supply_blank_pages" not in prompt
    branches = [b for b in schema["anyOf"] if "selection" in b["properties"]]
    branch = next(b for b in branches if b["properties"]["fit"]["enum"] == ["useful"])
    assert set(branch["properties"]["selection"]["enum"]) == set(shop(world))
    for option in branches:
        fields = list(option["properties"])
        assert fields.index("purpose") < fields.index("need") < fields.index("fit")
        assert "need" in option["required"]
        assert option["properties"]["need"]["maxLength"] == idle_shop.NEED_LIMIT
    negative = next(b for b in branches if b is not branch)
    assert negative["properties"]["selection"]["enum"] == ["browse"]
    assert branch["properties"]["inspired_by"]["items"]["const"] == "concept:3"
    expected = shop(world)[selection]
    assert plan.home_action_token == expected["token"]
    count = len(world.list_items())
    receipt = execute(worker, plan)
    assert receipt["action"] == expected["action"]
    assert world.get_state().posture == "sitting"
    assert world.get_state().location_id == world.get_location("desk").id
    assert len(world.list_items()) == count
    state = world.home_household_snapshot()
    assert bool(state["orders"]) == selection.startswith("order")
    assert bool(state["wishlist"]) == selection.startswith("wish")
    assert not shop(world, NOW + DAY - timedelta(seconds=1))
    if not state["orders"]:
        assert ORDER_FLASK in shop(world, NOW + DAY)
    assert world.perform_home_action(expected["token"], autonomous=True)["already_applied"]


@pytest.mark.parametrize("case", ["user_only", "withdrawn", "none"])
def test_no_admitted_own_preference_no_shopping(home, case):
    _, plan, prompt, schema = choose(home, visit(), case)
    assert plan is None and ORDER_FLASK not in prompt
    assert all("selection" not in b["properties"] for b in schema["anyOf"])


def test_cannot_smuggle_an_order_or_invent_its_basis(home):
    world, _ = home
    token = shop(world)[ORDER_FLASK]["token"]
    for decision in ({"home_action_token": token}, visit("order_supply_blank_pages"),
                     visit("order_piano"), {**visit(), "home_action_token": token},
                     *({**visit(), "inspired_by": refs}
                       for refs in (None, [], [{}], ["concept:4"], ["concept:3", "concept:4"]))):
        assert choose(home, decision)[1] is None
    assert not world.home_household_snapshot()["orders"]


def test_pending_delivery_wish_and_elapsed_limit_even_if_manually_offered(home):
    world, _ = home
    world.perform_home_action(shop(world)[WISH_FLASK]["token"], autonomous=True)
    placed = NOW + DAY
    order = shop(world, placed)[ORDER_FLASK]
    world.perform_home_action(order["token"], now=placed, autonomous=True)
    assert not shop(world, placed + 8 * DAY)
    delivered = placed + timedelta(minutes=31)
    receipt = perform(world, "unpack_parcel", delivered)
    assert not world.home_household_snapshot(now=delivered)["wishlist"]
    bought = receipt["created_item_ids"][0]
    discard = next(a for a in actions(world, delivered)
                   if a["action"] == "discard_item" and a["item_id"] == bought)
    _, snap = composer(home[1], world, Mock(), "fixture", 7)
    assert all(p.home_action_token != discard["token"] for p in snap.candidates.values())
    perform(world, "store_item", delivered, item_id=bought)
    early = placed + 7 * DAY - timedelta(seconds=1)
    assert not shop(world, early)
    normal = idle_shop.options(actions(world, early, idle=False))
    with pytest.raises(ValueError, match="idle shop"):
        world.perform_home_action(normal[ORDER_FRAME]["token"], now=early, autonomous=True)
    later = shop(world, placed + 7 * DAY)
    assert ORDER_FRAME in later and WISH_FLASK not in later and ORDER_FLASK not in later


def test_kept_limit_includes_storage_and_bin_and_leaves_chat_available(home):
    world, _ = home
    for i, product in enumerate(("bookmarks", "frame", "cushion")):
        at = NOW + i * 7 * DAY
        order = shop(world, at)["order_" + idle_shop.USES[product]]
        world.perform_home_action(order["token"], autonomous=True, now=at)
        later = at + timedelta(hours=1)
        receipt = perform(world, "unpack_parcel", later)
        perform(world, "store_item" if i else "discard_item", later,
                item_id=receipt["created_item_ids"][0])
    later = NOW + 21 * DAY
    assert not shop(world, later)
    normal = idle_shop.options(actions(world, later, idle=False))
    token = normal[ORDER_FLASK]["token"]
    with pytest.raises(ValueError, match="idle shop"):
        world.perform_home_action(token, now=later, autonomous=True)
    assert world.perform_home_action(token, now=later, relocate=True)["product"] == "thermos"


def test_arriving_gift_can_make_a_planned_purchase_redundant(home):
    world, _ = home
    token = shop(world)[ORDER_FLASK]["token"]
    world.add_item(name="blue flask", kind="vessel", given_by="user",
                   state={"home_vessel": {"insulated": True, "has_lid": True}},
                   location_id=world.get_location("bookshelf").id)
    assert ORDER_FLASK not in shop(world)
    assert "wish_cover_drink" not in shop(world)
    with pytest.raises(ValueError, match="idle shop"):
        world.perform_home_action(token, autonomous=True)
    assert not world.home_household_snapshot()["orders"]
    assert world.get_state().location_id == world.get_location("window_seat").id


def test_full_desk_can_still_browse_but_cannot_order(home):
    world, _ = home
    desk = world.get_location("desk").id
    for i in range(5):
        world.add_item(name=f"decor {i}", kind="decor", location_id=desk, given_by="user")
    choices = shop(world)
    assert "browse" in choices and "wish_mark_book_pages" in choices
    assert not any(key.startswith("order_") for key in choices)
    assert choose(home, visit())[1] is None


def test_shop_use_must_match_the_selected_interest_even_without_constrained_decoding(home):
    world, _ = home
    _, plan, _, schema = choose(home, visit())
    assert plan.home_action_token == shop(world)[ORDER_FLASK]["token"]
    branch = next(b["properties"] for b in schema["anyOf"] if "purpose" in b["properties"])
    assert branch["purpose"] == {"const": TEA}
    for purpose in ("", "invented purpose", None, ["tea"]):
        for choice in (ORDER_FLASK, WISH_FLASK):
            assert choose(home, {**visit(choice), "purpose": purpose})[1] is None
    for fit in ("enough", "just_looking", "no_match", None, "maybe"):
        assert choose(home, {**visit(), "fit": fit}, structured=False)[1] is None
    assert choose(home, {**visit("browse"), "purpose": None})[1] is not None
    assert not world.home_household_snapshot()["orders"]
    assert not world.home_household_snapshot()["wishlist"]


@pytest.mark.parametrize("selection", [WISH_FLASK, ORDER_FLASK])
@pytest.mark.parametrize("structured", [True, False])
def test_an_explicit_no_need_overrides_a_conflicting_product(home, selection, structured):
    world, _ = home
    decision = {**visit(selection), "need": " Nothing "}
    worker, plan, _, _ = choose(home, decision, structured=structured)
    assert plan.home_action_token == shop(world)["browse"]["token"]
    receipt = execute(worker, plan)
    assert receipt["action"] == "browse_home_shop" and not receipt.get("product")
    state = world.home_household_snapshot()
    assert not state["orders"] and not state["wishlist"]
    assert not shop(world, NOW + timedelta(hours=12))
    assert ORDER_FLASK in shop(world, NOW + DAY)


def test_an_invalid_need_cannot_authorize_spending_or_saving(home):
    for selection in (WISH_FLASK, ORDER_FLASK):
        decision = visit(selection)
        decision.pop("need")
        assert choose(home, decision, structured=False)[1] is None
        for need in (" ", None, 1, [], "a" * (idle_shop.NEED_LIMIT + 1)):
            assert choose(home, {**decision, "need": need}, structured=False)[1] is None


@pytest.mark.parametrize("structured", [True, False])
def test_several_sources_cannot_swap_purposes_or_add_a_motive_to_a_receipt(home, structured):
    world, db = home
    context = inspiration(db, 7, MULTIPLE, "many")()
    assert TEA not in json.dumps(context.trace())
    assert choose(home, visit(), labels=MULTIPLE, structured=structured)[1] is None
    valid = {**visit(), "inspired_by": ["concept:5"]}
    worker, plan, _, schema = choose(home, valid, labels=MULTIPLE, structured=structured)
    if structured:
        pairs = {p["inspired_by"]["items"]["const"]: p["purpose"]["const"]
                 for branch in schema["anyOf"] if "purpose" in (p := branch["properties"])}
        assert pairs == idle_shop.preference_refs(context)
    else:
        assert schema is None
    receipt = execute(worker, plan)
    assert receipt["product"] == "thermos"
    ledger = json.dumps([receipt, world.home_household_snapshot()])
    assert TEA not in ledger and valid["need"] not in ledger


def test_shop_focus_is_optional_and_does_not_remove_other_interests(home):
    world, _ = home
    aim = "find something for reading"
    walk = {**visit(), "inspired_by": ["concept:5"], "focus": None}
    _, plan, prompt, schema = choose(home, walk, labels=MULTIPLE, intention=aim)
    assert '"focus"' in prompt
    assert plan.home_action_token == shop(world)[ORDER_FLASK]["token"]
    options = [b["properties"] for b in schema["anyOf"] if "selection" in b["properties"]]
    assert all(p["focus"]["enum"] == [aim, None] for p in options)
    assert {p["purpose"]["const"] for p in options} == set(MULTIPLE)
    read = {**visit(ORDER_MARKERS), "purpose": MULTIPLE[0], "focus": aim,
            "need": "mark pages"}
    _, plan, _, _ = choose(home, read, labels=MULTIPLE, intention=aim)
    assert plan.home_action_token == shop(world)[ORDER_MARKERS]["token"]
    fake = {**read, "focus": "an invented plan"}
    assert choose(home, fake, labels=MULTIPLE, intention=aim, structured=False)[1] is None
    assert not world.home_household_snapshot()["orders"]
    for labels, intention in ((TEA, aim), (MULTIPLE, "")):
        _, _, _, schema = choose(home, walk, labels=labels, intention=intention)
        assert not any("focus" in b["properties"] for b in schema["anyOf"])


def buy_and_unpack(world, product):
    row = shop(world)["order_" + idle_shop.USES[product]]
    world.perform_home_action(row["token"], autonomous=True)
    later = NOW + timedelta(minutes=31)
    receipt = perform(world, "unpack_parcel", later)
    return world.get_item(receipt["created_item_ids"][0]), later


def test_catalogue_use_matches_idle_menu_and_real_temperature_difference(home):
    world, _ = home
    tool = BrowseHomeCatalogueTool(Mock(_world_store=world))
    entries = json.loads(tool.run({}))["catalogue"]
    uses = {row["id"]: row["use"] for row in entries}
    assert set(uses) == set(PRODUCTS) and all(uses.values())
    _, _, prompt, _ = choose(home, visit("browse"))
    catalogue, _ = json.JSONDecoder().raw_decode(prompt.split("Virtual desk shop (data): ")[1])
    assert set(idle_shop.USES) == set(PRODUCTS)
    assert len(set(idle_shop.USES.values())) == len(PRODUCTS)
    offered = shop(world)
    assert {row["key"] for row in catalogue} == {
        name.removeprefix("order_") for name in offered if name.startswith("order_")
    }
    for entry in catalogue:
        for verb in ("wish_", "order_"):
            product = offered[verb + entry["key"]]["parameters"]["product"]
            assert entry["can_do"] == uses[product]
            assert entry["item"] == PRODUCTS[product][0]
    assert "insulation" in uses["thermos"] and "uninsulated" in uses["lidded_mug"]
    assert uses["pencils"] not in prompt

    def after_walk(product, initial):
        vessel = new_vessel(PRODUCTS[product][0])
        assert vessel["has_lid"]
        vessel.update(lid_closed=True, drink={"thermal_at": NOW.isoformat(), "thermal_c": initial})
        return temperature(vessel, NOW + timedelta(minutes=45))

    assert 75 > after_walk("thermos", 75) > after_walk("lidded_mug", 75)
    assert 5 < after_walk("thermos", 5) < after_walk("lidded_mug", 5)


@pytest.mark.parametrize("structured", [True, False])
def test_action_selection_binds_to_the_offered_product_only(home, structured):
    world, _ = home
    purpose = "I'd like to put my pins away together and take them back out."
    decision = {**visit("order_store_small_objects"), "purpose": purpose, "need": "store pins"}
    for selection in ("order_lidded_mug", "order_storage_tin", "order_sort_small_objects"):
        assert choose(home, {**decision, "selection": selection},
                      labels=purpose, structured=structured)[1] is None
    worker, plan, _, _ = choose(home, decision, labels=purpose, structured=structured)
    assert execute(worker, plan)["product"] == "storage_tin"
    assert world.home_household_snapshot()["orders"][0]["product"] == "storage_tin"


@pytest.mark.parametrize("product", ["storage_tin", "lidded_mug", "thermos"])
def test_only_a_real_container_can_store_and_return_an_object(home, product):
    world, _ = home
    item, later = buy_and_unpack(world, product)
    pin, _ = world.add_item(name="Enamel pin", kind="keepsake", location_id=item.location_id)

    def offered():
        return {a["action"] for a in actions(world, later) if a["item_id"] == item.id}

    if product != "storage_tin":
        assert item.state["home_vessel"]["has_lid"]
        assert not offered() & {"open_box", "put_in_box", "take_from_box"}
        return
    perform(world, "open_box", later, item_id=item.id)
    perform(world, "put_in_box", later, item_id=item.id, child_id=pin.id)
    perform(world, "close_box", later, item_id=item.id)
    assert world.get_item(pin.id) is None
    assert "discard_item" not in offered()
    observed = perform(world, "open_box", later, item_id=item.id)
    assert observed["contents"] == [{"id": pin.id, "name": pin.name}]
    perform(world, "take_from_box", later, item_id=item.id, child_id=pin.id)
    # A full surface sends the item to her hands instead.
    returned = world.get_item(pin.id)
    assert returned.location_id in (None, item.location_id)
    assert returned.home_location_id == item.location_id


def test_purchased_cushion_can_actually_be_used(home):
    world, _ = home
    cushion, later = buy_and_unpack(world, "cushion")
    assert "last_used_at" not in cushion.state
    perform(world, "rest_with_item", later, item_id=cushion.id)
    assert world.get_item(cushion.id).state["last_used_at"] == later.isoformat()


def test_art_supplies_can_enable_a_gift_but_are_not_a_handoff(home):
    world, _ = home
    world.remove_item(world.find_item("pencil and eraser set").id)
    assert not any(a["action"] == "new_sketch" for a in actions(world))
    _, later = buy_and_unpack(world, "pencils")
    assert not any(a["action"] == "offer_gift" for a in actions(world, later))
    sketch = next(a for a in actions(world, later) if a["action"] == "new_sketch")
    drawing = {"title": "Reeds", "strokes": [{"points": [[4, 9], [32, 11]]}]}
    world.perform_home_action(sketch["token"], now=later, autonomous=True, drawing=drawing)
    assert not gifts(world._get_conn())
    offer = perform(world, "offer_gift", later)["gift"]
    assert offer["status"] == "offered" and offer["title"] == "Reeds"


def test_no_computer_and_no_random_cancellation(home):
    world, db = home
    world.perform_home_action(shop(world)[ORDER_FRAME]["token"], autonomous=True)
    assert any(a["action"] == "cancel_home_order" for a in actions(world))
    _, snap = composer(db, world, Mock(), "fixture", 7)
    assert "home_cancel_home_order" not in snap.candidates
    perform(world, "cancel_home_order", NOW)
    assert not shop(world, NOW + DAY)
    assert shop(world, NOW + 7 * DAY)
    world.remove_item(world.find_item("dual monitors").id)
    assert not any(a["action"] in idle_shop.VISIT for a in actions(world, NOW + 7 * DAY))
