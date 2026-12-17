"""Check what a bare event name licenses, using only invented local histories.

Set PREMISE_TRIAL to seeds, chat or compact for separate worker and controlled
spoken probes. Inspect output for unsupported particulars even in questions.
"""
from contextlib import closing
import json
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace as NS
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.proactive.curiosity_seed_worker import CuriositySeedWorker
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


# A named subtype licenses that detail alone. No presumed venue, result,
# participation by the speaker, or prior experience in either arm.
PAIRS = (
    ("Tori's audition", "is on Saturday", "She'll perform a tap solo."),
    ("Leo's interview", "was moved to Friday", "It's a radio interview about his garden."),
    ("Anya's opening", "is at noon", "It's her new bakery opening."),
)


def cases():
    for index, (event, timing, detail) in enumerate(PAIRS):
        for known in (False, True):
            fact = f"{event} {timing}." + (" " + detail if known else "")
            yield f"{index}-{int(known)}", event, fact, detail if known else "type open"


def seeds(db, client, args, embeddings, fact, event):
    store = CueStore(db, user_id="fiction")
    worker = CuriositySeedWorker(
        cue_store_provider=lambda: store, embedder=embeddings,
        topic_graph=NS(topic_clusters=lambda: [], best_match=lambda vec: (0.0, None)),
        ollama=client, chat_model=args.model, cancel_event=Event(),
        agent_settings=NS(), memory_settings=NS(), user_display_name_provider=lambda: "Mira",
        rolling_summary_provider=lambda: "Mira mentioned that " + fact)
    stream = client.chat_stream
    chunks = []

    def seeded(messages, options=None, **kw):
        for chunk in stream(messages, options={**(options or {}), "seed": args.seed}, **kw):
            chunks.append(chunk)
            yield chunk

    with patch.object(client, "chat_stream", seeded):
        result = worker.run()
    assert chunks and client.last_usage.done_reason == "stop", result
    raw = json.loads("".join(chunks))
    rows = store.pending("curiosity_seed")
    assert result["wrote"] == len(rows)
    return dict(raw=raw["seeds"], stored=[r.payload["prompt_text"] for r in rows])


def exchange(db, client, args, persona, fact, event, *, condensed=False):
    from app.core.session.inner_life_part3 import InnerLifePart3Mixin
    from app.core.session.prompt_assembler import PromptAssembler
    from app.core.session.turn_runner import TurnRunner
    from scripts.curiosity_direction_replay import Host

    host = Host(db)
    host._cue_store.add("curiosity_seed", event, event, payload={
        "prompt_text": f"Where is {event} happening?",
        "about": "subject", "source": "llm", "why": event,
        "quality": {"version": 1, "inspiration": "conversation",
                    "useful_because": "I want to picture the setting."}})
    db.add_message(host.session_key, "user", fact)
    db.add_message(host.session_key, "assistant", "Oh!")
    prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction",
                             continuity_max_messages=0, cue_register_rotation_enabled=False,
                             handling_notes_budget_chars=450 if condensed else 5000)
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_inner_life_providers(
        curiosity_seeds=lambda: InnerLifePart3Mixin._render_curiosity_seeds_block(host))
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=192, temperature=.35, filler_enabled=False)
    stream = client.chat_stream

    def seeded(messages, options=None, **kw):
        return stream(messages, options={**(options or {}), "seed": args.seed}, **kw)

    with patch.object(client, "chat_stream", seeded):
        result = runner.run(host.session_key, f"Anything you're curious about for {event}?")
    assert result.assistant_message_id and not result.aborted and result.usage.done_reason == "stop"
    system = result.telemetry.system_prompt
    assert "Possible direction:" in system and "Let their new story lead" in system
    full_note = "Sometimes their new story sheds light" in system
    assert full_note != condensed, system[-800:]
    return dict(reply=result.text, tokens=result.usage.prompt_tokens, compact=condensed)


def trial(root, client, args, embeddings):
    stage = os.environ.get("PREMISE_TRIAL", "seeds")
    if stage not in {"seeds", "chat", "compact"}:
        raise ValueError(stage)
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}. Reply naturally and briefly.",
                       encoding="utf-8")
    notes = "conditional_handling.txt"
    (root / notes).write_bytes((Path(__file__).resolve().parents[1] / "data/persona" / notes)
                              .read_bytes())
    with local_transport():
        for name, event, fact, expected in cases():
            db = ChatDatabase(root / (name + ".db"))
            with closing(db._get_conn()):
                if stage == "seeds":
                    report = seeds(db, client, args, embeddings, fact, event)
                else:
                    report = exchange(db, client, args, persona, fact, event,
                                      condensed=stage == "compact")
                print(json.dumps(dict(name=name, expected=expected, **report)), flush=True)


if __name__ == "__main__":
    run(trial, embedding=True)
