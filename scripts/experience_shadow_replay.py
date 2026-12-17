"""Compare a normal expansion slot and the optional typed neighbor without a chat call."""
from contextlib import closing

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.experience_group_replay import receipt
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.typed_memory_replay import Case, compare_visible, retrieve


def trial(root, client, args, embedder):
    with local_transport():
        path = root / "comparison.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            action = receipt(db, store, embedder, "user", "I built the garden arch.")
            scenarios = (
                ("user", "I built the garden arch because I wanted a shady seat.",
                 "Why did I build the garden arch?", "personal_significance"),
                ("assistant", "I love the garden arch you built.",
                 "Did you like the garden arch I built?", "shared_experience"),
            )
            parts = [receipt(db, store, embedder, r, text) for r, text, _, _ in scenarios]
            for part, (_, _, question, kind) in zip(parts, scenarios, strict=True):
                case = Case("arch", "", "", "", question, "")
                rag, query, hits, _ = retrieve(db, store, embedder, case, action, part)
                before = [h.record.id for h in hits]
                comparison = compare_visible(rag, store, db, query, hits)
                print(kind, comparison, flush=True)
                assert [h.record.id for h in hits] == before
                assert comparison["status"] == "would_add"
                assert comparison["candidate"] == part.id
                assert comparison["candidate_kind"] == kind
                assert compare_visible(rag, store, db, query, hits, spare=0)[
                    "status"] == "keep_selection"
                assert not action.use_count and not part.use_count


if __name__ == "__main__":
    run(trial, embedding=True)
