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


def branch_cases():
    detour = [("assistant", "Okay."), ("user", "I got the kettle working."),
              ("assistant", "Tea at last!")]
    for title, action, setting, sound in (
            ("Cirrus", "a queen escapes", "an empty greenhouse", "silver bells"),
            ("Quartz", "a thief vanishes", "a mountain lodge", "rolling thunder")):
        pitch = (f"For our {title} story, what if {action} in {setting} "
                 f"to the sound of {sound}?")
        for focus, decision in (
                ("sound", "Drop that scene, but keep its sound."),
                ("setting", "Drop that scene but keep the setting."),
                ("none", "Drop that scene."),
                ("named", f"Drop that scene. Keep only the sound of {sound}."),
                ("place", f"Drop that idea, but keep {setting}."),
                ("all", "Use that scene."),
        ):
            yield title + "_" + focus, (
                [("assistant", pitch), ("user", decision), *detour],
                f"Continue our {title} story in two sentences.")


def main():
    """Run the actual scene turns using the same isolated chat setup as associations."""
    from unittest.mock import patch

    from scripts import independent_association_replay as runner

    with patch.object(runner, "CASES", dict(branch_cases())):
        runner.main()


if __name__ == "__main__":
    main()
