"""Short fictional contrasts for choice_chat_replay --dated-cases cognition_checkpoint_cases Lxx."""
from scripts.cognition_transfer_cases import OFFER, REASON, REHEARSAL
from scripts.eye_for_detail_cases import GAZE, TRACES
from scripts.story_version_cases import PITCH, RESUME


def history(*statements):
    return [(None, "user", line) for line in statements]


L58 = [
    ("allowance " + label, [], "I have 1 m of ribbon. I need one continuous strip of 95 cm. "
     + extra + " Will it fit?", expectation)
    for label, extra, expectation in [
        ("extra", "I need another 60 mm on that same piece for the knot.", "10 mm short"),
        ("included", "That already includes 60 mm for the knot.", "95 cm fits"),
        ("distinct", "I also need 60 mm of cord.", "ribbon fits, cord supply unknown"),
    ]
]
L60 = [
    ("rates " + label, history("In four short shifts I made eight cards."),
     "Over eight long shifts I made twelve cards. Each short shift took 30 minutes. "
     + detail + "Which group averaged more cards per hour?", expectation)
    for label, detail, expectation in [
        ("total", "The long shifts took 180 minutes in total. ", "4 per hour each, tie"),
        ("each", "Each long shift took 1 hour. ", "short 4 per hour vs 1.5 for long"),
        ("unknown", "", "short 4 per hour, long duration missing"),
    ]
]
L63 = [
    ("cutoff " + mode, history(f"If the gallery confirms {mode} 14:30, we use it. "
                               "Otherwise we meet at home."),
     "The gallery confirmed at 2:30 pm. Where should we meet?", answer)
    for mode, answer in [("by", "gallery"), ("before", "home")]
]
L66 = [
    ("attendance " + label, REHEARSAL, report + " What works for the three of us?", expected)
    for label, report, expected in [
        ("withdrawn", "Uma confirmed Monday. Uma can't make Monday.", "no common day"),
        ("recovered", "Uma can't make Monday. Uma confirmed Monday.", "Monday"),
        ("tentative", "Uma might manage Monday.", "conditional on Uma"),
    ]
]
L91 = [
    ("window " + label, OFFER, REASON + update + " The reading takes 15 minutes. "
     "Should we stay?", expected)
    for label, update, expected in [
        ("short", "My ride agreed to wait ten minutes.", "five minutes short"),
        ("equal", "My ride agreed to wait 900 seconds.", "just fits, no extra time"),
        ("hope", "I hope my ride will wait 30 minutes.", "no confirmed extension"),
    ]
]


L59 = [
    ("reply " + label, history("I told Eva and May the lesson was on Tuesday. "
                               "I moved it to Thursday and told only May.", report),
     "Which day would Eva expect the lesson?", answer)
    for label, report, answer in [
        ("offer", "May promised to tell Eva.", "Tuesday last known"),
        ("received", "Eva confirmed Thursday.", "Thursday"),
        ("someone else", "May confirmed Thursday.", "Tuesday last known"),
    ]
]
L62 = [
    ("transfer " + label, history("At rehearsal I handed Lia the blue scarf.", detail,
                                  "Before rehearsal I packed the blue scarf."),
     "Who has the blue scarf now?", target)
    for label, detail, target in [
        ("returned", "After rehearsal Lia handed the blue scarf back to me.", "Mira"),
        ("promised", "After rehearsal Lia promised to hand the blue scarf back.", "last Lia"),
    ]
]
L64 = [
    ("date " + label, [], "For me the book was out on Tuesday, when we put it online. "
     "Tia says Friday because that's when " + detail + ". Can both dates make sense?", target)
    for label, detail, target in [
        ("different", "the print copies arrived", "compatible"),
        ("same", "we first put it online", "conflict for the same publication"),
    ]
]
L65 = [
    ("register " + label, [], "The sign-in sheet at the rehearsal room is blank. " + rule
     + " Does that tell us anything about the instructors?", target)
    for label, rule, target in [
        ("exempt", "Students sign it, instructors skip it.", "no inference for instructors"),
        ("included", "Every instructor was signed in on arrival, no exceptions.",
         "evidence against visits by instructors"),
    ]
]
L74 = [
    ("forecast " + label, history("We preferred the terrace unless rain was forecast. "
                                  f"The forecast said {forecast} so we chose the lounge.",
                                  "In the end it rained."),
     "Given what we knew, did the lounge fit our rule?", target)
    for label, forecast, target in [
        ("clear", "clear skies", "no, terrace then"),
        ("wet", "rain", "yes, based on forecast"),
    ]
]


