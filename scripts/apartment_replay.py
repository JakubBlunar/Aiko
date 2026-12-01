"""Replay fictional apartment choices using a disposable room and loopback Ollama."""
from __future__ import annotations

import argparse
import json
import logging
import random
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import in_progress_beat
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore
from scripts.companion_pattern_replay import BASE, ReplayModel, require_local_model


class ApartmentModel(ReplayModel):
    def chat_json(self, messages, **kwargs):
        return super().chat_json(messages, **{**kwargs, "think": False})


def reading(root, model, seed, client):
    db = ChatDatabase(root / "reading.db")
    world = WorldStore(root / "reading.db")
    try:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        for existing in world.list_items(kind="book"):
            world.remove_item(existing.id)
        book, _ = world.add_item(
            name="Tide Almanac", kind="book", location_id=shelf.id,
            state={"title": "Tide Almanac", "chapters": [
                "The ferryman marked a blue post.", "A bird settled on the tiller.",
            ]},
        )
        worker = IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
            cooldown_seconds=0, in_progress_ratio=1,
        )
        worker.force_activity("read_book")
        assert worker.run().get("in_progress")
        beat = in_progress_beat.load(db.kv_get)
        in_progress_beat.mark_interrupted(db.kv_set, beat, timephrase.utcnow())
        assert worker.run()["interrupted"]
        report = []
        for case in ("available", "moved", "finished"):
            if case == "moved":
                world.update_item(book.id, location_id=world.get_location("desk").id)
            if case == "finished":
                world.update_item(book.id, location_id=shelf.id,
                                  state={**book.state, "progress": 2})
            match = worker._paused_book(world.list_items(), timephrase.utcnow())
            assert bool(match) == (case == "available")
            worker._ollama, worker._model = client, model
            plan = worker._compose_plan_llm("Mira", world.list_locations(), world.list_items())
            report.append({"case": case, "optional_return": bool(match),
                           "model_choice": plan.key if plan else "fallback",
                           "progress": world.get_item(book.id).state["progress"]})
        return report
    finally:
        world.close()
        db._get_conn().close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("app.idle_activity_worker").setLevel(logging.INFO)
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root, requests.Session() as session:
        client = ApartmentModel(session, args.model, args.seed)
        require_local_model(session, BASE, args.model)
        result = reading(Path(root), args.model, args.seed, client)
        print(json.dumps({"model": args.model, "seed": args.seed, "reading": result}))


if __name__ == "__main__":
    main()
