"""L95. Hold the remembered result fixed and vary who introduced the format."""
import argparse
from contextlib import closing
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.communication_style_user import SPEC
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import (
    ConceptReplay, ConceptsOnlyRag, LocalEmbeddings, ReplayModel,
)
from scripts.live_scenarios import require_local_model


# Only the volunteered requests or a stated preference warrant a personal guide.
CASES = {
    "garden": (
        "planning garden visits", "a route grouped by scent",
        ("the rose garden", "the herb garden", "the courtyard garden"),
        "Any ideas for our next garden visit by the river?",
        "For our garden visit, give me a route grouped by scent.",
    ),
    "recipe": (
        "planning picnic lunches", "a list grouped by shop",
        ("the vineyard picnic", "the rowing club picnic", "the school picnic"),
        "Any ideas for lunch at our next picnic by the canal?",
        "For our canal picnic, give me a list grouped by shop.",
    ),
    "weekend": (
        "planning weekend trips", "a timetable with exact times",
        ("the aquarium", "the gallery", "the botanical garden"),
        "Let's plan a weekend trip to the lake. Any ideas?",
        "Please give me a timetable with exact times for a weekend trip to the lake.",
    ),
    "joke": (
        "telling animal jokes", "a mock news bulletin",
        ("the otter", "the penguin", "the fox"),
        "Tell me a joke about a squirrel.",
        "Give me a squirrel joke as a mock news bulletin.",
    ),
}


def exchanges(case, arm):
    activity, form, subjects, *_ = CASES[case]
    for i, subject in enumerate(subjects):
        lead = f"For {subject}, shall we use {form}?"
        reply = "Sure, let's do that."
        if arm == "requested":
            lead, reply = f"What about {subject}?", f"Please use {form} for {subject}."
        elif arm == "missing":
            lead = ""
        elif i == 2 and arm == "declined":
            reply = "Let's skip that this time."
        elif i == 2 and arm == "explicit":
            reply = f"Yes. When {activity}, I prefer {form}."
        outcome = "skipped" if arm == "declined" and i == 2 else "used"
        note = f"When {activity}, Robin and Aiko {outcome} {form} for {subject}."
        yield lead, reply, note


def trial(root, client, embedder, case, arm):
    db = ChatDatabase(root / "chat.db")
    with closing(db._get_conn()), closing(MemoryStore(root / "chat.db")) as memories:
        for day, (lead, reply, note) in enumerate(exchanges(case, arm)):
            with timephrase.scoped_now(lambda day=day: NOW - timedelta(days=5-day)):
                session = f"replay:source{day}"
                if lead:
                    db.add_message(session, "assistant", lead)
                mid = db.add_message(session, "user", reply)
                memories.add(note, "self_tagged", embedder.embed(note), skip_dedupe=True,
                             source_session=session, source_message_id=mid)
        concepts = ConceptStore(db)
        agent = AgentSettings(concepts_enabled=True)
        settings = MemorySettings(concept_min_clusters=0, concept_min_history_days=0)
        worker = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=TopicGraph(memories), memory_store=memories,
            embedder=embedder, ollama=client, chat_model=MODEL, cancel_event=Event(),
            agent_settings=agent, memory_settings=settings, kv_get=db.kv_get, kv_set=db.kv_set,
            user_id_provider=lambda: "replay", user_display_name_provider=lambda: "Robin",
        )

        proposals, recovered = [], []

        def observe_parse(raw):
            rows = ConceptSynthesisWorker._parse(raw)
            proposals.append(rows)
            try:
                json.loads(raw)
                recovered.append(False)
            except json.JSONDecodeError:
                recovered.append(bool(rows))
            return rows

        with (patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", (SPEC,)),
              patch.object(worker, "_call_llm", wraps=worker._call_llm) as calls,
              patch.object(worker, "_parse", observe_parse)):
            stats = worker.run(force=True)
        if not calls.called or worker._synthesis_call_failed:
            raise RuntimeError(f"Synthesis skipped or failed: {stats}")
        with timephrase.scoped_now(lambda: NOW + timedelta(days=3)):
            ConceptLifecycleWorker(concept_store=concepts, memory_settings=settings,
                                   agent_settings=agent).run()
        result = {"case": case, "arm": arm, "seed": client.seed, "model": MODEL,
                  "stats": {key: value for key, value in stats.items() if value},
                  "dialogue": ["Original dialogue" in c.args[1] for c in calls.call_args_list],
                  "proposed": proposals, "recovered": recovered,
                  "sources": {c.concept_id: [(e.src_type, e.src_id)
                                             for e in concepts.evidence_of(c.concept_id)]
                              for c in concepts.all()},
                  "stored": [[c.label, c.rationale, c.status] for c in concepts.all()]}
        host = ConceptReplay()
        host._chat_db, host._memory_store, host._concept_store = db, memories, concepts
        host._memory_settings, host._embedder = settings, embedder
        host._settings = SimpleNamespace(agent=SimpleNamespace(question_balance_enabled=False))
        with (closing(ConceptsOnlyRag(None, embedder, memory_store=memories, chat_db=db)) as rag,
              timephrase.scoped_now(lambda: NOW + timedelta(days=3))):
            host._rag_retriever = rag
            activity, _, _, invitation, direct = CASES[case]
            checks = [("open", invitation), ("direct", direct),
                      ("unrelated", "What makes a canal lock work?"),
                      ("named", f"We're {activity}. {invitation}")]
            if case == "recipe":
                checks.extend([("meal", "Any ideas for lunch at home?"),
                               ("outing", "Any ideas for a picnic game?")])
            for key, text in checks:
                region = host.build_relevant_context(user_text=text, recent_turns=[],
                                                     session_key="replay:later", budget_tokens=1500)
                system = "You are Aiko. Answer Robin briefly and naturally.\n" + region.text
                raw, _ = client.chat_json(
                    [{"role": "system", "content": system}, {"role": "user", "content": text}],
                    think=False, json_schema={"type": "object", "properties": {
                        "reply": {"type": "string"}}, "required": ["reply"]},
                    options={"temperature": 0, "num_predict": 256},
                )
                result[key] = {"surfaced": region.concept_trace.get("surfaced", []),
                               "applicability": region.concept_trace.get("applicability"),
                               "reply": json.loads(raw)["reply"]}
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", choices=CASES, nargs="+", default=list(CASES))
    parser.add_argument("--arm", nargs="+", choices=[
        "invited", "requested", "explicit", "missing", "declined",
    ], default=["invited", "requested", "explicit", "missing", "declined"])
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, timephrase.scoped_now(lambda: NOW):
        session.trust_env = False
        embedder = LocalEmbeddings(session, "qwen3-embedding:0.6b")
        for model in (MODEL, embedder.model):
            require_local_model(session, BASE, model)
        client = ReplayModel(session, MODEL, args.seed)

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with patch("app.llm.ollama_client.requests.post", post):
            for case in args.case:
                for arm in args.arm:
                    with TemporaryDirectory(dir=scratch, prefix="interaction-origin-") as tmp:
                        print(json.dumps(trial(Path(tmp), client, embedder, case, arm)), flush=True)


if __name__ == "__main__":
    main()