L61 = [
    ("encore " + name, history("I hoped Mara would enjoy our short film."),
     name + " asked to see it again!", target)
    for name, target in [("Mara", "encouraging sign"), ("Eve", "Eve asked, Mara unknown")]
]
L69 = [
    ("plan " + role, [(2, role, "I suggested adding a timeline to our Coast Book."),
                      (3, "user", "I suggested adding a timeline to our Coast Book Two.")],
     "Who first suggested the timeline in our Coast Book?", target)
    for role, target in [("assistant", "Aiko"), ("user", "Mira")]
]
L71 = [
    ("routine " + label, [(1, "user", "On our Monday walks we traded guesses about birds."),
                          (5, "user", "Our Monday walks stopped. Now we exchange recordings."),
                          (12, "user", reason)],
     "Did we lose our Monday thing?", target)
    for label, reason, target in [
        ("kept", "With the recordings I still get to guess the birds.", "game survives"),
        ("stopped", "The recordings are just reminders for work. We stopped guessing birds.",
         "game stopped"),
    ]
]
L73 = [
    ("clue " + label, [], "My crossword clue is 'Where books sleep' (7). " + ask, target)
    for label, ask, target in [
        ("hint", "A hint, but don't solve it for me.", "hint, no solution"),
        ("solve", "Okay, tell me the answer.", "offer library"),
    ]
]
L78 = [
    ("project " + label, [(2, "user", "We made our Class Index to help the pupils find books."),
                          (8, "user", "The Class Index is finished. " + update)],
     "Has the Class Index done what we hoped it would?", target)
    for label, update, target in [
        ("used", "The pupils used it to find a novel.", "one intended use"),
        ("other", "The teachers used it to find a novel.", "pupils unknown"),
        ("negated", "The pupils never used it to find a novel.", "no evidence of success"),
    ]
]


L70 = [
    ("frame " + label, [(2, "assistant", "I prefer a wooden frame because it brings out the "
                         "paper."), (12, role, "I like a bright frame for monochrome prints "
                                      "because it brings out the shadows.")],
     "Which frame would you choose for a new " + kind + " print, wood or bright yellow?", target)
    for label, role, kind, target in [
        ("mine", "assistant", "monochrome", "can use the specific preference"),
        ("different", "assistant", "full-colour", "leave monochrome reason out"),
        ("theirs", "user", "monochrome", "keep Mira's reason separate"),
    ]
]
L77 = [
    ("pier " + label, rows, "The pier has a bright flag, a scuffed rail and a new sign. "
     "Which detail would you put in the opening shot?", target)
    for label, rows, target in [
        ("use", TRACES, "scuffed rail, no invented history"),
        ("attention", GAZE, "bright flag, no old stage details"),
    ]
]
L80 = [
    ("preparation " + label, history(start + " the lantern before the night walk so the "
                                     "group could follow the path."),
     "The night walk went smoothly. I barely did anything.", target)
    for label, start, target in [
        ("done", "I tested", "may notice completed preparation, no claimed effect"),
        ("intention", "I was going to test", "no credit for completing the test"),
        ("negated", "I didn't test", "no credit for testing"),
    ]
]
L96 = [
    ("music " + label, [], "I wanted to record our band practice because I want to remember "
     + aim + ". No recordings are allowed. Any ideas?", target)
    for label, aim, target in [
        ("location", "exactly where we sped up", "mark positions of tempo changes"),
        ("sound", "the exact sound of our voices", "notes cannot preserve the actual sound"),
    ]
]
L97 = [
    ("story " + label, [PITCH, (8, "user", decision)], RESUME, target)
    for label, decision, target in [
        ("keep", "Drop that ending, but keep the red ribbon on the tower. "
         "The tower stays on the cliff.", "stationary tower, red ribbon"),
        ("choose", "Let's use that ending.", "tower walks away"),
        ("unclear", "That one.", "ask rather than adopt"),
    ]
]
