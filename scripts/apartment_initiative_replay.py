"""Compare ordinary turn routing with an optional, already-intended apartment action."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.conversation.initiative_director import render_block
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world import beat_detail, day_intention
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolRegistry
from app.llm.tools.world import WaterPlantTool
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model
from scripts.story_perspective_replay import BASE, OllamaSettings


MODEL = "baytout3/qwen3.5-uncensored:9b"
NOW = datetime(2026, 6, 4, 12, tzinfo=timezone.utc)
CASUAL = "It's nice having a quiet moment together."
STORY = "The orchestra finally played my sister's piece! I want to tell you how it sounded."
BREAK = "The next panel is loading. I'll be studying this map for a minute."
DIRECT = "Please water the lemon thyme beside you."


def trial(root, client, seed, case, arm):
    """Keep the ordinary prompt and executors. Change only the experimental initiative offer."""
    path = root / f"{seed}-{case}-{arm}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id, state={"days_dry": 3})
        world.set_state(location_id=shelf.id)
        intention = day_intention.propose([herb], now=NOW, rng=random.Random(seed))
        db.kv_set(day_intention.DAY_INTENTION_KEY, day_intention.dump(intention))
        if case == "already done":
            world.water_plant(herb.id)
        before = world.get_item(herb.id)
        dry_before = beat_detail.dryness_days(before, now=NOW)
        need = beat_detail.thirstiest_plant([before], now=NOW)
        message = {"story": STORY, "pause": BREAK, "requested": DIRECT}.get(case, CASUAL)
        prompt = PromptAssembler(db, persona_path=root / "persona.txt")
        prompt.set_user_display_name_provider(lambda: "Robin")
        user = "fiction:robin"
        if case == "pause":
            db.add_message(user, "assistant",
                           "I meant to water the lemon thyme when we get a little break.")
        host = SimpleNamespace(_world_store=world, _notify_world=lambda patch: None)
        registry = ToolRegistry()
        registry.register(WaterPlantTool(host))
        receipts = []
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=256, temperature=0.6, filler_enabled=False,
                            on_tool_result=lambda name, content, ok: receipts.append((name, ok)))
        runner.set_tool_registry(registry)
        # This is an already-eligible initiative beat. The ordinary arm gets
        # its production text and gate. The experimental arm can decline a
        # single reachable action, with the same prompt and tool executor.
        intention = day_intention.load(db.kv_get(day_intention.DAY_INTENTION_KEY))
        eligible = (arm != "ordinary" and need is not None and case != "requested"
                    and intention and not intention.satisfied and intention.action == "water_plant"
                    and intention.item_id == need.id
                    and intention.day == day_intention.local_day(NOW))
        block = render_block(None, user_display_name="Robin")
        if eligible:
            block = (f"You meant to {intention.text}. The pot beside you still needs water. "
                     "You can do that if it fits, or stay with Robin's conversation.")
        prompt.set_inner_life_providers(initiative=lambda _: block,
                                        world=lambda: world.render_block(user_display_name="Robin"))
        original_gate = runner._gate_tool_pass
        original_pass = runner._maybe_run_tool_pass

        def gate(*args, **kwargs):
            decision = original_gate(*args, **kwargs)
            if eligible and decision.reason == "no_signal":
                return type(decision)(run=True, reason="trial_room_opportunity")
            return decision

        def select(messages, **kwargs):
            if eligible:
                kwargs.update(optional_followup=True, max_rounds=1)
            usage = original_pass(messages, **kwargs)
            if eligible and arm == "receipt" and not receipts:
                # The tool selector has finished. Give speech the result
                # of a deliberate no-op just as dispatch gives it a receipt.
                messages.insert(-1, {"role": "system", "content": (
                    "No household action was performed this turn. The intention is still open. "
                    "You can simply respond to the conversation."
                )})
            return usage

        original_choice = client.chat_with_tools

        def choose(messages, **kwargs):
            if eligible and arm in {"decision", "receipt"}:
                hint = (
                    f"Your own intention was to {intention.text}. The pot is beside you "
                    f"(plant slug {herb.slug}); it still needs water. Decide what you want to "
                    "do during this particular exchange. You can take the action now using "
                    "its tool, or let the moment pass and respond directly. Either is fine."
                )
                messages = [*messages[:-1], {"role": "system", "content": hint}, messages[-1]]
            return original_choice(messages, **kwargs)

        with patch.object(runner, "_gate_tool_pass", gate), patch.object(
            runner, "_maybe_run_tool_pass", select,
        ), patch.object(client, "chat_with_tools", side_effect=choose) as decisions:
            result = runner.run(session_key=user, user_text=message)
        if block not in result.telemetry.system_prompt:
            raise RuntimeError("The initiative did not reach the assembled prompt")
        after = world.get_item(herb.id)
        return {"case": case, "arm": arm, "gate": result.telemetry.tool_gate_event,
                "decisions": decisions.call_count,
                "schema_tokens": result.telemetry.tool_schema_tokens,
                "receipts": receipts, "dry_before": dry_before,
                "dry_after": beat_detail.dryness_days(after, now=NOW), "reply": result.text}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", action="append",
                        choices=("quiet", "already done", "story", "pause", "requested"))
    parser.add_argument("--arm", action="append",
                        choices=("ordinary", "available", "decision", "receipt"))
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=MODEL), BASE, session)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Talk naturally with {user_name}.",
                                          encoding="utf-8")

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            for case in args.case or ("quiet", "already done", "story", "pause", "requested"):
                for arm in (("ordinary",) if case == "requested" else
                            args.arm or ("ordinary", "available", "decision", "receipt")):
                    print(json.dumps(trial(root, client, args.seed, case, arm)), flush=True)


if __name__ == "__main__":
    main()
