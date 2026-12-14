"""State of simulated fixtures. No audio, devices or local weather are controlled."""
from copy import deepcopy

from app.core.world.home_drinks import HomeAction, _version


# First value is how the apartment starts. Bind to known fixtures, never a name match.
CONTROLS = {
    "warm_lamp": ("lamp", ("bright", "dim", "off")),
    "reading_lamp": ("reading lamp", ("off", "dim", "bright")),
    "bedside_lamp": ("bedside lamp", ("off", "dim", "bright")),
    "fairy_lights": ("fairy lights", ("on", "off")),
    "home_curtains": ("curtains", ("open", "closed")),
    "home_window": ("window", ("closed", "ajar", "open")),
    "home_music": ("music player", ("silent", "quiet piano", "soft jazz", "acoustic guitar")),
    "plush_blanket": ("blanket", ("folded", "spread out")),
}
VERBS = {"set_atmosphere"}


def setting(slug, state):
    if slug not in CONTROLS:
        return None
    _, values = CONTROLS[slug]
    value = state.get("setting")
    return value if value in values else values[0]


def offers(items):
    for item in items:
        slug = item["slug"]
        current = setting(slug, item["state"])
        if current is None:
            continue
        fixture, values = CONTROLS[slug]
        for value in values:
            if value != current:
                yield HomeAction(
                    "set_atmosphere", item["id"], item["location_id"],
                    f"set the {item['name']} to {value}", (_version(item),),
                    parameters={"fixture": fixture, "before": current, "after": value},
                )


def apply(action, target):
    item = deepcopy(target)
    item["state"]["setting"] = action.parameters["after"]
    return [item], {"atmosphere": action.parameters}
