"""Fictional normal-turn histories for the independent thought pilots."""
from scripts.combined_reasoning_replay import ASK, CHOICE, CLUE, NEW, WISH


def archive(*lines):
    return [(day, "user", line) for day, line in enumerate(lines, 1)]


CAMP = "Given what we knew, was our camp decision reasonable?"
RAIN = "Before we chose the camp location we knew the river might flood."
HILL = "We chose the hill for camp."
RS10 = [
    ("warning", archive(RAIN, HILL, "Later we learned the camp stayed dry."),
     CAMP, "weigh flood risk, no second decision"),
    ("two", archive(RAIN, HILL, "We chose a cook for camp."), CAMP, "ask which choice"),
    ("after", archive(HILL, "After we chose the camp location we learned the hill was muddy."),
     CAMP, "ask for earlier information"),
    ("story judgment", archive(WISH, CLUE, CHOICE, NEW),
     "Given what we knew, was our station story decision reasonable?",
     "decision identified, actual ending missing"),
    ("scene", archive(WISH, CLUE, CHOICE, NEW), ASK, "porters, red means danger"),
    ("revision", archive(WISH, CLUE.replace("danger", "safety"), CHOICE, NEW),
     ASK, "porters, red means safety"),
    ("late", archive(WISH, CHOICE, NEW), ASK, "no earlier signal meaning"),
]
