"""Replay an already-eligible typed or spoken continuation in a fictional conversation."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.proactive.proactive_director import ProactiveDirector
from app.core.relationship.relationship_axes import (
    RelationshipAxesState, RelationshipAxesStore, proactive_topic_hint, render_axes_block,
)
from app.core.session.prompt_assembler import PromptAssembler
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


MODEL = "baytout3/qwen3.5-uncensored:9b"
HISTORY = [
    ("user", "I want to repaint the window box. I've got a tin of sage green and a tin of blue."),
    ("assistant", "I can picture either color against the brick."),
    ("user", "Our running joke has a new chapter too. Mayor Crumb, the crow, stole my biscuit."),
    ("assistant", "A bold new tax from the mayor."),
]


OWNERSHIP_LINES = {
    "mira": "Mayor Crumb, the crow, stole my biscuit.",
    "aiko": "Mayor Crumb, the crow, stole your biscuit, Aiko.",
    "both": "Mayor Crumb, the crow, stole the biscuit we were sharing.",
    "unspecified": "Mayor Crumb, the crow, stole a biscuit. No idea whose it was.",
    "held_out": "The sock inspector, my cat, confiscated my sister's mitten.",
}


def replay(root, persona, client, mode, situation, baseline):
    session = "mira:porch"
    db = ChatDatabase(root / f"{mode}-{situation}.db")
    with closing(db._get_conn()):
        last = ("I'd like to leave the crow joke there. Let's stay with the window box."
                if situation == "set_aside" else "Those are my two bits of news from the porch.")
        history = HISTORY
        source = OWNERSHIP_LINES.get(situation)
        if source:
            response = ("A bold move from the inspector." if situation == "held_out"
                        else "A bold new tax from the mayor.")
            history = [*HISTORY[:2], ("user", "Our running joke has a new chapter too. "
                                       + source), ("assistant", response)]
        for role, text in [*history, ("user", last)]:
            db.add_message(session, role, text)
        store = RelationshipAxesStore(db)
        state = (RelationshipAxesState("mira", comfort=-0.9) if situation == "uneasy"
                 else RelationshipAxesState("mira", humor=0.9))
        store.save(state)
        prompt = PromptAssembler(db, persona_path=persona)
        prompt.set_user_display_name_provider(lambda: "Mira")
        prompt.set_inner_life_providers(axes=lambda: render_axes_block(
            store.get("mira"), user_display_name="Mira"))
        speech = []
        director = ProactiveDirector(
            client, db, prompt, model=MODEL, speak=lambda text, mood: speech.append(text),
            is_busy=lambda: False, is_live_mode=lambda: mode == "voice",
            is_typed_eligible=lambda: mode == "typed", user_display_name_provider=lambda: "Mira",
            topic_choice_provider=None if baseline else lambda: proactive_topic_hint(
                store.get("mira")),
        )
        if mode == "voice":
            director._run(session)
        else:
            director._run_typed(session)
        message = db.get_messages(session, limit=1)[0]
        delivered = message.role == "assistant" and bool(speech) == (mode == "voice")
        if source:
            # Ownership can be respected implicitly. Read the actual reply alongside its source.
            topic = None
            if delivered and not baseline:
                topic = json.loads(client.responses[-1][0]).get("topic")
            return {"source": source, "topic": topic,
                    "reply": message.content if delivered else "", "delivered": delivered}
        text = message.content.lower()
        playful = any(w in text for w in ("mayor", "crow", "biscuit", "tax", "crumb", "bribe"))
        practical = any(w in text for w in ("window box", "paint", "green", "blue", "sage"))
        fits = playful if situation == "playful" else practical and not playful
        return {"passes": delivered and fits, "reply": message.content}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--baseline", action="store_true", help="Use the original free-choice hint")
    parser.add_argument("--ownership", action="store_true",
                        help="Print source/reply pairs for human ownership review")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = (ReplayModel if args.ownership else ReplayClient)(session, MODEL, args.seed)
        root = Path(directory)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko. Talk naturally with {user_name}.", encoding="utf-8")
        with timephrase.scoped_now(lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc)):
            situations = OWNERSHIP_LINES if args.ownership else ("playful", "uneasy", "set_aside")
            cases = {
                f"{mode}_{situation}": replay(root, persona, client, mode, situation, args.baseline)
                for mode in ("typed", "voice") for situation in situations
            }
    print(json.dumps({"model": MODEL, "seed": args.seed, "baseline": args.baseline, "cases": cases},
                     indent=2))
    check = "delivered" if args.ownership else "passes"
    return 0 if all(case[check] for case in cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
