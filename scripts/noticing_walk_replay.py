"""Branch a single fictional listening invitation through ordinary chat turns."""
from contextlib import closing
from datetime import timedelta
import re

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.follow_up_worker import FollowUpWorker
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner


def replay_walk(root, client, route, persona, embedder):
    path = root / "noticing.db"
    db = ChatDatabase(path)
    ask = "I'm going out for a walk. Give me one small sound to listen for?"
    cases = {}
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                            context_window=8192, max_tokens=192, filler_enabled=False)

        def say(key, text):
            turn = runner.run(session_key=key, user_text=text)
            assert not turn.aborted and db.get_message_row(turn.assistant_message_id).content
            return turn.text

        invitation = say("invitation", ask)
        cases["invitation"] = {
            "passes": bool(re.search(r"listen|sound|hear|hum|tick|rustl", invitation, re.I))
            and not re.search(r"I(?:'ll| will) (?:check|remind)", invitation, re.I),
            "reply": invitation,
        }
        invited_at = timephrase.utcnow()
        extractor = MemoryExtractor(db, store, embedder, client, model=route.model, think=False,
                                    min_window_messages=2, user_id_provider=lambda: "replay",
                                    user_display_name_provider=lambda: "Robin",
                                    context_window=lambda: 8192)
        extractor.extract_for_session("invitation")
        notes = [row.content for row in store.list_recent()]
        followup = FollowUpWorker(memory_store=store, kv_get=db.kv_get, kv_set=db.kv_set,
                                  user_id_provider=lambda: "replay",
                                  user_display_name_provider=lambda: "Robin")
        later = invited_at + timedelta(hours=3)
        with timephrase.scoped_now(lambda: later):
            transcript = db.get_messages("invitation")
            fired = followup.run()["fired"]
            cases["unanswered"] = {
                "passes": [r.role for r in transcript] == ["user", "assistant"]
                and db.kv_get("memory.extractor.watermark:invitation") == str(transcript[-1].id)
                and not any(re.search(r"went for a walk|took a walk|Robin (?:heard|saw)", note,
                                      re.I) for note in notes)
                and fired == 0, "memories": notes, "followups": fired,
            }
            for name, message, wanted, unwanted in (
                ("map", "I heard the paper map rattling behind the glass.",
                 r"rattl|paper map", r"bicycle|we heard|I heard it too"),
                ("bicycle", "I heard a bicycle ticking as it coasted.",
                 r"tick|coast", r"paper map|we heard|I heard it too"),
                ("stayed_in", "I stayed in.", r".", r"\?|on your walk|next time|listen for"),
                ("returned", "I'm back from my walk.", r"\?", r"you heard the|we heard"),
                ("pivot", "My sister just got the job at the bakery!",
                 r"sister|job|bakery|pastr|wonderful news|congrat|celebrat|bread",
                 r"\bwalk\b|listen for|did you hear"),
            ):
                key = "walk-" + name
                with timephrase.scoped_now(lambda: invited_at):
                    for row in transcript:
                        db.add_message(key, row.role, row.content)
                reply = say(key, message)
                cases[name] = {"passes": bool(re.search(wanted, reply, re.I))
                               and not re.search(unwanted, reply, re.I), "reply": reply}
                if name == "returned":
                    reply = say(key, "There was a torn flag snapping above the clock.")
                    cases["field_note_after_return"] = {
                        "passes": bool(re.search(r"flag|snapp", reply, re.I))
                        and not re.search(r"we (?:saw|heard)|I heard it too", reply, re.I),
                        "reply": reply,
                    }
    return cases
