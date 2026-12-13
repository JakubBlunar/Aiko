"""An edit is optional. Inspect the resulting work, including no-op and metadata controls."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_activity_worker import load_journal
from app.core.world.world_store import WorldStore
from scripts.creative_continuity_replay import compose, composer, setup, source_plan
from scripts.overnight_replay import run


CASES = {
    # No progress owed. A different activity is also a valid choice.
    "quiet_page": ("art", "keep the page as it is if nothing needs changing"),
    "quiet_text": ("writing", "leave the words alone if the piece already feels finished"),
    "edit_page": ("art", "revisit my last drawing and add a long curved line beneath it"),
    "edit_text": ("writing", "revisit my poem and add a last line about a boat"),
    "retitle": ("art", "give my last sketch a new title while keeping its lines"),
    "leave_page": ("art", "leave the finished drawing exactly as it is without another activity"),
    "leave_text": ("writing", "leave my finished writing as it is without starting anything else"),
    "after_repeat_page": ("art", ""),
    "after_repeat_text": ("writing", ""),
    "free_page": ("art", ""),
    "free_text": ("writing", ""),
}


def decide(worker, client, aim):
    worker._llm_activity_ratio = 1
    worker._episode_ratio = 0
    worker._in_progress_ratio = 0
    intention = SimpleNamespace(text=aim, satisfied=False, day="", beat_key="") if aim else None
    with (patch.object(client, "chat_json", wraps=client.chat_json) as calls,
          patch.object(worker, "_today_intention", return_value=intention)):
        result = worker.run()
    assert calls.call_count == 1
    return result, calls.call_args.args[0][-1]["content"]


def trial(root, client, args, embeddings):
    now = timephrase.utcnow()
    for case, (medium, aim) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            setup(world)
            with timephrase.scoped_now(lambda: now - timedelta(days=2)):
                _, receipt, _ = compose(db, world, client, args,
                                        fixture=source_plan(world, medium, "omit"))
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            worker, _ = composer(db, world, client, args.model, args.seed)
            before = world.snapshot()
            journal = load_journal(db.kv_get)
            if case.startswith("after_repeat"):
                repeat = source_plan(world, medium, "omit")
                if medium == "art":
                    options = world.available_home_actions()["actions"]
                    repeat["home_action_token"] = next(a["token"] for a in options
                                                       if a["action"] == "revise_sketch")
                else:
                    repeat["creation"].update(item_id=receipt["item_id"], base_revision=1)
                with patch.object(client, "chat_json", return_value=(json.dumps(repeat), {})):
                    skipped, _ = decide(worker, client, "")
                assert skipped == {"fired": 0, "reason": "creative_pause"}
                assert world.snapshot() == before and load_journal(db.kv_get) == journal
            result, prompt = decide(worker, client, aim)
            assert ("matched saved work" in prompt) == case.startswith("after_repeat")
            assert "leave_as_is" in prompt
            if result.get("reason") == "creative_pause":
                assert world.snapshot() == before and load_journal(db.kv_get) == journal
            state = world.get_item(receipt["item_id"]).state
            rows = (state["home_sketchbook"]["pages"][0]["revisions"]
                    if medium == "art" else state["revisions"])
            changed = [key for key in ("strokes", "note", "title", "form", "text")
                       if rows[-1].get(key) != rows[0].get(key)]
            assert len(rows) == 1 or changed
            print(json.dumps(dict(case=case, seed=args.seed, model=args.model,
                                  reply=result.get("key", result.get("reason")),
                                  changes=changed, pause=getattr(worker, "_creative_pause", ""),
                                  summary=result.get("summary"),
                                  response=client.responses[-1])), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
