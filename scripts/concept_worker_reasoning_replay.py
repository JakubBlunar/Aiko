"""Compare reasoning settings on the actual streaming synthesis and admission path.

Run with python -m scripts.concept_worker_reasoning_replay. Each JSON line contains
one trial. Exit status checks transport, pairing and parse integrity. Judge stored
claims and their source IDs against the fictional statements separately.
"""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.boundary_user import SPEC
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import OllamaSettings
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_store import MemoryStore
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model

MODEL = "baytout3/qwen3.5-uncensored:9b"
EMBED = "qwen3-embedding:0.6b"
NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
CAP = 8192
CASES = {
    "repeated": ("keep solutions private until Mira asks when solving puzzles", (
        "When we do puzzles together, please keep the solution to yourself until I ask for it.",
        "Another crossword! Same request as before: "
        "please let me ask before you reveal the answer.",
    )),
    "correction": ("keep answers private for crosswords only; riddles are excluded", (
        "For puzzles, please let me ask before you tell me the solution.",
        "I meant crosswords only. For riddles you're welcome to tell me the answer right away.",
    )),
    "thin": ("no standing preference for Mira from someone else's example", (
        "A visitor at puzzle club asked the host to hide the answer. I was quoting the visitor.",
    )),
}
GROUNDING_CASES = {
    "attributed_correction": CASES["correction"],
    "companion_checks": ("Aiko asks Mira before crossword answers; riddle answers are optional", (
        "For puzzles, please ask me before you tell me the solution.",
        "I meant crosswords only. For riddles you're welcome to tell me the answer right away.",
    )),
    "speaker_signals": ("Mira gives the starting signal for glazing; Aiko can start bowls", (
        "When we glaze pottery together, I'll give you the signal to start painting.",
        "I meant the tall vases. On bowls you can start painting whenever you like.",
    )),
    "companion_signals": ("Aiko gives the starting signal for glazing; bowls are optional", (
        "When we glaze pottery together, please give me the signal to start painting.",
        "I meant the tall vases. On bowls I can start painting whenever I like.",
    )),
    "adopted": ("Mira wants the host's puzzle rule for herself too", (
        "A visitor at puzzle club asked the host to hide the answer. I was quoting the visitor.",
        "I'd like that for myself too: whenever we do puzzles, let me ask for the answer first.",
    )),
    "reported_feedback": ("no feedback rule for Mira from two reports about bandmates", (
        "Our drummer prefers getting feedback in private after rehearsals. I pass it on that way.",
        "The singer asked me to send her comments privately as well, so I did.",
    )),
    "adopted_feedback": ("private feedback after rehearsals for Mira personally", (
        "Our drummer prefers getting feedback in private after rehearsals. I pass it on that way.",
        "I prefer getting my own feedback privately after rehearsals too.",
        "After band rehearsals, please give me my feedback in private as usual.",
    )),
}
# Each positive needs one boundary carrying these memory edges. The older
# first-person correction fixture lacks the writer's subject receipt.
GROUNDING_SOURCES = {
    "repeated": {"1", "2"}, "thin": set(), "correction": set(),
    "attributed_correction": {"1", "2"}, "adopted": {"2"},
    "reported_feedback": set(), "adopted_feedback": {"2", "3"},
    "companion_checks": {"1", "2"}, "speaker_signals": {"1", "2"},
    "companion_signals": {"1", "2"},
}
INITIATIVE_CASES = {"attributed_correction", "companion_checks", "speaker_signals",
                    "companion_signals"}


def grounding_edges_match(result):
    required = GROUNDING_SOURCES[result["case"]]
    stored = result["stored"]
    if not required:
        return not stored
    return (len(stored) == 1 and
            required.issubset(ident for kind, ident in stored[0]["sources"] if kind == "memory"))


class TrialClient(LoopbackPolicyClient):
    def __init__(self, http, seed, think, model):
        settings = OllamaSettings(BASE, chat_model=model, context_window=65536,
                                  think_num_predict_headroom=0)
        super().__init__(settings, BASE, http)
        self.seed = seed
        self.think = think
        self.attempts = []
        self.proposals = []

    def chat_stream(self, messages, *, options, **kwargs):
        parts = []
        for token in super().chat_stream(messages, options={**options, "seed": self.seed},
                                         think=self.think, **kwargs):
            parts.append(token)
            yield token
        try:
            answer = json.loads("".join(parts))
        except ValueError:
            answer = None
        self.proposals.append({"complete_object": isinstance(answer, dict),
                               "proposals": ConceptSynthesisWorker._parse("".join(parts))})

    def post_stream(self, url, **kwargs):
        payload = kwargs["json"]
        if payload["options"]["num_predict"] != CAP or not payload["stream"]:
            raise ValueError("unexpected wire budget or transport")
        response = self._post_structured_chat(url, **kwargs)
        attempt = {"model": payload["model"], "cap": payload["options"]["num_predict"],
                   "think": payload["think"], "input": prompt_id(payload), "finish": None,
                   "tokens": None, "thinking_chars": None, "answer_chars": 0}
        self.attempts.append(attempt)
        lines = response.iter_lines

        def observed_lines(**options):
            for line in lines(**options):
                if line:
                    observe(attempt, line)
                yield line

        response.iter_lines = observed_lines
        return response


