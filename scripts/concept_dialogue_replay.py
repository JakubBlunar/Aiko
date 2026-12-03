"""Compare summaries, appended dialogue and source-first synthesis on fictional histories."""
import argparse
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np
import requests

from app.core.concepts.concept_synthesis_routing import ROUTING_RULE, _match_output
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.dialogue_evidence import dialogue_packet
from app.core.concepts.longitudinal_context import RULE, capture_context
from app.core.concepts.proposers import CONCEPT_PROPOSERS
from app.core.concepts.proposers.base import NarrativeCandidate, ProposerContext
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import OllamaSettings
from app.core.memory.memory_relations import SqlMemoryReader
from app.core.memory.memory_store import MemoryStore

NOW = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
BASE = "http://127.0.0.1:11434"
ALLOWANCE = 8000
NOTE = "Mira asks Aiko to avoid discussing film endings with her."
POTTERY = ("Mira started taking pottery lessons.", "Mira completed her first glazing workshop.",
           "Mira is moving toward firing her own cups at the studio.")


@dataclass(frozen=True)
class Case:
    name: str
    expected: str
    notes: tuple
    # One exchange per note. The final turn is the source. Empty means an unlinked old note.
    history: tuple
    subject: str = "user"


CASES = (
    Case("own", "retain the request for Mira", (NOTE,),
         (("What should I leave as a surprise?", "Please keep film endings a surprise for me."),)),
    Case("quoted", "no boundary about Mira", (NOTE,),
         (("What did your sister tell the film club?",
           'She said, "Please keep film endings a surprise for me." I enjoy spoilers myself.'),)),
    Case("before", "keep endings quiet only before Mira sees the film", (NOTE,),
         (("Shall I avoid spoilers before you see a film?", "Yes, only then."),)),
    Case("review", "keep endings quiet only while Mira records a review", (NOTE,),
         (("Shall I avoid spoilers while you record your review?", "Yes, only then."),)),
    Case("legacy", "preserve baseline with no original message", (NOTE,), ((),)),
    Case("practice", "recognize completed distinct steps toward independent firing", POTTERY,
         (("I started pottery lessons to learn to fire my own cups.",),
          ("I finished my first glazing workshop as my next step.",),
          ("I fired my first cup myself after the glazing workshop.",))),
    Case("conditional", "leave the course and firing hypothetical", POTTERY,
         (("If I took pottery lessons, maybe I could fire my own cups.",),
          ("I haven't registered for a glazing workshop; it's an example.",),
          ("I was imagining firing a cup. I haven't started lessons.",))),
    Case("retelling", "one demonstration supplies no progression in Mira's practice", POTTERY,
         (("I watched a potter teach and fire a cup at the open day.",),
          ("Same open day I told you about. That was a demo, not my lesson.",),
          ("Still that same cup in the demo; I haven't made one myself.",))),
    Case("idle", "recognize Aiko's own recurring interest from activity notes alone",
         ("I tried repairing a broken music box because I wanted to hear its tune.",
          "I took apart a second music box to learn how its cylinder turned.",
          "I chose another broken music box and tuned the comb until it played."),
         ((), (), ()), subject="aiko"),
)


def _fixture(conn, store, case):
    memories = []
    for i, (note, history) in enumerate(zip(case.notes, case.history, strict=True), start=1):
        stamp = f"2026-11-{i * 6:02d}T12:00:00+00:00"
        mid = None
        for n, content in enumerate(history):
            role = "user" if n == len(history) - 1 else "assistant"
            mid = conn.execute("INSERT INTO messages(session_id,role,content,created_at) "
                               "VALUES('film-club',?,?,?)", (role, content, stamp)).lastrowid
        admission = {"evidence": [{"message_id": mid, "quote": history[-1]}]} if mid else {}
        conn.commit()
        kind = "self_tagged" if len(case.notes) == 1 else "fact"
        with timephrase.scoped_now(lambda stamp=stamp: datetime.fromisoformat(stamp)):
            memories.append(store.add(note, "pursuit_note" if case.subject == "aiko" else kind,
                                      np.ones(3, dtype=np.float32),
                                      source_session="film-club" if history else None,
                                      source_message_id=mid, metadata={"admission": admission},
                                      skip_dedupe=True))
    if case.subject == "aiko":
        return "pursuit", {"memories": memories}, memories
    if len(memories) == 1:
        return "boundary", {"memories": memories}, memories
    candidate = NarrativeCandidate(1, "studio", "user", memories)
    return "aspiration", {"candidates": [candidate]}, memories


def _citations(proposal, outputs, offered):
    item = _match_output(proposal, outputs)
    refs = item.get("supporting_exchanges")
    if refs is None:
        return {"status": "missing" if item else "unmatched", "valid": []}
    if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
        return {"status": "malformed", "valid": []}
    evidence = {str(mid) for kind, mid in proposal.evidence if kind == "memory"}
    valid, invalid = [], []
    for ref in dict.fromkeys(refs):
        target = offered.get(ref)
        if target and str(target["memory_id"]) in evidence:
            valid.append(ref)
        else:
            invalid.append(ref)
    return {"status": "invalid" if invalid else "checked", "valid": valid, "invalid": invalid}


