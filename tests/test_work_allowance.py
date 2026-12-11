from types import SimpleNamespace

from app.core.tasks.work_allowance import continuation_allowance
from app.llm.call_scope import CallScope, call_scope, record_call_usage


def test_preview_near_caps_and_reserved_time():
    state = {"limits": {"iterations": 124, "children": 128, "active_seconds": 7000,
                        "tokens": 199900}, "iteration": 124, "children": 8, "active_seconds": 6900}
    assert continuation_allowance(state) == {
        "iterations": 4, "children": 0, "active_seconds": 200, "tokens": 100,
    }
    assert continuation_allowance(dict(state, active_reserved=300)) is None


def test_missing_usage_keeps_reported_total():
    with call_scope(CallScope()) as scope:
        record_call_usage(SimpleNamespace(total_tokens=12))
        record_call_usage(None)
        record_call_usage(SimpleNamespace(total_tokens=6))
    assert scope.reported_tokens == 18 and scope.missing_token_usage
