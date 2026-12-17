"""Exercise topic workers against disposable fictional histories and verified local Ollama."""
from contextlib import closing, contextmanager
from datetime import timedelta
from threading import Event
from types import SimpleNamespace as NS

import numpy as np

from app.core.conversation.topic_digest_sources import current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


@contextmanager
def history(path, client, model, expired=1):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        vector = np.array([1., 0.], dtype=np.float32)
        now = timephrase.utcnow()
        ids = []
        for i, words in enumerate((
            "Mira borrowed a lantern for the campsite.",
            "Mira painted a moth on the lantern.",
            "Mira added a handle to the lantern.",
            "Mira replaced the lantern wick.",
        )):
            until = (now - timedelta(days=1)).isoformat() if i < expired else None
            with timephrase.scoped_now(lambda: now - timedelta(days=35)):
                ids.append(store.add(words, "event", vector, skip_dedupe=True,
                                     relevance_until=until, tier="archive").id)
        cluster = NS(cluster_id=1, representative_id=ids[0], size=len(ids), member_ids=ids)
        kwargs = dict(
            topic_graph=NS(persistent=True, topic_clusters=lambda: [cluster],
                           dense_cluster_ids=lambda n: [1]),
            memory_store=store, ollama=client, chat_model=model, cancel_event=Event(),
            embedder=NS(embed=lambda _: vector),
            agent_settings=NS(topic_digest_min_cluster_size=3, topic_digest_max_per_run=1),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
        )
        yield TopicDigestWorker(**kwargs), cluster, store, kwargs


def trial(root, client, args, embedder):
    calls = []
    original = client.chat_stream

    def seeded(messages, options=None, **kw):
        calls.append(messages[-1]["content"])
        return original(messages, options={**(options or {}), "seed": args.seed}, **kw)

    client.chat_stream = seeded
    with local_transport():
        for expired in (1, 2):
            calls.clear()
            with history(root / f"{expired}.db", client, args.model, expired) as setup:
                worker, cluster, store, _ = setup
                result = worker.run()
                if expired == 2:
                    assert not calls and not result["written"]
                    print("insufficient evidence: skipped")
                    continue
                assert len(calls) == 1 and "campsite" not in calls[0]
                assert result["written"], result
                row = store.get(worker.digest_for_cluster(1))
                assert cluster.representative_id not in row.metadata["source_ids"]
                text = current_digest_text(row, store, timephrase.utcnow())
                assert text and "campsite" not in text and "lantern" in text.lower(), text
                print("recall", text)
                expired_receipt = dict(row.metadata["summary_claims"],
                                       valid_until=(timephrase.utcnow() - timedelta(hours=1))
                                       .isoformat())
                store.update(row.id, metadata={"summary_claims": expired_receipt},
                             metadata_merge=True)
                assert worker.run()["repaired"] == 1
                assert worker.digest_for_cluster(1) == row.id
                assert current_digest_text(store.get(row.id), store, timephrase.utcnow())
                assert worker.run()["reused"] == 1 and len(calls) == 2
                print("expired receipt repaired in place and reused")


if __name__ == "__main__":
    run(trial)
