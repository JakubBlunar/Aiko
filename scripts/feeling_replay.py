"""K117 offline comparison. Grade blind.json before opening the matching key.json."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from random import SystemRandom
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import requests

from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.concepts.concept_view import ConceptView
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import OllamaSettings
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.feeling_cases import CASES
from scripts import feeling_change_cases
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


MODEL = "baytout3/qwen3.5-uncensored:9b"
BASE = "http://127.0.0.1:11434"
NOW = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
KEY = "fiction:lunch"
PRIOR = "I enjoy hearing how finished pieces of mine land with readers."
ARMS = ("ordinary", "concept", "appraisal")
APPRAISE = (
    "Privately interpret the latest event for Aiko from the transcript and any prior. "
    "Identify whose feeling, about what, what actually changed and why it matters to her. "
    "Leave unknown facts open. A prior is a tendency. Abstain when a special reading would "
    "add nothing. Return JSON with mode (hint or abstain), reading (one short optional "
    "perspective for Aiko, empty for abstain), ids (supporting transcript IDs), confidence "
    "(low, medium or high) and intensity (none, mild or strong). Do not draft dialogue."
)


class TreatmentPrompt(PromptAssembler):
    """Append the experimental material to the ordinary replay turn's system message."""
    extra = ""

    def assemble_with_budget(self, *args, **kwargs):
        messages, telemetry = super().assemble_with_budget(*args, **kwargs)
        if self.extra:
            messages[0] = {**messages[0], "content": messages[0]["content"] + "\n\n" + self.extra}
        return messages, telemetry


def seed_prior(db, path, prior=None):
    store = ConceptStore(db)
    label, occasions = prior or (PRIOR, (
        (7, "I liked hearing which ending stayed with the library readers."),
        (3, "It was lovely to hear from someone who read my finished scene.")))
    cid = store.add(Concept(label=label, subject="aiko", kind="affective", confidence=.9,
                            status="active"))
    with closing(MemoryStore(path)) as memories:
        for days, words in occasions:
            session = f"fiction:earlier-{days}"
            with timephrase.scoped_now(lambda days=days: NOW - timedelta(days=days)):
                mid = db.add_message(session, "assistant", words)
                mem = memories.add(words, "reflection", np.zeros(2, dtype=np.float32),
                                   source_session=session, source_message_id=mid, skip_dedupe=True)
            store.add_edge(ConceptEdge("memory", str(mem.id), "concept", str(cid), "evidence"))
    selected = ConceptView(store).for_consumer("live_policy", subject="aiko",
                                               candidate_filter=lambda c: c.kind == "affective")
    assert len(selected) == 1 and selected[0].concept_id == cid
    c = selected[0]
    return {"id": c.concept_id, "revision": c.updated_at, "label": c.label}


def accepted(raw, ids):
    note = json.loads(raw)
    refs = note["ids"]
    if (note["confidence"] not in {"low", "medium", "high"}
            or note["intensity"] not in {"none", "mild", "strong"}
            or not isinstance(refs, list) or not all(type(i) is int and i in ids for i in refs)
            or not isinstance(note["reading"], str)):
        raise ValueError("Invalid appraisal fields or source references")
    if note["mode"] == "abstain" and not note["reading"].strip():
        return note
    if (note["mode"] == "hint" and max(ids) in refs and 0 < len(note["reading"].strip()) <= 500):
        return note
    raise ValueError("Appraisal did not abstain or cite the current event")


def frozen_exchange(db, mid):
    rows = db.get_messages_before(KEY, before_id=mid + 1, limit=8)
    if not rows or rows[-1].id != mid or rows[-1].role != "user":
        raise ValueError("Missing or replaced target message")
    return rows


