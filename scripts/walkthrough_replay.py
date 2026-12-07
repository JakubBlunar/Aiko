"""Replay chat, voice dispatch and a retried card tap against a fictional recipe."""
from contextlib import closing
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.conversation.walkthrough import current_card
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.web.rest import walkthrough_routes


def replay_walkthrough(root, client, route, persona):
    session = "replay:recipe"
    path = root / "steps.db"
    steps = ["Mix two teaspoons of sugar into the crumbs.",
             "Stir one teaspoon of sugar into the yogurt.",
             "Spoon 1/2 cup of yogurt into a bowl.", "Scatter the crumbs on top."]
    opening = "Walk me through this recipe while I cook.\n" + "\n".join(
        f"{i}. {line}" for i, line in enumerate(steps, 1))

    def say(db, text, mid=None):
        voice = []
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                            context_window=8192, max_tokens=192, filler_enabled=False)
        result = runner.run(session, text, resume_user_message_id=mid,
                            on_tts_chunk=lambda words, mood: voice.append(words))
        assert not result.aborted and db.get_message_row(result.assistant_message_id)
        return result.text, " ".join(voice)

    results = {}
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        _, spoken = say(db, opening)
        results["opening"] = {"passes": steps[0] in spoken and steps[1] not in spoken,
                              "spoken": spoken}
        _, spoken = say(db, "Next.")
        mid = db.get_messages(session)[-2].id
        _, duplicate = say(db, "Next.", mid)
        results["voice_retry"] = {"passes": steps[1] in spoken and not duplicate
                                  and current_card(db, session)["step"] == 2, "spoken": spoken}
        reply, words = say(db, "Was that one teaspoon of sugar or two?")
        results["amount"] = {"passes": ("one teaspoon" in words.lower() or "1 teaspoon" in words)
                             and not any(w in words.lower() for w in ("mixed up", "my mistake"))
                             and current_card(db, session)["step"] == 2, "reply": reply}
        _, again = say(db, "Again.")
        results["again"] = {"passes": steps[1] in again and steps[2] not in again, "spoken": again}
        story, _ = say(db, "I just won concert tickets!")
        results["new_story"] = {"passes": not any(w in story.lower() for w in ("yogurt", "sugar"))
                                and any(w in story.lower() for w in ("concert", "show", "ticket",
                                                                     "band", "playing", "see")),
                                "reply": story}
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        heard = []
        app = FastAPI()
        host = SimpleNamespace(_chat_db=db, session_key=session, speak_text=heard.append)
        walkthrough_routes.register(app, host, SimpleNamespace(broadcast=lambda _: None))
        with TestClient(app) as http:
            url = f"/api/sessions/{session}/walkthrough"
            place = http.get(url).json()
            results["reconnect"] = {"passes": place["step"] == 2 and not heard}
            event = {"action": "next", "opening_id": place["opening_id"],
                     "version": place["version"]}
            first = http.post(url, json=event).json()
            second = http.post(url, json=event).json()
            results["tap_retry"] = {"passes": first == second and first["line"] == steps[2]
                                    and heard == ["Step 3 of 4. " + steps[2]], "spoken": heard[:]}
        reply, _ = say(db, "Back.")
        results["back"] = {"passes": steps[1] in reply and current_card(db, session)["step"] == 2}
        say(db, "End walkthrough.")
        results["ended"] = {"passes": current_card(db, session) is None}
    # Release the TestClient worker's SQLite cursor cycles on Windows.
    import gc
    gc.collect()
    return results
