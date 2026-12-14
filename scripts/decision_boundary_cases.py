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
