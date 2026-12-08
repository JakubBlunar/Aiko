"""Both authors share durable notes in a protected bookshelf fixture."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.log_context import reset_turn_id, set_turn_id
from app.core.session.world_mixin import WorldMixin
from app.core.world.keepsake_box import KEEPSAKE_BOX_SLUG, ProtectedKeepsakeBox
from app.core.world.world_store import WorldStore
from app.llm.tools.keepsake_box import LeaveKeepsakeNoteTool, ReadKeepsakeNotesTool
from app.web.rest.memory_world_routes import register

NOW = datetime(2026, 11, 20, 20, tzinfo=timezone.utc)


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setattr(timephrase, "utcnow", lambda: NOW)
    path = tmp_path / "keepsake-box.db"
    ChatDatabase(path)
    store = WorldStore(path)
    store.seed_default()
    yield store, path
    store.close()


def test_existing_apartment_gets_one_box_without_overwriting_belongings(room):
    store, _ = room
    shelf = store.get_location("bookshelf")
    original_items = [(item.id, item.name) for item in store.list_items()
                      if item.slug != KEEPSAKE_BOX_SLUG]
    # Simulate the room of an installation before this fixture was introduced.
    with store._get_conn() as conn:
        conn.execute("DELETE FROM world_items WHERE slug=?", (KEEPSAKE_BOX_SLUG,))
    store._reload_mirror()

    assert store.ensure_keepsake_box()
    box = store.keepsake_box_item()
    assert box.location_id == box.home_location_id == shelf.id
    assert not store.ensure_keepsake_box()
    assert [(item.id, item.name) for item in store.list_items() if item.id != box.id] == (
        original_items
    )
    assert store.read_keepsake_notes() == {"notes": [], "next_before_id": None}


def test_protected_box_stays_on_shelf_and_notes_survive_reset_and_reopen(room):
    store, path = room
    store.ensure_home_lifecycle()
    box = store.keepsake_box_item()
    saved = store.add_keepsake_note("Our first note.", author="user")
    assert not any(action["item_id"] == box.id for action in
                   store.available_home_actions()["actions"])
    with pytest.raises(ProtectedKeepsakeBox):
        store.remove_item(box.id)
    with pytest.raises(ProtectedKeepsakeBox):
        store.update_item(box.id, kind="food", state={})
    with pytest.raises(ProtectedKeepsakeBox):
        store.consume_item(box.id)
    assert store.get_item(box.id) == box
    store.seed_default(force=True)
    reopened = WorldStore(path)
    try:
        restored = reopened.keepsake_box_item()
        assert restored.location_id == reopened.get_location("bookshelf").id
        assert restored.state["keepsake_latest_note_id"] == saved["id"]
        assert reopened.read_keepsake_notes()["notes"] == [saved]
    finally:
        reopened.close()


def test_web_and_chat_share_notes_with_real_authorship_and_safe_retries(room):
    store, _ = room
    session = MagicMock()
    session.world_store = session._world_store = store
    session.update_world_item = lambda item_id, **kw: WorldMixin.update_world_item(
        session, item_id, **kw,
    )
    session.delete_world_item = lambda item_id: WorldMixin.delete_world_item(session, item_id)
    session.consume_world_item = lambda item_id, **kw: WorldMixin.consume_world_item(
        session, item_id, **kw,
    )
    app = FastAPI()
    register(app, session, MagicMock(), MagicMock(), None)
    item_path = f"/api/world/items/{store.keepsake_box_item().id}"
    notes_path = f"{item_path}/keepsake-notes"
    with TestClient(app) as client:
        payload = {"text": "I remember laughing.\nThat was a good evening.", "author": "aiko",
                   "request_key": "my-note"}
        response = client.post(notes_path, json=payload)
        assert response.status_code == 200
        user_note = response.json()["note"]
        assert user_note["author"] == "user"
        assert user_note["created_at"] == NOW.isoformat()
        assert client.post(notes_path, json=payload).json()["note"] == user_note
        assert client.post(notes_path, json={**payload, "text": "different"}).status_code == 400
        assert client.post(notes_path, json={"text": " "}).status_code == 400
        assert client.post(notes_path, json={"text": "x" * 601}).status_code == 400
        assert client.get("/api/world/items/0/keepsake-notes").status_code == 404
        assert client.patch(item_path, json={"state": {}}).status_code == 409
        assert client.delete(item_path).status_code == 409
        assert client.post(f"{item_path}/consume").status_code == 409
        assert json.loads(ReadKeepsakeNotesTool(session).run({}))["notes"] == [user_note]

        token = set_turn_id("keepsake-test")
        try:
            tool = LeaveKeepsakeNoteTool(session)
            arguments = {"text": "I remember what made us laugh.", "author": "user"}
            receipt = json.loads(tool.run(arguments))
            assert json.loads(tool.run(arguments)) == receipt
        finally:
            reset_turn_id(token)
        aiko_note, existing = client.get(notes_path).json()["notes"]
        assert existing == user_note
        assert aiko_note["id"] == receipt["note_id"]
        assert aiko_note["author"] == "aiko"
        assert aiko_note["text"] == arguments["text"]
        assert session._notify_world.call_args.args[0]["item"]["state"][
            "keepsake_latest_note_id"
        ] == aiko_note["id"]
        assert aiko_note["text"] not in json.dumps(store.snapshot())


def test_parallel_writes_remain_available_through_older_pages(room):
    store, _ = room

    def write(index):
        try:
            return store.add_keepsake_note(f"Slip {index}", author="user")
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=4) as executor:
        saved = list(executor.map(write, range(12)))
    latest = store.read_keepsake_notes()
    older = store.read_keepsake_notes(before_id=latest["next_before_id"])
    assert latest["notes"] + older["notes"] == sorted(
        saved, key=lambda note: note["id"], reverse=True,
    )
    assert len(latest["notes"]) == 10
    assert older["next_before_id"] is None


def test_chat_recognizes_an_existing_slip_and_can_keep_a_distinct_perspective(room):
    store, _ = room
    tool = LeaveKeepsakeNoteTool(MagicMock(_world_store=store))
    line = "We drew the blue boat on the postcard while the soup cooled."
    first = json.loads(tool.run({"text": line}))
    same = json.loads(tool.run({"text": line.replace("the blue", "a blue")}))
    assert not same["saved"] and same["distinct_from_note_id"] == first["note_id"]
    different = line + " I loved the wobbly sail."
    review = json.loads(tool.run({"text": different}))
    assert review["status"] == "review_similar_note" and review["existing_note"] == line
    assert json.loads(tool.run({"text": different,
                                "distinct_from_note_id": first["note_id"]}))["saved"]
    store.add_keepsake_note(line, author="user")
    assert store.keepsake_note_counts() == {"total": 3, "aiko": 2, "user": 1}


def test_goal_grounding_uses_the_world_and_only_an_active_invitation_opens_tools(room):
    from types import SimpleNamespace
    from app.core.goals.goal_conversation import BOX_OFFER, box_context
    from app.core.session.tool_pass_gate import GateContext, select_active_tool_names
    from app.core.session.tool_pass_gate import should_run_tool_pass

    store, _ = room
    host = SimpleNamespace(_world_store=store)
    store.add_keepsake_note("The paper boat made it across.", author="aiko")
    assert not box_context(host, "Learn pottery")
    quiet = box_context(host, "Build shared memories together")
    assert "box" in quiet and "paper boat" not in quiet and BOX_OFFER not in quiet
    offered = box_context(host, "Build shared memories together", include_note=True)
    assert BOX_OFFER in offered and "paper boat" in offered
    store.add_keepsake_note("The paper boat was blue.", author="user")
    signed = box_context(host, "Build shared memories together", include_note=True)
    assert "Slips in the whole box: 2." in signed and "boat was blue" in signed
    for n in range(10):
        store.add_keepsake_note(f"Record {n}", author="user")
    paged = box_context(host, "Build shared memories together", include_note=True)
    assert "Slips in the whole box" not in paged and "Record 9" in paged
    tools = ["leave_keepsake_note", "read_keepsake_notes", "get_time"]
    decision = should_run_tool_pass("That made me smile.", tools,
                                    context=GateContext(keepsake_offer=True))
    assert decision.reason == "keepsake_offer"
    assert select_active_tool_names(decision, tools) == set(tools[:2])
    edit = should_run_tool_pass("Can you amend your last slip?", tools, context=GateContext())
    assert "world" in edit.matched


def test_selected_goal_resolves_its_own_object_before_reading_a_slip(room):
    from types import SimpleNamespace
    from app.core.goals.goal_conversation import selected_goal_box_context

    world, _ = room
    world.add_keepsake_note("The paper boat made it across.", author="user")
    rows = {1: SimpleNamespace(kind="goal", content="Write down the occasions that we shared"),
            2: SimpleNamespace(kind="goal", content="Finish the bookshelf drawing")}
    host = SimpleNamespace(_world_store=world, _memory_store=SimpleNamespace(get=rows.get))
    for ref, text, expect in (
        ("goal:1", "A different way to remember it", True),
        ("goal:2", "Reported step: sketched the shared keepsake box", False),
        ("goal:3", "Keep shared memories", False),
        ("seed:1", "Keep shared memories", False),
    ):
        want = SimpleNamespace(source="goal", source_ref=ref, text=text)
        context = selected_goal_box_context(host, want, include_note=True)
        assert ("paper boat" in context) == expect
        assert ("exactly one note" in context) == expect


def test_only_latest_own_slip_can_be_revised_and_stale_edits_never_append(room):
    from app.llm.tools.base import ToolError

    store, path = room
    session = MagicMock(_world_store=store)
    write = LeaveKeepsakeNoteTool(session)
    token = set_turn_id("bridge")
    try:
        original = {"text": "We crossed the bridge."}
        first = json.loads(write.run(original))
        signed = store.add_keepsake_note("My side of the story.", author="user")
        update = {"text": "We crossed the bridge twice.", "revise": first["revision"]}
        edited = json.loads(write.run(update))
        assert edited["status"] == "revised" and edited["note_id"] == first["note_id"]
        assert edited["box_counts"] == {"total": 2, "user": 1, "aiko": 1}
        assert json.loads(write.run(update))["status"] == "already_saved"
        assert json.loads(write.run(original))["existing_note"] == update["text"]
        with pytest.raises(ToolError, match="changed"):
            write.run({**update, "text": "A competing update."})
        with pytest.raises(ToolError, match="latest"):
            write.run({**update, "revise": f"{signed['id']}-123456789abc"})
        reopened = WorldStore(path)
        try:
            user, aiko = reopened.read_keepsake_notes()["notes"]
            assert user == signed
            assert aiko["created_at"] == NOW.isoformat() and aiko["text"] == update["text"]
        finally:
            reopened.close()
        read = json.loads(ReadKeepsakeNotesTool(session).run({}))["notes"]
        assert "revision" not in read[0] and read[1]["revision"] == edited["revision"]
        attempt = {"text": "That crossing is one I want to keep."}
        review = json.loads(write.run(attempt))
        assert review["status"] == "review_recent_note" and review["revision"] == edited["revision"]
        separate = json.loads(write.run({**attempt, "distinct_from_note_id": edited["note_id"]}))
        assert separate["saved"] and separate["box_counts"]["total"] == 3
        with pytest.raises(ToolError, match="latest"):
            write.run({"text": "Older slip.", "revise": edited["revision"]})
    finally:
        reset_turn_id(token)


def test_concurrent_amendments_to_an_older_slip_require_the_current_wording(room, monkeypatch):
    from app.llm.tools.base import ToolError

    store, _ = room
    tool = LeaveKeepsakeNoteTool(MagicMock(_world_store=store))
    first = json.loads(tool.run({"text": "We folded a paper fox."}))
    later = NOW + timedelta(days=2)
    monkeypatch.setattr(timephrase, "utcnow", lambda: later)

    def amend(colour):
        try:
            return json.loads(tool.run({"text": f"We folded a {colour} paper fox.",
                                        "revise": first["revision"]}))["status"]
        except ToolError as exc:
            assert "changed" in str(exc)
            return "stale"
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(amend, ["red", "blue"])) == ["revised", "stale"]
    # Writing again after an edit also compares against the existing slip,
    # even when the box dates the occasion to an earlier day.
    further = {"text": "My favourite fold was the ear."}
    assert json.loads(tool.run(further))["status"] == "review_recent_note"
    monkeypatch.setattr(timephrase, "utcnow", lambda: later + timedelta(hours=1))
    assert json.loads(tool.run(further))["status"] == "added"


def test_saving_a_note_settles_only_its_goal_even_without_a_spoken_claim(room):
    from types import SimpleNamespace
    from app.core.conversation import wants_ledger as wl

    world, path = room
    db = ChatDatabase(path)
    goals = [SimpleNamespace(id=1, content="Keep shared memories with Liv"),
             SimpleNamespace(id=2, content="Learn to sail")]
    host = SimpleNamespace(_world_store=world, _chat_db=db, _notify_world=lambda _: None,
                           _goal_store=SimpleNamespace(list_active=lambda: goals))
    state = wl.LedgerState()
    for row in goals:
        state, _ = wl.add_want(state, text=row.content, source="goal", source_ref=f"goal:{row.id}",
                               kind="steer", now=NOW)
    db.kv_set(wl.KV_WANTS_LEDGER, wl.serialize(state))
    assert json.loads(LeaveKeepsakeNoteTool(host).run({"text": "The paper boat."}))["saved"]
    assert [w.source_ref for w in wl.deserialize(db.kv_get(wl.KV_WANTS_LEDGER)).wants] == [
        "goal:2"]
    assert db.kv_get("goal_invitation.handled.goal:1")
    db._get_conn().close()


def test_followup_receipts_count_both_turns_without_opening_slips(room):
    store, _ = room
    session = MagicMock(_world_store=store)
    write = LeaveKeepsakeNoteTool(session)
    read = ReadKeepsakeNotesTool(session)
    receipt = {}
    for turn, slips in (("first", ["Harbor"]), ("second", ["Railway", "Lantern", "Lantern"])):
        token = set_turn_id(turn)
        try:
            for text in slips:
                args = {"text": text}
                if receipt:
                    args["distinct_from_note_id"] = receipt["note_id"]
                receipt = json.loads(write.run(args))
        finally:
            reset_turn_id(token)
    assert receipt["box_counts"] == {"total": 3, "aiko": 3, "user": 0}
    store.add_keepsake_note("Another perspective", author="user")
    expected = {"total": 4, "aiko": 3, "user": 1}
    assert json.loads(read.run({"counts_only": True})) == {"box_counts": expected}
    older = json.loads(read.run({"before_id": receipt["note_id"]}))
    assert len(older["notes"]) == 2 and older["box_counts"] == expected


def test_small_reads_use_the_same_counts_and_cursor_through_registry(room):
    from app.llm.tools.base import ToolRegistry

    store, _ = room
    registry = ToolRegistry()
    registry.register(ReadKeepsakeNotesTool(MagicMock(_world_store=store)))
    for text in ("First", "Second", "Third"):
        store.add_keepsake_note(text, author="user")
    read = "read_keepsake_notes"
    counts = json.loads(registry.dispatch(read, {"counts_only": True}).content)
    page = json.loads(registry.dispatch(read, {"limit": "2"}).content)
    assert counts["box_counts"] == page["box_counts"] == {"total": 3, "user": 3, "aiko": 0}
    assert [n["text"] for n in page["notes"]] == ["Third", "Second"]
    older = json.loads(registry.dispatch(read, {"limit": 1, "before_id": page["next_before_id"]})
                       .content)
    assert [n["text"] for n in older["notes"]] == ["First"]
    assert older["next_before_id"] is None
    for invalid in (0, 11, -1, "11", "two", True, 1.5):
        assert not registry.dispatch(read, {"limit": invalid}).ok


def test_shelf_curiosity_gets_existing_fixture_without_opening_notes(room):
    from types import SimpleNamespace
    from app.core.goals.goal_conversation import selected_want_box_context

    world, _ = room
    host = SimpleNamespace(_world_store=world)
    world.add_keepsake_note("A signed inscription.", author="user")

    def context(text):
        want = SimpleNamespace(source="curiosity_seed", text=text)
        return selected_want_box_context(host, want, include_note=True)

    for question in ("If we build a shelf for our memories, what does it look like?",
                     "Where should we store our moments?", "A shelf of moments"):
        result = context(question)
        assert "box on the apartment bookshelf" in result and "follow the conversation" in result
        assert "inscription" not in result and "slip #" not in result
    for other in ("A shelf for our records", "What memories did the music bring back?",
                  "What was her grandmother's keepsake?"):
        assert not context(other)
    host._world_store = None
    assert not context("A place for our memories")


def test_read_fallback_requires_the_current_turns_successful_read_only_receipt():
    from app.llm.tools.keepsake_box import keepsake_read_receipt_reply

    user = {"role": "user", "content": "The box?"}
    read = {"role": "tool", "name": "read_keepsake_notes",
            "content": json.dumps({"box_counts": {"total": 0}})}
    assert "empty" in keepsake_read_receipt_reply([user, read])
    assert not keepsake_read_receipt_reply([user, read, user])
    assert not keepsake_read_receipt_reply([user, read, {**read, "content": '{"ok":false}'}])
    assert not keepsake_read_receipt_reply([user, {**read, "name": "leave_keepsake_note"}, read])
