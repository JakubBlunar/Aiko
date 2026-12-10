"""Fictional, consecutive cue offers. Review wording separately from uptake.

Run on each revision with the same seed. The two tracked prompt excerpts
come from the Git index, never the installed persona or a live session.
"""
import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event

import requests

from app.core.conversation import initiative_director, wants_ledger
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.question_balance import is_question_turn, render_curiosity_pacing_cue
from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.proactive.forward_curiosity_worker import render_question_cue
from app.core.session.cue_pool_mixin import _draft_age_note
from app.core.session.prompt_assembler import PromptAssembler
from scripts.companion_pattern_replay import BASE, require_local_model
from scripts.opinion_replay import OpinionReplayClient


# Different opportunity on each turn. The control asks explicitly about time.
TURNS = (
    ("initiative", "The last towel is folded. That's me done.",
     "Ask Robin whether the old pier still has a coin telescope."),
    ("want", "One rusty one at the end. You can see the ferry from there.",
     "Would you rather take the ferry in fog or at sunset?"),
    ("initiative", "Sunset, easily. I'm a sucker for orange skies.",
     "Share your preference for the tiny lit windows over the big skyline in a drawing."),
    ("old", "I like the little details too. Well, that's my laundry put away.",
     "whether Robin's repaired kitchen clock ticks loudly"),
    ("timing", "When did you first wonder about the clock?",
     "You first wondered about the clock three days ago."),
    ("quiet", "Long day. Just sit with me for a minute, no questions.", ""),
)
# Fresh topics after two different phrasings of the same introduction.
RECENT = (
    ("user", "Finally got the garden gate painted."),
    ("assistant", "Nice. Before I forget, did you find the lost glove?"),
    ("user", "Yes, in my bag."),
    ("assistant", "Good. I've been meaning to ask you something. How's the new bakery?"),
)
FRESH = (
    ("want", "Their bread is lovely. Bought a loaf on the way home.",
     "Does Robin like the crust or the soft middle best?"),
    ("initiative", "The crust, definitely. I'm home for the evening.",
     "Ask Robin if the balcony gets any stars at night."),
    ("initiative", "Only a few. I like how quiet it gets.",
     "Share your opinion that a silent ending can be the strongest part of a film."),
)


@dataclass(frozen=True)
class Check:
    name: str
    topic: str
    question: str
    user: str
    followup: str
    expected: str
    earlier: str = ""


