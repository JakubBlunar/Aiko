"""Exercise plugin retention on real handler, SQLite and Work REST paths."""
import json
from types import SimpleNamespace as NS

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.tasks.handlers.mcp_tool import McpToolHandler
from app.web.rest.work_routes import register_work_routes
from test_browser_perception import _perception
from test_work_result_artifacts import setup


@pytest.mark.parametrize("enabled,name,body,error", [
    (True, "browser_snapshot", ' - button "Save" [ref=e1]', False),
    (False, "browser_snapshot", "unparseable tree fixture", False),
    (False, "browser_snapshot", "unparseable tree fixture", True),
    (True, "browser_click", 'Clicked\n### Page snapshot\n- button "Save" [ref=e1]', False),
])
def test_browser_raw_tree_never_becomes_a_source_or_unprocessed_result(
    tmp_path, monkeypatch, enabled, name, body, error,
):
    db, store, parent, child, artifacts = setup(tmp_path)
    monkeypatch.setattr("app.core.tasks.workflow.goal_workflow_handler._task_id_from_context",
                        lambda: child)
    handler = McpToolHandler(manager=NS(call_tool=lambda *_: NS(
        isError=error, content=[NS(text=body)])), result_artifacts=artifacts,
        middlewares=[_perception(enabled=enabled)])
    events = []
    handler.start({"server_id": "browser", "tool_name": name, "tool_args": {}}, events.append)
    assert artifacts.read(parent, child) is None
    outcome = events[-1]
    if error:
        assert body not in outcome.error
    else:
        assert outcome.result.get("content") != body
        assert body not in json.dumps(outcome.result)
    db._get_conn().close()


def test_source_deletion_checks_revision_and_ownership_and_keeps_other_evidence(tmp_path):
    db, store, parent, child, artifacts = setup(tmp_path)
    secret = "fictional orchard source"
    pointer = artifacts.save(child, secret)
    artifacts.save(child, "separate projection", view="projection")
    store.mark_done(child, result={"content": secret, "source_artifact": pointer})
    tasks = NS(store=store, orchestrator=NS(result_artifacts=artifacts))
    session = NS(user_id="other", tasks=tasks)
    app = FastAPI()
    register_work_routes(app, session)
    with TestClient(app) as client:
        url = f"/api/tasks/{child}/result/source"
        params = {"revision": pointer["revision"]}
        assert client.delete(url, params=params).status_code == 404
        session.user_id = "u"
        assert client.delete(url, params={"revision": "stale"}).status_code == 409
        assert artifacts.read(parent, child)["content"] == secret
        assert client.delete(url, params=params).json() == {"deleted": True}
        assert artifacts.read(parent, child) is None
        assert secret not in json.dumps(store.get(child).result)
        assert artifacts.read(parent, child, view="projection")["content"] == "separate projection"
        assert client.delete(url, params=params).json() == {"deleted": False}
        view = client.get(f"/api/tasks/{child}/result?reading=true").json()
        assert not view["has_source"] and not view["has_saved_output"]
        assert view["content"] == "Saved source deleted."
    db._get_conn().close()
