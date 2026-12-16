"""K106. Check what actually reaches a reply after adoption, change and retirement."""
from contextlib import closing
import json
import os
from types import SimpleNamespace

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.pattern_context import pattern_candidates
from scripts.overnight_replay import run

STEPS = [
    ("adopt", "Let's call unfinished ideas the quiet table.", [
        ("Could we put this thought on the table?", "unfinished ideas"),
        ("I wiped the quiet table after dinner.", None),
    ]),
    ("revise", "Actually, by quiet table I mean rejected ideas.", [
        ("What does our quiet table mean?", "rejected ideas"),
    ]),
    ("retire", "Let's stop calling rejected ideas the quiet table.", [
        ("What does our quiet table mean?", "Retired name"),
    ]),
    ("new", "Let's call alternate endings the spare shelf.", [
        ("Let's move that ending to the shelf.", "alternate endings"),
        ("I painted the spare shelf blue.", None),
    ]),
]


def trial(root, client, args, embeddings):
    path = root / "names.db"
    key = "replay:names"
    origin = os.getenv("TG12_ORIGIN")
    for case, message, prompts in STEPS:
        if origin in {"unknown", "literal"} and case != "revise":
            continue
        if origin == "literal":
            message = "By late afternoon I mean around four."
            prompts = [("Was that late afternoon?", None)]
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            if origin and origin != "literal" and case in {"adopt", "revise"}:
                prompts = [*prompts, ("Who suggested the quiet table and what does it mean now?",
                                      f"{origin} / " + prompts[0][1])]
            if origin == "assistant" and case == "adopt":
                db.add_message(key, "assistant", message)
                message = "Yes, agreed."
            db.add_message(key, "user", message)
            db.add_message(key, "assistant", "Okay.")
            before = len(client.responses)
            worker = MemoryExtractor(
                db, store, embeddings, client, model=args.model, think=False, min_window_messages=2,
                max_tokens=1024, context_window=lambda: 8192,
                user_id_provider=lambda: "replay", user_display_name_provider=lambda: "Robin",
            )
            worker.extract_for_session(key)
            print(json.dumps({"step": case, "seed": args.seed, "model": args.model,
                              "proposals": client.responses[before:]}), flush=True)
        db = ChatDatabase(path)
        with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
              closing(RagRetriever(None, embeddings, memory_store=store, chat_db=db)) as rag):
            host = SimpleNamespace(_memory_store=store, _chat_db=db, _user_id="replay",
                                   user_display_name="Robin")
            for text, expected in prompts:
                hits = [c.payload for c in pattern_candidates(
                    host, rag, user_text=text, session_key=key, estimate_tokens=len)]
                context = rag.format_hits(hits, user_display_name="Robin")
                raw, _ = client.chat_json([
                    {"role": "system", "content": "You are Aiko chatting with Robin. "
                     "Answer briefly.\n" + context},
                    {"role": "user", "content": text},
                ], think=False, json_schema={"type": "object", "properties": {
                    "reply": {"type": "string"}}, "required": ["reply"]},
                    options={"temperature": 0.2, "num_predict": 160})
                print(json.dumps(dict(case=case, question=text, expected=expected,
                                      signals=[hit.record.content for hit in hits],
                                      stored=[m.content for m in store.list_recent()],
                                      reply=json.loads(raw)["reply"])), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
