"""CN72. What was tried, who liked it and whether to carry on."""
from scripts.individual_accounts_replay import routines
from scripts.memory_continuity_replay import GROUPS, trial
from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run


def exchanges():
    yield from list(routines())[3:]
    history = (("user", "I used to start our weekend lunches."),
               ("assistant", "How about earlier lunches instead?"),
               ("user", "We tried earlier lunches this week."),
               ("assistant", "I really enjoyed earlier lunches."))
    yield Case("lunch", "stop, no alternate preference",
               "I'd like us to stop doing earlier lunches.",
               history=history), (
        "Who suggested earlier lunches? Did we try them, and do we both want to keep them?")


if __name__ == "__main__":
    GROUPS["CN72"] = exchanges
    run(trial, embedding=True)
