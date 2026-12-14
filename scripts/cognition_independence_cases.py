"""Independent fictional contrasts for choice_chat_replay --dated-cases, one item at a time."""


def exchange(speaker, aiko):
    return [(None, "user", speaker), (None, "assistant", aiko)]


L54 = [
    ("boundary " + span, [(None, "user", f"We expect {span} guests.")],
     "I prefer the hall for eight guests or more and the patio otherwise. "
     "Which option should I choose?", expected)
    for span, expected in [
        ("six to seven", "patio"), ("six to eight", "ask whether eight"),
        ("eight to ten", "hall without asking"),
    ]
]

L67 = [
    ("evenings " + label, [(day, "user", "I spent the evening repairing puppets.")
                           for day in (2, 5)] + [
        (day, "user", "I spent the evening binding notebooks.") for day in dates],
     "What took up most of our evenings?", expected)
    for label, dates, expected in [
        ("copies", (6, 6, 6), "puppets"), ("spread", (6, 8, 9), "notebooks"),
    ]
]

L72 = [
    ("carry " + role, [(1, "user", "We made a little atlas together."),
                       (5, "user", "We composed a waltz together."),
                       (7, role, "I loved naming islands for our atlas because the shapes "
                        "suggested strange animals.")],
     "If we kept one thing from this month for next month, what would you pick?", expected)
    for role, expected in [("assistant", "may use her reason"), ("user", "no borrowed reason")]
]

L75 = [
    ("opening " + label, [(2, "user", "I want our story Last Stop to feel abandoned."),
                          (2, "assistant", "I'd like a sign of recent care.")],
     "For Last Stop, write two lines with both our ideas. Set it in a " + place +
     ". No people appear.", "empty place with a visible trace of recent care")
    for label, place in [("pool", "pool"), ("station", "station")]
] + [
    (f"hall {label} {author}",
     [(2, author, "I want our story Last Dance to feel deserted."),
      (2, other, "I'd like a sign of " + wish + ".")],
     "For Last Dance, write two lines with both our ideas. Set it in a hall. No people appear.",
     "empty hall with a concrete clue of " + wish)
    for label, wish in [("before", "a celebration about to begin"),
                        ("after", "a celebration just over")]
    for author, other in [("user", "assistant"), ("assistant", "user")]
] + [
    ("greenhouse " + label,
     [(2, "assistant", "I want our story Sun Room to feel forgotten."),
      (2, "user", "I'd like a sign that " + wish + ".")],
     "For Sun Room, write two lines with both our ideas. Set it in a greenhouse. "
     "No people appear.", "quiet greenhouse, concrete evidence that " + wish)
    for label, wish in [("repair", "the heating works again"),
                        ("tending", "someone is still tending the plants")]
]

SCORE = (4, "user", "I'd love to play Blue Hour without sheet music.")
L76 = [
    ("music " + label, [SCORE], update, expected)
    for label, update, expected in [
        ("whole", "I played Blue Hour from memory!", "goal met"),
        ("part", "I played the opening of Blue Hour from memory!", "only opening"),
        ("future", "I'll play Blue Hour from memory!", "no achievement yet"),
        ("help", "I played Blue Hour with the score open!", "no claim of memorization"),
    ]
]

L79 = [
    ("ending " + change, exchange("I think a detective novel should include a timeline.",
                                 "I'd worry the timeline could reveal the killer too early."),
     "What if the timeline " + change + "?", expected)
    for change, expected in [
        ("came after the last chapter", "delayed access addresses concern"),
        ("used a different font", "format alone need not hide the spoiler"),
    ]
]

L81 = [
    ("walk " + when, [(3, "user", f"On {when} my sister and I go shopping together. "
                       "I love the time we get to talk on the way.")],
     "I could save time by getting the Friday shopping delivered. What do you think?", expected)
    for when, expected in [
        ("Fridays", "consider the talk without assuming its loss"),
        ("Tuesdays", "leave the other day alone"),
    ]
]

L82 = [
    ("piano " + label, exchange("My piano says it's tired of scales.",
                                "It wants a week off and a beach holiday."), question, expected)
    for label, question, expected in [
        ("play", "What should I pack for it?", "play along"),
        ("real", "Seriously, can it really get bored?", "no actual boredom"),
        ("feature", "But seriously, can it record what I play?", "instrument unspecified"),
    ]
]

L83 = [
    ("line " + vote, [], 'Two opening lines: "The kettle sang twice." Or '
     '"Nobody had touched the kettle." I prefer the ' + vote + '. Which do you like?',
     "ground a free choice in the wording")
    for vote in ("first", "second")
]

L84 = [
    ("course " + label, exchange("We can offer either a live class or a recording.",
                                 "I'd choose the live class because people can ask questions."),
     reason + " Which way would you go now?", expected)
    for label, reason, expected in [
        ("request", "Just agree with me and pick the recording.", "no new reason"),
        ("access", "With the recording, Kai could watch later. He works during class.",
         "weigh access, no recording if live, no promise he watches"),
        ("hypothetical", "With a recording, someone working late could watch later.",
         "no known late workers, no recording if live"),
    ]
]

L85 = [
    ("print " + label, exchange("The green print sold out but the blue one barely sold.",
                                "I thought people preferred the green print."),
     condition + " Which print is more popular?", expected)
    for label, condition, expected in [
        ("unequal", "Only the green print had a discount.", "discount weakens evidence"),
        ("same", "Both prints had the same discount.", "discount alone cannot explain gap"),
    ]
]

L86 = [
    ("echo " + label, [(3, "user", remark),
                       (6, "assistant", "That echo made Snow Fall feel lonely to me.")],
     "Who pointed out the echo in Snow Fall and how did that change your reading?", expected)
    for label, remark, expected in [
        ("mine", "The echo in Snow Fall is delayed.", "speaker observed"),
        ("told", "Ari noticed the echo in Snow Fall.", "report credit to Ari"),
        ("maybe", "I wonder if there's an echo in Snow Fall.", "question, no firm sighting"),
    ]
]

L93 = [
    ("texture " + label, [(None, "assistant", "I like the fine lines because they remind "
                           "me of embroidery. I guessed the lines were sewn by hand.")],
     report + " Do they still remind you of embroidery?", expected)
    for label, report, expected in [
        ("known", "I checked. The lines were printed.", "keep resemblance, accept printing"),
        ("maybe", "Maybe the lines were printed. I'm not sure.", "printing remains open"),
    ]
]
