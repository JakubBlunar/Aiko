"""Room changes proposed and rechecked inside the household transaction."""
from collections import Counter
from copy import deepcopy
from datetime import timedelta

from app.core.world import home_corners
from app.core.world import furniture_surfaces
from app.core.world.carry import is_portable
from app.core.world.home_belongings import active_item, occupies_space, organizer, pending_orders
from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.shared_table import reserved


def movable(item):
    state = item["state"]
    return (active_item(item) and is_portable(item["kind"]) and not reserved(item)
            and not any(state.get(key) for key in (
                "home_essential", "kit_piece", "display", "home_drawing_tools",
                "home_sketchbook", "gift_wrapping", "gallery"))
            and not (state.get("home_vessel") or {}).get("drink")
            and not (state.get("box") or {}).get("open"))


def space_left(items, local):
    """Moves within one scene consume a surface slot, never a new room slot."""
    ledger = organizer(i for i in items if i["location_id"] in local)
    state = ledger["state"]["home_household"] if ledger else {}
    used = Counter(i["location_id"] for i in items if active_item(i) and occupies_space(i))
    used.update(order["destination_id"] for order in pending_orders(state))
    return {loc: state.get("surface_capacity", {}).get(str(loc), 4) - used[loc]
            for loc in local}


def target(item):
    return {**_version(item), "home_location_id": item["home_location_id"]}


PERSONAL = {"place_for_now", "choose_home"}
SURFACES = {"window_seat", "bookshelf", "desk", "beanbag", "bed"}


def placements(items, local, room, free):
    """Offer the same destinations for a trial and for an explicit new home."""
    for item in items:
        source = item["location_id"]
        spot = source or room.get("location_id")
        home = item["home_location_id"]
        plant = item["kind"] == "plant" and furniture_surfaces.potted(item)
        if plant and (reserved(item) or not active_item(item) or spot not in local):
            continue
        if not plant and (spot not in local or home not in local or not movable(item)
                or item["kind"] not in {"toy", "book", "keepsake", "container"}
                or item["state"].get("creation_schema")):
            continue
        version = target(item)
        for dest, loc in local.items():
            allowed = {"garden", "window_seat"} if plant else SURFACES
            if loc["slug"] not in allowed or (dest != source and free[dest] <= 0):
                continue
            for permanent in (False, True):
                if (permanent and dest == home) or (not permanent and dest == source):
                    continue
                verb = "choose_home" if permanent else "place_for_now"
                summary = (f"chose {loc['name']} as the usual place for {item['name']}"
                           if permanent else f"put {item['name']} at {loc['name']} for a while")
                yield HomeAction(verb, item["id"], spot, summary, (version,), parameters={
                    "destination": loc["name"], "spot": loc["slug"],
                    "moves": [{"item_id": item["id"], "from": source, "to": dest,
                               "home_before": home, "home_after": dest if permanent else home}],
                })


def destinations(rows, item_id):
    """Two durations at one spot still offer only one destination."""
    return sorted({move["to"] for row in rows
                   if row["action"] in PERSONAL and row["item_id"] == item_id
                   for move in row["parameters"]["moves"] if move["from"] != move["to"]})


def familiar_place(receipts, item_id, now):
    """Look for agreement on two different local days within the retained receipts."""
    chosen = None
    day = None
    for row in reversed(receipts):
        if row.get("action") not in PERSONAL or row.get("item_id") != item_id:
            continue
        stamp = parse_at(row.get("at"))
        if not stamp or not timedelta() <= now - stamp < timedelta(days=14):
            continue
        move, = row["moves"]
        dest = move["to"]
        options = row.get("placement_options", ())
        if (row.get("via") == "chat" or row.get("actor") == "user"
                or move["from"] == dest or dest not in options or len(set(options)) < 2):
            if row["action"] == "choose_home":
                return None
            continue
        if chosen is None:
            chosen, day = dest, stamp.astimezone().date()
        elif chosen != dest:
            return None
        elif stamp.astimezone().date() != day:
            return dest
    return None


def placement_menu(families, intention, rng, receipts, now):
    """One possession and a few paired destinations, without weighting by product count."""
    by_item = {}
    for verb in sorted(PERSONAL):
        for row in families.pop(verb, []):
            by_item.setdefault(row["item_id"], []).append(row)
    if not by_item:
        return [], None
    named = [rows for rows in by_item.values() if rows[0]["item"].casefold()
             in intention.casefold()]
    if not named and intention:
        words = set(intention.casefold().split())
        named = [rows for rows in by_item.values()
                 if any(word in words for word in rows[0]["item"].casefold().split()
                        if len(word) >= 4)]
    choices = rng.choice(named or list(by_item.values()))
    spots = list(dict.fromkeys(row["parameters"]["spot"] for row in choices))
    rng.shuffle(spots)
    item_id = choices[0]["item_id"]
    familiar = familiar_place(receipts, item_id, now)
    options = destinations(choices, item_id)
    if familiar not in options or len(options) < 2:
        familiar = None
    else:
        slug = next(row["parameters"]["spot"] for row in choices
                    if row["parameters"]["moves"][0]["to"] == familiar)
        spots.sort(key=lambda spot: spot != slug)
    spots.sort(key=lambda spot: spot.replace("_", " ") not in intention.casefold())
    selected = [row for row in choices if row["parameters"]["spot"] in spots[:4]]
    return selected, familiar


