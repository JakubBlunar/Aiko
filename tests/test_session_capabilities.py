from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.session.tools_registry_mixin import ToolsRegistryMixin
from app.llm.tools.base import ToolRegistry, ToolSchema
from app.web.rest.session_capabilities import chat_destination
from app.web.rest.sessions_settings_routes import register


@pytest.mark.parametrize(("url", "host", "local"), [
    ("http://127.9.8.7", "127.9.8.7", True),
    ("http://LOCALHOST.:11434", "localhost.", True),
    ("http://[::1]:11434", "::1", True),
    ("http://192.168.1.5:8080", "192.168.1.5", False),
    ("https://key@models.example/api?key=private", "models.example", False),
    ("", None, None),
])
def test_chat_destination_reveals_only_host(url, host, local):
    assert chat_destination(url) == {"host": host, "local": local}


def test_session_capabilities_follow_runtime_changes():
    session = MagicMock()
    session._tool_registry = ToolRegistry()
    registry_names = ToolsRegistryMixin.available_tool_names
    session.available_tool_names.side_effect = lambda: registry_names(session)
    session._plugin_tool_families = {}
    session._chat_client = SimpleNamespace(base_url="https://models.example/chat")
    session._brain_search_provider = SimpleNamespace(name="langsearch")
    for name in ("web_search", "recall", "recall_concept", "go_to_scene"):
        tool = SimpleNamespace(schema=lambda name=name: ToolSchema(name, "Example", {}))
        session._tool_registry.register(tool)
    resource = {"name": "Sketches", "path": "/tmp/sketches", "mode": "read_only", "scope": ["ink"]}
    browser = {"id": "browser", "phase": "starting", "enabled": True, "access": []}
    files = {"id": "filesystem", "phase": "ready", "enabled": True, "access": [resource]}
    plugins = {"enabled": True, "plugins": [files, browser]}
    session.plugins.snapshot.return_value = plugins
    app = FastAPI()
    register(app, session, MagicMock(), MagicMock(), MagicMock())
    with TestClient(app) as client:
        def read():
            response = client.get("/api/session-capabilities")
            assert response.status_code == 200
            return response.json()

        first = read()
        assert first == {
            "families": ["recall", "web", "world"], "search_provider": "langsearch",
            "chat": {"host": "models.example", "local": False}, "plugins_known": True,
            "browser_connected": False, "folders": [resource],
        }
        session._chat_client.base_url = "http://[::1]:11434"
        session._tool_registry = ToolRegistry()
        files["phase"] = "applying"
        browser["phase"] = "ready"
        second = read()
        assert second["chat"]["local"] and second["browser_connected"]
        assert second["folders"] == [] and second["families"] == []
        assert second["search_provider"] is None
        plugins["enabled"] = False
        assert not read()["browser_connected"]
        session.plugins = None
        assert not read()["plugins_known"]
