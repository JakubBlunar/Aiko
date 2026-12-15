"""Transactional home actions and their bounded durable execution receipts."""
from __future__ import annotations

from datetime import datetime
from collections.abc import Callable
import json
from typing import Any

from app.core.infra import timephrase
from app.core.world import home_crafts, idle_shop, room_arrangement, personal_space, rooms
from app.core.world import home_collections, object_history, kitchen, furniture_surfaces
from app.core.world import room_life
from app.core.world.apartment_objects import (
    BOX_ACTIONS, SEATED_ACTIONS, apply_box_action, box_actions,
)
from app.core.world.apartment_placement import PLACEMENT_ACTIONS, apply_placement, placement_actions
from app.core.world.idle_life_trace import current_run, item_changes
from app.core.world.home_drinks import RECIPES, HomeAction, apply_drink_action, drink_actions
from app.core.world.book_library import next_page
from app.core.world.room_evolution import available_book_step, can_read
from app.core.world.home_prints import PRINT_ACTIONS, apply_print_action, print_actions
from app.core.world.shared_table import (
    COPY, GIFTS, SharedTableMixin, gift_actions, note_actions, reserved, save_note, save_offer,
)
from app.core.world.home_routines import ROUTINE_ACTIONS, apply_routine_action, routine_actions
from app.core.world.home_belongings import (
    LIFECYCLE_ACTIONS, PRODUCTS, active_item, apply_lifecycle_action, lifecycle_actions,
)
from app.core.world.home_sketches import (
    SKETCH_ACTIONS, apply_sketch_action, drawing_hash, sketch_actions, validate_drawing,
)


def _actions(items, locations, room, at, conn, *, include_placements=True):
    arrangements = room_arrangement.arrangement_actions(
        items, locations, room, include_placements=include_placements,
    )
    boxes = box_actions(conn, items, locations, room, at, include_placements=include_placements)
    occupants = items  # Offered items still occupy space for newly created objects.
    items = [item for item in items if not reserved(item)]
    active = [item for item in items if active_item(item)]
    filled = {row[0] for row in conn.execute("SELECT DISTINCT box_id FROM world_box_contents")}
    local = {loc["id"] for loc in locations if loc["scene_id"] == room.get("scene_id")}
    places = {loc["id"]: loc["name"] for loc in locations if loc["id"] in local}
    personal = personal_space.actions(active, places, at) if include_placements else []
    if include_placements:
        personal.extend(home_crafts.offers(active, places, filled, at, occupants))
        personal.extend(note_actions(conn, active, places))
        slugs = {loc["id"]: loc["slug"] for loc in locations if loc["id"] in local}
        personal.extend(room_life.offers(active, slugs, places, at))
    readings = []
    for book in active:
        loc = book["location_id"] or room.get("location_id")
        if (book["kind"] == "book" and loc in local and book["quantity"] > 0
                and can_read(book["state"])):
            version = {key: book[key] for key in ("id", "name", "updated_at", "location_id")}
            version["progress"] = book["state"].get("progress", 0)
            readings.append(HomeAction("read_passage", book["id"], loc,
                                       f"read a passage of {book['name']}", (version,)))
    return (readings + drink_actions(active, locations, room, at)
            + routine_actions(active, locations, room, at)
            + list(kitchen.actions(active, local, room, at))
            + list(rooms.offers(active, local, at))
            + [a for a in lifecycle_actions(items, locations, room, at)
               if a.action != "discard_item" or a.item_id not in filled]
            + boxes
            + placement_actions(active, locations, room, at)
            + sketch_actions(items, locations, room, at)
            + print_actions(active, locations, room, at)
            + gift_actions(conn, active, locations, room) + arrangements + personal)

RECEIPTS_KEY = "home_actions.receipts.v1"
WATERING_KEY = "home_actions.watering.v1"
SEED_KEY = "home_actions.drinks_seed.v1"
RECEIPT_LIMIT = 64


