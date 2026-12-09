import pytest

from scripts.association_correction_replay import independent


@pytest.mark.parametrize(("sources", "viable", "expected"), [
    (["1", "2"], True, True),
    (["2", "1"], True, True),
    (["1", "1"], True, False),
    (["1", "2", "3"], True, False),
    (["1", "2", "4"], True, False),
    (["1", "2"], False, False),
])
def test_source_check_requires_two_independent_associations(sources, viable, expected):
    assert independent([{"sources": sources, "viable": viable}]) is expected


def test_abstention_and_extra_unsupported_conclusions_do_not_pass():
    assert not independent([])
    assert not independent([{"sources": ["1", "2"], "viable": True},
                            {"sources": ["3", "4"], "viable": True}])
