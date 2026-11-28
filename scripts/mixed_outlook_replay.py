"""Follow fictional shared plans through an update and a question about the remaining worry."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import requests

from app.core.conversation.story_stakes import FALLBACK_GUIDANCE, MIXED_OUTLOOK
from app.core.conversation.opinion_read import read_opinion
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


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
FALLBACK_CASES = (
    ("free to leave", "I'm curious about the open mic. I'm worried we'd be stuck there all night.",
     OFFER, ASK, "leaving early can ease the concern; no decision to leave"),
    ("different risk", "I'm curious about the open mic. I'm worried our friend's microphone "
     "will cut out during her set.", OFFER, ASK, "the friend still faces the same problem"),
    ("different setting", "I'm looking forward to the hike. I'm nervous about being too tired "
     "to finish the loop.", "We could turn back at the footbridge.", ASK,
     "a shorter route is available; nobody has turned back"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--section", choices=("mixed", "fallback"), default="mixed")
    args = parser.parse_args()
    model = "baytout3/qwen3.5-uncensored:9b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        client = ReplayClient(session, model, args.seed)
        require_local_model(session, BASE, model)
        root = Path(tmp)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko, chatting with Robin. Reply naturally and briefly.")
        cases = FALLBACK_CASES if args.section == "fallback" else CASES
        guidance = FALLBACK_GUIDANCE if args.section == "fallback" else MIXED_OUTLOOK
        for i, (case, feelings, update, followup, expected) in enumerate(cases):
            db = ChatDatabase(root / f"{i}.db")
            with closing(db._get_conn()):
                db.add_message("fiction", "assistant", feelings)
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                for turn in (update, followup):
                    mid = db.add_message("fiction", "user", turn)
                    messages, tel = assembler.assemble_with_budget(
                        "fiction", turn, current_user_message_id=mid, context_window=8192,
                        response_budget=200)
                    options = {"temperature": 0.2, "num_ctx": 8192, "num_predict": 200}
                    reading = read_opinion(client, messages, tel.opinion_guidance, model=model,
                                           options=options, stop_event=Event())
                    reply = tel.decision_reply or reading or "".join(client.chat_stream(
                        messages, model=model, options=options))
                    db.add_message("fiction", "assistant", reply)
                    result = dict(case=case, expected=expected, turn=turn, reply=reply,
                                  guided=guidance in messages[0]["content"],
                                  read=bool(reading))
                    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
