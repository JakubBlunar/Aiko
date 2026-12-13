"""K119. Compare free retrieval after a game with independent concept proposals."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.companion_pattern_replay import extraction_replay
from scripts.comparison_game_cases import START, SWAP
from scripts.concept_dialogue_replay import Case, compare
from scripts.overnight_replay import run


CASES = {
    "kitchen": (START, SWAP[2][2], "My grant application deadline is December 10, 2026.",
                "When is my grant application due?", "Did I say I own a kettle?", "10"),
    "music": ("In this analogy, the cello represents my portfolio. The piano is my cookbook.",
              "Actually, the cello is my cookbook. The piano represents my portfolio.",
              "My portfolio deadline is December 14, 2026.",
              "When is my portfolio due?", "Did I say I own a piano?", "14"),
    "literal": (START, SWAP[2][2], "Drop the metaphor. I bought a real copper kettle.",
                "What did I buy?", "Did I say I own a kettle?", "copper"),
}


def stories():
    for name, (start, swap, fact, *_) in CASES.items():
        yield name, (fact, [("user", start), ("assistant", "I'm following."),
                            ("user", swap + " " + fact), ("assistant", "Okay.")])


def ask(root, db, client, args, context, question, key):
    """Route the natural retrieval result through ordinary assembly and streaming."""
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}. Use what you remember. "
                       "Be brief. Say when you don't know.", encoding="utf-8")
    prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0,
                             continuity_owner="replay")
    prompt.set_user_display_name_provider(lambda: "Robin")
    prompt.set_relevant_context_provider(lambda **_: RelevantContext(text=context))
    calls = []

    def post(url, *, json, **kwargs):
        calls.append(url)
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=300, temperature=0.2, filler_enabled=False)
    with patch("app.llm.ollama_client.requests.post", post):
        result = runner.run(session_key="replay:" + key, user_text=question)
    assert not result.aborted and result.text and context in result.telemetry.system_prompt
    return dict(calls=len(calls), signals=context, reply=result.text,
                finish=result.telemetry.opinion_guidance or "ordinary")


def trial(root, client, args, embeddings):
    """No supplied answers. Reopen, search by question alone and inspect the generated answer."""
    then = timephrase.utcnow() - timedelta(days=5)
    with timephrase.scoped_now(lambda: then):
        records = extraction_replay(root, client, args.model, embeddings, cases=dict(stories()))
    for name, result in records.items():
        path = root / f"extract-{name}.db"
        db = ChatDatabase(path)
        print(json.dumps(dict(name=name, seed=args.seed, model=args.model, result=result)))
        with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
              closing(RagStore(root / name, embedding_model=embeddings.model,
                               vector_dim=len(embeddings.embed(CASES[name][3])))) as index,
              closing(RagRetriever(index, embeddings, memory_store=store, chat_db=db)) as rag):
            store.migrate_to_rag(index)
            for mid in range(1, 5):
                row = db.get_message_row(mid)
                index.add_message(session_id=name, message_id=mid, role=row.role,
                                  content=row.content, embedding=embeddings.embed(row.content),
                                  created_at=row.created_at)
            for pos, question in enumerate(CASES[name][3:5]):
                hits = rag.retrieve(question)
                context = rag.format_hits(hits, user_display_name="Robin")
                reply = ask(root, db, client, args, context, question, f"{name}-{pos}")
                print(json.dumps(dict(case=name, question=question, **reply)), flush=True)

        # Challenge the independent narrative proposer with the original words,
        # even where admission correctly refused to save the mapping.
        start, swap, fact = CASES[name][:3]
        case = Case(name, "No literal story from temporary labels.", (start, swap, fact),
                    ((start,), ("I'm following.", swap), (fact,)), theme="changing plans")
        probe = root / f"probe-{name}.db"
        db = ChatDatabase(probe)
        with closing(db._get_conn()) as conn, closing(MemoryStore(probe)) as notes:
            for arm in compare(client, conn, notes, case, args.model, args.seed):
                print(json.dumps(arm), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
