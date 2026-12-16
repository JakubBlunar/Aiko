"""An existing credit can settle one question without extending its lifetime."""
import pytest

from scripts.shelf_question_replay import CASES, probe


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_local_credit_uses_no_network_allowance(tmp_path, case):
    result = probe(tmp_path, case)
    expected = case[-1]
    assert result["resolved"] == expected
    assert (result["outcome"] == "on_shelf") == expected
    assert result["used"] == result["requests"] == int(not expected)
