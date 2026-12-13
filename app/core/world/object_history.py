"""Short factual histories stay on the possession. No generated memories or motives."""
from app.core.infra import timephrase

LIMIT = 8
TRACKED = {
    "place_for_now", "choose_home", "tidy_desk", "bring_to_box",
    "rest_with_item", "display_memento", "frame_print", "clear_display",
    "keep_item", "retrieve_item", "store_item", "set_out_pencils", "read_passage",
    "prepare_drink", "sip_drink", "add_mint", "make_bookmark", "press_sprig",
    "arrange_sprig", "arrange_corner", "enjoy_corner", "release_corner", "reuse_wrapping",
    "stretch_on_mat", "new_sketch", "revise_sketch", "set_atmosphere",
}


def record(action, changes, locations, now, *, actor):
    """Only the physical target earns a milestone. A ledger is not a second favorite."""
    if action.action not in TRACKED:
        return
    names = {loc["id"]: loc["name"] for loc in locations}
    for item in changes:
        if action.item_id != item["id"] and action.action != "tidy_desk":
            continue
        state = item["state"]
        event = {"action": action.action, "at": now.isoformat(), "actor": actor}
        spot = names.get(item["location_id"])
        if spot and action.action != "store_item":
            event["spot"] = spot
        if action.action == "set_atmosphere":
            event["setting"] = action.parameters["after"]
        if action.action == "frame_print":
            event["edition"] = action.parameters["piece"]["source_sha256"]
        previous = events(state)
        state["object_history"] = [*previous, event][-LIMIT:]


def events(state):
    rows = state.get("object_history")
    if not isinstance(rows, list):
        return []
    return [row for row in rows[-LIMIT:] if isinstance(row, dict)
            and isinstance(row.get("action"), str) and row["action"] in TRACKED
            and isinstance(row.get("at"), str) and timephrase.parse_iso(row["at"])]


def context(item, now):
    """Compact evidence for a visible choice. No invented cause or implied preference."""
    lines = []
    for row in events(item.state):
        if row.get("actor") != "aiko" or timephrase.parse_iso(row["at"]) > now:
            continue
        where = " at " + row["spot"] if row.get("spot") else ""
        age = timephrase.humanize_past(row["at"], now)
        verb = {"rest_with_item": "rested with it", "read_passage": "read from it",
                "display_memento": "displayed it", "enjoy_corner": "spent time with it",
                "place_for_now": "tried it", "choose_home": "chose its home",
                "sip_drink": "drank from it"}.get(row["action"], row["action"].replace("_", " "))
        lines.append(verb + where + " (" + age + ")")
    return lines[-3:]
