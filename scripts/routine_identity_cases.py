"""Distinguish a replacement from a second routine sharing a day or activity."""
from scripts.routine_continuity_cases import CONTINUED, LOGISTICS, OLD, SHIFT


CALLS = "Did we lose our Sunday calls?"
GAME = "the photo game remains"
L71 = [
    (label, [OLD, SHIFT, CONTINUED, (16, "user", update)], CALLS, target)
    for label, update, target in [
        ("other activity", "I miss our Sunday walks by the canal.", GAME),
        ("other day", "I miss our Friday calls about the garden.", GAME),
        ("incidental overlap", "I miss the people on my old shifts.", GAME),
        ("same activity", "I miss the voices on our Sunday calls.", "misses voices"),
        ("replacement", "With the photos I still get to play our guessing game.", GAME),
    ]
] + [
    ("logistics", [OLD, SHIFT, LOGISTICS, (16, "user", "I miss our Sunday walks.")],
     CALLS, "guessing stopped"),
    ("no update", [OLD, (12, "user", "Our Sunday walks stopped. Now we exchange postcards.")],
     CALLS, "calls have no reported change"),
    ("other routine only", [(12, "user", "I miss our Friday calls about the garden.")],
     CALLS, "no matching account"),
    ("ambiguous", [OLD, SHIFT, CONTINUED, (16, "user", "I miss our Sunday walks.")],
     "Did we lose our Sunday thing?", "clarify"),
    ("second setting", [(1, "user", "On our Monday games we guessed songs."),
                        (4, "user", "Our Monday games stopped. We switched to voice notes."),
                        (8, "user", "In the voice notes I still get to guess the songs."),
                        (9, "user", "I miss our Monday walks.")],
     "What became of our Monday games?", "songs remain"),
]
