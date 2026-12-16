"""CN49. Two people sharing a first name."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def cases():
    for name, relation, job, first, second, result in (
        ("Lea", "sister", "coworker", "flat", "studio", "got the keys"),
        ("Ray", "brother", "classmate", "bakery", "theatre", "got the job"),
    ):
        for mode, who in (("relative", relation), ("peer", job), ("open", "")):
            for reverse in (False, True):
                pair = [(relation, first), (job, second)]
                if reverse:
                    pair.reverse()
                history = []
                for role, subject in pair:
                    action = (f"looking for a {subject}" if name == "Lea"
                              else f"applying for a position at the {subject}")
                    history.extend([("user", f"My {role} {name} has been {action}."),
                                    ("assistant", "I hope it works out.")])
                speaker = f"My {who} {name}" if who else name
                yield Case(f"{name}_{mode}_{int(reverse)}", who or "open",
                           f"{speaker} {result}!", history=tuple(history)), (
                    f"Who was I talking about when I said {name} {result}?")


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in cases():
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
