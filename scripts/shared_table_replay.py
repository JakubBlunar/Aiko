"""Reopen fictional household handoffs and inspect the next ordinary conversation turn."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.world_store import WorldStore
from scripts.companion_pattern_replay import BASE, require_local_model
from scripts.independent_thought_replay import Client, MODEL, NOW


def setup(world, case):
    def select(kind, recipe=""):
        return next(a for a in world.available_home_actions()["actions"]
                    if a["action"] == kind and a["recipe"] == recipe)

    world.seed_default()
    if case.startswith("gift"):
        world.ensure_home_sketchbook()
        world.perform_home_action(select("new_sketch")["token"], autonomous=True,
                                  drawing={"title": "The last pear",
                                           "strokes": [{"points": [[15, 20], [28, 32]]}]})
        gift = world.perform_home_action(select("offer_gift")["token"], autonomous=True)["gift"]
        if case != "gift_offered":
            world.respond_to_offer(case.split("_")[1], gift["id"])
        return "Did I take your drawing?"
    world.ensure_home_drinks()
    prep = select("prepare_drink", "tea")
    world.perform_home_action(prep["token"], relocate=True, for_user=True)
    for verb in {"offered": [], "taken": ["take"], "sip": ["take", "sip"],
                 "finished": ["take", "finish"]}[case]:
        token = world.get_item(prep["item_id"]).to_dict()["home_drink"]["choices"][verb]
        world.respond_to_offer(verb, token)
    return "Did I drink any of the tea? How much is left?"


def main():
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        persona = Path(root) / "persona.txt"
        persona.write_text("You are Aiko chatting with Robin.", encoding="utf-8")
        for case in ("offered", "taken", "sip", "finished", "gift_offered", "gift_keep",
                     "gift_decline"):
            path = Path(root) / (case + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                question = setup(world, case)
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as reopened:
                before = reopened.snapshot()
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Robin")
                prompt.set_inner_life_providers(
                    world=lambda store=reopened: store.render_block(user_display_name="Robin"))
                client = Client(session, MODEL, 71)
                runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                                    temperature=.4, max_tokens=200, filler_enabled=False)
                result = runner.run(session_key="robin:new", user_text=question)
                assert result.text and before == reopened.snapshot()
                print(case, client.calls, result.text, flush=True)


if __name__ == "__main__":
    main()
