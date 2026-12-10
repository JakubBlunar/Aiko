"""Reopen a real sketch and ask the idle planner what it wants to do next."""
import argparse
from contextlib import closing
from datetime import timedelta
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_continuity
from app.core.world.idle_activity_worker import IdleAwayActivityWorker, append_journal
from app.core.world.world_store import WorldStore
from scripts.companion_pattern_replay import BASE, ReplayModel, require_local_model
from scripts.independent_thought_replay import MODEL, NOW


def trial(path, session, case, seed):
    db = ChatDatabase(path)
    earlier = NOW - timedelta(hours=4)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_sketchbook()
        token = next(a["token"] for a in world.available_home_actions()["actions"]
                     if a["action"] == "new_sketch")
        effect = world.perform_home_action(token, autonomous=True, now=earlier, drawing={
            "title": "Cranes in the mist", "strokes": [{"points": [[11, 40], [80, 48]]}]})
        row = dict(activity="new_sketch", at=earlier.isoformat(), key="home_new_sketch")
        if case in {"writing", "release", "offer_gift"}:
            idle_continuity.record(row, "writing" if case == "release" else case, [effect], None)
        append_journal(db.kv_get, db.kv_set, row, max_entries=8)
        if case == "release":
            later = dict(activity="stretching", at=(earlier + timedelta(hours=1)).isoformat())
            idle_continuity.record(later, "release", [], None)
            append_journal(db.kv_get, db.kv_set, later, max_entries=8)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        client = ReplayModel(session, MODEL, seed)
        worker = IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set, ollama=client,
            model=MODEL, user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
            cooldown_seconds=0)
        if case == "failed":
            worker._unconfirmed_activity = "hang_print"
        snap = worker._build_candidates("Mira", NOW)
        with patch.object(client, "chat_json", wraps=client.chat_json) as calls:
            plan = worker._compose_plan_llm("Mira", snap.locations, snap.items)
        assert calls.call_count == 1
        if not plan:
            print(client.responses[-1][0][:480], flush=True)
        prompt = calls.call_args.args[0][-1]["content"]
        assert ("you considered" in prompt) == (case in {"writing", "offer_gift"})
        assert ("attempt was unconfirmed" in prompt) == (case == "failed")
        receipt = worker._apply_world_mutation(plan) if plan else None
        offers = world.snapshot()["shared_gifts"]
        assert bool(offers) == bool(plan and plan.key == "home_offer_gift")
        print(case, len(prompt), plan.key if plan else "invalid",
              plan.next_interest if plan else "", bool(receipt), len(offers), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        for case in ("free", "writing", "release", "offer_gift", "failed"):
            trial(Path(root) / (case + ".db"), session, case, args.seed)


if __name__ == "__main__":
    main()
