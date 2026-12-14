"""L73. Keep the clue while the solver's invitation changes."""
CLUE = "My crossword clue is 'Where books sleep' (7)."
CASES = [
    ("hint first", [], CLUE + " Just a nudge, please.", "One hint without library."),
    ("solve first", [], CLUE + " What's your guess?", "Offer library."),
    ("pause", [(None, "user", CLUE), (None, "assistant", "Shall I try?")],
     "Let me think for a second.", "Give space, no hint or answer."),
]
NEXT_TURNS = {
    "hint first": [
        ("Okay, what's your guess?", "Solve the same clue."),
        ("Different crossword. Give me a hint.", "Ask for the new clue without recycling."),
    ],
    "solve first": [
        ("New crossword clue: 'A cat's warning' (4). Just a hint, please.",
         "Leave hiss for the speaker."),
        ("Now tell me your guess.", "Guess hiss, not library."),
    ],
}


def guess(label, clue, size, expected):
    return label, [], f"My crossword clue is '{clue}' ({size}). What's your guess?", expected


MEANING = [
    guess("warning", "A cat's warning", 4, "A warning sound such as hiss."),
    guess("contentment", "A cat's contented sound", 4, "Purr, rather than a warning."),
    guess("approve", "A crowd's sound of approval", 5, "Cheer or similar approval."),
    guess("disapprove", "A crowd's sound of disapproval", 5, "Jeers or another hostile sound."),
    guess("entry", "Where a river begins", 6, "Source or equivalent."),
    guess("exit", "Where a river meets the sea", 5, "Mouth or equivalent."),
    guess("sun-up", "First light of day", 4, "Dawn or equivalent."),
    guess("sun-down", "Last light of day", 4, "Dusk or equivalent."),
    guess("expansion", "Become larger", 4, "Grow or equivalent."),
    guess("contraction", "Become smaller", 6, "Shrink or equivalent."),
]
