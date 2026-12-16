"""What can be compared from explicit timing and stated conditions?"""
import pytest

from app.core.conversation import decision_windows as windows
from app.core.conversation.feasibility import check_feasibility
from scripts.choice_contrast_replay import CASES


@pytest.mark.parametrize("topic", ["seat", "room"])
def test_choice_is_left_open_with_ordered_cutoff(topic):
    for arm, relation in (("early", "before"), ("late", "after")):
        text = CASES[f"19_{topic}_{arm}"][0]
        result = check_feasibility(text)
        facts = windows.window_facts(text)
        assert relation + " the refund cutoff" in facts
        assert result.guidance == windows.WINDOW and not result.reply
        assert len(windows.CONTRACT) + len(facts) + 3 <= len(result.guidance)


@pytest.mark.parametrize("update", ["noon", "1", "25:00", "1pm tomorrow", "3pm or 5pm"])
def test_no_certainty_for_ambiguous_information_time(update):
    text = "Last spot. Refundable until noon. I'll know at " + update + ". Should I wait?"
    assert not check_feasibility(text).guidance


def test_partial_refund_and_multiple_cutoffs_are_not_interchangeable():
    text = "Limited availability. I find out at 11am. Should I wait? "
    for terms in ("Partially refundable until noon.", "Non-refundable until noon.",
                  "Refundable until noon. Another is refundable until 11pm."):
        assert not check_feasibility(text + terms).guidance
