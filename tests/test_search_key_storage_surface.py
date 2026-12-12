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
