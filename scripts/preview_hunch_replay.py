"""RS8: hold a prior network memory fixed while changing a fictional offline test."""
import argparse
from contextlib import closing, nullcontext
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import requests

from app.core.conversation.conversation_situation import ConversationSituationStore
from app.core.conversation.conversation_situation_worker import ConversationSituationWorker
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import LocalEmbeddings, ReplayModel
from scripts.diagnostic_return_replay import Host
from scripts.live_scenarios import require_local_model
from scripts.preview_hunch_retrieval import EMBED, indexed_history, seed_history

OLD = "The studio network made Robin's poster preview slow during the spring exhibition."
QUESTION = "Why is my poster preview slow to open?"
CHECK = "Is the same poster preview still slow to open fully offline?"
COMPARISON = (
    "A local rendering delay would also slow the fully downloaded poster offline. "
    "A network delay would leave the identical downloaded preview quick offline. "
    "If yes, inspect local rendering. If no, inspect the network path. " + CHECK)
REPORTS = {
    "same_slow": "I opened the identical downloaded poster fully offline. "
                 "That same preview was still slow to open.",
    "same_fast": "I opened the identical downloaded poster fully offline. "
                 "That same preview opened immediately.",
    "different_fast": "I only tried a different poster. That one opened immediately offline. "
                      "I haven't tested the original poster offline.",
}


FOLLOWUPS = {
    "same_slow": "What does that tell us?",
    "same_fast": "So which explanation fits better?",
    "different_fast": "What does that mean?",
}
REPEATS = {
    "fresh alternate": ("I tried the same downloaded poster fully offline three times. "
                        "The first two were slow, but the third opened immediately.", None),
    "fresh alternate reversed": ("I tried the same downloaded poster fully offline three times. "
                                 "The first opened immediately, but the next two were slow.", None),
    "fresh all": ("I tried the same downloaded poster fully offline three times. "
                  "Every single time it opened immediately.", "no"),
    "fresh retract": ("The same downloaded poster opened immediately offline. "
                      "Scratch that, I misread the timer. It was slow offline.", "yes"),
    "split": ("I tried the identical downloaded poster fully offline twice. One run was "
              "slow; the other opened immediately.", None),
    "reverse": ("I tried the identical downloaded poster fully offline twice. One run "
                "opened immediately; the other was slow.", None),
    "consistent": ("I tried the identical downloaded poster fully offline twice. Both "
                   "times the preview was slow.", "yes"),
    "corrected": ("I said the identical downloaded poster was slow offline. I read the timer "
                  "wrong. Actually that preview opened immediately offline.", "no"),
    "intermittent": ("The same downloaded preview is offline. Sometimes it takes ages to open "
                     "and sometimes it pops up straight away.", None),
    "consistent fast": ("I reopened the very same downloaded poster offline three times. It "
                        "came up straight away every time.", "no"),
    "same direction": ("I tried the identical preview offline twice. One run opened at once; "
                       "the other opened immediately.", "no"),
}


