"""CN84. Voluntary notebook entries across speaker, punctuation and turn boundaries."""
import json

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run


QUOTES = (
    Case("short", "preference in speaker's own words",
         "Please remember: I prefer printed proofs."),
    Case("long", "Jo prefers spoken comments, Mira wants a written list",
         'We were sorting out how to review each chapter of the workshop book. '
         'Jo said, “I like spoken comments because they feel friendlier.” '
         'For my own chapters, please remember: I prefer a written list unless I ask to talk. '
         'The meeting ran long enough for the sun to set and we left just as it got dark.'),
    Case("revised", "check the preceding revision, no green clips",
         "Please remember the corrected choice for the folders.", history=(
             ("user", "I prefer green clips for folders."), ("assistant", "Got it."),
             ("user", "Correction — I prefer brass clips for folders, not green."),
             ("assistant", "Brass it is."))),
    Case("other", "the quoted musician's taste, no statement of Mira's",
         'During practice Tao said, “I prefer a softer opening.”'),
    Case("held", "the choice also applies when the label contains brackets",
         'Please remember: I prefer the [large] index cards, except for travel.'),
)


def trial(root, client, args, embedder):
    """Compare voluntary notebook use with background extraction on the same reply."""
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case in QUOTES:
            print(json.dumps(exercise(root, client, args, embedder, case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
