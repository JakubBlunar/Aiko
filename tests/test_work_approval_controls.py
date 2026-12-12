"""An approval shown in Work authorizes the operation described on its card."""

from types import SimpleNamespace

from app.core.session.task_orchestration_mixin import TaskOrchestrationMixin
from app.core.tasks.handlers.mcp_tool import McpToolHandler
from app.mcp.client.manager import McpToolDescriptor
from test_web_server_tasks import _Fixture


def test_work_approval_choices_and_session_revocation():
    fixture = _Fixture()
    calls = []
    descriptor = McpToolDescriptor("notes", "save_note", "Save note", {"type": "object"}, "write")
    manager = SimpleNamespace(
        list_available_tools=lambda: [descriptor],
        call_tool=lambda *args: calls.append(args) or SimpleNamespace(isError=False, content=[]),
    )
    host = TaskOrchestrationMixin()
    host._settings = SimpleNamespace(agent=SimpleNamespace(task_approval_mode="ask"))
    host._approved_capabilities = set()
    fixture.session.approvals_state = host.approvals_state
    fixture.session.revoke_session_grant = host.revoke_session_grant
    handler = McpToolHandler(manager=manager, resolve_approval=host._resolve_task_approval,
                             mark_session_approved=host._mark_capability_session_approved)
    fixture.orch.register_handler(handler)
    args = {"server_id": "notes", "tool_name": "save_note", "tool_args": {
        "folder": "orchard", "headers": [{"apiKey": "private-fixture-key"}],
    }}
    client = fixture.client
    try:
        for index, choice in enumerate(["deny", "approve", "approve all"]):
            tid = fixture.spawn(handler.name, args=args)
            url = f"/api/tasks/{tid}"
            snapshot = client.get(url).json()
            assert "private-fixture-key" not in str(snapshot)
            approval = snapshot["task"]["input_request"]["approval"]
            assert approval["tool"] == "save_note" and approval["server"] == "notes"
            assert approval["arguments"]["folder"] == "orchard"
            assert approval["arguments"]["headers"] == [{"apiKey": "[redacted]"}]
            invalid = client.post(url + "/answer", json={"input": "yes, but only north"})
            assert invalid.status_code == 400
            assert client.post(url + "/answer", json={"input": choice}).status_code == 200
            fixture.orch.wait_for_task(tid, timeout=2.0)
            assert len(calls) == index
        grants = client.get("/api/work/approval-grants").json()["grants"]
        assert len(grants) == 1
        assert fixture.store.get(fixture.spawn(handler.name, args=args)).status == "done"
        assert client.post("/api/work/approval-grants/revoke",
                           json={"grant": grants[0]}).json() == {"grants": []}
        tid = fixture.spawn(handler.name, args=args)
        assert fixture.store.get(tid).status == "awaiting_input"
        assert len(calls) == 3
    finally:
        fixture.close()