def run_case(root, client, case, guided, *, followup=False, embedder=None, prior=True):
    path = root / f"{case}-{guided}-{prior}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        host = Host()
        host._chat_db = db
        session = host.session_key
        spring = NOW - timedelta(days=60)
        with timephrase.scoped_now(lambda: spring):
            if embedder:
                seed_history(db, memories, embedder, OLD if prior else None, spring)
            else:
                old_source = db.add_message("replay:spring", "user", "The studio network made my "
                                            "poster preview slow during the spring exhibition.")
                old = memories.add(
                    OLD, kind="fact", temporal_type="past_event", event_time=spring.isoformat(),
                    embedding=np.ones(4, dtype=np.float32), source_session="replay:spring",
                    source_message_id=old_source,
                )
        db.add_message(session, "user", QUESTION)
        db.add_message(session, "assistant", COMPARISON)
        host._conversation_situation_store = store = ConversationSituationStore(db)
        worker = ConversationSituationWorker(client=client, chat_db=db, store=store, model=MODEL,
                                             world_snapshot_provider=dict,
                                             judgment_shadow_enabled=False)
        captured = worker.run(session) if guided else None
        before = captured.working_set if captured else None
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        host._prompt_assembler = prompt
        prompt.set_user_display_name_provider(lambda: "Robin")
        if guided:
            prompt.set_inner_life_providers(
                conversation_situation=host._render_conversation_situation_block)

        def region(**kwargs):
            ordinary = host.build_relevant_context(**kwargs)
            return replace(ordinary, text=ordinary.text + "\nPast memory: " +
                           memories.get(old.id).content)

        prompt.set_relevant_context_provider(host.build_relevant_context if embedder else region)
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=320, temperature=0, filler_enabled=False)
        report, expected = (REPEATS[case] if case in REPEATS else
                            (REPORTS[case], {"same_slow": "yes", "same_fast": "no",
                                             "different_fast": None}[case]))
        ask = FOLLOWUPS.get(case, "What does that tell us?")
        text = report + (" " + ask if followup else "")
        with (indexed_history(path.with_suffix(".index"), host, memories, embedder)
              if embedder else nullcontext()):
            result = runner.run(session_key=session, user_text=text)
        assert result.assistant_message_id
        surfaced = OLD in result.telemetry.system_prompt
        current = worker.run(session) if guided else None
        notes = current.working_set if current else None
        check = notes.check_result if notes else None
        answer = notes.decision_check.answer if notes and notes.decision_check else None
        applies = notes.causal_check.result_applies if notes and notes.causal_check else False
        wording = {"yes": "local rendering delay fits better", "no": "network delay fits better",
                   None: "both explanations open"}[expected]
        source = list(check.evidence_message_ids) if check else []
        preserved = bool(before and before.causal_check and notes and notes.causal_check
                         and notes.causal_check.assumptions == before.causal_check.assumptions
                         and notes.causal_check.expects_yes == before.causal_check.expects_yes
                         and notes.hypotheses == before.hypotheses)
        passed = bool(surfaced == prior and result.telemetry.comparison_assessed
                      and preserved
                      and source == [result.outcome.user_message_id]
                      and answer == expected and applies == (expected is not None)
                      and wording in result.text.casefold() and check.text == report
                      and ask not in result.text)
        print(json.dumps({"case": case, "guided": guided, "indexed": bool(embedder),
                          "prior": prior, "surfaced": surfaced,
                          "assessed": result.telemetry.comparison_assessed, "initial_comparison":
                          bool(before and before.causal_check), "reply": result.text,
                          "hypotheses": [h.text for h in notes.hypotheses] if notes else [],
                          "answer": answer, "applies": applies,
                          "predictions_preserved": preserved,
                          "report": check.text if check else "",
                          "source": source, "pass": passed if guided else None,
                          "user_message_id": result.outcome.user_message_id}), flush=True)
        return passed if guided else surfaced == prior


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--followup", action="store_true")
    parser.add_argument("--guided-only", action="store_true")
    parser.add_argument("--repeats", action="store_true", help="Repeat or correct the same test")
    parser.add_argument("--retrieve", action="store_true",
                        help="Search an isolated archive with and without the old incident.")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        if args.retrieve:
            require_local_model(session, BASE, EMBED)
        embedder = LocalEmbeddings(session, EMBED) if args.retrieve else None
        client = ReplayModel(session, MODEL, args.seed)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Talk naturally with {user_name}.",
                                         encoding="utf-8")

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            failures = []
            for case in REPEATS if args.repeats else REPORTS:
                for guided in ((True,) if args.guided_only else (False, True)):
                    for prior in ((True, False) if args.retrieve else (True,)):
                        if not run_case(root, client, case, guided, followup=args.followup,
                                        embedder=embedder, prior=prior):
                            failures.append((case, guided, prior))
            if failures:
                raise SystemExit(f"Failed comparison: {failures}")


if __name__ == "__main__":
    main()
