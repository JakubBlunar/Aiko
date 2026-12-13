"""Room changes proposed and rechecked inside the household transaction."""
from collections import Counter
from copy import deepcopy

from app.core.world.carry import is_portable
from app.core.world.home_belongings import active_item, occupies_space, organizer, pending_orders
from app.core.world.home_drinks import HomeAction, _version
from app.core.world.shared_table import reserved


def movable(item):
    state = item["state"]
    return (active_item(item) and is_portable(item["kind"]) and not reserved(item)
            and not any(state.get(key) for key in (
                "home_essential", "kit_piece", "display", "home_drawing_tools",
                "home_sketchbook", "gift_wrapping"))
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
        if (spot not in local or home not in local or not movable(item)
                or item["kind"] not in {"toy", "book", "keepsake", "container"}
                or item["state"].get("creation_schema")):
            continue
        version = target(item)
        for dest, loc in local.items():
            if loc["slug"] not in SURFACES or (dest != source and free[dest] <= 0):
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


def placement_menu(families, intention, rng):
    """One possession and a few paired destinations, without weighting by product count."""
    by_item = {}
    for verb in sorted(PERSONAL):
        for row in families.pop(verb, []):
            by_item.setdefault(row["item_id"], []).append(row)
    if not by_item:
        return []
    named = [rows for rows in by_item.values() if rows[0]["item"].casefold()
             in intention.casefold()]
    choices = rng.choice(named or list(by_item.values()))
    spots = list(dict.fromkeys(row["parameters"]["spot"] for row in choices))
    rng.shuffle(spots)
    spots.sort(key=lambda spot: spot.replace("_", " ") not in intention.casefold())
    return [row for row in choices if row["parameters"]["spot"] in spots[:4]]


def arrangement_actions(items, locations, room, *, include_placements):
    local = {loc["id"]: loc for loc in locations if loc["scene_id"] == room.get("scene_id")}
    free = space_left(items, local)
    actions = list(placements(items, local, room, free)) if include_placements else []
    for desk in local.values():
        if desk["slug"] != "desk":
            continue
        targets, moves, clauses = [], [], []
        for item in items:
            home = item["home_location_id"]
            if (item["location_id"] != desk["id"] or home not in local
                    or home == desk["id"] or not movable(item)):
                continue
            if occupies_space(item):
                if free[home] <= 0:
                    continue
                free[home] -= 1
            targets.append(target(item))
            moves.append({"item_id": item["id"], "from": desk["id"], "to": home})
            clauses.append(f"{item['name']} to {local[home]['name']}")
        if moves:
            actions.append(HomeAction(
                "tidy_desk", moves[0]["item_id"], desk["id"],
                "returned " + " and ".join(clauses) + " from the desk",
                tuple(targets), parameters={"moves": moves},
            ))
    return actions


def apply_arrangement(action, items):
    changes = []
    for move in action.parameters["moves"]:
        item = deepcopy(items[move["item_id"]])
        item["location_id"] = move["to"]
        if action.action == "choose_home":
            item["home_location_id"] = move["to"]
        changes.append(item)
    return changes, {"moves": action.parameters["moves"]}
