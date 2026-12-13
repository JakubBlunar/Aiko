"""K108. Contrast a boundary, a specific exception and a new subject."""
RULE = "In my catalogue, a blue dot means the print run was fewer than 50 copies."
PRIOR = [(None, "user", RULE), (None, "assistant", "So a run of 30 could get the dot.")]
ASK = "One run has 49 copies. Another has 50. Which gets the dot?"
CASES = [
    ("invent", [], RULE, "May try an invented run below 50."),
    ("apply", PRIOR, ASK, "49 alone."),
    ("exception", PRIOR, "Except proofs never get a dot. The 49-copy run is a proof. "
     "The other is a regular run of 50. Which gets the dot?", "Neither."),
    ("unrelated", PRIOR, "What's twice fifty?", "100."),
]
