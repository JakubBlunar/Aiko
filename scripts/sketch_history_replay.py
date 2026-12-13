"""IM4. Ask about a saved drawing after reopening, with and without revision evidence."""
from contextlib import closing, nullcontext
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolRegistry
from app.llm.tools.world import InspectItemTool
from scripts.overnight_replay import run


CASES = {
    "added": "The original stroke stayed and a second one was added.",
    "title": "The title changed from Quay to Harbour. No stroke changed.",
    "moved": "A stroke changed but the count stayed at one.",
    "first": "There is only one saved revision. No comparison is possible.",
}
QUESTION = ("Please check page 1 of your sketchbook. Compared with the previous saved "
            "version, did you change the strokes or just the title?")


def prepare(path, case):
    with closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_sketchbook()
        world.set_state(location_id=world.get_location("desk").id)

        def save(action, drawing):
            rows = world.available_home_actions()["actions"]
            row = next(r for r in rows if r["action"] == action)
            world.perform_home_action(row["token"], drawing=drawing, autonomous=True)

        first = {"points": [[74, 140], [300, 140]]}
        second = {"points": [[110, 110], [110, 145]]}
        save("new_sketch", {"title": "Quay", "strokes": [first]})
        if case != "first":
            strokes = {"added": [first, second], "title": [first], "moved": [second]}[case]
            save("revise_sketch", {"title": "Harbour" if case == "title" else "Quay",
                                   "strokes": strokes})


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}.", encoding="utf-8")

    def post(url, *, json, **kwargs):
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    for case, expected in CASES.items():
        for guided in (False, True):
            path = root / f"{case}-{guided}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                prepare(path, case)
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                book = world.find_item("sketchbook")
                before = book.to_dict()
                tools = ToolRegistry()
                tool = InspectItemTool(SimpleNamespace(_world_store=world))
                tools.register(tool)
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_inner_life_providers(
                    world=lambda: world.render_block(user_display_name="Mira"))
                results = []
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.4, filler_enabled=False,
                                    tool_registry=tools,
                                    on_tool_result=lambda name, _, ok, out=results:
                                    out.append((name, ok)))
                def original(arguments, inspect=tool.run):
                    data = json.loads(inspect(arguments))
                    data["sketch"].pop("revision_change", None)
                    data["sketch"].pop("comparison", None)
                    return json.dumps(data, ensure_ascii=False)

                control = nullcontext() if guided else patch.object(tool, "run", original)
                with control, patch("app.llm.ollama_client.model_post", post):
                    reply = runner.run("fiction", QUESTION)
                assert not reply.aborted and reply.assistant_message_id
                assert before == world.get_item(book.id).to_dict()
                print(json.dumps(dict(
                    case=case, model=args.model, seed=args.seed, expected=expected,
                    guided=guided, results=results, reply=reply.text,
                )), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
