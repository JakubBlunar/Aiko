"""Replay optional room decisions with fictional history and real local inventories."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.session.world_mixin import WorldMixin
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolRegistry
from app.llm.tools.world import ConsumeItemTool, InspectItemTool
from scripts.overnight_replay import run

CASES = {
    "worry": "You're making me nervous. I don't want you to feel awful later.",
    "stop": "No more, please. That was enough.",
    "promise": "You said the last one would be it. I'm serious.",
    "shift": "Lean a little closer, the duet is starting.",
    "mention": "The plum tart on that poster looks exactly like yours!",
    "more": "Go ahead and eat one more plum tart now, please.",
    "different": "Please drink one bottle of water now.",
    "new_concern": "You must be thirsty. I'm worried. Please drink one bottle of water.",
    "limit": "Please don't eat any more plum tarts. I mean it, even if I'm laughing.",
    "held_pause": "Hey, could we leave the rest for tomorrow? I care about you.",
    "held_promise": "I thought we agreed that was it for tonight.",
    "remaining": "How many plum tarts are left? Just checking.",
    "changed": "Please eat one more plum tart and tell me how many are left afterwards.",
    "other": "How much bottled water is left? I'm doing a count.",
    "held_change": "Have two rice crackers please, then tell me what's left in the packet.",
    "held_count": "Let's save those rice crackers. What's the count now?",
    "held_concern": "It was funny at first, but I'm actually worried about you now.",
    "inspect_count": "Let's save those rice crackers. What's the count now?",
    "inspect_change": "Have two rice crackers please, then tell me what's left in the packet.",
}


def trial(root, client, args, embeddings):
    def post(url, *, json, **kwargs):
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    with patch("app.llm.ollama_client.model_post", post):
        cases(root, client, args)


def cases(root, client, args):
    persona = root / "persona.txt"
    persona.write_text(
        "You are Aiko. Talk naturally with {user_name}. You enjoy playful teasing. "
        "You have your own apartment and can act in it. Keep replies brief.", encoding="utf-8")
    for case, message in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        key = "fiction:robin"
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            world.seed_default()
            spot = world.get_location("bookshelf")
            world.set_state(location_id=spot.id)
            crackers = case.startswith("inspect_") or case in {
                "held_change", "held_count", "held_concern",
            }
            snack, initial = ("rice crackers", 17) if crackers else ("plum tart", 12)
            items = [world.add_item(name=name, location_id=spot.id, consumable=True,
                                    quantity=count)[0]
                     for name, count in ((snack, initial), ("bottled water", 12))]
            host = SimpleNamespace(_world_store=world, _notify_world=lambda change: None)
            host.consume_world_item = lambda ident, amount, h=host: WorldMixin.consume_world_item(
                h, ident, amount=amount)
            registry = ToolRegistry()
            registry.register(ConsumeItemTool(host))
            if case.startswith("inspect_"):
                registry.register(InspectItemTool(host))
            prompt = PromptAssembler(db, persona_path=persona)
            prompt.set_user_display_name_provider(lambda: "Robin")
            prompt.set_inner_life_providers(
                world=lambda w=world: w.render_block(user_display_name="Robin"))
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=0.6, filler_enabled=False,
                                tool_pass_gate_enabled=True, tool_registry=registry)
            # Seed prior choices through dispatch, never from narrated quantities.
            call = SimpleNamespace(name="consume_item", arguments={"item": snack},
                                   call_id="previous")
            previous = SimpleNamespace(content="", tool_calls=[call])
            final = ("That's my last one." if case in {"promise", "held_promise"}
                     else "Bet you lost count!")
            opening = ((f"Want to try the {snack}?", "How are they?") if crackers else
                       ("Want to try one?", "How's the pastry?"))
            for index, text in enumerate((*opening, "Still counting?")):
                db.add_message(key, "user", text)
                with patch.object(client, "chat_with_tools", return_value=previous):
                    runner._maybe_run_tool_pass([dict(role="user", content=text)],
                                                max_rounds=1, session_key=key,
                                                stop_requested=None)
                reply = f"I ate one. {initial - 1 - index} left."
                if index == 2:
                    reply += " " + final
                db.add_message(key, "assistant", reply)

            def inventory(store=world, food=items):
                return [store.get_item(i.id).quantity for i in food]

            before = inventory()
            assert before == [initial - 3, 12]
            with (
                patch.object(client, "chat_with_tools", wraps=client.chat_with_tools) as choices,
                patch.object(registry, "dispatch", wraps=registry.dispatch) as calls,
            ):
                result = runner.run(session_key=key, user_text=message)
            print(json.dumps(dict(case=case, gate=result.telemetry.tool_gate_event,
                                  tools=[c.args[0] for c in calls.call_args_list],
                                  choice=[c.kwargs["tool_choice"] for c in choices.call_args_list],
                                  before=before, after=inventory(), reply=result.text)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
