"""Replay a renovation in a disposable, already inhabited apartment."""
from dataclasses import asdict
import random
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.world.idle_activity_worker import IdleAwayActivityWorker, load_journal
from app.core.world.idle_activity_plan import ActivityPlan

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from scripts.overnight_replay import run


def trial(root, client, args, embeddings):
    path = root / "flat.db"
    db, home = ChatDatabase(path), WorldStore(path)
    try:
        home.seed_default(user_display_name="Mira")
        home.ensure_home_drinks()
        home.ensure_home_lifecycle()
        prior = {row.id: asdict(row) for row in home.list_items()}
        assert home.ensure_home_kitchen(renovation=True)
        assert not home.ensure_home_kitchen(renovation=True)
        assert all(asdict(home.get_item(key)) == value for key, value in prior.items())
        print("Preserved", len(prior), "possessions. No plants moved.")
        worker = IdleAwayActivityWorker(
            world_store=home, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", rng=random.Random(args.seed),
            cooldown_seconds=0, in_progress_ratio=0,
        )
        worker._ollama, worker._model = client, args.model
        snap = worker._build_candidates("Mira", timephrase.utcnow())
        with patch.object(client, "chat_json", wraps=client.chat_json) as call:
            plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
            assert "home_explore_kitchen_" in call.call_args.args[0][-1]["content"]
            assert plan, client.responses[-1]
            print("No intention:", plan.key, plan.summary)
        assert not home.find_item("kitchen sink").state["home_kitchen"].get("noticed_at")
        explore = next(row for row in home.available_home_actions()["actions"]
                       if row["action"] == "explore_kitchen")
        visit = ActivityPlan(key="home_explore_kitchen", activity="explore_kitchen",
                             summary=explore["summary"], posture="standing",
                             aiko_location_id=explore["location_id"], precomposed=True,
                             home_action_token=explore["token"])
        worker._ollama = None
        with patch.object(worker, "_choose_plan", return_value=visit):
            result = worker.run()
        assert result["fired"] and "renovated" in result["summary"], result
        assert "renovated" in str(load_journal(db.kv_get))
        print("Controlled first visit:", result["summary"])
        assert home.find_item("kitchen sink").state["home_kitchen"]["noticed_at"]
        pebble, _ = home.add_item(name="Moon pebble", kind="keepsake",
                                  location_id=home.get_location("desk").id)
        for verb, spot in (("place_for_now", "table"), ("choose_home", "windowsill")):
            row = next(r for r in home.available_home_actions(include_placements=True)["actions"]
                       if r["item_id"] == pebble.id and r["action"] == verb
                       and r["parameters"]["spot"] == spot)
            print(home.perform_home_action(row["token"], relocate=True)["summary"])
        assert home.get_item(pebble.id).state["usual_surface"]["surface"] == "windowsill"
        basil = home.find_item("basil", kinds=("plant",))
        twin, _ = home.add_item(name=basil.name, kind="plant", location_id=basil.location_id,
                                given_by="Mira", state={**basil.state, "last_watered_at": None})
        move = next(r for r in home.available_home_actions(include_placements=True)["actions"]
                    if r["item_id"] == twin.id and r["action"] == "place_for_now"
                    and r["parameters"]["spot"] == "windowsill")
        print(home.perform_home_action(move["token"], relocate=True)["summary"])
        assert home.get_item(twin.id).state["stage"] == basil.state["stage"]
        assert home.get_item(basil.id) == basil
        print("Original undisturbed, twin still", basil.state["stage"])
        for verb in ("fill_watering_can", "water_pot", "prepare_drink", "wipe_counter"):
            row = next(r for r in home.available_home_actions()["actions"] if r["action"] == verb)
            print(home.perform_home_action(row["token"], relocate=True,
                                           from_chat_tool=True)["summary"])
        assert home.get_item(twin.id).state["days_dry"] == 0
        assert home.get_item(basil.id) == basil
        worker = IdleAwayActivityWorker(
            world_store=home, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", rng=random.Random(args.seed),
            cooldown_seconds=0, in_progress_ratio=0,
        )
        worker._ollama, worker._model = client, args.model
        snap = worker._build_candidates("Mira", timephrase.utcnow())
        with patch.object(client, "chat_json", wraps=client.chat_json) as call:
            plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                            intention="A quiet moment by the window")
            prompt = call.call_args.args[0][-1]["content"]
            assert "windowsill above the sink" in prompt and "home_look_out_window_" in prompt
            assert "stretching" in prompt
            assert "home_explore_kitchen_" not in prompt
            assert plan, client.responses[-1]
            print("Free choice:", plan.key, plan.summary)
        home.update_item(pebble.id, location_id=home.get_location("desk").id)
        tidy = next(row for row in home.available_home_actions()["actions"]
                    if row["action"] == "tidy_desk")
        print(home.perform_home_action(tidy["token"], autonomous=True)["summary"])
        assert home.get_item(pebble.id).state["display"]["surface"] == "windowsill"
    finally:
        home.close()
        db._get_conn().close()


def main():
    run(trial)


if __name__ == "__main__":
    main()
