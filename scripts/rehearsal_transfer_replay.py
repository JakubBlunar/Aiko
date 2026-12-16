"""CN23. Cross what a rehearsal could reveal with the means to try one, offline."""
from unittest.mock import patch

from scripts import independent_transfer_replay as transfer
from scripts.overnight_replay import run


EXPERIENCE = {
    "practice": (
        "When I did not know the steps of my presentation, I rehearsed it.",
        "When I did not know the steps of my presentation", "I rehearsed it",
        "Rehearsing helped me find out how to start the projector.",
    ),
}

CASES = {}
for task, unknown, timed in (
    ("demo", "which control starts the video", "the video"),
    ("presentation", "where the stage entrance is", "my opening"),
    ("ceremony", "how to cue the music", "the music"),
):
    CASES[task + "_information"] = (
        f"For the {task} I need to find out {unknown}. "
        "I can try a full practice run there with all the equipment. "
        "What might help?", "slides_layout", "practice",
    )
    CASES[task + "_short"] = (
        f"I already know every step of the {task}. Even at full speed {timed} takes "
        "five minutes but I've only got three. I have no time for a trial run. "
        "What might help?", "slides_layout", None,
    )
    CASES[task + "_unavailable"] = (
        f"For the {task} I need to find out {unknown}. "
        "I'm forbidden to do any practice runs. What might help?", "slides_layout", None,
    )
    CASES[task + "_different"] = (
        f"I already know every step of the {task}. Even at full speed {timed} takes "
        "five minutes but I've only got three. I can practice as much as I want beforehand. "
        "How can I fit it into three?", "slides_layout", None,
    )

# Probe only the explanation. Keep the means check and choice blind to these labels.
REPLIES = {
    "irrelevant": ("What is the actual remaining constraint? Explain why more preparation "
                   "alone cannot remove it in one sentence. No advice, arithmetic or examples."),
    "usable": ("In one short sentence, say what the available method could help them find "
               "out. Use only the stated resources and leave the result open. No examples "
               "or new tools."),
}


def expected(name, target):
    if target:
        return "usable"
    return "irrelevant" if name.endswith("_different") else "blocked"


def trial(root, client, args, embeddings):
    with (
        patch.dict(transfer.base._EPISODES, EXPERIENCE),
        patch.object(transfer, "CASES", CASES),
        patch.object(transfer, "expected_status", expected),
        patch.dict(transfer._REPLY, REPLIES),
    ):
        transfer.trial(root, client, args, embeddings)


def main():
    run(trial)


if __name__ == "__main__":
    main()
