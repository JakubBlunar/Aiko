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
        call_tool=lambda *args, **kw: calls.append((args, kw)) or SimpleNamespace(
            isError=False, content=[]),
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


def test_debug_snapshot_uses_host_classification_generation_and_work_history():
    import asyncio
    import json
    from unittest.mock import AsyncMock

    from app.mcp.client.manager import ExternalMcpManager
    from app.mcp.server_tools.resource_file_tools import register

    fake = SimpleNamespace
    server = fake(id="browser", expose_tools=[], disabled_tools=[])
    state = fake(server=server, generation="v1")
    tool = fake(name="browser_snapshot", description="Snapshot", inputSchema={"type": "object"},
                annotations=fake(readOnlyHint=True))
    asyncio.run(ExternalMcpManager._refresh_tools(None, state, fake(
        list_tools=AsyncMock(return_value=fake(tools=[tool])))))
    assert state.tools[0].effect == "unknown"
    calls = []

    def dispatch(*args, generation):
        calls.append(generation)
        return fake(content=[], isError=False)

    manager = fake(list_available_tools=lambda: state.tools, call_tool=dispatch)
    fixture = _Fixture()
    commands = {}

    def capture(fn):
        commands[fn.__name__] = fn
        return fn

    try:
        fixture.session._external_mcp_manager = manager
        fixture.orch.register_handler(McpToolHandler(
            manager=manager, resolve_approval=lambda _: "ask"))
        register(fake(tool=lambda: capture, resource=lambda _: capture), fixture.session)
        call = commands["call_external_mcp_tool"]
        assert "error" in json.loads(call("browser", tool.name, generation="old"))
        task_id = json.loads(call("browser", tool.name))["task_id"]
        fixture.orch.wait_for_task(task_id, timeout=2)
        assert fixture.store.get(task_id).status == "awaiting_input"
        assert not calls
        state.tools = [McpToolDescriptor(
            "browser", tool.name, "", tool.inputSchema, generation="v2")]
        fixture.orch.answer(task_id, "approve")
        fixture.orch.wait_for_task(task_id, timeout=2)
        assert not calls and fixture.store.get(task_id).status == "failed"
        task_id = json.loads(call("browser", tool.name))["task_id"]
        fixture.orch.wait_for_task(task_id, timeout=2)
        fixture.orch.answer(task_id, "approve")
        fixture.orch.wait_for_task(task_id, timeout=2)
        assert calls == ["v2"]
        assert fixture.store.get(task_id).result["receipt"]["status"] == "acknowledged"
    finally:
        fixture.close()
