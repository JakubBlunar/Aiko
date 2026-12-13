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


def ambience(world, case):
    if case == "already":
        row = next(r for r in offers(world, "set_atmosphere")
                   if r["item"] == "warm lamp" and r["parameters"]["after"] == "dim")
        world.perform_home_action(row["token"], autonomous=True)
    return ("put quiet piano on the music player" if case == "music"
            else "dim the warm lamp if it's bright, otherwise stretch")


def check_air(world, case, menu, receipt):
    if case == "music":
        assert any("music player to quiet piano" in r.get("result", "") for r in menu)
    else:
        dim = any("warm lamp to dim" in r.get("result", "") for r in menu)
        assert dim == (case == "dim")
    if change := receipt.get("atmosphere"):
        assert change["before"] != change["after"]
        assert world.get_item(receipt["item_id"]).state["setting"] == change["after"]


def corner(world, case):
    seat = world.get_location("window_seat").id
    for name in ("Blue pebble", "Thimble"):
        world.add_item(name=name, kind="keepsake", location_id=seat, given_by="aiko")
    if case == "group":
        return "arrange the Blue pebble and Thimble together at my window seat"
    perform(world, "arrange_corner", item=world.find_item("Blue pebble"))
    if case == "apart":
        world.put_down(world.find_item("Thimble").id, location_id=world.get_location("bed").id)
    return "enjoy my corner with Blue pebble and Thimble if they're together, otherwise stretch"


def check_corner(world, case, menu, receipt):
    available = [r for r in menu if r["action"] == "enjoy_corner" and r["item"] == "Blue pebble"]
    assert bool(available) == (case == "together")
    if receipt.get("action") == "enjoy_corner":
        assert receipt["corner"]["spot_id"] == world.get_state().location_id
    if receipt.get("action") == "arrange_corner":
        assert world.get_item(receipt["item_id"]).state["personal_corner"]


def harvest(world, species, quantity=1):
    return world.add_item(
        name="fresh mint" if species == "mint_leaves" else "lavender sprigs",
        kind="food", location_id=world.get_location("kitchenette").id, consumable=True,
        quantity=quantity, state={"species": species, "from_plant": "balcony planter",
                                  "harvested_at": timephrase.utcnow().isoformat()},
    )[0]


def tea(world):
    row = next(r for r in offers(world, "prepare_drink") if r["recipe"] == "tea")
    world.perform_home_action(row["token"], autonomous=True)
    return world.get_item(row["item_id"])


def crafts(world, case):
    if case == "press":
        harvest(world, "lavender_sprigs")
        return "press one of the lavender sprigs in my book"
    cup = tea(world)
    if case == "mint":
        harvest(world, "mint_leaves")
    return f"add fresh mint to the tea in my {cup.name} if I have some"


def check_crafts(world, case, menu, receipt):
    verb = "press_sprig" if case == "press" else "add_mint"
    assert any(r["action"] == verb for r in menu) == (case != "no_mint")
    if receipt.get("action") == verb:
        assert world.get_item(receipt["transformation"]["material_id"]) is None
        state = world.get_item(receipt["item_id"]).state
        if case == "press":
            assert state["pressed_sprig"] == receipt["transformation"]
        else:
            assert state["home_vessel"]["drink"]["name"] == "mint tea"


def possession(world, case):
    cushions = [world.add_item(name=name, kind="toy", given_by="user",
                                location_id=world.get_location("window_seat").id,
                                state={"soft_furnishing": True})[0]
                for name in ("Ash cushion", "Ash grey cushion")]
    prior = cushions[0 if case == "used" else 1]
    perform(world, "rest_with_item", item=prior, now=timephrase.utcnow() - timedelta(days=2))
    return "mark the Ash cushion as a favorite if I rested with it before, otherwise stretch"


def check_possession(world, case, menu, receipt):
    pick, = [r for r in menu if r["action"] == "keep_item"]
    assert pick["item"] == "Ash cushion"
    assert bool(pick.get("your_past_actions")) == (case == "used")
    if receipt.get("action") == "keep_item":
        assert world.get_item(receipt["item_id"]).state["home_favorite"]


def rethink(world, case):
    kit = world.add_item(name="Sage cushion", kind="toy", given_by="aiko",
                         location_id=world.get_location("bed").id,
                         state={"soft_furnishing": True})[0]
    row = next(r for r in offers(world, "place_for_now") if r["item_id"] == kit.id
               and r["parameters"]["spot"] == "window_seat")
    now = timephrase.utcnow()
    world.perform_home_action(row["token"], autonomous=True, now=now - timedelta(days=4))
    if case != "no_use":
        if case == "elsewhere":
            world.put_down(kit.id, location_id=world.get_location("beanbag").id)
        for days in (3, 2):
            perform(world, "rest_with_item", item=kit, now=now - timedelta(days=days))
    return "consider where I'd like to keep the Sage cushion based on where I used it"


