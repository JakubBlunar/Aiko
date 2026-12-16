"""Only locally supported directions reach the intercepted catalogue transports."""
import random
from types import SimpleNamespace

import pytest

from app.core.world.museum import _directions
from scripts.catalogue_interest_replay import MIXED, TIMING, key, probe


def check_case(tmp_path, case):
    _, _, provider, yes, no = case
    menu, dispatched = probe(tmp_path, SimpleNamespace(seed=71), case)
    assert dispatched == {topic: topic in yes for topic in yes + no}
    assert all(key(provider, topic) in menu for topic in yes)
    assert all(key(provider, topic) not in menu for topic in no)


@pytest.mark.parametrize("case", MIXED, ids=lambda item: item[0])
def test_mixed_direction(tmp_path, case):
    check_case(tmp_path, case)


def test_separate_broad_interest_cannot_reopen_a_refused_subject():
    labels = ["I love art.", "I dislike the sea but enjoy stars."]
    assert "seascape" not in _directions(labels, None)
    for seed in range(10):
        picked = _directions(labels, random.Random(seed))
        assert "night sky" in picked and "seascape" not in picked


@pytest.mark.parametrize("case", TIMING, ids=lambda item: item[0])
def test_pause_and_renewal(tmp_path, case):
    check_case(tmp_path, case)


def test_separate_pause_is_a_veto_without_editing_the_original_taste():
    taste = ["I love rainy scenes."]
    assert _directions(taste + ["I'm tired of rain."], None) == []
    assert _directions(taste, None) == ["rainy day"]


def test_a_bare_mention_cannot_override_a_negative():
    assert not _directions(["I dislike flowers but the rain was heavy."], None)
    assert not _directions(["I like rain but not storms."], None)
