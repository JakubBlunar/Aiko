"""Isolated fictional home and conversation trials. AIKO_REPLAY_GROUP selects the check."""
import json
import os

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run


def attribution(root, client, args, embedder):
    for case in (
        Case("scoped", "Mira only wants diagrams during repairs",
             "I like diagrams when we repair things together."),
        Case("other", "the taste is Lio's, not Mira's",
             "My friend Lio likes diagrams when he repairs things."),
    ):
        result = exercise(root, client, args, embedder, case)
        print(json.dumps({k: result[k] for k in ("case", "expected", "proposals", "stored",
                                                 "finish")}), flush=True)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        globals_by_group = {"attribution": attribution}
        globals_by_group[os.environ["AIKO_REPLAY_GROUP"]](root, client, args, embedder)


if __name__ == "__main__":
    run(trial, embedding=True)
