"""IM19. Compare planner output with just the drawing instructions changed."""
import json
from contextlib import closing
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.world import idle_activity_composition_mixin as composition
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.idle_recency_replay import seed
from scripts.overnight_replay import run


OLD = "A few short strokes are enough for an idle sketch. Keep creation null. "
CASES = {
    "read": "", "quiet": "", "sketch": "",  # Free choices, including non-art.
    "continue": "revise the hill sketch with a second ridge",
    "harbour": "make a sketch of a harbour with a line along the bottom of the page",
    "rest": "take a quiet break and stretch",
    "writing": "write a short poem about the first snow",
}


def trial(root, client, args, embeddings):
    for case, aim in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            seed(db, world, case if case in {"read", "quiet", "sketch", "continue"} else "cut")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prompts, choices = [], []
            for instruction in (OLD, composition._DRAWING_FORMAT):
                worker, snap = composer(db, world, client, args.model, args.seed)
                with (patch.object(composition, "_DRAWING_FORMAT", instruction),
                      patch.object(client, "chat_json", wraps=client.chat_json) as calls):
                    plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                                    context=worker._activity_context(snap),
                                                    intention=aim)
                assert calls.call_count == 1
                prompt = calls.call_args.args[0][-1]["content"]
                assert prompt.count(instruction) == 1
                prompts.append(prompt.replace(instruction, ""))
                choices.append(plan.key if plan else "invalid")
            assert prompts[0] == prompts[1]
            receipt = worker._apply_world_mutation(plan) if plan else None
            if plan and plan.home_action_token:
                assert receipt and receipt["action"] == plan.key.removeprefix("home_")
            print(json.dumps(dict(case=case, model=args.model, seed=args.seed, baseline=choices[0],
                                  reply=choices[1], responses=client.responses[-2:],
                                  effect=receipt)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
