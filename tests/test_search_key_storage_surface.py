from types import SimpleNamespace
from unittest.mock import Mock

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


def test_wikidata_is_explicit_persisted_and_fail_closed(monkeypatch):
    import pytest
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
        validate_settings_patch({"search": {"wikidata_enabled": "true"}})
    with pytest.raises(RuntimeError):
        session.reconfigure_search({"wikidata_enabled": True})
    assert not session._search_public_snapshot()["wikidata_enabled"]
    persist.side_effect = None
    for value in (True, False):
        patch = {"wikidata_enabled": value}
        validate_settings_patch({"search": patch})
        assert session.reconfigure_search(patch)["wikidata_enabled"] is value
        assert persist.call_args.args[0]["search"]["wikidata_enabled"] is value
