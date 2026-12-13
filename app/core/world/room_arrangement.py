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
            and not state.get("home_vessel", {}).get("drink")
            and not state.get("box", {}).get("open"))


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


def arrangement_actions(items, locations, room):
    local = {loc["id"]: loc for loc in locations if loc["scene_id"] == room.get("scene_id")}
    free = space_left(items, local)
    actions = []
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
        changes.append(item)
    return changes, {"moves": action.parameters["moves"]}
