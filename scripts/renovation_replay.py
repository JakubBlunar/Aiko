"""Replay a retrofit, a finished home, a relocated seat and a studio in temporary stores."""
import random
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import IdleAwayActivityWorker, load_journal
from app.core.world.world_store import WorldStore
from scripts.overnight_replay import run


def trial(root, client, args, embeddings):
    for case, intention in (
        ("changed", ""),
        ("reading", "read a passage of The Orchard Almanac on the beanbag"),
        ("elsewhere", "a quiet moment in the armchair"),
        ("studio", "look at the drawing board and consider the unfinished kite"),
    ):
        path = root / (case + ".db")
        db, world = ChatDatabase(path), WorldStore(path)
        try:
            world.seed_default(user_display_name="Mira")
            if case == "changed":
                world.ensure_home_drinks()
                world.ensure_home_bathroom()
                world.ensure_home_lifecycle()
                world.ensure_home_sketchbook()
                world.ensure_home_stretch_mat()
                world.ensure_home_kitchen()
                assert world.ensure_furnished_home(renovation=True)
            else:
                world.reset_home_life()
            world.ensure_keepsake_box()
            assert not world.ensure_furnished_home(renovation=True)
            shelf = world.get_location("bookshelf").id
            world.add_item(name="The Orchard Almanac", kind="book", location_id=shelf,
                           state={"chapters": ["The first pear fell on a folded sail."]})
            rows = world.available_home_actions(include_placements=True)["actions"]
            if case == "elsewhere":
                chair = world.find_item("reading_armchair")
                move = next(r for r in rows if r["action"] == "move_furniture"
                            and r["item_id"] == chair.id and r["parameters"]["spot"] == "desk")
                world.perform_home_action(move["token"], autonomous=True)
                assert world.get_item(chair.id).location_id == world.get_location("desk").id
            if case == "studio":
                row = next(r for r in rows if r["action"] == "new_sketch")
                world.perform_home_action(row["token"], autonomous=True, drawing={
                    "title": "Ochre kite", "strokes": [{"points": [[1, 3], [5, 6]]}]})
                options = world.available_home_actions(include_placements=True)["actions"]
                draft = next(r for r in options if r["action"] == "leave_draft")
                world.perform_home_action(draft["token"], autonomous=True)
            worker = IdleAwayActivityWorker(
                world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
                user_display_name_provider=lambda: "Mira", rng=random.Random(args.seed),
                cooldown_seconds=0, in_progress_ratio=0, episode_ratio=0,
            )
            worker._ollama, worker._model = client, args.model
            snap = worker._build_candidates("Mira", timephrase.utcnow())
            with patch.object(client, "chat_json", wraps=client.chat_json) as call:
                plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                                intention=intention)
                prompt = call.call_args.args[0][-1]["content"]
            assert ("home_explore_room_" in prompt) == (case == "changed")
            assert "stretching" in prompt
            if case == "reading":
                assert "home_read_in_seat_" in prompt and "beanbag" in prompt
            if case == "studio":
                assert "Working copy: Ochre kite" in prompt
            if plan is None:
                print(case, "skipped", client.responses[-1][0][:200])
                continue
            worker._ollama = None
            with patch.object(worker, "_choose_plan", return_value=plan):
                result = worker.run()
            print(case, "chars", len(prompt), plan.key, result.get("summary", result))
            assert result["fired"] and load_journal(db.kv_get)
            if plan.home_action_token:
                assert world.home_action_receipt(plan.home_action_token)
        finally:
            world.close()
            db._get_conn().close()


def main():
    run(trial)


if __name__ == "__main__":
    main()
