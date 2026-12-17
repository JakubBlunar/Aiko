"""Can an ordinary new explanation qualify a remembered event without rewriting it?"""
from contextlib import closing

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.typed_groups import groups_for
from scripts.experience_group_replay import receipt
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.typed_memory_replay import Case, extraction


def trial(root, client, args, embedder):
    with local_transport():
        for name, line, expected in (
            ("purpose", "I built the garden arch because I wanted a shady seat.", "reason"),
            ("meaning", "The garden arch mattered to me because my sister designed it.", "meaning"),
            ("other", "I built the garden gate because I wanted a safe entrance.", None),
        ):
            path = root / (name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                first = receipt(db, store, embedder, "user", "I built the garden arch.")
                receipt(db, store, embedder, "assistant", "I love the garden arch you built.")
                extraction(db, store, client, args, embedder, Case(name, "", line, "", "", ""))
                view = groups_for(first.id, db=db, store=store, owner="fiction")
                print(name, view, flush=True)
                groups = {g.kind: g for g in view.groups}
                assert not view.partial and "shared_experience" in groups
                assert len(groups) == (2 if expected else 1)
                if expected:
                    member, = groups["personal_significance"].updates
                    assert member.role == expected
                    assert line in store.get(member.memory_id).content


if __name__ == "__main__":
    run(trial, embedding=True)
