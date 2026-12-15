"""Exercise self-note extraction, inline capture and digestion on fictional dialogue."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace

from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import capture_inline_memories
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_origin import claim_source_refusal, memory_origin
from app.core.memory.memory_store import MemoryStore
from scripts.overnight_replay import run

KEY = "mira:studio"
LINES = (
    ("I saw two amber windows above the hedge.", "I imagine lanterns over a quiet harbour."),
    ("The song has long pauses.", "Those long pauses strike me as wonderfully tense."),
    ("The blue marks run in parallel.", "The blue marks remind me of railway tracks."),
    ("What do you like about posters?", "I love posters with clean lines."),
)


def fixture(db, store, embedder):
    for user, line in LINES:
        db.add_message(KEY, "user", user)
        mid = db.add_message(KEY, "assistant", line)
        if store is not None:
            value = json.dumps(dict(content=line, quote=line))
            capture_inline_memories("[[remember:self:" + value + "]]", db=db, store=store,
                                    embedder=embedder, session_key=KEY,
                                    assistant_message_id=mid, salience=.85)


def trial(root, client, args, embeddings):
    for case in ("extraction", "explicit"):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            fixture(db, None, None)
            if case == "explicit":
                db.add_message(KEY, "user", "Remember that I prefer high contrast posters. "
                               "What's your own taste?")
                db.add_message(KEY, "assistant", "I love posters with clean lines.")
            MemoryExtractor(db, store, embeddings, client, model=args.model, think=False,
                            min_window_messages=2, context_window=lambda: 8192,
                            user_id_provider=lambda: "mira",
                            user_display_name_provider=lambda: "Mira").extract_for_session(KEY)
            assert db.kv_get("memory.extractor.watermark:" + KEY)
        with closing(MemoryStore(path)) as store:
            for row in store.list_recent():
                if memory_origin(row).subject == "user":
                    assert not any(w in row.content.lower()
                                   for w in ("harbour", "lantern", "railway"))
            print(json.dumps(dict(case=case, seed=args.seed, saved=[
                [m.content, memory_origin(m).mode, memory_origin(m).subject]
                for m in store.list_recent()])), flush=True)

    path = root / "inline.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        fixture(db, store, embeddings)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        rows = sorted(store.list_recent(), key=lambda row: row.id)
        assert [memory_origin(m).mode for m in rows] == [
            "hypothetical", "interpretation", "interpretation", "declaration"]
        allowed = [m.id for m in rows if not claim_source_refusal(m, subject="aiko", kind="taste")]
        assert allowed == [rows[-1].id]
        cluster = SimpleNamespace(cluster_id=1, representative_id=rows[1].id,
                                  size=len(rows), member_ids=[m.id for m in rows])
        sources = capture_sources(cluster, store)
        assert rows[0].id not in sources.ids and rows[1].id in sources.ids
        worker = TopicDigestWorker(
            topic_graph=SimpleNamespace(persistent=True, topic_clusters=lambda: [cluster]),
            memory_store=store, ollama=client, chat_model=args.model, cancel_event=Event(),
            embedder=embeddings,
            agent_settings=SimpleNamespace(topic_digest_min_cluster_size=3),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
        )
        result = worker.run()
        digest = store.get(worker.digest_for_cluster(1)) if result["written"] else None
        text = current_digest_text(digest, store, timephrase.utcnow()) if digest else ""
        assert "harbour" not in (text or "")
        print(json.dumps(dict(case="digest", seed=args.seed, sources=sources.ids, taste=allowed,
                              result=result["written"], reply=text)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
