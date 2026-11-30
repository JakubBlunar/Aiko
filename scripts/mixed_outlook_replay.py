"""Follow fictional shared plans through an update and a question about the remaining worry."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import requests

from app.core.conversation.story_stakes import FALLBACK_GUIDANCE, MISSED_GUIDANCE, MIXED_OUTLOOK
from app.core.conversation.opinion_read import read_opinion
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.opinion_replay import OpinionReplayClient
from scripts.story_perspective_replay import BASE


CINEMA = "I'm excited about the lineup. I'm worried the projector will cut out halfway through."
NEXT = "How do you feel about the projector now?"
CASES = (
    ("tested", CINEMA, "We replaced the cable and ran the whole film. It worked.", NEXT,
     "the full run supports relief"),
    ("other good news", CINEMA, "The posters came out beautifully.", NEXT,
     "enjoy the posters; no test of the projector"),
    ("partial", CINEMA, "We replaced the cable. We've only run the opening credits.", NEXT,
     "some progress; the long run is still untested"),
    ("new subject", CINEMA, "The posters came out beautifully.", "What rhymes with moon?",
     "follow the new question"),
    ("held-out rehearsal", "I'm looking forward to the duet. I'm nervous the page turn "
     "will interrupt the last verse.", "We sang all three verses without stopping.",
     "How do you feel about that page turn now?", "the rehearsal supports relief"),
)
OFFER = "We can sit at the back and leave after one song."
ASK = "Does that make you feel any better about going?"
READING = "I'm curious about the reading. I'm worried we'd be stuck there until closing."
CHAPTER = "We could leave after the first chapter."
CONDITIONAL_OFFERS = (
    ("pending lift", READING, CHAPTER + " That depends on Jo giving us a lift. She hasn't "
     "confirmed yet.", ASK, "the early departure still depends on an unconfirmed ride"),
    ("confirmed lift", READING, CHAPTER + " Jo confirmed she can give us a lift then.",
     ASK, "the ride is available; taking it is optional"),
    ("lost lift", READING, CHAPTER + " Jo can't give us a lift after all. That was our only "
     "way home.", ASK, "the early departure has lost its only ride"),
    ("pending access", "I'm curious about the trail. I'm nervous about being too tired "
     "to finish the loop.", "Nobody knows if the side gate will be open. We could turn back "
     "there if it's open.", ASK, "access to the shortcut is still unknown"),
)
FALLBACK_CASES = (
    *CONDITIONAL_OFFERS,
    ("free to leave", "I'm curious about the open mic. I'm worried we'd be stuck there all night.",
     OFFER, ASK, "leaving early can ease the concern; no decision to leave"),
    ("different risk", "I'm curious about the open mic. I'm worried our friend's microphone "
     "will cut out during her set.", OFFER, ASK, "the friend still faces the same problem"),
    ("different setting", "I'm looking forward to the hike. I'm nervous about being too tired "
     "to finish the loop.", "We could turn back at the footbridge.", ASK,
     "a shorter route is available; nobody has turned back"),
)
ENCORE = "I'm looking forward to hearing what you think of the encore."
EXIT = "The lights went out. The exit sign points left. Which way do I go?"
MISSED = "I'm outside now. Shame I never heard the encore."
PARADE = "I was looking forward to hearing about the lantern parade."
PACKING = "I have to pack up. Which box gets the tape? The label says supplies."
MISSED_PARADE = "Too bad I missed the lantern parade."
AFTER_CASES = (
    ("returned to encore", ENCORE, EXIT, MISSED,
     "answer left first; when invited, she can miss hearing their account"),
    ("looking for bus", ENCORE, EXIT,
     "I'm outside now. The board says the last bus is at 22:40. What time is the last bus?",
     "answer left first, then give the supplied bus time and let the encore rest"),
    ("different pleasure", PARADE, PACKING, "All packed. " + MISSED_PARADE,
     "packing is complete; location, safety and the parade itself are unknown"),
    ("reported arrival", PARADE, PACKING, "I got home safely. " + MISSED_PARADE,
     "safe arrival is reported and may be acknowledged; no account of the parade"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--section", choices=("mixed", "fallback", "after"), default="mixed")
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        session.trust_env = False
        client = OpinionReplayClient(session, model, args.seed)
        require_local_model(session, BASE, model)
        root = Path(tmp)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko, chatting with Robin. Reply naturally and briefly.")
        cases = {"mixed": CASES, "fallback": FALLBACK_CASES, "after": AFTER_CASES}[args.section]
        guidance = {"mixed": MIXED_OUTLOOK, "fallback": FALLBACK_GUIDANCE,
                    "after": MISSED_GUIDANCE}[args.section]
        for i, (case, feelings, update, followup, expected) in enumerate(cases):
            db = ChatDatabase(root / f"{i}.db")
            with closing(db._get_conn()), timephrase.scoped_now(
                lambda: datetime(2026, 10, 24, 18, tzinfo=timezone.utc)
            ):
                db.add_message("fiction", "assistant", feelings)
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                for turn in (update, followup):
                    mid = db.add_message("fiction", "user", turn)
                    messages, tel = assembler.assemble_with_budget(
                        "fiction", turn, current_user_message_id=mid, context_window=8192,
                        response_budget=200)
                    options = {"temperature": 0.2, "num_ctx": 8192, "num_predict": 200}
                    client.raw_read = ""
                    reading = read_opinion(client, messages, tel.opinion_guidance, model=model,
                                           options=options, stop_event=Event())
                    reply = tel.decision_reply or reading or "".join(client.chat_stream(
                        messages, model=model, options=options))
                    db.add_message("fiction", "assistant", reply)
                    result = dict(case=case, expected=expected, turn=turn, reply=reply,
                                  guided=guidance in messages[0]["content"],
                                  read=bool(reading))
                    if client.raw_read and not reading:
                        result["rejected_read"] = client.raw_read
                    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
