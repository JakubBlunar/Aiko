"""CN90. Compare the notebook, collector and both after losing the conversation window."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3

from scripts.memory_opportunity_replay import CASES, Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


KNOWN = "Mira's regular dance class is at Plum Studio."
HISTORIES = (
    (next(case for case in CASES if case.name == "held_first"),
     "What did I say was a first on stage?", "I just found my old stage programme."),
    (next(case for case in CASES if case.name == "held_routine"),
     "What did I do with the music stand?", "The rehearsal room looks great."),
    (Case("changed", "studio moved, old studio historical",
          "A correction: my regular dance class moved from Plum Studio to Blue Studio.", KNOWN),
     "Where is my regular dance class now?", "I'm heading off to dance class."),
    (Case("known", "covered by existing note",
          "My regular dance class is at Plum Studio.", KNOWN),
     "Where is my regular dance class?", "I'm heading off to dance class."),
    (Case("request", "short hints only while solving puzzles",
          "Remember this: when we do puzzles, please give me a small hint before the answer."),
     "How did I ask you to help with puzzles?", "I'm stumped on this puzzle. Can you help?"),
    (Case("one", "single task, no continuing request",
          "Could you give me a small hint just for this one puzzle?"),
     "Did I ask for hints on every puzzle?", "I want to try a different puzzle."),
)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, direct, natural in HISTORIES:
            for mode in ("collector", "inline", "both"):
                original = replace(case, name=case.name + "_" + mode)
                first = exercise(root, client, args, embedder, original, mode=mode)
                other = replace(original, name=original.name + "_natural")
                # Independent follow-ups. A direct question must not prime the callback.
                with (closing(sqlite3.connect(root / (original.name + ".db"))) as source,
                      closing(sqlite3.connect(root / (other.name + ".db"))) as destination):
                    source.backup(destination)
                asked = later(root, client, args, embedder, original, direct)
                spontaneous = later(root, client, args, embedder, other, natural)
                print(json.dumps({**first, "mode": mode, "direct": asked,
                                  "natural": spontaneous}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
