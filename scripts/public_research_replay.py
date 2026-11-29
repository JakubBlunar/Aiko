"""Paired fictional research questions through the production rewriter and outbound guard."""
import argparse

import requests

from app.core.memory.query_reformulation import make_reformulator, reformulate_query_for_search
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


def reply_check(client, model):
    """Exercise promotion with the same fictional source and two different replies."""
    from threading import Event
    from types import SimpleNamespace
    from app.core.proactive.idle_knowledge_worker import IdleKnowledgeWorker

    worker = IdleKnowledgeWorker(
        ollama=client, chat_model=model, cancel_event=Event(), memory_store=None, embedder=None,
        web_search_tool=None, rate_limiter=None, agent_settings=SimpleNamespace(),
        memory_settings=SimpleNamespace(), topic_graph_provider=lambda: None,
        kv_get=lambda key: None, kv_set=lambda key, value: None,
    )
    query = "When did the Bellweather Observatory open?"
    passage = "The Bellweather Observatory opened in 1932. Its dome was painted blue."
    hits = [{"title": "Observatory history", "url": "https://example.org", "snippet": passage}]
    success = True
    for reply, answered in [("It opened in 1932.", True), ("I could only find its name.", False)]:
        facts = [f.text for f in worker._distil(query, hits, reply=reply) or [] if f.support]
        passed = (any("1932" in fact for fact in facts) and all("blue" not in fact.lower()
                  for fact in facts)) if answered else not facts
        print("PASS" if passed else "FAIL", "reply evidence", repr(reply), facts)
        success &= passed
    return success


def live_check(client, model):
    """Run one real F1 pass with fictional local state and the configured LangSearch credential."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from threading import Event
    from types import SimpleNamespace

    import numpy as np
    from app.core.infra import secret_store
    from app.core.infra.chat_database import ChatDatabase
    from app.core.infra.settings import load_settings
    from app.core.memory.fact_check_queue import FactCheckQueue, claim_revision
    from app.core.memory.fact_check_rate_limiter import FactCheckRateLimiter
    from app.core.memory.idle_fact_checker import IdleFactChecker
    from app.core.memory.memory_store import MemoryStore
    from app.llm.search.langsearch_usage import LangSearchUsage
    from app.llm.search.providers import LangSearchProvider, resolve_api_key
    from app.llm.tools.builtins import WebSearchTool

    settings = load_settings(read_only=True).search
    key = (resolve_api_key(settings.api_key, settings.api_key_env)
           or secret_store.get_secret(secret_store.SEARCH_API_KEY_ACCOUNT))
    usage = LangSearchUsage()
    provider = LangSearchProvider(api_key=key, summary=False, count=2, usage=usage)
    scratch = Path(".tmp-tests")
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="research-replay-") as directory:
        path = Path(directory) / "research.db"
        db = ChatDatabase(path)
        store = MemoryStore(path)
        try:
            queue = FactCheckQueue(db)
            statement = "Studio Ghibli's film My Neighbor Totoro premiered in Japan in 1988."
            row = store.add(statement, "knowledge", np.array([1.0, 0.0], dtype=np.float32))
            queue.enqueue(memory_id=row.id, claim_text="My Neighbor Totoro",
                          claim_kind="proper_noun",
                          claim_sentence=statement, revision=claim_revision(row))
            worker = IdleFactChecker(
                queue=queue, memory_store=store, agent_settings=SimpleNamespace(),
                memory_settings=SimpleNamespace(), ollama=client, chat_model=model,
                web_search_tool=WebSearchTool(provider=provider),
                rate_limiter=FactCheckRateLimiter(db, per_hour_cap=1, per_day_cap=1),
                cancel_event=Event(), user_names_provider=lambda: ["Mira"],
                query_reformulator=make_reformulator(ollama=client, chat_model=model),
            )
            result = worker.run()
            print("Live fact check", result, usage.snapshot())
            receipt = store.get(row.id).metadata.get("fact_check_evidence") or {}
            print("Supporting source", receipt.get("source_url"), receipt.get("supporting_quote"))
            return bool(result.get("checked") and usage.snapshot()["successful_requests"] == 1)
        finally:
            store.close()
            db._get_conn().close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--live-check", action="store_true",
                        help="Send one public film lookup to the official LangSearch API.")
    args = parser.parse_args()
    cases = [
        ("Mira wondered when the film My Neighbor Totoro premiered in Japan.",
         ("my neighbor totoro", "japan")),
        ("Mira wondered when we first watched My Neighbor Totoro together.", ()),
        ("Which fold lets a Miura map open in a single motion?", ("miura", "fold")),
        ("Would Mira enjoy taking our folding map on the trip?", ()),
    ]
    with requests.Session() as session:
        session.trust_env = False
        require_local_model(session, BASE, args.model)
        client = ReplayClient(session, args.model, args.seed)
        rewrite = make_reformulator(ollama=client, chat_model=args.model)
        failures = 0
        for prompt, expected in cases:
            draft = rewrite(prompt)
            result = reformulate_query_for_search(prompt, reformulate_fn=lambda _, q=draft: q,
                                                  user_names=["Mira"])
            passed = (all(term in (result or "").lower() for term in expected)
                      if expected else result is None)
            print("PASS" if passed else "FAIL", repr(prompt), "=>", repr(draft), "=>", repr(result))
            failures += not passed
        failures += not reply_check(client, args.model)
        if args.live_check:
            failures += not live_check(client, args.model)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