def save_receipts(conn, key, receipts, at):
    conn.execute(
        "INSERT INTO kv_meta (key,value,updated_at) VALUES (?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, json.dumps(receipts[-RECEIPT_LIMIT:]), at.isoformat()),
    )


class HomeActionsMixin(SharedTableMixin):
    def home_action_receipts(self):
        row = self._get_conn().execute("SELECT value FROM kv_meta WHERE key=?",
                                      (RECEIPTS_KEY,)).fetchone()
        return json.loads(row[0]) if row else []

    def home_action_receipt(self, token):
        return next((e for e in self.home_action_receipts() if e["token"] == token), None)

    def _home_rows(self, conn):
        cursor = conn.execute("SELECT * FROM world_exposed_items ORDER BY id")
        names = [column[0] for column in cursor.description]
        items = []
        for row in cursor:
            item = dict(zip(names, row, strict=True))
            raw = item.pop("state_json") or "{}"
            try:
                state = json.loads(raw)
            except (ValueError, TypeError):
                state = {}
            item["state"] = state if isinstance(state, dict) else {}
            items.append(item)
        cursor = conn.execute("SELECT * FROM world_locations")
        names = [column[0] for column in cursor.description]
        locations = [dict(zip(names, row, strict=True)) for row in cursor]
        cursor = conn.execute("SELECT * FROM world_state WHERE id=1")
        names = [column[0] for column in cursor.description]
        row = cursor.fetchone()
        room = dict(zip(names, row, strict=True)) if row else {}
        return items, locations, room

    def available_home_actions(self, *, now: datetime | None = None,
                               idle_shopping: bool = False,
                               include_placements: bool = False) -> dict[str, Any]:
        conn = self._get_conn()
        items, locations, room = self._home_rows(conn)
        at = now or timephrase.utcnow()
        actions = _actions(items, locations, room, at, conn, include_placements=include_placements)
        if idle_shopping:
            ledger = next((a.targets[0] for a in actions if a.action == "browse_home_shop"), None)
            state = ledger["state"]["home_household"] if ledger else None
            products = idle_shop.eligible(conn, state, at) if state else set()
            actions = [a for a in actions if a.action not in idle_shop.VISIT
                       or idle_shop.allowed(a, products)]
        return {
            "capabilities": (
                "Reusable vessels: prepare tea, coffee, hot chocolate, water or juice; "
                "sip, empty, wash, reheat compatible drinks, open/close an actual lid. "
                "offer_drink sets a filled cup aside for your companion. offer_gift leaves "
                "a copy of your saved drawing for them. Only they can accept or decline. "
                "Recipes require stored supplies and equipment. Temperature changes "
                "with elapsed simulated indoor time; insulation slows that change. "
                "Actions are small synchronous simulated steps. Move to the named "
                "location first; the target vessel must be there or carried. "
                "Only a successful execution establishes an experience."
                " Bathroom routines: brush teeth or hair, wash face, take a short shower, "
                "start a bath, "
                "finish after its 20-minute soak window, or end early and drain. "
                "Baths persist stages; starting is not finishing. Supplies and fixtures "
                "must exist in this scene. Routines are voluntary; omissions have no penalty."
                " Belongings: use the computer's virtual shop to wish/order; delivered parcels "
                "must be unpacked before use. Store/retrieve possessions, keep favorites, "
                "or discard ordinary possessions into a bin recoverable for 48 hours. "
                "Gifts and keepsakes are protected. Space, supplies and acquisition pacing "
                "are bounded."
                " Open or close a box, put away or take out one item. Opening shows what "
                "is inside; a card's words come from reading it. Closed boxes retain only "
                "the last observation. A parcel marked together is for a shared opening."
                " Drawing: new_sketch/revise_sketch require an actual drawing payload: "
                "{title,strokes:[{points:[[x,y],...],width:2,shade:0,filled:false}],note}. "
                "Page coordinates are 0..512 by 0..320, at most 24 strokes/256 total points. "
                "Use saved drawing data and the authored fictional reference; a title alone "
                "is not a drawing. Inspect saved pages with inspect_item."
                " A sketchbook and pencil must be at the same spot or carried; revising "
                "also needs an eraser. Missing materials are available in the virtual shop."
                " The desk rack can hold a wet print of a saved sketch. Once the ink dries,"
                " signing the print is a separate optional action."
            ),
            "actions": [action.to_dict(now=at) for action in actions],
            "here": room.get("location_id"),
            "unavailable_hint": (
                "Missing recipes need a clean heat-compatible vessel and a drink station "
                "with supplies/equipment. Wash empty used vessels; replenish low supplies "
                "at most once per 24 hours. Objects in another scene are unavailable."
                " Bathroom routines need their fixtures and toothpaste/soap; replenish "
                "low supplies through the supported household action."
            ),
        }

    def surface_choices(self):
        items, locations, room = self._home_rows(self._get_conn())
        local = {loc["id"] for loc in locations if loc["scene_id"] == room.get("scene_id")}
        return [{"token": row.token, "item_id": row.item_id,
                 "spot": row.parameters.get("spot", "clear"),
                 "fixture_id": row.targets[1]["id"],
                 "needs_pot": row.parameters.get("use_pot", False)}
                for row in furniture_surfaces.offerings(
                    [item for item in items if active_item(item)], local, room)
                if furniture_surfaces.user_move(row)]

    def perform_home_action(
        self, token: str, *, now: datetime | None = None,
        autonomous: bool = False, admit: Callable[[], bool] | None = None,
        relocate: bool = False, drawing: dict[str, Any] | None = None,
        placement_options: tuple[int, ...] = (),
        collection_name: str | None = None,
        for_user: bool = False, from_chat_tool: bool = False, sip_source: str = "",
        user_surface: bool = False, placement_purpose: str | None = None,
    ) -> dict[str, Any]:
        if user_surface and (autonomous or relocate or from_chat_tool or for_user):
            raise ValueError("A manual placement cannot act as Aiko")
        if not isinstance(token, str) or len(token) != 64:
            raise ValueError("Choose an exact token from available_home_actions")
        at = now or timephrase.utcnow()
        parsed_drawing = validate_drawing(drawing) if drawing is not None else None
        if collection_name is not None:
            collection_name = home_collections.validate_name(collection_name)
        conn = self._get_conn()
        with self._home_action_lock:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT value FROM kv_meta WHERE key=?", (RECEIPTS_KEY,))
                saved = row.fetchone()
                receipts = json.loads(saved[0]) if saved else []
                prior = next((entry for entry in receipts if entry["token"] == token), None)
                if prior is not None:
                    if prior.get("action") in PRINT_ACTIONS and (autonomous or from_chat_tool):
                        field = "hung_by" if prior["action"] == "hang_print" else "signed_by"
                        if prior.get("print", {}).get(field) != "aiko":
                            raise ValueError("That action was already taken without your receipt")
                    if (user_surface != (prior.get("via") == "surface_panel")
                            or (prior.get("actor") == "user" and not user_surface)
                            or bool(prior.get("for_user")) != for_user):
                        raise ValueError("This token already belongs to a different action")
                    if (parsed_drawing is not None
                            and prior.get("drawing_sha256") != drawing_hash(parsed_drawing)):
                        raise ValueError("This token already saved different drawing data")
                    if prior["action"] == "name_collection" or collection_name is not None:
                        if (prior["action"] != "name_collection"
                                or prior["collection"]["name"] != collection_name):
                            raise ValueError("This token already saved a different action or name")
                    conn.rollback()
                    self._reload_mirror()
                    return {**prior, "already_applied": True}
                items, locations, room = self._home_rows(conn)
                action = next((candidate for candidate in _actions(
                    items, locations, room, at, conn,
                ) if candidate.token == token), None)
                if action is None:
                    raise ValueError("Home action is stale or unavailable; inspect actions again")
                if user_surface and not furniture_surfaces.user_move(action):
                    raise ValueError("Choose a temporary placement on the surface panel")
                if (action.action == "name_collection") != (collection_name is not None):
                    raise ValueError("Supply collection_name only when naming a collection")
                if autonomous and action.parameters.get("together"):
                    raise ValueError("This parcel is set aside to open together")
                if admit is not None and not admit():
                    raise ValueError("Autonomous home action is blocked by the current situation")
                if (not (autonomous or relocate or user_surface)
                        and room.get("location_id") != action.location_id):
                    raise ValueError("Move to the action's location first")
                target = next(item for item in items if item["id"] == action.item_id)
                if for_user and (action.action != "prepare_drink" or target["location_id"] is None):
                    raise ValueError("Prepare their drink in a vessel set down at the station")
                if target["location_id"] not in (None, action.location_id):
                    raise ValueError("Bring the target item to the action's location first")
                if autonomous and action.action in idle_shop.VISIT:
                    eligible = idle_shop.eligible(conn, target["state"]["home_household"], at)
                    if not idle_shop.allowed(action, eligible):
                        raise ValueError("This idle shop visit is no longer available")
                additions = []
                if parsed_drawing is not None and action.action not in SKETCH_ACTIONS:
                    raise ValueError("This action does not accept drawing data")
                if sip_source and (not autonomous or action.action != "new_sketch"):
                    raise ValueError("A cup reference needs a new idle sketch")
                details = {}
                if action.action == "read_passage":
                    step = available_book_step(target["state"], next_page(conn, target))
                    if step is None:
                        raise ValueError("This book has no unread supplied passage")
                    state = step[0]
                    state["last_read_at"] = at.isoformat()
                    details["passage"] = state["last_read_excerpt"]
                    changes = [{**target, "state": state}]
                elif action.action in room_life.VERBS:
                    passage = next_page(conn, target) if action.action == "read_in_seat" else None
                    changes, details = room_life.apply(
                        action, {i["id"]: i for i in items}, at, passage=passage,
                    )
                elif action.action == "explore_room":
                    changes = []  # Only an actual Aiko visit below records discovery.
                elif action.action in kitchen.VERBS:
                    changes = kitchen.apply(action, {i["id"]: i for i in items}, at)
                elif action.action in home_crafts.VERBS:
                    changes, additions, details = home_crafts.apply(
                        action, {i["id"]: i for i in items}, at,
                    )
                elif action.action == "leave_note":
                    details = save_note(conn, action, target, at)
                    changes = []
                elif action.action in home_collections.VERBS:
                    changes, details = home_collections.apply(action, target, at, collection_name)
                elif action.action in personal_space.VERBS:
                    changes, details = personal_space.apply(action, items, at)
                elif action.action == "offer_gift":
                    details = save_offer(conn, action, target, at)
                    changes = []
                elif (action.action in {"tidy_desk", "bring_to_box", "clear_surface"}
                      or action.action in room_arrangement.PERSONAL):
                    changes, details = room_arrangement.apply_arrangement(
                        action, {item["id"]: item for item in items}, at=at,
                    )
                    if (autonomous and not from_chat_tool and placement_options
                            and action.action in room_arrangement.PERSONAL):
                        details["placement_options"] = list(placement_options)
                elif action.action in BOX_ACTIONS:
                    changes, details = apply_box_action(
                        conn, action, {item["id"]: item for item in items}, at,
                    )
                elif action.action in PLACEMENT_ACTIONS:
                    changes = apply_placement(action, {item["id"]: item for item in items}, at)
                elif action.action in PRINT_ACTIONS:
                    changes, details = apply_print_action(
                        action, {item["id"]: item for item in items}, at,
                        by_aiko=autonomous or from_chat_tool,
                    )
                elif action.action in SKETCH_ACTIONS:
                    changes = apply_sketch_action(
                        action, {item["id"]: item for item in items}, at, parsed_drawing,
                    )
                    if sip_source:
                        from app.core.world.sketch_inspiration import sketch_receipt

                        details = sketch_receipt(receipts, sip_source, parsed_drawing,
                                                 changes[0], at, items)
                elif action.action in LIFECYCLE_ACTIONS:
                    changes, additions = apply_lifecycle_action(
                        action, {item["id"]: item for item in items}, at,
                    )
                else:
                    apply_action = (apply_routine_action if action.action in ROUTINE_ACTIONS
                                    else apply_drink_action)
                    changes = apply_action(action, {item["id"]: item for item in items}, at)
                if action.action in idle_shop.VISIT:
                    if autonomous:
                        changes[0]["state"]["home_household"]["last_idle_shop_at"] = at.isoformat()
                    if "product" in action.parameters:
                        details["product"] = action.parameters["product"]
                if for_user:
                    changes[0]["state"]["home_vessel"]["drink"]["handoff"] = "offered"
                    details["for_user"] = True
                if action.action in {"prepare_drink", "rinse_harvest"}:
                    sink = kitchen.sink_in(items, {action.location_id})
                    if sink:
                        sink["state"]["home_kitchen"]["counter_used_at"] = at.isoformat()
                        changes.append(sink)
                end_location = action.location_id
                if action.action in {"fill_watering_can", "read_in_seat", "move_furniture",
                                     "carry_basket"}:
                    end_location = changes[0]["location_id"]
                if action.action in room_arrangement.PERSONAL:
                    end_location = changes[0]["location_id"]
                if action.action == "bring_to_box":
                    end_location = action.parameters["destination_id"]
                    details["box_id"] = action.parameters["box_id"]
                if action.action in {"set_out_pencils", "arrange_decoration", "display_belonging"}:
                    end_location = changes[0]["location_id"]
                if action.action in {"store_item", "discard_item", "retrieve_item", "restore_item"}:
                    end_location = changes[0]["location_id"]
                activity = {"read_passage": "reading", "read_in_seat": "reading",
                            "stretch_on_mat": "stretching"}.get(
                    action.action, action.action,
                )
                if not user_surface and (
                    autonomous or relocate or end_location != action.location_id
                ):
                    posture = "sitting" if action.action in SEATED_ACTIONS else "standing"
                    conn.execute(
                        "UPDATE world_state SET location_id=?,posture=?,activity=?,"
                        "updated_at=? WHERE id=1",
                        (end_location,
                         "lying" if action.action == "start_bath" else posture,
                         activity, at.isoformat()),
                    )
                if not autonomous and not user_surface:
                    posture = room.get("posture", "standing")
                    if action.action in SEATED_ACTIONS:
                        posture = "sitting"
                    if action.action in ROUTINE_ACTIONS:
                        posture = "lying" if action.action == "start_bath" else "standing"
                    conn.execute(
                        "UPDATE world_state SET activity=?,posture=?,updated_at=? WHERE id=1",
                        (activity, posture, at.isoformat()),
                    )
                    conn.execute(
                        "INSERT INTO kv_meta (key,value,updated_at) VALUES "
                        "('world.intentional_state_at',?,?) ON CONFLICT(key) DO UPDATE SET "
                        "value=excluded.value,updated_at=excluded.updated_at",
                        (at.isoformat(), at.isoformat()),
                    )
                if autonomous or from_chat_tool:
                    discovery = rooms.notice(items, changes, end_location, at)
                    if discovery:
                        details["discovery"] = discovery
                object_history.record(
                    action, changes, locations, at, purpose=placement_purpose,
                    actor=("user" if user_surface else
                           "aiko" if autonomous or from_chat_tool else "unknown"),
                )
                depleted = set()
                for item in changes:
                    if item["id"] == details.get("transformation", {}).get("material_id") and (
                        action.action in home_crafts.VERBS and item["consumable"]
                    ):
                        if item["quantity"] == 0:
                            conn.execute("DELETE FROM world_items WHERE id=?", (item["id"],))
                            depleted.add(item["id"])
                            continue
                        conn.execute("UPDATE world_items SET quantity=? WHERE id=?",
                                     (item["quantity"], item["id"]))
                    item["state"]["home_action_revision"] = (
                        int(item["state"].get("home_action_revision", 0)) + 1
                    )
                    conn.execute(
                        "UPDATE world_items SET state_json=?,location_id=?,home_location_id=?,"
                        "updated_at=? WHERE id=?",
                        (json.dumps(item["state"], ensure_ascii=False), item["location_id"],
                         item["home_location_id"], at.isoformat(), item["id"]),
                    )
                created_ids = []
                for item in additions:
                    product = item["state"].get("home_origin", {}).get("product")
                    home_slug = PRODUCTS[product][2] if product else None
                    home = next((loc["id"] for loc in locations if loc["slug"] == home_slug
                                 and loc["scene_id"] == room["scene_id"]), item["location_id"])
                    cursor = conn.execute(
                        "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
                        "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
                        "VALUES (?,?,?,?,0,1,?,?,?,?,?,?)",
                        (item["slug"], item["name"], item["description"], item["kind"],
                         item["location_id"], home, json.dumps(item["state"]), item["given_by"],
                         at.isoformat(), at.isoformat()),
                    )
                    created_ids.append(cursor.lastrowid)
                receipt = {
                    **details,
                    "token": token, "action": action.action,
                    "summary": action.summary + (" for my companion" if for_user else ""),
                    "item_id": action.item_id, "location_id": action.location_id,
                    "at": at.isoformat(), "mode": "simulated_home_action",
                    "changed_item_ids": [item["id"] for item in changes],
                    "created_item_ids": created_ids,
                    "drawing_sha256": drawing_hash(parsed_drawing) if parsed_drawing else None,
                }
                if collection_name:
                    receipt["summary"] += f' "{collection_name}"'
                if user_surface:
                    receipt.update(actor="user", via="surface_panel")
                elif from_chat_tool and not autonomous:
                    receipt.update(actor="aiko", via="chat")
                save_receipts(conn, RECEIPTS_KEY, receipts + [receipt], at)
                trace_store = getattr(self, "idle_life_store", None)
                if trace_store is not None:
                    run = current_run()
                    old_drink = target.get("state", {}).get("home_vessel", {}).get("drink") or {}
                    changed_target = next(
                        (item for item in changes if item["id"] == target["id"]), target,
                    )
                    new_drink = (changed_target.get("state", {}).get("home_vessel", {})
                                 .get("drink") or {})
                    trace_store.record("action_effect", "home_actions", {
                        **receipt, "resource_changes": item_changes(items, [
                            next((row for row in changes if row["id"] == item["id"]), item)
                            for item in items if item["id"] not in depleted
                        ] + [{**item, "id": iid}
                             for item, iid in zip(additions, created_ids, strict=True)]),
                        "drink_instance": str(action.item_id) + ":" + str(
                            new_drink.get("prepared_at") or old_drink.get("prepared_at")
                            or "unknown"),
                    }, conn=conn, event_key="home:" + token,
                        run_id=run.run_id if run else "",
                        actor=("user" if user_surface else run.actor if run else
                               "autonomous" if autonomous else "conversation"))
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            self._reload_mirror()
        return {**receipt, "already_applied": False}

    def notice_kitchen_on_arrival(self, location_id):
        return self.notice_room_on_arrival(location_id)

    def notice_room_on_arrival(self, location_id):
        """A deliberate visit via move_to. Viewing settings and rendering prompts never count."""
        with self._home_action_lock:
            conn = self._get_conn()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                items, locations, room = self._home_rows(conn)
                if room.get("location_id") != location_id or not any(
                    loc["id"] == location_id and loc["scene_id"] == room.get("scene_id")
                    for loc in locations
                ):
                    return None
                changes = []
                at = timephrase.utcnow()
                discovery = rooms.notice(items, changes, location_id, at)
                if not discovery:
                    return None
                sink = changes[0]
                conn.execute("UPDATE world_items SET state_json=?,updated_at=? WHERE id=?",
                             (json.dumps(sink["state"]), at.isoformat(), sink["id"]))
            self._reload_mirror()
            return discovery

    def ensure_furnished_home(self, *, renovation=False):
        with self._home_action_lock:
            conn = self._get_conn()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                changed = rooms.install(conn, renovation=renovation)
            if changed:
                self._reload_mirror()
            return changed

    def ensure_home_kitchen(self, *, renovation=False):
        from app.core.world.kitchen import install

        with self._home_action_lock:
            conn = self._get_conn()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                changed = install(conn, renovation=renovation)
            if changed:
                self._reload_mirror()
            return changed

    def ensure_home_drinks(self) -> bool:
        """One additive household kit, never a user gift or automatic resurrection."""
        conn = self._get_conn()
        with self._home_action_lock:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if conn.execute("SELECT 1 FROM kv_meta WHERE key=?", (SEED_KEY,)).fetchone():
                    conn.rollback()
                    return False
                loc = conn.execute(
                    "SELECT l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
                    "WHERE s.origin='builtin' AND l.slug='kitchenette' LIMIT 1",
                ).fetchone()
                if loc is None:
                    conn.rollback()
                    return False
                at = timephrase.utcnow().isoformat()
                station = {"home_drink_station": {
                    "schema": 1, "equipment": ["tap", "kettle", "coffee_press", "fridge"],
                    "supplies": {key: 8 for key in RECIPES if key != "water"},
                }}
                kit = [
                    ("home_drink_station", "household drink station", "gadget",
                     "A drink cupboard with a kettle, coffee press, tap and small fridge.",
                     station),
                    ("home_ceramic_mug", "ceramic mug", "vessel", "A simple reusable ceramic mug.",
                     {"home_vessel": {"schema": 1, "capacity_ml": 250, "heat_safe": True,
                                      "clean": True, "drink": None}}),
                    ("home_drinking_glass", "drinking glass", "vessel",
                     "A reusable cold-drink glass.",
                     {"home_vessel": {"schema": 1, "capacity_ml": 250, "heat_safe": False,
                                      "clean": True, "drink": None}}),
                ]
                for slug, name, kind, description, state in kit:
                    if conn.execute("SELECT 1 FROM world_items WHERE slug=?", (slug,)).fetchone():
                        continue
                    conn.execute(
                        "INSERT INTO world_items (slug,name,kind,description,consumable,quantity,"
                        "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
                        "VALUES (?,?,?,?,0,1,?,?,?,'household',?,?)",
                        (slug, name, kind, description, loc[0], loc[0], json.dumps(state), at, at),
                    )
                conn.execute("INSERT INTO kv_meta (key,value,updated_at) VALUES (?,'1',?)",
                             (SEED_KEY, at))
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            self._reload_mirror()
        return True

    def reset_home_life(self) -> None:
        """Only the explicit whole-room reset may recreate discarded provisions."""
        conn = self._get_conn()
        from app.core.world.home_bathroom_mixin import BATHROOM_SEED_KEY
        from app.core.world.home_lifecycle_mixin import LIFECYCLE_SEED_KEY
        from app.core.world.home_sketchbook_mixin import MATERIAL_SEED_KEYS

        conn.execute("DELETE FROM kv_meta WHERE key=? OR key GLOB ?", (GIFTS, COPY + "*"))
        reset_keys = (SEED_KEY, RECEIPTS_KEY, WATERING_KEY, BATHROOM_SEED_KEY,
                      LIFECYCLE_SEED_KEY, *MATERIAL_SEED_KEYS)
        conn.executemany("DELETE FROM kv_meta WHERE key=?", ((key,) for key in reset_keys))
        conn.commit()
        self.ensure_home_drinks()
        self.ensure_home_bathroom()
        self.ensure_home_lifecycle()
        self.ensure_home_sketchbook()
        self.ensure_home_stretch_mat()
        self.ensure_home_kitchen()
        self.ensure_furnished_home()
