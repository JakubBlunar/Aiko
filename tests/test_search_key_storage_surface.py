from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra.settings import SearchSettings
from app.core.session.search_provider_mixin import SearchProviderMixin


def test_key_fallback_clear_and_environment_are_masked(monkeypatch):
    session = SearchProviderMixin()
    session._settings = SimpleNamespace(search=SearchSettings(provider="langsearch"))
    monkeypatch.setattr(session, "_rebuild_search_provider", Mock())
    monkeypatch.setattr(session, "_account_usage", lambda: SimpleNamespace(snapshot=lambda: {}))
    monkeypatch.setattr("app.core.session.search_provider_mixin.persist_user_overrides", Mock())
    monkeypatch.setenv("LANGSEARCH_API_KEY", "fiction-from-env")
    saved = session.reconfigure_search({"api_key": "fiction-file-secret"})
    assert saved["has_api_key"] and saved["key_in_file"] and not saved["environment_key"]
    assert "fiction-file-secret" not in repr(saved)
    cleared = session.reconfigure_search({"api_key": ""})
    assert cleared["environment_key"] and not cleared["key_in_file"]
    assert "fiction-from-env" not in repr(cleared)
    monkeypatch.delenv("LANGSEARCH_API_KEY")
    assert not session._search_public_snapshot()["has_api_key"]


@pytest.mark.parametrize("key", ["wikidata_enabled", "art_enabled", "art_images_enabled"])
def test_reference_settings_are_explicit_persisted_and_fail_closed(monkeypatch, key):
    from fastapi import HTTPException
    from app.web.rest.settings_patch import validate_settings_patch

    session = SearchProviderMixin()
    session._settings = SimpleNamespace(search=SearchSettings())
    monkeypatch.setattr(session, "_rebuild_search_provider", Mock())
    monkeypatch.setattr(session, "_account_usage", lambda: SimpleNamespace(snapshot=lambda: {}))
    persist = Mock(side_effect=OSError)
    monkeypatch.setattr("app.core.session.search_provider_mixin.persist_user_overrides", persist)
    monkeypatch.setattr("app.core.infra.secret_store.store_or_passthrough", lambda *_: "")
    with pytest.raises(HTTPException):
        validate_settings_patch({"search": {key: "true"}})
    with pytest.raises(RuntimeError):
        session.reconfigure_search({key: True})
    assert not session._search_public_snapshot()[key]
    persist.side_effect = None
    for value in (True, False):
        patch = {key: value}
        validate_settings_patch({"search": patch})
        assert session.reconfigure_search(patch)[key] is value
        assert persist.call_args.args[0]["search"][key] is value


def test_music_contact_opt_in_is_write_only_and_explicit(monkeypatch):
    from fastapi import HTTPException
    from app.web.rest.settings_patch import validate_settings_patch
    from app.web.server import _search_public_snapshot

    session = SearchProviderMixin()
    session._settings = SimpleNamespace(search=SearchSettings())
    monkeypatch.setattr(session, "_rebuild_search_provider", Mock())
    monkeypatch.setattr(session, "_account_usage", lambda: SimpleNamespace(snapshot=lambda: {}))
    persist = Mock(side_effect=OSError)
    monkeypatch.setattr("app.core.session.search_provider_mixin.persist_user_overrides", persist)
    monkeypatch.setattr("app.core.infra.secret_store.store_or_passthrough", lambda *_: "")
    for value in (True, None, "http://example.org", "private", "a@b.org\r\nX: bad"):
        with pytest.raises(HTTPException):
            validate_settings_patch({"search": {"musicbrainz_contact": value}})
    patch = {"musicbrainz_contact": "support@example.org"}
    validate_settings_patch({"search": patch})
    with pytest.raises(RuntimeError):
        session.reconfigure_search(patch)
    assert not session._search_public_snapshot()["musicbrainz_enabled"]
    persist.side_effect = None
    for changes in (patch, {"art_enabled": True}):
        snapshot = session.reconfigure_search(changes)
        assert snapshot["musicbrainz_enabled"] and "example.org" not in repr(snapshot)
        public = _search_public_snapshot(session._settings.search)
        assert public["musicbrainz_enabled"] and "example.org" not in repr(public)
        assert persist.call_args.args[0]["search"]["musicbrainz_contact"] == "support@example.org"
    assert not session.reconfigure_search({"musicbrainz_contact": ""})["musicbrainz_enabled"]
    assert persist.call_args.args[0]["search"]["musicbrainz_contact"] == ""
