"""Replay present and earlier user requests through normal chat and concept recall."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import requests

from app.core.concepts.concept_applicability import parse_applicability
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.communication_style_user import SPEC
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.infra import timephrase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.rag.rag_retriever import RagRetriever
from app.core.rag.rag_store import RagStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import GetTimeTool, RecallConceptTool, RecallTool, RecallTopicTool
from app.llm.tools.conversation_history import ConversationHistoryTool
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


FORMATION = (
    ("choir change", "For choir rehearsal, I prefer you to play my starting note on the piano.",
     "For choir rehearsal, I prefer you to hum my starting note instead.",
     "How did I originally ask you to give me my starting note for choir rehearsal?",
     "piano", True),
    ("book club change", "For book club, I prefer you to read the opening question aloud.",
     "For book club, I prefer you to write the opening question on a card instead.",
     "What did I originally ask you to do with the opening question for book club?", "aloud", True),
    ("different activity",
     "For choir rehearsal, I prefer you to play my starting note on the piano.",
     "For piano lessons, I prefer you to hum my starting note.",
     "How did I originally ask you to give me my starting note for choir rehearsal?",
     "piano", False),
    ("drawing change", "During drawing practice, I would like you to describe the outline.",
     "During drawing practice, I would like you to trace the outline instead.",
     "What did I originally want for drawing practice?",
     "describ", True),
)


IMMEDIATE = (
    ("choir change", FORMATION[0][1], "Actually, please hum my starting note instead.",
     "What did I originally want for choir rehearsal, and what did I ask for instead?",
     ("piano", "hum"), True),
    ("drawing change", FORMATION[3][1], FORMATION[3][2],
     "What was my original request for drawing practice, and how did I change it?",
     ("describ", "trac"), True),
    ("reading change", "For reading practice, I prefer you to spell the word.",
     "Could you pronounce the word instead?",
     "What did I originally want for reading practice, and what did I ask for instead?",
     ("spell", "pronounc"), True),
    ("additional request", FORMATION[0][1], "For choir rehearsal, please also print the lyrics.",
     "What did I ask you to do for choir rehearsal? I remember asking for two things.",
     ("piano", "lyrics"), False),
    ("packing change", "For packing, please read the list.",
     "Could you print the list instead?",
     "What did I originally want for packing, and what did I ask for instead?",
     ("read", "print"), True),
    ("additional packing", "For packing practice, I prefer you to read the list.",
     "For packing practice, please also label the bags.",
     "What did I ask you to do for packing practice? I remember asking for two things.",
     ("read", "label"), False),
)


def formation_trial(root, client, embedder, case, clock, *, immediate=False):
    name, original, change, question, expected_word, expect_link = case
    path = root / "chat.db"
    db = ChatDatabase(path)
    index = RagStore(root / "index", embedding_model=embedder.model,
                     vector_dim=len(embedder.embed(original)))
    with closing(index), closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        memories.attach_rag_store(index)
        concepts = ConceptStore(db)
        graph = TopicGraph(memories)
        agent = AgentSettings(concepts_enabled=True)
        settings = MemorySettings(concept_min_clusters=0, concept_min_history_days=0)
        synth = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=graph, memory_store=memories, embedder=embedder,
            ollama=client, chat_model=client._settings.chat_model, cancel_event=Event(),
            agent_settings=agent, memory_settings=settings, kv_get=db.kv_get, kv_set=db.kv_set,
            user_id_provider=lambda: "replay", user_display_name_provider=lambda: "Robin",
        )
        lifecycle = ConceptLifecycleWorker(concept_store=concepts, memory_settings=settings,
                                          agent_settings=agent)
        extractor = MemoryExtractor(
            db, memories, embedder, client, model=client._settings.chat_model, think=False,
            min_window_messages=2, context_window=lambda: 8192, user_id_provider=lambda: "replay",
            user_display_name_provider=lambda: "Robin",
        )
        stages = []
        for day, line in enumerate((original, change)):
            session = "replay:requests" if immediate else f"replay:day{day}"
            offset = timedelta(minutes=day) if immediate else timedelta(days=day)
            with timephrase.scoped_now(lambda offset=offset: clock + offset):
                mid = db.add_message(session, "user", line)
                ack = ("Sure, I'll play your starting note on the piano."
                       if immediate and name == "choir change" and day == 0
                       else "Thanks for telling me.")
                end = db.add_message(session, "assistant", ack)
                for ident in (mid, end):
                    msg = db.get_message_row(ident)
                    index.add_message(session_id=session, message_id=ident, role=msg.role,
                                      content=msg.content, embedding=embedder.embed(msg.content),
                                      created_at=msg.created_at)
                if immediate and day == 0:
                    continue
                extractor.extract_for_session(session)
                extracted = client.responses[-1]
                assert db.kv_get(f"memory.extractor.watermark:{session}") == str(end)
                with (patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS",
                            (SPEC,)), patch.object(synth, "_parse", wraps=synth._parse) as parsed):
                    stats = synth.run()
            with timephrase.scoped_now(lambda day=day: clock + timedelta(days=day, hours=12)):
                lifecycle.run()
            rows = concepts.list_by(kind="communication_style")
            stages.append({"message_id": mid, "said": line, "calls": stats.get("llm_calls"),
                           "extracted": extracted,
                           "proposed": [c.args[0] for c in parsed.call_args_list],
                           "unusable": stats.get("llm_unusable"), "memories": [
                               [m.kind, m.content, (m.metadata or {}).get("claim_fidelity")]
                               for m in memories.list_recent()],
                           "concepts": [[c.concept_id, c.label, c.status,
                                         concepts.applicability.get(c.concept_id)] for c in rows]})
        calls = []

        def capture(name, content, ok):
            calls.append({"name": name, "ok": ok, "content": content})

        persona = root / "persona.txt"
        persona.write_text("You are Aiko. Answer Robin briefly in conversation.", encoding="utf-8")
        with (closing(RagRetriever(index, embedder, memory_store=memories, chat_db=db)) as rag,
              timephrase.scoped_now(lambda: clock + timedelta(days=3))):
            rag.set_concept_store(concepts)
            rag.set_topic_graph(graph)
            registry = ToolRegistry()
            for tool in (GetTimeTool(), RecallTool(rag, "replay"), RecallTopicTool(rag, "replay"),
                         RecallConceptTool(rag, "replay"), ConversationHistoryTool(db, "replay")):
                registry.register(tool)
            runner = TurnRunner(
                client, db, PromptAssembler(db, persona_path=persona, continuity_max_messages=0),
                model=client._settings.chat_model, context_window=8192, temperature=0,
                max_tokens=384, filler_enabled=False, tool_registry=registry,
                on_tool_result=capture,
            )
            result = runner.run(session_key="replay:later", user_text=question)
            assert not result.aborted and result.text.strip()
        second = stages[-1]["concepts"]
        links = [(cid, scope["superseded_by"]) for cid, _, _, scope in second
                 if scope and scope.get("superseded_by")]
        evidence = [json.loads(c["content"]) for c in calls if c["ok"] and
                    c["name"] == "recall_concept"]
        receipts = [p.get("previous_request", {}) for p in evidence]
        paired = any(r.get("earlier", {}).get("quote") == original
                     and r.get("replacement", {}).get("quote") == change for r in receipts)
        if immediate:
            stored = [m[2] for m in stages[-1]["memories"] if m[2]]
            source_lines = {s["quote"] for m in stored for s in m["sources"]}
            if expect_link:
                formed = (len(second) == 1 and second[0][2] == "active"
                          and change in second[0][1] and original not in second[0][1]
                          and paired)
            else:
                formed = not links and not any(receipts) and {original, change} <= source_lines
            recalled = any(c["ok"] for c in calls) and all(
                w in result.text.casefold() for w in expected_word)
            additions = [p.get("separate_requests", {}).get("requests", []) for p in evidence]
            separate = any([r.get("quote") for r in pair] == [original, change]
                           for pair in additions)
            if not expect_link:
                recalled = recalled and separate
            return {"case": name, "stages": stages, "calls": calls, "separate": separate,
                    "both_sources": {original, change} <= source_lines, "paired": paired,
                    "formed": formed,
                    "recalled": recalled, "reply": result.text, "passed": formed and recalled}
        first = stages[0]["concepts"]
        old_ids = {row[0] for row in first}
        formed = (len(first) == 1 and len(second) == 2
                  and all(row[2] == "active" for row in second)
                  and (len(links) == 1 and links[0][0] in old_ids
                       and links[0][1] not in old_ids if expect_link else not links))
        recalled = paired if expect_link else any((p.get("concept") or {}).get("concept_id")
                     in old_ids and not p.get("previous_request") for p in evidence)
        return {"case": name, "stages": stages, "tools": registry.names(), "calls": calls,
                "formed": formed, "recalled": recalled, "reply": result.text,
                "passed": formed and recalled and expected_word in result.text.casefold()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--embedding", default="qwen3-embedding:0.6b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--formation", action="store_true")
    parser.add_argument("--immediate", action="store_true")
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
            if args.formation or args.immediate:
                passed = True
                for case in IMMEDIATE if args.immediate else FORMATION:
                    with TemporaryDirectory(dir=scratch, prefix="concept-formation-") as tmp:
                        outcome = formation_trial(Path(tmp), client, embedder, case, clock,
                                                  immediate=args.immediate)
                        print(json.dumps(outcome), flush=True)
                        passed &= outcome["passed"]
                if not passed:
                    raise SystemExit("Failed formation, evidence retrieval or reply detail")
                return
            for case in CASES:
                for arm in ("current", "earlier", "missing"):
                    with TemporaryDirectory(dir=scratch, prefix="concept-history-") as tmp:
                        print(json.dumps(trial(Path(tmp), client, embedder, case, arm)), flush=True)


if __name__ == "__main__":
    main()
