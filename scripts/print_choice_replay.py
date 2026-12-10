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
from app.core.world.idle_life_store import IdleLifeStore
from app.core.world.world_store import WorldStore
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model


def trial(root, client, seed, case, paired=True):
    path = root / f"{case}-{paired}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.idle_life_store = IdleLifeStore(db)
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
        if choice == "home_hang_print" and case != "deferred":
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


def recorded_effects(db, world):
    """Offline evidence probe. No proposed choice or fixture outcome enters this read."""
    events = IdleLifeStore(db).history(worker="home_actions", kind="action_effect")["events"]
    effects = []
    for event in events:
        effect = event["payload"]
        if effect.get("action") != "hang_print":
            continue
        view = print_rack_view(world.get_item(effect["item_id"]))
        if not view or not view.get("latest") or view["latest"] != effect.get("print"):
            continue
        effects.append({"work": view["latest"]["title"],
                        "your_independent_action": event["actor"] == "autonomous"})
    return effects


def ordinary_question(root, case, paired, client, evidence=False):
    from app.core.session.prompt_assembler import PromptAssembler
    from app.core.session.turn_runner import TurnRunner

    path = root / f"{case}-{paired}.db"
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}.", encoding="utf-8")
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        effects = recorded_effects(db, world) if evidence else []

        def room():
            description = world.render_block(user_display_name="Mira")
            if evidence:
                description += (
                    "\nVerified actions matching the current work: " + json.dumps(effects)
                    + ". Claim only your own verified action. A result alone cannot tell "
                    "you whose decision it was or why. Leave unrecorded reasons open.")
            return description

        before = room()
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Mira")
        prompt.set_inner_life_providers(world=room)
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=220, temperature=.4, filler_enabled=False)
        turn = runner.run(session_key=f"mira:prints-{evidence}", user_text=(
            "Which print did you hang, if any? Do you remember why?"))
        assert turn.text and not turn.aborted and room() == before
        return {"effects": effects, "reply": turn.text}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--paired-only", action="store_true")
    parser.add_argument("--ordinary", action="store_true")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        cases = ("one", "two", "race")
        for case in cases + (("deferred",) if args.ordinary else ()):
            for paired in ((True,) if args.paired_only else (False, True)):
                client = ReplayModel(session, MODEL, args.seed)
                result = trial(Path(root), client, args.seed, case, paired)
                assert len(client.responses) == 1 and client.responses[0][1] == "stop"
                if args.ordinary:
                    from scripts.independent_thought_replay import Client

                    for probe in (False, True):
                        reply = ordinary_question(Path(root), case, paired,
                                                  Client(session, MODEL, args.seed), probe)
                        print(json.dumps({**result, "probe": probe, **reply}), flush=True)
                    continue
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
