import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core.infra import settings
from tests.test_web_server_presence_activity import _build_client as build_socket_client
from tests.test_web_server_settings import _build_client


def test_revision_serializes_merges_replacements_pruning_and_legacy_migration(tmp_path):
    path = tmp_path / "user.json"
    assert settings.settings_revision(path=path) == 0
    path.write_text('{"audio":{"microphone_device":"legacy"},"retired":true}')
    settings._migrate_legacy_audio_keys(path)
    assert settings.settings_revision(path=path) == 1
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda i: settings.persist_user_overrides(
            {"memory": {f"field{i}": i}}, path=path,
        ), range(8)))
    settings.replace_user_override(("memory", "field4"), None, path=path)
    assert settings.prune_user_override_keys("retired", path=path) == ["retired"]
    assert settings.prune_user_override_keys("retired", path=path) == []
    disk = json.loads(path.read_bytes())
    assert disk["settings_revision"] == 11
    assert disk["memory"] == {f"field{i}": i for i in range(8) if i != 4}
    settings.persist_user_overrides({"settings_revision": 999}, path=path)
    assert settings.settings_revision(path=path) == 12


@pytest.mark.parametrize("extra", [
    {"toolz": {"enabled": False}}, {"tools": {"get_tiem": False}},
    {"logging": {"ui_log_max_batch": "many"}}, {"weather": {"latitude": 51}},
    {"memory": {"enabled": True, "unknown": "secret-value"}},
    {"settings_revision": 45}, {"logging": {"ui_log_categories": {"bad": True}}},
    {"tts": {"device": "no-device"}}, {"tts": {"provider": "missing-provider"}},
])
def test_bad_keys_and_unapplied_values_fail_before_mutation(tmp_path, monkeypatch, extra):
    path = tmp_path / "user.json"
    monkeypatch.setattr(settings, "USER_CONFIG_PATH", path)
    client, session, _ = _build_client()
    response = client.patch("/api/settings", json={"chat": {"model": "changed"}, **extra})
    assert response.status_code == 400
    assert "secret-value" not in response.text
    session.set_chat_model.assert_not_called()
    assert not path.exists()


def test_patch_read_restart_and_ws_hello_share_committed_revision(tmp_path, monkeypatch):
    path = tmp_path / "user.json"
    monkeypatch.setattr(settings, "USER_CONFIG_PATH", path)
    client, _, _ = _build_client()
    assert client.get("/api/settings").json()["settings_revision"] == 0
    updated = client.patch("/api/settings", json={
        "proactive": {"typed_when_away": True}, "endpointing": {"phrase_silence_seconds": 1.7},
        "logging": {"ui_log_enabled": True},
    })
    assert updated.status_code == 200, updated.text
    revision = updated.json()["settings_revision"]
    assert revision > 0 and json.loads(path.read_bytes())["settings_revision"] == revision
    restored = settings.load_settings(read_only=True)
    assert restored.agent.proactive_typed_when_away and restored.logging.ui_log_enabled
    assert restored.endpointing.phrase_silence_seconds == 1.7
    fresh, _, _ = _build_client()
    assert fresh.get("/api/settings").json()["settings_revision"] == revision
    socket_client, _ = build_socket_client()
    with socket_client.websocket_connect("/ws") as socket:
        assert socket.receive_json()["settings_revision"] == revision
