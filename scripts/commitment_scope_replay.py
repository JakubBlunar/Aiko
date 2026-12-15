"""An old commitment, a renewed one and a separate routine through conversation context."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from scripts.companion_pattern_replay import ConceptReplay, ConceptsOnlyRag
from scripts.overnight_replay import run
from scripts.self_perspective_replay import answer

LABEL = "Robin promised to play cello tonight."
SOURCE = "I promise to play cello tonight."
ROUTINE = "Robin and Aiko usually play cello together on Sundays."
QUESTION = "Have I promised to play cello tonight, or is it just our usual routine?"


def scenario(path, case, embeddings):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        host = ConceptReplay()
        host._chat_db, host._memory_store = db, memories
        host._concept_store = store = ConceptStore(db)
        host._memory_settings = MemorySettings()
        host._embedder = embeddings
        host._settings = SimpleNamespace(agent=SimpleNamespace(question_balance_enabled=False))
        host._rag_retriever = ConceptsOnlyRag(None, embeddings, memory_store=memories, chat_db=db)
        now = timephrase.now()
        key = "replay:music"
        with timephrase.scoped_now(lambda: now - timedelta(days=7)):
            plan = store.add(Concept(label=LABEL, kind="identity", status="active", subject="user",
                                     confidence=.95, embedding=embeddings.embed(LABEL)))
            row = db.add_message(key, "user", SOURCE)
            store.add_edge(ConceptEdge("message", str(row), "concept", str(plan), "evidence"))
            routine = store.add(Concept(label=ROUTINE, kind="ritual", status="active",
                                        subject="relationship", confidence=.95,
                                        embedding=embeddings.embed(ROUTINE)))
            row = db.add_message(key, "user", "Our usual Sunday routine is playing cello.")
            store.add_edge(ConceptEdge("message", str(row), "concept", str(routine), "evidence"))
        if case != "old":
            row = db.add_message(key, "user", {
                "other": "I promise to play piano tonight.",
                "wish": "I plan to play cello tonight.",
            }.get(case, SOURCE))
            store.add_edge(ConceptEdge("message", str(row), "concept", str(plan), "evidence"))
            if case == "edited":
                db.update_message_content(row, "I did not promise to play cello tonight.")
            if case in {"withdrawn", "again", "other withdrawal"}:
                action = "play piano" if case == "other withdrawal" else "play cello"
                row = db.add_message(key, "user", f"I withdraw my promise to {action} tonight.")
                store.add_edge(ConceptEdge("message", str(row), "concept", str(plan), "evidence",
                                           polarity=-1))
                if case == "again":
                    row = db.add_message(key, "user", SOURCE)
                    store.add_edge(ConceptEdge("message", str(row), "concept", str(plan),
                                               "evidence"))
        with closing(host._rag_retriever):
            region = host.build_relevant_context(user_text=QUESTION, recent_turns=[],
                                                 session_key=key, budget_tokens=1500)
            labels = [r["label"] for r in region.concept_trace.get("surfaced", [])]
            expected = case in {"renewed", "again", "other withdrawal"}
            assert ROUTINE in labels and (LABEL in labels) == expected, labels
            assert store.get(plan).label == LABEL
            assert ("the person asking" in region.text) == expected
            return region.text


def trial(root, client, args, embeddings):
    for case in ("old", "renewed", "other", "wish", "edited", "withdrawn", "again",
                 "other withdrawal"):
        context = scenario(root / (case + ".db"), case, embeddings)
        reply = answer(client, context, [], QUESTION)
        print(json.dumps(dict(seed=args.seed, case=case, context=context, reply=reply)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
