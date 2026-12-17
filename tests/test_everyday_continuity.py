"""Paired prompts, including nearby cases which must remain ordinary conversation."""
import pytest

from app.core.conversation import decision_hindsight, observation_checks, trial_comparison
from app.core.conversation.feasibility import check_feasibility
from scripts.everyday_continuity_replay import CASES


def test_separate_check_belongs_to_previous_user_alternatives():
    setup, question, _ = CASES["CN14-known"]
    contract = observation_checks.observation_contract(question, setup[0])
    assert "two possibilities" in contract
    assert not observation_checks.observation_contract(question, setup[1])
    assert not observation_checks.observation_contract(CASES["CN14-pivot"][1], setup[0])


def test_risk_only_does_not_invent_scarcity_or_decide():
    for key, order in (("early", "before"), ("late", "after")):
        text = CASES["CN19-" + key][1]
        answer = check_feasibility(text).reply
        assert order in answer and "losing the spot" not in answer
        for other in ("partially refundable", "not refundable", "refundable",
                      "non-refundable", "free to reserve and fully refundable"):
            assert not check_feasibility(text.replace("fully refundable", other)).reply
        assert not check_feasibility(text.replace("noon", "noon tomorrow")).reply
        assert not check_feasibility(text.replace("if I can go", "about the price at 3pm")).reply


def test_disturbance_and_available_method_can_arrive_in_separate_turns():
    setup, line, _ = CASES["CN21-read"]
    contract = observation_checks.observation_contract(line, setup[0])
    assert "clear panel" in contract and "Avoid opening" in contract
    assert not observation_checks.observation_contract(line, setup[1])
    assert not observation_checks.observation_contract(line.replace("opening", "walking"), setup[0])
    assert "clear panel" not in observation_checks.observation_contract(
        CASES["CN21-blocked"][1], setup[0])


@pytest.mark.parametrize("case", ["joint", "single"])
def test_compact_trial_assignment(case):
    line = CASES["CN22-" + case][1]
    result = trial_comparison.interaction_contract(line)
    assert ("only with both" in result) == (case == "joint")
    assert ("grain" in result) == (case == "single")
    assert not trial_comparison.interaction_contract(line.replace("blur", "grain"))
    assert not trial_comparison.interaction_contract(
        line.replace("fine with blur", "slow with blur"))
    assert not trial_comparison.interaction_contract(line.replace("and freezes", "and fine"))


def test_warning_date_can_follow_the_outcome_in_the_account():
    for key in ("early", "late"):
        line = CASES["CN24-" + key][1]
        contract = decision_hindsight.warning_review(line)
        assert contract and ("advance warning" in contract) == (key == "early")
        assert "One check for next time" not in contract
        assert not decision_hindsight.warning_review(line.replace("came", "might have come"))


def test_old_reason_must_match_the_subject_of_the_new_update():
    basis = "Before, a tour helped because we didn't know the layout."
    check = decision_hindsight.familiarity_check
    assert "conditionally" in check(basis, "A new layout this week.")
    assert "already know" in check(basis, "We know the layout this time.")
    assert not check(basis, "We know the schedule this time.")
    assert not check(basis.replace("helped", "failed"), "A new layout.")
