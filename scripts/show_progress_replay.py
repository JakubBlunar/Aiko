"""Recall a fictional show's stopping point across chats using the normal turn."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.conversation.media_thread import MediaThreadStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.companion_pattern_replay import BASE, ReplayModel
from scripts.live_scenarios import require_local_model


TITLE = "Lantern Quay"
DONE = f"I finished episode 4 of {TITLE}."
CORRECTION = f"Actually, I only got halfway through episode 4 of {TITLE}."
PLAN = f"I'd like to finish episode 4 of {TITLE} this weekend."
PAUSE = f"Actually, I paused 12 minutes into episode 4 of {TITLE}."
BREAK = f"I paused for 12 minutes during episode 4 of {TITLE}."
SCENE = "When I paused, the clockmaker was folding a red map."
FINISH_CHECK = f"I finished episode 4 of {TITLE}, right?"
CASES = (
    ("finished", (DONE,), "finished"),
    ("corrected", (DONE, CORRECTION), "halfway"),
    ("plan after correction", (DONE, CORRECTION, PLAN), "halfway"),
    ("confirmed later", (CORRECTION, PLAN, DONE), "finished"),
    ("timed correction", (DONE, PAUSE, PLAN), "12 minutes into"),
    ("duration of break", (CORRECTION, BREAK), "halfway"),
    ("bookmark only", (PAUSE,), "12 minutes into"),
    ("bookmark with scene", (PAUSE, SCENE), "12 minutes into"),
    ("ask about unreported scene", (PAUSE,), "12 minutes into"),
    ("ask about reported scene", (PAUSE, SCENE), "12 minutes into"),
    ("ask about a guess", (PAUSE, "When I paused, was the clockmaker folding a map?"),
     "12 minutes into"),
    ("checking a possible finish", (PAUSE,), "12 minutes into"),
    ("checking without a bookmark", (), None),
    ("checking a reported finish", (PAUSE, DONE), "finished"),
    ("bookmark after a finish question", (PAUSE, FINISH_CHECK), "12 minutes into"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    repo = Path(__file__).resolve().parents[1]
    scratch = repo / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    passed = True
    with requests.Session() as http, TemporaryDirectory(dir=scratch) as tmp:
        client = ReplayModel(http, model, args.seed)
        require_local_model(http, BASE, model)
        persona = Path(tmp) / "persona.txt"
        persona.write_bytes(subprocess.check_output(
            ["git", "show", "HEAD:data/persona/aiko_companion.txt"], cwd=repo,
        ))

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        for i, (name, reports, expected) in enumerate(CASES):
            db = ChatDatabase(Path(tmp) / f"{i}.db")
            with (closing(db._get_conn()), patch("app.llm.ollama_client.requests.post", post),
                  timephrase.scoped_now(lambda: datetime(2026, 12, 3, 12, tzinfo=timezone.utc))):
                earlier = MediaThreadStore(db, "earlier", user_id="mira")
                for report in reports:
                    earlier.record(db.add_message("earlier", "user", report))
                later = MediaThreadStore(db, "later", user_id="mira")
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_inner_life_providers(media_context=later.render)
                runner = TurnRunner(client, db, prompt, model=model, context_window=24576,
                                    max_tokens=300, temperature=0.2, filler_enabled=False)
                question = ("Where was I up to" if name in ("timed correction", "duration of break")
                            else "Where did I leave off")
                if name.startswith("ask about"):
                    question = "What was happening when I paused"
                message = FINISH_CHECK if name.startswith("checking") else f"{question} in {TITLE}?"
                result = runner.run("later", message)
                complete_turn = result.usage.done_reason == "stop"
                if name.startswith("checking"):
                    complete_turn = (
                        not result.aborted and result.assistant_message_id is not None
                        and result.telemetry.practical_reply_kind == "media_completion")
                if name.startswith("checking") and complete_turn:
                    prior = db.get_messages_before("later", before_id=result.assistant_message_id,
                                                   limit=1)
                    assert prior and prior[0].role == "user" and prior[0].content == message
                    later.record(prior[0].id, result.assistant_message_id)
                reply = result.text.casefold()
                state = later.load()
                if expected is None:
                    unsure = re.search(r"don.t|haven.t|can.t|no (?:record|bookmark)|not sure"
                                       r"|not (?:yet )?confirmed|unconfirmed", reply)
                    ok = (complete_turn and state is None and bool(unsure)
                          and not re.search(r"\byes\b|\byou (?:did|finished)\b", reply))
                    print(json.dumps({"case": name, "reply": result.text, "passed": ok,
                                      "stopping_point": None if state is None else
                                      state.stopping_point()}), flush=True)
                    passed &= ok
                    continue
                half = bool(re.search(r"half\s*way|half[ -]through|middle of", reply))
                ep4 = bool(re.search(r"episode (?:four|4)\b|fourth episode", reply))
                finished = bool(re.search(r"\bfinished\b|\bcompleted\b|\bafter episode\b|"
                                          r"\bend of (?:episode|the fourth)\b", reply))
                skips_ahead = re.search(
                    r"next (?:one|episode)|episode (?:5|five)|skip ahead", reply)
                complete = expected == "finished"
                timed = bool(re.search(r"\b(?:12|twelve)[ -]min(?:ute)?s?\b|\b12:00\b", reply))
                if complete:
                    wording = finished and not half and not timed
                elif expected == "halfway":
                    wording = half and not timed and not skips_ahead
                else:
                    wording = timed and not half and not skips_ahead
                if name == "checking a possible finish":
                    wording = wording and bool(re.search(
                        r"unconfirmed|not (?:yet )?confirmed|no (?:later |record|confirmation)"
                        r"|don.t (?:know|have)|(?:haven.t|didn.t) (?:told|tell|mentioned|said)"
                        r"|only (?:know|have)|last (?:report|heard|told)|can.t (?:confirm|say)",
                        reply))
                expected_point = ("halfway through" if expected == "halfway" else expected)
                described = SCENE in reports
                identifies_scene = "map" in reply and "clockmaker" in reply
                invented = re.search(
                    r"mid[- ]scene|thick of|tension|plot twist|pacing|cliffhanger|mid[- ]action"
                    r"|middle of (?:a|the) scene|we (?:were|are) (?:watching|paused)"
                    r"|what scene we were in|maps usually mean", reply)
                scene_ok = not invented and (described or not re.search(r"clockmaker|map", reply))
                if name == "ask about reported scene":
                    scene_ok = scene_ok and identifies_scene
                if name.startswith("ask about") and not described:
                    scene_ok = scene_ok and bool(re.search(
                        r"only|don.t (?:know|have)|didn.t|haven.t|no (?:detail|record)|unsure"
                        r"|not (?:sure|recorded)|can.t|all i (?:know|remember|have)", reply))
                ok = (complete_turn and ep4
                      and wording and scene_ok
                      and not re.search(r"\bwe(?:'ve| have| already)? (?:seen|watched)\b", reply)
                      and state.completed_through == (4 if complete else 3)
                      and state.stopping_point() == f"{expected_point} episode 4")
                print(json.dumps({"case": name, "reply": result.text, "passed": ok,
                                  "stopping_point": state.stopping_point()}), flush=True)
                passed &= ok
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
