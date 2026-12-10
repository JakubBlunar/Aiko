"""Short-lived, optional directions carried by the existing away journal."""
from datetime import timedelta
import json

from app.core.infra import timephrase
from app.core.world.home_sketches import sketchbook_state
from app.core.world.pursuit_activities import ACTIVITY_BY_KEY


def directions(menu, supported, can_write):
    """Names, never executable tokens. A later plan must resolve a fresh capability."""
    offered = set(supported)
    if can_write:
        offered.add("writing")
    offered.update(row["action"] for row in menu.values()
                   if row["action"] in {"new_sketch", "revise_sketch", "hang_print",
                                        "sign_print", "offer_gift", "offer_drink"})
    return sorted(offered)


def selected_direction(blob, options):
    value = blob.get("next_interest")
    return value if isinstance(value, str) and value in [*options, "release"] else ""


def record(entry, direction, effects, choice):
    if direction == "release":
        entry["next_interest"] = {"direction": "release"}
    elif direction and effects and not entry.get("keys"):
        source = effects[0]
        if type(source.get("item_id")) is int and not source.get("already_applied"):
            entry["next_interest"] = {"direction": direction, "source": source["item_id"]}
            if source.get("drawing_sha256"):
                entry["next_interest"]["drawing"] = source["drawing_sha256"]
    if (choice and choice.get("key") in ACTIVITY_BY_KEY and choice.get("run_id")
            and choice.get("alternatives") and choice.get("completion_event_id")):
        entry["free_choice"] = {"run": choice["run_id"], "key": choice["key"],
                                "alternatives": choice["alternatives"]}


def inspiration(journal, items, now, options):
    """Re-read the source. Never turn a plan, obligation or repeated prompt into taste."""
    available = {item.id: item for item in items}
    runs = {}
    considered = False
    hints = []
    later = set()
    for row in reversed(journal[-8:]):
        at = timephrase.parse_iso(row.get("at"))
        if not at or not timedelta(0) <= now - at <= timedelta(days=7):
            continue
        idea = row.get("next_interest")
        if not considered and isinstance(idea, dict) and not row.get("interrupted"):
            considered = True
            source = idea.get("source")
            item = available.get(source) if type(source) is int else None
            direction = idea.get("direction")
            title = ""
            if digest := idea.get("drawing"):
                book = sketchbook_state(item) or {}
                match = next((p["revisions"][-1] for p in book.get("pages", [])
                              if p["revisions"][-1].get("sha256") == digest), None)
                if match:
                    title = " " + json.dumps(match["title"][:80])
                else:
                    item = None
            if item and direction in options and direction not in later:
                # The earlier action can inspire a different medium. It cannot
                # prove that a new artifact, motive or promise already exists.
                age = timephrase.humanize_past(at.isoformat(), now)
                hints.append(
                    f"After {row.get('activity')}{title} with {json.dumps(item.name[:80])} "
                    f"({age}) you considered {direction}. "
                    "You can pick that thread up, change it or drop it. Nothing is owed.")
        if not row.get("interrupted"):
            later.add(str(row.get("activity")))
        free = row.get("free_choice")
        if (isinstance(free, dict) and isinstance(free.get("run"), str)
                and isinstance(free.get("key"), str) and free["key"] in ACTIVITY_BY_KEY
                and free.get("key") == row.get("key") and isinstance(free.get("alternatives"), list)
                and free["alternatives"] and not row.get("interrupted")):
            runs[free["run"]] = ACTIVITY_BY_KEY[free["key"]]
    if runs:
        values = list(runs.values())
        if values.count(values[0]) >= 3 and journal[-1].get("free_choice"):
            hints.append(f"You chose {values[0]} on {values.count(values[0])} separate occasions "
                         "with alternatives. Consider what, if anything, draws you back. "
                         "Repetition alone doesn't establish enjoyment.")
    return " ".join(hints)
