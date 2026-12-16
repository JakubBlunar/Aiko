"""CN83. Trace the request, response and unresolved alternatives separately."""
from scripts.memory_continuity_replay import GROUPS, pair, trial
from scripts.notebook_patterns_replay import AGREEMENTS
from scripts.overnight_replay import run


def exchanges():
    yield from AGREEMENTS[:3]
    yield pair("lights", "advance warning accepted, two flashes before a recording",
               "Please warn me before recording so I can put away my notes.",
               "Yes, two flashes first. That works for me.",
               "What did we agree about recording and why?",
               reply="How about I flash the lamp twice first?")


if __name__ == "__main__":
    GROUPS["CN83"] = exchanges
    run(trial, embedding=True)
