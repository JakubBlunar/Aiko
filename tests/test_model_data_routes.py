from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.core.infra.settings import LlmEmbedding, LlmProvider, LlmRoute, LlmSettings, load_settings
from app.core.session.llm_clients_mixin import LlmClientsMixin
from app.core.session.llm_settings_mixin import LlmSettingsMixin
from app.llm.embedder import build_embedder
from app.llm.route_privacy import loopback, model_post, origin
from tests.test_web_server_presence_activity import _build_client


class Host(LlmSettingsMixin, LlmClientsMixin):
    pass


@pytest.fixture
def setup():
    host = Host()
    local = LlmProvider("local", "My computer", "ollama", "http://127.0.0.1:11434")
    outside = LlmProvider("remote", "Other computer", "ollama", "https://models.example/v1")
    routes = {role: LlmRoute("remote", "fixture") for role in
              ("main_chat", "worker_default", "workflow", "live_policy")}
    llm = LlmSettings([local, outside], routes, LlmEmbedding("local", "vector"))
    host._settings = SimpleNamespace(llm=llm, agent=SimpleNamespace(worker_llm_gate_enabled=False))
    host._chat_client = Mock(base_url=outside.base_url)
    host._embedder = build_embedder(llm)
    host._build_workflow_client = Mock(return_value=Mock(base_url=outside.base_url))
    host._build_live_policy_raw_client = Mock(return_value=Mock(base_url=outside.base_url))
    host._install_worker_clients(host._chat_client)
    api, session = _build_client()
    for name in ("model_data_routes", "set_model_data_route", "list_providers", "list_routes"):
        setattr(session, name, getattr(host, name))
    yield host, api
    host._embedder.close()


def test_runtime_routes_and_worker_consent(setup):
    host, api = setup
    endpoint = "/api/llm/data-routes"
    rows = api.get(endpoint).json()["routes"]
    assert {r["role"] for r in rows if r["external"]} == {
        "main_chat", "worker_default", "workflow", "live_policy",
    }
    worker = host._maintenance_client.bind_target()
    for proxy in (worker, host._worker_client):
        with pytest.raises(PermissionError):
            proxy.chat_json(messages=[{"content": "Fictional transcript"}])
    host._chat_client.chat_json.assert_not_called()
    permit = {"provider_id": "remote", "origin": "https://models.example", "confirmed": True}
    assert api.put(endpoint + "/worker_default", json=permit).status_code == 200
    with pytest.raises(PermissionError):
        host._live_policy_client.chat(messages=[])
    assert api.put(endpoint + "/live_policy", json=permit).status_code == 200
    host._live_policy_client.chat(messages=[])
    worker.chat_json(messages=[{"content": "Fictional transcript"}])
    host._chat_client.chat_json.assert_called_once()
    assert load_settings(read_only=True).llm.approved_origins["worker_default"] == permit["origin"]
    with patch("requests.post") as post:
        target_url = host._chat_client.base_url
        host._chat_client.chat.side_effect = lambda **kw: model_post(target_url, **kw)
        worker.chat(json={"fixture": 1})
        assert post.call_args.kwargs["allow_redirects"] is False
    host._chat_client.base_url = "https://second.example"
    with pytest.raises(PermissionError):
        host._worker_client.chat_json(messages=[])
    host._chat_client.base_url = "https://models.example/v1"
    revoked = api.put(endpoint + "/worker_default", json={**permit, "confirmed": False})
    assert revoked.status_code == 200
    with pytest.raises(PermissionError):
        worker.chat(messages=[])


def test_embedding_save_reload_send_and_revoke(setup):
    host, api = setup
    endpoint = "/api/llm/data-routes/embedding"
    payload = {"provider_id": "remote", "origin": "https://models.example", "model": "vector"}
    assert api.put(endpoint, json=payload).status_code == 400
    assert host._settings.llm.embedding.provider_id == "local"
    assert api.put(endpoint, json={**payload, "origin": "https://stale.example",
                                   "confirmed": True}).status_code == 400
    rows = api.put(endpoint, json={**payload, "confirmed": True}).json()["routes"]
    embedding = next(row for row in rows if row["role"] == "embedding")
    assert embedding["restart_needed"] and not embedding["external"]
    assert load_settings(read_only=True).llm.embedding.provider_id == "remote"
    embedder = build_embedder(host._settings.llm)
    try:
        with patch.object(embedder._session, "post") as post:
            post.return_value.json.return_value = {"embedding": [1.0, 0.0]}
            embedder.embed("A fictional message")
            assert post.call_args.kwargs["allow_redirects"] is False
            assert api.put(endpoint, json={**payload, "confirmed": False}).status_code == 200
            with pytest.raises(PermissionError):
                embedder.embed("A different passage")
            assert post.call_count == 1
    finally:
        embedder.close()


def test_route_display_never_includes_url_credentials_or_private_query():
    assert not origin("https://name:password@models.example")
    assert origin("https://Models.example:443/api?key=fixture") == "https://models.example"
    assert loopback("http://[::1]:11434") and loopback("http://127.0.0.2")
    assert not loopback("http://192.168.1.10")
