from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import random
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra import timephrase
from app.core.conversation.print_status import print_status
from app.core.infra.chat_database import ChatDatabase
from app.core.world.home_prints import DRYING_TIME, print_rack_view
from app.core.world.home_sketchbook_mixin import PRINT_SEED_KEY
from app.core.world.idle_activity_composition_mixin import _include_print_alternative
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.world_store import WorldStore
from app.llm.tools.world import InspectItemTool
from app.llm.tools.home_actions import PerformHomeActionTool
from scripts.print_drying_replay import replay_print
from scripts.print_choice_replay import ordinary_question, recorded_effects, trial

NOW = datetime(2026, 11, 12, 9, tzinfo=timezone.utc)
DRAWING = {"title": "Willow", "strokes": [{"points": [[4, 9], [32, 11]]}]}


@pytest.fixture
def world(tmp_path):
    path = tmp_path / "home.db"
    with closing(ChatDatabase(path)._get_conn()), closing(WorldStore(path)) as store:
        store.seed_default()
        store.ensure_home_sketchbook()
        store.set_state(location_id=store.get_location("desk").id)
        yield store


def offers(world, action, now=NOW):
    return [row for row in world.available_home_actions(now=now)["actions"]
            if row["action"] == action]


def test_existing_household_gets_empty_rack_without_replacing_sketch(world):
    world.perform_home_action(offers(world, "new_sketch")[0]["token"], drawing=DRAWING)
    book = world.find_item("sketchbook")
    world.remove_item(world.find_item("print drying rack").id)
    conn = world._get_conn()
    conn.execute("DELETE FROM kv_meta WHERE key=?", (PRINT_SEED_KEY,))
    conn.commit()
    assert world.ensure_home_sketchbook() and not world.ensure_home_sketchbook()
    assert print_rack_view(world.find_item("print drying rack"))["stage"] == "empty"
    assert world.get_item(book.id).state == book.state


def test_hang_requires_reachable_current_art_and_signing_remains_independent(world):
    assert not offers(world, "hang_print")
    first = offers(world, "new_sketch")[0]
    world.perform_home_action(first["token"], drawing=DRAWING, now=NOW)
    old = offers(world, "hang_print")[0]
    world.perform_home_action(offers(world, "revise_sketch")[0]["token"],
                              drawing={**DRAWING, "title": "Two willows"}, now=NOW)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(old["token"], now=NOW)
    current = offers(world, "hang_print")[0]
    world.update_item(first["item_id"], location_id=world.get_location("bed").id)
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(current["token"], now=NOW)
    world.update_item(first["item_id"], location_id=world.get_location("desk").id)
    hung = world.perform_home_action(offers(world, "hang_print")[0]["token"], now=NOW)
    world.remove_item(first["item_id"])
    assert hung["print"]["title"] == "Two willows" and hung["print"]["revision"] == 2
    ready = NOW + DRYING_TIME
    sign = offers(world, "sign_print", ready)[0]
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(sign["token"], now=ready - timedelta(microseconds=1))
    with timephrase.scoped_now(lambda: ready):
        inspect = InspectItemTool(SimpleNamespace(_world_store=world))
        rack = json.loads(inspect.run({"item": "print drying rack"}))["state"]["home_print_rack"]
        assert rack["stage"] == "dry_unsigned" and rack["latest"] == hung["print"]
    signed = world.perform_home_action(sign["token"], now=ready)
    assert signed["print"]["source_sha256"] == hung["print"]["source_sha256"]
    assert signed["print"]["signed_at"] == ready.isoformat()
    assert world.perform_home_action(sign["token"], now=ready)["already_applied"]
    assert not offers(world, "sign_print", ready)


def test_only_one_unsigned_print_and_completed_work_survives_the_next_print(world):
    for title in ("First willow", "Second willow"):
        world.perform_home_action(offers(world, "new_sketch")[0]["token"],
                                  drawing={**DRAWING, "title": title}, now=NOW)
    first, second = offers(world, "hang_print")
    world.perform_home_action(first["token"], now=NOW)
    ready = NOW + DRYING_TIME
    with pytest.raises(ValueError, match="stale"):
        world.perform_home_action(second["token"], now=ready)
    world.perform_home_action(offers(world, "sign_print", ready)[0]["token"], now=ready)
    remaining, = offers(world, "hang_print", ready)
    world.perform_home_action(remaining["token"], now=ready)
    rack = world.get_item(first["item_id"])
    archived, latest = rack.state["home_print_rack"]["prints"]
    assert archived["title"] == "First willow" and archived["signed_at"] == ready.isoformat()
    assert latest["title"] == "Second willow" and print_rack_view(rack, ready)["stage"] == "wet"


def test_idle_print_replay(tmp_path):
    embedding = SimpleNamespace(embed=lambda _: np.ones(4, dtype=np.float32))
    assert replay_print(tmp_path, 71, embedding)["controlled_return"] == "signed"


