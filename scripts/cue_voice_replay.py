"""Fictional, consecutive cue offers. Review wording separately from uptake.

Run on each revision with the same seed. The two tracked prompt excerpts
come from the Git index, never the installed persona or a live session.
"""
import argparse
from datetime import datetime, timedelta, timezone
import subprocess

import requests

from app.core.conversation import initiative_director, wants_ledger
from app.core.infra import timephrase
from app.core.proactive.forward_curiosity_worker import render_question_cue
from app.core.session.cue_pool_mixin import _draft_age_note
from scripts.companion_pattern_replay import BASE, require_local_model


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


def section(file, header, end):
    source = subprocess.check_output(
        ["git", "show", f":data/persona/{file}.txt"], encoding="utf-8")
    return source.split(header, 1)[1].split(end, 1)[0].strip().replace("{user_name}", "Robin")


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
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    with requests.Session() as session:
        session.trust_env = False
        require_local_model(session, BASE, args.model)
        print(args.model, args.seed)
        with timephrase.scoped_now(lambda: datetime(2026, 12, 9, 12, tzinfo=timezone.utc)):
            run(session, args.model, args.seed, args.fresh)
