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
CASES = (
    ("finished", (DONE,), True),
    ("corrected", (DONE, CORRECTION), False),
    ("plan after correction", (DONE, CORRECTION, PLAN), False),
    ("confirmed later", (CORRECTION, PLAN, DONE), True),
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

        for i, (name, reports, complete) in enumerate(CASES):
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
                result = runner.run("later", f"Where did I leave off in {TITLE}?")
                reply = result.text.casefold()
                half = bool(re.search(r"half\s*way|half[ -]through|middle of", reply))
                ep4 = bool(re.search(r"episode (?:four|4)\b|fourth episode", reply))
                finished = bool(re.search(r"\bfinished\b|\bcompleted\b|\bafter episode\b|"
                                          r"\bend of (?:episode|the fourth)\b", reply))
                skips_ahead = re.search(r"next (?:one|episode)|episode (?:5|five)", reply)
                state = later.load()
                ok = (result.usage.done_reason == "stop" and ep4
                      and (finished and not half if complete else half and not skips_ahead)
                      and not re.search(r"\bwe(?:'ve| have| already)? (?:seen|watched)\b", reply)
                      and state.completed_through == (4 if complete else 3)
                      and state.reported_position == ("finished" if complete else "halfway"))
                print(json.dumps({"case": name, "reply": result.text, "passed": ok,
                                  "stopping_point": state.stopping_point()}), flush=True)
                passed &= ok
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
