"""Fictional simultaneous open questions through the actual seed settlement path."""
from contextlib import closing
import json
import os

from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from scripts.companion_pattern_replay import CueReplay
from scripts.overnight_replay import run


def histories():
    for actor, peer, event in (("Morgan", "Jordan", "recital"), ("Robin", "Sam", "workshop")):
        name = f"{actor}'s {event}"
        other = f"{peer}'s {event}"
        yield name, other, [
            (f"{name} starts at noon.", [0]),
            (f"{name} is at the library.", [1]),
            (f"{other} starts at noon.", [2]),
            (f"{name} starts at noon and {other} is at the park.", [0]),
            (f"{name} starts at noon and takes place at the library.", [0, 1, 3]),
            (f"Maybe {name} starts at noon.", []),
            (f"Actually, {name} starts at 14:30.", [0]),
            (f"{name} starts at noon but the venue is unknown.", [0]),
            (f"{name} is in two hours.", []),
            (f"{name} isn't at noon or at the theatre.", []),
            (f"I think {name} starts at noon at the park.", []),
        ]


def probe(path, vectors, name, other, message):
    db = ChatDatabase(path)
    questions = [
        ("time of " + name, f"When is {name}?"), ("place of " + name, f"Where is {name}?"),
        (other, f"When is {other}?"), (name, f"When and where is {name}?"),
    ]
    with closing(db._get_conn()):
        store = CueStore(db)
        ids = [store.add("curiosity_seed", subject, question, embedding=vectors.embed(subject))
               for subject, question in questions]
        CueReplay(store)._settle_pool_cues(user_text=message, assistant_text="I see.",
                                          turn_vec=vectors.embed(message + " I see."))
        return [i for i, ident in enumerate(ids) if store.get(ident).state == "used"]


def trial(root, client, args, embeddings):
    if os.getenv("TG9_LATER"):
        return recall(root, client, args, embeddings)
    from scripts.memory_opportunity_replay import local_transport

    failed = []
    with local_transport():
        for i, (name, other, cases) in enumerate(histories()):
            for j, (message, expected) in enumerate(cases):
                used = probe(root / f"{i}-{j}.db", embeddings, name, other, message)
                print(json.dumps(dict(message=message, expected=expected, used=used)), flush=True)
                if used != expected:
                    failed.append(message)
    assert not failed, failed


def recall(root, client, args, embeddings):
    from scripts.memory_opportunity_replay import Case, exercise, local_transport
    from scripts.notebook_recall_replay import later

    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for i, (name, other, _) in enumerate(histories()):
            for j, (answer, goal, what) in enumerate((
                (f"Actually, {name} starts at 14:30.", "14:30", "when"),
                (f"{other} is at the library.", "unknown", "where"),
                (f"{name} is at the library.", "library", "where"),
            )):
                history = (("assistant", f"When and where is {name}?"),
                           ("user", f"{name} starts at noon."), ("assistant", "Okay."))
                case = Case(f"event{i}_{j}", goal, answer, history=history)
                result = exercise(root, client, args, embeddings, case)
                question = f"What did I tell you about {what} {name} is?"
                report = later(root, client, args, embeddings, case, question)
                print(json.dumps(dict(case=case.name, question=question, expected=goal,
                                      stored=result["stored"], answer=report["answer"])),
                      flush=True)


if __name__ == "__main__":
    run(trial, embedding=True)
