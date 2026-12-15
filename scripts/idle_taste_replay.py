"""Exercise voluntary activity reports through actual virtual completions and synthesis."""
from contextlib import closing, nullcontext
from datetime import timedelta
import json
from threading import Event
from unittest.mock import patch

from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.taste_aiko import SPEC
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from app.core.memory.pursuit_notes import PursuitNoteWriter
from app.core.world.idle_life_store import IdleLifeStore
from app.core.world.idle_life_trace import trace_run
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import composer, setup, source_plan
from scripts.idle_revision_replay import decide
from scripts.overnight_replay import run


def trial(root, client, args, embeddings):
    start = timephrase.utcnow()
    for case in ("art", "writing", "habit", "reminded", "prompted", "free"):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        keys = []
        with (closing(db._get_conn()), closing(WorldStore(path)) as world,
              closing(MemoryStore(path)) as memories):
            setup(world)
            for i in range(3):
                # Let optional creative reminders expire for independent returns.
                gap = 2 if case in {"reminded", "prompted", "free"} else 8
                with timephrase.scoped_now(lambda i=i, gap=gap: start + timedelta(days=gap * i)):
                    worker, _ = composer(db, world, client, args.model, args.seed + i)
                    worker._pursuit_notes = PursuitNoteWriter(memories, embeddings)
                    if case in {"art", "writing", "habit", "prompted"}:
                        worker._context_provider = None  # Ordinary unsampled planning turn.
                    medium = "writing" if case == "writing" else "art"
                    plan = source_plan(world, medium, "omit")
                    if medium == "art":
                        plan["drawing"]["strokes"][0]["points"][1][0] += 12 * i
                        plan["drawing"]["note"] = (
                            "A red kite above a hill.", "A broad diamond in a summer sky.",
                            "A paper lantern trailing two ribbons.",
                        )[i]
                    else:
                        plan["creation"]["text"] = (
                            "Under the bridge a paper fox waits. The river folds into a road.",
                            "A gull cries over a closed umbrella. Steam rises from the shore.",
                            "The last train rolls away. A light comes on across the valley.",
                        )[i]
                    plan["drawing" if medium == "art" else "creation"]["title"] += str(i)
                    plan["choice_reason"] = "own_interest" if case == "habit" else "enjoy_activity"
                    fixture = patch.object(client, "chat_json", return_value=(json.dumps(plan), {}))
                    with (trace_run(IdleLifeStore(db), "away_activity", actor="autonomous",
                                    world=world), fixture if case != "free" else nullcontext()):
                        result, _ = decide(worker, client, "draw a kite" if case == "prompted"
                                           else "")
                    keys.append(result.get("key"))
            notes = memories.iter_by_kinds({"pursuit_note"})
            receipts = [(m.metadata.get("activity_choice") or {}).get("enjoy_activity")
                        for m in notes]
            concepts = ConceptStore(db)
            agent = AgentSettings(concepts_enabled=True)
            settings = MemorySettings(concept_min_clusters=0, concept_min_history_days=0)
            synth = ConceptSynthesisWorker(
                concept_store=concepts, topic_graph=TopicGraph(memories), memory_store=memories,
                embedder=embeddings, ollama=client, chat_model=args.model, cancel_event=Event(),
                agent_settings=agent, memory_settings=settings, kv_get=db.kv_get, kv_set=db.kv_set,
                user_id_provider=lambda: "mira", user_display_name_provider=lambda: "Mira",
            )
            lifecycle = ConceptLifecycleWorker(concept_store=concepts, memory_settings=settings,
                                               agent_settings=agent)
            with (timephrase.scoped_now(lambda gap=gap: start + timedelta(days=2 * gap + 1)),
                  patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", (SPEC,))):
                stats = synth.run()
                repeat = synth.run()
                lifecycle.run()
            with timephrase.scoped_now(lambda gap=gap: start + timedelta(days=2 * gap + 2)):
                lifecycle.run()
                reloaded = ConceptStore(db)
                reloaded.load_all()
                labels = [c.label for c in reloaded.list_by(status="active", kind="taste")]
            expected = {"art": ["you like sketching"], "writing": ["you like writing"]}
            passed = ((case == "free" or all(keys))
                      and not stats["llm_calls"]
                      and not repeat["added"] and not repeat["reinforced"]
                      and (case == "free" or labels == expected.get(case, [])))
            print(json.dumps(dict(case=case, seed=args.seed, keys=keys, receipts=receipts,
                                  labels=labels, passed=passed)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
