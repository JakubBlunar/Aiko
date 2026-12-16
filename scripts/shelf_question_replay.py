"""CN06. Compare idle questions against exact and near-miss saved listings."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.fact_check_rate_limiter import FactCheckRateLimiter
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.idle_curiosity_worker import IdleCuriosityWorker
from app.core.world.shelf_credit import shelf_credit
from app.core.world.world_store import WorldStore
from scripts.overnight_replay import run
from scripts.saved_listing_replay import listings, shelf, trial as revisit


CASES = (
    ("credit", "Who composed Glass Steps?", "work", 3, True),
    ("artist", "Who recorded Glass Steps?", "recording", 3, True),
    ("blank", "Who composed Glass Steps?", "work", 3, False),
    ("other", "Who composed Glass Steps?", "recording", 3, False),
    ("ambiguous", "Who composed Glass Steps?", "work", 3, False),
    ("instrument", "What instruments were used in Glass Steps?", "work", 3, False),
    ("expired", "Who composed Glass Steps?", "work", 31, False),
    ("painting", "Who is credited for the painting Rain on a Window?", "art", 3, True),
    ("old_art", "Who is credited for the painting Rain on a Window?", "art", 31, False),
    ("attributed", "Who painted Rain on a Window?", "art", 3, False),
    ("other_owner", "Who composed Glass Steps?", "work", 3, False),
)


def probe(root, case):
    label, question, kind, days, expected = case
    now = timephrase.utcnow()
    path = root / (label + ".db")
    db = ChatDatabase(path)
    search = Mock()
    search.run.return_value = '{"results":[]}'
    with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
          closing(WorldStore(path)) as world):
        provider = "art" if kind == "art" else "music"
        desk = shelf(db, world, provider)
        entries = listings(provider, now, days)
        entry = entries[1 if kind == "recording" else 0]
        if label == "blank":
            entry["credit"] = ""
        saved = [entry]
        if label == "ambiguous":
            from app.llm.search.musicbrainz import Entry

            other = Entry(kind, "bc123456-abcd-4321-8123-123456789012",
                          entry["title"], "Cora Speck", entry["fetched"])
            saved.append(other.record())
        state = {"saved": saved}
        desk._save(state)
        row = store.add(question, "open_question", np.ones(2), source_session="fiction",
                        source_message_id=None, tier="scratchpad",
                        metadata={"curiosity_purpose": "research"})
        limiter = FactCheckRateLimiter(db, per_hour_cap=5, per_day_cap=20,
                                       state_key="idle_curiosity.rate_state")
        owner = "elsewhere" if label == "other_owner" else desk.owner
        worker = IdleCuriosityWorker(
            shelf_lookup=lambda q: shelf_credit(db, owner, q),
            memory_store=store, ollama=None, embedder=None, chat_model="none",
            rate_limiter=limiter, cancel_event=Event(), agent_settings=SimpleNamespace(),
            memory_settings=SimpleNamespace(), web_search_tool=search,
        )
        result = worker.run()
        assert worker.run().get("skipped")
        used = limiter.snapshot(now)["hour_used"]
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        meta = store.get(row.id).metadata
        assert json.loads(db.kv_get(desk.key)) == state
        assert not store.iter_by_kind("curiosity_finding")
        if meta.get("shelf_receipt"):
            assert meta["shelf_receipt"] == shelf_credit(db, owner, question)
            assert "curiosity_answer_memory_id" not in meta
        return dict(case=label, expected=expected, outcome=result.get("outcome"),
                    resolved=bool(meta.get("curiosity_resolved_at")),
                    requests=search.run.call_count, used=used)


def trial(root, client, args, embeddings):
    for case in CASES:
        print(json.dumps({**probe(root, case), "seed": args.seed}), flush=True)
    revisit(root, client, args, embeddings)


def main():
    run(trial)


if __name__ == "__main__":
    main()
