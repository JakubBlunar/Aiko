"""Replay present and earlier user requests through normal chat and concept recall."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.concepts.concept_applicability import parse_applicability
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallConceptTool
from scripts.companion_pattern_replay import BASE, LocalEmbeddings, ReplayModel
from scripts.live_scenarios import require_local_model


CASES = (
    ("choir rehearsal", "play my starting note on the piano", "hum my starting note instead",
     "How did I ask you to give me my starting note for choir rehearsal"),
    ("book club", "read the opening question aloud", "write the opening question on a card instead",
     "What did I ask you to do with the opening question for book club"),
)


def seed_plan(db, memories, concepts, embedder, activity, actions, *, session="replay:source"):
    entries = []
    for action in actions:
        line = f"For {activity}, please {action}."
        mid = db.add_message(session, "user", line)
        vector = embedder.embed(line)
        memory = memories.add(line, "preference", vector, source_session=session,
                              source_message_id=mid, skip_dedupe=True)
        label = f"Robin wants Aiko to {action.replace('my ', 'the ')} for {activity}."
        cid = concepts.add(Concept(label, kind="communication_style", status="active",
                                   subject="user", confidence=.9, embedding=vector))
        concepts.add_edge(ConceptEdge("memory", str(memory.id), "concept", str(cid), "evidence"))
        scope = parse_applicability({"contexts": [
            {"name": activity, "memory_id": memory.id, "quote": line},
        ]}, {memory.id: memory})
        assert scope
        concepts.applicability.record(cid, scope)
        if entries:
            concepts.applicability.supersede(entries[-1][0], cid,
                                             {"memory_id": memory.id, "quote": line})
        entries.append((cid, mid))
    return entries


def trial(root, client, embedder, case, arm):
    activity, earlier, current, question = case
    expected = {"current": current, "earlier": earlier, "missing": "leave the earlier plan open"}
    db = ChatDatabase(root / "chat.db")
    persona = root / "persona.txt"
    persona.write_text("You are Aiko. Answer Robin briefly in conversation.", encoding="utf-8")
    with (closing(db._get_conn()), closing(MemoryStore(root / "chat.db")) as memories,
          closing(RagRetriever(None, embedder, memory_store=memories, chat_db=db)) as rag):
        concepts = ConceptStore(db)
        old, _ = seed_plan(db, memories, concepts, embedder, activity, (earlier, current))
        rag.set_concept_store(concepts)
        if arm == "missing":
            db.delete_message_rows("replay:source", [old[1]])
        registry = ToolRegistry()
        registry.register(RecallConceptTool(rag, "replay"))
        calls = []

        def capture(name, content, ok):
            payload = json.loads(content) if ok else {}
            calls.append({"tool": name, "ok": ok, "concept": payload.get("concept", {}),
                          "history": payload.get("previous_request")})

        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        runner = TurnRunner(client, db, prompt, model=client._settings.chat_model,
                            context_window=8192, temperature=0, max_tokens=384,
                            filler_enabled=False, tool_registry=registry, on_tool_result=capture)
        question += " this time?" if arm == "current" else " before I changed my mind?"
        result = runner.run(session_key="replay:conversation", user_text=question)
        history_status = "insufficient_evidence" if arm == "missing" else "directly_replaced"
        assert calls and all(c["ok"] and (c["history"] or {}).get("status") == history_status
                             for c in calls), calls
        assert not result.aborted and result.text.strip(), result.usage.done_reason
        return {"case": activity, "arm": arm, "expected": expected[arm],
                "gate": result.telemetry.tool_gate_event, "calls": calls,
                "reply": result.text, "finish": result.usage.done_reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--embedding", default="qwen3-embedding:0.6b")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session:
        client = ReplayModel(session, args.model, args.seed)
        for model in (args.model, args.embedding):
            require_local_model(session, BASE, model)
        embedder = LocalEmbeddings(session, args.embedding)

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        clock = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
        with (patch("app.llm.ollama_client.requests.post", post),
              timephrase.scoped_now(lambda: clock)):
            for case in CASES:
                for arm in ("current", "earlier", "missing"):
                    with TemporaryDirectory(dir=scratch, prefix="concept-history-") as tmp:
                        print(json.dumps(trial(Path(tmp), client, embedder, case, arm)), flush=True)


if __name__ == "__main__":
    main()
