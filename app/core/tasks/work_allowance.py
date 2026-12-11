"""Allowance available on explicit continuation of a budget-paused job."""

_EXTENSIONS = {
    "iterations": (16, 128),
    "children": (16, 128),
    "active_seconds": (300, 7200),
    "tokens": (10000, 200000),
}


def continuation_allowance(state):
    limits = state.get("limits") or {}
    increments = {}
    for name, (step, maximum) in _EXTENSIONS.items():
        used = state.get("iteration" if name == "iterations" else name, 0)
        if name == "active_seconds":
            used += state.get("active_reserved", 0)
        if name not in limits or used >= maximum:
            return None
        increments[name] = max(0, min(step, maximum - limits[name]))
    return increments if any(increments.values()) else None
