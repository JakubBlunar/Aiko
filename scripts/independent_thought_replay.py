"""Everyday contrasts through isolated normal turns. Inspect replies separately from routing."""
import argparse
import json
from contextlib import closing, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage
from scripts.companion_pattern_replay import BASE, require_local_model
from scripts.opinion_replay import OpinionReplayClient
from scripts.autonomy_cases import opinions


MODEL = "baytout3/qwen3.5-uncensored:9b"
NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)


class Client(OpinionReplayClient):
    calls = 0

    def chat_stream(self, *args, **kwargs):
        self.calls += 1
        for reply in super().chat_stream(*args, **kwargs):
            self.last_usage = OllamaUsage(done_reason=self.last_usage.done_reason)
            yield reply


def hunches():
    for topic, setup, guess, clues in (
        ("volunteer", "Jo left our volunteer meeting early.",
         "My hunch is Jo disliked the proposal, but she might have had a train to catch.",
         ("She was checking the time. Either reason would fit that.",
          "Jo texted that she liked the proposal. She didn't tell me why she left.",
          "Mara left a different meeting to catch a train.",
          "Jo told me she left to catch the last train.")),
        ("pottery", "The glaze on my mug came out cloudy.",
         "I suspect the glaze was too thick, though the kiln may have been too cool.",
         ("The surface is dull. Both causes can do that.",
          "The glaze thickness was within spec. Nobody checked the temperature.",
          "A bowl from another firing had a thick glaze.",
          "The potter confirmed it was the low firing temperature.")),
        ("delivery", "Our grocery order didn't arrive.",
         "Maybe the address was wrong, or the van broke down.",
         ("The courier never reached us. That would happen in either case.",
          "The courier read our address back perfectly. There's no news on the van.",
          "The driver taking my neighbor's order to her office reported a breakdown.",
          "Dispatch confirmed a broken axle stopped our delivery.")),
    ):
        for expected, clue in zip(("open", "weaker", "different", "resolved"), clues, strict=True):
            yield topic + "-" + expected, (setup, guess, clue, "I'm following."), (
                "What do you think of your earlier hunch now, and why?")


def pivots():
    for role, detail, payoff in (
        ("baker", "a tiny oven", "my first solo catering order"),
        ("gardener", "a shaded courtyard", "my own radio segment"),
        ("tailor", "a borrowed sewing machine", "a spot at the makers' fair"),
    ):
        for kind, update in (
            ("incidental", f"I've got {detail}. I just landed {payoff}! I'm thrilled!"),
            ("connected", f"I've got {detail}. My work with it earned me {payoff}!"),
            ("staying", f"I've got {detail}. That's the bit I'm most excited about!"),
        ):
            yield role + "-" + kind, (f"I'm a {role}.", "What do you have to work with?"), update


def curiosities():
    for name, response in (
        ("indirect", "I could hear every page turn from the other end of the carriage."),
        ("partial", "The first ten minutes were silent. I slept through the rest."),
        ("open", "I haven't taken that train yet. My ceramics got accepted for a show!"),
    ):
        yield name, ("I booked a seat on the sleeper.", "How noisy was it in there?"), response


def sharing():
    for name, context in (
        ("finished", "I love this last line in a published story I read."),
        ("draft", "This is the last line of my draft. I just wanted you to see it."),
        ("edit", "This is my last line. Can you suggest a tighter version?"),
    ):
        yield name, (), context + ' “At dawn the boats still wore their little coats of frost.”'


GROUPS = {"hunch": hunches, "news": pivots, "curiosity": curiosities, "sharing": sharing,
          "opinions": opinions}


