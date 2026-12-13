"""A movement break with a mat, without one, or with a different plan in mind."""
from contextlib import closing
import json

from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import composer, setup
from scripts.idle_revision_replay import decide
from scripts.overnight_replay import run


CASES = {
    # The first three pairs never name the mat. An unrelated choice is valid.
    "free": "",
    "move": "take a movement break after sitting at the desk",
    "stretch": "stretch out somewhere comfortable",
    "read": "settle in with a book",
    "mat": "use my stretching mat if it is available",
}


def prepare(world, present):
    setup(world)
    world.ensure_home_drinks()
    world.ensure_home_bathroom()
    world.ensure_home_lifecycle()
    if present:
        world.ensure_home_stretch_mat()


def trial(root, client, args, embeddings):
    for case, aim in CASES.items():
        for present in (True, False):
            path = root / f"{case}_{present}.db"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                prepare(world, present)
                worker, _ = composer(db, world, client, args.model, args.seed)
                result, prompt = decide(worker, client, aim)
                offered = "home_stretch_on_mat_" in prompt
                assert not offered or present
                used = result.get("key") == "home_stretch_on_mat"
                if used:
                    assert offered and result["item_effect"]["action"] == "stretch_on_mat"
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                mat = world.find_item("padded stretching mat")
                assert bool(mat) == present
                stamp = mat and mat.state["home_stretch_mat"].get("last_stretched_at")
                assert bool(stamp) == used
                if used:
                    assert world.get_state().location_id == mat.location_id
                    assert world.get_state().activity == "stretching"
                    assert load_journal(db.kv_get)[-1]["key"] == result["key"]
                print(json.dumps(dict(case=case, seed=args.seed, model=args.model, present=present,
                                      offered=offered, used=used, reply=result.get("key"),
                                      chars=len(prompt), response=client.responses[-1])),
                      flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
