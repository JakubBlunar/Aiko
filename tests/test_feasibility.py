"""Public plan advice must honor both the arithmetic and the permitted change."""
import pytest

from app.core.conversation.feasibility import check_feasibility
from scripts.practical_reasoning_replay import FEASIBILITY


@pytest.mark.parametrize(("case", "expected"), [
    ("fixed start", "Arriving earlier won't help"), ("on demand", "5:45 pm"),
    ("flexible finish", "leave 15 minutes later, at 7:00 pm"),
    ("both fixed", "won't fit"), ("exact fit", "fits exactly"),
    ("follow-up", "5:45 pm"), ("material", "one continuous piece of at least 90 cm"),
    ("equipment", "accepts at least 34 cm"),
])
def test_fictional_plans(case, expected):
    _, history, question, _ = next(row for row in FEASIBILITY if row[0] == case)
    assert expected in check_feasibility(question, reversed(history)).reply


def test_changed_time_and_duration():
    answer = check_feasibility(
        "I arrive at 09:50. The tour starts whenever I arrive and lasts 20 minutes. "
        "I must leave at 10:05. I can arrive earlier. Will it fit?")
    assert "5 minutes earlier, at 9:45" in answer.reply


def test_unstated_start_does_not_grant_flexibility():
    answer = check_feasibility("I can get there at 6. The last bus leaves at 6:45. "
                               "Can I see the whole hour-long show?")
    assert "15 minutes short" in answer.reply
    assert "only if you could start then" in answer.reply


@pytest.mark.parametrize("extra", [
    "It takes 10 minutes to get to the stop.", "The clocks use different time zones.",
    "Please book a taxi too.", "Actually I can leave at 7:15 pm.",
])
def test_extra_constraints_and_actions_stay_in_chat(extra):
    assert not check_feasibility(
        f"I arrive at 6:00 pm. The show takes 60 minutes. I must leave at 6:45 pm. {extra} "
        "Will it fit?").reply


def test_unknown_equipment_permission_and_units():
    plan = ("My printer fits sheets up to 8 inches wide. The photo is 10 inches wide "
            "and must stay intact. Will it fit?")
    assert "You'd need a printer that accepts at least 10 inches" in check_feasibility(plan).reply
    assert "54 mm short" in check_feasibility(plan.replace("8 inches", "20 cm")).reply


def test_mixed_lengths_keep_the_requested_minimum_and_extra_constraints():
    plan = "I have 1 metre of twine. I need one continuous piece of 102 cm."
    assert check_feasibility(plan + " Will it fit?").reply == (
        "You're 20 mm short. You'd need one continuous piece of at least 102 cm.")
    assert "covers the required 100 cm" in check_feasibility(
        plan.replace("102 cm", "100 cm") + " Will it fit?").reply
    assert not check_feasibility(plan + " Leave extra for a knot. Will it fit?").reply
    assert not check_feasibility(plan.replace("102 cm", "102 sheets") + " Will it fit?").reply


def test_topic_switch_has_no_feasibility_answer():
    assert not check_feasibility(FEASIBILITY[-1][2]).guidance
    assert not check_feasibility("How much earlier would I need to be?",
                                 ["The garden looks great.", FEASIBILITY[0][2]]).guidance


@pytest.mark.parametrize(("extra", "verdict"), [
    ("I need another 1 inch on that same piece for a fold.", "15.4 mm short"),
    ("That already includes 1 inch for a fold.", "covers the required 99 cm"),
    ("I also need 1 inch of thread.", "how much of that you have"),
    ("That already includes 2 metres for a fold.", ""),
])
def test_allowance_scope(extra, verdict):
    reply = check_feasibility("I have 1 metre of cloth. I need one continuous length of 99 cm. "
                              + extra + " Will it fit?").reply
    assert verdict in reply if verdict else not reply


def test_metric_symbol_preserves_allowance_and_stock_identity():
    from scripts.cognition_checkpoint_cases import L58

    for (_, _, text, _), expected in zip(
            L58, ("10 mm short", "covers the required 95 cm", "how much of that"), strict=True):
        assert expected in check_feasibility(text).reply
    assert not check_feasibility(L58[0][2].replace("1 m ", "1 min ")).reply


def test_extra_length_of_the_same_material_is_not_one_longer_piece():
    from scripts.decision_boundary_cases import L58

    for (_, _, text, _), marker in zip(L58, (
            "50 mm short overall", "Both lengths fit exactly", "how much of that you have",
            "covers the required 185 cm", "one continuous piece of at least 2050 mm",
    ), strict=True):
        reply = check_feasibility(text).reply
        assert marker in reply
        if "in total" in reply:
            assert "one continuous piece of 185 cm" in reply

    extra = L58[0][2]
    assert not check_feasibility(extra.replace("20 cm", "0 cm")).reply
    assert "Both lengths fit in" in check_feasibility(extra.replace("20 cm", "2 inches")).reply
    assert "250 mm short overall" in check_feasibility(extra.replace("185", "205")).reply
