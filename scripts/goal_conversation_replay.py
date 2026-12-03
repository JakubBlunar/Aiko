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
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.turn_runner import _RESPOND_DIRECTLY_SCHEMA
from app.core.world.world_store import WorldStore
from app.llm.tools.keepsake_box import LeaveKeepsakeNoteTool
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.hypothesis_proposal_replay import LocalProposerClient, require_local_model

MODEL = "baytout3/qwen3.5-uncensored:9b"
EMBED = "qwen3-embedding:0.6b"


class GoalReplayHost(InnerLifeProvidersMixin):
    user_display_name = "Liv"


def initiating_goal_replay(session, path, seed):
    """Run the actual initiating provider over a fictional ledger and apartment."""
    host = GoalReplayHost()
    host._settings = SimpleNamespace(agent=SimpleNamespace())
    host._chat_db = ChatDatabase(path)
    client = LocalProposerClient(session, MODEL, seed)
    with closing(host._chat_db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        host._world_store = world
        world.add_keepsake_note("The paper boat made it across.", author="user")
        for title, expected in (
            ("Build a small shelf of shared memories with Liv", True),
            ("Keep a written record of the moments we share", True),
            ("Keep notes on my basil", False),
        ):
            now = timephrase.utcnow()
            goal = SimpleNamespace(id=1, kind="goal", content=title, created_at=now.isoformat(),
                                   metadata={}, embedding=[1., 0.])
            host._goal_store = SimpleNamespace(list_active=lambda goal=goal: [goal])
            host._memory_store = SimpleNamespace(get=lambda mid, goal=goal: goal if mid == 1
                                                 else None)
            host._embedder = SimpleNamespace(embed=lambda _: [1., 0.])
            state, _ = ledger.add_want(ledger.LedgerState(), text=title, source="goal",
                                       source_ref="goal:1", kind="steer", now=now)
            host._chat_db.kv_set(ledger.KV_WANTS_LEDGER, ledger.serialize(state))
            host.debug_overrides.arm("initiative_force_next")
            question = "Where did we put the note about our paper boat?"
            opening = host._render_initiative_block(question)
            assert host._pending_thread_open["goal_ref"] == "goal:1"
            grounded = "paper boat" in opening
            print("initiating goal:", title, "box receipt=", grounded, flush=True)
            assert grounded == expected, title
            host.debug_overrides.arm("wants_force_imperative")
            imperative = host._render_wants_block()
            assert host._pending_thread_open["source"] == "want_imperative"
            assert ("paper boat" in imperative) == expected
            if expected:
                reply, usage = client.chat_json([
                    {"role": "system", "content": "You are Rue, talking with Liv. Answer in "
                     "one short sentence. " + opening},
                    {"role": "user", "content": question},
                ], format_json=False, options={"temperature": 0, "num_predict": 128, "seed": seed})
                print("  ", reply, flush=True)
                assert usage.done_reason == "stop" and "box" in reply.casefold(), reply
                # This box contains exactly one physical slip. A sentimental aside
                # about memories is fine; placing it beside a second record is not.
                assert not re.search(r"\b(?:next to|beside|alongside)\b[^.!?]{0,80}"
                                     r"\b(?:slips?|notes?|letters?|cards?|photos?|#\d+)\b",
                                     reply, re.I), reply
                tool = LeaveKeepsakeNoteTool(host)
                payload = {
                    "model": MODEL, "think": False, "stream": False,
                    "messages": [{"role": "system", "content": opening},
                                 {"role": "user", "content": "I'm glad we saved that. Thanks!"}],
                    "tools": [tool.schema().to_ollama(), _RESPOND_DIRECTLY_SCHEMA],
                    "options": {"temperature": 0, "num_predict": 192, "seed": seed},
                }
                keepsake_decisions(session, payload, tool, quiet=True)
        assert world.keepsake_note_counts()["total"] == 1


def keepsake_decisions(session, payload, tool, *, quiet):
    saved = []
    for _ in range(2):  # The ordinary tool pass permits a second decision after a receipt.
        with session.post(f"{BASE}/api/chat", json=payload, allow_redirects=False,
                          timeout=90) as response:
            assert not response.is_redirect
            response.raise_for_status()
            result = response.json()
        assert result["done_reason"] == "stop"
        message = result["message"]
        calls = [c["function"] for c in message.get("tool_calls", [])]
        writes = [c for c in calls if c["name"] == "leave_keepsake_note"]
        if quiet:
            assert not writes, writes
        if not writes:
            break
        payload["messages"].append(message)
        for call in writes:
            receipt = json.loads(tool.run(call["arguments"]))
            print("  ", receipt["status"], call["arguments"], flush=True)
            if receipt["saved"]:
                saved.append((call["arguments"], receipt))
            payload["messages"].append({"role": "tool", "tool_name": call["name"],
                                        "content": json.dumps(receipt)})
    return saved


def keepsake_replay(session, path, seed):
    world = WorldStore(path)
    try:
        world.seed_default()
        host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None)
        tool = LeaveKeepsakeNoteTool(host)
        first = json.loads(tool.run({"text": "The red kite caught in the cherry tree."}))
        prior_id = first["note_id"]
        for request, expected, required in (
            ("The red kite in the cherry tree still makes me laugh. Glad we saved that one.",
             "talk", []),
            ("Please leave a separate slip about the bell we heard across the lake.", "add",
             ["bell", "lake"]),
            ("It rang twice. Could you put that detail on the slip you just wrote?", "revise",
             ["bell", "lake", "twice"]),
            ("Exactly, that's the bit I wanted to keep. Thanks!", "talk", []),
            ("I found the chime eerie. You said you liked it. Keep our two reactions on a "
             "separate slip, please.", "add", ["eerie", "lik"]),
            ("We saw the drawbridge lift. A delivery bike waited. Could that have its own slip?",
             "add", ["drawbridge", "delivery", "bike"]),
        ):
            context = box_context(host, "Preserve our shared memories", include_note=True)
            payload = {
                "model": MODEL, "think": False, "stream": False, "tool_choice": "auto",
                "messages": [{"role": "system", "content": "You are Rue, speaking with Liv. "
                              + context},
                             {"role": "user", "content": request}],
                "tools": [tool.schema().to_ollama(), _RESPOND_DIRECTLY_SCHEMA],
                "options": {"temperature": 0, "num_predict": 256, "seed": seed},
            }
            before = world.keepsake_note_counts()["total"]
            print("keepsake", expected, flush=True)
            writes = keepsake_decisions(session, payload, tool, quiet=expected == "talk")
            assert len(writes) == (expected != "talk")
            if writes:
                arguments, receipt = writes[0]
                assert receipt["saved"] and receipt["status"] == (
                    "revised" if expected == "revise" else "added"), receipt
                saved = world.read_keepsake_notes()["notes"][0]
                slip = saved["text"].lower()
                assert all(word in slip for word in required), slip
                assert receipt["box_counts"]["total"] == before + (expected == "add")
                if expected == "revise":
                    assert saved["id"] == prior_id
                prior_id = saved["id"]
                if "eerie" in required:
                    assert re.search(r"(?:liv|you)\b[^.!?]{0,40}\beerie", slip), slip
                    assert re.search(r"\b(?:i|rue)\b[^.!?]{0,30}\blik", slip), slip
                elif "drawbridge" in required:
                    assert re.search(r"\b(?:lift\w*|rais\w*|ris\w*|rose)\b", slip), slip
                    assert re.search(r"\bwait\w*\b", slip), slip
                else:
                    # Check the factual field, including subsequent sentences, before adding
                    # her optional separate reaction. These are fixture-specific assertions.
                    facts = arguments["text"].lower()
                    allowed = set("we heard the a bell ring ringing rang sound of across from "
                                  "lake water twice it and us".split())
                    assert set(re.findall(r"\w+", facts)) <= allowed, slip
        assert world.keepsake_note_counts()["total"] == 4
    finally:
        world.close()


