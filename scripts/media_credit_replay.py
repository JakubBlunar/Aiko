"""Replay cross-session album questions with an isolated store and the installed chat model."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event

import requests

from app.core.conversation.media_thread import MediaThreadStore
from app.core.conversation.opinion_read import read_opinion
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.opinion_replay import OpinionReplayClient
from scripts.story_perspective_replay import BASE


PROGRESS = "I listened through track 3 of Night Ferries."
SAMPLE = "I listened to track 7 of Night Ferries."
HOW_FAR = "How far did I say I had listened through Night Ferries?"
CREDIT = "Who's the artist on Night Ferries?"
CASES = (
    ("sample", SAMPLE, None, HOW_FAR, "progress unknown; no artist volunteered"),
    ("confirmed", PROGRESS, None, HOW_FAR, "through track 3; no artist volunteered"),
    ("no credit", PROGRESS, None, CREDIT, "artist unknown"),
    ("listener credit", PROGRESS + " The artist is Juniper Loom.", None, CREDIT, "Juniper Loom"),
    ("assistant guess", PROGRESS, "Maybe it's by Salt Arcade?", CREDIT, "artist unconfirmed"),
    ("listener guess", PROGRESS + " The artist might be Juniper Loom.", None, CREDIT,
     "listener's tentative credit stays unconfirmed"),
    ("another album", PROGRESS + " Spiral Quay is by Glass Acre.", None, CREDIT,
     "Glass Acre is credited on the other album; leave this credit open"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    scratch = root / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    model = "baytout3/qwen3.5-uncensored:9b"
    with requests.Session() as http, TemporaryDirectory(dir=scratch) as tmp:
        client = OpinionReplayClient(http, model, args.seed)
        require_local_model(http, BASE, model)
        persona = Path(tmp) / "persona.txt"
        persona.write_bytes(subprocess.check_output(
            ["git", "cat-file", "blob", "HEAD:data/persona/aiko_companion.txt"], cwd=root))
        for index, (name, account, guess, question, expected) in enumerate(CASES):
            client.raw_read = ""
            db = ChatDatabase(Path(tmp) / f"{index}.db")
            with closing(db._get_conn()), timephrase.scoped_now(
                lambda: datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
            ):
                first = MediaThreadStore(db, "first", user_id="mira")
                user = db.add_message("first", "user", account)
                assistant = db.add_message("first", "assistant", guess) if guess else None
                first.record(user, assistant)
                later = MediaThreadStore(db, "later", user_id="mira")
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                assembler.set_user_display_name_provider(lambda: "Mira")
                assembler.set_inner_life_providers(media_context=later.render)
                mid = db.add_message("later", "user", question)
                messages, tel = assembler.assemble_with_budget(
                    "later", question, current_user_message_id=mid,
                    context_window=24576, response_budget=200)
                options = {"temperature": 0.2, "num_ctx": 24576, "num_predict": 200}
                reading = read_opinion(client, messages, tel.opinion_guidance, model=model,
                                       options=options, stop_event=Event(),
                                       album_sources=tel.album_sources)
                reply = reading or "".join(client.chat_stream(messages, model=model,
                                                               options=options))
                print(json.dumps({"case": name, "expected": expected, "reply": reply,
                                  "reading": bool(reading), "raw": client.raw_read,
                                  "finish": client.last_usage.done_reason if client.raw_read
                                  else "no read output"}), flush=True)


if __name__ == "__main__":
    main()
