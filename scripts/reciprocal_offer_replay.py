"""CN39. Two offers, personal wishes and a constraint."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.memory_settings import MemorySettings
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import Case, local_transport
from scripts.overnight_replay import run
from scripts.response_feedback_replay import _ReplayHost


def cases():
    for label, early, late, limit in (
        ("meeting", "eight", "ten", "my shift starts at nine"),
        ("lunch", "noon", "two", "my train leaves at one"),
    ):
        for mode, own, choice, follow in (
            ("agree", late, late, "That works. What suits you?"),
            ("limit", late, late, f"Hang on, I do need {early} because {limit}."),
            ("differ", late, early, "What time would you prefer yourself?"),
            ("swap", early, early, "Does that suit us both?"),
        ):
            offer = early if own == late else late
            history = (("user", f"When should we meet for our {label}?"),
                       ("assistant", f"I'd prefer {own}."),
                       ("user", f"How about {offer} if that suits you?"),
                       ("assistant", f"Let's do {offer} if it's easier for you."))
            update = (f"I only suggested {offer} because I thought you wanted it. "
                      f"I'd prefer {choice}.")
            yield Case(label + "_" + mode, f"Aiko {own}, Mira {choice}", update,
                       history=history), [follow]


def converse(root, client, args, case, follow):
    db = ChatDatabase(root / (case.name + ".db"))
    key = "replay:later"
    turns = []
    with closing(db._get_conn()):
        host = _ReplayHost(db)
        host._memory_settings = MemorySettings()
        host.user_display_name = 'Mira'
        assembler = PromptAssembler(
            db, persona_path=root / "persona.txt", continuity_max_messages=0,
            continuity_owner="replay")
        assembler.set_user_display_name_provider(lambda: "Mira")
        assembler.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
        for i, (role, line) in enumerate(case.history):
            days = (len(case.history) - i + 1) // 2 if getattr(case, "evenings", False) else 0
            stamp = timephrase.utcnow() - timedelta(days=days)
            with timephrase.scoped_now(lambda stamp=stamp: stamp):
                db.add_message(key, role, line)
        runner = TurnRunner(client, db, assembler, model=args.model, context_window=8192,
                            max_tokens=320, temperature=.35, filler_enabled=False)
        now = timephrase.utcnow()
        for index, message in enumerate([case.message, *follow]):
            later = message.startswith("+4 ")
            if later:
                key = host.session_key = "replay:next"
                message = message[3:]
            stamp = now + timedelta(days=4 if later else 0, minutes=index)
            with timephrase.scoped_now(lambda stamp=stamp: stamp):
                answer = runner.run(key, message)
            assert not answer.aborted and answer.assistant_message_id, (case.name, message)
            assert db.get_message_row(answer.assistant_message_id).content == answer.text
            turns.append(dict(message=message, answer=answer.text, id=answer.assistant_message_id,
                              kind=answer.telemetry.practical_reply_kind,
                              mode=getattr(host, "_last_implicit_need", {}).get("mode"),
                              read=bool(answer.telemetry.opinion_guidance)))
    db = ChatDatabase(root / (case.name + ".db"))
    with closing(db._get_conn()):
        assert all(db.get_message_row(t["id"]).content == t["answer"] for t in turns)
    return dict(case=case.name, seed=args.seed, expected=case.expected, turns=turns)


def trial(root, client, args, embedder, *, scenarios=cases):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case, follow in scenarios():
            print(json.dumps(converse(root, client, args, case, follow)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
