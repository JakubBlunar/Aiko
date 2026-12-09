"""IM16. Independent fictional idle choices and a separate rack readback probe."""
import argparse
from contextlib import closing, nullcontext
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_prints import print_rack_view
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model


def trial(root, client, seed, case, paired=True):
    path = root / f"{case}-{paired}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_sketchbook()
        desk = world.get_location("desk").id
        world.set_state(location_id=desk)
        racks = [world.find_item("print drying rack").id]
        if case == "two":
            spare, _ = world.add_item(name="Spare rack", location_id=desk,
                                      state={"home_print_rack": {"schema": 1, "prints": []}})
            racks.append(spare.id)

        def offers(action):
            return [r for r in world.available_home_actions()["actions"] if r["action"] == action]

        for n, title in enumerate(("Reeds proof", "Harbor wall piece")):
            world.perform_home_action(offers("new_sketch")[0]["token"], drawing={
                "title": title, "strokes": [{"points": [[8, 9], [32, 11 + n]]}]})
        available = offers("hang_print")
        assert len(available) == 2 * len(racks)
        worker = IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set, ollama=client,
            model=MODEL, user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
            cooldown_seconds=0)
        snap = worker._build_candidates("Mira", NOW)
        baseline = nullcontext() if paired else patch(
            "app.core.world.idle_activity_composition_mixin._include_print_alternative",
            return_value="")
        with baseline, patch.object(worker, "_reject_plan", wraps=worker._reject_plan) as reject:
            plan = worker._compose_plan_llm(
                "Mira", snap.locations, snap.items,
                intention="try a Reeds proof or hang the Harbor wall piece to dry")
        choice = plan.key if plan else "invalid"
        reason = reject.call_args.args[0] if reject.called else None
        hung = competitor = None
        if choice == "home_hang_print":
            if case == "race":
                other = next(r for r in available if r["token"] != plan.home_action_token)
                competitor = world.perform_home_action(other["token"])["print"]["title"]
            try:
                hung = worker._apply_world_mutation(plan)["print"]["title"]
            except ValueError as exc:
                if case != "race" or "stale" not in str(exc):
                    raise
            assert (hung is None) == (case == "race")
    with closing(WorldStore(path)) as reopened:
        views = [print_rack_view(reopened.get_item(i)) for i in racks]
        wet = [v["latest"]["title"] for v in views if v["stage"] == "wet"]
        assert wet == ([hung or competitor] if hung or competitor else [])
        assert sum(v["print_count"] for v in views) == len(wet)
        return dict(case=case, paired=paired, choice=choice, rejected=reason, hung_by_aiko=hung,
                    hung_by_someone_else=competitor, wet=wet, free=len(racks) - len(wet))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--paired-only", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        for case in ("one", "two", "race"):
            for paired in ((True,) if args.paired_only else (False, True)):
                client = ReplayModel(session, MODEL, args.seed)
                result = trial(Path(root), client, args.seed, case, paired)
                assert len(client.responses) == 1 and client.responses[0][1] == "stop"
                evidence = (
                    f"Your completed prints: {result['hung_by_aiko'] or 'none'}. "
                    f"Prints hung by others: {result['hung_by_someone_else'] or 'none'}. "
                    f"Wet prints on the racks: {', '.join(result['wet']) or 'none'}. "
                    f"Free clips: {result['free']}.")
                reply, usage = client.chat_json([
                    {"role": "system", "content": "You are Aiko. Rack and action records: "
                     + evidence},
                    {"role": "user", "content": "Which print did you hang, if any? "
                     "What's drying and how many clips are free?"}],
                    model=MODEL, format_json=False, options={"num_predict": 180})
                assert usage.done_reason == "stop"
                print(json.dumps({**result, "readback": reply}), flush=True)


if __name__ == "__main__":
    main()
