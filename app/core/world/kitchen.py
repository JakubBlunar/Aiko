"""Add the kitchen in place. The existing location is still the drink and harvest hub."""
from copy import deepcopy
from datetime import timedelta
import json

from app.core.infra import timephrase
from app.core.world.home_drinks import HomeAction, _version, parse_at

DESCRIPTION = ("A kitchen with a wide windowsill above the sink, a work counter, "
               "a cupboard and a small table with a stool.")
FIXTURES = ("kitchen_sink", "kitchen_cupboard")


def install(conn, *, renovation):
    """Inside the household write lock. Preserve custom labels and individual possessions."""
    room = conn.execute(
        "SELECT l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
        "WHERE s.origin='builtin' AND l.slug='kitchenette' LIMIT 1"
    ).fetchone()
    if not room:
        return False
    spot = room[0]
    existing = {slug for slug, in conn.execute(
        "SELECT slug FROM world_items WHERE location_id=? AND given_by='household' "
        "AND json_extract(state_json,'$.kitchen_fixture')=1", (spot,))}
    if set(FIXTURES) <= existing:
        return False
    conn.execute(
        "UPDATE world_locations SET name=CASE WHEN name='the kitchenette' THEN 'the kitchen' "
        "ELSE name END, description=CASE WHEN description=? THEN ? ELSE description END WHERE id=?",
        ("a tiny corner with a kettle, mugs, and a cookie jar", DESCRIPTION, spot),
    )
    at = timephrase.utcnow().isoformat()
    kitchen = {
        "surfaces": {
            "windowsill": {"name": "kitchen windowsill above the sink", "capacity": 3},
            "counter": {"name": "kitchen counter", "capacity": 3},
            "table": {"name": "kitchen table", "capacity": 2},
        },
        "pots": 2, "installed_at": at, "renovation": renovation,
    }
    for slug, name, kind, description, state in (
        ("kitchen_sink", "kitchen sink", "furniture", DESCRIPTION, {"home_kitchen": kitchen}),
        ("kitchen_cupboard", "kitchen cupboard", "container",
         "A fitted cupboard for small belongings.", {"box": {"open": False}}),
    ):
        if slug in existing:
            continue
        state.update(home_essential=True, kitchen_fixture=True)
        conn.execute(
            "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
            "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
            "VALUES (?,?,?,?,0,1,?,?,?,'household',?,?)",
            (slug, name, description, kind, spot, spot, json.dumps(state), at, at),
        )
    return True


CARE = {"fill_watering_can", "water_pot", "rinse_harvest", "wipe_counter"}


PAUSES = {"look_out_window": "looked out of the kitchen window above the sink",
          "sit_at_table": "sat for a while at the kitchen table"}
VERBS = CARE | PAUSES.keys() | {"explore_kitchen"}
DISCOVERY = "noticed the renovated kitchen with a wide windowsill above the sink"


def pending(state):
    return state.get("renovation") and not state.get("noticed_at")


def notice(items, changes, spot, at):
    """Use the post-action fixture if this visit also used a pot or counter."""
    fixture = sink_in(changes, {spot})
    sink = fixture or sink_in(items, {spot})
    if not sink or not pending(sink["state"]["home_kitchen"]):
        return None
    if not fixture:
        sink = deepcopy(sink)
        changes.append(sink)
    sink["state"]["home_kitchen"]["noticed_at"] = at.isoformat()
    return DISCOVERY


def sink_in(items, local):
    return next((i for i in items if i["location_id"] in local
                 and i["slug"] == "kitchen_sink" and i["state"].get("home_kitchen")), None)


def actions(items, local, room, at):
    sink = sink_in(items, local)
    if not sink:
        return
    spot = sink["location_id"]
    state = sink["state"]["home_kitchen"]
    fixture = _version(sink)
    if pending(state):
        yield HomeAction("explore_kitchen", sink["id"], spot,
                         "took a look around the changed kitchen", (fixture,))
    for verb, summary in PAUSES.items():
        yield HomeAction(verb, sink["id"], spot, summary, (fixture,),
                         parameters={"last_observed": state.get(verb)})
    if state.get("counter_used_at"):
        yield HomeAction("wipe_counter", sink["id"], spot,
                         "wiped down the kitchen counter", (fixture,))
    for item in items:
        where = item["location_id"] or room.get("location_id")
        if where not in local:
            continue
        data = item["state"]
        if (item["kind"] == "food" and data.get("from_plant")
                and item["location_id"] in (None, spot)
                and data.get("rinsed_harvest") != data.get("harvested_at")):
            yield HomeAction("rinse_harvest", item["id"], spot,
                             f"rinsed {item['name']} at the kitchen sink",
                             (_version(item), fixture))
        if item["slug"] != "watering_can" or item["kind"] != "gadget":
            continue
        if not data.get("can_full"):
            yield HomeAction("fill_watering_can", item["id"], where,
                             "filled the watering can and left it by the kitchen sink",
                             (_version(item), fixture), parameters={"destination_id": spot})
        elif where == spot:
            for plant in items:
                if plant["location_id"] != spot or plant["kind"] != "plant":
                    continue
                last = parse_at(plant["state"].get("last_watered_at"))
                if last and at - last < timedelta(hours=12):
                    continue
                yield HomeAction("water_pot", plant["id"], spot,
                                 f"watered {plant['name']} with the full can",
                                 (_version(plant), _version(item), fixture),
                                 parameters={"can_id": item["id"]})


def apply(action, items, at):
    item = deepcopy(items[action.item_id])
    data = item["state"]
    if action.action in PAUSES:
        data["home_kitchen"][action.action] = at.isoformat()
    elif action.action == "fill_watering_can":
        item["location_id"] = action.parameters["destination_id"]
        data["can_full"] = True
    elif action.action == "water_pot":
        can = deepcopy(items[action.parameters["can_id"]])
        can["state"]["can_full"] = False
        data.update(last_watered_at=at.isoformat(), days_dry=0, last_watered_by="aiko")
        return [item, can]
    elif action.action == "wipe_counter":
        data["home_kitchen"].pop("counter_used_at")
    elif action.action == "rinse_harvest":
        data["rinsed_harvest"] = data["harvested_at"]
    return [item]


def menu(families, intention, rng):
    """Offer one break and one useful task at most, regardless of inventory size."""
    options = families.pop("explore_kitchen", [])[:1]
    for verbs in (PAUSES, CARE):
        pool = [row for verb in sorted(verbs) for row in families.pop(verb, [])]
        if pool:
            words = set(intention.casefold().split())
            focused = [row for row in pool if any(word in words for word in
                       row["summary"].casefold().split() if len(word) >= 5)]
            options.append(rng.choice(focused or pool))
    return options


def context(items, *, include_supplies=True):
    from app.core.world.furniture_surfaces import on_surface, surfaces

    sink = next((i for i in items if i.slug == "kitchen_sink" and i.state.get("home_kitchen")),
                None)
    if not sink:
        return ""
    spots = []
    for key, spec in surfaces(sink.state).items():
        contents = [i.name for i in items if i.location_id == sink.location_id
                    and on_surface(i.state) == (sink.id, key)]
        spots.append(f"{spec['name']}: " + (", ".join(contents) or "clear"))
    pots = sink.state["home_kitchen"]["pots"]
    info = sink.state["home_kitchen"]
    change = ("The kitchen has changed. Exploring is optional. " if pending(info) else "")
    supply = f" Empty herb pots available: {pots}." if include_supplies else ""
    return (change + "Kitchen layout. " + "; ".join(spots)
            + "." + supply + " Use only offered actions to change it.")
