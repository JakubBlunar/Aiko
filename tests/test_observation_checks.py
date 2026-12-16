"""A user can observe a state or disturb it with the check itself."""
import pytest

from app.core.conversation import observation_checks as checks
from scripts.choice_contrast_replay import CASES


@pytest.mark.parametrize("case", [key for key in CASES if key.startswith("21_")])
def test_use_stated_disturbance_and_both_user_turns(case):
    setup, report = CASES[case]
    premise = setup.split(". ")[1]
    choose = checks.observation_contract(setup)
    if setup.split(". ")[2].startswith("I can "):
        assert "Avoid " + checks._CHANGE.search(setup)[1].lower() + "." in choose
        assert setup.split(". ")[2] in choose
    else:
        assert premise in choose
    contract = checks.observation_contract(report, setup)
    assert premise in contract or report.partition(".")[0] in contract
    assert max(len(contract), len(choose)) + 2 <= len(checks.GUIDE)
    assert not checks.observation_contract(report)
    alternative = case.endswith(("_closed", "_alone", "_unchanged"))
    assert ("Actual check:" in checks.observation_contract(report, setup)) == alternative


def test_no_interference_inferred_from_an_ordinary_question():
    assert not checks.observation_contract("Plugging it in might activate the fan. "
                                           "How should I check?")
    assert not checks.observation_contract("The sensor is quiet. How should I check?")
    setup, _ = CASES["21_box_closed"]
    assert not checks.observation_contract("I checked my mail. What can we tell?", setup)
    assert not checks.observation_contract("I liked the window.", setup)
    assert not checks.observation_contract("Opening a door changes the airflow. " + setup)
    assert not checks.observation_contract("Opening a door doesn't change the airflow. "
                                           "How should I check?")
