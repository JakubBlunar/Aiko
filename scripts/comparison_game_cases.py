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
