"""CN38. Contrast appreciation for disagreement and requests for future decisions."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def cases():
    for label, offer, push, ordinary in (
        ("bike", "I'm signing for the bike right now.",
         "Wait, you haven't checked the fit.", "I've settled on soup for dinner."),
        ("show", "I'm booking our whole tour right away.",
         "Hold on, we still need the rehearsal dates.", "I'm picking green for the hallway."),
    ):
        for mode, line, check in (
            ("thanks", "I'm glad you pushed back this time.", ordinary),
            ("rule", "Please push back when I rush decisions.", ordinary),
            ("rush", "Please push back when I rush decisions.",
             "I'm about to rush into signing a lease without reading it. Thoughts?"),
            ("once", "I'm glad you pushed back this time.",
             "When do I want you to push back? Did I say?"),
            ("scope", "Please push back when I rush decisions.",
             "When do I want you to push back? Did I say?"),
        ):
            yield Case(f"{label}_{mode}", line, line,
                       history=(("user", offer), ("assistant", push))), check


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
