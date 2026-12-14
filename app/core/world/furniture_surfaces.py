"""Named, capacity-limited surfaces on fixtures within an existing room."""
from collections import Counter

from app.core.world.home_drinks import HomeAction, _version
from app.core.world.shared_table import reserved


def surfaces(state):
    kitchen = state.get("home_kitchen") or {}
    data = state.get("home_surfaces") or (
        kitchen.get("surfaces", {}) if isinstance(kitchen, dict) else {})
    if not isinstance(data, dict):
        return {}
    return {key: spec for key, spec in data.items()
            if isinstance(spec, dict) and isinstance(spec.get("name"), str)
            and type(spec.get("capacity")) is int and spec["capacity"] > 0}


def on_surface(state):
    display = state.get("display")
    if isinstance(display, dict) and isinstance(display.get("surface"), str):
        if type(display.get("anchor_id")) is int:
            return display["anchor_id"], display["surface"]
    return None


def free_slots(items):
    """Count even reserved objects. Each fixture owns its own slots."""
    slots = Counter()
    for item in items:
        for key, spec in surfaces(item["state"]).items():
            slots[item["id"], key] += spec["capacity"]
        if pair := on_surface(item["state"]):
            slots[pair] -= 1
    return slots


def potted(item):
    return item["state"].get("potted") or item["slug"] == "lavender_pot"


def offerings(items, local, room):
    fixtures = [row for row in items if row["location_id"] in local and surfaces(row["state"])]
    if not fixtures:
        return
    free = free_slots(items)
    supply = next((i for i in fixtures if (i["state"].get("home_kitchen") or {}).get("pots")),
                  None)
    for item in items:
        state = item["state"]
        source = item["location_id"]
        home = item["home_location_id"]
        start = source or room.get("location_id")
        if (start not in local or reserved(item) or item["quantity"] <= 0
                or state.get("home_essential") or state.get("gallery")
                or surfaces(state)
                or state.get("kit_piece") or state.get("gift_wrapping")
                or state.get("soft_furnishing") or state.get("creation_schema")
                or state.get("display") and not on_surface(state)):
            continue
        plant = item["kind"] == "plant"
        if plant and not potted(item) and state.get("species") not in {
                "basil", "mint", "rosemary", "lavender", "spring_onion"}:
            continue
        if state.get("home_drawing_tools") and state.get("loan"):
            continue
        current = on_surface(state)
        usual = state.get("usual_surface")
        for fixture in fixtures:
            dest = fixture["location_id"]
            pot = plant and not potted(item)
            if pot and not supply:
                continue
            for key, spec in surfaces(fixture["state"]).items():
                allowed = spec.get("accepts", ("toy", "book", "keepsake", "decor",
                                               "vessel", "plant"))
                requires = {"coat_hooks": "coat", "shoe_rack": "shoes", "key_bowl": "keys"}
                if key in requires and state.get("care_item") != requires[key]:
                    continue
                if key in {"drying_hooks", "harvest_basket"} and not state.get("from_plant"):
                    continue
                if key == "drying_hooks" and (state.get("dried_at") or state.get("species")
                        not in {"basil_leaves", "mint_leaves", "rosemary_sprigs",
                                "lavender_sprigs"}):
                    continue
                if key == "blanket_rail" and item["slug"] != "plush_blanket":
                    continue
                if item["kind"] not in allowed:
                    continue
                if (state.get("home_vessel") or {}).get("drink") and key not in {
                        "nightstand", "side_table", "ledge", "outdoor_table", "table", "counter"}:
                    continue
                pair = fixture["id"], key
                if current != pair and free[pair] <= 0:
                    continue
                display = {"anchor_id": fixture["id"], "relation": "on", "surface": key}
                for permanent in (False, True):
                    if permanent and key in {"drying_hooks", "harvest_basket"}:
                        continue
                    if (permanent and usual == display) or (not permanent and current == pair):
                        continue
                    label = spec["name"]
                    summary = (f"chose the {label} as the usual place for {item['name']}"
                               if permanent else f"put {item['name']} on the {label} for a while")
                    targets = (_version(item), _version(fixture))
                    if pot:
                        summary = "potted and " + summary
                        if fixture is not supply:
                            targets += (_version(supply),)
                    yield HomeAction(
                        "choose_home" if permanent else "place_for_now", item["id"], start,
                        summary, targets, parameters={
                            "destination": label, "spot": key, "surface": display,
                            "use_pot": bool(pot),
                            **({"pot_source": supply["id"]} if pot else {}),
                            "moves": [{"item_id": item["id"], "from": source, "to": dest,
                                       "home_before": home,
                                       "home_after": dest if permanent else home}],
                        },
                    )
            if current and current[0] == fixture["id"]:
                yield HomeAction(
                    "clear_surface", item["id"], start,
                    f"moved {item['name']} off the {current[1]}",
                    (_version(item), _version(fixture)), parameters={
                        "moves": [{"item_id": item["id"], "from": source, "to": source}],
                    },
                )


def user_move(action):
    """The companion can set down an object, never choose Aiko's preferences or take her hand."""
    return (action.action in {"place_for_now", "clear_surface"}
            and action.parameters.get("moves", [{}])[0].get("from") is not None
            and (action.action == "clear_surface" or action.parameters.get("surface")))
