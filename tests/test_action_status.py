from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.conversation.action_status import garden_status, previous_garden_action
from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.core.world.watering_receipts import action_message
from app.llm.tools.base import ToolError
from app.llm.tools.world import WaterPlantTool


@pytest.mark.parametrize(("question", "expected"), [
    ("Before I put the can away, did you water the lemon thyme, or is that still open?",
     "water_plant"),
    ("Did you get to water the basil?", "water_plant"),
    ("Have you already harvested the beans?", "harvest_plant"),
    ("Were you able to plant the lemon seeds?", "plant_seed"),
    ("Did you water the thyme, or not yet?", "water_plant"),
    ("Please water the lemon thyme.", ""),
    ("Can you water the thyme?", ""),
    ("Did you water the thyme? If not, please do.", ""),
    ("Did you harvest the beans or could you do that now?", ""),
    ("Did you plant the seeds and can you plant the others now?", ""),
    ("She asked, 'Did you water the basil?'", ""),
    ("What would you like to do with the thyme?", ""),
])
def test_prior_outcome_is_distinct_from_a_new_action(question, expected):
    assert previous_garden_action(question) == expected


@pytest.mark.parametrize(("case", "fact"), [
    ("moved", "did not water"), ("failed", "walk failed"), ("completed", "You watered it."),
])
def test_walk_receipt_survives_restart_and_retry(tmp_path, case, fact):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    key = "robin:studio"
    source = db.add_message(key, "user", "Could you water the lemon thyme?")
    args = {"plant": "lemon_thyme", "walk_to": "bookshelf"}
    with closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        start = world.get_state().location_id
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id)

        def move(**kwargs):
            if case == "failed":
                return None
            arrived = world.set_state(**kwargs)
            if case == "moved":
                world.update_item(herb.id, location_id=start)
            return arrived

        host = SimpleNamespace(_world_store=world, update_world_state=Mock(side_effect=move),
                               _notify_world=Mock())
        token = action_message.set(source)
        try:
            if case == "completed":
                assert json.loads(WaterPlantTool(host).run(args))["ok"]
            else:
                with pytest.raises(ToolError):
                    WaterPlantTool(host).run(args)
        finally:
            action_message.reset(token)
        host.update_world_state.assert_called_once()
        assert host._notify_world.call_count == int(case == "completed")

    with closing(db._get_conn()), closing(WorldStore(path)) as restored:
        host._world_store = restored
        host.update_world_state = Mock()
        host._notify_world.reset_mock()
        before = db.add_message(key, "user", "Why are you over there?")
        why = "Why are you over by the bookshelf?"
        status = "Did you water the lemon thyme?"
        assert fact in garden_status(status, db, key, before).guidance
        spoken = garden_status(status, db, key, before).reply
        assert ("bookshelf" in spoken) == (case != "failed")
        assert ("I watered it" in spoken) == (case == "completed")
        for question in (why, "Why are you over there?"):
            result = garden_status(question, db, key, before).guidance
            assert bool(result) == (case != "failed")
            if result:
                assert fact in result and "walked" in result
        assert not garden_status("Why are you at the desk?", db, key, before).guidance
        assert not garden_status(why, db, "different", before).guidance
        assert not garden_status(why, db, key, before + 1).guidance
        token = action_message.set(source)
        try:
            if case == "completed":
                assert json.loads(WaterPlantTool(host).run(args))["already_applied"]
            else:
                with pytest.raises(ToolError):
                    WaterPlantTool(host).run(args)
            restored.remove_item(herb.id)
            replacement, _ = restored.add_item(name="Lemon thyme", slug="lemon_thyme",
                                                kind="plant", location_id=shelf.id)
            assert "different plant" in garden_status(status, db, key, before).guidance
            assert not garden_status(why, db, key, before).guidance
            with pytest.raises(ToolError, match="target changed"):
                WaterPlantTool(host).run(args)
            assert "last_watered_at" not in restored.get_item(replacement.id).state
        finally:
            action_message.reset(token)
        host.update_world_state.assert_not_called()
        host._notify_world.assert_not_called()


def test_unrelated_or_compound_turn_needs_no_receipt_lookup():
    db = Mock()
    for question in ("How was your day?", "Why are you there and can you water the thyme?",
                     "Please go look for it.", "I moved the plant."):
        assert not garden_status(question, db, "robin", 4).guidance
    db.execute_fetchall.assert_not_called()


def test_normal_tool_pass_reuses_user_row_only_for_resend(tmp_path):
    from app.core.session.prompt_assembler import PromptAssembler
    from app.llm.chat_client import ChatResponse, ChatToolCall
    from app.llm.tools.base import ToolRegistry
    from tests.test_turn_runner_tool_pass import _build_full_runner

    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id)
        host = SimpleNamespace(_world_store=world, update_world_state=world.set_state,
                               _notify_world=Mock())
        registry = ToolRegistry()
        registry.register(WaterPlantTool(host))
        runner, client, _ = _build_full_runner(gate_enabled=False)
        runner._db = db
        runner._prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt")
        runner.set_tool_registry(registry)
        key = "robin:studio"
        request = "Please water the lemon thyme."
        call = ChatToolCall("water_plant", {"plant": herb.slug, "walk_to": shelf.slug})
        client.chat_with_tools.side_effect = lambda history, **_: ChatResponse(
            "", [call] if history[-1]["role"] == "user" else [])
        runner.run(session_key=key, user_text=request)
        source = db.get_latest_user_message_id(key)
        runner.run(session_key=key, user_text=request, resume_user_message_id=source)
        host._notify_world.assert_called_once()
        assert action_message.get() is None
        runner.run(session_key=key, user_text=request)
        assert host._notify_world.call_count == 2


def test_plant_status_uses_current_exact_source_and_replaces_actor(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id)
        question = "Did you water the lemon thyme?"
        assert "no verified watering time" in garden_status(question, db).guidance
        world.water_plant(herb.id, by_aiko=True)
        assert "You watered it at" in garden_status(question, db).guidance
        assert "no verified watering time" in garden_status("Did you water the thyme?", db).guidance
        world.water_plant(herb.id)
        guidance = garden_status(question, db).guidance
        assert "Watering was recorded" in guidance and "You watered it" not in guidance
        world.add_item(name="Lemon thyme", slug="another_thyme", kind="plant", location_id=shelf.id)
        assert "no verified watering time" in garden_status(question, db).guidance
