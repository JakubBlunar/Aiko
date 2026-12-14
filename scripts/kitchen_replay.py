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
    finally:
        home.close()
        db._get_conn().close()


def main():
    run(trial)


if __name__ == "__main__":
    main()
