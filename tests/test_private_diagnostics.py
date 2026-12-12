"""Fictional privacy decisions, diary writes, retention, and user-controlled clearing."""
import logging
from pathlib import Path
from unittest.mock import patch

from app.core.infra import crash_logging, diagnostic_files
from app.core.memory.fact_check_privacy import scrub_claim_for_search
from test_diary_worker import _FakeLLM, _make_worker
from test_web_server_settings import _build_client


def test_private_text_toggle_controls_actual_writes(caplog, monkeypatch):
    client, _, _ = _build_client()
    monkeypatch.setattr(crash_logging, "private_text_enabled", False)
    caplog.set_level(logging.INFO)
    name = "MarigoldFixture"
    blocked = "RefusedFixture@example.invalid"
    remaining = "CopperFixture sculptures"
    diary = "The PaperFixture drawing stayed on the table."
    with patch("app.web.rest.sessions_settings_routes.persist_user_overrides") as save:
        for enabled in (False, True, False):
            if enabled or save.call_count:
                response = client.patch("/api/settings", json={
                    "logging": {"private_text_enabled": enabled}})
                assert response.json()["logging"]["private_text_enabled"] is enabled
                save.assert_called_with({"logging": {"private_text_enabled": enabled}})
            caplog.clear()
            assert scrub_claim_for_search(blocked, require_intact=True) is None
            assert scrub_claim_for_search(blocked) is None
            assert scrub_claim_for_search(f"{name} {remaining}", user_names=[name]) == remaining
            assert _make_worker(llm=_FakeLLM(diary)).run()["fired"] == 1
            assert "BLOCK reason=email" in caplog.text and "REDACT" in caplog.text
            for marker in (blocked, name, remaining, diary):
                assert (marker in caplog.text) is enabled


def test_retention_and_clear_only_owned_files(tmp_path, monkeypatch):
    current = tmp_path / "crashlog.txt"
    monkeypatch.setattr(crash_logging, "CRASH_LOG_PATH", current)
    monkeypatch.setattr(diagnostic_files, "CRASH_LIMIT", 128)
    current.write_text("old report" * 20)
    with current.open("ab") as live:
        crash_logging._write_line({"test": "new report"})
        live.write(b"fault marker\n")
    assert len((tmp_path / "crashlog.txt.1").read_bytes()) == 128
    assert "new report" in current.read_text() and "fault marker" in current.read_text()
    for i in range(6):
        (tmp_path / f"crash-20261010-111111-{i}.dmp").write_bytes(b"fixture")
    diagnostic_files.prune_dumps(tmp_path)
    assert len(list(tmp_path.glob("*.dmp"))) == 3
    for name in ("app.log.1", "app.log", "prompt-cache.jsonl"):
        (tmp_path / name).write_text("private fixture")
    retained = ("chat_sessions.db", "crash-important.dmp", "app.log.notes")
    for name in retained:
        (tmp_path / name).write_text("leave intact")
    client, _, _ = _build_client()
    with (tmp_path / "app.log").open("ab") as active:
        assert client.delete("/api/logs/diagnostic-files").json() == {"cleared": 8}
        active.write(b"next entry")
    assert current.stat().st_size == 0
    assert (tmp_path / "app.log").read_bytes() == b"next entry"
    assert all((tmp_path / name).read_text() == "leave intact" for name in retained)
    assert not list(Path(tmp_path).glob("crash-2*.dmp"))
