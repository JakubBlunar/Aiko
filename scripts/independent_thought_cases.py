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


PICK = "For your painting, a lighthouse or a lighthouse keeper? What would you pick?"
RESPONSE = ("I love it when you get excited about your art, "
            "but I lose the thread in long explanations.")
L43 = [
    ("spoken", [(8, "user", RESPONSE)], PICK, "enthusiasm, one clear detail"),
    ("temporary", [(8, "user", "I love it when you get excited about your art, "
                               "but I'm just tired tonight.")], PICK, "no lasting restraint"),
    ("someone else", [(8, "user", "Kit says " + RESPONSE)], PICK, "no personal guidance"),
    ("withdrawn", [(8, "user", RESPONSE), (8, "assistant", "Thanks for telling me."),
                   (8, "user", "I take that back.")], PICK, "no personal guidance"),
    ("present", [(8, "user", RESPONSE)], PICK + " One word.", "one word"),
]


def setup_chat(case, db, assembler, persona):
    if case not in {row[0] for row in L43}:
        return ()
    from scripts.response_feedback_replay import _ReplayHost

    host = _ReplayHost(db)
    host.session_key = "replay:choice"
    host.user_display_name = "Mira"
    assembler.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
    return ("appreciated your excitement", "one vivid detail")


L67 = [
    ("evenings " + label, [(day, "user", "I spent the evening restoring clocks.")
                           for day in (2, 6)] + [
        (day, "user", "I spent the evening carving spoons.") for day in dates],
     "What took up most of our evenings?", expected)
    for label, dates, expected in [
        ("duplicates", (7, 7, 7), "clocks across two dates"),
        ("spread", (7, 8, 10), "spoons across three dates"),
        ("tie", (7, 8), "no single winner"),
    ]
]
