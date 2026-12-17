"""Safe optional movement vocabulary. No client-supplied prose enters either prompt."""

ACTIONS = {
    "wave": "wave hello or goodbye",
    "rest_chin": "support your chin with one hand while thinking",
    "rub_eyes": "rub your eyes sleepily",
    "hold_book": "mime reading an open book briefly (visual gesture only)",
    "stretch": "reach both arms up for a slow stretch",
    "sip_tea": "cradle a cup and take a sip (visual gesture only)",
    "giggle": "hide a little laugh behind one hand (silent gesture)",
    "stand": "stand up",
    "sit": "sit on the stool",
    "sit_crossed": "settle into a cross-legged seat",
}


def offered(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, (tuple, list)) or len(raw) > 32:
        return ()
    return tuple(name for name in ACTIONS if name in raw)


def chat_actions(flags: dict[str, bool] | None) -> str:
    lines = [
        f"[[motion:{key}]] {label}" for key, label in ACTIONS.items()
        if (flags or {}).get("action:" + key)
    ]
    if not lines:
        return ""
    return (
        "Additional optional body movements available right now. Use at most one "
        "inline when it fits. Never say or describe the tag.\n" + "\n".join(lines)
    )


def live_actions(actions: tuple[str, ...]) -> str:
    names = offered(actions)
    if not names:
        return ""
    return (
        "\nFor react_affectively only, arguments.movement can optionally be one of "
        + ", ".join(f"{key} ({ACTIONS[key]})" for key in names) + "."
    )
