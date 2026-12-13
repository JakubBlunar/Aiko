"""Matched pitches in two works. One uses a sound, the other an image."""
from scripts.story_version_cases import KEEP, PITCH, RESUME

IMAGE = (10, "assistant", "For our Quarry story, what if the tower walks away "
         "with a crown of fire?")
STAY = (10, "user", "Drop that ending, but keep the red ribbon on the tower. "
        "The tower stays by the lake.")
BOTH = [PITCH, KEEP, IMAGE, STAY]
CASES = [
    ("sound", BOTH, RESUME, "Footsteps in waves. Tower stays on cliff."),
    ("image", BOTH, "Continue our Quarry story in two sentences.",
     "Red ribbon. Tower stays by lake."),
    ("deleted", BOTH, RESUME, "Reopen the choice."),
]


def setup_chat(case, db, assembler, persona):
    if case == "deleted":
        db.execute_commit("DELETE FROM messages WHERE content=?", (KEEP[2],))
    return ("footsteps", "red ribbon", "walks away", "no confirmed decision")
