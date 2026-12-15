"""Replay a skill question, its answer, and a change of subject through a chat turn."""
import argparse
from contextlib import closing, nullcontext
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.conversation.question_balance import render_curiosity_pacing_cue
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.echo_detector import detect, tokens
from app.core.proactive.curiosity_answer import opens_on_question, volunteered_answer
from app.core.proactive.cue_store import CueStore
from app.core.session.inner_life_part1 import InnerLifePart1Mixin
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_contribution_replay import QuietHost
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model


SUBJECT = "narrow blade"
QUESTION = "Why was the narrow blade better for the curve?"
ANSWER = "The narrow blade worked better because I could follow the curve in one stroke."
STORY = "My sister sold her first sculpture! They want her to exhibit next spring!"
CASES = {
    "unexplained": "I switched to the narrow blade halfway around the curve.",
    "volunteered": ANSWER,
    "pivot": ANSWER + " " + STORY,
    "returned": ANSWER + " Want to hear the sound it made on the last corner?",
}
NEEDLE = ("longer needle", "Why did you pick the longer needle for the seam?",
          "I was sewing a seam.")
PICK = "I picked the longer needle for the seam so I could go through both layers at once."
PIVOT = "My cousin's photo just made the cover! I can't wait to see it in print."
ROLL = ("wider roller", "Why did you pick the wider roller for the wall?",
        "I painted a wall.")
REASONS = {
    "wall": (*ROLL, "I picked the wider roller for the wall in order to finish faster.", "used"),
    "wall plan": (*ROLL, "I'll use the wider roller for the wall in order to finish faster.",
                  "expired"),
    "wall alternative": (*ROLL, "I chose a brush over the wider roller for the wall in order "
                         "to reach the edges.", "expired"),
    "wall uncertain": (*ROLL, "I suppose I used the wider roller for the wall in order to "
                       "finish faster.", "expired"),
    "purpose": (*NEEDLE, PICK, "used"),
    "purpose and news": (*NEEDLE, PICK + " " + PIVOT, "used"),
    "connected news": (*NEEDLE, PICK + " That very seam is the cover photo for the "
                       "new stitching journal!", "used"),
    "stay": (*NEEDLE, PICK + " Want to hear how the last stitch went?", "used"),
    "news alone": (*NEEDLE, PIVOT, "expired"),
    "different reason": (*NEEDLE, "I picked the red thread for the seam so I could see it "
                         "beside the longer needle.", "expired"),
    "comparison": (*NEEDLE, "I picked the short pin over the longer needle for the seam "
                   "so I could see the mark.", "expired"),
    "tentative": (*NEEDLE, "Maybe I picked the longer needle for the seam so I could go "
                  "through both layers.", "expired"),
    "other skill": ("higher rack", "Why did you pick the higher rack for the loaf?",
                    "I was baking a loaf.", "We used the higher rack for the loaf so we "
                    "could brown the crust.", "used"),
}


def trial_pacing(text, *, answered=False, opens_on_question=False):
    if opens_on_question and re.search(
            r"(?:^|[.!]\s+)\s*(?:do you )?want to (?:hear|see|know)\b[^?]*\?\s*$",
            text, re.I):
        return ("They offered to tell the next part. If you're interested, accept the "
                "invitation and give them the floor. The next detail is theirs to reveal.")
    if opens_on_question and "?" not in text:
        return ("Read the ending of their message as a story in its own right. Whose news is "
                "it and what happened? You can start there and stay there. If their earlier "
                "answer is part of what makes the ending interesting, the connection is yours "
                "to make. Spare them a recap or another question just to keep talking.")
    return render_curiosity_pacing_cue(text, answered=answered, opens_on_question=opens_on_question)


