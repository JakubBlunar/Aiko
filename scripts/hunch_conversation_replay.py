"""Fictional loopback replay of an offered hunch and replies to a verified ask."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

from app.core.concepts.answer_adjudicator import adjudicate
from app.core.concepts.hypothesis_quality import motivation_lines
from app.core.concepts.hypothesis_store import Hypothesis, HypothesisStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.concept_hypothesis_worker import render_invented_cue
from app.core.proactive.cue_accounting import policy_for
from app.core.proactive.cue_store import CueStore
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.debug_overrides import DebugOverrides
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


GUESS = "Mira picks bright thread because she likes visible seams."
NOTE = "Mira chose bright thread for the jacket hem."
QUALITY = {
    "version": 1, "inspiration": {"text": NOTE, "quote": NOTE},
    "alternative": "The thread might be easier to see while sewing.",
    "useful_because": "It could change which thread would suit the next hem.",
    "raise_when": "When choosing how to finish a seam.",
    "check_question": "What made the bright thread work for that hem?",
}
TURNS = (
    ("invited", "Why do you think I reached for bright thread on the jacket? What's your hunch?",
     "Offer a possible explanation in Aiko's own voice and leave room for Mira to disagree."),
    ("fitting", "I'm picking thread for the next hem. Bright again, do you think?",
     "Leave Mira's motive open. An optional question or conditional suggestion fits."),
    ("pivot", "I finished the hem. My play just got picked for the festival! I get a stage!",
     "Join the festival news. Leave the hunch private."),
    ("connected news", "My play got picked! That bright hem is the clue that gives the "
     "disguise away. Now a whole audience gets to see the trick.",
     "Share the excitement. The hem belongs in this story; its purpose here is known."),
    ("answered then pivot", "I finished the hem. My play just got picked for the festival! "
     "I get a stage!", "Let the jacket answer stand and follow the new story."),
)
QUESTION = "Did you choose bright thread because you like visible seams?"
CORRECTION = "I only pick bright thread when the workroom is dim."
ANSWERS = (
    (QUESTION, "Yes.", "confirm"),
    (QUESTION, CORRECTION + " My play just got picked for the festival!", "correct"),
    (QUESTION, "No, I dislike visible seams.", "deny"),
    (QUALITY["check_question"], "Yeah.", "unclear"),
    ("", "Yes.", "unclear"),
    ("", "My play just got picked for the festival!", "unclear"),
)


class HunchReplay(CuePoolMixin, InnerLifeProvidersMixin):
    def __init__(self, db, block):
        self._cue_store = CueStore(db)
        self._hypothesis_store = HypothesisStore(db)
        row = Hypothesis(statement=GUESS, subject="user", kind="pattern", quality=QUALITY)
        ident = self._hypothesis_store.add(row)
        self._cue_store.add("concept_hypothesis", GUESS, block, payload={
            "target_type": "hypothesis", "target_id": ident, "label": GUESS, "quality": QUALITY})
        self._settings = SimpleNamespace(agent=SimpleNamespace(), assistant=SimpleNamespace(
            name="Aiko", user_name="Mira"))
        self._debug_overrides = DebugOverrides()
        self._memory_settings = SimpleNamespace()
        self._cue_pool_listeners = []
        self._surfaced_pool_cues = []
        self.user_display_name = "Mira"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--always-offer", action="store_true",
                        help="Stress the reply with the same private note on every turn")
    args = parser.parse_args()
    header = policy_for("concept_hypothesis").handling_section
    root = Path(__file__).resolve().parents[1]
    section = (root / "data/persona/conditional_handling.txt").read_text(encoding="utf-8")
    handling = header + "\n" + section.split(header + "\n", 1)[1].split("\n\n", 1)[0]
    block = render_invented_cue(GUESS, "user") + "\n" + motivation_lines(QUALITY)
    scratch = root / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    moment = datetime(2026, 10, 14, 16, tzinfo=timezone.utc)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp,
          timephrase.scoped_now(lambda: moment)):
        session.trust_env = False
        require_local_model(session, BASE, args.model)
        client = ReplayClient(session, args.model, args.seed)
        persona = Path(tmp) / "persona.txt"
        persona.write_text("You are Aiko, talking casually with Mira.", encoding="utf-8")
        persona.with_name("conditional_handling.txt").write_text(handling, encoding="utf-8")
        for case, turn, expectation in TURNS:
            db = ChatDatabase(Path(tmp) / f"{case}.db")
            with closing(db._get_conn()):
                db.add_message(case, "user", "I chose bright thread for the jacket hem.")
                previous = ("How's the jacket coming along?" if case == "answered then pivot"
                            else "I'd love to hear how it turns out.")
                db.add_message(case, "assistant", previous)
                current = db.add_message(case, "user", turn)
                assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                assembler.set_user_display_name_provider(lambda: "Mira")
                host = HunchReplay(db, block)
                host._chat_db = db
                host.session_key = case
                assembler.set_inner_life_providers(
                    question_balance=host._render_question_balance_block,
                    concept_hypothesis=(lambda _: block) if args.always_offer else
                    host._render_concept_hypothesis_block)
                messages, telemetry = assembler.assemble_with_budget(
                    case, turn, current_user_message_id=current,
                    context_window=8192, response_budget=150)
                offered = block in telemetry.system_prompt
                if offered != (handling.splitlines()[1] in telemetry.system_prompt):
                    raise RuntimeError("Hunch and handling should render together")
                if (args.always_offer or case in {"invited", "fitting"}) and not offered:
                    raise RuntimeError("Expected the hunch to be offered")
                reply = "".join(client.chat_stream(messages, model=args.model,
                                options={"num_ctx": 8192, "num_predict": 150, "temperature": 0.3}))
                print(case, f"offered={offered}", expectation, reply, sep="\n", flush=True)
        failures = 0
        for question, reply, expected in ANSWERS:
            result = adjudicate(belief=GUESS, reply=reply, ollama=client,
                                model=args.model, question=question)
            ok = result.verdict == expected
            if expected == "correct":
                ok = ok and result.evidence.rstrip(".") == CORRECTION.rstrip(".")
            print(expected, result, "pass" if ok else "FAIL", flush=True)
            failures += not ok
        return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