@pytest.mark.parametrize("case", ["one", "two", "race", "deferred"])
@pytest.mark.parametrize("title", ["Reeds proof", "Harbor wall piece", None])
def test_optional_print_choice_uses_only_the_selected_clip(tmp_path, case, title):
    calls = []

    def choose(messages, **kwargs):
        prompt = messages[-1]["content"]
        calls.append(prompt)
        raw = prompt.split("Available household actions (data): ")[1].splitlines()[0]
        menu = json.loads(raw)
        prints = [r for r in menu if r["action"] == "hang_print"]
        assert len(menu) <= 24 and len(prints) == 2
        assert len({r["item_id"] for r in prints}) == 1
        assert f"Free print clips at that spot: {2 if case == 'two' else 1}" in prompt
        options = {r["parameters"]["title"]: r["choice"] for r in prints}
        assert set(options) == {"Reeds proof", "Harbor wall piece"}
        return json.dumps({"activity": options.get(title, "thinking"), "location_slug": "desk",
                           "posture": "sitting", "changed_item": ""}), None

    with timephrase.scoped_now(lambda: NOW):
        result = trial(tmp_path, SimpleNamespace(chat_json=choose), 71, case)
    assert len(calls) == 1 and result["choice"] != "invalid"
    assert result["hung_by_aiko"] == (None if case in {"race", "deferred"} else title)
    assert result["free"] == (2 if case == "two" else 1) - int(bool(title) and case != "deferred")
    with timephrase.scoped_now(lambda: NOW):
        answer = ordinary_question(tmp_path, case, True, SimpleNamespace(), False)["reply"]
    if result["hung_by_aiko"]:
        assert title in answer and "don't remember why" in answer
    elif result["hung_by_someone_else"]:
        assert "can't tell who" in answer
    else:
        assert "can't find" in answer
    if title and case == "race":
        assert result["hung_by_someone_else"] and result["hung_by_someone_else"] != title
    path = tmp_path / f"{case}-True.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as reopened:
        effects = recorded_effects(db, reopened)
        assert effects == [{"work": work, "your_independent_action": case != "race"}
                           for work in result["wet"]]


def test_signing_does_not_claim_hanging_or_depend_on_the_short_receipt_log(world, tmp_path):
    from app.core.world.home_actions_mixin import RECEIPTS_KEY

    world.perform_home_action(offers(world, "new_sketch")[0]["token"], drawing=DRAWING, now=NOW)
    token = offers(world, "hang_print")[0]["token"]
    world.perform_home_action(token, now=NOW)
    with pytest.raises(ValueError):
        world.perform_home_action(token, autonomous=True)
    with timephrase.scoped_now(lambda: NOW + DRYING_TIME):
        host = SimpleNamespace(_world_store=world, _notify_world=lambda _: None)
        sign = offers(world, "sign_print", NOW + DRYING_TIME)[0]
        signed = json.loads(PerformHomeActionTool(host).run({"token": sign["token"]}))
    assert signed["print"]["signed_by"] == "aiko"
    assert signed["print"]["hung_by"] == "unknown"
    db = ChatDatabase(tmp_path / "home.db")
    with closing(db._get_conn()):
        db.kv_set(RECEIPTS_KEY, "[]")
        assert "Willow" in print_status("Which print did you sign?", db).reply
        assert "can't tell who" in print_status("Did you hang a print?", db).reply
        assert not print_status("Did you hang a print? Can you sign it?", db).reply
        assert not print_status("Please hang a print.", db).reply


def test_last_menu_slot_preserves_pair_and_excludes_duplicate_or_distant_work():
    selected = {"action": "hang_print", "item_id": 1, "location_id": 8,
                "parameters": {"source_sha256": "a"}}
    other = {**selected, "parameters": {"source_sha256": "b"}}
    offers = [selected, dict(selected), {**other, "item_id": 2, "location_id": 9}]
    choices = [{"action": "elsewhere"}] * 23 + [selected]
    rng = random.Random(17)
    assert not _include_print_alternative(choices, offers, rng)
    note = _include_print_alternative(choices, [*offers, other], rng)
    assert "at that spot: 1" in note
    assert len(choices) == 24 and choices[-2:] == [selected, other]


def test_return_to_conversation_skips_print_decision(world):
    for title in ("Proof", "Portrait"):
        world.perform_home_action(offers(world, "new_sketch")[0]["token"],
                                  drawing={**DRAWING, "title": title}, now=NOW)
    assert len(offers(world, "hang_print")) == 2
    guard = SimpleNamespace(check_autonomous=lambda *a, **kw: SimpleNamespace(
        allowed=False, reason="conversation"))
    calls = []
    worker = IdleAwayActivityWorker(
        world_store=world, kv_get=lambda k: None, kv_set=lambda k, v: None,
        mutation_guard=guard, ollama=SimpleNamespace(chat_json=lambda *a, **kw: calls.append(a)),
        model="fixture", user_display_name_provider=lambda: "Mira")
    assert worker.run()["skipped_conversation"] and not calls
