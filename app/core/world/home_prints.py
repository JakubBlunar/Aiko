"""A single drying clip and a small folio of signed impressions."""
from copy import deepcopy
from datetime import timedelta

from app.core.infra import timephrase
from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.home_sketches import sketchbook_state

PRINT_ACTIONS = {"hang_print", "sign_print"}
DRYING_TIME = timedelta(hours=2)
FOLIO_CAPACITY = 16


def print_rack_view(item, now=None):
    state = item["state"] if isinstance(item, dict) else item.state
    rack = state.get("home_print_rack")
    if not isinstance(rack, dict) or rack.get("schema") != 1:
        return None
    prints = rack.get("prints")
    if not isinstance(prints, list) or len(prints) > FOLIO_CAPACITY:
        return None
    if not prints:
        return {"stage": "empty", "print_count": 0}
    for row in prints:
        if (not isinstance(row, dict) or not isinstance(row.get("title"), str)
                or not parse_at(row.get("ready_at")) or not parse_at(row.get("hung_at"))
                or not isinstance(row.get("source_sha256"), str)):
            return None
    latest = prints[-1]
    if latest.get("signed_at"):
        stage = "signed"
    elif (now or timephrase.utcnow()) >= parse_at(latest["ready_at"]):
        stage = "dry_unsigned"
    else:
        stage = "wet"
    return {"stage": stage, "print_count": len(prints), "latest": latest}


def print_actions(items, locations, room, now):
    local = {loc["id"] for loc in locations if loc["scene_id"] == room.get("scene_id")}
    actions = []
    for rack in items:
        spot = rack["location_id"]
        if spot not in local or not (view := print_rack_view(rack, now)):
            continue
        target = (_version(rack),)
        if view["stage"] == "dry_unsigned":
            title = view["latest"]["title"]
            actions.append(HomeAction("sign_print", rack["id"], spot,
                                      f"signed my dry print of {title}", target))
        if view["stage"] not in {"empty", "signed"} or view["print_count"] >= FOLIO_CAPACITY:
            continue
        prints = rack["state"]["home_print_rack"]["prints"]
        for item in items:
            if item["location_id"] not in (None, spot) or not (book := sketchbook_state(item)):
                continue
            for page in book["pages"]:
                rev = page["revisions"][-1]
                digest = rev.get("sha256")
                if not digest or any(row["source_sha256"] == digest for row in prints):
                    continue
                source = {"book_id": item["id"], "page_id": page["id"],
                          "revision": len(page["revisions"]), "source_sha256": digest,
                          "title": rev["title"]}
                actions.append(HomeAction("hang_print", rack["id"], spot,
                                          f"hung a wet print of {rev['title']} on the rack",
                                          target, parameters=source))
    return actions


def apply_print_action(action, items, now, *, by_aiko=False):
    rack = deepcopy(items[action.item_id])
    prints = rack["state"]["home_print_rack"]["prints"]
    if action.action == "hang_print":
        prints.append({**action.parameters, "hung_at": now.isoformat(),
                       "hung_by": "aiko" if by_aiko else "unknown",
                       "ready_at": (now + DRYING_TIME).isoformat(), "signed_at": None})
    else:
        prints[-1]["signed_at"] = now.isoformat()
        prints[-1]["signed_by"] = "aiko" if by_aiko else "unknown"
    return [rack], {"print": dict(prints[-1])}
