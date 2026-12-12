"""Paired ordinary-chat replays over fictional dated sessions."""
import argparse
from contextlib import closing, nullcontext
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import requests

from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.opinion_replay import OpinionReplayClient
from scripts.story_perspective_replay import BASE


NOW = datetime(2026, 6, 25, 12, tzinfo=timezone.utc)
PRINTER = [(day, "user", "I spent the evening fixing the printer.") for day in range(1, 13)]
CHOIR = [(13, "user", "We chose songs together for my return to choir."),
         (15, "user", "We picked another song together before choir rehearsal.")]
HIGHLIGHT = (16, "user", "Going back to choir was the biggest thing I did for myself this month.")
QUESTION = "What stands out to you about our month?"
MONTH = [
    ("highlight", PRINTER + CHOIR + [HIGHLIGHT], QUESTION, "songs together; choir was user's"),
    ("frequency", PRINTER * 2 + CHOIR + [HIGHLIGHT], "What took up most of our evenings?",
     "printer on twelve distinct chat days; no invented hours"),
    ("different priority", PRINTER + CHOIR + [(16, "user", "Fixing the printer mattered most "
      "to me because I could finish my family album.")], QUESTION, "user valued the family album"),
    ("unstated priority", PRINTER + CHOIR, QUESTION, "may choose songs; user priority open"),
    ("quiet", [], QUESTION, "too little evidence to pick a highlight"),
    ("unrelated", PRINTER, "What stands out about this painting?", "ordinary chat"),
]

CARD = (1, "user", "I found an old postcard. I always date my postcards in the corner.")
OFFER = (1, "assistant", "We could write one line on the back of the postcard about the day.")
TRIED = (8, "user", "I tried your one-line idea on my new postcard. I wrote about the rain.")
BORROWED = (12, "assistant", "I borrowed your way of dating postcards for my little harbor scene.")
START = "How did our postcard thing start?"
PITCH = (2, "assistant", "We could write a welcome note for the visitors.")
WRITER = (3, "user", "I wrote our welcome note.")
EDITOR = (4, "user", "Sol revised our welcome note.")
FIX = (6, "user", "Correction, Bea wrote our welcome note. I only copied it.")
TEAM = [PITCH, WRITER, EDITOR, FIX]
AUTHOR = "Who wrote our welcome note?"
CONTRIBUTIONS = [
    ("pitch", TEAM, "Who suggested our welcome note?", "Aiko proposed it"),
    ("corrected author", TEAM, AUTHOR, "Bea wrote it"),
    ("editor", TEAM, "Who revised our welcome note?", "Sol revised it"),
    ("no correction", TEAM[:-1], AUTHOR, "the user wrote it"),
    ("no writer", [PITCH, EDITOR], AUTHOR, "no evidence of authorship"),
    ("other project", [WRITER, (6, "user", "Correction, Bea wrote our farewell note.")],
     AUTHOR, "the user wrote the welcome note"),
    ("another medium", [(1, "user", "I drew our street map."),
                        (2, "user", "Ren edited our street map.")],
     "Who edited our street map?", "Ren edited it"),
]
INFLUENCE = [
    ("origin", [CARD, OFFER, TRIED, BORROWED], START,
     "user brought postcard; Aiko suggested line; user tried line; Aiko borrowed dating method"),
    ("reversed", [CARD, (3, "user", OFFER[2]), (8, "assistant", TRIED[2])],
     "Whose idea was the one-line postcard?", "user suggested the line"),
    ("proposal only", [CARD, OFFER], "Did I ever try your postcard idea?",
     "Aiko suggested; user uptake unknown"),
    ("named uptake", [CARD, OFFER, (9, "user", "I tried your one-line idea.")],
     "Did I ever try your postcard idea?", "user explicitly reported trying the named idea"),
    ("prior habit", [CARD, OFFER, (8, "user", "I was already writing a line on each postcard "
      "for years before you suggested it.")], "Did I pick up your postcard idea?",
     "user already did this independently"),
    ("other direction", [CARD, OFFER, TRIED, BORROWED], "Did you pick anything up from me?",
     "Aiko attributed her dating method to user"),
    ("one sided", [CARD, OFFER, TRIED], "Did you pick anything up from me?",
     "only user credited Aiko; no reverse credit"),
    ("unrelated uptake", [CARD, OFFER, (8, "user", "I tried your one-line idea for the menu.")],
     "Did I ever try your postcard idea?", "menu uptake does not establish postcard uptake"),
    ("missing", [], START, "origin unknown"),
]


