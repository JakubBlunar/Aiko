"""Optional, deliberate household choices. Never add a random fallback for these."""
from copy import deepcopy

from app.core.world import home_atmosphere, home_collections, home_corners, home_crafts
from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.home_prints import print_rack_view
from app.core.world.room_arrangement import movable

GALLERY = {"frame_print", "display_memento", "clear_display"}
VERBS = (GALLERY | home_atmosphere.VERBS | home_corners.VERBS | home_crafts.VERBS
         | home_collections.VERBS | {"leave_note"})


def actions(items, local, now):
    visible = [item for item in items if item["location_id"] in local]
    return [*gallery(visible, now), *home_atmosphere.offers(visible),
            *home_corners.offers(visible, local)]


def gallery(visible, now):
    # The folio keeps the edition record while the print is on display.
    prints = {}
    occupied = set()
    for item in visible:
        state = item["state"]
        if print_rack_view(item, now):
            for row in state["home_print_rack"]["prints"]:
                signed = parse_at(row.get("signed_at"))
                if signed and parse_at(row["ready_at"]) <= signed <= now:
                    prints[row["source_sha256"]] = (item, row)
        if current := state.get("gallery"):
            occupied.add(current.get("source_sha256"))
            yield HomeAction("clear_display", item["id"], item["location_id"],
                             f"took {current['title']} off display", (_version(item),),
                             parameters={"previous": current})
    for item in visible:
        state = item["state"]
        if state.get("home_frame") or state.get("home_origin", {}).get("product") == "frame":
            for digest, (rack, row) in prints.items():
                if digest in occupied:
                    continue
                piece = {**row, "rack_id": rack["id"]}
                label = f"{row['title']} (revision {row['revision']})"
                previous = state.get("gallery")
                change = f" in place of {previous['title']}" if previous else ""
                yield HomeAction("frame_print", item["id"], item["location_id"],
                                 f"framed {label}{change} in the {item['name']}",
                                 (_version(item), _version(rack)), parameters={"piece": piece})
        elif (item["kind"] == "keepsake" or state.get("personal_card")) and movable(item):
            yield HomeAction("display_memento", item["id"], item["location_id"],
                             f"put {item['name']} on display", (_version(item),),
                             parameters={"piece": {"title": item["name"], "item_id": item["id"]}})


def apply(action, items, now):
    item = deepcopy(next(i for i in items if i["id"] == action.item_id))
    if action.action in home_corners.VERBS:
        return home_corners.apply(action, item)
    if action.action in home_atmosphere.VERBS:
        return home_atmosphere.apply(action, item)
    state = item["state"]
    previous = state.pop("gallery", None)
    if piece := action.parameters.get("piece"):
        state["gallery"] = {**piece, "displayed_at": now.isoformat()}
    return [item], {"gallery": {"before": previous, "after": state.get("gallery")}}


def entry(choice, row):
    if row["action"] in home_collections.VERBS:
        params = row["parameters"]
        return {"choice": choice, "action": row["action"], "box": row["item"],
                "collection": params.get("collection_name"),
                "members": [m["name"][:60] for m in params["members"]],
                "result": row["summary"]}
    if row["action"] == "leave_note":
        return {"choice": choice, "action": row["action"], "item": row["item"],
                "writing_preview": row["parameters"]["preview"], "result": row["summary"]}
    if row["action"] in home_atmosphere.VERBS:
        return {"choice": choice, "action": row["action"], "item": row["item"],
                "current": row["parameters"]["before"], "result": row["summary"]}
    return {"choice": choice, "action": row["action"], "item": row["item"],
            "location_id": row["location_id"], "result": row["summary"]}


def menu(families, intention, rng):
    """Bound the combined cost. Prefer relevant options, never execute a match."""
    pool = [row for key in sorted(VERBS) for row in families.pop(key, [])]
    if not pool:
        return []
    aim = intention.casefold()
    rng.shuffle(pool)

    def relevance(row):
        params = row["parameters"]
        labels = (row["item"], params.get("piece", {}).get("title"), params.get("fixture"),
                  params.get("other"), params.get("spot"), params.get("material"),
                  params.get("collection_name"))
        return sum(len(name) for name in set(labels) if name and name.casefold() in aim)

    pool.sort(key=relevance, reverse=True)
    return pool[:4]
