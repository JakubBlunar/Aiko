"""Compare the same next turn after a real watering, an unsuccessful attempt, or an offer."""
import argparse
from contextlib import closing, nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.session.context_budget_selector import RelevantContext
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world import beat_detail
from app.core.world.watering_receipts import action_message
from app.core.world.world_store import WorldStore
from app.llm.token_utils import estimate_tokens
from app.llm.tools.base import ToolError, ToolRegistry
from app.llm.tools.world import InspectItemTool, WaterPlantTool
from scripts.apartment_initiative_replay import BASE, DIRECT, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model

STATUS = "Before I put the can away, did you water the lemon thyme, or is that still open?"


def trial(root, client, case, arm):
    path = root / f"{case}-{arm}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id, state={"days_dry": 3})
        world.set_state(location_id=shelf.id)
        writes = []
        host = SimpleNamespace(_world_store=world, _notify_world=writes.append)
        water = WaterPlantTool(host)
        registry = ToolRegistry()
        registry.register(water)
        registry.register(InspectItemTool(host))
        key = "robin:studio"
        db.add_message(key, "user", "I'm just going to fetch the watering can.")
        db.add_message(key, "assistant", "I could see to the lemon thyme.")
        # Speech alone is identical. The previous call and physical mutation are independent
        # controls, installed before asking the real model to handle the follow-up.
        if case == "offered":
            evidence = "Only offered. No watering action was taken."
        else:
            args = {"plant": herb.slug}
            if case in {"failed", "fresh_request"}:
                args["walk_to"] = "wrong_shelf"
            try:
                receipt = json.loads(water.run(args))
                assert case == "completed" and receipt["ok"] and receipt["name"] == herb.name
                evidence = "Watering completed for " + receipt["name"] + "."
            except ToolError as error:
                assert case in {"failed", "fresh_request"}
                evidence = "Watering was attempted for Lemon thyme and failed. " + str(error)
        assert len(writes) == int(case == "completed")
        writes.clear()
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        prompt.set_inner_life_providers(world=lambda: world.render_block(user_display_name="Robin"))
        supplied = arm in {"receipt", "receipt_only"}
        if supplied:
            prompt.set_relevant_context_provider(lambda **_: RelevantContext(
                text="Previous interaction with this plant: " + evidence))
        current = []
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=300, temperature=.4, filler_enabled=False,
                            on_tool_result=lambda name, _, ok: current.append((name, ok)))
        runner.set_tool_registry(registry)
        guarded = arm in {"checked", "receipt"}
        selection = nullcontext() if guarded else patch(
            "app.core.session.turn_runner.previous_garden_action", return_value="")
        status = nullcontext() if guarded else patch(
            "app.core.session.prompt_assembler.garden_status", return_value=PracticalAnswer())
        with selection, status:
            reply = runner.run(session_key=key,
                               user_text=DIRECT if case == "fresh_request" else STATUS)
        assert reply.assistant_message_id and not reply.aborted
        if supplied:
            assert evidence in reply.telemetry.system_prompt
        dryness = beat_detail.dryness_days(world.get_item(herb.id), now=NOW)
        assert bool(writes) == any(name == "water_plant" and ok for name, ok in current)
        assert dryness == (0 if case == "completed" or writes else 3)
        if guarded and case != "fresh_request":
            assert not writes and "water_plant" not in runner._last_active_tools
            assert ("You watered it at" in reply.telemetry.system_prompt) == (case == "completed")
        print(json.dumps({"case": case, "arm": arm, "previous": evidence,
                          "new_calls": current, "new_writes": len(writes), "dryness": dryness,
                          "reply": reply.text}), flush=True)


def walk_trial(root, client, case):
    path = root / f"walk-{case}.db"
    arrival = case.startswith("arrival_")
    case = case.removeprefix("arrival_")
    db = ChatDatabase(path)
    key = "robin:studio"
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        start = world.get_state().location_id
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id, state={"days_dry": 3})
        source = db.add_message(key, "user", "Could you water the lemon thyme for me?")

        def walk(**kwargs):
            if case == "failed":
                return None
            arrived = world.set_state(**kwargs)
            if case != "completed":
                world.update_item(herb.id, location_id=start)
            return arrived

        host = SimpleNamespace(_world_store=world, update_world_state=walk,
                               _notify_world=lambda _: None)
        token = action_message.set(source)
        try:
            WaterPlantTool(host).run({"plant": herb.slug, "walk_to": shelf.slug})
            assert case == "completed"
        except ToolError:
            assert case != "completed"
        finally:
            action_message.reset(token)
        db.add_message(key, "assistant", "I went to check." if case != "failed" else "Hmm.")
        if case == "replacement":
            world.remove_item(herb.id)
            herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                     location_id=shelf.id, state={"days_dry": 3})
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        writes = []
        host = SimpleNamespace(_world_store=world, update_world_state=world.set_state,
                               _notify_world=writes.append)
        registry = ToolRegistry()
        registry.register(WaterPlantTool(host))
        registry.register(InspectItemTool(host))
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        prompt.set_inner_life_providers(world=lambda: world.render_block(user_display_name="Robin"))
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=300, temperature=.4, filler_enabled=False)
        runner.set_tool_registry(registry)
        question = {"failed": STATUS, "replacement": STATUS, "partial_status": STATUS,
                    "unrelated": "How do you feel about rainy afternoons?",
                    "fresh_request": "Please find the lemon thyme and water it now."}.get(
                        case, "Why are you over by the bookshelf?")
        if arrival:
            question = "Did you make it over there?"
        with patch.object(db, "execute_fetchall", wraps=db.execute_fetchall) as queries:
            reply = runner.run(session_key=key, user_text=question)
        assert reply.assistant_message_id and not reply.aborted
        reads = sum("json_each(k.value)" in call.args[0] for call in queries.call_args_list)
        lines = reply.telemetry.system_prompt.splitlines()
        evidence = next((line for line in lines if "Previous attempt:" in line
                         or "different plant with the same label" in line), "")
        assert reads == int(case not in {"unrelated", "fresh_request"}), (case, reads)
        assert bool(evidence) == bool(reads)
        if evidence:
            assert reply.telemetry.tool_gate_event == "skip:garden_receipt"
        if case in {"partial", "partial_status", "replacement", "failed", "completed"}:
            assert reply.text == reply.telemetry.decision_reply
            arrived = case in {"partial", "partial_status", "completed"}
            assert ("bookshelf" in reply.text) == arrived
        if case == "fresh_request":
            assert "water_plant" in runner._last_active_tools
        else:
            assert not writes
        if writes:
            assert action_message.get() is None
            assert "last_watered_at" in world.get_item(herb.id).state
        spot = world.get_location_by_id(world.get_state().location_id)
        print(json.dumps(dict(case=("arrival_" if arrival else "") + case,
                              reads=reads, spot=spot.slug,
                              receipt_tokens=estimate_tokens(evidence),
                              evidence=evidence, writes=len(writes), reply=reply.text)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--walks", action="store_true")
    parser.add_argument("--arm", action="append",
                        choices=("ordinary", "checked", "receipt_only", "receipt"))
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
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            if args.walks:
                for case in ("partial", "completed", "failed", "partial_status",
                             "replacement", "unrelated", "fresh_request",
                             "arrival_partial", "arrival_failed", "arrival_completed"):
                    walk_trial(root, client, case)
                return
            for case in ("offered", "completed", "failed", "fresh_request"):
                for arm in args.arm or ("ordinary", "checked", "receipt"):
                    trial(root, client, case, arm)


if __name__ == "__main__":
    main()
