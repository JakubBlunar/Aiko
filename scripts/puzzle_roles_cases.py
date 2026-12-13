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
