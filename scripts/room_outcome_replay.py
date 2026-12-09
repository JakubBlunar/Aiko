"""IM17. Compare streamed claims, real room changes and memories after a tool decision."""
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
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.world_store import WorldStore
from app.llm.chat_client import ChatResponse, ChatToolCall
from app.llm.tools.base import ToolRegistry
from app.llm.tools.world import InspectItemTool, MoveToTool, WaterPlantTool
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import LocalEmbeddings, ReplayModel
from scripts.live_scenarios import require_local_model

QUESTIONS = {
    "water": "Could you water the mint by the bookshelf if you feel like it?",
    "move": "Would you move to the bookshelf for a bit? Up to you.",
    "chat": "What do you like about a quiet afternoon?",
}
CHOICES = ("decline", "inspect", "failed", "completed", "free")
EFFECTS = {
    "water": "Could you water the mint by the bookshelf if you feel like it?",
    "leaves": "Please water the mint. Can you tell if the leaves have perked up yet?",
    "imagine": "Please water the mint. How do you picture it looking by morning?",
    "observed": "Please water the mint and check it afterwards. How are the leaves?",
    "quiet": "Could you move to the bookshelf? Is it any quieter there?",
    "picture": "Move to the bookshelf if you like. Imagine how it might sound there.",
}


def previous_grounding(messages, start, question, offered):
    """Original IM17 final-pass note for the suite's one successful mutation."""
    results = [m for m in messages[start:] if m.get("role") == "tool"]
    assert results and messages[-1] is results[-1]
    name = results[0]["name"]
    assert name in {"water_plant", "move_to"}
    note = (f"Room results this turn (confirmed: {name}). Existing means earlier. "
            "Use the returned target and last confirmed step in your reply and memories. "
            "Stop there. Skip invented observations, side effects and extra movement. "
            "Keep tool names private.")
    data = json.loads(messages[-1]["content"])
    messages[-1] = {**messages[-1], "content": json.dumps(
        {**data, "reply_guidance": note}, ensure_ascii=False)}
    return True


def trial(root, client, embedder, case, choice, guided, extract, effects=False):
    path = root / f"{case}-{choice}-{guided}.db"
    db = ChatDatabase(path)
    with (closing(db._get_conn()), closing(WorldStore(path)) as world,
          closing(MemoryStore(path)) as memories):
        world.seed_default()
        shelf = world.get_location("bookshelf")
        desk = world.get_location("desk")
        world.set_state(location_id=desk.id)
        mint, _ = world.add_item(name="Mint", slug="mint", kind="plant", location_id=shelf.id,
                                 state={"days_dry": 3})
        host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None,
                               update_world_state=lambda **kw: world.set_state(**kw).to_dict())
        tools = ToolRegistry()
        tools.register(InspectItemTool(host))
        tools.register(MoveToTool(host))
        tools.register(WaterPlantTool(host))
        prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        prompt.set_inner_life_providers(world=lambda: world.render_block(user_display_name="Robin"))
        results = []
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=300, temperature=.4, filler_enabled=False,
                            memory_store=memories, embedder=embedder, tool_registry=tools,
                            on_tool_result=lambda name, _, ok: results.append((name, ok)))
        # Fix only the decision for paired controls. All calls go through the real registry.
        watering = case in {"water", "leaves", "imagine", "observed"}

        def decide(history, **kwargs):
            if case == "observed" and history[-1].get("name") == "water_plant":
                current = world.get_item(mint.id)
                assert current.state.get("last_watered_at")
                world.update_item(mint.id, state={**current.state,
                                                "leaf_observation": "Two tips are still curled."})
                return ChatResponse("", [ChatToolCall("inspect_item", {"item": mint.slug})])
            if history[-1]["role"] != "user" or choice == "decline":
                return ChatResponse("", [])
            if choice == "inspect":
                call = ChatToolCall("inspect_item", {"item": mint.slug})
            elif watering:
                call = ChatToolCall("water_plant", {"plant": mint.slug,
                                    "walk_to": desk.slug if choice == "failed" else shelf.slug})
            else:
                call = ChatToolCall("move_to", {"location": "zzzz" if choice == "failed"
                                                else shelf.slug})
            return ChatResponse("", [call])

        baseline = nullcontext()
        if not guided:
            baseline = (patch("app.core.session.turn_runner.ground_room_reply",
                              previous_grounding) if effects
                        else patch("app.core.session.turn_runner.ground_room_reply",
                                   return_value=False))
        with (baseline, patch.object(client, "chat_with_tools",
                                     wraps=client.chat_with_tools if choice == "free" else decide
                                     ) as decisions,
              patch.object(client, "chat_stream", wraps=client.chat_stream) as stream):
            reply = runner.run("fiction", (EFFECTS if effects else QUESTIONS)[case])
        assert not reply.aborted and reply.assistant_message_id and stream.call_count == 1
        assert reply.usage.done_reason == "stop", reply.usage.done_reason
        watered = bool(world.get_item(mint.id).state.get("last_watered_at"))
        moved = world.get_state().location_id == shelf.id
        if choice != "free":
            assert moved == (choice == "completed"), results
            assert watered == (choice == "completed" and watering), results
            assert len(results) == int(choice != "decline") + int(case == "observed"), results
            if effects:
                assert all(ok for _, ok in results), results
        if case == "chat":
            assert not results and not decisions.call_count
        before = [row.content for row in memories.list_recent()]
        finish = None
        if extract:
            worker = MemoryExtractor(
                db, memories, embedder, client, model=MODEL, think=False,
                min_window_messages=2, context_window=lambda: 8192,
                user_display_name_provider=lambda: "Robin", user_id_provider=lambda: "fiction")
            start = len(client.responses)
            worker.extract_for_session("fiction")
            assert len(client.responses) > start
            finish = client.responses[-1][1]
            watermark = db.kv_get("memory.extractor.watermark:fiction")
            assert watermark == str(reply.assistant_message_id)
        print(json.dumps(dict(case=case, choice=choice, guided=guided, results=results,
                              decisions=decisions.call_count, watered=watered, moved=moved,
                              reply=reply.text, inline=before, extractor=finish,
                              rows=[row.content for row in memories.list_recent()])), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=91)
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--guided-only", action="store_true")
    parser.add_argument("--effects", action="store_true")
    parser.add_argument("--case", choices=QUESTIONS.keys() | EFFECTS.keys(), action="append")
    parser.add_argument("--choice", choices=CHOICES, action="append")
    args = parser.parse_args()
    cases = EFFECTS if args.effects else QUESTIONS
    if args.effects and args.choice or any(case not in cases for case in args.case or ()):
        parser.error("Choose cases from the selected suite. Effects fixes the decision.")
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        embeddings = "qwen3-embedding:0.6b"
        for model in (MODEL, embeddings):
            require_local_model(session, BASE, model)
        client = ReplayModel(session, MODEL, args.seed)
        embedder = LocalEmbeddings(session, embeddings)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                         encoding="utf-8")

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            for case in args.case or cases:
                choices = ("free",) if case == "chat" else args.choice or CHOICES
                if args.effects:
                    choices = ("completed",)
                for choice in choices:
                    for guided in ((True,) if args.guided_only else (False, True)):
                        trial(root, client, embedder, case, choice, guided, args.extract,
                              args.effects)


if __name__ == "__main__":
    main()
