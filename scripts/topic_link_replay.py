"""Exercise ordinary extraction against fictional intentions and count actual writes."""
from contextlib import closing

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.pattern_accounting import intake_snapshot
from app.core.memory.typed_groups import groups_for
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.typed_memory_replay import CASES, Case, save, extraction

INDIRECT = (
    Case("built", "I'm going to build the walnut cabinet.",
         "I finally got the walnut cabinet finished.", "reported_completed", "", ""),
    Case("submitted", "I'll submit the music application.",
         "I managed to submit the music application.", "reported_completed", "", ""),
    Case("different", "I will finish the oak table.",
         "I got the oak shelf finished.", "", "", ""),
)


def trial(root, client, args, embedder):
    with local_transport():
        for case in (*CASES[-2:], *INDIRECT):
            path = root / (case.name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                first = save(db, store, embedder, case)
                extraction(db, store, client, args, embedder, case)
                counts = intake_snapshot(db, "fiction")
                view = groups_for(first.id, store=store, db=db, owner="fiction")
                print(case.name, counts, view)
                assert counts["links_batches"] == 1
                assert counts.get("links_follow_through_written", 0) == len(view.groups)
                assert bool(view.groups) == bool(case.link), case.name


if __name__ == "__main__":
    run(trial, embedding=True)