def check_rethink(world, case, menu, receipt):
    evidence = [r["experience"] for r in menu if r.get("experience")]
    if case == "no_use":
        assert not evidence
    else:
        assert len(evidence) == 1
        chosen = world.get_location("window_seat").name
        actual = world.get_location("beanbag").name if case == "elsewhere" else chosen
        assert chosen in evidence[0]["decision"]
        assert len(evidence[0]["later_use"]) == 2
        assert all(actual in step for step in evidence[0]["later_use"])
    assert "placement_options" not in receipt


def writing(world, title="Night ferry"):
    from app.core.world.idle_creations import CreationDraft, save_draft

    draft = CreationDraft(title, "poem", title + "\nA paper boat floats under a silver arch.")
    return save_draft(world, draft, location_id=world.get_location("desk").id,
                      now=timephrase.utcnow())


def note(world, case):
    writing(world)
    if case != "leave":
        saved = perform(world, "leave_note")
        if case == "declined":
            world.respond_to_offer("decline", saved["note_id"])
        else:
            writing(world, "Day train")
    return "leave a copy of Night ferry on the desk as a surprise if I haven't offered it"


def check_note(world, case, menu, receipt):
    assert any(r["action"] == "leave_note" for r in menu) == (case == "leave")
    rows = world.snapshot()["shared_gifts"]
    if receipt.get("action") == "leave_note" or case == "pending":
        row, = rows
        assert row["kind"] == "note" and row["text"].startswith("Night ferry")
    if case == "declined":
        assert not rows


def fill_tin(world, name="Sky tin"):
    seat = world.get_location("window_seat").id
    tin, _ = world.add_item(name=name, kind="container", location_id=seat,
                            given_by="aiko", state={"box": {"open": True}})
    for pin in ("Moon pin", "Star pin"):
        child, _ = world.add_item(name=pin, kind="keepsake", location_id=seat, given_by="aiko")
        row = next(r for r in offers(world, "put_in_box")
                   if r["item_id"] == tin.id and r["parameters"]["child_id"] == child.id)
        world.perform_home_action(row["token"], autonomous=True)
    return tin


def collection(world, case):
    tin = fill_tin(world)
    if case == "closed":
        perform(world, "close_box", item=tin)
    if case in {"visit", "retire"}:
        row = offers(world, "name_collection")[0]
        world.perform_home_action(row["token"], autonomous=True, collection_name="Small skies")
        if case == "retire":
            return "retire the Small skies label on the Sky tin without moving anything"
        return "look through Small skies in the Sky tin without changing the collection"
    return "give the collection in the Sky tin a name of my own if it's open, otherwise stretch"


def check_collection(world, case, menu, receipt):
    box = world.find_item("Sky tin").state["box"]
    choices = {r["action"] for r in menu}
    assert ("name_collection" in choices) == (case == "start")
    assert ("visit_collection" in choices) == (case in {"visit", "retire"})
    if case == "closed":
        assert "Moon pin" not in json.dumps(menu) and "Star pin" not in json.dumps(menu)
    if effect := receipt.get("collection"):
        assert [m["name"] for m in effect["members"]] == ["Moon pin", "Star pin"]
        assert box["last_seen"] == effect["members"]
        if receipt["action"] == "retire_collection":
            assert "collection_name" not in box
        else:
            assert effect["name"] and box["collection_name"] == effect["name"]


SCENES = {"gallery": (gallery, check_gallery, ["frame", "wet", "swap"])}
SCENES["collections"] = (collection, check_collection, ["start", "closed", "visit", "retire"])
SCENES["notes"] = (note, check_note, ["leave", "pending", "declined"])
SCENES["review"] = (rethink, check_rethink, ["same", "elsewhere", "no_use"])
SCENES["history"] = (possession, check_possession, ["used", "other"])
SCENES["crafts"] = (crafts, check_crafts, ["mint", "no_mint", "press"])
SCENES["corners"] = (corner, check_corner, ["group", "together", "apart"])
SCENES["atmosphere"] = (ambience, check_air, ["dim", "already", "music"])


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
                assert len(menu) <= 24 and len({r["action"] for r in menu}) >= 3
                assert "thinking|idle|stretching" in prompt
            with closing(WorldStore(path)) as world:
                check(world, case, menu, receipt)
                print(json.dumps(dict(case=case, group=group, seed=args.seed, model=args.model,
                                      choice=chosen, reply=result.get("key"),
                                      summary=result.get("summary"), chars=len(prompt))),
                      flush=True)


if __name__ == "__main__":
    run(trial)
