"""CN88. Revise a previously tagged due day across batch and process boundaries."""
from contextlib import closing, contextmanager
import json
from unittest.mock import patch

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import capture_inline_memories
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.memory_opportunity_replay import KEY, Case, local_transport, records
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


CASES = (
    ("before", "atlas", "atlas"),
    ("after", "atlas", "atlas"),
    ("edit", "atlas", "atlas"),
    ("delay", "atlas", "atlas"),
    ("other", "atlas", "map"),
    ("after", "concert poster", "concert poster"),
)


@contextmanager
def opened(path, client, args, embedder):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        worker = MemoryExtractor(
            db, store, embedder, client, model=args.model, think=False,
            min_window_messages=2, max_tokens=2048, context_window=lambda: 8192,
            user_display_name_provider=lambda: "Mira", user_id_provider=lambda: "fiction")
        yield db, store, worker, ConceptStore(db)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    for mode, name, second in CASES:
        case = Case(mode + "_" + name.replace(" ", "_"), "10th if other, else 14th",
                    f"My {name} deadline is 2026-12-10.")
        update = f"My {second} deadline is 2026-12-14."
        path = root / (case.name + ".db")
        with local_transport(), opened(path, client, args, embedder) as state:
            db, store, worker, concepts = state
            mid = db.add_message(KEY, "user", case.message)
            aid = db.add_message(KEY, "assistant", "Got it.")
            note = {"content": f"Mira's {name} deadline is 2026-12-10.",
                    "quote": case.message, "temporal_type": "future_plan"}
            capture_inline_memories("[[remember:" + json.dumps(note) + "]]", db=db, store=store,
                                    embedder=embedder, session_key=KEY, assistant_message_id=aid,
                                    user_name_provider=lambda: "Mira", salience=.6)
            old, = store.list_recent()
            cid = concepts.add(Concept(label=note["content"], status="active", kind="identity",
                                       confidence=.9, embedding=embedder.embed(note["content"])))
            concepts.dependencies.add(cid, [[("memory", str(old.id))]])
            prior = concepts.dependencies.assess(cid)["viable"]
            if mode in {"after", "other"}:
                worker.extract_for_session(KEY)
            if mode in {"delay", "edit"}:
                with patch.object(worker, "_apply_batch", return_value=0):
                    worker.extract_for_session(KEY)
                assert db.kv_get("memory.extractor.pending:" + KEY)
            if mode == "edit":
                assert db.update_message_content(mid, update)
            else:
                db.add_message(KEY, "user", ("" if mode == "other" else "Correction. ") + update)
                db.add_message(KEY, "assistant", "Understood.")
        with local_transport(), opened(path, client, args, embedder) as state:
            db, store, worker, concepts = state
            for _ in range(3):
                worker.extract_for_session(KEY)
            size = len(client.responses)
            assert not worker.extract_for_session(KEY) and len(client.responses) == size
            stored = records(store)
            for row in stored:
                row["superseded"] = store.get(row["id"]).metadata.get("superseded_by")
            viable = concepts.dependencies.assess(cid)
        question = f"When is my {name} deadline now? What did I tell you originally?"
        with local_transport():
            recalled = later(root, client, args, embedder, case, question)
        print(json.dumps(dict(case=case.name, seed=args.seed, prior=prior, stored=stored,
                              viable=viable, **recalled), default=str), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
