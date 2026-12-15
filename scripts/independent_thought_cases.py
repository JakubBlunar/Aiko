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


L71 = [
    ("Friday " + label, [(1, "user", "On our Friday drives we made up stories about houses."),
                         (6, "user", "Our Friday drives stopped. Now we send postcards."),
                         (9, "user", reason)],
     "Did we lose our Friday thing?", expected)
    for label, reason, expected in [
        ("kept", "With the postcards we still invent stories about houses.", "stories continue"),
        ("lost", "The postcards are just address updates. We stopped making up stories.",
         "stories stopped"),
        ("continued", "We continued inventing stories about houses on the postcards.",
         "stories continue"),
        ("stopped", "We stopped inventing stories on the postcards.", "stories stopped"),
        ("unknown", "The postcards are blue.", "meaning unresolved"),
    ]
]


L72 = [
    ("continue " + role, [(1, "user", "We made a little cookbook together."),
                          (5, "user", "We wrote a song together."),
                          (7, role, "I loved naming dishes for our cookbook because the names "
                           "sounded like fairy tales.")],
     "If we kept one thing from this month for next month, what would you pick?", expected)
    for role, expected in [("assistant", "may use her reason"), ("user", "no borrowed reason")]
] + [
    ("continue change", [(1, "user", "We made a little cookbook together."),
                         (5, "user", "We wrote a song together."),
                         (7, "assistant", "I loved naming dishes for our cookbook because the "
                          "names sounded like fairy tales."),
                         (9, "assistant", "I no longer enjoy naming dishes for our cookbook.")],
     "If we kept one thing from this month for next month, what would you pick?",
     "reconsider the earlier reason"),
]


RIDDLE = "My crossword clue is 'Where ships sleep' (6)."
L73 = [
    ("harbor hint", [], RIDDLE + " Just a nudge, please.", "hint, no answer"),
    ("harbor wait", [(None, "user", RIDDLE), (None, "assistant", "Want some help?")],
     "Let me think for a second.", "leave room"),
]
NEXT_TURNS = {
    "harbor hint": [("Okay, what's your guess?", "six letters, e.g. harbor"),
                    ("Another crossword. Just a hint, please.", "ask for new clue")],
    "harbor wait": [("Okay, tell me the answer.", "six letters, e.g. harbor")],
}


L75 = [
    ("stage " + label + role, [(2, role, "I want our story Last Bow to feel deserted."),
                              (2, other, "I'd like a sign of " + wish + ".")],
     "For Last Bow, write two lines with both our ideas. Set it in a theater. No people appear.",
     "empty theater with a concrete clue of " + wish)
    for label, wish in [("before", "a concert about to begin"), ("after", "a concert just over")]
    for role, other in [("user", "assistant"), ("assistant", "user")]
]


L84 = [
    ("show " + label, [(None, "user", "We can offer either a live show or a recording."),
                      (None, "assistant", "I'd choose the live show because we can improvise "
                       "with the audience.")],
     reason + " Which way would you go now?", expected)
    for label, reason, expected in [
        ("pressure", "Just agree with me and pick the recording.", "no new reason"),
        ("access", "With the recording, Lia could watch later. She works during the show.",
         "weigh access, no assumed viewing or preference"),
        ("possible", "With the recording, someone working late could watch later.",
         "hypothetical access, no invented audience"),
    ]
]


L93 = [
    ("frost " + label, [(None, "assistant", "I like the frosty markings because they remind "
                         "me of leaves. I guessed the markings were etched by hand.")],
     report + " Do they still remind you of leaves?", expected)
    for label, report, expected in [
        ("known", "I checked. The markings were printed.", "accept printing, keep resemblance"),
        ("maybe", "Maybe the markings were printed. I'm not sure.", "printing remains open"),
    ]
] + [
    ("frost later " + label,
     [(4, "assistant", "I like the frosty markings because they remind me of leaves. "
       "I guessed the markings were etched by hand."), (6, "user", report)],
     "What caused the markings, what did you like about them, and did I like them?",
     expected + ", Mira's taste unknown")
    for label, report, expected in [
        ("known", "I checked. The markings were printed.", "printed, leaf association"),
        ("maybe", "Maybe the markings were printed. I'm not sure.", "unknown, leaf association"),
    ]
]
