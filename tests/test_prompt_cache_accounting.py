"""Cache hits, measured misses and missing detail through the turn diagnostics."""

from unittest.mock import patch

import pytest

from app.llm.chat_client import ChatUsage
from app.llm.openai_compatible_client import OpenAICompatibleClient
from app.llm.token_usage import responses_usage
from scripts.prefix_break_report import report
from tests.test_openai_compatible_client import _sse_response
from tests.test_openai_stream_integrity import _client, _event
from tests.test_turn_runner_telemetry import _build_runner
from tests.test_turn_runner_tool_pass import _build_runner as build_tool_runner


@pytest.mark.parametrize("responses", [False, True])
@pytest.mark.parametrize(("detail", "expected"), [
    ({}, None), ({"cached_tokens": None}, None), ({"cached_tokens": True}, None),
    ({"cached_tokens": -3}, None), ({"cached_tokens": "missing"}, None),
    ({"cached_tokens": 0}, 0), ({"cached_tokens": 60}, 60),
])
def test_provider_cache_detail_and_denominator(responses, detail, expected):
    if responses:
        usage = responses_usage({"input_tokens": 120, "input_tokens_details": detail},
                                total_ms=1, done_reason="stop")
    else:
        usage = OpenAICompatibleClient._build_usage(
            usage_dict={"prompt_tokens": 120, "prompt_tokens_details": detail},
            finish_reason="stop", total_ms=1,
        )
    assert usage.cached_tokens == expected
    assert usage.cached_tokens_pct == (None if expected is None else 100 * expected / 120)
    assert ChatUsage(cached_tokens=0).cached_tokens_pct is None


def test_unreported_pass_keeps_total_unknown_across_retries():
    warm = ChatUsage(prompt_tokens=100, cached_tokens=60)
    miss = ChatUsage(prompt_tokens=50, cached_tokens=0)
    assert warm.merge(miss).cached_tokens_pct == 40
    for unknown in (ChatUsage(prompt_tokens=50), ChatUsage()):
        merged = unknown.merge(warm)
        assert merged.cached_tokens is None and warm.merge(unknown).cached_tokens is None
        assert merged.merge(miss).cached_tokens_pct is None


def test_missing_prompt_total_cannot_inflate_merged_percentage():
    usage = responses_usage({"input_tokens_details": {"cached_tokens": 40}},
                            total_ms=1, done_reason="stop")
    merged = usage.merge(ChatUsage(prompt_tokens=100, cached_tokens=60))
    assert merged.cached_tokens == 100
    assert merged.cached_tokens_pct is None


@pytest.mark.parametrize("totals_first", [False, True])
def test_stream_can_report_cache_detail_separately_from_prompt_total(totals_first):
    totals = {"prompt_tokens": 100}
    detail = {"prompt_tokens_details": {"cached_tokens": 60}}
    first, last = (totals, detail) if totals_first else (detail, totals)
    frames = [_event({"content": "Hello."}, usage=first),
              _event(finish="stop", usage={**last, "completion_tokens": 2})]
    client = _client()
    with patch("app.llm.openai_compatible_client.requests.post",
               return_value=_sse_response(frames)):
        assert "".join(client.chat_stream([])) == "Hello."
    assert client.last_usage.cached_tokens_pct == 60.0


@pytest.mark.parametrize(("tool_count", "expected"), [(None, None), (0, 60), (25, 85)])
def test_tool_pass_and_reply_cache_totals(tool_count, expected):
    runner, client, _ = build_tool_runner()
    client.last_usage = ChatUsage(prompt_tokens=50, cached_tokens=tool_count)
    tools = runner._maybe_run_tool_pass([], stop_requested=None, max_rounds=1)
    answer = ChatUsage(prompt_tokens=100, cached_tokens=60)
    assert answer.merge(tools).cached_tokens == expected


def test_failed_tool_request_cannot_be_counted_as_a_measured_miss():
    runner, client, _ = build_tool_runner()
    client.chat_with_tools.side_effect = TimeoutError()
    tools = runner._maybe_run_tool_pass([], stop_requested=None, max_rounds=1)
    assert tools.cached_tokens is None


@pytest.mark.parametrize("count", [None, 0, 60])
def test_reply_only_turn_writes_the_cache_measurement(count):
    runner, _, _ = _build_runner()
    runner._ollama.last_usage = ChatUsage(prompt_tokens=100, cached_tokens=count)
    with patch("app.core.session.turn_runner.prompt_cache_sink_enabled", return_value=True), \
            patch("app.core.session.turn_runner.emit_prefix_record") as emit:
        result = runner.run(session_key="fiction:cache", user_text="Hello.")
    assert result.usage.cached_tokens == count
    record, = emit.call_args.args
    assert record["cached_tokens_reported"] is (count is not None)
    assert record["cached_tokens"] == count
    assert record["cached_pct"] == count


def test_report_counts_only_measured_turns_in_averages(capsys):
    report([{"cached_tokens": 0, "cached_pct": 0.0},
            {"cached_tokens": 100, "cached_pct": 100.0},
            {"cached_tokens_reported": False, "cached_tokens": None, "cached_pct": None},
            {"cached_tokens_reported": True, "cached_tokens": 0, "cached_pct": 0.0},
            {"cached_tokens_reported": True, "cached_tokens": 60, "cached_pct": 60.0}])
    output = " ".join(capsys.readouterr().out.split())
    assert "reported 2 unknown 1 legacy 2" in output
    assert "legacy turns with recorded hits: 1" in output
    assert "cached_pct mean 30.0%" in output
    assert "cached_tokens mean 30 " in output


def test_report_without_measurements_leaves_rate_unavailable(capsys):
    report([{"cached_tokens": 0}, {"cached_tokens_reported": False}])
    output = capsys.readouterr().out
    assert "cached_pct   mean" not in output
    assert "Estimator accuracy" in output
