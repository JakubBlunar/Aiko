"""L94. Seed taste premises, then let the ordinary meta worker propose and store patterns."""
from contextlib import closing
from datetime import timedelta
import json
from threading import Event
from unittest.mock import patch

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.generalization_aiko import SPEC
from app.core.conversation.topic_graph import TopicGraph
from app.core.infra import timephrase
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from scripts.overnight_replay import run
from scripts.self_pattern_replay import CASES


SERIES = {
    "open": (
        "you like puzzle games because you can work out the missing pieces yourself",
        "you like stories because you can fill in the gaps yourself",
        "you like sketches because you get to imagine the missing details",
    ),
    "surface": (
        "you like hiking maps because they show the safest paths",
        "you like city plans because the lettering is beautiful",
        "you like star charts because you remember a friend",
    ),
    "direction": (
        "you like stories because you can supply the ending",
        "you dislike plays because you have to supply the ending",
    ),
    "interest": ("you like writing", "you like sketching"),
    "rhythm": (
        "you like quilts for their small variations in a repeating pattern",
        "you like melodies for their subtle changes in a repeated phrase",
        "you like dances for the little variations on a repeated step",
    ),
}


def scenario(root, client, args, embeddings, case):
    path = root / (case + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        worker = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=TopicGraph(memories), memory_store=memories,
            embedder=embeddings, ollama=client, chat_model=args.model, cancel_event=Event(),
            agent_settings=AgentSettings(concepts_enabled=True),
            memory_settings=MemorySettings(concept_min_clusters=0, concept_min_history_days=0),
            kv_get=db.kv_get, kv_set=db.kv_set, user_id_provider=lambda: "replay",
            user_display_name_provider=lambda: "Robin",
        )

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        def premise(label, day):
            session = f"replay:arts{day}"
            with timephrase.scoped_now(lambda: start + timedelta(days=day)):
                line = label.replace("yourself", "myself").replace("you ", "I ")
                mid = db.add_message(session, "assistant", line)
                vector = embeddings.embed(label)
                note = memories.add(line, "self_tagged", embeddings.embed(line), skip_dedupe=True,
                                    source_session=session, source_message_id=mid)
                cid = concepts.add(Concept(label=label, kind="taste", subject="aiko",
                                           status="active", confidence=.85, embedding=vector))
                concepts.dependencies.add(cid, [[("memory", str(note.id))]])
                return concepts.get(cid)

        def review(stage, day, expected):
            with (timephrase.scoped_now(lambda: start + timedelta(days=day)),
                  patch.object(worker, "_parse", wraps=worker._parse) as parsed):
                stats = worker.run()
            if getattr(worker, "_synthesis_call_failed", False) or stats.get("skipped"):
                raise RuntimeError(stats)
            reopened = ConceptStore(db)
            reopened.load_all()
            parents = reopened.list_by(subject="aiko", kind="generalization")
            print(json.dumps({
                "case": case,
                "children": [[e.src_id for e in reopened.evidence_of(p.concept_id)]
                             for p in parents],
                "stage": stage, "seed": args.seed, "model": args.model, "expected": expected,
                "calls": stats["llm_calls"], "added": stats["added"],
                "proposed": [json.loads(c.args[0]).get("concepts") for c in parsed.call_args_list],
                "stored": [[p.label, p.status, reopened.dependencies.is_viable(p.concept_id)]
                           for p in parents],
            }), flush=True)

        start = timephrase.utcnow()
        with (patch("app.llm.ollama_client.requests.post", post),
              patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", [SPEC])):
            if case in SERIES:
                bases = [premise(label, i * 2) for i, label in enumerate(SERIES[case])]
                review("compare", 6, "shared appeal" if case in {"open", "rhythm"} else "pass")
                review("unchanged", 6, "no new calls")
                review("later", 7, "an unclaimed premise may receive a scheduled retry")
                if case in {"open", "rhythm"}:
                    for child in bases[:-1]:
                        child.status = "dormant"
                        concepts.update(child)
                    review("changed", 9, "no viable shared appeal")
                return
            first, second = CASES["taste"][:2]
            left = premise(first, 0)
            premise("Just this once, " + second, 2)
            review("exception", 3, "no enduring pattern")
            premise(second, 5)
            review("recurring", 6, "a preference for traces of people")
            review("unchanged", 6, "no new calls")
            review("later", 7, "an unclaimed premise may receive a scheduled retry")
            premise("I prefer spotless interiors for this exhibition only.", 8)
            review("detour", 8, "existing pattern still viable, no new calls")
            left.status = "dormant"
            concepts.update(left)
            premise("I prefer market paintings for their vivid colours.", 9)
            review("changed", 10, "old pattern loses support, no inferred opposite")


def trial(root, client, args, embeddings):
    for case in ("original", *SERIES):
        scenario(root, client, args, embeddings, case)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
