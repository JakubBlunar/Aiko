"""Short factual histories stay on the possession. No generated memories or motives."""
from datetime import timedelta

from app.core.infra import timephrase

LIMIT = 8
PURPOSES = ("comfort", "easy reach", "display", "clear space", "keep together", "experiment")
ARRANGING = {"place_for_now", "choose_home", "move_furniture"}
TRACKED = {
    "place_for_now", "choose_home", "tidy_desk", "bring_to_box",
    "move_furniture", "sit_down", "read_in_seat",
    "rest_with_item", "display_memento", "frame_print", "clear_display",
    "keep_item", "retrieve_item", "store_item", "set_out_pencils", "read_passage",
    "prepare_drink", "sip_drink", "add_mint", "make_bookmark", "press_sprig",
    "arrange_sprig", "arrange_corner", "enjoy_corner", "release_corner", "reuse_wrapping",
    "stretch_on_mat", "new_sketch", "revise_sketch", "set_atmosphere",
}


def record(action, changes, locations, now, *, actor, purpose=None):
    """Only the physical target earns a milestone. A ledger is not a second favorite."""
    if action.action not in TRACKED:
        return
    names = {loc["id"]: loc["name"] for loc in locations}
    for item in changes:
        if action.item_id != item["id"] and action.action != "tidy_desk":
            continue
        state = item["state"]
        event = {"action": action.action, "at": now.isoformat(), "actor": actor}
        spot = action.parameters.get("destination") or names.get(item["location_id"])
        if spot and action.action != "store_item":
            event["spot"] = spot
        if actor == "aiko" and action.action in ARRANGING and purpose in PURPOSES:
            event["purpose"] = purpose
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
        purpose = row.get("purpose")
        aim = " for " + purpose if purpose in PURPOSES else ""
        lines.append(verb + where + aim + " (" + age + ")")
    return lines[-3:]


USE = {
    "rest_with_item": "rested with it", "read_passage": "read from it",
    "sip_drink": "drank from it", "stretch_on_mat": "stretched on it",
    "read_in_seat": "read from it", "sit_down": "sat in it",
    "new_sketch": "drew in it", "revise_sketch": "edited a sketch in it",
    "enjoy_corner": "spent time with it", "frame_print": "displayed a print in it",
}


def comparison(item, now):
    """Report one choice and later use of this very item, never a guessed outcome."""
    origin = item.state.get("home_origin") or {}
    start = timephrase.parse_iso(origin.get("acquired_at"))
    decision = "acquired it" if start and start <= now else ""
    uses = []
    for row in events(item.state):
        at = timephrase.parse_iso(row["at"])
        if at > now:
            continue
        if row["action"] in ARRANGING:
            decision = ""
            uses = []
            if row.get("actor") == "aiko" and row.get("spot"):
                decision = ("tried it at " if row["action"] == "place_for_now" else
                            "chose a home at ") + row["spot"]
                if row.get("purpose") in PURPOSES:
                    decision += " for " + row["purpose"]
                start = at
        elif (decision and at > start and row.get("actor") == "aiko"
              and now - at <= timedelta(days=14)
              and row["action"] in USE and row.get("spot")):
            uses.append(USE[row["action"]] + " at " + row["spot"] + " (" +
                        timephrase.humanize_past(row["at"], now) + ")")
    if not uses:
        return None
    return {"item": item.name, "decision": decision,
            "when": timephrase.humanize_past(start.isoformat(), now), "later_use": uses[-2:]}


def offer(menu, possessions, intention, now):
    """At most one comparison, and only on an option the model can actually choose."""
    candidates = [row for row in menu.values() if row["action"] in (
        "place_for_now", "choose_home", "keep_item", "store_item", "rest_with_item")]
    candidates.sort(key=lambda r: r["item"].casefold() not in intention.casefold())
    for row in candidates:
        item = possessions.get(row.get("item_id"))
        if item and (evidence := comparison(item, now)):
            return row, evidence
    return None, None
