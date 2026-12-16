"""Preserve individual observations across a combined test."""
import pytest

from app.core.conversation import trial_comparison as compare
from app.core.conversation.observation_checks import observation_guidance
from scripts.choice_contrast_replay import CASES


@pytest.mark.parametrize("case", [key for key in CASES if key.startswith("22_")])
def test_three_observations_then_the_combination(case):
    setup, answer = CASES[case]
    for current, previous in ((setup, ""), (answer, setup)):
        assert observation_guidance(current, previous) == compare.GUIDE
        contract = compare.interaction_contract(current, previous)
        assert current.partition(".")[0] in contract
        assert len(contract) + 2 <= len(compare.GUIDE)
        assert ("untested" in contract) == (not previous)
    assert not observation_guidance(answer, "")


def test_one_predicate_per_trial_and_no_assumption_about_the_result():
    setup, report = CASES["22_audio_single"]
    contract = compare.interaction_contract(report, setup)
    assert "with chorus alone" in contract
    reverse = setup.replace("clean with just reverb and glitchy",
                            "glitchy with just reverb and clean")
    assert "with reverb alone" in compare.interaction_contract(report, reverse)
    assert "already happens" not in compare.interaction_contract(
        report.replace("glitches", "never glitches"), setup
    )
    clean = report.replace("glitches", "works fine")
    assert "works fine" in compare.interaction_contract(clean, setup)
    assert not compare.interaction_contract(report.replace("chorus", "delay"), setup)
    assert not compare.interaction_contract(report, setup.replace("chorus", "reverb"))
    assert not compare.interaction_contract(setup.replace("It's", "I cannot combine them. It's"))


def test_named_combination_requires_both_observed_conditions():
    setup, report = CASES["22_screen_single"]
    assert "glow alone" in compare.interaction_contract(report, setup)
    assert not compare.interaction_contract(report.replace("glow", "color"), setup)
    assert not compare.interaction_contract(report.replace("glow", "blur"), setup)
    assert not compare.interaction_contract(report.replace("picture", "lamp"), setup)
    assert "already happens" not in compare.interaction_contract(
        report.replace("picture flickers", "picture never flickers"), setup)


def test_same_predicate_is_evidence_even_without_a_known_symptom():
    setup, report = CASES["22_print_single"]
    setup, report = (line.replace("smears", "ripples") for line in (setup, report))
    assert "bloom alone" in compare.interaction_contract(report, setup)
    assert "bloom alone" not in compare.interaction_contract(
        report.replace("ripples", "never ripples"), setup)


def test_reject_unrelated_or_hypothetical_pair():
    setup, report = CASES["22_flow_single"]
    assert not compare.interaction_contract(report.replace("valves", "doors"), setup)
    assert not compare.interaction_contract("If I try both, what might that tell us?", setup)
    assert not compare.interaction_contract(report, setup.replace("just", "also"))
