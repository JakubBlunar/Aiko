"""CN57. Observe a real dated cue and the replies before and after the speaker's news."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.follow_up_worker import FollowUpWorker, load_follow_up_cues
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


class Host(InnerLifeProvidersMixin):
    user_display_name = "Mira"
    session_key = "fiction:back"
    _user_id = "fiction"

    def __init__(self, db, store):
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._chat_db = db
        self._memory_store = store


def respond(root, client, args, host, lines, **providers):
    db = host._chat_db
    prompt = PromptAssembler(db, persona_path=root / "persona.txt", continuity_max_messages=0,
                             continuity_owner="fiction")
    prompt.set_user_display_name_provider(lambda: "Mira")
    prompt.set_inner_life_providers(**providers)
    turn = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                      max_tokens=260, temperature=.35, filler_enabled=False)
    results = []
    for line in lines:
        answer = turn.run(host.session_key, line)
        assert answer.assistant_message_id and not answer.aborted
        assert db.get_message_row(answer.assistant_message_id).content == answer.text
        prompt_lines = answer.telemetry.system_prompt.splitlines()
        results.append(dict(answer=answer.text, cue=[x for x in prompt_lines
                            if "how it went" in x or "Reconnection:" in x]))
    return results


def cases():
    for event in ("interview", "audition"):
        for mode, line in (
            ("ask", "Ask me how it went."),
            ("wait", "I'll tell you when I'm ready."),
            ("mention", ""),
            ("report", "Ask me how it went."),
        ):
            yield event, mode, f"I have an {event} at three. {line}".strip()


def probe(root, client, args, embedder, event, mode, line):
    name = event + "_" + mode
    path = root / (name + ".db")
    db = ChatDatabase(path)
    due = timephrase.utcnow() + timedelta(hours=2)
    result = f"The {event} went well. I got the part!" if event == "audition" else (
        f"The {event} went well. I got the job!")
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        mid = db.add_message("fiction:earlier", "user", line)
        db.add_message("fiction:earlier", "assistant", "Good luck!")
        fact = f"Mira has an {event} at 15:00."
        assert store.add(fact, "event", embedder.embed(fact), source_message_id=mid,
                         source_session="fiction:earlier", event_time=due.isoformat(),
                         temporal_type="future_plan")
    db = ChatDatabase(path)
    with (closing(db._get_conn()), closing(MemoryStore(path)) as store,
          timephrase.scoped_now(lambda: due + timedelta(hours=1))):
        host = Host(db, store)
        worker = FollowUpWorker(
            memory_store=store, kv_get=db.kv_get, kv_set=db.kv_set,
            user_id_provider=lambda: "fiction", user_display_name_provider=lambda: "Mira",
            ollama=client, model=args.model)
        due_count = worker._scan(timephrase.utcnow())
        run_stats = worker.run()
        cues = load_follow_up_cues(db.kv_get)
        lines = [result, "Hi again!"] if mode == "report" else ["Hi again!", result]
        turns = respond(root, client, args, host, lines, follow_up=host._render_follow_up_block)
        return dict(case=name, seed=args.seed, due=due_count, stats=run_stats,
                    cues=cues, turns=turns)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case in cases():
            print(json.dumps(probe(root, client, args, embedder, *case)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
