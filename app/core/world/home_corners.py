"""An intentional grouping at a real spot, independent of each item's home."""
from copy import deepcopy
from itertools import combinations

from app.core.world.home_drinks import HomeAction, _version

VERBS = {"arrange_corner", "enjoy_corner", "release_corner"}


def eligible(item):
    state = item["state"]
    return (item["kind"] in {"toy", "book", "keepsake", "decor", "art_supply", "sketchbook"}
            and not any(state.get(key) for key in ("kit_piece", "gift_wrapping", "display"))
            and not state.get("home_lifecycle"))


def companion(item, by_id):
    corner = item["state"].get("personal_corner") or {}
    other = by_id.get(corner.get("other_id"))
    if (other and item["location_id"] == corner["spot_id"] == other["location_id"]
            and eligible(item) and eligible(other)):
        return other
    return None


def grouped(items):
    by_id = {i["id"]: i for i in items}
    return {member for i in items if (other := companion(i, by_id))
            for member in (i["id"], other["id"])}


def offers(visible, places):
    by_id = {i["id"]: i for i in visible}
    taken = set()
    for item in visible:
        if not item["state"].get("personal_corner"):
            continue
        spot = item["location_id"]
        other = companion(item, by_id)
        if other:
            taken.add(spot)
            pair = f"{item['name']} and {other['name']}"
            yield HomeAction(
                "enjoy_corner", item["id"], spot,
                f"spent a quiet moment with {pair} at {places[spot]}",
                (_version(item), _version(other)), parameters={"other": other["name"],
                                                               "other_id": other["id"]},
            )
        yield HomeAction("release_corner", item["id"], spot,
                         f"let go of the arrangement with {item['name']}",
                         (_version(item),), parameters={"spot": places[spot]})
    for spot, name in places.items():
        if spot in taken:
            continue
        members = [i for i in visible if i["location_id"] == spot and eligible(i)
                   and not i["state"].get("personal_corner")]
        for item, other in combinations(members, 2):
            yield HomeAction("arrange_corner", item["id"], spot,
                             f"grouped {item['name']} and {other['name']} at {name}",
                             (_version(item), _version(other)), parameters={
                                 "other_id": other["id"], "other": other["name"], "spot": name,
                             })


def apply(action, target):
    item = deepcopy(target)
    state = item["state"]
    if action.action == "release_corner":
        state.pop("personal_corner")
    elif action.action == "arrange_corner":
        state["personal_corner"] = {"spot_id": action.location_id,
                                    "other_id": action.parameters["other_id"]}
    return [item], {"corner": {"spot_id": action.location_id, **action.parameters}}
