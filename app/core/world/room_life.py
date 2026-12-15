"""Room activities use the same state-bound household tokens as chat and idle life."""
from copy import deepcopy
from datetime import timedelta
import re

from app.core.world import rooms, studio
from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.room_evolution import available_book_step, can_read

VERBS = studio.VERBS | {
    "carry_basket", "label_plant", "collect_dried", "check_outgoing", "check_mirror",
    "feature_book", "pause_by_window", "roll_mat", "unroll_mat",
    "sit_down", "read_in_seat", "move_furniture", "make_bed", "turn_down_bed",
}


def seat(item):
    return item["state"].get("seat") or (
        item["kind"] == "furniture" and "armchair" in item["name"].casefold())


def offer(item, verb, summary, *others, **params):
    return HomeAction(verb, item["id"], item["location_id"], summary,
                      tuple(_version(i) for i in (item, *others)), parameters=params)


def offers(items, local, places, at):
    visible = [i for i in items if i["location_id"] in local and i["quantity"] > 0]
    anchors = {i["location_id"] for i in visible if i["state"].get("home_area")}
    if not anchors:
        return
    yield from studio.offers(visible)
    books = [i for i in visible if i["kind"] == "book" and can_read(i["state"])]
    for item in visible:
        state = item["state"]
        spot = item["location_id"]
        if item["slug"] == "hall_console" and state.get("home_area"):
            waiting = [i for i in visible if i["location_id"] == spot and
                       (i["state"].get("display") or {}).get("surface") == "outgoing"]
            if waiting:
                names = ", ".join(i["name"] for i in waiting)
                yield offer(item, "check_outgoing", f"checked the outgoing shelf with {names}",
                            *waiting, last_observed=state.get("checked_at"))
        if item["slug"] == "hall_mirror" and state.get("home_fixture"):
            yield offer(item, "check_mirror", "paused at the mirror in the hall",
                        last_observed=state.get("checked_at"))
        if item["slug"] == "harvest_basket" and state.get("home_fixture"):
            others = [i for i in visible if
                      (i["state"].get("display") or {}).get("anchor_id") == item["id"]]
            for dest, slug in local.items():
                if dest != spot and slug in {"garden", "kitchenette"}:
                    text = ", ".join(i["name"] for i in others) or "nothing"
                    yield offer(item, "carry_basket",
                                f"carried the harvest basket with {text} to {places[dest]}",
                                *others, contents=[i["id"] for i in others],
                                destination_id=dest, last_arranged=state.get("moved_at"))
        if item["kind"] == "plant" and state.get("species") and not state.get("garden_marker"):
            marker = f"{state['species']} #{item['id']}"
            yield offer(item, "label_plant", f"marked the plant as {marker}", marker=marker)
        if (state.get("display") or {}).get("surface") == "drying_hooks":
            hung = parse_at(state.get("hung_at"))
            if hung and at - hung >= timedelta(hours=12):
                yield offer(item, "collect_dried",
                            f"took {item['name']} off the hooks after drying")
        if mat := state.get("home_stretch_mat"):
            if local[spot] == "mirror_corner":
                if mat.get("rolled"):
                    yield offer(item, "unroll_mat", "unrolled the mat beside the mirror")
                else:
                    yield offer(item, "roll_mat", "rolled up the mat and put it on its rack")
        if item["slug"] == "window_ledge" and state.get("home_area"):
            yield offer(item, "pause_by_window", "settled on the cushions beside the window",
                        last_observed=state.get("sat_at"))
        if item["slug"] == "nightstand" and state.get("home_area"):
            if state.get("made"):
                yield offer(item, "turn_down_bed", "turned down the duvet for later")
            else:
                yield offer(item, "make_bed", "made the bed and straightened the duvet")
        if item["slug"] == "library_shelves" and state.get("home_area"):
            for book in visible:
                display = book["state"].get("display") or {}
                if (display.get("surface") == "book_row" and display.get("anchor_id") == item["id"]
                        and not display.get("face_out")):
                    yield offer(book, "feature_book", f"turned {book['name']} face out between "
                                "the bookends", item)
        if not seat(item):
            continue
        name = item["name"]
        yield offer(item, "sit_down", f"settled into the {name} at {places[spot]}",
                    last_observed=state.get("sat_at"))
        for book in books:
            yield offer(book, "read_in_seat", f"read a passage of {book['name']} in the {name}",
                        item, seat_id=item["id"], destination_id=spot, destination=places[spot])
        spots = state.get("furniture_spots", rooms.SEAT_SPOTS)
        for dest, slug in local.items():
            if dest != spot and slug in spots:
                yield offer(item, "move_furniture", f"moved the {name} to {places[dest]}",
                            destination_id=dest, destination=places[dest], spot=slug,
                            last_arranged=state.get("rearranged_at"))


def apply(action, items, at, *, passage=None):
    target = deepcopy(items[action.item_id])
    state = target["state"]
    params = action.parameters
    stamp = at.isoformat()
    if action.action in studio.VERBS:
        return studio.apply(action, target, at)
    if action.action == "carry_basket":
        contents = [deepcopy(items[key]) for key in params["contents"]]
        for row in [target, *contents]:
            row["location_id"] = params["destination_id"]
        state["moved_at"] = stamp
        return [target, *contents], {"contents_moved": params["contents"]}
    if action.action in {"check_outgoing", "check_mirror"}:
        state["checked_at"] = stamp
    elif action.action == "label_plant":
        state["garden_marker"] = params["marker"]
    elif action.action == "collect_dried":
        state.pop("display")
        state["dried_at"] = stamp
    elif action.action in {"roll_mat", "unroll_mat"}:
        state["home_stretch_mat"]["rolled"] = action.action == "roll_mat"
    elif action.action == "feature_book":
        state["display"]["face_out"] = True
    elif action.action in {"sit_down", "pause_by_window"}:
        state["sat_at"] = stamp
    elif action.action == "read_in_seat":
        chair = deepcopy(items[params["seat_id"]])
        chair["state"]["sat_at"] = stamp
        step = available_book_step(state, passage)
        if not step:
            raise ValueError("No readable passage.")
        state = step[0]
        state["last_read_at"] = stamp
        state.pop("display", None)
        target.update(state=state, location_id=chair["location_id"])
        return [target, chair], {"passage": state["last_read_excerpt"], "seat_id": chair["id"]}
    elif action.action == "move_furniture":
        target["location_id"] = target["home_location_id"] = params["destination_id"]
        state["rearranged_at"] = stamp
    elif action.action in {"make_bed", "turn_down_bed"}:
        state.update(made=action.action == "make_bed", bedding_at=stamp)
    else:
        raise ValueError("Unknown room action")
    return [target], {}


def menu(families, intention, rng):
    """Sample by activity family so a new chair never multiplies reading pressure."""
    options = []
    terms = set(re.findall(r"[a-z]{4,}", intention.lower()))

    def match(row):
        return len(terms.intersection(re.findall(r"[a-z]{4,}", row["summary"].lower())))

    seats = families.get("sit_down", []) + families.get("read_in_seat", [])
    for verb in sorted(VERBS):
        rows = families.pop(verb, [])
        if rows:
            rng.shuffle(rows)
            options.append(max(rows, key=match))
    rng.shuffle(options)
    options.sort(key=match, reverse=True)
    if options and options[0]["action"] in {"sit_down", "read_in_seat"}:
        first = options[0]
        other = [row for row in seats if row["action"] == first["action"] and row != first
                 and (first["action"] == "sit_down" or row["item_id"] == first["item_id"])]
        if other:
            options.insert(1, rng.choice(other))
    return options[:3]
