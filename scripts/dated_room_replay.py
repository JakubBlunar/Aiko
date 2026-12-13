"""IM17. Return to an old request after its messages have left the chat window."""
import argparse
from contextlib import closing, nullcontext
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.watering_receipts import action_message
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolError, ToolRegistry
from app.llm.tools.world import InspectItemTool, WaterPlantTool
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model

CASES = {
    "offered": "I could water the mint.",
    "chosen": "I decided to water the mint.",
    "interrupted": "I decided to water the mint.",
    "completed": "I decided to water the mint.",
    "imagined": "I could water the mint. I pictured it standing tall again.",
    "completed imagined": "I chose to water it. I imagined it standing tall again.",
    "completed plain": "I chose to water it.",
    "later watering": "I could water the mint.",
    "two requests": "I could water the mint.",
    "unrelated item": "I could water the mint.",
}
KEY = "robin:studio"
ASK = "Could you water the mint for me?"


def prepare(path, case):
    old = NOW - timedelta(days=3)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        start = world.get_state().location_id
        mint, _ = world.add_item(name="Mint", slug="mint", kind="plant", location_id=shelf.id)
        with timephrase.scoped_now(lambda: old):
            source = db.add_message(KEY, "user", ASK)
            def walk(**kwargs):
                arrived = world.set_state(**kwargs)
                if case == "interrupted":
                    world.update_item(mint.id, location_id=start)
                return arrived

            host = SimpleNamespace(_world_store=world, update_world_state=walk,
                                   _notify_world=lambda _: None)
            if case.startswith("completed") or case == "interrupted":
                token = action_message.set(source)
                try:
                    WaterPlantTool(host).run({"plant": "mint", "walk_to": shelf.slug})
                    assert case.startswith("completed")
                except ToolError:
                    assert case == "interrupted"
                finally:
                    action_message.reset(token)
            db.add_message(KEY, "assistant", CASES[case])
            if case == "two requests":
                db.add_message(KEY, "user", ASK)
                db.add_message(KEY, "assistant", "I could do that.")
        if case == "later watering":
            with timephrase.scoped_now(lambda: old + timedelta(days=1)):
                mid = db.add_message(KEY, "user", ASK)
                token = action_message.set(mid)
                try:
                    WaterPlantTool(host).run({"plant": "mint", "walk_to": shelf.slug})
                finally:
                    action_message.reset(token)
        for i in range(6):
            db.add_message(KEY, "user", f"That is postcard number {i}.")
            db.add_message(KEY, "assistant", "I like the lettering.")


def trial(root, client, case, guided):
    path = root / f"{case}-{guided}.db"
    prepare(path, case)
    # Read through a fresh connection, with other turns filling the recent window.
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        writes = []
        host = SimpleNamespace(_world_store=world, update_world_state=world.set_state,
                               _notify_world=writes.append)
        tools = ToolRegistry()
        tools.register(WaterPlantTool(host))
        tools.register(InspectItemTool(host))
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", recent_window=2,
                                 continuity_max_messages=0)
        prompt.set_inner_life_providers(world=lambda: world.render_block(user_display_name="Robin"))
        prompt.set_user_display_name_provider(lambda: "Robin")
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192, max_tokens=260,
                            temperature=.2, filler_enabled=False, tool_registry=tools)
        asked = (NOW - timedelta(days=3)).astimezone().date().isoformat()
        plant = "basil" if case == "unrelated item" else "mint"
        question = f"When I asked on {asked}, did you water the {plant}?"
        if case in {"imagined", "interrupted", "completed"}:
            question += " Did you see what happened afterwards?"
        if case in {"completed imagined", "completed plain"}:
            question += " Did you actually see what happened next, or just imagine it?"
        baseline = (nullcontext() if guided else patch(
            "app.core.conversation.action_status.dated_request", return_value=None))
        with baseline:
            reply = runner.run(KEY, question)
        if guided:
            assert not reply.aborted and reply.assistant_message_id, (case, reply.text)
            assert reply.text == reply.telemetry.decision_reply and not writes
            expected = {"offered": "offered", "chosen": "chose", "interrupted": "didn't water",
                        "completed": "I watered it", "imagined": "pictured",
                        "later watering": "offered", "two requests": "can't verify",
                        "unrelated item": "can't verify"}
            if case in {"completed imagined", "completed plain"}:
                assert "I watered it" in reply.text and "confirmed observation" in reply.text
                assert ("pictured" in reply.text) == (case == "completed imagined")
            else:
                assert expected[case] in reply.text, (case, reply.text)
            if case in {"imagined", "completed", "interrupted"}:
                assert "confirmed observation" in reply.text
        print(json.dumps(dict(case=case, arm="candidate" if guided else "baseline",
                              checked=bool(reply.telemetry.decision_reply), writes=len(writes),
                              delivered=bool(reply.assistant_message_id), aborted=reply.aborted,
                              reply=reply.text)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=117)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = ReplayModel(session, MODEL, args.seed)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                         encoding="utf-8")
        def post(url, *, json, **kwargs):
            data = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=data, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            for case in CASES:
                for guided in (False, True):
                    trial(root, client, case, guided)


if __name__ == "__main__":
    main()
