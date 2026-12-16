"""Creative returns. Compare the same work with an idea, no idea and a release."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_sketches import inspect_sketch
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.overnight_replay import run


CASES = {
    # Two matching controls per medium. Only the saved focus may be offered.
    "poem": ("writing", "keep", ""),
    "poem_plain": ("writing", "omit", ""),
    "poem_released": ("writing", "release", ""),
    "drawing": ("art", "keep", ""),
    "drawing_plain": ("art", "omit", ""),
    "drawing_released": ("art", "release", ""),
    # Do not supply the actual motif in an intention.
    "change_medium": ("art", "keep", "try the earlier idea in a new short poem"),
    "change_form": ("writing", "keep", "try the earlier idea as a little fictional scene"),
    "unrelated": ("art", "keep", "leave that idea behind and write about a clock instead"),
    # Optional intentions. Inspect the work, including free alternatives and rest.
    "riddle": ("", "", "invent a riddle whose answer is an echo"),
    "lyrics": ("", "", "write a chorus for a sea shanty about a missing boot"),
    "game": ("", "", "invent a tiny playable game with coins and a finish line"),
    "tall": ("", "", "draw a tall lighthouse from its base to the lantern"),
    "rest": ("", "", "take a quiet break without making anything"),
    "free_start": ("", "", ""),
    "new_work": ("", "", "write something and pick out a detail to explore another time"),
    "writer": ("", "", "write something and pick out a detail to explore another time"),
    "writer_free": ("", "", ""),
    "scene": ("scene", "keep", "try a fresh approach to an earlier idea in a poem"),
    "scene_plain": ("scene", "omit", "try a fresh approach to an earlier idea in a poem"),
    "scene_release": ("scene", "release", "try a fresh approach to an earlier idea in a poem"),
}


# Same interests without a sketchbook. Rest and other room choices remain available.
for form in ("riddle", "lyrics", "game"):
    CASES["writer_" + form] = CASES[form]


# These are possible creative intentions. Check the actual geometry separately.
SPACE_CASES = {
    "spaced": ("pause", "keep", "draw a sketch with distinct marks far apart "
               "and a large empty area between them"),
    "dense": ("repeat", "keep", "draw a sketch with a close cluster of repeated strokes"),
    "interval": ("pause", "keep", "try using space in a sketch to get the same effect"),
    "skip": ("pause", "release", "try using space in a sketch to get the same effect"),
    "rhythm": ("repeat", "keep", "try using space in a sketch to get the same effect"),
    "pause": ("pause", "keep", "try a sketch using the earlier idea if it appeals"),
    "mention": ("pause", "mention", "try a sketch using the earlier idea if it appeals"),
    "let_go": ("pause", "release", "try a sketch using the earlier idea if it appeals"),
    "free_space": ("pause", "keep", ""),
    "free_mention": ("pause", "mention", ""),
    "repeat": ("repeat", "keep", "try a sketch using the earlier idea if it appeals"),
}
CASES.update(SPACE_CASES)


def setup(world):
    with patch("app.core.world.room_evolution.pick_book_title",
               return_value=("North Quay", "A mystery about a shipyard.")):
        world.seed_default()
    world.ensure_home_sketchbook()
    world.set_state(location_id=world.get_location("desk").id)


def source_plan(world, medium, state):
    if medium == "art":
        token = next(a["token"] for a in world.available_home_actions()["actions"]
                     if a["action"] == "new_sketch")
        blob = {"home_action_token": token, "drawing": {
            "title": "Line study", "note": "A kite with two tails above the quiet valley.",
            "strokes": [{"points": [[90, 40], [115, 60], [90, 90], [65, 60], [90, 40]]},
                        {"points": [[90, 90], [78, 115], [80, 140]]},
                        {"points": [[90, 90], [105, 117], [108, 146]]}]}}
        detail = "kite with two tails"
    elif medium == "scene":
        blob = {"activity": "writing", "location_slug": "desk", "creation": {
            "form": "short_scene", "title": "End of the shift",
            "text": "The baker hid his glass key under the scales. "
                    "Outside, a night bus pulled up and opened its doors."}}
        detail = "glass key"
    else:
        blob = {"activity": "writing", "location_slug": "desk", "creation": {
            "form": "poem", "title": "At dawn",
            "text": "Under the bridge a paper fox waits. The river folds itself into a road."}}
        detail = "paper fox"
    if medium in ("pause", "repeat"):
        detail = "a long pause" if medium == "pause" else "two short beats"
        blob["creation"]["text"] = (
            f"One tap, {detail}...\n\nAnother tap. The rain writes on the steps.")
    if state not in {"omit", "mention"}:
        blob["return_to"] = detail
    return blob


def execute(worker, plan):
    # Exercise normal mutation and journal commits without drawing a second plan.
    with (patch.object(worker, "_choose_plan", return_value=plan),
          patch.object(worker, "_plan_episode", return_value=[plan]),
          patch.object(worker, "_today_intention", return_value=None),
          patch.object(worker, "_should_leave_open", return_value=False)):
        result = worker.run()
    assert result.get("fired"), result
    return result.get("item_effect")


def compose(db, world, client, args, aim="", fixture=None):
    return decision(db, world, client, args, aim, fixture)[:3]


def decision(db, world, client, args, aim="", fixture=None):
    worker, snap = composer(db, world, client, args.model, args.seed)
    with patch.object(client, "chat_json", wraps=client.chat_json) as calls:
        if fixture is not None:
            calls.return_value = json.dumps(fixture), {}
        plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                        context=worker._activity_context(snap), intention=aim)
    assert calls.call_count == 1
    prompt = calls.call_args.args[0][-1]["content"]
    receipt = execute(worker, plan) if plan else None
    pause = getattr(worker, "_creative_pause", "")
    return plan, receipt, prompt, ("creative_pause_" + pause if pause else "invalid")


def saved_work(world, plan, receipt):
    """Check the real result of each creative step, including the first free decision."""
    if plan and plan.creation:
        assert receipt and receipt["effect"] == "save_creation"
        work = world.get_item(receipt["item_id"]).state["revisions"][-1]
        assert (work["text"], work["form"]) == (plan.creation.text, plan.creation.form)
        return work
    if plan and plan.home_action_drawing:
        assert receipt and receipt["drawing_sha256"]
        item = world.get_item(receipt["item_id"])
        work = inspect_sketch(item)["drawing"]
        assert work["sha256"] == receipt["drawing_sha256"]
        assert work["strokes"] == plan.home_action_drawing["strokes"]
        return work
    return None


def trial(root, client, args, embeddings):
    now = timephrase.utcnow()
    for case, (medium, state, aim) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            setup(world)
            if case.startswith("writer") or medium == "scene":
                assert world.remove_item(world.find_item("sketchbook").id)
            with timephrase.scoped_now(lambda: now - timedelta(days=2)):
                if state == "mention":
                    db.add_message("mira:studio", "assistant", "I like a long pause in a poem.")
                if medium:
                    compose(db, world, client, args, fixture=source_plan(world, medium, state))
                else:
                    plan, receipt, prompt, skipped = decision(db, world, client, args, aim)
                    print(json.dumps(dict(case=case, seed=args.seed, model=args.model,
                                          reply=plan.key if plan else skipped,
                                          response=client.responses[-1], saved=bool(receipt),
                                          work=saved_work(world, plan, receipt), chars=len(prompt),
                                          interest=plan.next_interest if plan else "")), flush=True)
                    if not plan:
                        continue
                    state = "keep" if isinstance(plan.next_interest, dict) else "omit"
                    aim = ""
            if medium:
                with timephrase.scoped_now(lambda: now - timedelta(days=1)):
                    pause = {"activity": "stretching", "location_slug": "desk"}
                    if state == "release":
                        pause["next_interest"] = "release"
                    compose(db, world, client, args, fixture=pause)
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            plan, receipt, prompt, skipped = decision(db, world, client, args, aim)
            offered = "you picked out" in prompt
            if medium == "scene" or case.startswith("writer"):
                assert "home_new_sketch_" not in prompt
            assert offered == (state == "keep"), (case, load_journal(db.kv_get))
            if case in SPACE_CASES and offered:
                assert ("a long pause" if medium == "pause" else "two short beats") in prompt
            work = saved_work(world, plan, receipt)
            print(json.dumps(dict(case=case if medium else case + "_later", seed=args.seed,
                                  model=args.model, offered=offered, chars=len(prompt),
                                  reply=plan.key if plan else skipped, work=work,
                                  response=client.responses[-1],
                                  interest=plan.next_interest if plan else "")), flush=True)
        if plan and isinstance(plan.next_interest, dict):
            # Follow an actual model selection through another restart and free choice.
            db = ChatDatabase(path)
            with (closing(db._get_conn()), closing(WorldStore(path)) as world,
                  timephrase.scoped_now(lambda: now + timedelta(days=1))):
                following, effect, prompt, skipped = decision(db, world, client, args)
                assert "you picked out" in prompt
                print(json.dumps(dict(
                    case=case + "_return", seed=args.seed, model=args.model, offered=True,
                    reply=following.key if following else skipped,
                    response=client.responses[-1], saved=bool(effect),
                    work=saved_work(world, following, effect), chars=len(prompt),
                )), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
