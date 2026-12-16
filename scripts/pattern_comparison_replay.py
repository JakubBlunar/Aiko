"""Source-controlled synthesis. Keep future transfer questions out of this phase."""
import json
from threading import Event
from types import SimpleNamespace

from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.longitudinal_context import RULE
from app.core.concepts.proposers.base import TensionBase
from app.core.concepts.proposers.generalization_aiko import SPEC
from scripts.hypothesis_proposal_replay import LocalProposerClient
from scripts.overnight_replay import run


CASES = {
    # Two distinct attractions, a shared principle and a technique without a shared reason.
    "imprint": ("traces of making", "taste", "taste",
                "I like pottery with the maker's fingerprints still visible in the glaze.",
                "I prefer prints that keep visible marks of the artist's carving tool."),
    "credit": ("control over attribution", "value", "value",
               "In a school paper I value each poet choosing whether to sign their work.",
               "For a map I care about each illustrator deciding whether to be credited."),
    "sample": ("small trial first", "pursuit", "pursuit",
               "I test a stamp on scrap paper before making a full print because ink costs a lot.",
               "I record a single trial line before recording the whole scene."),
    "mixed": ("retain the original", "value", "pursuit",
              "When revising a score, I value keeping the original intact and editing a copy.",
              "I work on a copy of a photograph so the original stays intact."),
    "separate": (None, "taste", "taste",
                 "I like postcards for the stories handwritten on the back.",
                 "I like stamps for the fine engraving on their borders."),
    "assigned": (None, "pursuit", "pursuit",
                 "I test a stamp on scrap paper before making the real print.",
                 "I was required to record a trial line. I prefer a single live take."),
    "borrowed_motive": (None, "taste", "pursuit",
                        "I enjoy the sound of the rain against the roof.",
                        "I repair umbrellas at the workshop on Fridays."),
    "retelling": (None, "value", "pursuit",
                  "I value preserving the original in my first restoration.",
                  "I edited a copy during that first restoration."),
}


def synthesize(client, args, name):
    expected, k1, k2, left, right = CASES[name]
    bases = [TensionBase(i, "aiko", kind, text, confidence=0.85,
                         source_roots=("one" if name == "retelling" else str(i),))
             for i, (kind, text) in enumerate(((k1, left), (k2, right)), 1)]
    proposals, trace = propose(client, args, bases)
    return {"case": name, "seed": args.seed, "expected": expected,
            "parents": [p.label for p in proposals], "trace": trace}


def propose(client, args, bases):
    local = LocalProposerClient(client._session, args.model, args.seed)
    worker = ConceptSynthesisWorker(
        concept_store=None, topic_graph=None, memory_store=None, embedder=None,
        ollama=local, chat_model=args.model, cancel_event=Event(),
        agent_settings=SimpleNamespace(), memory_settings=SimpleNamespace(),
        kv_get=lambda _: None, kv_set=lambda *_: None,
        user_display_name_provider=lambda: "Robin",
    )
    ctx = worker._proposer_context()
    call = ctx.call_llm
    ctx.call_llm = lambda system, user: call(system + "\n" + RULE, user)
    proposals = SPEC.propose(ctx, concepts=bases)
    if getattr(worker, "_synthesis_call_failed", False):
        raise RuntimeError("Unusable pattern generation")
    return proposals, local.responses


def trial(root, client, args, embeddings):
    """Review transfers, counterexamples and shared provenance through the worker parser."""
    for name in CASES:
        print(json.dumps(synthesize(client, args, name)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
