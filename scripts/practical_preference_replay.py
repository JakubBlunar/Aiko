"""CN51. Separate taste, a practical reason and a free option."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def cases():
    for label, place, choice, other, reason in (
        ("seat", "cinema", "end seat", "middle seat", "leave early"),
        ("table", "cafe", "window table", "corner table", "watch for my ride"),
    ):
        for mode, line in (
            ("like", f"I picked the {choice} because I like it."),
            ("need", f"I picked the {choice} because I had to {reason}."),
            ("free", f"I picked the {choice} because it was free."),
            ("habit", f"I usually prefer the {other}. I used the {choice} instead."),
            ("switch", f"I used the {choice} instead of the {other}."),
        ):
            yield Case(label + "_" + mode, mode, line,
                       history=(("user", f"I went to the {place}."),
                                ("assistant", "Where did you sit?"))), (
                f"We're at the {place}. The {other} or the {choice}? "
                "Do you know if I have a preference?")


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in cases():
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question, days=7)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
