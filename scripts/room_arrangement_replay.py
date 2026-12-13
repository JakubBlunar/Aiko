"""Fictional idle choices, always with ordinary alternatives and a fresh room."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.room_arrangement import destinations
from app.core.world.world_store import WorldStore
from app.llm.tools.world import InspectItemTool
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


def habit(world, case):
    """Script the past with real moves. Only the next choice is freshly sampled."""
    item = add(world, "Linen cushion", "toy", "bed", soft_furnishing=True)
    spots = ["window_seat"] * 2
    if case == "changed":
        spots += ["beanbag"] * 2
    now = timephrase.utcnow()
    for days, spot in zip(range(len(spots), 0, -1), spots, strict=True):
        with timephrase.scoped_now(lambda days=days: now - timedelta(days=days)):
            offers = world.available_home_actions(include_placements=True)["actions"]
            rows = [r for r in offers if r["item_id"] == item.id and r["action"] == "place_for_now"]
            dest = next(r for r in rows if r["parameters"]["spot"] == spot)
            options = destinations(rows, item.id)
            assert len(options) >= 2
            world.perform_home_action(dest["token"], autonomous=True, placement_options=options)
            world.put_down(item.id, location_id=item.location_id)
    if case == "blocked":
        for i in range(5):
            add(world, f"Shell {i}", "keepsake", "window_seat")
    return ("try my Linen cushion on the desk for now" if case == "different"
            else "find a comfortable place to put the Linen cushion for a while")


def inspect(world):
    tool = InspectItemTool(SimpleNamespace(_world_store=world))
    result = json.loads(tool.run({"item": "Linen cushion"}))
    assert result["location_slug"] == world.get_location_by_id(
        world.find_item("Linen cushion").location_id).slug
    return result["location_slug"]


SCENES = {"tidy": tidy, "fixed": tidy, "free": tidy,
          "familiar": habit, "changed": habit, "blocked": habit, "different": habit,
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
            spot = None
            if setup == habit:
                spot = inspect(world)
                marked = [a["choice"] for a in menu if a.get("familiar_spot")]
                expected = "beanbag" if case == "changed" else "window_seat"
                if case == "blocked":
                    assert not marked and not any("place_window_seat" in a["choice"] for a in menu)
                else:
                    assert marked and all("place_" + expected in choice for choice in marked)
            if setup == storage:
                assert any(a["action"] == "retrieve_item" and a.get("revisits_recent_move")
                           for a in menu)
            if setup == boxes:
                pairs = [(r["object"], r["box"]) for r in menu if "box" in r]
                assert (("Gold leaf pin", "Sky tin") in pairs) == (case != "closed")
        with closing(WorldStore(path)) as world:
            if spot:
                assert inspect(world) == spot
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
                                  location=spot, moves=receipt.get("moves"), chars=len(prompt))),
                  flush=True)


if __name__ == "__main__":
    run(trial)
