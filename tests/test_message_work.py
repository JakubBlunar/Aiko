"""Message actions and chat tools converge on the same saved work."""
import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from app.llm.tools.workflow_tools import StartWorkflowTool
from test_web_server_tasks import _CompletingHandler, _Fixture
from test_workflow_tools import _FakeSession


@pytest.fixture
def setup():
    f = _Fixture()
    f.session._chat_db = f.db
    f.session._settings.agent.tasks_enabled = True
    f.session._settings.agent.task_reply_on_complete_enabled = True
    handler = _CompletingHandler()
    handler.name = "goal_workflow"
    f.orch.register_handler(handler)
    try:
        yield f
    finally:
        f.close()


@pytest.mark.parametrize("first", ["button", "chat", "concurrent"])
def test_normal_chat_and_message_action_share_one_workflow(setup, first):
    f = setup
    goal = "Check the north orchard hours"
    mid = f.db.add_message("u:s", "user", goal)
    url = f"/api/sessions/u:s/messages/{mid}/work"
    session = _FakeSession(orchestrator=f.orch, user_id=f.user_id, active_user_text=goal)
    session.session_key, session._chat_db = "u:s", f.db
    tool = StartWorkflowTool(session)

    def chat():
        return json.loads(tool.run({"goal": goal}))

    def click():
        response = f.client.post(url)
        assert response.status_code == 200
        return response.json()

    if first == "concurrent":
        with ThreadPoolExecutor(2) as pool:
            one, two = pool.submit(chat), pool.submit(click)
            model, button = one.result(), two.result()
    elif first == "button":
        button, model = click(), chat()
        assert button["created"] and model["status"] == "already_started"
    else:
        model, button = chat(), click()
        assert not button["created"]
    assert click()["task_id"] == model["task_id"] == button["task_id"]
    row, = f.store.list_for_user(f.user_id)
    assert row.args["goal"] == goal
    assert row.metadata["source_message_id"] == mid and row.metadata["source_session"] == "u:s"


def test_private_replay_of_the_action_deduplicates_without_a_transcript_reference(setup):
    f = setup
    f.session._remember_history = False
    goal = "Read the orchard list"
    mid = f.db.add_message("u:s:noremember", "user", goal)
    response = f.client.post(f"/api/sessions/u:s/messages/{mid}/work").json()
    session = _FakeSession(orchestrator=f.orch, user_id=f.user_id, active_user_text=goal)
    session.session_key, session._chat_db, session._remember_history = "u:s", f.db, False
    model = json.loads(StartWorkflowTool(session).run({"goal": goal}))
    assert model["task_id"] == response["task_id"] and model["status"] == "already_started"
    assert "source_message_id" not in f.store.get(model["task_id"]).metadata


def test_action_uses_owned_user_text_and_settings_survive_reopening(setup):
    f = setup
    for role, session_key in [("assistant", "u:s"), ("user", "other:session")]:
        mid = f.db.add_message(session_key, role, "Other source")
        assert f.client.post(f"/api/sessions/u:s/messages/{mid}/work").status_code == 404
    assert f.store.list_for_user(f.user_id) == []
    with patch("app.core.session.web_facade_mixin.persist_user_overrides") as save:
        assert f.client.patch("/api/work/settings", json={"enabled": False}).json() == {
            "enabled": False, "running": True,
        }
        save.assert_called_once_with({"agent": {"tasks_enabled": False}})
        assert f.client.get("/api/work/settings").json()["enabled"] is False
        assert f.client.patch("/api/work/settings", json={"enabled": "off"}).status_code == 400
