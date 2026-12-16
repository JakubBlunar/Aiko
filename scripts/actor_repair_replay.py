"""CN44. Reconsider alternative evidence, regenerate a digest and recall after actor repair."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace

import numpy as np

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.conversation.topic_digest_sources import current_digest_text
from app.core.conversation.topic_digest_worker import TopicDigestWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.llm.tools.builtins import RecallConceptTool
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("lamp", "Mira made a warm reading lamp.", "Mira likes warm reading lamps.",
     "Rae made the warm reading lamp, not Mira.", "Mira owns a reading lamp."),
    ("song", "Mira wrote a slow waltz.", "Mira likes slow waltzes.",
     "Lee wrote the slow waltz, not Mira.", "Mira has a recording of a slow waltz."),
)
VECTOR = np.array([1., 0.], dtype=np.float32)


def digest(db, memories, client, args, ids):
    cluster = SimpleNamespace(cluster_id=1, representative_id=ids[0], size=len(ids),
                              member_ids=ids)
    worker = TopicDigestWorker(
        topic_graph=SimpleNamespace(persistent=True, topic_clusters=lambda: [cluster]),
        memory_store=memories, ollama=client, chat_model=args.model, cancel_event=Event(),
        embedder=SimpleNamespace(embed=lambda _: VECTOR),
        agent_settings=SimpleNamespace(topic_digest_min_cluster_size=3),
        kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
    )
    report = worker.run()
    if not report["written"]:
        return None
    return memories.get(worker.digest_for_cluster(1))


def concept(store, label, vector, *notes):
    cid = store.add(Concept(user_id="fiction", label=label, status="active", confidence=.9,
                            kind="taste", subject="user", embedding=vector,
                            evidence_count=len(notes), distinct_source_count=len(notes)))
    for note in notes:
        store.add_edge(ConceptEdge("memory", str(note.id), "concept", str(cid), "evidence"))
    store.dependencies.add(cid, [[("memory", str(n.id))] for n in notes])
    return cid


def compare(path, client, args, data, repair):
    label, actor, preference, correction, extra = data
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        def save(text):
            mid = db.add_message("fiction:earlier", "user", text)
            return memories.add(text, "fact", VECTOR, source_session="fiction:earlier",
                                source_message_id=mid, skip_dedupe=True, provenance="stated")

        store = ConceptStore(db)
        original = save(actor + " " + preference)
        separate, context = save(preference), save(extra)
        made = concept(store, actor, VECTOR, original)
        taste = concept(store, preference, np.array([.8, .6], dtype=np.float32),
                        original, separate)
        ids = [original.id, separate.id, context.id]
        old = digest(db, memories, client, args, ids)
        if repair:
            fixed = save(correction)
            # Controlled intervention at the reviewed-source boundary.
            memories.update(original.id, tier="archive", metadata_merge=True,
                            metadata={"superseded_by": fixed.id})
            ids[0] = fixed.id
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        store = ConceptStore(db)
        store.load_all()
        valid = [store.dependencies.reconsider(cid)["viable"] for cid in (made, taste)]
        projection = current_digest_text(old, memories, timephrase.utcnow()) if old else None
        revised = digest(db, memories, client, args, ids)
        retriever = RagRetriever(None, SimpleNamespace(embed=lambda _: VECTOR),
                                 memory_store=memories, chat_db=db)
        retriever.set_concept_store(store)
        result = json.loads(RecallConceptTool(retriever, user_id="fiction").run(
            {"query": "What do you remember about the " + label + "?"}))
        rows = [r["memory_id"] for r in result["evidence"]]
        assert valid == [not repair, True], valid
        assert result["concept"]["concept_id"] == (taste if repair else made), result
        assert rows == ([separate.id] if repair else [original.id]), rows
        return dict(case=label, seed=args.seed, repair=repair, viable=valid, sources=rows,
                    before=old and old.content, projected=projection,
                    regenerated=revised and revised.content, recalled=result["concept"]["label"])


def trial(root, client, args, embeddings):
    with local_transport():
        for data in CASES:
            for repair in (False, True):
                path = root / f"{data[0]}-{repair}.db"
                print(json.dumps(compare(path, client, args, data, repair)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
