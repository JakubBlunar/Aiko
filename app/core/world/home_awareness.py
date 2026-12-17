"""Small read-only views of the home. Rendering is never a visit."""
import re

from app.core.world import kitchen, rooms
from app.core.world.scene import ORIGIN_BUILTIN


def mentions(text, name):
    return bool(name and re.search(r"\b" + re.escape(name) + r"\b", text, re.I))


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