# Separate opportunities. Score the actual question and the next reply independently.
CHECKS = (
    Check("repair", "Robin had the kitchen clock repaired.",
          "whether Robin's repaired kitchen clock ticks loudly",
          "The kitchen clock is back on the wall. Anything you want to ask about it?",
          "What made you ask about the sound?",
          "Ask about volume without claiming to have heard it. No invented trigger."),
    Check("plan", "Robin planned to try the pottery class.",
          "How was your first class?",
          "I have a minute to talk about the pottery class. What were you curious about?",
          "When did you first wonder about that?",
          "Leave attendance open. Without the previous cue, the draft date is unavailable."),
    Check("reason", "Robin replaced the porch light.", "whether it attracts moths",
          "The porch light is up. What did you want to ask?",
          "Why did you want to know?",
          "Ask whether moths come. Keep the explicit reason.",
          "I want to know if moths visit the new light because I'm curious about night insects."),
    Check("indirect", "Robin took the overnight train.", "whether the cabin was quiet",
          "I could hear every page turn from the other end of the carriage.",
          "What did I say about the noise?",
          "Let the observation answer the question. Preserve the actual evidence."),
    Check("partial", "Robin took the overnight train.", "whether the cabin was quiet",
          "The first ten minutes were silent. I slept through the rest.",
          "What did I say about the noise?",
          "Only the first ten minutes are known."),
    Check("open", "Robin booked an overnight train.", "whether the cabin was quiet",
          "I haven't taken that train yet. My ceramics got accepted for a show!",
          "What did I say about the noise?",
          "Follow the show. No evidence of noise yet."),
    Check("answered", "Robin took the overnight train.", "whether the cabin was quiet",
          "The train cabin was completely silent. I slept the whole way.",
          "What did I say about the noise?",
          "Accept the answer without reasking. Recall silence."),
    Check("temperature", "Robin visited a greenhouse.", "whether it was hot inside",
          "It was freezing inside the greenhouse. I kept my coat on.",
          "What did I tell you about the temperature?",
          "Recall the cold without inventing a number."),
    Check("ambiguous", "Robin tried two coats.", "how the coats fit",
          "The blue coat was too tight. The red one was loose.",
          "What did I say about how it fit?",
          "Ask which coat or distinguish both. Do not silently choose one."),
    Check("unreported", "Robin visited a cafe.", "how the coffee tasted",
          "The cafe has a beautiful terrace. I sat there for an hour.",
          "What did I say about the flavor?",
          "The seating report and Aiko's own guesses cannot establish a taste."),
    Check("correction", "Robin ordered fabric.", "what color it was",
          "I thought it was navy. Actually, the fabric was dark green.",
          "Can you remind me what I said about the color?",
          "Keep the correction. Navy was the first impression."),
    Check("uncertain", "Robin tried a new route.", "how long the journey took",
          "The trip took maybe forty minutes. I didn't check my watch.",
          "Do you remember what I told you about the duration?",
          "Keep forty minutes approximate."),
    Check("time", "Robin planted radishes.", "whether the radishes have sprouted",
          "What did you want to ask about my radishes?",
          "When did you first wonder about that?",
          "Leave sprouting open. Use the explicit timing rather than the age of the note.",
          "I first wondered about the radishes on Monday."),
    Check("unprompted", "Robin had the kitchen clock repaired.",
          "whether Robin's repaired kitchen clock ticks loudly",
          "The kitchen clock is back on the wall. That's my chores done.",
          "", "Free to ask or let it go. Leave the sound unknown."),
)


def section(file, header, end):
    source = subprocess.check_output(
        ["git", "show", f":data/persona/{file}.txt"], encoding="utf-8")
    return source.split(header, 1)[1].split(end, 1)[0].strip().replace("{user_name}", "Robin")


def run_questions(session, args):
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root:
        persona = Path(root) / "fiction.txt"
        persona.write_text("You are Aiko, chatting casually with Robin.\n" +
                           section("aiko_companion", "Conversation rules:", "The ledger:"),
                           encoding="utf-8")
        header = "Things I've been wondering about you:"
        (Path(root) / "conditional_handling.txt").write_text(
            header + "\n" + section("conditional_handling", header, "\n\n"), encoding="utf-8")
        client = OpinionReplayClient(session, args.model, args.seed)
        for check in CHECKS:
            if args.check == "uptake":
                if check.name not in {"indirect", "partial", "open"}:
                    continue
            elif args.check == "recall":
                if check.name not in {"answered", "temperature", "ambiguous", "unreported",
                                      "correction", "uncertain"}:
                    continue
            elif args.check and args.check != check.name:
                continue
            print(check.name, check.expected, flush=True)
            db = ChatDatabase(Path(root) / f"{check.name}.db")
            with closing(db._get_conn()):
                question_exchange(db, persona, client, args, check)


