"""Replay actual virtual completions, with controlled menus and a free model choice."""
from contextlib import closing, nullcontext
import json
from unittest.mock import patch

from app.core.concepts.choice_observations import observation
from app.core.concepts.pursuit_choices import note_activity
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.pursuit_notes import PursuitNoteWriter
from app.core.world.idle_life_store import IdleLifeStore
from app.core.world.idle_life_trace import trace_run
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import composer, setup, source_plan
from scripts.idle_revision_replay import decide
from scripts.overnight_replay import run


def trial(root, client, args, embeddings):
    """Only independent completions can establish what Aiko chose to do."""
    for case in ("sketch", "poem", "prompted", "direct", "free"):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with (closing(db._get_conn()), closing(WorldStore(path)) as world,
              closing(MemoryStore(path)) as memory):
            setup(world)
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._pursuit_notes = PursuitNoteWriter(memory, embeddings)
            plan = source_plan(world, "writing" if case == "poem" else "art", "omit")
            plan["choice_reason"] = "own_interest"
            actor = "direct_worker" if case == "direct" else "autonomous"
            fixture = patch.object(client, "chat_json", return_value=(json.dumps(plan), {}))
            with (trace_run(IdleLifeStore(db), "away_activity", actor=actor, world=world),
                  fixture if case != "free" else nullcontext()):
                result, _ = decide(worker, client, "draw a kite" if case == "prompted" else "")
            mid = result.get("pursuit_note_id")
        with closing(MemoryStore(path)) as memory:
            note = memory.get(mid) if mid else None
            row = observation(note, note_activity(note)) if note else None
            print(json.dumps({"case": case, "seed": args.seed, "action": result.get("key"),
                              "noted": bool(note), "verified": bool(row),
                              "target": row.target if row else None}), flush=True)
            if case != "free":
                assert note and bool(row) == (case in {"sketch", "poem"}), result
            if row:
                assert observation(note, "tending plants" if note_activity(note) != "tending plants"
                                   else "writing") is None


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
