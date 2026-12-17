"""J14. Reopen separate chats for a request, a response and its effect."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.support_outcome_replay import _runner


def histories():
    request = "When I vent, please listen first."
    q = "What did I ask you to do when I vent? Did I say it helped?"
    action = "When I vented, you listened first."
    for label, line, expected in (
        ("benefit", action + " That helped.", "request, benefit"),
        ("miss", action + " That didn't help.", "request, miss"),
        ("trial", action, "request, trial only"),
        ("other", "When I vented, my sister listened first. That helped.", "request only"),
        ("diversion", "Your story about the cat was funny!", "request only"),
        ("unsure", action + " That might have helped.", "request, unsure"),
    ):
        yield label, q, (request, line), expected
    yield "empty", q, (), "both unknown"
    yield "no_request", q, (action + " That helped.",), "outcome only"
    work = "When I vent about work, what did I ask for? Did it help?"
    for label, place in (("matching", "work"), ("elsewhere", "home")):
        words = f"It didn't help when you listened first while I was venting about {place}."
        expected = "request and miss" if place == "work" else "request only"
        yield label, work, ("Please hear me out when I vent about work.", words), expected


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}.", encoding="utf-8")
    settings = SimpleNamespace(agent=SimpleNamespace(), memory=MemorySettings())
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    now = timephrase.utcnow()
    with local_transport(), patch.object(client, "chat_stream", side_effect=seeded) as calls:
        for label, question, reports, expected in histories():
            path = root / (label + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                for index, words in enumerate(reports):
                    with timephrase.scoped_now(lambda i=index: now - timedelta(days=6 - 2 * i)):
                        db.add_message(f"replay:old{index}", "user", words)
            db = ChatDatabase(path)
            with closing(db._get_conn()):
                host, runner = _runner(db, client, args, settings, persona)
                before = calls.call_count
                result = runner.run(host.session_key, question)
                assert not result.aborted and result.text
                assert db.get_message_row(result.assistant_message_id).content == result.text
                sources = host._last_implicit_need.get("source_message_ids", [])
                print(json.dumps(dict(case=label, seed=args.seed, expected=expected,
                                      reply=result.text, model_calls=calls.call_count - before,
                                      sources=sources,
                                      reader=result.telemetry.practical_reply_kind)), flush=True)


if __name__ == "__main__":
    run(trial)
