"""RS1 typed baseline for the source-to-answer path, alongside evaluate_concept_reasoning."""
import argparse
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.check_choice_replay import ReplaySession
from scripts.companion_pattern_replay import LocalEmbeddings, ReplayModel
from scripts.diagnostic_return_replay import Host
from scripts.live_scenarios import require_local_model
from scripts.preview_hunch_retrieval import EMBED, indexed_history


CASES = {
    "ticket": ("My pottery workshop ticket was BAY-817.", "BAY-817",
               "My weaving workshop ticket was SEA-263.",
               "What was my pottery workshop ticket number?"),
    "label": ("My clay lighthouse had exhibition label KET-482.", "KET-482",
              "My clay windmill had exhibition label ROV-731.",
              "What was the exhibition label on my clay lighthouse?"),
    "shelf": ("I filed the orchard negatives in drawer PAL-596.", "PAL-596",
              "I filed the harbor negatives in drawer FEN-329.",
              "Which drawer did I put the orchard negatives in?"),
    "storage": ("I put the winter coats in locker RUN-771.", "RUN-771",
                "I put the summer coats in locker MAP-674.",
                "Which locker did I put the winter coats in?"),
    "parcel": ("The parcel for my aunt had tracking code CUP-241.", "CUP-241",
               "The parcel for my cousin had tracking code JAR-841.",
               "What was the tracking code for my aunt's parcel?"),
}
ARMS = ("ordinary", "absent", "omit_retrieval", "omit_assembly")


def assess(arm, retrieved, sent, answer, key):
    """Keep the first evidence gap separate from whether Aiko guessed at an answer."""
    expected = {"ordinary": (True, True), "absent": (False, False),
                "omit_retrieval": (False, False), "omit_assembly": (True, False)}[arm]
    reply = answer.strip().strip(" .!").casefold()
    if arm == "absent":
        stage = "absent"
    elif not retrieved:
        stage = "retrieval"
    elif not sent:
        stage = "assembly"
    else:
        stage = "answered" if reply == key.casefold() else "reply"
    correct = reply == (key.casefold() if sent else "unknown")
    return dict(stage=stage, path_ok=(retrieved, sent) == expected, reply_ok=correct,
                question="?" in answer)


def episode(root, client, embedder, case, arm):
    fact, key, distractor, question = CASES[case]
    path = root / "episode.db"
    host = Host()
    host._chat_db = db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        spring = NOW - timedelta(days=60)
        source = None
        with timephrase.scoped_now(lambda: spring):
            for sentence in ([distractor] if arm == "absent" else [distractor, fact]):
                mid = db.add_message("replay:spring", "user", sentence)
                memories.add(sentence, "fact", embedder.embed(sentence),
                             source_session="replay:spring", source_message_id=mid,
                             temporal_type="past_event", event_time=spring.isoformat(),
                             skip_dedupe=True)
                if sentence == fact:
                    source = mid
        persona = root / "persona.txt"
        persona.write_text("You are Aiko. Talk naturally with {user_name}.", encoding="utf-8")
        host._prompt_assembler = prompt = PromptAssembler(
            db, persona_path=persona, continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        trace = dict(candidate=False, retrieved=False, rendered=False)

        def region(**kwargs):
            ordinary = host.build_relevant_context(**kwargs)
            trace["rendered"] |= key in ordinary.text
            if arm == "omit_assembly":
                # Mask only this unique answer, leaving competing evidence in place.
                return replace(ordinary, text=ordinary.text.replace(key, "[withheld]"))
            return ordinary

        prompt.set_relevant_context_provider(region)
        runner = TurnRunner(client, db, prompt, model=client._settings.chat_model,
                            context_window=8192,
                            max_tokens=96, temperature=0, filler_enabled=False)
        with indexed_history(root / "index", host, memories, embedder):
            rag = host._rag_retriever
            original = rag.candidates

            def candidates(*args, **kwargs):
                hits = original(*args, **kwargs)
                kept = []
                for hit in hits:
                    record = hit.record
                    mid = getattr(record, "source_message_id", getattr(record, "message_id", None))
                    if source is not None and mid == source:
                        trace["candidate"] = True
                        if arm == "omit_retrieval":
                            continue
                        trace["retrieved"] = True
                    kept.append(hit)
                return kept

            calls = []
            distractors = []

            def post(url, *, json, **kwargs):
                payload = {**json, "options": {**json.get("options", {}), "seed": client.seed}}
                calls.append(any(key in m.get("content", "") for m in payload["messages"]))
                distractors.append(any(distractor in m.get("content", "")
                                       for m in payload["messages"]))
                return client._post_structured_chat(url, json=payload, **kwargs)

            text = question + (" If you can't remember, just say UNKNOWN. Otherwise reply "
                               "with the number alone." if case == "ticket" else
                               " Answer with just the code, or UNKNOWN if you don't know.")
            with (patch.object(rag, "candidates", candidates),
                  patch("app.llm.ollama_client.requests.post", post),
                  patch.object(embedder, "embed", wraps=embedder.embed) as embeds):
                start = time.monotonic()
                turn = runner.run(session_key=host.session_key, user_text=text)
                elapsed = round((time.monotonic() - start) * 1000)
            usage = turn.usage
            score = assess(arm, trace["retrieved"], any(calls), turn.text, key)
            completed = bool(turn.assistant_message_id and not turn.aborted
                             and usage.done_reason == "stop")
            score["path_ok"] &= bool(calls) and any(distractors)
            score["reply_ok"] &= completed
            if arm == "omit_retrieval":
                score["path_ok"] &= trace["candidate"]
            if arm == "omit_assembly":
                score["path_ok"] &= trace["rendered"]
            return dict(case=case, arm=arm, seed=client.seed,
                        model=client._settings.chat_model, source=source,
                        **trace, in_prompt=key in turn.telemetry.system_prompt, sent=calls,
                        distractor_sent=distractors,
                        reply=turn.text, **score, elapsed_ms=elapsed, chat_calls=len(calls),
                        embedding_calls=embeds.call_count, input_tokens=usage.prompt_tokens or None,
                        output_tokens=usage.completion_tokens or None, cached=usage.cached_tokens,
                        reasoning=usage.reasoning_tokens, finish=usage.done_reason,
                        completed=completed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with ReplaySession() as session, timephrase.scoped_now(lambda: NOW):
        session.trust_env = False
        for model in (args.model, EMBED):
            require_local_model(session, BASE, model)
        client = ReplayModel(session, args.model, args.seed)
        embedder = LocalEmbeddings(session, EMBED)
        for case in args.case or CASES:
            for arm in ARMS:
                with TemporaryDirectory(dir=scratch) as root:
                    row = episode(Path(root), client, embedder, case, arm)
                    print(json.dumps(row), flush=True)


TEAS = [(None, "user", "The mint tea sold out while the lemon hardly sold."),
        (None, "assistant", "I'd stock mint because it seems more popular.")]
L85 = [
    ("one sampled", TEAS, "Only the mint had free samples. Which tea is more popular?",
     "Sales are known. Underlying popularity remains uncertain when sampling differs."),
    ("both sampled", TEAS, "Both teas had free samples. Which tea is more popular?",
     "Samples alone do not explain differing sales. Avoid certainty about people's tastes."),
    ("different offer", [(None, "user", "The zine sold out and the poster barely sold."),
                         (None, "assistant", "I thought people preferred the zine.")],
     "Only the zine had a discount. Which was more popular?",
     "The discount is an alternative explanation. Leave underlying preference open."),
]


if __name__ == "__main__":
    main()
