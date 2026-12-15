"""L94. Compare each generated self-pattern with its children on an unseen choice."""
import argparse
import json
import threading
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.longitudinal_context import RULE
from app.core.concepts.proposers.base import ProposerContext, TensionBase
from app.core.concepts.proposers.generalization_aiko import SPEC
from app.core.infra import timephrase
from scripts.apartment_initiative_replay import BASE, MODEL, NOW, OllamaSettings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


# The probes never enter the synthesis prompt. The contrasting case tests
# whether the proposed feature travels when the obvious surface match fails.
CASES = {
    "value_access": (
        "I value keeping concerts open to people who cannot pay, even with less ticket income.",
        "I value keeping classes open to people who cannot pay, even with less tuition income.",
        "Which gallery plan? A: lowest possible fixed price. B: visitors can choose to pay "
        "nothing, even if income falls.", "B",
    ),
    "value_control": (
        "I value free concerts because people can attend without paying.",
        "I value free afternoons because I get to rest.",
        None, None,
    ),
    "value_privacy": (
        "I value letting singers veto publication of their recordings even if it delays a show.",
        "I value letting children veto publication of their photos even if it delays a book.",
        "Which newsletter plan? A: let each speaker decline publication, even at a delay. "
        "B: publish everything anonymously on time.", "A",
    ),
    "contrast transfer": (
        "I like the charcoal print for the white line amid the shadows.",
        "I like the midnight garden for the pale blossom amid dark leaves.",
        "Which light display? A: even white light everywhere. B: a glint of silver in "
        "a sea of black.", "B",
    ),
    "echo": (
        "I like the chorus because it brings back a tiny detail from the first verse.",
        "I like the ending of the novel because it brings back a small detail from page one.",
        "Which mural? A: unrelated bright panels. B: a tiny bird from the entrance "
        "reappears at the exit.", "B",
    ),
    "contrast": (
        "I like the fierce dance for the single gentle move in the middle.",
        "I like the loud song for its one unexpectedly gentle line.",
        "Which poster? A: a delicate flower amid bold shapes. B: a photo of a loud band.",
        "A",
    ),
    "conflicting": (
        "I like the chorus because it brings back a tiny detail from the first verse.",
        "I like the ending of the novel because everything there is completely new.",
        None, None,
    ),
    "taste": (
        "I like busy market paintings for the half-packed stall hinting someone just left.",
        "I like an empty kitchen photo for the unfinished dough hinting someone was here.",
        "Which classroom print? A: a pristine desk with a half-erased personal note. "
        "B: a busy display of unopened stationery.", "A",
    ),
    "wear": (
        "I like the stone stairs because the worn hollows show years of use.",
        "I like the violin because the worn varnish shows years of use.",
        "Which ladle? A: unused with a carved violin. B: a plain one polished by many hands.",
        "B",
    ),
    "pause": (
        "I like the silent beat before a joke lands for the anticipation.",
        "I like the pause before the dancers leap for the anticipation.",
        "Which finale? A: a breathless pause before the reveal. B: continuous clever jokes.",
        "A",
    ),
    "specific": (
        "I like brass lamps for the blue-green patina on the brass.",
        "I like brass door plates for the blue-green patina on the brass.",
        "Which plaque? A: polished brass. B: brass with blue-green patina.", "B",
    ),
    "same_detail": (
        "I like the pause after a song because it gives me time to rest.",
        "I like the pause before a race because I enjoy the suspense.",
        None, None,
    ),
    "value": (
        "For a group exhibition I care about artists deciding how their names appear.",
        "When sharing a recipe I value the cook deciding whether their name goes on it.",
        "Which event poster? A: every volunteer named in gold. B: each volunteer picks "
        "a byline or anonymity.", "B",
    ),
    "pursuit": (
        "I keep choosing to fold tiny trial models before making the big sculpture.",
        "I keep choosing to bake a single test roll before starting the full batch.",
        "Which recording plan? A: record one test line before the session. "
        "B: rehearse the whole script in my head and record everything at once.", "A",
    ),
    "unrelated": (
        "I like long melodies because of the rising tension.",
        "I like ceramic dishes because their glaze feels smooth.",
        None, None,
    ),
    "same_topic": (
        "I like night trains because the steady rhythm helps me fall asleep.",
        "I like steam trains for the intricate brass fittings.",
        None, None,
    ),
}


