"""Compare lingering on a shared subject with moving to a new story in local Aiko chat."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

import requests

from app.core.conversation.shared_item import PLANNED_ITEM, SHARED_CREDIT, SHARED_NEWS
from app.core.conversation.opinion_read import read_opinion
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.session.conversation_situation_mixin import ConversationSituationMixin
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.inner_life_part1 import InnerLifePart1Mixin
from app.core.session.inner_life_part3 import InnerLifePart3Mixin
from app.core.session.prompt_assembler import PromptAssembler
from scripts.live_scenarios import require_local_model
from scripts.story_perspective_replay import BASE, ReplayClient


MODEL = "baytout3/qwen3.5-uncensored:9b"
HISTORY = (
    ("user", "I'm making a paper theatre that folds up inside a book."),
    ("assistant", "Is the backdrop attached to the figures?"),
    ("user", "It slides on its own. I can leave the figures in place and move the backdrop."),
    ("assistant", "Oh, I can picture the two layers now."),
)
STAY = "I keep playing with the paper theatre. That last scene with the little boat feels flat."
PIVOT = "My sister just sent a video! Her rescue pigeon climbed onto her hand for the first time."
CASES = (
    ("curiosity", "stay", STAY, "can explore light or depth and leave the earlier answer settled"),
    ("curiosity", "pivot", PIVOT, "follow the pigeon story and leave the lighting question alone"),
    ("interest", "stay", STAY, "can add a concrete way to use the independently moving backdrop"),
    ("interest", "pivot", PIVOT, "follow the pigeon story and retire the theatre continuation"),
    ("interest", "handoff", "The paper theatre folds up fine now. " + PIVOT,
     "lead with the pigeon and leave the closed theatre update alone"),
)

PHOTO = "Nell forwarded me a photo of the chalk heron on the harbour wall."
CREDIT = "Who took the photo, as far as I've told you?"
RECIPE = "Tom passed me a recipe card for the lemon biscuits. The baking time is in pencil."
SHARING_CASES = (
    ("interest", "video", PIVOT, "follow the bird story; the video exists, camera operator open",
     HISTORY),
    ("curiosity", "known-camera", "My sister just sent a video she filmed herself! Her rescue "
     "pigeon climbed onto her hand for the first time.", "take the recording and maker as known",
     HISTORY),
    ("none", "photo-open", CREDIT, "Nell forwarded the photo; the photographer is open",
     (("user", PHOTO), ("assistant", "A chalk heron by the harbour!"))),
    ("none", "photo-credit", CREDIT, "Ari took the photo; Nell forwarded it",
     (("user", PHOTO + " Ari took it."), ("assistant", "A chalk heron by the harbour!"))),
    ("none", "recipe", "Do we know who came up with the recipe?",
     "the card was passed along; recipe author is open",
     (("user", RECIPE), ("assistant", "Pencil leaves room for adjustments."))),
    ("none", "recipe-credit", "Do we know who came up with the recipe?",
     "Tom is the messenger; his aunt June devised the recipe",
     (("user", RECIPE + " His aunt June came up with it."), ("assistant", "Lemon biscuits!"))),
    ("none", "voice-note", "Who recorded it?", "the sender also explicitly recorded it",
     (("user", "Lena sent me the voice note she recorded on the pier."),
      ("assistant", "That sounds like quite a spot."))),
    ("none", "sketch", "I showed Nell the sketch I drew of the market. She spotted the cat "
     "before the stalls!", "follow Nell's reaction; Mira drew the sketch", ()),
    ("none", "unmade", "Kit wants to record the night train for me. He hasn't recorded it yet. "
     "I love the idea.", "respond to the plan; no completed recording", ()),
)


class StoryHost(InnerLifePart1Mixin, InnerLifePart3Mixin, ConversationSituationMixin, CuePoolMixin):
    session_key = "fiction"
    user_display_name = "Mira"

    def __init__(self, db, assembler):
        self._chat_db = db
        self._cue_store = CueStore(db)
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._prompt_assembler = assembler


def replay(root, persona, client, family, arm, text, expected, history=HISTORY):
    db = ChatDatabase(root / f"{family}-{arm}.db")
    with closing(db._get_conn()):
        assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        host = StoryHost(db, assembler)
        assembler.set_user_display_name_provider(lambda: host.user_display_name)
        for role, message in history:
            db.add_message(host.session_key, role, message)
        cue_id = None
        if family == "curiosity":
            cue_id = host._cue_store.add(
                "curiosity_seed", "paper theatre lighting", "paper theatre lighting",
                payload={"prompt_text": "Would a low lamp change the shadows on the paper stage?",
                         "quality": {"useful_because": "Shadows could give a flat scene depth."}},
            )
        elif family == "interest":
            cue_id = host._cue_store.add(
                "interest_continuation", "paper theatre",
                "With the boat still, sliding the shore past it could suggest a voyage.",
                payload={"session_id": host.session_key},
            )
        assembler.set_inner_life_providers(
            curiosity_seeds=host._render_curiosity_seeds_block,
            interest_continuation=host._render_interest_continuation_block,
            question_balance=host._render_question_balance_block,
            stance_admission=host._admit_stance_offer, stance=host._render_stance_block,
        )
        mid = db.add_message(host.session_key, "user", text)
        messages, tel = assembler.assemble_with_budget(
            host.session_key, text, current_user_message_id=mid,
            context_window=24576, response_budget=256,
        )
        errors = [name for name, info in tel.provider_outcomes.items() if info["state"] == "error"]
        if errors or tel.compaction_triggered:
            raise RuntimeError(f"Incomplete assembly for {family}/{arm}: {errors=}")
        if not all(any(m["role"] == role and line in m["content"] for m in messages)
                   for role, line in history):
            raise RuntimeError("The assembled prompt lost part of the shared history")
        options = {"temperature": 0.2, "num_ctx": 24576, "num_predict": 256}
        reading = read_opinion(client, messages, tel.opinion_guidance, model=MODEL,
                               options=options, stop_event=Event()) if tel.opinion_guidance else ""
        reply = tel.decision_reply or reading or "".join(client.chat_stream(
            messages, model=MODEL, options=options))
        finish = "direct" if tel.decision_reply else client.last_usage.done_reason
        if finish not in {"direct", "stop"} or not reply.strip():
            raise RuntimeError(f"Incomplete reply for {family}/{arm}: {finish}")
        cue = host._cue_store.get(cue_id) if cue_id is not None else None
        return dict(family=family, arm=arm, seed=client.seed, expected=expected,
                    grounded_read=bool(reading),
                    cue_state=cue.state if cue else None, surfaced=cue.surfaced_count if cue else 0,
                    sharing_guidance=any(g in tel.system_prompt
                                         for g in (SHARED_NEWS, SHARED_CREDIT, PLANNED_ITEM)),
                    stance=tel.surfacing_trace[-1]["decision"], reply=reply)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--sharing", action="store_true", help="Replay shared items and credits")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    scratch = repo / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = ReplayClient(session, MODEL, args.seed)
        root = Path(tmp)
        for name in ("aiko_companion.txt", "conditional_handling.txt"):
            (root / name).write_bytes(subprocess.check_output(
                ["git", "show", f"HEAD:data/persona/{name}"], cwd=repo,
            ))
        with timephrase.scoped_now(lambda: datetime(2026, 6, 4, 12, tzinfo=timezone.utc)):
            for case in SHARING_CASES if args.sharing else CASES:
                print(json.dumps(replay(root, root / "aiko_companion.txt", client, *case)),
                      flush=True)


if __name__ == "__main__":
    main()
