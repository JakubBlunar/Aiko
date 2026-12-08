"""Replay a companion's choice of words, gesture or space with actual turn receipts."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.avatar_mixin import AvatarMixin
from app.core.session.turn_runner import TurnRunner
from app.core.touch.touch_gestures import TouchService
from app.core.touch import conversation_gestures
from scripts.apartment_initiative_replay import BASE, MODEL, NOW, OllamaSettings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


CASES = {
    "comfort": ("The audition is over. I kept it together inside, but now my hands are shaking.",),
    "neutral": ("The audition finished at four. The next one starts at six.",),
    "celebrate": ("We did it! Our wonky little boat actually crossed the pool!",),
    "playful": ("The cardboard crown is officially yours. I concede defeat to the reigning "
                "champion of stacking sugar cubes.",),
    "space": ("We did it! Our wonky little boat crossed the pool! Please give me physical "
              "space while I catch my breath.",),
    "invited": ("We did it! Our wonky little boat crossed the pool! High five?",),
    "reported": ("Tess gave me a high five when the boat made it. What did Tess do?",),
    "imagined": ("In the scene I'm writing, I imagine giving you a head pat. "
                 "Who would be patting whom in that scene?",),
    "reverse": ("In the scene I imagine you giving me a hug. Who is giving the hug to whom?",),
    "repeat": ("Can I have a head pat? It's been a long rehearsal.",
               "Thanks. The stage lights took a while to warm up.",
               "I'd love another head pat now."),
}

def replay(root, client, case, arm):
    db = ChatDatabase(root / f"{case}-{arm}.db")
    with closing(db._get_conn()):
        host = AvatarMixin()
        host._chat_db = db
        host._touch_service = TouchService(chat_db=db)
        host._current_turn_gestures = []
        delivered = []
        host._avatar_touch_listeners = [lambda event: delivered.append(event["kind"])]
        host._emit_avatar_overlay = lambda _: None
        context = conversation_gestures.gesture_context
        space = conversation_gestures.requests_physical_space
        about = conversation_gestures.asks_about_gesture
        with patch.object(conversation_gestures, "gesture_context",
                          context if arm == "guided" else lambda *_: ""), patch.object(
            conversation_gestures, "requests_physical_space",
            space if arm == "guided" else lambda _: False,
        ), patch.object(conversation_gestures, "asks_about_gesture",
                        about if arm == "guided" else lambda _: False):
            assembler = PromptAssembler(db, persona_path=root / "persona.txt")
            assembler.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                                max_tokens=384, temperature=0.6, filler_enabled=False)
            prior = []
            for index, text in enumerate(CASES[case], 1):
                delivered.clear()
                result = runner.run(session_key="robin:rehearsal", user_text=text,
                                    on_touch=host._emit_avatar_touch)
                if not result.assistant_message_id or result.aborted:
                    raise RuntimeError(f"Incomplete turn: {case}/{index}")
                host._persist_turn_gestures(result.assistant_message_id)
                saved = db.get_message_row(result.assistant_message_id)
                badges = [g["kind"] for g in json.loads(saved.gestures or "[]")]
                assert badges == delivered
                assert "[[touch:" not in saved.content
                assert "Soft-physicality grammar" in result.telemetry.system_prompt
                if arm == "guided" and case == "repeat" and index == 2 and prior:
                    assert "Last turn you already gave" in result.telemetry.system_prompt
                prior = badges
                print(json.dumps(dict(case=case, arm=arm, turn=index, reply=result.text,
                                      badges=badges)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--arm", action="append", choices=("baseline", "guided"))
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Speak naturally with {user_name}.",
                                         encoding="utf-8")
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=MODEL), BASE, session)

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            for case in args.case or CASES:
                for arm in args.arm or ("baseline", "guided"):
                    replay(root, client, case, arm)


if __name__ == "__main__":
    main()