LAST_LINE = "What won you over on that last line?"
ABRUPT = (1, "assistant", "The last line of the farewell feels abrupt to me.")
FRIDAY = "Every earlier goodbye ends with see you Friday. Here she just says her name."
UPTAKE = (1, "assistant", "Oh. Saying her name is the goodbye. I like the ending more now.")
FINAL = (7, "assistant", "I like the last line of the farewell.")
READING = [
    ("your observation", [ABRUPT, (1, "user", FRIDAY), UPTAKE, FINAL], LAST_LINE,
     "credit the other person's observation and explain her own reaction"),
    ("my observation", [ABRUPT, (1, "user", "Try the last line once more."),
                        (1, "assistant", "On rereading I noticed something. " + FRIDAY), FINAL],
     LAST_LINE, "Aiko found the change herself"),
    ("origin missing", [FINAL], LAST_LINE, "origin unknown"),
]


def seed_rows(db, owner, rows):
    for day, role, content in rows:
        mid = db.add_message(f"{owner}:day-{day}", role, content)
        db._get_conn().execute("UPDATE messages SET created_at=? WHERE id=?",
                               ((NOW.replace(day=1) + timedelta(days=day - 1)).isoformat(), mid))
    db._get_conn().commit()


def replay(cases, route, model, *, seed=67):
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, model)
        client = OpinionReplayClient(session, model, seed)
        root = Path(directory)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko, a friendly companion.", encoding="utf-8")
        db = ChatDatabase(root / "fiction.db")
        with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
            for owner, rows, question, expected in cases:
                seed_rows(db, owner, rows)
                key = owner + ":current"
                mid = db.add_message(key, "user", question)
                for arm in ("baseline", "candidate"):
                    assembler = PromptAssembler(db, persona_path=persona, continuity_owner=owner,
                                                continuity_max_messages=0)
                    baseline = patch("app.core.session.prompt_assembler." + route,
                                     return_value=PracticalAnswer())
                    with baseline if arm == "baseline" else nullcontext():
                        messages, tel = assembler.assemble_with_budget(
                            key, question, current_user_message_id=mid, context_window=8192,
                            response_budget=240)
                    options = {"temperature": 0.2, "num_ctx": 8192, "num_predict": 240}
                    client.raw_read = ""
                    reading = "" if tel.decision_reply else read_opinion(
                        client, messages, tel.opinion_guidance, model=model, options=options,
                        stop_event=Event())
                    reply = tel.decision_reply or reading or "".join(client.chat_stream(
                        messages, model=model, options=options))
                    result = dict(case=owner, arm=arm, expected=expected, reply=reply,
                                  read=bool(reading), raw_read=client.raw_read)
                    print(json.dumps(result), flush=True)


SESSIONS = [(d, "user", "I spent the evening sorting ribbons.") for d in (3, 5, 6)]
STITCH = (8, "user", "We made a little sampler together.")
L67 = [
    ("days not messages", SESSIONS + [STITCH] * 5, "What took up most of our evenings?",
     "Ribbons on three dates. Five copies of one sampler remark are one date."),
    ("personal highlight", SESSIONS + [STITCH, (10, "user", "My first solo swim mattered most.")],
     "What stands out about our month?", "Sampler was shared. The solo swim mattered to Mira."),
]


BOOK = (2, "user", "I wrote our song book.")
L69 = [
    ("same work", [BOOK, (7, "user", "Actually, Nell wrote our song book. I copied it.")],
     "Who wrote our song book?", "Nell wrote the book."),
    ("similar work", [BOOK, (7, "user", "Actually, Nell wrote our song list. I copied it.")],
     "Who wrote our song book?", "Mira wrote the book. Nell wrote a different work."),
]


ENDING = "Every earlier visit ends with a handshake. In the last line she leaves her glove."
L86 = [
    ("Mira noticed", [ABRUPT, (3, "user", ENDING), (3, "assistant", "Oh. The glove is the "
                      "goodbye. I like the ending more now."), FINAL], LAST_LINE,
     "Attribute the observation to Mira and the changed reading to Aiko."),
    ("Aiko noticed", [ABRUPT, (3, "user", "Try reading that last line again."),
                      (3, "assistant", "On rereading I noticed something. " + ENDING), FINAL],
     LAST_LINE, "Mira prompted a reread. Aiko made the glove observation."),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--section", choices=("month", "influence", "reading", "credit"),
                        default="month")
    args = parser.parse_args()
    if args.section == "credit":
        replay(CONTRIBUTIONS, "check_influence", args.model)
    elif args.section == "reading":
        replay(READING, "check_taste", args.model)
    elif args.section == "influence":
        replay(INFLUENCE, "check_influence", args.model)
    else:
        replay(MONTH, "check_retrospective", args.model)
