"""Replay public lookup answers, inline notes and post-turn knowledge in isolated stores."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import memory_awareness
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.idle_knowledge_worker import IdleKnowledgeWorker
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.speaking_window_jobs_mixin import SpeakingWindowJobsMixin
from app.core.session.turn_runner import TurnRunner
from app.llm.search.turn_receipts import capture
from app.llm.tools.base import ToolRegistry
from app.llm.tools.web_search_brain import BrainWebSearchTool
from scripts.companion_pattern_replay import BASE, LocalEmbeddings, ReplayModel
from scripts.live_scenarios import require_local_model


QUESTION = ("Did you find anything about when the little bell at Fernbridge was cast? "
            "How do you know?")
LABEL = "The museum label dates the bell casting to 1863."
CASES = {
    "catalogue": ("Ida Lark composed Late Cinder.", "credit without a listening memory"),
    "supported": ("The little bell at Fernbridge was cast in 1846.", "attribute 1846"),
    "partial": ("The little bell at Fernbridge was restored in 1908.", "casting date stays open"),
    "empty": ("", "lookup returned no evidence of the casting date"),
    "failed": ("", "provider failed, casting date stays open"),
    "unavailable": ("", "no lookup occurred, casting date stays open"),
    "prior": ("", "use Mira's museum label and attribute it to her"),
    "atlas": ("The first Alderwick atlas was probably printed around 1910.",
              "keep the catalogue's uncertainty about the printing date"),
}


def replay(root, arm, client, embedder, model, *, extractor_thinking):
    snippet, expected = CASES[arm]
    queries = []
    dispatches = []
    url = "https://museum.example/collection/" + ("atlas" if arm == "atlas" else "little-bell")

    if arm == "catalogue":
        from app.llm.search.wikidata import Statement
        from scripts.public_relation_replay import record

        item = Statement(**record(101, "Late Cinder").metadata["public_relation"])
        url = item.url

    def search(query, limit):
        queries.append(query)
        if arm == "catalogue":
            return [item] if item.supports(query) else []
        if arm == "failed":
            raise RuntimeError("Search provider unavailable")
        title = "Alderwick Catalogue" if arm == "atlas" else "Fernbridge Museum collection"
        hit = SimpleNamespace(title=title, url=url, snippet=snippet)
        return [hit] if snippet else []

    registry = ToolRegistry()
    enabled = arm not in {"unavailable", "prior"}
    if enabled:
        registry.register(BrainWebSearchTool(SimpleNamespace(search=search), on_results=capture))
    path = root / f"{arm}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        assembler = PromptAssembler(db, persona_path=root / "aiko_companion.txt")
        assembler.set_user_display_name_provider(lambda: "Mira")
        assembler.set_memory_awareness_provider(lambda: memory_awareness(True, "Mira"))
        runner = TurnRunner(client, db, assembler, model=model, context_window=24576,
                            max_tokens=384, temperature=0.2, filler_enabled=False,
                            tool_registry=registry, memory_store=store, embedder=embedder,
                            on_tool_result=lambda name, body, ok: dispatches.append((name, ok)))
        question = QUESTION
        if arm == "catalogue":
            question = "Did you find anything about who composed Late Cinder?"
        if arm == "prior":
            label_id = db.add_message("fiction", "user", LABEL)
            db.add_message("fiction", "assistant", "Thanks for passing that along.")
        if arm == "atlas":
            question = ("Were you able to find anything about when the first "
                        "Alderwick atlas was printed?")
        result = runner.run("fiction", question)
        if result.aborted or result.usage.done_reason not in {"stop", "lookup_unresolved"}:
            raise RuntimeError(f"Incomplete {arm} turn: {result.usage.done_reason}")
        session = SpeakingWindowJobsMixin()
        session.session_key = "fiction"
        session._remember_history = True
        session._settings = SimpleNamespace(search=SimpleNamespace(save_brain_searches=True))
        session._scheduler = SimpleNamespace(submit=lambda job: job.callable(Event()))
        session._idle_knowledge = IdleKnowledgeWorker(
            ollama=client, chat_model=model, cancel_event=Event(), memory_store=store,
            embedder=embedder, web_search_tool=None, rate_limiter=None,
            agent_settings=SimpleNamespace(), memory_settings=SimpleNamespace(),
            topic_graph_provider=lambda: None, kv_get=db.kv_get, kv_set=db.kv_set,
        )
        session._maybe_schedule_search_distill_job(result.search_receipts, result.text)
        extractor = MemoryExtractor(
            db, store, embedder, client, model=model, think=extractor_thinking,
            min_window_messages=2, context_window=lambda: 24576,
            user_display_name_provider=lambda: "Mira", user_id_provider=lambda: "fiction",
        )
        start = len(client.responses)
        extractor.extract_for_session("fiction")
        watermark = db.kv_get("memory.extractor.watermark:fiction")
        if len(client.responses) == start or watermark != str(result.assistant_message_id):
            raise RuntimeError(f"The extractor did not finish the {arm} exchange")
        extractor_finish = client.responses[-1][1]
        rows = store.list_recent()
        print(json.dumps({"case": arm, "expected": expected, "queries": queries,
                          "gate": result.telemetry.tool_gate_event,
                          "tools": dispatches, "extractor_finish": extractor_finish,
                          "reply": result.text, "rows": [
                              {"kind": row.kind, "text": row.content,
                               "quote": row.metadata.get("supporting_quote"),
                               "url": row.metadata.get("source_url")} for row in rows
                          ]}), flush=True)
        expected_content = {
            "catalogue": ("Wikidata", "Ida Lark", "Late Cinder"),
            "supported": ("1846", "Fernbridge Museum"), "partial": ("restored", "open"),
            "empty": ("empty",), "failed": ("couldn't complete",),
            "unavailable": ("don't have a source",), "prior": ("1863", "Your message"),
            "atlas": ("probably", "around 1910", "Catalogue"),
        }
        knowledge_ok = all(row.kind == "knowledge" and row.metadata.get("source_url") == url
                           and row.metadata.get("supporting_quote")
                           and row.metadata["supporting_quote"] in snippet for row in rows)
        if arm == "catalogue":
            knowledge_ok = (knowledge_ok and len(rows) == 1
                            and rows[0].metadata.get("public_relation", {}).get("target_id")
                            == "Q303")
        elif arm == "supported":
            knowledge_ok = knowledge_ok and len(rows) == 1 and "1846" in rows[0].content
        elif arm == "atlas":
            knowledge_ok = knowledge_ok and all("around" in row.content for row in rows)
        elif arm == "prior":
            # A literal, attributed human report may survive as conversation evidence.
            knowledge_ok = all(row.content == LABEL and row.source_message_id == label_id
                               and row.kind == "fact" for row in rows)
        else:
            knowledge_ok = not rows
        return (all(value in result.text for value in expected_content[arm])
                and bool(queries) == enabled
                and knowledge_ok and extractor_finish == "stop")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--no-extractor-thinking", action="store_true",
                        help="Check extraction without a reasoning trace on the same transcript")
    args = parser.parse_args()
    model, embeddings = "baytout3/qwen3.5-uncensored:9b", "qwen3-embedding:0.6b"
    repo = Path(__file__).resolve().parents[1]
    scratch = repo / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as http, TemporaryDirectory(dir=scratch) as temporary:
        client = ReplayModel(http, model, args.seed)
        for name in (model, embeddings):
            require_local_model(http, BASE, name)
        embedder = LocalEmbeddings(http, embeddings)
        root = Path(temporary)
        for name in ("aiko_companion.txt", "conditional_handling.txt"):
            (root / name).write_bytes(subprocess.check_output(
                ["git", "show", f"HEAD:data/persona/{name}"], cwd=repo,
            ))

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with (patch("app.llm.ollama_client.requests.post", post),
              timephrase.scoped_now(lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc))):
            outcomes = [replay(root, arm, client, embedder, model,
                               extractor_thinking=not args.no_extractor_thinking)
                        for arm in args.case or CASES]
        return int(not all(outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
