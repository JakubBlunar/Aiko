"""Passive readiness through the real routes, with a fictional local model."""
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
import weakref

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.brain.loop import BrainLoop
from app.core.session.voice_mixin import VoiceMixin
from app.core.session.web_facade_mixin import WebFacadeMixin
from app.web.rest.sessions_settings_routes import register


class Session(VoiceMixin, WebFacadeMixin):
    session_key = "fiction"
    _effective_chat_model = "fiction-model"
    _chat_provider = "ollama"
    _context_window = 4096

    def __init__(self):
        self._settings = SimpleNamespace(agent=SimpleNamespace(tasks_enabled=False),
                                         tts=SimpleNamespace(enabled=False))
        self._memory_settings = SimpleNamespace(enabled=False)
        self._chat_client = Mock()
        self._worker_client_inner = self._chat_client
        self._chat_client.list_models.return_value = [self._effective_chat_model]


def routes(session):
    app = FastAPI()
    register(app, session, None, None, None)
    return TestClient(app)


def test_liveness_and_readiness_during_warmup_and_after_recovery():
    session = Session()
    entered, release = Event(), Event()

    def warm(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        raise RuntimeError("private-provider-details")

    session._chat_client.chat.side_effect = warm
    client = routes(session)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(session.prewarm_runtime)
        try:
            assert entered.wait(5)
            assert client.get("/api/health").json() == {"ok": True, "session_key": "fiction"}
            response = client.get("/api/ready").json()
            assert isinstance(response["build_id"], str) and response["build_id"]
            assert response["warmup"] == "running" and not response["ready"]
            session._chat_client.list_models.assert_called_once()
            assert session._chat_client.chat.call_args.kwargs["options"] == {"num_ctx": 4096}
        finally:
            release.set()
        job.result(timeout=5)

    response = client.get("/api/ready")
    assert response.json()["warmup"] == "failed"
    assert "private-provider-details" not in response.text
    session._chat_client.chat.side_effect = None
    session.prewarm_runtime()
    assert client.get("/api/ready").json()["ready"]
    session._chat_client.list_models.return_value = []
    session.prewarm_runtime()
    response = client.get("/api/ready").json()
    assert response["missing_chat_model"] == "fiction-model" and not response["ready"]
    session._chat_client.list_models.side_effect = OSError("private-token")
    with pytest.raises(RuntimeError):
        session.prewarm_runtime()
    assert session.runtime_readiness()["warmup"] == "failed"


def test_web_entry_starts_listening_before_warming(monkeypatch):
    from app.web import __main__ as entry

    import json
    import time
    from urllib.request import urlopen

    from app.web.runner import WebServerRunner

    session = Session()
    session.shutdown = Mock()
    runner = WebServerRunner(routes(session).app, port=0)
    observed = []

    def warm(*args, **kwargs):
        # The production runner binds on its own thread. Port zero keeps this
        # test independent of the installed companion and other pytest runs.
        deadline = time.monotonic() + 5
        while not getattr(runner._server, "started", False):
            if time.monotonic() >= deadline:
                raise TimeoutError("health listener did not start during warmup")
            time.sleep(0.01)
        port = runner._server.servers[0].sockets[0].getsockname()[1]
        for path in ("health", "ready"):
            with urlopen(f"http://127.0.0.1:{port}/api/{path}", timeout=2) as response:
                observed.append(json.load(response))

    session._chat_client.chat.side_effect = warm
    monkeypatch.setattr(entry, "pin_backend_source", lambda: None)
    monkeypatch.setattr(entry, "_apply_env_overrides", lambda settings: None)
    monkeypatch.setattr(entry.signal, "signal", lambda number, handler: handler())
    for name in ("configure_logging_full", "install_global_exception_hooks",
                 "log_native_runtime_inventory"):
        monkeypatch.setattr(f"app.core.infra.crash_logging.{name}", Mock())
    monkeypatch.setattr("app.core.infra.settings.load_settings", lambda: SimpleNamespace())
    monkeypatch.setattr("app.core.session.session_controller.SessionController", lambda _: session)
    monkeypatch.setattr("app.web.server.create_web_app", lambda _: object())
    monkeypatch.setattr("app.web.runner.WebServerRunner", lambda *a, **k: runner)
    assert entry.main() == 0
    assert observed[0] == {"ok": True, "session_key": "fiction"}
    assert observed[1]["warmup"] == "running"
    assert session.runtime_readiness()["ready"]
    session.shutdown.assert_called_once()


def test_retrieval_consumer_and_current_conversation_refresh_independently():
    session = Session()
    session.prewarm_runtime()
    session._memory_settings.enabled = True
    session._rag_retriever = None
    session._brain_loop = BrainLoop()
    session._task_orchestration_enabled = True
    future = Future()
    session._timed_out_turn = ("fiction", weakref.ref(future))
    session._failed_turn_session = "another"
    client = routes(session)
    snapshot = client.get("/api/ready").json()
    assert snapshot["retrieval"] == "unavailable" and snapshot["brain"] == "stopped"
    assert snapshot["timed_out_turn_pending"] and not snapshot["last_turn_error"]
    session._brain_loop.start()
    try:
        session._rag_retriever = object()
        future.set_result("private reply")
        assert client.get("/api/ready").json()["ready"]
        session._failed_turn_session = session.session_key
        snapshot = client.get("/api/ready").json()
        assert snapshot["last_turn_error"] and snapshot["brain"] == "alive"
        session.session_key = "other"
        assert client.get("/api/ready").json()["reasons"] == []
    finally:
        session._brain_loop.stop()
    assert session.runtime_readiness()["brain"] == "stopped"
