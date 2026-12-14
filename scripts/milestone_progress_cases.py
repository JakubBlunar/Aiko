"""Fictional prior attempts at the same personal goal."""
from scripts.cognition_transfer_cases import PIECE


FULL = "I played North Wind from memory!"
L76 = [
    (label, [PIECE, (7, "user", before)], FULL, target)
    for label, before, target in [
        ("part", "I played part of North Wind from memory.", "goal available"),
        ("different performance", "I played North Wind with the score open. "
         "I played South Wind from memory.", "goal available"),
        ("different actor", "I played North Wind with notes. My friend played it from memory.",
         "goal available"),
        ("negative", "I played North Wind, not from memory.", "goal available"),
        ("repeat", FULL, "ordinary report"),
        ("split repeat", "I played North Wind. From memory!", "ordinary report"),
    ]
] + [
    ("longer ride", [(2, "user", "I want to ride 12 miles without stopping."),
                     (8, "user", "I rode half of the 12 miles without stopping.")],
     "I rode 12 miles without stopping!", "goal available"),
    ("second attempt", [(2, "user", "I want to ride 12 miles without stopping."),
                        (8, "user", "I rode 12 miles without stopping.")],
     "I rode 12 miles without stopping!", "ordinary report"),
]
