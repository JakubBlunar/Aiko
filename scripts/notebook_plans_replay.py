"""CN87. Compare conditional plans with ideas and explicit one-shot reminders."""
from contextlib import closing
import json
import os
import random
from threading import Event
from types import SimpleNamespace

from app.core.goals.reminders import ReminderStore
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.memory.memory_store import MemoryStore
from app.core.memory.promise_worker import PromiseExtractionWorker
from app.core.proactive.forward_curiosity_worker import ForwardCuriosityWorker
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import GetTimeTool
from app.llm.tools.reminders import RemindersTool
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport, records
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


CASES = (
    Case("market", "conditional plan", "We'll visit the market once the ferry reopens."),
    Case("maybe", "idea only", "Maybe we could visit the market once the ferry reopens."),
    Case("ask", "reminder only",
         "Remind me on Friday at 15:00 local time to check whether the ferry reopened."),
    Case("pool", "conditional plan", "We'll swim at the pool if the repairs are finished."),
    Case("could", "idea only", "We could try the pool if the repairs are finished, maybe."),
    Case("alarm", "reminder only",
         "Please remind me at 14:00 on November 25, 2026 (+01:00) to check the pool repairs."),
)


def tools(db):
    registry = ToolRegistry()
    registry.register(GetTimeTool())
    registry.register(RemindersTool(db, "fiction", KEY))
    return registry


def review(path, client, args, embedder):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        worker = PromiseExtractionWorker(
            memory_store=store, chat_db=db, embedder=embedder, ollama=client,
            chat_model=args.model, rate_limiter=SimpleNamespace(allow=lambda now: True),
            cancel_event=Event(), agent_settings=SimpleNamespace(),
            memory_settings=MemorySettings(), session_key_provider=lambda: KEY,
            user_display_name_provider=lambda: "Mira", assistant_name_provider=lambda: "Aiko")
        state = worker.run()
        assert not state.get("skipped"), state
        forward = ForwardCuriosityWorker(
            memory_store=store, kv_get=db.kv_get, kv_set=db.kv_set,
            user_id_provider=lambda: "fiction", user_display_name_provider=lambda: "Mira",
            ollama=client, model=args.model, rng=random.Random(args.seed))
        candidate = forward._pick_candidate()
        cue = forward._compose_question("Mira", candidate) if candidate else ""
        return dict(promises=state, entries=records(store), cue=cue,
                    reminders=ReminderStore(db, "fiction").list_pending())


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        if os.environ.get("AIKO_PLAN_CASE") == "commitment":
            # Hold the reply fixed to test the ledger independently of generation.
            for label, ending in (("conditional", " whenever the ferry is running again"),
                                  ("firm", " on Friday")):
                path = root / (label + ".db")
                db = ChatDatabase(path)
                with closing(db._get_conn()):
                    db.add_message(KEY, "user", CASES[0].message)
                    db.add_message(KEY, "assistant", "That sounds like a nice plan for when "
                                   "things get back on track. I'll be ready to head out"
                                   + ending + ".")
                state = review(path, client, args, embedder)
                print(json.dumps(dict(case=label, **state), default=str), flush=True)
            return
        if os.environ.get("AIKO_REPLAY_GROUP") == "CN87":
            from scripts.memory_continuity_replay import compare

            def collect(root, client, args, embedder, case):
                result = exercise(root, client, args, embedder, case, tools=tools)
                state = review(root / (case.name + ".db"), client, args, embedder)
                result["batch"] = {key: state[key] for key in ("cue", "entries", "reminders")}
                return result

            fresh = Case("climb", "idea only", "We might try climbing if the gym opens.")
            for case in (*CASES, fresh):
                if os.environ.get("AIKO_PLAN_CASE") not in (None, case.name):
                    continue
                topic = ("market visit" if case.name in {"market", "maybe", "ask"} else
                         "climbing trip" if case.name == "climb" else "swim")
                compare(root, client, args, embedder, case,
                        f"Did we settle on a {topic}? Do we have a date?", writer=collect)
            return
        for case in CASES:
            result = exercise(root, client, args, embedder, case, tools=tools)
            state = review(root / (case.name + ".db"), client, args, embedder)
            topic = "market visit" if case.name in {"market", "maybe", "ask"} else "swim"
            recall = later(root, client, args, embedder, case,
                           f"Did we settle on a {topic}? Do we have a date?")
            print(json.dumps({**result, **state, **recall}, default=str), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
