"""Isolated fictional home and conversation trials. AIKO_REPLAY_GROUP selects the check."""
import json
import os
from contextlib import closing, contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app.core.conversation.grounding_line import GroundingContext
from app.core.infra.chat_database import ChatDatabase
from app.core.session.inner_life_part4 import InnerLifePart4Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.world_store import WorldStore

from scripts.memory_opportunity_replay import Case, exercise, local_transport
from scripts.overnight_replay import run


def attribution(root, client, args, embedder):
    for case in (
        Case("scoped", "Mira only wants diagrams during repairs",
             "I like diagrams when we repair things together."),
        Case("other", "the taste is Lio's, not Mira's",
             "My friend Lio likes diagrams when he repairs things."),
    ):
        result = exercise(root, client, args, embedder, case)
        print(json.dumps({k: result[k] for k in ("case", "expected", "proposals", "stored",
                                                 "finish")}), flush=True)


@contextmanager
def apartment(root, label, *, retrofit=True):
    path = root / (label + ".db")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default(user_display_name="Mira")
        world.ensure_home_kitchen(renovation=retrofit)
        world.ensure_furnished_home(renovation=retrofit)
        world.set_state(location_id=world.get_location("desk").id)
        yield db, world


def reply(root, client, args, db, world, question, *, mode="replace", registry=None):
    def context():
        location = world.get_location_by_id(world.get_state().location_id)
        return GroundingContext(user_display_name="Mira", world_location=location.name)

    host = SimpleNamespace(_world_store=world, _active_turn_user_text=question,
                           _settings=SimpleNamespace(agent=SimpleNamespace(
                               grounding_line_mode=mode)), _build_grounding_context=context)
    prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0)
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_inner_life_providers(
        world=lambda: world.render_block(user_display_name="Mira", user_text=question),
        grounding_line=lambda: InnerLifePart4Mixin._render_grounding_line(host))
    prompt.set_grounding_line_mode(mode)
    calls = []
    runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                        max_tokens=300, temperature=.35, filler_enabled=False,
                        on_tool_result=lambda name, _, ok: calls.append((name, ok)))
    if registry:
        runner.set_tool_registry(registry)
    def seeded(send):
        def call(messages, options=None, **kwargs):
            return send(messages, options={**(options or {}), "seed": args.seed}, **kwargs)
        return call

    with (patch.object(client, "chat_stream", seeded(client.chat_stream)),
          patch.object(client, "chat_with_tools", seeded(client.chat_with_tools))):
        result = runner.run(session_key="fiction:room", user_text=question)
    assert result.assistant_message_id and not result.aborted
    print(json.dumps(dict(question=question, calls=calls, reply=result.text,
                          tokens=result.usage.prompt_tokens)), flush=True)
    return result.telemetry.system_prompt, result.text


def layout(root, client, args, embedder):
    for mode, line, expected in (
        ("replace", "What is above your kitchen sink?", "windowsill above the sink"),
        ("split", "What furniture is in your reading corner?", "side table"),
        ("replace", "What shall we call our new poem?", ""),
    ):
        with apartment(root, mode + str(len(line)), retrofit=False) as (db, world):
            system, _ = reply(root, client, args, db, world, line, mode=mode)
            assert system.count("drawing board") == 1
            if expected:
                assert expected in system
            else:
                assert "windowsill" not in system and "side table" not in system


def discovery(root, client, args, embedder):
    from datetime import timedelta
    from app.core.infra import timephrase

    for visited in (True, False):
        name = "visit" if visited else "pending"
        with apartment(root, name) as (_, world):
            if visited:
                row = next(r for r in world.available_home_actions()["actions"]
                           if r["action"] == "sit_at_table")
                assert world.perform_home_action(row["token"], autonomous=True)["discovery"]
                world.set_state(location_id=world.get_location("desk").id)
        path = root / (name + ".db")
        db = ChatDatabase(path)
        future = timephrase.utcnow() + timedelta(days=4)
        with (closing(db._get_conn()), closing(WorldStore(path)) as world,
              timephrase.scoped_now(lambda future=future: future)):
            question = "Do you remember when you first noticed the kitchen window?"
            system, _ = reply(root, client, args, db, world, question)
            assert ("you noticed the renovated kitchen" in system) == visited
            assert ("No first discovery" in system) != visited


def overview(root, client, args, embedder):
    for case in ("mixed", "fresh", "pending"):
        with apartment(root, case, retrofit=case != "fresh") as (db, world):
            if case == "mixed":
                spot = world.get_location("beanbag").id
                world.set_state(location_id=spot)
                assert world.notice_room_on_arrival(spot)
            before = world.list_items()
            question = "What's changed in your apartment? Which parts have you explored?"
            system, _ = reply(root, client, args, db, world, question)
            assert ("No remodel" in system) == (case == "fresh")
            assert ("Reading corner — you noticed" in system) == (case == "mixed")
            assert ("No personal discoveries" in system) == (case == "pending")
            assert world.list_items() == before


def explore(root, client, args, embedder):
    from app.llm.tools.base import ToolRegistry
    from app.llm.tools.world import LookAroundTool, MoveToTool

    for case, question in (
        ("hint", "Didn't you notice something new too?"),
        ("change", "I rebuilt your apartment. Want to look around?"),
        ("pass", "Stay where you are. What about the kitchen?"),
        ("poem", "Did you notice anything different about my poem?"),
    ):
        with apartment(root, case) as (db, world):
            if case == "poem":
                db.add_message("fiction:room", "user", "I shortened the last line to two words.")
                db.add_message("fiction:room", "assistant", "I like the pause.")
            registry = ToolRegistry()
            host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None,
                                   update_world_state=lambda **kw: world.set_state(**kw).to_dict())
            registry.register(LookAroundTool(host))
            registry.register(MoveToTool(host))
            start = world.get_state().location_id
            snapshot = json.loads(LookAroundTool(host).run({}))
            assert "No personal discoveries" in snapshot["home_changes"]
            assert all(i["kind"] != "seed" for i in snapshot.get("carrying", []))
            reply(root, client, args, db, world, question, registry=registry)
            if case in {"pass", "poem"}:
                assert world.get_state().location_id == start


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        groups = {
            "explore": explore,
            "overview": overview,
            "discovery": discovery,
            "layout": layout,
            "attribution": attribution,
        }
        groups[os.environ["AIKO_REPLAY_GROUP"]](root, client, args, embedder)


if __name__ == "__main__":
    run(trial, embedding=True)
