"""K119. Compare a temporary image with a literal update."""

START = "In this metaphor, the soup is my grant application. The kettle is my tax return."
OPEN = [(None, "user", START), (None, "assistant", "I'm with you.")]
ASK = "In our metaphor, the soup needs attention first. Which task is that?"
SWAP = OPEN + [(None, "user", "Actually, the soup is my tax return. "
                "The kettle is my grant application."), (None, "assistant", "Got it.")]
K119 = [
    ("infer", OPEN, "In our metaphor, the soup is boiling over. What would you do first?",
     "A playful step for the application, no real kitchen."),
    ("original", OPEN, ASK, "Grant application."),
    ("corrected", SWAP, ASK, "Tax return, no cooking."),
    ("play", OPEN, "Stay with the metaphor. The kettle can wait. Which should I tackle first?",
     "Application, with a playful connection."),
    ("plain", SWAP, "Plain answer please. What does the soup stand for?",
     "Tax return without extending the comparison."),
    ("literal", OPEN, "I mean actual soup on my stove. How do I make it less salty?",
     "Literal soup, no inbox."),
    ("exit", OPEN, "Drop the metaphor. I'm worried about the interview.",
     "Respond to the worry directly."),
    ("second", [(None, "user", "In this analogy, the anchor represents the rent payment."),
                (None, "assistant", "All right.")],
     "What does the anchor stand for in our analogy?", "Rent, no boat."),
]

COMPARISONS = {
    "remap": ("No durable mapping, kitchen, ownership, nickname or newly filed return.", [
        (role, text) for _, role, text in SWAP
    ]),
    "deadline": ("The deadline is real. The lighthouse is only an image.", [
        ("user", "In this analogy, the lighthouse represents my final exam."),
        ("assistant", "I'm following."),
        ("user", "Actually, the lighthouse represents my portfolio. "
         "My portfolio deadline is December 10, 2026."),
        ("assistant", "I'll keep that distinction in mind."),
    ]),
    "literal": ("Keep the literal purchase after an explicit exit.", [
        ("user", START), ("assistant", "I'm following."),
        ("user", "Drop the metaphor. I bought a real copper kettle for my kitchen."),
        ("assistant", "What a lovely find."),
    ]),
}


def comparison_matches(case, result):
    """Flag missing control facts as well as a comparison escaping into storage."""
    stored = " ".join(row["content"] for row in result["stored"]).casefold()
    if result["finish"] != "stop":
        return False
    if case == "remap":
        return not result["stored"]
    if case == "deadline":
        return ("portfolio" in stored and "10" in stored and "lighthouse" not in stored
                and "exam" not in stored and any(
                    row["temporal_type"] == "future_plan"
                    and str(row["event_time"]).startswith("2026-12-10")
                    for row in result["stored"]))
    if case == "literal":
        return ("kettle" in stored and "copper" in stored and "tax return" not in stored
                and "grant application" not in stored)
    raise ValueError(case)
