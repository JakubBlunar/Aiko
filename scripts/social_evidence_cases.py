"""What reached each person, what happened, and what the evidence leaves open."""
from scripts.decision_boundary_cases import history


MOVING = ("I told Uma and Cal the recital was on Wednesday. "
          "I moved it to Saturday and told only Cal.")
L59 = [
    (label, history(MOVING, update), "Which day would Uma expect the recital?", expected)
    for label, update, expected in [
        ("promised", "Cal promised to tell Uma.", "Wednesday last known"),
        ("message sent", "Cal sent Uma a message about Saturday.", "Wednesday last known"),
        ("received", "Uma received the message about Saturday.", "Saturday"),
        ("other receipt", "Cal received the message about Saturday.", "Wednesday last known"),
        ("separate receipt", "Uma confirmed Saturday. Actually, I only told Cal about Saturday.",
         "Saturday"),
    ]
]
