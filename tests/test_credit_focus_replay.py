"""Offline candidate checks must preserve the identity of the credited work."""
from types import SimpleNamespace

import pytest

from scripts.credit_focus_replay import distinct


@pytest.mark.parametrize(("question", "expected"), [
    ("Did Noor Wynn direct Sun Lace?", False),
    ("Who trained Noor Wynn?", False),
    ("How did Noor Wynn choose locations for Sun Lace?", True),
    ("Did Noor Wynn use real fog in Sun Lace?", True),
    ("Did Noor Wynn direct Sun Laces?", False),
])
def test_second_work(question, expected):
    fact = SimpleNamespace(property_id="P57", subject="Sun Lace", target="Noor Wynn",
                           aliases=(), snippet="Noor Wynn directed Sun Lace.")
    assert distinct(fact, question) == expected
