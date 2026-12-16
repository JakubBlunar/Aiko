"""CN42. A story in progress, an invitation to guess and a reveal."""
from functools import partial

from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run
from scripts.reciprocal_offer_replay import trial


def cases():
    for label, opener, question, start, end in (
        ("dent", "I figured out what made the dent.", "What made the dent?",
         "I checked the door camera and saw a blur in the corner",
         "It was a runaway trolley!"),
        ("song", "I found out who kept humming.", "Who was humming?",
         "I waited in the corridor and heard it again", "It was the caretaker!"),
        ("roof", "I figured out what was tapping on the roof.", "What was tapping?",
         "I went upstairs and looked through the skylight", "It was a loose branch!"),
    ):
        for mode, line in (
            ("flow", start + ", and then..."),
            ("pause", start + ". Wait, let me finish."),
            ("guess", start + ". Want to guess?"),
            ("reveal", start + ". " + end),
        ):
            yield Case(label + "_" + mode, mode, line,
                       history=(("user", opener), ("assistant", question))), (
                           [end] if mode != "reveal" else [])


def main():
    run(partial(trial, scenarios=cases))


if __name__ == "__main__":
    main()
