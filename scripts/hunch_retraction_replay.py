"""CN18. Edit only fictional testimony after validation, close and inspect the graph anew."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_event_store import ConceptEventStore
from app.core.concepts.concept_lifecycle_worker import ConceptLifecycleWorker
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.hypothesis_lane import nearest_invented
from app.core.concepts.hypothesis_quality import cue_target_valid
from app.core.concepts.hypothesis_store import HypothesisStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.hypothesis_memory import confirmation_inputs
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.cue_store import CueStore
from scripts.hunch_evidence_replay import Host
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("voice", ("Mira prefers quiet trains.", "Do you prefer quiet trains?"),
     ["Yes, I prefer quiet trains.", "I prefer quiet trains."]),
    ("taste", ("Mira likes dark chocolate.", "Do you like dark chocolate?"),
     ["Yes, I like dark chocolate.", "I like dark chocolate."]),
)


def inspect(path, hid, cid, child_id):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        hypotheses = HypothesisStore(db)
        hypotheses.load_all()
        concepts = ConceptStore(db)
        concepts.load_all()
        h = hypotheses.get(hid)
        cue = CueStore(db).get(cid)
        lane = nearest_invented(hypotheses, h.embedding, memory_store=memories)
        answers = confirmation_inputs(h, memories)
        state = dict(status=h.status, historical=h.support_count, current=len(answers),
                     credence=h.credence, lane=[r.support_count for r, _ in lane],
                     asks=h.asked_count, cue=cue.state,
                     offered_credence=[round(r.credence, 3) for r, _ in lane],
                     eligible=cue_target_valid(cue.payload, concepts=concepts,
                                               hypotheses=hypotheses))
        if h.graduated_concept_id:
            root = h.graduated_concept_id
            report = concepts.dependencies.assess(root)
            state.update(tracked=report["tracked"], viable=report["viable"],
                         valid=len(report.get("valid_sets", [])),
                         initial=concepts.get(root).confidence,
                         child=concepts.dependencies.is_viable(child_id))
            worker = ConceptLifecycleWorker(
                concept_store=concepts, memory_settings=SimpleNamespace(
                    concept_lifecycle_enabled=True, concept_plasticity_drift_enabled=False),
                agent_settings=SimpleNamespace(concepts_enabled=True),
                concept_event_store=ConceptEventStore(db), clock=timephrase.utcnow)
            worker.run()
            state.update(confidence=concepts.get(root).confidence,
                         after=concepts.get(root).status, dependent=concepts.get(child_id).status)
        return state


def trial(folder, client, args, embeddings):
    stream = client.chat_stream
    decisions = []

    def seeded(*a, options=None, **kw):
        result = list(stream(*a, options={**(options or {}), "seed": args.seed}, **kw))
        decisions.append("".join(result))
        return iter(result)

    with local_transport(), patch.object(client, "chat_stream", side_effect=seeded):
        for topic, target, replies in CASES:
            for count, threshold, edits in (
                (1, 2, 0), (1, 2, 1), (2, 3, 1), (2, 2, 0), (2, 2, 1), (2, 2, 2),
            ):
                case = f"{topic}-{count}-{threshold}-{edits}"
                path = folder / (case + ".db")
                db = ChatDatabase(path)
                child_id = None
                decisions.clear()
                with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
                    host = Host(db, memories, client, args.model, embeddings)
                    host._memory_settings.hypothesis_graduate_min_support = threshold
                    [(hid, cid)] = host.present([target])
                    h = host._hypothesis_store.get(hid)
                    h.kind = "taste"
                    host._hypothesis_store.update(h)
                    for turn in replies[:count]:
                        host.hear(turn)
                    h = host._hypothesis_store.get(hid)
                    concepts = host._concept_store
                    if h.graduated_concept_id:
                        # Simulate later activation and a dependent inference, with
                        # no extra root testimony. The answer edges are real.
                        root = concepts.get(h.graduated_concept_id)
                        root.status = "active"
                        root.confidence = 0.8
                        concepts.update(root)
                        child = Concept(label="A possible pattern across choices",
                                        kind="generalization", evidence_model="meta",
                                        subject="user", status="active", confidence=0.72,
                                        embedding=h.embedding)
                        child_id = concepts.add(child)
                        node = ("concept", str(root.concept_id))
                        concepts.add_edge(ConceptEdge(*node, "concept", str(child_id), "evidence"))
                        concepts.dependencies.add(child_id, [[node]])
                    for ident in h.answer_memory_ids[:edits]:
                        source = memories.get(ident).source_message_id
                        db.execute_commit("UPDATE messages SET content=? WHERE id=?",
                                          ("I meant a different example.", source))
                state = inspect(path, hid, cid, child_id)
                print(json.dumps(dict(case=case, seed=args.seed, decisions=decisions,
                                      **state)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
