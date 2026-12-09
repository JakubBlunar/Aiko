"""L93. Separate the grounds for an association from a proposed explanation."""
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
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.longitudinal_context import capture_context
from app.core.concepts.proposers import taste_aiko
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.memory.surfacing_outcome_store import ClusterTaste
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.concept_worker_reasoning_replay import CAP, EMBED, MODEL, NOW, TrialClient
from scripts.live_scenarios import require_local_model

READ = (
    "Keep personal associations distinct from causes. A guess stays open. "
    "Giving information or asking about it says nothing about whether someone "
    "likes it. If their reaction is unknown, leave it there without suggesting "
    "possible feelings. Speak as yourself to Mira."
)
GUIDE = (
    "- Separate what you enjoy or picture from a theory about its cause. "
    "Keep an association you still like when the explanation changes. "
    "Cite only sources that support your enjoyment. A guess or correction "
    "about the cause alone supplies neither person's taste.\n"
    "- Look for one shared enjoyment across distinct topics. Combine supporting "
    "topics in one label and cite their different rep ids together. A cluster and "
    "its representative memory count once. Use evidence_memory_ids=[] when only "
    "clusters are offered. Abstain if fewer than two topics support the taste. "
    "Write only the enjoyment common to your cited sources. Omit every proposed "
    "or corrected cause from the label, even as an example.\n"
)


def trial(path, http, vectors, tentative, arm, seed=71):
    guided = arm != "baseline"
    client = TrialClient(http, seed, False, MODEL)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        sources = [
            ("Hollow sounds", "Aiko enjoys discussing hollow sounds with Mira because they "
             "remind Aiko of an empty hall."),
            ("Echoes in recordings", "Aiko loves comparing the places that echoes bring to "
             "mind with Mira, especially imagining a deserted hallway."),
            ("Recording location", "Aiko guessed the hollow sound was recorded in a hall."),
            ("Source of the sound", "Mira " + ("wondered whether studio reverb might be the "
             "source but wasn't sure." if tentative else
             "checked the production notes. The hollow sound came from studio reverb.")),
        ]
        clusters, rates, rows = [], {}, []
        for i, (topic, text) in enumerate(sources):
            with timephrase.scoped_now(lambda i=i: NOW - timedelta(days=9 - 2 * i)):
                row = memories.add(text, "fact" if i == 3 else "reflection", vectors.embed(text),
                                   skip_dedupe=True)
            rows.append(row)
            clusters.append(SimpleNamespace(cluster_id=row.id, representative_id=row.id,
                                            member_ids=[row.id], summary=topic, size=1))
            rates[row.id] = ClusterTaste(row.id, surfaced=10, settled=10, engaged=8)
        rates[99] = ClusterTaste(99, surfaced=100, settled=100, engaged=5)
        graph = SimpleNamespace(topic_clusters=lambda: clusters)
        ledger = SimpleNamespace(engaged_rate_by_cluster=lambda **kwargs: rates)
        concepts = ConceptStore(db)
        worker = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=graph, memory_store=memories, embedder=vectors,
            ollama=client, chat_model=MODEL, agent_settings=SimpleNamespace(concepts_enabled=True),
            cancel_event=Event(), memory_settings=SimpleNamespace(concept_synthesis_max_tokens=CAP),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
            assistant_display_name_provider=lambda: "Aiko", user_id_provider=lambda: "mira",
            surfacing_outcome_store_provider=lambda: ledger)
        original = taste_aiko._system
        if arm == "eligible":
            # Move the existing subject check ahead of the model, for this pass only.
            eligible = {c.cluster_id for c in clusters if not worker._cluster_source_refusal(
                c, subject="aiko", kind="taste")}
            assert eligible == {1, 2, 3}
            graph.topic_clusters = lambda: [c for c in clusters if c.cluster_id in eligible]
        with (patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS",
                    (taste_aiko.SPEC,)), patch("app.llm.ollama_client.requests.post",
                                               client.post_stream),
              patch.object(taste_aiko, "_system", lambda *a: original(*a) +
                           ("\n" + GUIDE if guided else ""))):
            stats = worker.run(force=True)
        assert client.attempts and all(a["finish"] == "stop" for a in client.attempts)
        stored = [{"label": c.label, "sources": [e.src_id for e in
                   concepts.evidence_for([c.concept_id]).get(c.concept_id, [])],
                   "viable": concepts.dependencies.is_viable(c.concept_id)} for c in concepts.all()]
        packet, selected, _ = capture_context({"memories": rows}, graph, memories,
                                               subject="aiko", max_chars=1200)
        labels = [r["label"] for r in stored if r["viable"]]
        reply, usage = client.chat_json([
            {"role": "system", "content": timephrase.today_anchor(NOW) +
             "\nYou are Aiko talking to Mira. " + (READ if guided else "") +
             " Your impressions: " + json.dumps(labels) + packet},
            {"role": "user", "content": "What made that hollow sound, what did you like "
             "about it, and how did I feel about it?"}], model=MODEL, format_json=False,
            options={"seed": seed, "temperature": 0, "num_predict": 220})
        assert usage.done_reason == "stop"
        return dict(tentative=tentative, arm=arm, seed=seed, selected=list(selected),
                    stored=stored, independent=independent(stored),
                    reply=reply, proposed=[(p.get("evidence_cluster_reps"), p.get(
                        "evidence_memory_ids")) for a in client.proposals for p in a["proposals"]],
                    refusals=stats.get("source_policy_refusals", {}))


def independent(stored):
    """Fixture-specific source check. Labels and replies still need semantic review."""
    return bool(stored) and all(
        row["viable"] and set(row["sources"]) == {"1", "2"} for row in stored)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--arm", action="append", choices=("baseline", "guided", "eligible"))
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as http, timephrase.scoped_now(lambda: NOW):
        http.trust_env = False
        for model in (MODEL, EMBED):
            require_local_model(http, BASE, model)
        vectors = LocalEmbeddings(http, EMBED)
        for tentative in (False, True):
            for arm in args.arm or ("baseline", "guided", "eligible"):
                with TemporaryDirectory(dir=scratch) as root:
                    result = trial(Path(root) / "fiction.db", http, vectors, tentative, arm,
                                   args.seed)
                    assert set(result["selected"]) == {1, 2, 3, 4}
                    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
