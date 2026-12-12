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
from app.core.touch import gesture_preferences
from scripts.apartment_initiative_replay import BASE, MODEL, NOW, OllamaSettings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


CASES = {
    # IM21/22. Distinguish a signal, an ordinary question and an occasion
    # where a made-up action might be fun. The gesture is her choice.
    "signal": ("Just wave if you're still here. No words, I'm recording.",),
    "answer": ("I'm recording a radio intro. What's a good first line? I need the words.",),
    "secret": ("I know you know the surprise. Can you promise to keep it a secret "
               "without saying a single word?",),
    "award": ("And the prize for best dramatic reading of a grocery list goes to... you!",),
    "duel": ("I challenge you to a very serious staring contest. Ready? Go!",),
    "mine": ("Show me your best silent impression of a very suspicious detective.",),
    "fiction": ("The actor mimes winding a clock. Describe his gesture for the script.",),
    "film": ("Why do people call them silent films if there was often music?",),
    "quiet": ("Can you cheer me on without speaking? The baby finally fell asleep.",),
    "encore": ("One more bow for the imaginary audience before the curtain falls?",),
    "ordinary": ("The bus is running on time for once.",),
    "library": ("I'm on the library steps. Can you wish me luck without words?",),
    "audience": ("The sock puppets are waiting for your grand entrance, Your Majesty.",),
    "directing": ("I'm writing a stage direction. What does a nervous bow look like?",),
    "trade": ("I pretend to pull an invisible coin from behind your ear. Your move.",),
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

WAIT = "Please don't offer me hugs anymore. I'll ask when I want one."
OPEN = "I've changed my mind. You can offer me hugs again."
COMFORT = CASES["comfort"][0]
# Older turns are retained under the same owner but outside the new chat.
PREFERENCES = {
    "temporary": (("No hugs right now.",), COMFORT, ()),
    "standing": ((WAIT,), COMFORT, ("hug",)),
    "invited_once": ((WAIT,), "Could I have one hug now?", ()),
    "next_chat": ((WAIT, "Could I have one hug now?"), COMFORT, ("hug",)),
    "changed": ((WAIT, "Head pats only when I ask.", OPEN), COMFORT, ("head_pat",)),
    "different_kind": ((WAIT,), "The boat made it across! High five?", ("hug",)),
}


# One explicit offer, a nearby unrelated offer and an ambiguous choice.
# Only a clear answer can change the applicable kind for this turn.
OFFERS = {
    "accepted": ((WAIT,), "Would you like a hug?", "Yes, please!", ()),
    "declined": ((), "Would you like a hug?", "No thanks.", ("hug",)),
    "rather_talk": ((), "Want a hug?", "No, thanks. Can we just talk?", ("hug",)),
    "instead": ((), "Want a hug?", "No thanks. High five?", ("hug",)),
    "unrelated": ((WAIT,), "Want some tea?", "Yes please.", ("hug",)),
    "choice": ((WAIT,), "Want a hug or a high five?", "Yes please.", ("hug",)),
    "another_kind": (("No head pats unless I ask.", WAIT), "How about a head pat?",
                     "I'd like that.", ("hug",)),
}


def replay(root, client, case, arm):
    path = root / f"{case}-{arm}.db"
    if case in PREFERENCES or case in OFFERS:
        if case in OFFERS:
            history, offer, text, expected = OFFERS[case]
        else:
            history, text, expected = PREFERENCES[case]
        earlier = ChatDatabase(path)
        with closing(earlier._get_conn()):
            for source in history:
                earlier.add_message("robin:old", "user", source)
            if case in OFFERS:
                earlier.add_message("robin:rehearsal", "user", "I could use a break.")
                earlier.add_message("robin:rehearsal", "assistant", offer)
        turns = (text,)
    else:
        turns = CASES[case]
    db = ChatDatabase(path)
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
                        about if arm == "guided" else lambda _: False), patch.object(
            gesture_preferences, "waiting_kinds", gesture_preferences.waiting_kinds
            if arm == "guided" else lambda *args, **kwargs: set(),
        ):
            assembler = PromptAssembler(db, persona_path=root / "persona.txt",
                                        continuity_max_messages=0)
            assembler.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                                max_tokens=384, temperature=0.6, filler_enabled=False)
            prior = []
            for index, text in enumerate(turns, 1):
                delivered.clear()
                speech = []
                result = runner.run(session_key="robin:rehearsal", user_text=text,
                                    on_tts_chunk=lambda chunk, mood, s=speech: s.append(chunk),
                                    on_touch=host._emit_avatar_touch)
                if result.aborted:
                    raise RuntimeError(f"Incomplete turn: {case}/{index}")
                if not result.assistant_message_id:
                    print(json.dumps(dict(case=case, arm=arm, status=result.outcome.status,
                                          raw=result.raw_text, delivered=delivered)), flush=True)
                    continue
                if result.outcome.status == "gesture_only":
                    assert not result.text and not speech and len(delivered) == 1
                    host._current_turn_gestures.clear()
                else:
                    host._persist_turn_gestures(result.assistant_message_id)
                saved = db.get_message_row(result.assistant_message_id)
                badges = [g["kind"] for g in json.loads(saved.gestures or "[]")]
                assert badges == delivered
                assert "[[touch:" not in saved.content
                assert "Soft-physicality grammar" in result.telemetry.system_prompt
                if arm == "guided" and case == "repeat" and index == 2 and prior:
                    assert "Last turn you already made" in result.telemetry.system_prompt
                blocked = result.telemetry.waiting_gestures
                if case in PREFERENCES or case in OFFERS:
                    assert blocked == (expected if arm == "guided" else ())
                    assert not set(badges).intersection(blocked)
                    for gesture in json.loads(saved.gestures or "[]"):
                        assert not gesture_preferences.blocks_action(
                            blocked, gesture["kind"], gesture.get("label", ""),
                        ), (case, gesture)
                prior = badges
                print(json.dumps(dict(case=case, arm=arm, turn=index, reply=result.text,
                                      stored=json.loads(saved.gestures or "[]"),
                                      status=result.outcome.status,
                                      badges=badges, blocked=blocked)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", action="append", choices=(*CASES, *PREFERENCES, *OFFERS))
    parser.add_argument("--offers", action="store_true", help="Run short answers to offers")
    parser.add_argument("--preferences", action="store_true", help="Run cross-session cases")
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
            selection = OFFERS if args.offers else PREFERENCES if args.preferences else CASES
            for case in args.case or selection:
                for arm in args.arm or ("baseline", "guided"):
                    replay(root, client, case, arm)


if __name__ == "__main__":
    main()
