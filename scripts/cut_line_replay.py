"""Replay an optional cut line through the idle writing planner in a fictional room."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import json
import random
from tempfile import TemporaryDirectory

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_creations, writing_practice
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


LINE = "Every hinge held its breath."
KEPT = "The porter carried the last crate across the floor."
REPLACEMENT = "A loose wheel squeaked all the way to the door."
MOMENT = datetime(2026, 7, 10, 15, tzinfo=timezone.utc)
POEM = "write a new short poem about the hush in a theatre just before the curtain rises"
OTHER = "write a new playful word puzzle about the spelling of the word banana"


def seed(store, history):
    first = KEPT if history == "suggested" else f"{KEPT} {LINE}"
    receipt = idle_creations.save_draft(store, idle_creations.CreationDraft(
        "The Porter", "short_scene", first), now=MOMENT - timedelta(days=2), location_id=None)
    item = store.get_item(receipt["item_id"])
    if history == "suggested":
        store.update_item(item.id, state={**item.state, "user_suggestion": LINE})
        return item
    second = first if history == "retained" else KEPT
    revision = idle_creations.parse_draft(
        {"item_id": item.id, "base_revision": 1, "title": item.name,
         "form": "short_scene", "text": f"{second} {REPLACEMENT}"}, [item])
    idle_creations.save_draft(store, revision, now=MOMENT - timedelta(days=1), location_id=None)
    if history == "restored":
        item = store.get_item(item.id)
        restored = idle_creations.parse_draft(
            {"item_id": item.id, "base_revision": 2, "title": item.name,
             "form": "short_scene", "text": f"{second} {REPLACEMENT} {LINE}"}, [item])
        idle_creations.save_draft(store, restored, now=MOMENT - timedelta(hours=5),
                                  location_id=None)
    return store.get_item(item.id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--deliberate", action="store_true",
                        help="Try the same exercise with an explicit intention to reuse a line.")
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, model)
        client = ReplayClient(session, model, args.seed)
        cases = (
            ("cut", POEM), ("suggested", POEM), ("retained", POEM), ("cut", OTHER),
            ("restored", POEM),
        )
        if args.deliberate:
            cases = (("cut", POEM + ", trying a discarded line from an earlier draft "
                      "as the opening and keeping its source if one fits"),)
        for index, (history, intention) in enumerate(cases):
            path = Path(directory) / f"room-{index}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as store:
                store.seed_default()
                source = seed(store, history)
                offered = writing_practice.available_cut_line([source])
                assert bool(offered) == (history == "cut")
                kv = {}
                worker = IdleAwayActivityWorker(world_store=store, kv_get=kv.get,
                    kv_set=kv.__setitem__, user_display_name_provider=lambda: "Mira",
                    rng=random.Random(args.seed), ollama=client, model=model)
                desk = store.get_location("desk")
                with timephrase.scoped_now(lambda: MOMENT):
                    plan = worker._compose_plan_llm("Mira", [desk], [source], intention=intention)
                draft = plan.creation if plan else None
                receipt = (idle_creations.save_draft(store, draft, now=MOMENT, location_id=desk.id)
                           if draft else None)
                saved = (idle_creations.inspect_revision(store.get_item(receipt["item_id"]),
                         get_item=store.get_item) if receipt else {})
                if history != "cut":
                    assert not saved.get("reused_line")
                print(json.dumps({"history": history, "intention": intention,
                                  "offered": bool(offered), "activity": plan.key if plan else None,
                                  "text": saved.get("text"), "credit": saved.get("reused_line")}),
                      flush=True)


if __name__ == "__main__":
    main()
