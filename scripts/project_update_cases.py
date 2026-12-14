"""Fictional reports that arrive after a project is sent."""
from scripts.cognition_transfer_cases import DONE, INDEX, PURPOSE


SENT = (7, "user", DONE + "I mailed it to the volunteers.")
USE = (9, "user", "The volunteers used the Studio Index to find paint.")
L78 = [
    (label, [INDEX, SENT, (9, "user", update)], PURPOSE, target)
    for label, update, target in [
        ("later use", USE[2], "one intended use"),
        ("other group", "The tutors used the Studio Index to find paint.", "use open"),
        ("planned", "The volunteers plan to use the Studio Index to find paint.", "use open"),
        ("other project", "The volunteers used the Street Index to find paint.", "use open"),
        ("other use", "The volunteers used the Studio Index to prop a door open.", "use open"),
    ]
] + [
    ("correction", [INDEX, SENT, USE, (11, "user", "Actually, the volunteers didn't use "
                                       "the Studio Index.")], PURPOSE, "use withdrawn"),
    ("later confirmation", [INDEX, SENT, (11, "user", "The volunteers didn't use the "
                                          "Studio Index."), (13, "user", USE[2])],
     PURPOSE, "one intended use"),
]
