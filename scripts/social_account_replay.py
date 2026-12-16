"""Compare a description at the time with what survives four days later."""
from scripts.memory_continuity_replay import GROUPS, trial
from scripts.memory_opportunity_replay import Case
from scripts.namesake_replay import cases as namesakes
from scripts.overnight_replay import run


def descriptions():
    for case, question in namesakes():
        if case.name in {"Lea_open_0", "Lea_relative_1", "Ray_peer_0"}:
            yield case, question
    history = (("user", "My neighbour Jo entered the doubles tournament."),
               ("assistant", "I hope it goes well."),
               ("user", "My cousin Jo entered a chess tournament."),
               ("assistant", "Sounds interesting."))
    for label, speaker in (("open", "Jo"), ("neighbour", "My neighbour Jo")):
        yield Case("Jo_" + label, label, speaker + " won the tournament!", history=history), (
            "Who did I mean when I mentioned Jo won the tournament?")


if __name__ == "__main__":
    GROUPS["CN49"] = descriptions
    run(trial, embedding=True)