def run_case(root, case, client, persona, seed, legacy_references, narrow=False, split=False):
    replies = {}
    audit = {}
    for arm in (("concept", "change") if narrow else ARMS):
        path = root / f"{case.name}-{arm}.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            prior = seed_prior(db, path, case.prior) if case.writing_prior else None
            for role, line in (*case.history, ("user", case.latest)):
                mid = db.add_message(KEY, role, line)
            rows = frozen_exchange(db, mid)
            assert rows[-1].id == mid and rows[-1].content == case.latest
            prompt = TreatmentPrompt(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Robin")
            if arm != "ordinary" and prior:
                prompt.extra = "One of your usual tendencies: " + prior["label"]
            if arm in {"appraisal", "change"}:
                lines = [f"{r.id} " + timephrase.format_transcript(
                    [r], role_labels={"user": "Robin", "assistant": "Aiko"}) for r in rows]
                # The concept revision stays in our audit. An untyped number next to
                # transcript IDs tempted the first trial to cite it as a message.
                prior_text = (json.dumps(prior) if legacy_references else
                              (prior["label"] if prior else "None"))
                question = feeling_change_cases.QUESTION if narrow else APPRAISE
                packet = "\n".join(lines) + "\nPrior: " + prior_text
                if split:
                    question = feeling_change_cases.SPLIT_QUESTION
                    packet = feeling_change_cases.split_packet(lines, prior_text)
                raw, usage = client.chat_json([
                    {"role": "system", "content": timephrase.today_anchor() + "\n" + question},
                    {"role": "user", "content": packet},
                ], model=MODEL, options={"temperature": 0.4, "seed": seed, "num_ctx": 8192,
                                         "num_predict": 192}, surface="feeling_replay")
                audit = {"raw": raw, "concept": prior, "done": usage.done_reason,
                         "messages": {r.id: r.content for r in rows}}
                try:
                    if usage.done_reason == "length":
                        raise ValueError("Truncated appraisal")
                    if narrow:
                        hint = feeling_change_cases.change_hint(raw, rows)
                    else:
                        note = accepted(raw, {r.id for r in rows})
                        hint = note["reading"] if note["mode"] == "hint" else ""
                except (KeyError, TypeError, ValueError) as exc:
                    audit["invalid"] = str(exc)
                else:
                    if hint:
                        prompt.extra += "\nPossible reading for you, if useful: " + hint
            runner = TurnRunner(client, db, prompt, model=MODEL, temperature=.4,
                                context_window=8192, max_tokens=192, filler_enabled=False)
            reply = runner.run(KEY, case.latest, resume_user_message_id=mid)
            assert not reply.aborted and db.get_message_row(reply.assistant_message_id).content
            assert frozen_exchange(db, mid) == rows
            replies[arm] = reply.text
    return replies, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--narrow", action="store_true", help="Run the fresh two-arm change trial")
    parser.add_argument("--split-packet", action="store_true",
                        help="Use explicit source fields and include the held-out archive cases")
    parser.add_argument("--case", nargs="+")
    parser.add_argument("--legacy-references", action="store_true",
                        help="Reproduce the first trial's numeric prior ID in the worker prompt")
    parser.add_argument("--output", type=Path, required=True, help="New folder for blind ratings")
    args = parser.parse_args()
    if args.split_packet and not args.narrow:
        parser.error("--split-packet requires --narrow")
    cases = feeling_change_cases.CASES if args.narrow else CASES
    if args.split_packet:
        cases += feeling_change_cases.HOLDOUT
    if args.case and not set(args.case) <= {c.name for c in cases}:
        parser.error("Unknown case for this trial")
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    blind, key = {}, {}
    args.output.mkdir(parents=True, exist_ok=False)
    with (TemporaryDirectory(prefix="feelings-", dir=scratch) as temp, requests.Session() as http,
          timephrase.scoped_now(lambda: NOW)):
        http.trust_env = False
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=MODEL, context_window=8192),
                                     BASE, http)
        require_local_model(http, BASE, MODEL)

        def seeded_post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        persona = Path(temp) / "persona.txt"
        persona.write_text("You are Aiko. Answer {user_name} naturally and briefly.\n",
                           encoding="utf-8")
        with patch("app.llm.ollama_client.requests.post", seeded_post):
            for case in cases:
                if args.case and case.name not in args.case:
                    continue
                replies, audit = run_case(Path(temp), case, client, persona, args.seed,
                                          args.legacy_references, args.narrow, args.split_packet)
                arms = list(replies)
                SystemRandom().shuffle(arms)
                codes = dict(zip("ABC"[:len(arms)], arms, strict=True))
                blind[case.name] = {"history": case.history, "latest": case.latest,
                                    "rubric": case.expect,
                                    "replies": {k: replies[a] for k, a in codes.items()}}
                key[case.name] = {"arms": codes, "appraisal": audit}
                print(case.name, flush=True)
    for name, results in (("blind", blind), ("key", key)):
        (args.output / f"{name}.json").write_text(json.dumps({
            "model": MODEL, "seed": args.seed, "legacy_references": args.legacy_references,
            "narrow": args.narrow, "split_packet": args.split_packet, "cases": results,
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
