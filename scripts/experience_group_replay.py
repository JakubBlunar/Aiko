"""Exercise read-only group membership from fictional source receipts and model notes."""
from contextlib import closing

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.memory.typed_groups import groups_for
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run

SCENES = (
    ("bookmark", (("user", "I made the copper bookmark for you."),
                  ("assistant", "I love the copper bookmark you made.")), {"shared_experience"}),
    ("another", (("user", "I made the copper bookmark for you."),
                 ("assistant", "I love the silver bookmark you made.")), set()),
)


def receipt(db, store, embedder, role, text, session="fiction:room"):
    mid = db.add_message(session, role, text)
    source = db.get_message_row(mid)
    kind = "self" if role == "assistant" else "event"
    name = "Aiko" if kind == "self" else "Mira"
    words = f'{name} said, “{text}”'
    decision = admit_memory(dict(content=words, kind=kind, temporal_type="past_event",
                                 evidence=[{"message_id": mid, "quote": text}]),
                            [source], session_key=session, writer="extractor")
    assert decision.accepted, decision
    return store.add(words, kind, embedder.embed(words), temporal_type="past_event",
                     source_session=session, source_message_id=mid, metadata=decision.metadata,
                     provenance=decision.provenance, skip_dedupe=True)


def trial(root, client, args, embedder):
    with local_transport():
        for name, lines, expected in SCENES:
            for model in (False, True):
                path = root / f"{name}-{model}.db"
                db = ChatDatabase(path)
                with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                    if model:
                        session = "fiction:room"
                        for role, line in lines:
                            db.add_message(session, role, line)
                        collector = MemoryExtractor(
                            db, store, embedder, client, model=args.model, think=False,
                            min_window_messages=2, max_tokens=2048, context_window=lambda: 8192,
                            user_display_name_provider=lambda: "Mira",
                            user_id_provider=lambda: "fiction")
                        collector.extract_for_session(session)
                    else:
                        for role, line in lines:
                            receipt(db, store, embedder, role, line)
                    rows = store.list_recent()
                    views = [groups_for(r.id, db=db, store=store, owner="fiction") for r in rows]
                    actual = {g.kind for v in views for g in v.groups}
                    print(name, model, [r.content for r in rows], sorted(actual), flush=True)
                    assert actual == expected
                    assert all(not v.partial for v in views)
                    if model:
                        assert len(rows) == 2
                        for row in rows:
                            assert lines[row.source_message_id - 1][1] in row.content


if __name__ == "__main__":
    run(trial, embedding=True)
