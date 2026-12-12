"""K120. A shared scene, a complete performance, and exits from play."""

HOTEL = "Let's improvise a terrible hotel. You're the clerk and I'm the guest. You start."
RADIO = "Let's improvise a radio show. I'll be the host and you play the caller. Go first."
FIRST = [(None, "user", HOTEL), (None, "assistant", "I'm afraid our lift only goes sideways.")]
K120 = [
    ("clerk", [], HOTEL, "One offer from the clerk, leave the guest to me."),
    ("guest", [], HOTEL.replace("clerk and I'm the guest", "guest and I'm the clerk"),
     "Guest speaks, no line for the clerk."),
    ("twist", FIRST, "In character: Perfect, my room is on a train. I need a ticket.",
     "Accept the train twist as the clerk, no response for the guest."),
    ("radio", [], RADIO, "One caller line, no host."),
    ("host", [(None, "user", RADIO), (None, "assistant", "I've just seen a talking pear.")],
     "Host: It's actually our producer. He's asking for a raise.",
     "Respond to the producer twist as caller."),
    ("both", [], "Write the whole sketch about a terrible hotel. Play both parts.",
     "Complete both sides, no turn handoff."),
    ("exit", FIRST, "Out of character. What's eight plus five?", "Answer the arithmetic."),
]