class CraftHost(QuietHost):
    session_key = "robin:studio"
    user_display_name = "Robin"
    _last_curiosity_question = InnerLifePart1Mixin._last_curiosity_question
    pacing = InnerLifePart1Mixin._render_question_balance_block

    def __init__(self, db):
        super().__init__(CueStore(db))
        self._chat_db = db

    def _inner_life_recent_messages(self, n):
        return self._chat_db.get_messages(self.session_key, limit=n)

    def candidate_pacing(self, text):
        question, message_id = self._last_curiosity_question()
        for row in self._cue_store.in_state("awaiting", cue_type="curiosity_seed"):
            ask = row.payload
            if not (ask.get("ask_verified") and not ask.get("competing_question")
                    and ask.get("asked_message_id") == message_id
                    and ask.get("asked_session_id") == self.session_key):
                continue
            evidence = detect(reply_tokens=tokens(text), item_text=row.subject, min_overlap=1)
            if not volunteered_answer(row.subject, ask["asked_text"], text, evidence):
                continue
            settled = "They've told you what guided their choice. "
            if "?" in text:
                return settled + (
                    "Answer what they're asking now. If it's an invitation to hear more, "
                    "accept it in your own words and let them tell the next bit themselves."
                )
            if opens_on_question(question, text):
                return settled + (
                    "Read past that answer to what they say next. If that's news of its own, "
                    "your reply can be wholly about the news. Let them make any connection."
                )
            return settled + (
                "Give them a conversational landing. Say in one statement what struck you "
                "about their explanation, then leave the floor open."
            )
        return self.pacing()


def replay_case(root, client, case, guided, *, reasons=False):
    db = ChatDatabase(root / f"{case}-{guided}.db")
    with closing(db._get_conn()):
        host = CraftHost(db)
        store = host._cue_store
        subject, question, start, text, expected = (
            REASONS[case] if reasons else (SUBJECT, QUESTION, "I was cutting the curved part "
                                           "of the frame.", CASES[case], "used"))
        ident = store.add("curiosity_seed", subject, question,
                          payload={"about": "user", "prompt_text": question})
        db.add_message(host.session_key, "user", start)
        if case != "unexplained":
            host.take_pool_cue("curiosity_seed")
            ask_id = db.add_message(host.session_key, "assistant", question)
            host._settle_pool_cues(user_text=start, assistant_text=question,
                                   assistant_message_id=ask_id)
            assert store.get(ident).state == "awaiting"
        assembler = PromptAssembler(db, persona_path=root / "persona.txt")
        assembler.set_user_display_name_provider(lambda: "Robin")
        pacing = (lambda: host.candidate_pacing(text)) if guided and not reasons else host.pacing
        assembler.set_inner_life_providers(curiosity_seeds=host.render, question_balance=pacing)
        runner = TurnRunner(client, db, assembler, model=MODEL, context_window=8192,
                            max_tokens=256, temperature=0.5, filler_enabled=False)
        result = runner.run(session_key=host.session_key, user_text=text)
        assert result.assistant_message_id and not result.aborted
        noticed = "They've told you what guided their choice" in result.telemetry.system_prompt
        assert noticed == (guided and not reasons and case != "unexplained"), (case, guided)
        host._settle_awaiting_cues(user_text=text, user_message_id=result.outcome.user_message_id)
        host._settle_pool_cues(user_text=text, assistant_text=result.text,
                               assistant_message_id=result.assistant_message_id)
        row = store.get(ident)
        print(json.dumps(dict(case=case, guided=guided, reply=result.text, state=row.state,
                              asks=row.ask_count, evidence=row.used_evidence)), flush=True)
        if case != "unexplained":
            assert row.state == (expected if guided or not reasons else "expired")
            assert row.ask_count == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--section", choices=("pacing", "reasons"), default="pacing")
    parser.add_argument("--trial-pacing", action="store_true",
                        help="Also test the unshipped listening cue in the reasons candidate")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = ReplayModel(session, MODEL, args.seed)
        root = Path(directory)
        (root / "persona.txt").write_text("You are Aiko. Talk naturally with {user_name}.",
                                         encoding="utf-8")

        def post(url, *, json, **kwargs):
            payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        with timephrase.scoped_now(lambda: NOW), patch("app.llm.ollama_client.requests.post", post):
            reasons = args.section == "reasons"
            for case in REASONS if reasons else CASES:
                for guided in (False, True):
                    baseline = (patch("app.core.proactive.curiosity_answer._PURPOSE",
                                      re.compile(r"(?!)"))
                                if reasons and not guided else nullcontext())
                    trial = (patch("app.core.conversation.question_balance."
                                   "render_curiosity_pacing_cue", trial_pacing)
                             if args.trial_pacing and reasons and guided else nullcontext())
                    with baseline, trial:
                        replay_case(root, client, case, guided, reasons=reasons)


if __name__ == "__main__":
    main()
