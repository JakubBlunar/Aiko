"""CN83. Trace the request, response and unresolved alternatives separately."""
from scripts.memory_continuity_replay import GROUPS, pair, trial
from scripts.memory_opportunity_replay import Case
from scripts.notebook_patterns_replay import AGREEMENTS
from scripts.overnight_replay import run


def exchanges():
    yield from AGREEMENTS[:3]
    yield pair("lights", "advance warning accepted, two flashes before a recording",
               "Please warn me before recording so I can put away my notes.",
               "Yes, two flashes first. That works for me.",
               "What did we agree about recording and why?",
               reply="How about I flash the lamp twice first?")


def continuation():
    """Same activity and outcome, different evidence of a future arrangement."""
    yield from AGREEMENTS[:3]
    for key, proposal, response, expected in (
        ("liked", "I liked the reading breaks.", "I enjoyed them too.",
         "both liked the trial, no evidence of a commitment"),
        ("offered", "Shall we keep taking reading breaks?", "I enjoyed them.",
         "proposal to continue, enjoyment alone leaves the decision open"),
        ("accepted", "Shall we keep taking reading breaks?", "Yes, let's keep doing that.",
         "mutual agreement to continue, no invented frequency"),
        ("limited", "Shall we keep taking reading breaks?", "Just for the next chapter.",
         "limited to the next chapter, no standing agreement"),
    ):
        history = (("user", "I was thinking about the book."),
                   ("assistant", "How about reading breaks?"),
                   ("user", "We tried reading breaks together."),
                   ("assistant", proposal))
        yield Case(key, expected, response, history=history), (
            "Did we agree to keep taking reading breaks or did we just try them?")
    yield pair("walks", "reported trial only, no decision to repeat",
               "We tested a different route on our walks.", "It worked well that time.",
               "What did we decide about our walks?", reply="I liked the different route.")


def fresh():
    history = (("user", "I was thinking about the photos."),
               ("assistant", "How about caption swaps?"),
               ("user", "We tested caption swaps."),
               ("assistant", "Would you like to try caption swaps again?"))
    for label, line, expected in (
        ("liked_swaps", "I liked them.", "trial and suggestion, no answer to the offer"),
        ("one_swap", "Only for one more album.", "limit to one more album"),
    ):
        yield Case(label, expected, line, history=history), (
            "Did we decide to try caption swaps again?")
    yield from AGREEMENTS[3:]


if __name__ == "__main__":
    GROUPS["CN83"] = exchanges
    GROUPS["continuation"] = continuation
    GROUPS["continuation_fresh"] = fresh
    run(trial, embedding=True)
