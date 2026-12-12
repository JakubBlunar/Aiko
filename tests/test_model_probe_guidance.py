from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from app.core.session.llm_settings_mixin import LlmSettingsMixin
from app.llm.probe_errors import classify_probe_error


@pytest.mark.parametrize(("status", "body", "expected"), [
    (400, "maximum context length exceeded", "context_length"),
    (500, "CUDA out of memory", "out_of_memory"),
    (401, "unexpected response", "unauthorized"),
    (404, "missing", "not_found_model"),
    (429, "slow down", "rate_limited"),
    (502, "upstream problem", "unknown"),
])
def test_probe_reads_provider_category_without_echoing_body(status, body, expected):
    response = requests.Response()
    response.status_code = status
    response._content = body.encode()
    exc = requests.HTTPError("probe failed", response=response)
    assert classify_probe_error(exc) == (expected, "probe failed")


@pytest.mark.parametrize("kind", ["ollama", "openai_compatible"])
def test_settings_route_uses_the_draft_and_classifies_the_real_probe(monkeypatch, kind):
    session, probe = Mock(), Mock()
    session._find_llm_provider.return_value = SimpleNamespace(kind=kind)
    monkeypatch.setattr("app.core.session.llm_settings_mixin.build_probe_client",
                        lambda *a, **k: probe)
    probe.chat.side_effect = requests.Timeout("slow")
    result = LlmSettingsMixin.test_provider(session, "fiction", override_model="draft-model",
                                            override_context_window=4096)
    assert result["error_code"] == "timeout"
    assert result["model"] == "draft-model"
    assert probe.chat.call_args.kwargs["options"].get("num_ctx") == (
        4096 if kind == "ollama" else None
    )
    probe.close.assert_called_once()
