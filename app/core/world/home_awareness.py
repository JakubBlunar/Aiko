"""Small read-only views of the home. Rendering is never a visit."""
import re
from dataclasses import dataclass
from datetime import datetime

from app.core.infra import timephrase
from app.core.world import kitchen, rooms
from app.core.world.scene import ORIGIN_BUILTIN


def mentions(text, name):
    return bool(name and re.search(r"\b" + re.escape(name) + r"\b", text, re.I))


@dataclass(frozen=True)
class Change:
    area: str
    detail: str
    installed: datetime
    noticed: datetime | None
    location_id: int


def changes(items):
    """The household anchors survive restarts, journal rotation and unrelated activity."""
    now = timephrase.utcnow()
    for item in items:
        if item.given_by != "household" or item.location_id != item.home_location_id:
            continue
        if item.slug == "kitchen_sink":
            state = item.state.get("home_kitchen")
            label, detail = "Kitchen", kitchen.DISCOVERY.removeprefix("noticed ")
        else:
            state = item.state.get("home_area")
            if not isinstance(state, dict) or state.get("slug") not in rooms.ROOMS:
                continue
            label, detail = state["label"], state["description"]
        if not isinstance(state, dict) or not state.get("renovation"):
            continue
        installed = timephrase.parse_iso(state.get("installed_at"))
        noticed = timephrase.parse_iso(state.get("noticed_at"))
        if not installed or installed > now or (state.get("noticed_at") and (
                not noticed or not installed <= noticed <= now)):
            continue
        yield Change(label, detail, installed, noticed, item.location_id)


def discoveries(items, query):
    """Read the actual notice separately from whichever activity first brought her there."""
    events = list(changes(items))
    named = [event for event in events if mentions(query, event.area)]
    if named:
        return [event for event in named if event.noticed][:2]
    words = set(re.findall(r"[a-z]{4,}", query.casefold())) - {
        "your", "when", "what", "with", "have", "that", "were", "from", "noticed", "above",
        "this", "there", "some", "space", "about", "small", "wide", "open",
    }
    found = []
    for event in events:
        if not event.noticed:
            continue
        overlap = words.intersection(re.findall(r"[a-z]+", event.detail.casefold()))
        if len(overlap) >= 2 or overlap.intersection({"windowsill", "sink"}):
            found.append((len(overlap), event))
    found.sort(key=lambda hit: (hit[0], hit[1].noticed), reverse=True)
    return [hit[1] for hit in found[:2]]


def remembered(event):
    date = event.noticed.astimezone().strftime("%Y-%m-%d")
    return f"{event.area} — you noticed {event.detail} on {date}."


_HOME = re.compile(r"\b(?:(?:your|our|the|whole) (?:new |whole |rebuilt |renovated )?"
                   r"(?:app?artment|flat|rooms?)|your (?:home|place)|"
                   r"around (?:you|the house)|which rooms)\b", re.I)
_CHANGE = re.compile(r"\b(?:chang(?:e|ed|es)|new|different|rebuilt|redo|redid|"
                     r"renovat\w*|remodel\w*|overhaul\w*|unexplored|explor\w*|noticed?)\b", re.I)


def overview(items, text):
    if not (_HOME.search(text) and _CHANGE.search(text)) or re.search(
            r"\bmy (?:new )?(?:app?artment|flat|room)\b", text, re.I):
        return ""
    return change_summary(items)


def change_summary(items):
    events = list(changes(items))
    if not events:
        return "No remodel recorded here. I have no earlier layout or tour history to compare."
    seen = sorted((e for e in events if e.noticed), key=lambda e: e.noticed, reverse=True)
    pending = [e.area for e in events if not e.noticed]
    lines = ["Recorded home changes. Installation and personal discovery are different."]
    if seen:
        lines.extend(remembered(event) for event in seen[:2])
        if seen[2:]:
            lines.append("Also noticed: " + ", ".join(e.area for e in seen[2:]) + ".")
    else:
        lines.append("No personal discoveries recorded yet. I haven't explored any changes.")
    if pending:
        lines.append("Changed but not yet explored: " + ", ".join(pending) + ".")
    return " ".join(lines)


def layout(items, location, text, *, compact=False):
    """Use the same fixtures and actual surface contents in both prompt modes."""
    if not location:
        return ""
    requested = next((item.location_id for item in items
                      if (area := item.state.get("home_area")) and
                      mentions(text, area.get("label"))), None)
    if any(mentions(text, word) for word in ("kitchen", "kitchenette", "windowsill")) or (
            not requested and mentions(text, "sink") and location.slug != "bathroom"):
        requested = next((i.location_id for i in items if i.state.get("home_kitchen")), None)

    def describe(spot):
        if any(i.location_id == spot and i.state.get("home_kitchen") for i in items):
            return kitchen.context(items, include_supplies=not compact)
        return rooms.context(items, spot)

    lines = [describe(location.id)]
    if requested and requested != location.id:
        if other := describe(requested):
            lines.append("Elsewhere at home: " + other)
    if not requested and (summary := overview(items, text)):
        # A current inventory isn't a list of changes. Keep unrelated
        # furniture out of this comparison.
        return summary
    elif re.search(r"\b(?:remember|noticed?|discover(?:ed)?|recall|first|before|changed)\b",
                   text, re.I):
        events = discoveries(items, text)
        if events:
            lines.append("Your own recorded discoveries (you can remember these directly):")
            lines.extend(remembered(event) for event in events)
            lines.append("Only the date and feature are established. Leave the scene open.")
        elif requested and re.search(
                r"\b(?:you (?:first )?(?:noticed?|discover(?:ed)?|saw|see|visit(?:ed)?)|"
                r"your first (?:visit|look))\b", text, re.I):
            lines.append("No first discovery recorded here. Knowing the layout doesn't mean "
                         "you remember seeing it. Say you don't recall when. Don't invent a visit.")
    return "\n".join(filter(None, lines))


def compact_layout(store, text):
    scene = store.current_scene()
    if scene and scene.origin != ORIGIN_BUILTIN:
        return ""
    state = store.get_state()
    if not state.location_id:
        return ""
    loc = store.get_location_by_id(state.location_id)
    return layout(store._visible_items(), loc, text, compact=True)
