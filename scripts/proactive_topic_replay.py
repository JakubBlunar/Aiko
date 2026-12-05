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
from app.core.memory.memory_origin import MemoryOrigin
from app.core.proactive.proactive_director import ProactiveDirector
from app.core.rag.rag_store import MemoryRecord, RagHit
from app.core.rag.recall_format import format_block
from app.core.relationship.relationship_axes import (
    RelationshipAxesState, RelationshipAxesStore, proactive_topic_hint, render_axes_block,
)
from app.core.session.context_budget_selector import RelevantContext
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

# Keep the exchange identical across the three ticket cases. Only the
# available recollection changes. Judge the delivered words alongside it.
TICKET = "The clockwork usher in my sketch charges lost buttons admission to the theatre."
TICKET_INVITATION = ("Stay with the usher joke. If you have a ticket story of your own, "
                     "work it in. Otherwise give me the usher's next outrageous rule.")
MARK_QUESTION = ("Do you remember noticing a mark on your ticket? "
                 "Would the clockwork usher check it at the door?")
EXPERIENCES = {
    "held_out": (OWNERSHIP_LINES["held_out"], "", ""),
    "usher": (TICKET, "", TICKET_INVITATION),
    "usher_self": (TICKET, "Aiko once made a ticket from a plum label for her paper theatre.",
                   TICKET_INVITATION),
    "usher_other": (TICKET, "Mira once made a ticket from a plum label for her paper theatre.",
                    TICKET_INVITATION),
    "ticket_callback": (TICKET, "Aiko once made a ticket from a plum label for her paper theatre.",
                        "What was that ticket you made for your theatre? "
                        "Would my clockwork usher let you in with it?"),
    "ticket_unknown": (TICKET, "", "What was that ticket you made for your theatre? "
                       "Would my clockwork usher let you in with it?"),
    "ticket_mark": (TICKET, "Aiko spotted ink on her own ticket.", MARK_QUESTION),
    "ticket_mark_other": (TICKET, "Mira spotted ink on her own ticket.", MARK_QUESTION),
}


class SourceReviewModel(ReplayModel):
    def chat_json(self, messages, **kwargs):
        self.offered_context = "\n".join(m["content"] for m in messages if m["role"] == "system")
        return super().chat_json(messages, **kwargs)


def replay(root, persona, client, mode, situation, baseline, *, experiences=False):
    session = "mira:porch"
    db = ChatDatabase(root / f"{mode}-{situation}.db")
    with closing(db._get_conn()):
        last = ("I'd like to leave the crow joke there. Let's stay with the window box."
                if situation == "set_aside" else "Those are my two bits of news from the porch.")
        history = HISTORY
        source = OWNERSHIP_LINES.get(situation)
        memory = ""
        if experiences:
            source, memory, invitation = EXPERIENCES[situation]
            last = invitation or last
        if source:
            response = ("A bold move from the inspector." if situation == "held_out"
                        else "A bold new tax from the mayor.")
            if source == TICKET:
                response = "That usher takes the dress code seriously."
            history = [*HISTORY[:2], ("user", "Our running joke has a new chapter too. "
                                       + source), ("assistant", response)]
        for role, text in [*history, ("user", last)]:
            db.add_message(session, role, text)
        store = RelationshipAxesStore(db)
        state = (RelationshipAxesState("mira", comfort=-0.9) if situation == "uneasy"
                 else RelationshipAxesState("mira", humor=0.9))
        store.save(state)
        prompt = PromptAssembler(db, persona_path=persona)
        if memory:
            subject = "user" if situation.endswith("_other") else "aiko"
            row = MemoryRecord("1", memory, "self" if subject == "aiko" else "event",
                               0.8, None, None, "2026-06-02", None, 1)
            hit = RagHit("memory", 1.0, row, memory_origin=MemoryOrigin(
                subject, "declaration", "replay"))
            region = format_block([hit], user_display_name="Mira")
            prompt.set_relevant_context_provider(lambda **_: RelevantContext(text=region))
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
            if memory and memory not in client.offered_context:
                raise AssertionError(f"Missing memory in the model's actual prompt: {memory}")
            choice = {}
            if delivered and not baseline:
                choice = json.loads(client.responses[-1][0])
            return {"source": source, "memory": memory, "topic": choice.get("topic"),
                    **({"draft": choice.get("reply"), "quote": choice.get("source"),
                        "aside": choice.get("aside")} if experiences else {}),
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
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ownership", action="store_true",
                        help="Print source/reply pairs for human ownership review")
    group.add_argument("--experiences", action="store_true",
                       help="Compare imaginative play with self, other and absent recollections")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as directory:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        review_sources = args.ownership or args.experiences
        client = (SourceReviewModel if review_sources else ReplayClient)(session, MODEL, args.seed)
        root = Path(directory)
        persona = root / "persona.txt"
        persona.write_text("You are Aiko. Talk naturally with {user_name}.", encoding="utf-8")
        with timephrase.scoped_now(lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc)):
            situations = OWNERSHIP_LINES if args.ownership else ("playful", "uneasy", "set_aside")
            if args.experiences:
                situations = EXPERIENCES
            cases = {
                f"{mode}_{situation}": replay(root, persona, client, mode, situation, args.baseline,
                                             experiences=args.experiences)
                for mode in ("typed", "voice") for situation in situations
            }
    print(json.dumps({"model": MODEL, "seed": args.seed, "baseline": args.baseline, "cases": cases},
                     indent=2))
    check = "delivered" if review_sources else "passes"
    return 0 if all(case[check] for case in cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
