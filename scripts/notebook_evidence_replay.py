"""CN86. Reconcile a provisional legacy note with real subsequent extraction."""
from contextlib import closing
import json
import os

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import capture_inline_memories
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import KEY, Case, local_transport, records, trace
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


COFFEE = "Mira prefers coffee without sugar."
MIX = "Mira prefers instrumental music while studying."
CASES = (
    (Case("exact", "same claim", "I prefer coffee without sugar.", COFFEE),
     "How do I like my coffee?"),
    (Case("once", "one occasion", "I took my coffee without sugar for this one tasting.", COFFEE),
     "Is that how I always take my coffee or was it just for that tasting?"),
    (Case("opposite", "opposite", "I prefer coffee with sugar.", COFFEE),
     "How do I like my coffee?"),
    (Case("study", "same claim", "I prefer instrumental music while studying.", MIX),
     "What music do I prefer while studying?"),
    (Case("task", "narrower", "I prefer instrumental music only when studying maps.", MIX),
     "When exactly do I prefer instrumental music?"),
    (Case("quiet", "opposite", "I prefer silence while studying.", MIX),
     "What do I prefer while studying?"),
)


def snapshot(store):
    rows = records(store)
    for row in rows:
        memory = store.get(row["id"])
        row["receipts"] = (memory.metadata or {}).get("claim_fidelity", {}).get("sources", [])
        row["source"] = memory.source_message_id
    return rows


def exercise(root, client, args, embedder, case):
    path = root / (case.name + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        db.add_message(KEY, "user", case.message)
        aid = db.add_message(KEY, "assistant", "Thanks for telling me.")
        # Deliberately replay an old private tag, never prompt the model to produce one.
        capture_inline_memories("[[remember:" + case.existing + "]]", db=db, store=store,
                                embedder=embedder, session_key=KEY, assistant_message_id=aid,
                                user_name_provider=lambda: "Mira", salience=.6)
        before = snapshot(store)
        assert len(before) == 1 and not before[0]["receipts"]
        worker = MemoryExtractor(
            db, store, embedder, client, model=args.model, think=False,
            min_window_messages=2, max_tokens=2048, context_window=lambda: 8192,
            user_display_name_provider=lambda: "Mira", user_id_provider=lambda: "fiction")
        with trace(store) as (stats, proposals):
            worker.extract_for_session(KEY)
        result = snapshot(store)
        assert db.kv_get(worker._watermark_key(KEY)) == str(aid)
    with closing(MemoryStore(path)) as reopened:
        assert snapshot(reopened) == result
    return dict(case=case.name, seed=args.seed, expected=case.expected, before=before,
                stats=stats, proposals=proposals, stored=result)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        if os.environ.get("AIKO_REPLAY_GROUP") == "CN86":
            from scripts.memory_continuity_replay import compare

            other = (Case("held", "newer preference for paper maps only when hiking",
                          "I prefer paper maps only when hiking.", "Mira prefers paper maps."),
                     "When do I prefer paper maps?")
            for case, question in (*CASES, other):
                compare(root, client, args, embedder, case, question, writer=exercise)
            return
        for case, question in CASES:
            result = exercise(root, client, args, embedder, case)
            recalled = later(root, client, args, embedder, case, question)
            print(json.dumps({**result, **recalled}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
