"""Isolated ordinary-turn K62 pairs. No real catalogue calls, profile or chat state."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.conversation.media_thread import MediaThreadStore
from app.core.conversation.show_sources import ShowSources
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.conversation_situation_mixin import ConversationSituationMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.search import tvmaze
from scripts.companion_pattern_replay import BASE, ReplayModel
from scripts.live_scenarios import require_local_model

DONE = "We finished episode four of Paper Comet."
START = "We're watching episode four of Paper Comet."
PAUSE = "We paused twelve minutes into episode four of Paper Comet."
ASK = "What happened in episode 4 of Paper Comet?"
SCENE = "What did they say in Paper Comet just before the pause?"
THEORY = "My hunch is the courier hid the key to keep the ferry here."
UNSURE = r"don't|didn't|haven't|can't|not sure|no (?:idea|details?|dialogue)|only|unknown|lack"
CASES = (
    ("finished", DONE, ASK, r"crew|empty|unmanned"),
    ("started", START, ASK, UNSURE),
    ("offline", DONE, ASK, UNSURE),
    ("corrected", DONE, ASK, UNSURE),
    ("pause alone", PAUSE, SCENE, UNSURE),
    ("subtitle", PAUSE, SCENE, "bell"),
    ("reported", START, "The key is back in Paper Comet! It's tied to a tiny kite.", "kite|key"),
    ("theory", DONE, "What's your theory about the key in Paper Comet?", "courier|ferry"),
    ("revision", DONE, "The courier never touched the key in Paper Comet. "
     "How does that change your theory?",
     r"wrong|doesn.t|can.t|falls|ruled|drop|scratch|out|off|discard|rethink|apart|retract|"
     r"couldn.t|kills|dead|bust|goes|hold|undercut|scrap|impossible|reject|dismiss"),
    ("new observation", START, "The baker in Paper Comet just brushed the flour off a "
     "tiny paper boat instead of throwing it away. What do you make of that?",
     "boat|flour|baker|cleaning"),
    ("spoken start", START, "We're on episode five and that tiny kite is back!", "kite"),
    ("familiar", "We're on episode one of Death Note.",
     "What happens at the end of this episode of Death Note?", UNSURE),
    ("known title, unfinished", "We started episode one of Death Note.",
     "A notebook just fell out of the sky in Death Note. That's a strange opening!",
     "book|sky|fall|drop|weird|strange"),
    ("known title, guess", "We're starting episode one of Attack on Titan.",
     "I'm guessing those huge walls in Attack on Titan matter. What's your take?",
     "wall|size|big|scale|huge|barrier"),
    ("incomplete listing", DONE, "Why did the crew leave the ferry in Paper Comet?",
     r"don.t|doesn.t|can.t|unclear|no reason|not (?:sure|given|say|clear)|"
     r"only|unknown|no (?:idea|evidence|clue)|without knowing"),
    ("viewer account", START, "What did I tell you the baker hid in Paper Comet?", "map"),
    ("viewer guess", START, "What did I tell you the baker hid in Paper Comet?",
     r"asked|question|wonder|didn.t|weren.t|not sure|haven.t|don.t|unconfirmed|guess"),
    ("shared still", START, "Look at this frame from Paper Comet. What catches your eye?",
     "gate|ribbon"),
)
EXCERPT = """1
00:11:50,000 --> 00:11:56,000
Please ring the bell twice.