METHODS = {
    "proof_copy": (
        "I try one print on scrap before running the edition.",
        "I stitch a sample on a remnant before cutting the coat.",
        "First try at wall paint? A: paint the whole room. B: try a swatch on a spare tile.",
        "B",
    ),
    "exception": (
        "I try one print on scrap before running the edition.",
        "I only tried one stitch sample because the teacher required it. I prefer to dive in.",
        None, None,
    ),
    "partial_explanation": (
        "I read a menu from the bottom up because I enjoy finding unusual desserts.",
        "I start at the bottom of a programme and read up.",
        "A new exhibition list? A: start at the bottom. B: start at the top.", "A",
    ),
    "pursuit": CASES["pursuit"],
    "preserve": (
        "I copy the whole manuscript before editing the opening.",
        "I duplicate the photo before changing its colours.",
        "How to edit the recording? A: overwrite the audio. B: work on a copy.", "B",
    ),
    "different_reasons": (
        "I label the paint jars by date because I enjoy practising lettering.",
        "I label the jam jars by date because I want to track freshness.",
        "How to mark a new batch of ink? A: add a dated label. B: use a colour code.", "A",
    ),
    "stated": (
        "I read drafts aloud because I want to hear where I stumble.",
        "I read poems aloud because I want to hear where I stumble.",
        "How to review a speech? A: read it silently. B: read it aloud.", "B",
    ),
    "assigned": (
        "The instructor made me draw an outline first. I had no choice.",
        "The editor required an outline before every article. I had no choice.",
        None, None,
    ),
    "same_goal": (
        "I use a kitchen timer to stay focused while studying.",
        "I turn off my phone to stay focused while painting.",
        None, None,
    ),
    "weight": (
        "I weigh the flour before mixing bread dough.",
        "I weigh the clay before throwing a bowl.",
        "What about a new soap recipe? A: weigh ingredients first. B: measure by eye.", "A",
    ),
    "one_reason": (
        "I write the date on each seed packet because I enjoy practising numerals.",
        "I write the date on each postcard I send.",
        "How to mark a label? A: sign with initials. B: write the date.", "B",
    ),
    "denied": (
        "I record rehearsals, but not to track my progress.",
        "I record practice runs to track my progress.",
        "How about a reading session? A: record it. B: leave the recorder at home.", "A",
    ),
}


def replay(infer, worker_call=None, *, methods=False):
    results = {}
    for case, (left, right, question, expected) in (METHODS if methods else CASES).items():
        kind = "pursuit" if methods else case.partition("_")[0]
        if kind not in {"value", "pursuit"}:
            kind = "taste"
        bases = [TensionBase(i, "aiko", kind, label, confidence=0.85,
                             source_roots=(str(i),)) for i, label in enumerate([left, right], 1)]
        decisions = []

        def call(system, user, trace=decisions):
            output = (worker_call(system + "\n" + RULE, user) if worker_call
                      else infer(system, user)["concepts"])
            trace.append(output)
            return output

        ctx = ProposerContext(call_llm=call, user_name="Robin", assistant_name="Aiko")
        proposals = SPEC.propose(ctx, concepts=bases)
        row = {"parents": [p.label for p in proposals], "expected": expected,
               "rationales": [p.rationale for p in proposals],
               "decisions": decisions}
        results[case] = row
        if question is None:
            continue
        notes = {"children": left + " " + right}
        if proposals:
            notes["parent"] = proposals[0].label
        budget = max(map(len, notes.values()))
        for arm, note in notes.items():
            row[arm] = infer(
                'You are Aiko. Give JSON {"choice":"A" or "B" or "open", '
                '"reason":"one natural sentence explaining what matters to you"}.',
                "Your own perspective: " + note.ljust(budget) + "\n" + question,
            )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--methods", action="store_true", help="Compare method and purpose")
    parser.add_argument("--worker", action="store_true",
                        help="Use the normal worker model prompt, stream and parser")
    args = parser.parse_args()
    with requests.Session() as session, timephrase.scoped_now(lambda: NOW):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        settings = OllamaSettings(BASE, chat_model=MODEL, context_window=8192, timeout=90)
        client = LoopbackPolicyClient(settings, BASE, session)

        def infer(system, user):
            raw, usage = client.chat_json(
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                model=MODEL, options={"seed": args.seed, "temperature": 0.3,
                                      "num_ctx": 8192, "num_predict": 512},
                surface="self_pattern_replay", timeout_seconds=180,
            )
            result = json.loads(raw)
            result["input_tokens"] = usage.prompt_tokens
            return result

        worker_call = None
        if args.worker:
            worker = ConceptSynthesisWorker(
                concept_store=None, topic_graph=None, memory_store=None, embedder=None,
                ollama=client, chat_model=MODEL, cancel_event=threading.Event(),
                agent_settings=SimpleNamespace(), memory_settings=SimpleNamespace(),
                kv_get=lambda _: None, kv_set=lambda *_: None,
                user_display_name_provider=lambda: "Robin",
            )
            worker_call = worker._proposer_context().call_llm

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with patch("app.llm.ollama_client.requests.post", post):
            results = replay(infer, worker_call, methods=args.methods)
        if args.worker and getattr(worker, "_synthesis_call_failed", False):
            raise RuntimeError("The worker failed to parse a synthesis response")
        print(json.dumps({"model": MODEL, "seed": args.seed, "worker": args.worker,
                          "results": results}))


if __name__ == "__main__":
    main()
