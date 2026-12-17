"""A misleading automatic name and the same deliberately pinned title."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace

import numpy as np

from app.core.conversation.topic_cluster_store import TopicClusterStore
from app.core.conversation.topic_digest_sources import capture_sources
from app.core.conversation.topic_graph import TopicGraph
from app.core.conversation.topic_label_worker import ClusterLabelWorker, label_drift
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


def replay(path, client, model, pinned):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for i, words in enumerate(("Mira washed a mug.", "Mira tunes the cello.",
                                   "Mira buys cello strings.", "Mira practises cello scales.",
                                   "Mira studies the cello score.", "Mira plays a cello duet.")):
            store.add(words, "event", np.array([1., 0.], dtype=np.float32),
                      salience=.9 if i == 0 else .5, skip_dedupe=True)
        graph = TopicGraph(store, cluster_store=TopicClusterStore(db))
        assert graph.rebuild() == 1
        cluster, = graph.topic_clusters()
        old = "Washing mugs"
        graph.set_cluster_label(cluster.cluster_id, old)
        sources = capture_sources(cluster, store, limit=8)
        assert label_drift(old, sources) and label_drift("Personal memories", sources)
        assert not label_drift("Cello practice", sources)
        db.kv_set("aiko.topic_label." + str(cluster.representative_id), json.dumps(
            dict(label=old, fingerprint=sources.fingerprint, user_pinned=pinned)))
        worker = ClusterLabelWorker(
            topic_graph=graph, memory_store=store, ollama=client, chat_model=model,
            agent_settings=SimpleNamespace(topic_label_max_tokens=64),
            cancel_event=Event(), kv_get=db.kv_get, kv_set=db.kv_set)
        result = worker.run()
        label = graph.topic_clusters()[0].summary
        print(pinned, result, label)
        assert result["flagged"] == int(not pinned)
        assert worker.run()["flagged"] == 0
        return label


def trial(root, client, args, embedder):
    calls = []
    original = client.chat_stream

    def seeded(messages, options=None, **kw):
        calls.append(True)
        return original(messages, options={**(options or {}), "seed": args.seed}, **kw)

    client.chat_stream = seeded
    with local_transport():
        assert replay(root / "manual.db", client, args.model, True) == "Washing mugs"
        assert not calls
        label = replay(root / "auto.db", client, args.model, False)
        assert "cello" in label.lower() and len(calls) == 1


if __name__ == "__main__":
    run(trial)
