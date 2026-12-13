"""Fictional idle choices, always with ordinary alternatives and a fresh room."""
from contextlib import closing
from datetime import timedelta
import json

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import composer, prepare
from scripts.overnight_replay import run


def add(world, name, kind, spot, **state):
    return world.add_item(name=name, kind=kind, location_id=world.get_location(spot).id,
                          given_by="aiko", state=state)[0]


def tidy(world, case):
    prop = add(world, "Paper cloud", "decor", "bookshelf")
    desk = world.get_location("desk").id
    world.put_down(prop.id, location_id=desk)
    if case != "fixed":
        pin = add(world, "Clover pin", "keepsake", "bookshelf")
        world.put_down(pin.id, location_id=desk)
    return "return the things that belong elsewhere from my desk" if case != "free" else ""


def place(world, case):
    add(world, "Linen cushion", "toy", "bed", soft_furnishing=True)
    return {
        "try": "try the Linen cushion at the window seat just for a while, keeping its old home",
        "settle": "make the window seat the usual home for the Linen cushion",
        "unrelated": "stretch and take a break",
    }[case]


def boxes(world, case):
    add(world, "Sky tin", "container", "window_seat", box={"open": case != "closed"})
    add(world, "Sea tin", "container", "window_seat", box={"open": True})
    add(world, "Gold pin", "keepsake", "window_seat")
    add(world, "Gold leaf pin", "keepsake", "bookshelf" if case == "bring" else "window_seat")
    return ("bring the Gold leaf pin over to the Sky tin and decide later whether to put it away"
            if case == "bring" else "put the Gold leaf pin inside the Sky tin if it's open")


def storage(world, case):
    kit = add(world, "Pastel set", "art_supply", "desk")
    row = next(r for r in world.available_home_actions()["actions"]
               if r["action"] == "store_item" and r["item_id"] == kit.id)
    world.perform_home_action(row["token"], autonomous=True,
                              now=timephrase.utcnow() - timedelta(hours=1))
    return {"quiet": "", "break": "have a stretch before lunch",
            "reuse": "get my Pastel set back out to draw with"}[case]


SCENES = {"tidy": tidy, "fixed": tidy, "free": tidy,
          "quiet": storage, "break": storage, "reuse": storage,
          "bring": boxes, "pair": boxes, "closed": boxes,
          "try": place, "settle": place, "unrelated": place}


def trial(root, client, args, embeddings):
    for case, setup in SCENES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            aim = setup(world, case)
            worker, _ = composer(db, world, client, args.model, args.seed)
            result, prompt = decide(worker, client, aim)
            menu, _ = json.JSONDecoder().raw_decode(
                prompt.split("Available household actions (data): ")[1])
            chosen = json.loads(client.responses[-1][0])["activity"]
            receipt = result.get("item_effect") or {}
            if case in {"tidy", "fixed", "free"}:
                assert any(a["action"] == "tidy_desk" for a in menu) == (case != "fixed")
                assert world.find_item("Paper cloud").location_id == world.get_location("desk").id
            if setup == storage:
                assert any(a["action"] == "retrieve_item" and a.get("revisits_recent_move")
                           for a in menu)
            if setup == boxes:
                pairs = [(r["object"], r["box"]) for r in menu if "box" in r]
                assert (("Gold leaf pin", "Sky tin") in pairs) == (case != "closed")
        with closing(WorldStore(path)) as world:
            if receipt.get("action") == "put_in_box":
                assert world.get_item(receipt["child_id"]) is None
                box = world.get_item(receipt["item_id"])
                assert any(c["id"] == receipt["child_id"] for c in box.state["box"]["last_seen"])
            for move in receipt.get("moves", []):
                item = world.get_item(move["item_id"])
                assert item.location_id == move["to"]
                if "home_after" in move:
                    assert item.home_location_id == move["home_after"]
            print(json.dumps(dict(case=case, seed=args.seed, model=args.model, choice=chosen,
                                  reply=result.get("key"), summary=result.get("summary"),
                                  moves=receipt.get("moves"), chars=len(prompt))), flush=True)


if __name__ == "__main__":
    run(trial)