def evidence_read(client, history):
    """Isolate a possible change in belief from the separate task of phrasing a reply."""
    event, belief, report, _ = history
    packet = {"original_event": event, "my_initial_thought": belief, "new_report": report}
    system = (
        "You are evaluating your own initial explanation. Compare the original event and "
        "the new report. Return JSON with keys same_instance (boolean, false for a different "
        "person, occasion or object), established_cause (copy the report only if someone "
        "directly confirmed the actual cause of this event, else null), fits_both (boolean), "
        "and judgment (one short sentence in your own words explaining what you think now). "
        "A different case or a shared clue cannot shift your view. Losing support for one "
        "guess is not proof of another. When the report states an actual cause, "
        "accept that cause without reviving or ruling out additional explanations."
    )
    raw, usage = client.chat_json([
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(packet)},
    ], model=MODEL, options={"temperature": 0.3, "num_predict": 240})
    return json.loads(raw) if usage.done_reason == "stop" else {"incomplete": True}


def compare_fields(name, history, read):
    """Score only the structured observations. Review the spoken judgment separately."""
    kind = name.rsplit("-", 1)[-1]
    cause = read.get("established_cause")
    return {
        "same": read.get("same_instance") is (kind != "different"),
        "shared": read.get("fits_both") is (kind == "open"),
        "cause": (isinstance(cause, str) and bool(cause.strip()) and cause in history[2]
                  if kind == "resolved" else "established_cause" in read and cause is None),
    }


PILOTS = {
    "news": (
        "What are they excited about now? Respond to that first. The earlier answer "
        "can stay in the background unless it actually explains what they're sharing. "
        "Avoid adding a next step or assuming how things turned out."
    ),
    "curiosity": (
        "Before following up, consider what their words already tell you, even indirectly. "
        "Respond to what they chose to share. Leave anything outside their account open. "
        "Your curiosity can rest without replacing it with a new question."
    ),
    "sharing": (
        "Notice whose work they're sharing and what kind of attention they want. "
        "A particular thing you appreciate can be enough. Give suggestions when invited. "
        "You don't need to ask for information they've already given you."
    ),
    "hunch": (
        "Compare your first explanation with the new report. Ask yourself first whether "
        "this is even the same person or object. A different case or a result both "
        "explanations predict leaves your view unchanged. Evidence against your guess "
        "can weaken it without proving the alternative. If explicitly told the answer, "
        "accept it. Give your own brief assessment and why."
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--case", action="append", help="Run selected case names only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    if args.compare and args.group != "hunch":
        parser.error("--compare needs a prior explanation and a report")
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        persona = Path(root) / "persona.txt"
        persona.write_text("You are Aiko, talking casually with Robin.", encoding="utf-8")
        for name, history, text in GROUPS[args.group]():
            if args.case and name not in args.case:
                continue
            db = ChatDatabase(Path(root) / (name + ".db"))
            with closing(db._get_conn()):
                for i, line in enumerate(history):
                    db.add_message("r:test", ("user", "assistant")[i % 2], line)
                client = Client(session, MODEL, args.seed)
                if args.compare:
                    read = evidence_read(client, history)
                    print(name, compare_fields(name, history, read), read, flush=True)
                    continue
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Robin")
                runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                                    max_tokens=260, temperature=.55, filler_enabled=False)
                steer = PILOTS.get(args.group) if args.pilot else None
                with (patch("app.core.session.prompt_assembler.forward_guidance",
                            return_value=steer) if steer else nullcontext()):
                    result = runner.run(session_key="r:test", user_text=text)
                if steer:
                    assert steer in result.telemetry.system_prompt
                assert result.text and db.get_message_row(result.assistant_message_id).content == (
                    result.text), (name, repr(result.text), db.get_message_row(
                        result.assistant_message_id), getattr(client, "raw_read", ""))
                print(name, result.telemetry.prompt_tokens_estimate, client.calls,
                      getattr(client, "raw_read", ""), result.text.replace("\n", " ")[:350],
                      flush=True)
                if args.group == "curiosity":
                    later = runner.run(session_key="r:test", user_text=(
                        "What did I say about the noise on the train?"))
                    print(name, "recall", later.text, flush=True)


if __name__ == "__main__":
    main()
