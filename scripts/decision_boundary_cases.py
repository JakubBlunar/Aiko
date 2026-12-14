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