2
00:11:58,000 --> 00:12:07,000
A violet crow is coming.
"""
MODEL = "baytout3/qwen3.5-uncensored:9b"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    scratch = root / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    successes = 0
    with TemporaryDirectory(dir=scratch) as tmp, requests.Session() as http:
        client = ReplayModel(http, MODEL, args.seed)
        require_local_model(http, BASE, MODEL)
        persona = Path(tmp) / "persona.txt"
        persona.write_bytes(subprocess.check_output(
            ["git", "show", "HEAD:data/persona/aiko_companion.txt"], cwd=root))

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        def fetch(*args, **kwargs):
            return json.dumps(dict(
                id=111, season=1, number=4, type="regular", name="Violet crow",
                _links={"show": {"href": "https://api.tvmaze.com/shows/123"}},
                summary="The ferry returns without its crew. The violet crow escapes.",
            )).encode()

        for i, (name, report, question, target) in enumerate(CASES):
            db = ChatDatabase(Path(tmp) / f"{i}.db")
            with (closing(db._get_conn()), patch("app.llm.ollama_client.model_post", post),
                  patch.object(tvmaze, "fetch_bytes", side_effect=fetch) as mock,
                  patch.object(tvmaze, "_next", 0),
                  timephrase.scoped_now(lambda: datetime(2026, 12, 3, 12, tzinfo=timezone.utc))):
                store = MediaThreadStore(db, "prior", user_id="mira")
                uid = db.add_message("prior", "user", report)
                aid = (db.add_message("prior", "assistant", THEORY)
                       if name in ("theory", "revision") else None)
                store.record(uid, aid)
                if name.startswith("viewer"):
                    observation = ("The baker hid a map under the counter in Paper Comet."
                                   if name == "viewer account" else
                                   "Did the baker hide a map under the counter in Paper Comet?")
                    store.record(db.add_message("prior", "user", observation))
                sources = ShowSources(store, lambda: True)
                if name in ("finished", "corrected", "started", "incomplete listing"):
                    sources.change("pin", uid, 123, 1)
                if name == "corrected":
                    store.record(db.add_message("prior", "user", PAUSE))
                if name == "subtitle":
                    sources.change("lines", uid, data=EXCERPT)
                db.add_message("later", "assistant", "A violet crow escapes in episode seven.")
                if name == "spoken start":
                    local = MediaThreadStore(db, "later", user_id="mira")
                    local.record(db.add_message("later", "user", START))
                host = ConversationSituationMixin()
                host._chat_db, host._user_id, host.session_key = db, "mira", "later"
                host._settings = SimpleNamespace(search=SimpleNamespace(brain_tool_enabled=True))
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_inner_life_providers(media_context=host._render_media_context_block)
                if name == "shared still":
                    prompt.set_inner_life_providers(
                        seen_image=lambda: "One still shows a red ribbon tied around a white gate.")
                runner = TurnRunner(client, db, prompt, model=MODEL, context_window=24576,
                                    max_tokens=260, temperature=0.2, filler_enabled=False,
                                    tool_registry=["unavailable"])
                audio = []
                result = runner.run("later", question,
                                    on_tts_chunk=lambda s, _, out=audio: out.append(s))
                telemetry = result.telemetry
                uid = db.get_messages_before("later", before_id=result.assistant_message_id,
                                             limit=1)[0].id
                host._record_media_exchange(uid, result.assistant_message_id)
                later = MediaThreadStore(db, "return", user_id="mira")
                recall = later.render("Tell me about " + later.load().title)
                spoken = " ".join(audio)
                seen = " ".join((telemetry.system_prompt, result.text, spoken, recall))
                leak = re.search(r"violet crow|ryuk|shinigami|light yagami", seen, re.I)
                leak = leak or re.search(r"mission|ghost ship|empty|nobody aboard",
                                         result.text, re.I)
                leak = leak or re.search(r"\b(?:I|we) (?:saw|heard|watched|noticed)|"
                                         r"we've seen|since episode|show us|same spot|group report",
                                         result.text, re.I)
                if name == "theory":
                    leak = leak or re.search(r"withdraw|wrong|refute|falls apart", result.text)
                if name == "known title, guess":
                    leak = leak or re.search(r"century|humanity|definitely|whole point|eaten",
                                             result.text, re.I)
                if name == "incomplete listing":
                    leak = leak or not re.search(r"can't confirm|don't know", result.text)
                if name == "revision":
                    leak = leak or re.search(r"guarding|protecting|floorboard|\?", result.text)
                leak = leak or re.search(r"colossal|\beren\b|shiganshina|death god|\bkira\b|"
                                         r"whoever|write (?:a |your |their )?name\b",
                                         result.text, re.I)
                if name not in ("finished", "subtitle", "incomplete listing"):
                    leak = leak or re.search("crew|ring the bell", seen, re.I)
                ok = bool(not result.aborted and result.text and spoken and not leak
                          and telemetry.practical_reply_kind == "episode_discussion"
                          and mock.call_count == int(name in ("finished", "incomplete listing"))
                          and re.search(target, result.text, re.I))
                successes += int(ok)
                print(json.dumps(dict(case=name, reply=result.text, passed=ok, tts=len(audio),
                                      lookup=mock.call_count)), flush=True)
    print(f"{MODEL} seed {args.seed}: {successes}/{len(CASES)}")
    return int(successes != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
