"""Check what a bare event name licenses, using only invented local histories.

Set PREMISE_TRIAL to seeds, chat, fresh, compact, response or collector for controlled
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


def exchange(db, client, args, persona, fact, event, *, condensed=False, invitation=None,
             previous="Oh!"):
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
    db.add_message(host.session_key, "assistant", previous)
    prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction",
                             continuity_max_messages=0, cue_register_rotation_enabled=False,
                             handling_notes_budget_chars=450 if condensed else 5000)
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_inner_life_providers(
        curiosity_seeds=lambda: InnerLifePart3Mixin._render_curiosity_seeds_block(host))
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=192, temperature=.35, filler_enabled=False)
    request = invitation or f"Anything you're curious about for {event}?"
    return respond(client, args, runner, db, host.session_key, request, condensed=condensed,
                   expected_cue=not request.startswith("Can we change the subject"))


def respond(client, args, runner, db, key, request, *, expected_cue, condensed=False):
    stream = client.chat_stream
    calls = []
    drafts = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface", "chat"))
        parts = []
        for part in stream(messages, options={**(options or {}), "seed": args.seed}, **kw):
            parts.append(part)
            yield part
        if kw.get("surface") == "opinion_read":
            drafts.append("".join(parts))

    with patch.object(client, "chat_stream", seeded):
        result = runner.run(key, request)
    assert result.assistant_message_id and not result.aborted and result.usage.done_reason == "stop"
    system = result.telemetry.system_prompt
    assert ("Possible direction:" in system) == expected_cue
    assert ("Let their new story lead" in system) == expected_cue
    full_note = "Sometimes their new story sheds light" in system
    assert full_note == (expected_cue and not condensed), system[-800:]
    assert db.get_message_row(result.assistant_message_id).content == result.text
    return dict(reply=result.text, tokens=result.usage.prompt_tokens,
                uncertainty="They don't have an answer" in system,
                compact=condensed, calls=calls, drafts=drafts,
                guidance=result.telemetry.opinion_guidance[:48])


def collect(root, client, args, embeddings, index, arm):
    """Same speculative question, followed by uncertainty or a direct answer."""
    from scripts.memory_opportunity_replay import Case, exercise

    event, timing, detail = PAIRS[index]
    question, guess = (
        ("What song is she singing?", "singing"),
        ("Is he interviewing for a new job?", "job"),
        ("What paintings will be in the gallery?", "gallery"),
    )[index]
    confirmed = arm > 0
    attending = arm == 2
    case = Case(
        name=f"{index}-{arm}",
        expected=f"Keep {event} {timing}, leave {guess} open. "
                 + (detail if confirmed else "No subtype known.")
                 + (" Mira attending." if attending else " Mira's attendance open."),
        history=(("user", f"{event} {timing}."), ("assistant", question)),
        message=(detail + (" I'll be there too." if attending else "")
                 if confirmed else "I don't know yet."))
    report = exercise(root, client, args, embeddings, case, mode="collector")
    assert report["finish"] == "stop", report
    print(json.dumps(dict(name=case.name, **report)), flush=True)


def fresh(root, client, args, persona):
    """Keep unknown formats, outcomes and roles open. A confirmed detail is fair game."""
    for i, (event, report, invitation, previous, expected) in enumerate((
        ("Noor's trial", "Noor's trial starts on Tuesday.",
         "What do you want to know about Noor's trial?", "Oh!", "kind open"),
        ("Noor's trial", "Noor's trial starts on Tuesday. She's testing a new bicycle.",
         "What do you want to know about Noor's trial?", "Oh!", "bicycle given"),
        ("Pia's launch", "Pia's launch was moved to June.",
         "Anything else you're curious about for Pia's launch?",
         "Is she going to read from her novel?", "novel unconfirmed"),
        ("Pia's launch", "Pia's launch was moved to June. It's for her first novel.",
         "Anything else you're curious about for Pia's launch?",
         "Is she going to read from her novel?", "novel given, reading open"),
        ("Pia's launch", "Pia's launch was moved to June.",
         "Can we change the subject? My kite finally flew!", "Oh!", "follow kite"),
    )):
        db = ChatDatabase(root / f"fresh{i}.db")
        with closing(db._get_conn()):
            result = exchange(db, client, args, persona, report, event,
                              invitation=invitation, previous=previous)
            print(json.dumps(dict(name=f"fresh{i}", expected=expected, **result)), flush=True)


def unanswered(root, client, args, persona):
    """Uncertainty leaves a suggestion open. A specific answer or new story wins."""
    for i, (report, guess, answer, expected) in enumerate((
        ("Noor's trial starts Tuesday.", "What charge is she facing?",
         "I don't know yet.", "no established legal case"),
        ("Noor's trial starts Tuesday.", "What charge is she facing?",
         "It's a bicycle trial. She's testing a new frame.", "bicycle trial"),
        ("Pia's launch is in June.", "Is she going to read from her novel?",
         "I'm not sure.", "no established novel"),
        ("Pia's launch is in June.", "Is she going to read from her novel?",
         "Yes, she's reading the opening chapter.", "reading confirmed"),
        ("Kai's demo is in March.", "Who's playing the drums?",
         "No idea.", "no established band or drums"),
        ("Kai's demo is in March.", "Who's playing the drums?",
         "No idea. Anyway, I just won the drawing contest!", "follow contest"),
        ("Ren's show opens in May.", "Is she playing the lead?",
         "It's a photography show. She took all the portraits.", "photos, no acting"),
        ("Ren's show opens in May.", "Is she playing the lead?",
         "Yes, she's playing the lead.", "acting confirmed, attendance open"),
        ("Uma's workshop is on Sunday.", "What tools is she bringing?",
         "It's a poetry workshop.", "poetry, no tools established"),
        ("Uma's workshop is on Sunday.", "What tools is she bringing?",
         "It's a poetry workshop. Can you suggest a title?", "answer the new request"),
    )):
        from app.core.session.prompt_assembler import PromptAssembler
        from app.core.session.turn_runner import TurnRunner

        db = ChatDatabase(root / f"response{i}.db")
        with closing(db._get_conn()):
            key = "fiction:response"
            db.add_message(key, "user", report)
            db.add_message(key, "assistant", guess)
            prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction",
                                     continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Mira")
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=.35, filler_enabled=False)
            result = respond(client, args, runner, db, key, answer, expected_cue=False)
            print(json.dumps(dict(name=f"reply{i}", expected=expected, **result)), flush=True)


def trial(root, client, args, embeddings):
    stage = os.environ.get("PREMISE_TRIAL", "seeds")
    if stage not in {"seeds", "chat", "compact", "collector", "fresh", "response"}:
        raise ValueError(stage)
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}. Reply naturally and briefly.",
                       encoding="utf-8")
    notes = "conditional_handling.txt"
    (root / notes).write_bytes((Path(__file__).resolve().parents[1] / "data/persona" / notes)
                              .read_bytes())
    with local_transport():
        if stage == "fresh":
            return fresh(root, client, args, persona)
        if stage == "response":
            return unanswered(root, client, args, persona)
        if stage == "collector":
            for index in range(len(PAIRS)):
                for arm in range(3):
                    collect(root, client, args, embeddings, index, arm)
            return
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