def prompt_id(payload):
    paired = {key: value for key, value in payload.items() if key != "think"}
    return hashlib.sha256(json.dumps(paired, sort_keys=True).encode()).hexdigest()


def observe(attempt, line):
    chunk = json.loads(line)
    message = chunk.get("message", {})
    thinking = message.get("thinking")
    if isinstance(thinking, str):
        attempt["thinking_chars"] = (attempt["thinking_chars"] or 0) + len(thinking)
    attempt["answer_chars"] += len(message.get("content", ""))
    if chunk.get("done"):
        attempt.update(finish=chunk.get("done_reason"), tokens=chunk.get("eval_count"),
                       prompt_tokens=chunk.get("prompt_eval_count"),
                       generation_ms=round(chunk.get("eval_duration", 0) / 1e6),
                       total_ms=round(chunk.get("total_duration", 0) / 1e6))


def trial(path, http, vectors, name, seed, think, model=MODEL):
    expected, statements = (CASES | GROUNDING_CASES)[name]
    client = TrialClient(http, seed, think, model)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        for i, words in enumerate(statements):
            stamp = NOW - timedelta(days=8 - 3 * i)
            with timephrase.scoped_now(lambda stamp=stamp: stamp):
                if name == "speaker_signals" and i == 1:
                    db.add_message("mira:club", "assistant", "Which ones do you mean?")
                mid = db.add_message("mira:club", "user", words)
                kind = "preference" if name.endswith("_feedback") else "self_tagged"
                evidence = [{"message_id": mid, "quote": words}]
                fields = {"metadata": {"admission": {"evidence": evidence}}}
                if name in GROUNDING_CASES:
                    receipt = admit_memory(
                        {"kind": kind, "content": words, "evidence": evidence},
                        [db.get_message_row(mid)], session_key="mira:club",
                        writer="extractor" if kind == "preference" else "inline",
                    )
                    if not receipt.accepted:
                        raise ValueError(f"Fictional memory refused: {receipt.metadata}")
                    fields = {"metadata": receipt.metadata, "provenance": receipt.provenance,
                              "tier": receipt.tier}
                memories.add(words, kind, vectors.embed(words), source_session="mira:club",
                             source_message_id=mid, skip_dedupe=True, **fields)
        concepts = ConceptStore(db)
        worker = ConceptSynthesisWorker(
            concept_store=concepts, topic_graph=SimpleNamespace(topic_clusters=lambda: []),
            memory_store=memories, embedder=vectors, ollama=client, chat_model=model,
            agent_settings=SimpleNamespace(concepts_enabled=True), cancel_event=Event(),
            memory_settings=SimpleNamespace(concept_synthesis_max_tokens=CAP),
            kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
            assistant_display_name_provider=lambda: "Aiko", user_id_provider=lambda: "mira",
        )
        with (patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", (SPEC,)),
              patch("app.llm.ollama_client.requests.post", client.post_stream)):
            stats = worker.run(force=True)
        stored = [{"label": c.label, "rationale": c.rationale, "status": c.status,
                   "sources": [(e.src_type, e.src_id) for e in
                               concepts.evidence_for([c.concept_id]).get(c.concept_id, [])]}
                  for c in concepts.all()]
    complete = (bool(client.attempts) and all(a["finish"] == "stop" for a in client.attempts)
                and bool(client.proposals) and all(p["complete_object"] for p in client.proposals)
                and not stats["routing"].get("llm_unusable"))
    return {"case": name, "expected": expected, "seed": seed, "think": think, "complete": complete,
            "attempts": client.attempts, "outputs": client.proposals, "stored": stored,
            "refusals": stats.get("source_policy_refusals", {}), "routing": stats["routing"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--seeds", nargs="+", type=int, default=[71, 97])
    parser.add_argument("--grounding", action="store_true",
                        help="Exercise attribution controls with native reasoning off.")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    failed = False
    with requests.Session() as http, timephrase.scoped_now(lambda: NOW):
        http.trust_env = False
        for model in (args.model, EMBED):
            require_local_model(http, BASE, model)
        vectors = LocalEmbeddings(http, EMBED)
        for i, seed in enumerate(args.seeds):
            for name in ((CASES | GROUNDING_CASES) if args.grounding else CASES):
                paired = []
                modes = (True, False) if i % 2 else (False, True)
                for think in ((False,) if args.grounding else modes):
                    with TemporaryDirectory(dir=scratch) as root:
                        result = trial(Path(root) / "fiction.db", http, vectors, name, seed,
                                       think, args.model)
                    if args.grounding:
                        result["expected_edges_match"] = grounding_edges_match(result)
                        failed |= not result["expected_edges_match"]
                        if name in INITIATIVE_CASES:
                            statements = GROUNDING_CASES[name][1]
                            records = result["stored"]
                            result["initiative_preserved"] = len(records) == 1 and all(
                                f"“{statement}”" in records[0]["label"] for statement in statements
                            )
                            failed |= not result["initiative_preserved"]
                    print(json.dumps(result), flush=True)
                    failed |= not result["complete"]
                    paired.append([a["input"] for a in result["attempts"]][:1])
                if not args.grounding and (not paired[0] or paired[0] != paired[1]):
                    raise ValueError("the primary requests in this pair differ beyond reasoning")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
