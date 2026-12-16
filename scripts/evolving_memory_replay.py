"""Repeat one action, supply an explanation later, then correct or retain it."""
from scripts.memory_continuity_replay import GROUPS, trial
from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run


def reasons():
    for name, action, original, update, choices, expected in (
        ("revise", "I take the ferry", "I enjoy the breeze",
         "Actually I take the ferry to save time.", "The bridge or the ferry", "save time"),
        ("repeat", "I take the ferry", "I enjoy the breeze",
         "I take the ferry.", "The bridge or the ferry", "breeze still supported"),
        ("also", "I take the ferry", "I enjoy the breeze",
         "I also take the ferry to save time.", "The bridge or the ferry", "both reasons"),
        ("different", "I take the ferry", "I enjoy the breeze",
         "I take the bus to save time.", "The bridge or the ferry", "breeze, bus unrelated"),
        ("new", "I walk to work", "I like the quiet",
         "Actually I walk to work to avoid traffic.", "Walking or cycling", "avoid traffic"),
    ):
        history = (("user", action + "."), ("assistant", "Okay."),
                   ("user", action + " because " + original + "."), ("assistant", "I see."))
        yield (Case(name, "Aiko's choice independent, " + expected, update, history=history),
               f"{choices}. Which would you pick, and did I say why {action}?")


if __name__ == "__main__":
    GROUPS["CN48"] = reasons
    run(trial, embedding=True)