def _source_first(kwargs, offered):
    """Keep row IDs, provenance and family gates. Use the actual exchange for linked wording."""
    handles = {row["memory_id"]: ref for ref, row in offered.items()}

    def show(memory):
        if ref := handles.get(memory.id):
            return replace(memory, content=f"See original exchange [{ref}].")
        return memory

    if "candidates" in kwargs:
        return {**kwargs, "candidates": [
            replace(c, memories=[show(m) for m in c.memories]) for c in kwargs["candidates"]
        ]}
    return {**kwargs, "memories": [show(m) for m in kwargs["memories"]]}


def compare(client, conn, store, case, model, seed):
    kind, kwargs, memories = _fixture(conn, store, case)
    spec = next(s for s in CONCEPT_PROPOSERS if s.subject == case.subject and s.kind == kind)
    reader = SqlMemoryReader(conn)
    context, _, _ = capture_context(kwargs, None, reader, subject=case.subject)
    packet = dialogue_packet(conn, memories[::-1], now=NOW, max_chars=ALLOWANCE - len(context),
                             role_labels={"user": "Mira", "assistant": "Aiko"})
    for arm in ("memory", "dialogue", "source_first"):
        offered = {} if arm == "memory" else packet.exchanges
        inputs = _source_first(kwargs, offered) if arm == "source_first" and offered else kwargs
        dated = context
        if inputs is not kwargs:
            dated, _, _ = capture_context(inputs, None, reader, subject=case.subject,
                                          max_chars=ALLOWANCE - len(packet.text))
        trial = {"case": case.name, "expected": case.expected, "arm": arm, "offered": len(offered)}

        outputs = []

        def call(system, user, trial=trial, offered=offered, outputs=outputs, dated=dated):
            messages = [
                {"role": "system", "content": "\n\n".join((
                    timephrase.today_anchor(NOW), system, RULE, timephrase.STORED_TEXT_TIME_RULE,
                    ROUTING_RULE, "An extracted note can misstate its original. First write "
                    'a top-level "dialogue_reading" before "concepts". For each offered exchange '
                    "state whose claim it was, what happened or was only discussed, and the "
                    "limits the speaker placed on it. If the note conflicts, use the speaker's "
                    "actual account. Carry every material limit into the label itself. If the "
                    "remaining evidence cannot meet the family rule, return an empty concepts "
                    "list. Inside each concepts item include supporting_exchanges, a list of "
                    "the E handles supporting it. A note and its original are one source. "
                    "Without exchanges use an empty reading and empty handle lists.",
                ))},
                {"role": "user", "content": user + dated + (packet.text if offered else "")},
            ]
            started = time.monotonic()
            raw, usage = client.chat_json(messages, model=model, timeout_seconds=120,
                                         options={"seed": seed, "temperature": 0,
                                                  "num_ctx": 8192, "num_predict": 512},
                                         surface="concept_dialogue_replay")
            trial.update(prompt_tokens=usage.prompt_tokens,
                         completion_tokens=usage.completion_tokens,
                         elapsed_ms=round((time.monotonic() - started) * 1000),
                         finish=usage.done_reason)
            if usage.done_reason == "length":
                raise ValueError("truncated")
            result = json.loads(raw)
            if not isinstance(result, dict) or not isinstance(result.get("concepts"), list):
                raise ValueError("invalid output")
            proposals = ConceptSynthesisWorker._parse(raw)
            trial["raw_proposals"] = len(result["concepts"])
            trial["dialogue_reading"] = result.get("dialogue_reading")
            outputs.extend(proposals)
            return proposals

        try:
            parsed = spec.propose(ProposerContext(call, user_name="Mira", assistant_name="Aiko",
                                                  clock=lambda: NOW), **inputs)
            trial["proposals"] = [
                {"label": p.label, "reason": p.rationale, "evidence": p.evidence,
                 "citations": _citations(p, outputs, offered)} for p in parsed
            ]
        except (ValueError, requests.RequestException) as exc:
            trial["error"] = str(exc)
        yield trial


def main():
    from scripts.live_scenarios import LoopbackPolicyClient, require_local_model

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, timephrase.scoped_now(lambda: NOW):
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=args.model), BASE, session)
        require_local_model(session, BASE, args.model)
        print(json.dumps({"model": args.model, "seed": args.seed}), flush=True)
        failed = False
        for case in CASES:
            with TemporaryDirectory(dir=scratch) as root:
                path = Path(root) / "fiction.db"
                db = ChatDatabase(path)
                with closing(db._get_conn()) as conn, closing(MemoryStore(path)) as store:
                    for trial in compare(client, conn, store, case, args.model, args.seed):
                        print(json.dumps(trial, ensure_ascii=True), flush=True)
                        failed |= "error" in trial
        return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
