"""Process-local counts. Keys are route and outcome constants, never query text."""
from collections import Counter
from threading import Lock

_counts = Counter()
_lock = Lock()


def count(route, outcome, amount=1):
    with _lock:
        _counts[(route, outcome)] += amount


def snapshot():
    with _lock:
        result = {}
        for (route, outcome), value in _counts.items():
            result.setdefault(route, {})[outcome] = value
        return result
