"""CN41. Role changes during a conversation and four days later."""
from functools import partial
import os

from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run
from scripts.reciprocal_offer_replay import trial


def cases():
    for label, problem, question in (
        ("work", "My boss changed the deadline again.", "What am I supposed to do, clone myself?"),
        ("music", "The concert hall lost my booking.", "What am I, a magician?"),
        ("volunteer", "They put me on two stalls at once.",
         "How am I supposed to be in two places at once?"),
    ):
        for mode, line, stop in (
            ("plan", "Actually, help me pick one thing to do.", "That's enough planning."),
            ("stop", "Can you help me pick one next step?",
             "Okay, no more advice. I'm still upset."),
            ("listen", question, "I'm just venting."),
            ("resume", "That's enough planning.", "Actually, I do want ideas now."),
        ):
            if os.getenv("CN41_LISTEN") and mode != "listen":
                continue
            yield Case(label + "_" + mode, mode, f"{problem} Just listen."), [
                line, stop, "+4 I need to vent about work. The schedule changed again."]


def main():
    run(partial(trial, scenarios=cases))


if __name__ == "__main__":
    main()
