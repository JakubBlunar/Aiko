"""IM19. Free household decisions with an actual offered drink or just talk."""
from contextlib import closing
import json
import random
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_sketches import inspect_sketch
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.idle_life_context import IdleLifeContextProvider
from app.core.world.sketch_inspiration import origin, rim
from app.core.world.world_store import WorldStore
from scripts.overnight_replay import run


def prepare(db, world, case):
    world.seed_default()
    world.ensure_home_sketchbook()
    world.ensure_home_drinks()
    world.set_state(location_id=world.get_location("kitchenette").id)
    if case == "mention":
        db.add_message("mira:1", "user", "I like drinking tea from a round cup.")
        return
    recipe = "coffee" if case == "coffee" else "tea"
    option = next(row for row in world.available_home_actions()["actions"]
                  if row["action"] == "prepare_drink" and row["recipe"] == recipe)
    world.perform_home_action(option["token"], for_user=True)
    if case != "offer":
        for verb in ("take", "sip"):
            cup = world.get_item(option["item_id"]).to_dict()["home_drink"]
            event = world.respond_to_offer(verb, cup["choices"][verb])
        return event


def composer(db, world, client, model, seed):
    context = IdleLifeContextProvider(
        chat_db=db, session_provider=lambda: "mira:1", view_provider=lambda: None,
        memory_provider=lambda: None, settings_provider=lambda: SimpleNamespace(
            idle_life_context_ratio=1.0), rng=random.Random(seed))
    worker = IdleAwayActivityWorker(
        world_store=world, kv_get=db.kv_get, kv_set=db.kv_set, ollama=client,
        model=model, user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
        context_provider=context.build, cooldown_seconds=0)
    snap = worker._build_candidates("Mira", timephrase.utcnow())
    return worker, snap


def trial(root, client, args, embeddings):
    for case in ("mention", "offer", "sip", "coffee", "study", "porthole"):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(db, world, case)
            worker, snap = composer(db, world, client, args.model, args.seed)
            aim = "draw something based on a shape from the table" if case == "study" else ""
            if case == "porthole":
                aim = "start a new sketch with the offered cup rim circle as a ship's porthole"
            with patch.object(client, "chat_json", wraps=client.chat_json) as calls:
                plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                                context=worker._activity_context(snap),
                                                intention=aim)
            prompt = calls.call_args.args[0][-1]["content"]
            receipt = worker._apply_world_mutation(plan) if plan else None
        with closing(WorldStore(path)) as reopened:
            book = reopened.find_item("sketchbook")
            sketch = inspect_sketch(book)
            drawing = sketch.get("drawing", {})
            linked = bool(receipt and receipt.get("sip_source"))
            assert bool(origin(reopened, book, sketch)) == linked
            if linked:
                assert drawing["strokes"][0] == rim()
                assert len(drawing["strokes"]) > 1
            print(json.dumps(dict(case=case, model=args.model, seed=args.seed,
                                  offered="cup_rim" in prompt, menu="home_new_sketch_" in prompt,
                                  calls=calls.call_count, reply=client.responses[-1][0],
                                  finish=client.responses[-1][1], title=drawing.get("title"),
                                  strokes=len(drawing.get("strokes", [])),
                                  effect=receipt, key=plan.key if plan else None)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