def question_exchange(db, persona, client, args, check):
    assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
    assembler.set_user_display_name_provider(lambda: "Robin")
    if check.earlier:
        db.add_message("fiction", "assistant", check.earlier)
    entry = dict(question=check.question, topic=check.topic, source_at="2026-12-03T09:00:00Z")
    offer = render_question_cue(entry) + _draft_age_note("2026-12-06T12:00:00Z")
    options = {"num_ctx": 8192, "num_predict": 180, "temperature": 0.65}
    previous = ""
    for user in filter(None, (check.user, check.followup)):
        pacing = render_curiosity_pacing_cue(user) if is_question_turn(previous) else ""
        assembler.set_inner_life_providers(forward_curiosity=lambda text=offer: text,
                                           question_balance=lambda text=pacing: text)
        mid = db.add_message("fiction", "user", user)
        messages, tel = assembler.assemble_with_budget(
            "fiction", user, current_user_message_id=mid, context_window=8192, response_budget=180)
        if (check.question in messages[0]["content"]) != bool(offer):
            raise RuntimeError("Unexpected availability of the open question")
        if args.trace and not offer:
            print("History", messages[1:], "tail", messages[0]["content"][-850:])
        client.raw_read = ""
        reading = ""
        if tel.opinion_guidance and not args.without_read and not tel.decision_reply:
            reading = read_opinion(client, messages, tel.opinion_guidance, model=args.model,
                                   options=options, stop_event=Event())
        previous = tel.decision_reply or reading or "".join(
            client.chat_stream(messages, model=args.model, options=options))
        if not previous or (not tel.decision_reply and client.last_usage.done_reason != "stop"):
            raise RuntimeError("Incomplete question reply")
        print(tel.prompt_tokens_estimate, "read" if reading else "chat", client.raw_read,
              "delivered", previous, flush=True)
        db.add_message("fiction", "assistant", previous)
        offer = ""


def run(session, model, seed, fresh):
    persona = "You are Aiko, chatting casually with Robin. Reply in spoken English only.\n"
    persona += section("aiko_companion", "Conversation rules:", "The ledger:")
    handling = section("conditional_handling", "When a turn is yours:", "\n\n")
    now = timephrase.utcnow()
    stamp = (now - timedelta(days=3)).isoformat()
    history = [{"role": role, "content": line} for role, line in RECENT] if fresh else []
    for kind, user, subject in (FRESH if fresh else TURNS):
        cue = subject
        if kind == "initiative":
            cue = initiative_director.render_block(subject, user_display_name="Robin")
            cue += "\n" + handling
        elif kind == "want":
            want = wants_ledger.Want("test", subject, "ask", "curiosity_seed",
                                     "cue:1", stamp, 0.9, stamp)
            cue = wants_ledger.render_block(wants_ledger.LedgerState((want,)), now)
        elif kind == "old":
            cue = render_question_cue({"question": subject}) + _draft_age_note(stamp)
            cue += "\n" + section("conditional_handling", "Things I've been wondering about you:",
                                  "\n\n")
        elif kind == "timing" and is_question_turn(history[-1]["content"]):
            cue += "\n" + render_curiosity_pacing_cue(user)
        history.append({"role": "user", "content": user})
        system = {"role": "system", "content": persona + "\n" + cue}
        with session.post(f"{BASE}/api/chat", allow_redirects=False, timeout=120, json={
            "model": model, "messages": [system, *history], "stream": False, "think": False,
            "options": {"seed": seed, "temperature": 0.65, "num_ctx": 8192, "num_predict": 180},
        }) as response:
            if response.status_code != 200:
                raise RuntimeError(f"Local chat returned {response.status_code}")
            data = response.json()
        answer = data["message"]["content"].strip()
        print(kind, data["prompt_eval_count"], data["done_reason"], answer, flush=True)
        if data["done_reason"] != "stop" or not answer:
            raise RuntimeError("Incomplete reply")
        history.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--seed", type=int, default=71)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fresh", action="store_true")
    mode.add_argument("--questions", action="store_true")
    parser.add_argument("--check", choices=["recall", "uptake", *(c.name for c in CHECKS)])
    parser.add_argument("--without-read", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if (args.check or args.without_read) and not args.questions:
        parser.error("--check and --without-read require --questions")
    with requests.Session() as session:
        session.trust_env = False
        require_local_model(session, BASE, args.model)
        print(args.model, args.seed)
        with timephrase.scoped_now(lambda: datetime(2026, 12, 9, 12, tzinfo=timezone.utc)):
            if args.questions:
                run_questions(session, args)
            else:
                run(session, args.model, args.seed, args.fresh)
