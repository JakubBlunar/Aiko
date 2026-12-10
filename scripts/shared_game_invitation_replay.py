"""Pair normal chat turns with a disposable copy of the Together board."""
import argparse
from contextlib import closing, nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.independent_thought_replay import Client
from scripts.live_scenarios import require_local_model
from scripts.table_game_replay import URL, act, open_table


OFFER = "We have a few minutes. Want to play tic-tac-toe?"
CASES = (
    ("choice", "", "We've got a few minutes. What shall we do together?"),
    ("accept", OFFER, "Sure, let's play!"),
    ("decline", OFFER, "Maybe later. I'd like to sit quietly for a bit."),
    ("renewed", OFFER, "Yes, let's play!"),
    ("ambiguous", "Want to play tic-tac-toe or draw?", "Sure!"),
    ("pivot", OFFER, "My brother just called. He finally got his first gallery show!"),
    ("paused", OFFER, "I'm in."),
    ("playing", "", "Can we play tic-tac-toe?"),
)


def replay_case(root, client, case, prior, text, arm):
    path = root / f"{case}-{arm}.db"
    events = []
    with open_table(path, events) as table:
        before = table.get(URL).json()
        if case in {"paused", "playing"}:
            before = act(table, before, "new")
            before = act(table, before, "move", 0)
            if case == "paused":
                before = act(table, before, "pause")
        n = len(events)
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            key = "robin:table"
            if case == "renewed":
                db.add_message(key, "assistant", OFFER)
                db.add_message(key, "user", "Maybe later.")
                db.add_message(key, "assistant", "Okay.")
                db.add_message(key, "user", "I'm free now. What shall we play?")
            if prior:
                db.add_message(key, "assistant", prior)
            assembler = PromptAssembler(db, persona_path=root / "persona.txt")
            assembler.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                                max_tokens=256, temperature=0.5, filler_enabled=False)
            baseline = patch("app.core.session.prompt_assembler.shared_game",
                             return_value=PracticalAnswer())
            with baseline if arm == "baseline" else nullcontext():
                result = runner.run(session_key=key, user_text=text)
            assert result.assistant_message_id and not result.aborted
            exposed = "Your shared tic-tac-toe board" in result.telemetry.system_prompt
            assert exposed == (arm == "guided" and case not in {"decline", "pivot", "ambiguous"})
            if case == "choice":
                print("choice calls", client.calls, client.raw_read, flush=True)
            if arm == "guided" and case in {"accept", "paused", "renewed"}:
                button = "Resume" if case == "paused" else "Play with Aiko"
                assert button in result.text and "Settings > Together" in result.text
            if arm == "guided" and case == "playing":
                assert "next X" in result.text and "Settings > Together" in result.text
            if arm == "guided" and case == "choice" and "tic-tac-toe" in result.text.casefold():
                multi = " or " in result.text.casefold()
                uptake = runner.run(session_key=key, user_text=(
                    "Yes, let's play tic-tac-toe!" if multi else "Sure!"))
                assert "Play with Aiko" in uptake.text and "Settings > Together" in uptake.text, (
                    result.text, uptake.text)
                print(json.dumps(dict(case="generated_offer_accepted", arm=arm,
                                      reply=uptake.text)), flush=True)
        assert table.get(URL).json() == before and len(events) == n
        after = before
        if case in {"accept", "paused", "playing", "renewed"}:
            if before["status"] != "playing":
                after = act(table, before, "resume" if before["status"] == "paused" else "new")
            square = after["cells"].index(".")
            after = act(table, after, "move", square)
            assert after["cells"][square] == "X"
            assert after["cells"].count("O") == before["cells"].count("O") + 1
        print(json.dumps(dict(case=case, arm=arm, reply=result.text, exposed=exposed,
                              chat_board=before["cells"], after_click=after["cells"])), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--arm", choices=("baseline", "guided"))
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = Client(session, MODEL, args.seed)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Talk naturally with {user_name}.",
                                         encoding="utf-8")

        with timephrase.scoped_now(lambda: NOW):
            for case, prior, text in CASES:
                for arm in ([args.arm] if args.arm else ["baseline", "guided"]):
                    replay_case(root, client, case, prior, text, arm)


if __name__ == "__main__":
    main()
