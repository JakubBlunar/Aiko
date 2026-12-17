"""Fresh installs use the packaged Aiko rig without a Live2D directory."""

import hashlib
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.persona import bundled_avatar
from app.core.session.avatar_mixin import AvatarMixin
from app.core.session.session_controller import _load_avatar_profile
from app.web.rest.tasks_files_routes import register


def _client(profile):
    session = SimpleNamespace(
        _avatar=profile,
        _avatar_settings_runtime={},
        current_circadian_period=lambda: "morning",
        resolve_auto_outfit=lambda: "day",
    )
    session.avatar_payload = lambda: AvatarMixin.avatar_payload(session)
    app = FastAPI()
    register(app, session, None, None, None)
    return TestClient(app)


def test_empty_install_can_fetch_the_reviewed_rig_and_license(tmp_path):
    profile = _load_avatar_profile(tmp_path, "Alexia.model3.json")
    with _client(profile) as client:
        avatar = client.get("/api/avatar").json()["avatar"]
        assert avatar["loaded"] and not avatar["entry_filename"]
        assert avatar["capabilities"]["has_pajamas_hooded"]
        assert avatar["reaction_mapping"] and avatar["reaction_affect_targets"]
        assert len(avatar["expressions"]) == 16
        assert [m["name"] for m in avatar["motions"]["Tap"]] == ["nod", "shake", "bow"]
        response = client.get("/api/avatar/rig", params={"v": avatar["rig_revision"]})
        assert response.headers["content-encoding"] == "gzip"
        assert hashlib.sha256(response.content).hexdigest() == avatar["rig_revision"]
        assert "/api/avatar/rig/license" in response.headers["link"]
        license_text = client.get("/api/avatar/rig/license").text
        assert "watermark" in license_text and "Noncommercial" in license_text


def test_only_alexia_exposes_the_alternate_renderer(tmp_path):
    for name in ("Other.model3.json", "Alexia.model3.json"):
        root = tmp_path / name.split(".")[0]
        root.mkdir()
        (root / name).write_text('{"Version":3,"FileReferences":{}}', encoding="utf-8")
        with _client(_load_avatar_profile(root, name)) as client:
            avatar = client.get("/api/avatar").json()["avatar"]
            assert avatar["entry_filename"] == name
            assert ("rig_revision" in avatar) == name.startswith("Alexia.")


def test_package_without_license_is_not_offered(tmp_path, monkeypatch):
    monkeypatch.setattr(bundled_avatar, "LICENSE", tmp_path / "missing.md")
    profile = _load_avatar_profile(tmp_path, "Alexia.model3.json")
    assert profile is None
    with _client(profile) as client:
        assert client.get("/api/avatar/rig").status_code == 404
        assert client.get("/api/avatar/rig/license").status_code == 404
