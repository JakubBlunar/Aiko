"""Compare lingering on a shared subject with moving to a new story in local Aiko chat."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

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


class StoryHost(InnerLifePart1Mixin, InnerLifePart3Mixin, ConversationSituationMixin, CuePoolMixin):
    session_key = "fiction"
    user_display_name = "Mira"

    def __init__(self, db, assembler):
        self._chat_db = db
        self._cue_store = CueStore(db)
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._prompt_assembler = assembler


def replay(root, persona, client, family, arm, text, expected):
    db = ChatDatabase(root / f"{family}-{arm}.db")
    with closing(db._get_conn()):
        assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        host = StoryHost(db, assembler)
        assembler.set_user_display_name_provider(lambda: host.user_display_name)
        for role, message in HISTORY:
            db.add_message(host.session_key, role, message)
        if family == "curiosity":
            cue_id = host._cue_store.add(
                "curiosity_seed", "paper theatre lighting", "paper theatre lighting",
                payload={"prompt_text": "Would a low lamp change the shadows on the paper stage?",
                         "quality": {"useful_because": "Shadows could give a flat scene depth."}},
            )
        else:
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
                   for role, line in HISTORY):
            raise RuntimeError("The assembled prompt lost part of the shared history")
        reply = tel.decision_reply or "".join(client.chat_stream(
            messages, model=MODEL,
            options={"temperature": 0.2, "num_ctx": 24576, "num_predict": 256},
        ))
        finish = "direct" if tel.decision_reply else client.last_usage.done_reason
        if finish not in {"direct", "stop"} or not reply.strip():
            raise RuntimeError(f"Incomplete reply for {family}/{arm}: {finish}")
        cue = host._cue_store.get(cue_id)
        return dict(family=family, arm=arm, seed=client.seed, expected=expected,
                    cue_state=cue.state, surfaced=cue.surfaced_count,
                    stance=tel.surfacing_trace[-1]["decision"], reply=reply)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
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
            for case in CASES:
                print(json.dumps(replay(root, root / "aiko_companion.txt", client, *case)),
                      flush=True)


if __name__ == "__main__":
    main()
