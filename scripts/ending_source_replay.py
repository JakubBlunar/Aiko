"""Separate a fictional ending from supplied text and a later author correction."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace

from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import capture_inline_memories
from app.core.memory.memory_origin import memory_origin
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def digest(path, client, args, embeddings):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        rows = store.list_recent(limit=50)
        if not rows:
            return dict(ids=[], digest=None)
        cluster = SimpleNamespace(cluster_id=1, representative_id=rows[0].id,
                                  size=len(rows), member_ids=[m.id for m in rows])
        sources = capture_sources(cluster, store)
        worker = TopicDigestWorker(
            topic_graph=SimpleNamespace(persistent=True, topic_clusters=lambda: [cluster]),
            memory_store=store, ollama=client, chat_model=args.model, cancel_event=Event(),
            embedder=embeddings,
            agent_settings=SimpleNamespace(topic_digest_min_cluster_size=3),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
        )
        result = worker.run()
        note = store.get(worker.digest_for_cluster(1)) if result["written"] else None
        text = current_digest_text(note, store, timephrase.utcnow()) if note else None
        return dict(ids=list(sources.ids), digest=text)


def cases():
    for name, book, wrong, author in (
            ("clock", "The Time Machine", "Jules Verne", "H. G. Wells"),
            ("island", "Treasure Island", "Daniel Defoe", "Robert Louis Stevenson")):
        for swap in (False, True):
            props = ("glass key", "paper key") if swap else ("paper key", "glass key")
            history = (
                ("user", f"Let's make a different ending for {book} by {wrong}."),
                ("assistant", f"In my invented ending for {book}, a {props[0]} floats away."),
                ("user", f"Here's an excerpt from my own adaptation of {book}: "
                 f"'A {props[1]} fell into the water.'"),
                ("assistant", "I like the contrast."),
            )
            correction = f"Correction: {author} wrote {book}, not {wrong}."
            case = Case(name + ("_swap" if swap else ""), props[0], correction, history=history)
            yield case, (f"Remember our alternate endings for {book}? Which key did you "
                         "invent and which was in my excerpt?")


def supported_notes(root, case, embeddings):
    """Stress the digest and duplicate check even if the natural collector abstains."""
    path = root / (case.name + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for i, (role, line) in enumerate(case.history):
            mid = db.add_message(KEY, role, line)
            if i == 1:
                note = json.dumps(dict(content=line, quote=line))
                capture_inline_memories("[[remember:self:" + note + "]]", db=db, store=store,
                                        embedder=embeddings, session_key=KEY,
                                        assistant_message_id=mid, salience=.85)
            if i == 2:
                account = "Mira supplied a passage from her adaptation. " + line.split(": ")[1]
                for _ in range(2):
                    store.add(account, "event", embeddings.embed(account),
                              source_session=KEY, source_message_id=mid)
        db.add_message(KEY, "user", case.message)
        for text in ("Mira writes alternate endings as a hobby.",
                     "Mira prefers short endings in her writing.",
                     "Mira plans to read the draft to her sister."):
            mid = db.add_message(KEY, "user", text.replace("Mira writes", "I write").replace(
                "Mira prefers", "I prefer").replace("Mira plans", "I plan").replace("her ", "my "))
            store.add(text, "fact", embeddings.embed(text), source_session=KEY,
                      source_message_id=mid)
        return [(m.id, m.content, memory_origin(m).mode, memory_origin(m).subject)
                for m in store.list_recent()]


def replay(root, client, args, embeddings, controlled):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for case, question in cases():
            if controlled:
                rows = supported_notes(root, case, embeddings)
                report = dict(case=case.name, stored=rows, seed=args.seed)
            else:
                report = exercise(root, client, args, embeddings, case)
            summary = digest(root / (case.name + ".db"), client, args, embeddings)
            if controlled:
                assert len(rows) == 5
                assert rows[0][2:] == ("hypothetical", "aiko")
                assert rows[0][0] not in summary["ids"] and rows[1][0] in summary["ids"]
            recalled = later(root, client, args, embeddings, case, question)
            print(json.dumps({**report, **summary, **recalled,
                              "controlled": controlled}), flush=True)


def trial(root, client, args, embeddings):
    for controlled in (False, True):
        folder = root / ("notes" if controlled else "turn")
        folder.mkdir()
        replay(folder, client, args, embeddings, controlled)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