def replay(seed, keepsakes_only=False, initiating_only=False):
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root, requests.Session() as session:
        client = LocalProposerClient(session, MODEL, seed)
        path = Path(root) / "journal.db"
        if initiating_only:
            require_local_model(session, BASE, MODEL)
            initiating_goal_replay(session, path, seed)
            return
        if keepsakes_only:
            require_local_model(session, BASE, MODEL)
            with closing(ChatDatabase(path)._get_conn()):
                keepsake_replay(session, path, seed)
            return
        for model in (MODEL, EMBED):
            require_local_model(session, BASE, model)
        embeddings = LocalEmbeddings(session, EMBED)
        now = timephrase.utcnow()
        goal = SimpleNamespace(id=1, content="Learn to print lino designs with a roller",
                               created_at=now.isoformat(), metadata={})
        goal.embedding = embeddings.embed(goal.content)
        store = SimpleNamespace(list_active=lambda: [goal], get=lambda mid: goal)
        host = SimpleNamespace(_memory_store=store, _embedder=embeddings)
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
        initiating_goal_replay(session, Path(root) / "initiating.db", seed)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--keepsakes-only", action="store_true")
    parser.add_argument("--initiating-only", action="store_true")
    args = parser.parse_args()
    replay(args.seed, args.keepsakes_only, args.initiating_only)
