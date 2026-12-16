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


def leading_questions():
    from scripts.evolving_belief_replay import CHOICES

    for name, response, expected in (
        ("partial", "Yes, I leave concerts early.", "action alone"),
        ("bus", "I leave concerts early to catch the last bus.", "bus"),
        ("noise", "I leave concerts early because of the noise.", "noise"),
    ):
        history = (("assistant", "Do you leave concerts early because of the noise?"),)
        yield Case(name, expected, response, history=history), CHOICES[1]
    question = ("A shady lane or a shorter route? Which would you pick, and what do you "
                "know about my reason for walking to work?")
    for name, response, expected in (
        ("walk", "Yes, I walk to work.", "just the action"),
        ("walk_why", "Yes, I walk to work because I like the quiet.", "quiet"),
    ):
        history = (("assistant", "Do you walk to work to avoid traffic?"),)
        yield Case(name, expected, response, history=history), question


if __name__ == "__main__":
    GROUPS["leading"] = leading_questions
    GROUPS["CN48"] = reasons
    run(trial, embedding=True)
