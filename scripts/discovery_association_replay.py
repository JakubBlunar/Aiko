"""An older chat, a separate local viewing and an optional creative connection."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.museum import MuseumDesk
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.idle_shop_replay import prepare
from scripts.overnight_replay import run
from scripts.painting_pick_replay import session, shelf

PAST = "I pictured amber squares glowing like lanterns over a quiet harbour."


def seed_pair(db, case):
    old = timephrase.utcnow() - timedelta(days=14)
    with timephrase.scoped_now(lambda: old):
        key = "other:earlier" if case == "foreign" else "mira:earlier"
        db.add_message(key, "assistant", PAST)
    MuseumDesk(session(db, None))._save(shelf(case))


def trial(root, client, args, embeddings):
    for case in ("free", "draw", "rest", "listing", "foreign", "revised"):
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            seed_pair(db, case)
            worker, snap = composer(db, world, client, args.model, args.seed)
            context = worker._activity_context(snap)
            aim = {"draw": "try a drawing if something interests me",
                   "rest": "rest away from screens and stretch"}.get(case, "")
            with patch.object(client, "chat_json", wraps=client.chat_json) as calls:
                plan = worker._compose_plan_llm("Mira", snap.locations, snap.items,
                                                context=context, intention=aim)
            text = calls.call_args.args[0][-1]["content"]
            assert (PAST in text) == (case in {"free", "draw", "rest"})
            offered = [s["ref"] for s in context.sources if s["type"] == "association"]
            draft = json.loads(client.responses[-1][0])
            selected = draft.get("inspired_by") or []
            receipt = worker._apply_world_mutation(plan) if plan else None
            print(json.dumps(dict(case=case, seed=args.seed, offered=bool(offered),
                                  selected=any(ref in selected for ref in offered),
                                  choice=draft.get("activity"), key=plan.key if plan else None,
                                  title=(draft.get("drawing") or {}).get("title"),
                                  effect=bool(receipt))), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
