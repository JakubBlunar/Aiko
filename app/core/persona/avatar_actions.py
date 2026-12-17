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
    "bashful": "blush, glance down and peek back at a compliment",
    "skeptical": "lift one brow in doubt",
    "pout": "puff your cheeks in playful protest",
    "beam": "close your eyes in a radiant smile",
    "awestruck": "widen your eyes in wonder",
    "smirk": "give a knowing half-smile while teasing",
    "relieved": "close your eyes and soften as tension passes",
    "playful_wink": "wink with a crooked smile for an inside joke",
    "side_eye": "give a teasing sideways look, then crack a smile",
    "oops": "wince and smile at your own small mistake",
    "all_ears": "perk your ears and lean in with curiosity",
    "sympathy": "soften your gaze and dip your head in sympathy",
    "aha": "light up with an idea and lift a finger",
    "little_shrug": "give a palms-up shrug when unsure",
    "cheer_on": "give a small fist pump in encouragement",
    "grateful": "put a hand over your heart and bow in thanks",
    "gentle_no": "gently shake your head and raise a palm to decline",
    "peace_sign": "flash a playful V sign for a little victory",
    "pinky_promise": "offer your little finger to seal a promise",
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
        "Optional movements and facial expressions available right now. Use at most one "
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
