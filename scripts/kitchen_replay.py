"""Replay a renovation in a disposable, already inhabited apartment."""
from dataclasses import asdict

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
    finally:
        home.close()
        db._get_conn().close()


def main():
    run(trial)


if __name__ == "__main__":
    main()
