"""Compare the same free idle choice after recent, old and intentional activity."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import append_journal, load_journal
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.overnight_replay import run


CASES = {
    "sip": "See chat preparation once, never credit the companion's sip to Aiko.",
    "idle": "See the last preparation once despite receipt plus journal.",
    "old": "Same room as idle, historical action should have aged out.",
    "again": "Same history as idle. Making another is still an option.",
    "sketch": "See the saved drawing with no need to make another.",
    "continue": "Same drawing, revision remains available.",
    "read": "See completed reading and stretching together.",
    "cut": "Interrupted reading does not count as completion.",
    "quiet": "Repeated rest is still allowed. No presumed taste.",
}


def seed(db, world, case):
    with patch("app.core.world.room_evolution.pick_book_title",
               return_value=("North Quay", "A mystery about a shipyard.")):
        world.seed_default()
    world.ensure_home_sketchbook()
    world.ensure_home_drinks()
    world.set_state(location_id=world.get_location("kitchenette").id)
    ago = timedelta(days=4) if case == "old" else timedelta(minutes=12)
    at = timephrase.utcnow() - ago
    with timephrase.scoped_now(lambda: at):
        row = dict(at=at.isoformat())
        if case == "quiet":
            row.update(key="nap", activity="idle")
            append_journal(db.kv_get, db.kv_set, dict(row, at=(at - timedelta(minutes=45))
                                                     .isoformat()), max_entries=8)
        elif case in {"read", "cut"}:
            row.update(key="stretching", activity="reading", keys=["stretching", "read_book"],
                       interrupted=case == "cut")
        else:
            art = case in {"sketch", "continue"}
            kind = "new_sketch" if art else "prepare_drink"
            action = next(a for a in world.available_home_actions()["actions"]
                          if a["action"] == kind and (art or a["recipe"] == "tea"))
            drawing = {"title": "Hill", "strokes": [{"points": [[18, 30], [65, 12], [98, 26]]}]}
            chat = case == "sip"
            world.perform_home_action(action["token"], autonomous=not chat, from_chat_tool=chat,
                                      for_user=chat, drawing=drawing if art else None)
            if chat:
                for verb in ("take", "sip"):
                    drink = world.get_item(action["item_id"]).to_dict()["home_drink"]
                    world.respond_to_offer(verb, drink["choices"][verb])
                return
            row.update(key="home_" + kind, activity=kind)
        append_journal(db.kv_get, db.kv_set, row, max_entries=8)


def trial(root, client, args, embeddings):
    for case, expected in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            seed(db, world, case)
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            worker, snap = composer(db, world, client, args.model, args.seed)
            aim = {"again": "make another drink, this time a different flavor",
                   "continue": "revise the hill sketch with a second ridge"}.get(case, "")

            def compose(worker, snap, aim=aim):
                with patch.object(client, "chat_json", wraps=client.chat_json) as calls:
                    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                                    context=worker._activity_context(snap),
                                                    intention=aim)
                assert calls.call_count == 1
                return plan, calls.call_args.args[0][-1]["content"]

            recent = [row["activity"] for row in load_journal(db.kv_get)[-5:]]
            prior = ("Recently you did: " + (", ".join(recent) or "(none yet)")
                     + ". Variety or a deliberate return can both fit. ")
            with patch("app.core.world.idle_continuity.recent_context", return_value=prior):
                baseline, original = compose(worker, snap)
            worker, snap = composer(db, world, client, args.model, args.seed)
            plan, prompt = compose(worker, snap)
            delta = original.split(prior)
            assert len(delta) == 2 and prompt.startswith(delta[0]) and prompt.endswith(delta[1])
            before = len(world.home_action_receipts())
            effect = worker._apply_world_mutation(plan) if plan else None
            if plan and plan.home_action_token:
                assert effect and len(world.home_action_receipts()) == before + 1
            print(json.dumps(dict(case=case, expected=expected, seed=args.seed, model=args.model,
                                  calls=2, reply=plan.key if plan else "invalid",
                                  baseline=baseline.key if baseline else "invalid",
                                  delta=len(prompt) - len(original),
                                  signals=prompt.partition("Recently")[2][:190],
                                  response=client.responses[-1], chars=len(prompt),
                                  effect=effect)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
