import pytest

from app.core.conversation.price_comparison import check_price_choice
from app.core.session.session_text_utils import sanitize_user_text
from scripts.cognition_transfer_cases import PRICES


@pytest.mark.parametrize("label,rows,text,_", PRICES)
def test_price_comparisons_keep_the_units_and_use_only_final_totals(label, rows, text, _):
    assert sanitize_user_text(text) == text
    previous = rows[0][2] if rows else ""
    result = check_price_choice(text, previous)
    if label == "nonprice":
        assert not result.guidance
        return
    expected = {"discount dearer": "day pass costs less at $15",
                "discount cheaper": "weekly pass costs less at $12",
                "same": "tie at $15", "earlier prices": "tent costs less at $42",
                "currencies": "same currency"}
    assert expected.get(label, "final prices") in result.reply


def test_decimals_and_ties_are_numeric():
    start = "The final prices are £10.01 for the tray and £9.99 for the dish. "
    assert "dish costs less" in check_price_choice(start + "Which costs less?", "").reply
    tied = start.replace("10.01", "9.99")
    assert "tie" in check_price_choice(tied + "Which costs less?", "").reply


@pytest.mark.parametrize("change", [
    "The final totals are $2 for the first and $5 for the second.",
    "The final totals are $8 for the hat and $9 for the hat.",
    "It might be £2 cheaper.",
])
def test_unrelated_or_uncertain_reports_cannot_decide_the_purchase(change):
    assert not check_price_choice("The hat has a coupon. Which costs less?", change).reply


def test_other_intentions_get_normal_reasoning():
    for request in ("The tent has a discount. Why was it popular?",
                    "It was on sale. Can you translate 'Which should I buy?'",
                    "I got a discount!"):
        assert not check_price_choice(request, "").reply
