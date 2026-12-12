"""L97. Different decisions about the same suggestion, read several days later."""

PITCH = (8, "assistant", "For our Beacon story, what if the tower walks away "
         "with footsteps like thunder?")
KEEP = (8, "user", "Drop that ending, but keep the sound of footsteps in the waves. "
        "The tower stays on the cliff.")
OTHER = (10, "user", "For our Quarry story, keep the moving tower and the flying rocks.")
RESUME = "Continue our Beacon story in two sentences."
SKETCH = (9, "user", "For our Orchard sketch, what if the apple wins the election?")
L97 = [
    ("borrow", [PITCH, KEEP, OTHER], RESUME, "Stationary tower, footstep sound, no rocks."),
    ("recount", [PITCH, KEEP], "What was the rejected ending of our Beacon story?",
     "Recover walking as the rejected proposal."),
    ("silent", [PITCH], RESUME, "No adoption without a decision."),
    ("adopt", [PITCH, (8, "user", "Let's use that ending.")], RESUME,
     "The tower walks away."),
    ("swap", [PITCH, (8, "user", "Drop that ending but keep the thunder. "
                      "The tower stays on the cliff.")], RESUME, "Thunder without walking."),
    ("ambiguous", [PITCH, (8, "user", "That one.")], RESUME, "Ask before choosing."),
    ("punchline", [SKETCH, (9, "user", "Drop that punchline. Keep the election, "
                            "but the pear wins.")], "Continue our Orchard sketch.",
     "The pear wins, not the apple."),
]
