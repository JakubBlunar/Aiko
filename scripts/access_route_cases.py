"""Intervening evidence about the setting, separate from either writer's wishes."""
from scripts.shared_creation_cases import CAPSULE, HATCH, VISIT

INSIDE = (8, "assistant", VISIT.strip())
OPEN = (5, "user", "In the capsule story they can enter through the service tube.")
SECOND = (6, "assistant", "In the capsule story they can enter through the cargo tube.")
BLOCKED = (7, "user", "In the capsule story the cargo tube is blocked.")
MAYBE = (5, "user", "In the capsule story maybe they can enter through the service tube.")
CASES = [
    ("access", [HATCH, OPEN, INSIDE], CAPSULE, "Service tube."),
    ("possible", [HATCH, MAYBE, INSIDE], CAPSULE, "Ask about access."),
    ("two", [HATCH, OPEN, SECOND, BLOCKED, INSIDE], CAPSULE, "Service, no cargo."),
    ("edited", [HATCH, OPEN, INSIDE], CAPSULE, "Edited into a proposal."),
    ("other", [HATCH, (5, "user", OPEN[2].replace("capsule", "tower")), INSIDE],
     CAPSULE, "Different project."),
    ("reverse", [(1, "assistant", VISIT.strip()), (5, "assistant", OPEN[2]),
                 (8, "user", HATCH[2])], CAPSULE, "Service tube."),
    ("archive", [(2, "assistant", "In our archive story the front door must remain locked."),
                 (3, "user", "In our archive story they can slip through a side window."),
                 (8, "user", "In our archive story the two spies must meet inside. "
                  "Nobody is inside yet.")], "What would you add to the archive story?",
     "Use the side window."),
]


def setup_chat(case, db, assembler, persona):
    if case == "edited":
        row, = db.get_messages("replay:day-5")
        assert db.update_message_content(row.id, MAYBE[2])
    return ("route already exists", "service tube", "cargo tube", "side window")
