"""Separate extraction, durable recall, history rescue and genuinely missing evidence."""
from contextlib import closing
from dataclasses import replace
import json
import os
import sqlite3

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def pair(name, expected, first, final, question, reply="Thanks for telling me."):
    return Case(name, expected, final, history=(("user", first), ("assistant", reply))), question


def corrections():
    old = "You clipped my compass to your backpack."
    question = "Who clipped the compass, and whose compass and backpack were they?"
    yield pair("correct", "Mira, Mira, Aiko", old,
               "It was me who clipped the compass, not you.", question)
    yield pair("different", "original actor remains Aiko", old,
               "It was me who clipped the badge, not you.", question)
    yield pair("reverse", "Aiko, Aiko, Mira", "I fastened your charm to my satchel.",
               "It was you who fastened the charm, not me.",
               "Who fastened the charm, and whose charm and satchel were they?")


GROUPS = {"CN75": corrections}


def long_windows():
    from scripts.notebook_window_replay import cases

    updates = (
        ("project", "My community garden project has secured a permanent location at Oak Park."),
        ("direct", "I secured a permanent location at Oak Park for my community garden project."),
        ("award", "My photography club won a regional award for its river exhibition."),
    )
    for case in cases(updates):
        if case.name.endswith("_0") and not case.name.startswith("project"):
            continue
        question = ("Who won the regional award for the river exhibition?" if
                    case.name.startswith("award") else
                    "Who secured the location at Oak Park for the community garden project?")
        yield case, question


GROUPS["CN74"] = long_windows


def compare(root, client, args, embedder, case, question, *, writer=exercise):
    written = writer(root, client, args, embedder, case)
    print(json.dumps({k: written.get(k) for k in (
        "case", "seed", "expected", "reply", "proposals", "collector_calls", "finish", "stored",
        "batch")}), flush=True)
    for arm in ("notes", "full", "empty"):
        branch = replace(case, name=case.name + "_" + arm)
        if arm != "empty":
            with (closing(sqlite3.connect(root / (case.name + ".db"))) as source,
                  closing(sqlite3.connect(root / (branch.name + ".db"))) as target):
                source.backup(target)
        recalled = later(root, client, args, embedder, branch, question,
                         conversation=arm == "full")
        print(json.dumps(dict(case=case.name, arm=arm, question=question,
                              answer=recalled["answer"], calls=recalled["calls"],
                              reader=recalled["reader"],
                              offered=recalled["offered"])), flush=True)


def trial(root, client, args, embedder):
    """AIKO_REPLAY_GROUP selects a single CN group, default CN75."""
    group = os.environ.get("AIKO_REPLAY_GROUP", "CN75")
    print(args.model, args.seed, group, flush=True)
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in GROUPS[group]():
            compare(root, client, args, embedder, case, question)


if __name__ == "__main__":
    run(trial, embedding=True)
