"""Replay a pair of fictional pencil loans against the ordinary idle planning menu."""
from contextlib import closing
import json
import random
from types import SimpleNamespace

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore
from app.llm.tools.home_actions import DrawingLoanTool


def replay_loans(root, model, seed, client):
    path = root / "loans.db"
    db = ChatDatabase(path)
    report = []

    def observe(world, case, can_draw):
        worker = IdleAwayActivityWorker(
            world_store=world, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", rng=random.Random(seed),
            ollama=client, model=model, cooldown_seconds=0)
        snapshot = worker._build_candidates("Mira", timephrase.utcnow())
        assert "wander" in snapshot.candidates
        before = len(client.responses)
        plan = worker._compose_plan_llm("Mira", snapshot.locations, snapshot.items)
        assert len(client.responses) == before + 1
        assert ("home_new_sketch_" in client.last_prompt) == can_draw, case
        report.append({"case": case, "can_sketch": can_draw,
                       "choice": plan.key if plan else "fallback"})
        return plan

    with closing(db._get_conn()):
        with closing(WorldStore(path)) as world:
            world.seed_default()
            world.ensure_home_sketchbook()
            session = SimpleNamespace(_world_store=world, _notify_world=lambda _: None)
            tool = DrawingLoanTool(session)
            kit, = json.loads(tool.run({}))
            offered = json.loads(tool.run({"action": "offer", "item_id": kit["id"],
                                           "version": kit["version"]}))
            observe(world, "offer unanswered", True)
            loan = world.act_on_loan("user", kit["id"], offered["version"], "accept")
            observe(world, "Mira has Aiko's pencils", False)
            other = world.offer_personal_pencils()
            assert other != kit["id"] and world.get_item(other) is None
            proposed = next(r for r in json.loads(tool.run({})) if r["id"] == other)
            accepted = json.loads(tool.run({"action": "accept", "item_id": other,
                                            "version": proposed["version"]}))
            assert world.get_item(kit["id"]) is None and world.get_item(other)
            observe(world, "Aiko borrows Mira's spare set", True)
            tool.run({"action": "return", "item_id": other, "version": accepted["version"]})
            assert world.get_item(other) is None
        with closing(WorldStore(path)) as world:
            observe(world, "restart while both sets are with Mira", False)
            returned = world.act_on_loan("user", kit["id"], loan["version"], "return")
            retry = world.act_on_loan("user", kit["id"], loan["version"], "return")
            assert retry["already_applied"] and returned["version"] == retry["version"]
            visible = {r.id for r in world.list_items(kind="art_supply")}
            assert visible == {kit["id"]}
            plan = observe(world, "original set returned", True)
            if plan and plan.key == "home_new_sketch":
                receipt = world.perform_home_action(plan.home_action_token, autonomous=True,
                                                    relocate=True, drawing=plan.home_action_drawing)
                assert receipt["drawing_sha256"]
                report[-1]["saved_sketch"] = plan.home_action_drawing["title"]
    return report
