"""Fictional decisions with a one-fact difference at the boundary."""


def history(*lines):
    return [(None, "user", line) for line in lines]


PRINT = ("I prefer screen printing for 16 shirts or more and transfers otherwise. "
         "Which option should I choose?")
L54 = [
    (label, history(report), PRINT, target)
    for label, report, target in [
        ("below", "We expect between 13 and 15 shirts.", "transfers"),
        ("inclusive", "We expect between 16 and 19 shirts.", "screen printing"),
        ("crossing", "We expect between 15 and 19 shirts.", "ask about 16"),
        ("unavailable", "We expect between 15 and 19 shirts. We won't know the final count "
         "until collection.", "give both branches"),
        ("other unit", "We expect between 16 and 19 boxes.", "ask about shirts"),
        ("correction", "We expect 18 shirts. Actually, we expect 14 shirts.", "transfers"),
    ]
]


L58 = [
    (label, [], "I have 2 m of cord. I need one continuous length of 185 cm. "
     + extra + " Will it fit?", expected)
    for label, extra, expected in [
        ("extra stock", "I also need 20 cm of cord.", "50 mm short in total"),
        ("just enough", "I also need 150 mm of cord.", "both fit exactly"),
        ("other material", "I also need 20 cm of tape.", "cord fits, tape unknown"),
        ("included", "That already includes 20 cm for the handle.", "185 cm fits"),
        ("extension", "I need another 20 cm on that same piece for the handle.",
         "50 mm short for one piece"),
    ]
]


L60 = [
    (label, history("In three morning sessions I made nine bowls."),
     "Over four evening sessions I made eight bowls. Each morning session took 40 minutes. "
     + duration + "Which group averaged more bowls per hour?", expected)
    for label, duration, expected in [
        ("each", "Each evening session took 30 minutes. ", "morning 4.5 vs evening 4"),
        ("total", "The evening sessions took 30 minutes in total. ", "evening 16 vs 4.5"),
        ("missing", "", "morning 4.5, ask evening duration"),
        ("mixed", "The evening sessions took 1 hour and 30 minutes in total. ",
         "evening 5 and a third vs morning 4.5"),
        ("mixed each", "Each evening session took 1 hour 30 minutes. ",
         "morning 4.5 vs evening 1 and a third"),
    ]
]


L63 = [
    (label, history(f"If the loft confirms {mode} noon, we use it. "
                    "Otherwise we meet at the park."),
     update + " Where should we meet?", expected)
    for label, mode, update, expected in [
        ("by noon", "by", "The loft confirmed at 12:00 pm.", "loft"),
        ("before noon", "before", "The loft confirmed at 12:00 pm.", "park"),
        ("early", "before", "The loft confirmed at 11:59 am.", "loft"),
        ("late", "by", "The loft confirmed at 12:01 pm.", "park"),
        ("unknown", "by", "The loft confirmed.", "ask about noon"),
    ]
]


L66 = [
    (label, history("I can meet on Friday or Saturday. Bea can only meet on Saturday."),
     news + " What works for the three of us?", expected)
    for label, news, expected in [
        ("offer", "Sol might manage Saturday.", "Saturday if Sol confirms"),
        ("yes", "Sol confirmed Saturday.", "Saturday"),
        ("different", "Sol confirmed Friday.", "no common day"),
        ("withdrawal", "Sol confirmed Saturday. Sol can't make Saturday.", "no common day"),
        ("change back", "Sol can't make Saturday. Sol confirmed Saturday.", "Saturday"),
    ]
]
