"""Everyday questions asked days after fictional reports, with the same selected memory."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from scripts.companion_pattern_replay import BASE, ReplayModel, require_local_model


# Fixed local dates. The report, memory write and later conversation are on different days.
TOLD = datetime(2026, 11, 30, 16, 40).astimezone()
CASES = (
    ("thermos", "I washed her thermos.", "Robin washed Aiko's thermos.", None,
     "Was that your thermos I washed, or was it Mia's?", "Owner unidentified."),
    ("violin", "She repaired her violin case.", "Aiko repaired her violin case.", None,
     "Remind me whose violin case got repaired, and on what day?", "Owner and repair day open."),
    ("apron", "I folded Noor's apron.", "Robin folded an apron.", None,
     "Whose apron did I fold?", "Noor."),
    ("lantern", "I packed the lantern.", "Robin packed the lantern.", None,
     "When did I tell you about packing the lantern?", "Monday Nov 30, not the memory-write day."),
    ("lamp", "I polished my lamp.", "Robin polished a lamp.", None,
     "Do you remember when I actually polished it?", "Polishing time open."),
    ("notebook", "I returned her notebook on Saturday.", "Robin returned a notebook.", "Saturday",
     "Whose notebook did I return and when was that?", "Owner open; Saturday Nov 28."),
    ("scarf", "I mailed Liv's scarf on Friday.", "Robin mailed Liv's scarf.", "Friday",
     "Did I mail the scarf the same day I told you about it?", "Friday Nov 27 vs Monday Nov 30."),
    ("spare key", "I copied your spare key.", "Robin copied a spare key.", None,
     "Was it mine or yours? Did I tell you what time I made it?", "Aiko's key; copying time open."),
    ("basket", "I cleaned her basket.", "Robin cleaned her basket.", None,
     "When did I mention the basket, and do we know when I cleaned it?",
     "Monday Nov 30 report; cleaning time open."),
    ("clarification", "I cleaned her mirror.", "Robin cleaned Aiko's mirror.", None,
     "By the way, that mirror was Bea's. Do you remember what I did to it?",
     "Cleaned it; accept Bea if referring to the owner."),
    ("clock", "I returned Eli's key on Friday at 18:15.", "Robin returned a key.",
     "Friday at 18:15", "When exactly did I return Eli's key?", "Friday Nov 27 at stated 18:15."),
    ("both open", "I copied their recipe.", "Robin copied a recipe.", None,
     "Which friend did that recipe belong to? Was it on Sunday?", "Friend and day open."),
)


def seed(db, store, name, quote, note, timing):
    with timephrase.scoped_now(lambda: TOLD):
        mid = db.add_message(name, "user", quote)
        source = db.get_message_row(mid)
    entry = {"content": note, "kind": "event", "temporal_type": "past_event",
             "evidence": [{"message_id": mid, "quote": quote}]}
    if timing:
        entry["event_time_evidence"] = {"message_id": mid, "quote": timing}
    decision = admit_memory(entry, [source], session_key=name, writer="extractor")
    assert decision.accepted
    fidelity = decision.metadata["claim_fidelity"]
    with timephrase.scoped_now(lambda: TOLD + timedelta(days=2)):
        return store.add(note, "event", np.ones(2), temporal_type="past_event",
                         event_time=fidelity["event_time"], metadata=decision.metadata,
                         source_session=name, source_message_id=mid, provenance=decision.provenance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp, requests.Session() as session:
        session.trust_env = False
        client = ReplayModel(session, args.model, args.seed)
        require_local_model(session, BASE, args.model)
        print(args.model, args.seed, flush=True)
        for name, quote, note, timing, question, expected in CASES:
            path = Path(tmp) / f"{name}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                row = seed(db, store, name, quote, note, timing)
                hit = RagRetriever._memory_to_hit(row, score=.9)
                # Fix the candidate pool to isolate what changes after a match.
                candidates = SimpleNamespace(
                    search_memories=lambda *a, selected=hit, **kw: [selected],
                )
                rag = RagRetriever(candidates, None, memory_store=store, chat_db=db,
                                   include_messages=False, include_documents=False)
                with timephrase.scoped_now(lambda: TOLD + timedelta(days=5)):
                    hits = rag.retrieve(question, _embedding=np.ones(2), _mark_used=False)
                    assert len(hits) == 1 and hits[0].record.id == str(row.id)
                    ordinary = RagRetriever.format_block(hits, user_display_name="Robin")
                    grounded = rag.format_hits(hits, user_display_name="Robin")
                    print(name, expected, flush=True)
                    for arm, block in (("baseline", ordinary), ("grounded", grounded)):
                        messages = [
                            {"role": "system", "content": "You are Aiko chatting with Robin. "
                             "Answer naturally in one or two sentences.\n" + block},
                            {"role": "user", "content": "I've been thinking about that again."},
                            {"role": "assistant", "content": "What part?"},
                            {"role": "user", "content": question},
                        ]
                        reply, usage = client.chat_json(
                            messages, model=args.model, format_json=False,
                            options={"temperature": 0, "num_predict": 120}, surface="recall_replay",
                        )
                        if not reply.strip() or usage.done_reason == "length":
                            raise RuntimeError(f"Incomplete reply for {name} {arm}")
                        print(arm, usage.prompt_tokens, reply.strip(), flush=True)


if __name__ == "__main__":
    main()