def receipts_for(store):
    read = getattr(store, "home_action_receipts", None)
    return read() if callable(read) else []


def recent_moves(store, now, *, receipts=None):
    """Last committed arrangement per object. A box is a destination, not its contents."""
    recent = {}
    for row in receipts if receipts is not None else receipts_for(store):
        stamp = parse_at(row.get("at"))
        if not stamp or not timedelta() <= now - stamp < timedelta(hours=12):
            continue
        verb = row.get("action")
        if verb in {"put_in_box", "take_from_box"}:
            recent[row.get("child_id")] = (verb, row["item_id"], None)
        elif verb in {"store_item", "retrieve_item", "discard_item", "restore_item"}:
            recent[row["item_id"]] = (verb, None, None)
        else:
            for move in row.get("moves", []):
                recent[move["item_id"]] = (verb, move["from"], move["to"])
    return recent


def reconsiders(row, recent):
    """Identify a reversal or packing up a fresh placement. Keep new uses available."""
    verb = row["action"]
    params = row.get("parameters", {})
    previous, origin, dest = recent.get(params.get("child_id", row["item_id"]), (None,) * 3)
    if verb == "retrieve_item":
        return previous == "store_item"
    if verb == "restore_item":
        return previous == "discard_item"
    if verb == "take_from_box":
        return previous == "put_in_box" and origin == row["item_id"]
    if verb == "put_in_box" and previous == "take_from_box":
        return origin == row["item_id"]
    if verb in {"store_item", "discard_item", "put_in_box"}:
        return previous in PERSONAL | {"tidy_desk", "retrieve_item", "restore_item"} or (
            previous in {"bring_to_box", "take_from_box"} and verb != "put_in_box")
    for move in params.get("moves", []):
        previous, origin, dest = recent.get(move["item_id"], (None,) * 3)
        if previous in PERSONAL | {"tidy_desk", "bring_to_box"} and dest == move["from"]:
            if verb == "tidy_desk" or (origin == move["to"] and dest != origin):
                return True
    return False


def arrangement_actions(items, locations, room, *, include_placements):
    local = {loc["id"]: loc for loc in locations if loc["scene_id"] == room.get("scene_id")}
    free = space_left(items, local)
    grouped = home_corners.grouped(items)
    actions = list(placements(items, local, room, free)) if include_placements else []
    if include_placements:
        actions.extend(furniture_surfaces.offerings(
            [item for item in items if active_item(item)], local, room))
    slots = furniture_surfaces.free_slots(i for i in items if active_item(i))
    fixtures = {i["id"]: i for i in items if furniture_surfaces.surfaces(i["state"])}
    for desk in local.values():
        if desk["slug"] != "desk":
            continue
        targets, moves, clauses = [], [], []
        for item in items:
            home = item["home_location_id"]
            if (item["location_id"] != desk["id"] or home not in local
                    or item["id"] in grouped
                    or home == desk["id"] or not movable(item)):
                continue
            move = {"item_id": item["id"], "from": desk["id"], "to": home}
            destination = local[home]["name"]
            usual = item["state"].get("usual_surface")
            if pair := furniture_surfaces.on_surface({"display": usual}):
                fixture = fixtures.get(pair[0])
                if not fixture or fixture["location_id"] != home or slots[pair] <= 0:
                    continue
                slots[pair] -= 1
                move["surface"] = usual
                destination = furniture_surfaces.surfaces(fixture["state"])[pair[1]]["name"]
            elif occupies_space(item):
                if free[home] <= 0:
                    continue
                free[home] -= 1
            targets.append(target(item))
            moves.append(move)
            clauses.append(f"{item['name']} to {destination}")
        if moves:
            actions.append(HomeAction(
                "tidy_desk", moves[0]["item_id"], desk["id"],
                "returned " + " and ".join(clauses) + " from the desk",
                tuple(targets), parameters={"moves": moves},
            ))
    return actions


def apply_arrangement(action, items, *, at=None):
    changes = []
    for move in action.parameters["moves"]:
        item = deepcopy(items[move["item_id"]])
        item["location_id"] = move["to"]
        display = move.get("surface") or action.parameters.get("surface")
        if display:
            item["state"]["display"] = display
            if display.get("surface") == "drying_hooks" and at:
                item["state"]["hung_at"] = at.isoformat()
        elif furniture_surfaces.on_surface(item["state"]):
            item["state"].pop("display")
        if action.action == "choose_home":
            if display:
                item["state"]["usual_surface"] = display
            else:
                item["state"].pop("usual_surface", None)
            item["home_location_id"] = move["to"]
        changes.append(item)
    if action.parameters.get("use_pot"):
        changes[0]["state"]["potted"] = True
        fixture = deepcopy(items[action.parameters["pot_source"]])
        fixture["state"]["home_kitchen"]["pots"] -= 1
        changes.append(fixture)
    return changes, {"moves": action.parameters["moves"]}
