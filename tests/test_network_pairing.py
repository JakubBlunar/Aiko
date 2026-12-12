from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.infra import network_pairing, settings
from app.mcp.runner import McpServerRunner
from app.web.runner import WebServerRunner
from tests.test_web_server_presence_activity import _build_client


@pytest.fixture
def network(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "USER_CONFIG_PATH", tmp_path / "user.json")
    client, session = _build_client()
    WebServerRunner(client.app, host="0.0.0.0")
    session.list_sessions.return_value = []
    return client


def test_local_operator_key_published_once(tmp_path):
    path = tmp_path / "pair"
    with ThreadPoolExecutor(max_workers=8) as pool:
        keys = set(pool.map(lambda _: network_pairing.operator_key(path), range(32)))
    assert keys == {path.read_text()}
    assert len(keys.pop()) == 43
    assert list(tmp_path.iterdir()) == [path]


def test_web_pairing_normal_cookie_reconnect_and_rotation(network):
    client = network
    assert client.get("/api/health").json() == {"ok": True}
    assert client.get("/api/pairing/status").json() == {"required": True, "paired": False}
    for path in ("/api/sessions", "/api/ready", "/attachment-files/example", "/persona-text/test"):
        assert client.get(path).status_code == 401
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pytest.fail("unpaired socket accepted")
    denied = client.post("/api/pairing", headers={"Authorization": "Bearer incorrect"})
    assert denied.status_code == 401
    secret = network_pairing.operator_key()
    response = client.post("/api/pairing", headers={"Authorization": "Bearer " + secret})
    assert response.status_code == 200 and secret not in response.text
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/pairing/status").json()["paired"]
    assert client.get("/api/sessions").json()["sessions"] == []
    with client.websocket_connect("/ws", headers={"origin": "http://testserver"}) as ws:
        assert ws.receive_json()["type"] == "hello"
    network_pairing.pairing_path().unlink()
    assert client.get("/api/sessions").status_code == 401


def test_desktop_origin_bearer_and_websocket_without_cookies(network):
    client = network
    origin = "tauri://localhost"
    grant = client.post("/api/pairing", headers={
        "Origin": origin, "Authorization": "Bearer " + network_pairing.operator_key(),
    }).json()["credential"]
    client.cookies.clear()
    headers = {"Origin": origin, "Authorization": "Bearer " + grant}
    response = client.get("/api/sessions", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["cache-control"] == "private, no-store"
    with client.websocket_connect("/ws", headers={"Origin": origin},
                                  subprotocols=["aiko.paired", grant]) as ws:
        assert ws.accepted_subprotocol == "aiko.paired"
        assert ws.receive_json()["type"] == "hello"
    assert client.get("/api/sessions", params={"token": grant}).status_code == 401
    assert client.get("/api/sessions", headers={
        "Origin": "https://unrelated.example", "Authorization": "Bearer " + grant,
    }).status_code == 401


def test_published_mcp_uses_operator_credential_only(network):
    network.get("/api/pairing/status")
    # Capture the actual ASGI application the debug runner hands to uvicorn.
    probe = FastAPI()

    @probe.get("/sse")
    def endpoint():
        return {"ok": True}

    class Server:
        def __init__(self, config):
            self.app = config.app

        async def serve(self):
            pass

    runner = McpServerRunner(Mock(sse_app=lambda: probe), host="::")
    with patch("uvicorn.Server", Server):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(runner._run).result(timeout=10)
    client = TestClient(runner._server.app)
    assert client.get("/sse").status_code == 401
    operator = network_pairing.operator_key()
    web_token = network_pairing.issue_web_session(operator)
    assert client.get("/sse", headers={"Authorization": "Bearer " + web_token}).status_code == 401
    response = client.get("/sse", headers={"Authorization": "Bearer " + operator})
    assert response.json() == {"ok": True}


def test_loopback_needs_no_key(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "USER_CONFIG_PATH", tmp_path / "user.json")
    client, _ = _build_client()
    WebServerRunner(client.app, host="::1")
    assert client.get("/api/pairing/status").json() == {"required": False, "paired": True}
    assert client.get("/api/health").json() == {"ok": True}
    assert not network_pairing.pairing_path().exists()
