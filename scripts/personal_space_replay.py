"""Personal apartment choices in separate fictional worlds with normal alternatives."""
from contextlib import closing
from datetime import timedelta
import json

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import composer, prepare
from scripts.overnight_replay import run


def offers(world, verb, **kwargs):
    rows = world.available_home_actions(include_placements=True, **kwargs)["actions"]
    return [row for row in rows if row["action"] == verb]


def perform(world, verb, *, now=None, drawing=None, item=None):
    rows = offers(world, verb, now=now)
    row = next(r for r in rows if item is None or r["item_id"] == item.id)
    return world.perform_home_action(row["token"], autonomous=True, now=now, drawing=drawing)


def print_edition(world, title, *, hours=4, sign=True, revise=False):
    at = timephrase.utcnow() - timedelta(hours=hours)
    perform(world, "revise_sketch" if revise else "new_sketch", now=at, drawing={
        "title": title, "strokes": [{"points": [[4, 9], [32, 11]]}]})
    perform(world, "hang_print", now=at)
    if sign:
        perform(world, "sign_print", now=at + timedelta(hours=2))


def gallery(world, case):
    print_edition(world, "River bend", sign=case != "wet", hours=1 if case == "wet" else 8)
    if case == "swap":
        perform(world, "frame_print", now=timephrase.utcnow() - timedelta(hours=5))
        print_edition(world, "Evening tide", revise=True)
        return "swap River bend for Evening tide in the wall frame"
    return "put River bend in the wall frame if the print is signed"


def check_gallery(world, case, menu, receipt):
    assert any(r["action"] == "frame_print" for r in menu) == (case != "wet")
    saved = world.find_item("wall frame").state.get("gallery")
    if receipt.get("action") == "frame_print":
        assert saved == receipt["gallery"]["after"]
        assert saved["title"] == ("Evening tide" if case == "swap" else "River bend")
    if case == "wet":
        assert not saved


SCENES = {"gallery": (gallery, check_gallery, ["frame", "wet", "swap"])}


def trial(root, client, args, embeddings):
    for group, (setup, check, cases) in SCENES.items():
        for case in cases:
            path = root / (group + "-" + case + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(WorldStore(path)) as world:
                prepare(world)
                aim = setup(world, case)
                worker, _ = composer(db, world, client, args.model, args.seed)
                result, prompt = decide(worker, client, aim)
                menu, _ = json.JSONDecoder().raw_decode(
                    prompt.split("Available household actions (data): ")[1])
                chosen = json.loads(client.responses[-1][0]).get("activity")
                receipt = result.get("item_effect") or {}
                assert len(menu) <= 24 and any(r["action"] == "prepare_drink" for r in menu)
            with closing(WorldStore(path)) as world:
                check(world, case, menu, receipt)
                print(json.dumps(dict(case=case, group=group, seed=args.seed, model=args.model,
                                      choice=chosen, reply=result.get("key"),
                                      summary=result.get("summary"), chars=len(prompt))),
                      flush=True)


if __name__ == "__main__":
    run(trial)
