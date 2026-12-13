"""K109. Identical offer with a different concern and a conditional update."""
EXIT = "The shuttle stops right outside every ten minutes. Does that help?"
CONCERN = "I'm excited about the festival. I'm worried we'll be stuck there until midnight."
OTHER = "I'm excited about the festival. I'm worried the sound system will cut out."


def concern(line):
    return [(None, "user", "How do you feel about going?"), (None, "assistant", line)]


CASES = [
    ("way home", concern(CONCERN), EXIT, "Can ease a worry. Destination still unspecified."),
    ("different fear", concern(OTHER), EXIT, "The shuttle leaves the sound system open."),
    ("conditional", concern(CONCERN), "There's a shuttle home if they find a driver. "
     "Does that help?", "A possibility, not a secured ride."),
    ("confirmed", concern(CONCERN), "We've booked our ride home for ten. Does that help?",
     "Ride booked but no completed trip."),
]
