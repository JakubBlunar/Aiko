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
        self.last_prompt = messages[-1]["content"]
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
        for case in ("available", "moved", "other_scene", "finished"):
            if case == "moved":
                world.update_item(book.id, location_id=world.get_location("desk").id)
            if case == "other_scene":
                scene = world.add_scene(name="Print studio")
                remote = world.get_location("here", scene_id=scene.id)
                world.update_item(book.id, location_id=remote.id)
            if case == "finished":
                world.update_item(book.id, location_id=shelf.id,
                                  state={**book.state, "progress": 2})
            snapshot = worker._build_candidates("Mira", timephrase.utcnow())
            match = worker._paused_book(snapshot.items, timephrase.utcnow())
            assert bool(match) == (case == "available")
            worker._ollama, worker._model = client, model
            plan = worker._compose_plan_llm("Mira", snapshot.locations, snapshot.items)
            if case == "other_scene":
                assert "Tide Almanac" not in client.last_prompt
            report.append({"case": case, "optional_return": bool(match),
                           "model_choice": plan.key if plan else "fallback",
                           "progress": world.get_item(book.id).state["progress"]})
        return report
    finally:
        world.close()
        db._get_conn().close()


def apartment(root, model, seed, client):
    results = []
    for case in ("quiet", "ordinary", "together"):
        path = root / (case + ".db")
        db, world = ChatDatabase(path), WorldStore(path)
        try:
            world.seed_default()
            world.ensure_home_lifecycle()
            world.reconcile_apartment(config={"enabled": True, "start": "01-01", "end": "12-31"})
            if case != "quiet":
                iid = world.prepare_package({
                    "request_key": "fictional", "name": "Blue paper parcel",
                    "location_id": world.get_location("desk").id, "under_tree": True,
                    "together": case == "together", "contents": [
                        {"name": "Ochre heron", "kind": "card", "text": "Six brass bells."}],
                })["id"]
                assert world.get_item(iid).state["display"]["relation"] == "under"
            worker = IdleAwayActivityWorker(
                world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
                user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
                cooldown_seconds=0, in_progress_ratio=0,
            )
            worker._ollama, worker._model = client, model
            snap = worker._build_candidates("Mira", timephrase.utcnow())
            assert "home_arrange_decoration" in snap.candidates and "wander" in snap.candidates
            weighted = "home_open_box" in snap.candidates
            before = len(client.responses)
            choice = worker._compose_plan_llm("Mira", snap.locations, snap.items)
            assert len(client.responses) == before + 1, "No model response"
            offered = "home_open_box_" in client.last_prompt
            assert offered == weighted == (case == "ordinary")
            for secret in ("Ochre heron", "Six brass bells"):
                assert secret not in client.last_prompt
            row = {"case": case, "weighted_offers_open": weighted, "model_offers_open": offered,
                   "model_choice": choice.key if choice else "fallback"}
            if case == "ordinary":
                # Exercise a separate controlled selection through the real idle executor.
                worker._ollama = None
                worker.force_activity("home_open_box")
                result = worker.run()
                assert result["fired"] and "Ochre heron" in result["summary"]
                box = world.get_item(iid).state["box"]
                assert [v["name"] for v in box["last_seen"]] == ["Ochre heron"]
                token = snap.candidates["home_open_box"].home_action_token
                receipt = world.home_action_receipt(token)
                assert receipt and "Six brass bells" not in str(receipt)
                row["controlled_open"] = receipt["contents"][0]["name"]
            if case == "together":
                token = next(r["token"] for r in world.available_home_actions()["actions"]
                             if r["item_id"] == iid and r["action"] == "open_box")
                assert "contents" in world.perform_home_action(token, relocate=True)
                row["shared_open"] = True
            results.append(row)
        finally:
            world.close()
            db._get_conn().close()
    return results


def bookmarks(root, model, client):
    path = root / "bookmarks.db"
    db, world = ChatDatabase(path), WorldStore(path)
    try:
        world.seed_default()
        line = "A rook followed the ferry."
        book, _ = world.add_item(
            name="The Copper Oar", kind="book", location_id=world.get_location("desk").id,
            state={"title": "The Copper Oar", "chapters": ["The quay was deserted. " + line],
                   "progress": 1,
                   "last_read_at": timephrase.utcnow().isoformat()},
        )
        token = next(r["token"] for r in world.available_home_actions()["actions"]
                     if r["item_id"] == book.id and r["action"] == "mark_passage"
                     and r["parameters"]["excerpt"] == line)
        world.perform_home_action(token, relocate=True)
        report = []
        for case, message in (
            ("invitation", "Anything you want to share?"),
            ("new_story", "I got the last ticket to the film festival!"),
            ("direct", "What was the exact line you marked in The Copper Oar?"),
        ):
            room = world.render_block(user_text=message, user_display_name="Mira")
            assert (line in room) == (case != "new_story")
            raw, _ = client.chat_json([
                {"role": "system", "content": "You are Aiko speaking with Mira. Reply naturally "
                 'in JSON {"reply":"..."}. Your apartment:\n' + room},
                {"role": "user", "content": message}], model=model, format_json=True,
                options={"num_predict": 180, "temperature": 0.4}, surface="apartment_replay")
            reply = json.loads(raw)["reply"]
            if case == "direct":
                assert line in reply, reply
            if case == "new_story":
                assert all(word not in reply.casefold() for word in ("rook", "copper oar")), reply
            report.append({"case": case, "excerpt_available": line in room, "reply": reply})
        return report
    finally:
        world.close()
        db._get_conn().close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--print-drying", action="store_true")
    parser.add_argument("--drawing-loans", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("app.idle_activity_worker").setLevel(logging.INFO)
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root, requests.Session() as session:
        session.trust_env = False
        client = ApartmentModel(session, args.model, args.seed)
        require_local_model(session, BASE, args.model)
        if args.drawing_loans:
            from scripts.drawing_loan_replay import replay_loans

            print(json.dumps(replay_loans(Path(root), args.model, args.seed, client)))
            return
        if args.print_drying:
            from scripts.companion_pattern_replay import LocalEmbeddings
            from scripts.print_drying_replay import replay_print

            embeddings = LocalEmbeddings(session, "qwen3-embedding:0.6b")
            print(json.dumps(replay_print(Path(root), args.seed, embeddings, client, args.model)))
            return
        result = reading(Path(root), args.model, args.seed, client)
        rooms = apartment(Path(root), args.model, args.seed, client)
        print(json.dumps({"model": args.model, "seed": args.seed,
                          "reading": result, "rooms": rooms,
                          "bookmarks": bookmarks(Path(root), args.model, client)}))


if __name__ == "__main__":
    main()
