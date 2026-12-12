"""Work drawer retry goes through normal job admission using a disposable store."""
from concurrent.futures import ThreadPoolExecutor
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.tasks.workflow.goal_workflow_handler import GoalWorkflowHandler
from app.web.rest.work_routes import register_work_routes
from test_workflow_harness import ScriptedClient, wait_status, work as work


@pytest.fixture
def drawer(work):
    store, events, orch, registry = work
    planner = ScriptedClient({"action": "finish", "outcome": "blocked", "findings": "No listing"})
    orch.register_handler(GoalWorkflowHandler(orchestrator=orch, skill_registry=registry,
                                              worker_client_provider=lambda: planner))
    app = FastAPI()
    session = SimpleNamespace(user_id="u", tasks=SimpleNamespace(
        store=store, event_store=events, orchestrator=orch))
    register_work_routes(app, session)
    with TestClient(app) as client:
        yield client, store, events, session


def job(store, *, state=None, user="u", visible=True):
    return store.create(
        user_id=user, handler_name="goal_workflow", title="Check opening hours",
        args={"goal": "Check opening hours", "contract": {"constraints": ["Use the public list"]}},
        state={"harness_version": 1, **(state or {})}, visible_to_user=visible,
        metadata={"source_session": "u:fiction"},
    )


def test_repeated_retry_starts_one_fresh_job_with_the_original_request(drawer):
    client, store, events, _ = drawer
    original = job(store)
    child = store.create(user_id="u", handler_name="test_reader", title="Look up hours",
                         parent_task_id=original)
    store.mark_done(child, result={"receipt": {"effect": "read"}})
    events.append(original, type="work_message", data={
        "role": "user", "kind": "guidance", "content": "Only the north branch."})
    store.mark_done(original, result={"outcome": "partial"})
    url = f"/api/tasks/{original}/work"
    assert client.get(url).json()["task"]["retry_state"] == "available"
    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(lambda _: client.post(url + "/retry").json()["task_id"], range(2)))
    assert ids[0] == ids[1] != original
    fresh = wait_status(store, ids[0], {"done"})
    assert fresh.parent_task_id is None and fresh.metadata["retry_of"] == original
    assert fresh.state["contract"]["objective"] == "Check opening hours"
    assert fresh.state["contract"]["constraints"] == ["Use the public list"]
    assert fresh.state["guidance"][0]["content"] == "Only the north branch."
    assert fresh.state["steps"] == [] and store.get(child).parent_task_id == original
    assert store.get(original).result["outcome"] == "partial"


@pytest.mark.parametrize("outcome,effect", [
    ("partial", "write"), ("blocked", "unknown"), ("uncertain", "read"), ("submitted", "read"),
    ("failed", "write"),
])
def test_candidate_with_possible_external_effect_cannot_be_retried(drawer, outcome, effect):
    client, store, _, _ = drawer
    root = job(store)
    child = store.create(user_id="u", handler_name="mcp_tool", title="Operation",
                         parent_task_id=root, visible_to_user=False)
    store.mark_done(child, result={"receipt": {"effect": effect}})
    if outcome == "failed":
        store.mark_failed(root, error="Failed after dispatch")
    else:
        store.mark_done(root, result={"outcome": outcome})
    url = f"/api/tasks/{root}/work"
    assert client.get(url).json()["task"]["retry_state"] == "possible_write"
    assert client.post(url + "/retry").status_code == 409
    assert client.post(f"/api/tasks/{child}/work/retry").status_code == 404
    assert store.retry_for(root, "u") is None


def test_foreign_hidden_or_running_work_is_not_retried(drawer):
    client, store, _, _ = drawer
    for root in (job(store, user="other"), job(store, visible=False)):
        store.mark_failed(root, error="No result")
        assert client.post(f"/api/tasks/{root}/work/retry").status_code == 404
    root = job(store)
    assert client.post(f"/api/tasks/{root}/work/retry").status_code == 409
    store.mark_failed(root, error="No result")
    assert client.get(f"/api/tasks/{root}/work").json()["task"]["retry_state"] == "available"


@pytest.mark.parametrize("phase,action", [
    ("user_pause", "retry"), ("budget_exhausted", "close_expired"),
    ("waiting_capability", "close_expired"),
])
def test_expired_pause_uses_existing_finish_without_dispatch(drawer, phase, action):
    client, store, _, _ = drawer
    deadline = time.time() - 3
    state = dict(harness_version=1, active_seconds=2, epoch=1, expires_at=deadline,
                 steps=[], plan=[], profile="reader", limits={}, pending={
                     "skill": "gone_reader", "effect": "read", "child_id": None})
    root = job(store, state=state)
    store.runtime_transition(root, status="paused", phase=phase)
    url = f"/api/tasks/{root}/work"
    task = client.get(url).json()["task"]
    assert task["work"]["expires_at"] == deadline and task["work"]["expired"]
    assert task["retry_state"] == "available"
    assert client.post(url + "/control", json={"action": "resume"}).status_code == 409
    if action == "retry":
        fresh = client.post(url + "/retry").json()["task_id"]
        assert fresh != root and client.post(url + "/retry").json()["task_id"] == fresh
        assert wait_status(store, fresh, {"done"}).state["expires_at"] > time.time()
    else:
        response = client.post(url + "/control", json={"action": action})
        assert response.status_code == 200 and response.json()["task"]["status"] == "done"
    old = store.get(root)
    assert old.state["expires_at"] == deadline and old.state["limits"] == {}
    assert old.result["content"] == "This work expired while waiting."
    assert store.list_children(root) == []


def test_future_deadline_and_possible_write_on_expiry(drawer):
    client, store, _, _ = drawer
    deadline = time.time() + 3600
    state = dict(harness_version=1, active_seconds=0, epoch=1, expires_at=deadline,
                 pending={"skill": "send", "effect": "write"})
    root = job(store, state=state)
    store.runtime_transition(root, status="paused", phase="user_pause")
    url = f"/api/tasks/{root}/work"
    assert client.get(url).json()["task"]["work"]["expired"] is False
    assert client.post(url + "/control", json={"action": "close_expired"}).status_code == 409
    assert client.post(url + "/retry").status_code == 409
    state["expires_at"] = time.time() - 1
    store.runtime_transition(root, status="paused", phase="user_pause", state=state,
                             expected="paused")
    assert client.get(url).json()["task"]["retry_state"] == "possible_write"
    assert client.post(url + "/retry").status_code == 409
    assert store.get(root).status == "paused"
