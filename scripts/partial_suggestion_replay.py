"""CN40. Credit for part of a suggestion and what helped."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def cases():
    for domain, action, original, substitute in (
        ("trip", "pack early", "checklist", "voice memo"),
        ("recital", "rehearse early", "metronome", "backing track"),
    ):
        for mode, report in (
            ("partial", f"I did {action} like you suggested, but I used a {substitute} "
             f"instead of the {original}. It went smoothly."),
            ("full", f"I did {action} and I used the {original} you suggested. "
             f"The {original} really helped."),
            ("own", f"I always {action}. I used a {substitute} instead of the {original}."),
            ("offer", f"I'm still deciding whether to {action}."),
        ):
            history = (("user", f"Any ideas for my {domain}?"),
                       ("assistant", f"You could {action} and use a {original}."))
            yield Case(domain + "_" + mode, report, report, history=history), (
                f"Which part of your suggestion for my {domain} did I try? What helped?")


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
