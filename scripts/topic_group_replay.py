"""Trace selected sources, local digest drafts, persistence and recall on fictional topics."""
from contextlib import closing
from datetime import timedelta
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.core.conversation.topic_cluster_store import TopicClusterStore
from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


def crowded():
    """Distinguish repeated copies of one message from identical reports on separate turns."""
    for name, item, correction, replacement in (
        ("fair", "Mira was told the stamp fair would be at Old Hall.",
         "Mira corrected the stamp fair venue. It moved from Old Hall to Loom Hall.", "Loom Hall"),
        ("game", "Mira thought the puzzle night was in Room Seven.",
         "Mira corrected the puzzle night location from Room Seven to Room Nine.", "Room Nine"),
    ):
        for repeats in (False, True):
            inputs = [(item, 1 if repeats else i + 1) for i in range(16)] + [(correction, 17)]
            yield f"{name}_{repeats}", inputs, replacement


def trial(root, client, args, _):
    """Fixed geometry deliberately isolates what the topic workers do within one group."""
    print(args.model, args.seed, flush=True)
    stream = client.chat_stream
    vector = np.array([1., 0.], dtype=np.float32)

    def seeded(messages, options=None, **kwargs):
        chunks = []
        for chunk in stream(messages, {**(options or {}), "seed": args.seed}, **kwargs):
            chunks.append(chunk)
            yield chunk
        print("draft", "".join(chunks), flush=True)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for name, records, expected in crowded():
            path = root / (name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                sources = {}
                graph = TopicGraph(store, similarity=.7, min_cluster_size=2,
                                   cluster_store=TopicClusterStore(db))
                for i, (words, key) in enumerate(records):
                    if key not in sources:
                        sources[key] = db.add_message("fiction:earlier", "user", words)
                    store.add(words, "event", vector, skip_dedupe=True,
                              source_session="fiction:earlier", source_message_id=sources[key],
                              salience=.95 if i == 0 else .5)
                    if i == 2:
                        graph.rebuild()
                        store.add_memory_listener(graph.on_memory_added)
                cluster, = graph.topic_clusters()
                assert cluster.size == len(records)
                ids = capture_sources(cluster, store).ids
                labels = capture_sources(cluster, store, limit=8).ids
                assert 17 in ids and 17 in labels
                assert len(ids) == min(len(sources), 16)
                assert len(labels) == min(len(sources), 8)
                worker = TopicDigestWorker(
                    topic_graph=graph, memory_store=store, ollama=client, chat_model=args.model,
                    cancel_event=Event(), embedder=SimpleNamespace(embed=lambda _: vector),
                    agent_settings=SimpleNamespace(topic_digest_min_cluster_size=3),
                    kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira")
                drafts = []
                generate = worker._call_llm

                def tracked(sources, generate=generate, drafts=drafts):
                    drafts.append(generate(sources))
                    return drafts[-1]

                with patch.object(worker, "_call_llm", tracked):
                    first = worker.run()
                    mid = worker.digest_for_cluster(cluster.cluster_id)
                    second = worker.run()
                assert len(drafts) == 1
            later = timephrase.utcnow() + timedelta(days=14)
            with closing(MemoryStore(path)) as reopened:
                saved = reopened.get(mid) if mid else None
                recalled = current_digest_text(saved, reopened, later) if saved else None
                print(json.dumps(dict(case=name, expected=expected, ids=ids, labels=labels,
                                      written=first["written"], reused=second["reused"],
                                      finish=client.last_usage.done_reason,
                                      claims=drafts[0], recalled=recalled)), flush=True)
                assert first["written"] == second["reused"] == 1
                assert any(expected in line and "17]" in line for line in recalled.splitlines())


if __name__ == "__main__":
    run(trial)
