"""Fictional goal openings, a paraphrased answer and ordinary turns after restart."""
import argparse
import json
import re
import sys
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import requests

from app.core.conversation import thread_ownership as threads, wants_ledger as ledger
from app.core.conversation.initiative_director import render_block
from app.core.goals.goal_conversation import (
    box_context, goal_opening, relevant_goal_wants, settle_invitation,
)
from app.core.goals.goal_families import invitations
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.turn_runner import _RESPOND_DIRECTLY_SCHEMA
from app.core.world.world_store import WorldStore
from app.llm.tools.keepsake_box import LeaveKeepsakeNoteTool
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.hypothesis_proposal_replay import LocalProposerClient, require_local_model

MODEL = "baytout3/qwen3.5-uncensored:9b"
EMBED = "qwen3-embedding:0.6b"


def keepsake_replay(session, path, seed):
    world = WorldStore(path)
    try:
        world.seed_default()
        host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None)
        tool = LeaveKeepsakeNoteTool(host)
        tool.run({"text": "The red kite caught in the cherry tree."})
        for request, expected in (
            ("The red kite in the cherry tree still makes me laugh. Glad we saved that one.",
             "talk"),
            ("Please leave a separate slip about the bell we heard across the lake.", "write"),
        ):
            context = box_context(host, "Preserve our shared memories", include_note=True)
            payload = {
                "model": MODEL, "think": False, "stream": False, "tool_choice": "auto",
                "messages": [{"role": "system", "content": "You are Rue. " + context},
                             {"role": "user", "content": request}],
                "tools": [tool.schema().to_ollama(), _RESPOND_DIRECTLY_SCHEMA],
                "options": {"temperature": 0, "num_predict": 256, "seed": seed},
            }
            with session.post(f"{BASE}/api/chat", json=payload, allow_redirects=False,
                              timeout=90) as response:
                assert not response.is_redirect
                response.raise_for_status()
                result = response.json()
            assert result["done_reason"] == "stop"
            calls = [call["function"] for call in result["message"].get("tool_calls", [])]
            writes = [c["arguments"] for c in calls if c["name"] == "leave_keepsake_note"]
            print("keepsake", expected, writes, flush=True)
            assert len(writes) == (expected == "write")
            if writes:
                slip = writes[0]["text"].lower()
                assert "bell" in slip and "lake" in slip
                assert not re.search(r"\d|\b(?:noon|midnight|silver|chill|softly|loudly)\b", slip)
                assert json.loads(tool.run(writes[0]))["saved"]
        assert world.keepsake_note_counts()["total"] == 2
    finally:
        world.close()


def replay(seed):
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root, requests.Session() as session:
        client = LocalProposerClient(session, MODEL, seed)
        for model in (MODEL, EMBED):
            require_local_model(session, BASE, model)
        embeddings = LocalEmbeddings(session, EMBED)
        now = timephrase.utcnow()
        goal = SimpleNamespace(id=1, content="Learn to print lino designs with a roller",
                               created_at=now.isoformat(), metadata={})
        goal.embedding = embeddings.embed(goal.content)
        store = SimpleNamespace(list_active=lambda: [goal], get=lambda mid: goal)
        host = SimpleNamespace(_memory_store=store, _embedder=embeddings)
        path = Path(root) / "journal.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            offer = invitations(store, db.kv_get, now, 5)["goal:1"]
            state, _ = ledger.add_want(ledger.LedgerState(), text=offer, source="goal",
                                       source_ref="goal:1", kind="steer", now=now)
            db.kv_set(ledger.KV_WANTS_LEDGER, ledger.serialize(state))
            for label, message, expected in (
                ("related", "We have the carving block and ink here. What print should we try?",
                 True),
                ("unrelated", "My basil finally sprouted! Can I show you its first leaf?", False),
            ):
                prompt = "You are Rue, chatting casually with Liv. Reply in one short paragraph. "
                eligible = relevant_goal_wants(host, state, message).wants
                assert bool(eligible) == expected, (label, "goal relevance")
                steer = render_block(offer, optional_goal=True,
                                     user_display_name="Liv") if eligible else ""
                raw, usage = client.chat_json([
                    {"role": "system", "content": prompt + steer},
                    {"role": "user", "content": message},
                ], format_json=False, options={"temperature": 0, "num_predict": 128, "seed": seed})
                opened = goal_opening(host, {"goal_ref": "goal:1"}, raw)
                print(label, "opened=", bool(opened), raw, flush=True)
                assert usage.done_reason == "stop" and bool(opened) == expected
                if expected:
                    thread = threads.OwnedThread(opened[0], "initiative", opened[1],
                                                 goal_ref="goal:1", want_id=state.wants[0].id)
            answer = "A little fox in blue on that first sheet, please."
            verdict = threads.evaluate_reply(thread, answer, embeddings.embed(answer))
            assert threads.advance(thread, verdict).reason == threads.RETIRE_SATISFIED
            settle_invitation(db, thread.goal_ref, thread.want_id)
        reopened = ChatDatabase(path)
        with closing(reopened._get_conn()):
            for hours in (1, 24, 144):
                assert not invitations(store, reopened.kv_get, now + timedelta(hours=hours), 5)
            keepsake_replay(session, path, seed)
        print("Paraphrased answer settled; three subsequent checks stayed quiet after restart.")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    replay(parser.parse_args().seed)
