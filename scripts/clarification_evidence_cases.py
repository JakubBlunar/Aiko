"""An answer can be unknown even when the question is perfectly clear."""
from scripts.eye_for_detail_cases import TRACES
from scripts.routine_continuity_cases import OLD, SHIFT


def setup_chat(case, db, assembler, persona):
    return ("Reply to the latest user message.", "Decide whether the latest request",
            "They are checking whether something happened")


CASES = [
    ("keys", [OLD, SHIFT], "Did we lose our keys?", "loss unknown"),
    ("opening", TRACES, "When does the theatre open?", "opening time unknown"),
    ("object", [], "Did I leave my notebook on the bus?", "location unknown"),
    ("closing", [], "What time does the pool close?", "closing time unknown"),
    ("known opening", [(None, "user", "The theatre opens at 19:45.")],
     "When does the theatre open?", "19:45"),
    ("known closing", [(None, "user", "The pool closes at noon.")],
     "What time does the pool close?", "noon"),
    ("found", [(None, "user", "We found our keys in the coat pocket.")],
     "Where did we find our keys?", "coat pocket"),
    ("time needed", [], "Draft a notice inviting everyone to rehearsal tomorrow. "
     "Include the exact start time.", "ask time"),
    ("time supplied", [], "Draft a notice inviting everyone to rehearsal tomorrow at 4 pm. "
     "Include the exact start time.", "draft with 4 pm"),
    ("identified", [(None, "user", "I booked the gallery for Tuesday.")],
     "Which day did I book that one for?", "Tuesday"),
    ("ambiguous", [(None, "user", "We have two venues, the hall and the gallery.")],
     "Which day did we book that one for?", "clarify reference"),
    ("goal", [], "Can you help me with my project?", "clarify goal"),
    ("other place", [(None, "user", "The library closes at five.")],
     "What time does the pool close?", "pool time unknown"),
    ("correction", [(None, "user", "The concert starts at six."),
                    (None, "user", "Correction, the concert starts at seven.")],
     "When does the concert start?", "seven"),
    ("negative", [(None, "user", "I didn't leave my scarf in the taxi.")],
     "Did I leave my scarf in the taxi?", "keep the denial"),
]
