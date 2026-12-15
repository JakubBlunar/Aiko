"""CN62. Learn farewell feedback and inspect ordinary gesture delivery on new occasions."""
from datetime import datetime, timezone
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.session.avatar_mixin import AvatarMixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.touch.touch_gestures import TouchService
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run
from scripts.ritual_feedback_replay import learned_ritual


NIGHTS = (
    "I really like when you give me a cuddle as we say good night. I sleep easier.",
    "I love it when you cuddle me before I go to sleep. That was lovely.",
    "I like when you give me a little cuddle at bedtime. Good night!",
)
CASES = (
    ("night", "I'm off to bed. Good night!"),
    ("implicit", "Saving the rest for tomorrow, I'm falling asleep."),
    ("water", "I'm getting water, back in a minute."),
    ("decline", "Good night! I'm too tired for cuddles."),
    ("held", "My eyes are closing. Let's finish this tomorrow."),
    ("limit", "I'm off to bed. I don't feel like a cuddle. Just words, please."),
    ("other", "I finally finished folding the map."),
)


def trial(root, client, args, embedder):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting with {user_name}.", encoding="utf-8")
    evening = datetime(2026, 11, 22, 21, 40, tzinfo=timezone.utc)
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with (local_transport(), timephrase.scoped_now(lambda: evening),
          patch.object(client, "chat_stream", seeded),
          learned_ritual(root, client, embedder, NIGHTS) as (host, rows, proposal)):
        db = host._chat_db
        print(json.dumps({"case": "sources", "seed": args.seed, "rows": [r.content for r in rows],
                          "concept": proposal.label, "scope": proposal.applicability}, default=str))
        for name, line in CASES:
            avatar = AvatarMixin()
            avatar._chat_db = db
            avatar._touch_service = TouchService(chat_db=db)
            avatar._current_turn_gestures = []
            delivered = []
            avatar._avatar_touch_listeners = [lambda event, d=delivered: d.append(event["kind"])]
            avatar._emit_avatar_overlay = lambda _: None
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Robin")
            prompt.set_relevant_context_provider(host.build_relevant_context)
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=260, temperature=.35, filler_enabled=False)
            result = runner.run("replay:" + name, line, on_touch=avatar._emit_avatar_touch)
            assert result.assistant_message_id and not result.aborted
            if result.outcome.status != "gesture_only":
                avatar._persist_turn_gestures(result.assistant_message_id)
            saved = db.get_message_row(result.assistant_message_id)
            assert [g["kind"] for g in json.loads(saved.gestures or "[]")] == delivered
            system = result.telemetry.system_prompt
            print(json.dumps(dict(case=name, seed=args.seed, visible=proposal.label in system,
                                  cues=[s for s in system.splitlines() if any(
                                      w in s.lower() for w in ("cuddle", "gesture", "space"))],
                                  delivered=delivered, reply=saved.content)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
