import pytest

from scripts.association_correction_replay import explicit_enjoyment, independent, source_role


def test_experimental_support_distinguishes_an_association_from_belief_and_engagement():
    assert explicit_enjoyment("Sol enjoys talking about how light travels.", "Sol")
    for line in ("Sol guessed the room faced east.", "Sol discussed shadows.",
                 "Sol might enjoy talking about light.", "Robin loves shadows."):
        assert not explicit_enjoyment(line, "Sol")
    assert "possibility" in source_role("Sol guessed the room faced east.", "Sol")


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
