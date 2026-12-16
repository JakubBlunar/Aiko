"""What can be compared from explicit timing and stated conditions?"""
import pytest

from app.core.conversation import decision_windows as windows
from app.core.conversation.feasibility import check_feasibility
from scripts.choice_contrast_replay import CASES


@pytest.mark.parametrize("topic", ["seat", "room", "booth"])
def test_choice_is_left_open_with_ordered_cutoff(topic):
    for arm, relation in (("early", "before"), ("late", "after")):
        text = CASES[f"19_{topic}_{arm}"][0]
        result = check_feasibility(text)
        facts = windows.window_facts(text)
        assert relation + " the refund cutoff" in facts
        assert result.guidance == windows.WINDOW and result.reply == facts
        assert "losing the spot" in result.reply
        assert ("payment at risk" in result.reply) == (arm == "late")
        asking = text.partition("?")[0].rsplit(". ", 1)[0] + ". Should I wait?"
        assert not check_feasibility(asking).reply
        assert not check_feasibility(text + " Tell me what you would do.").reply
        assert not check_feasibility("I can pay later. " + text).reply
        assert len(windows.CONTRACT) + len(facts) + 3 <= len(result.guidance)


@pytest.mark.parametrize("update", ["noon", "1", "25:00", "1pm tomorrow", "3pm or 5pm"])
def test_no_certainty_for_ambiguous_information_time(update):
    text = "Last spot. Refundable until noon. I'll know at " + update + ". Should I wait?"
    assert not check_feasibility(text).guidance


def test_time_must_belong_to_receiving_news():
    request = "Last spot. Refundable until noon. Should I wait? "
    assert windows.window_facts(request + "We will learn at 11am whether the permit cleared.")
    assert not windows.window_facts(request + "I'll hear whether the class is at 11am.")
    assert not windows.window_facts(request + "I'll hear at 11am tomorrow whether it's open.")


def test_partial_refund_and_multiple_cutoffs_are_not_interchangeable():
    text = "Limited availability. I find out at 11am. Should I wait? "
    for terms in ("Partially refundable until noon.", "Non-refundable until noon.",
                  "Refundable until noon. Another is refundable until 11pm."):
        assert not check_feasibility(text + terms).guidance


@pytest.mark.parametrize("topic", ["delivery", "music"])
def test_choice_value_tracks_the_limit_and_the_order_of_the_estimates(topic):
    for arm, expected in (("both", "Either fits"), ("split", "Only ")):
        result = check_feasibility(CASES[f"20_{topic}_{arm}"][0])
        facts = windows.estimate_facts(CASES[f"20_{topic}_{arm}"][0])
        assert expected in facts and not result.reply
        assert result.guidance == windows.ESTIMATE
        assert len(windows.ESTIMATE_CONTRACT) + len(facts) + 3 <= len(result.guidance)
    assert "Neither fits" in windows.estimate_facts(CASES["20_delivery_neither"][0])


@pytest.mark.parametrize("facts", [
    "It arrives at 3pm or 5pm. I need it by 3pm.",
    "It arrives at 3pm or 5pm. I need it by 4pm. The price also changes.",
    "It arrives at 3pm or 5pm. I need it by 4pm. Does it matter?",
    "It arrives at 2pm or 5pm tomorrow. I need it by 3pm.",
    "It starts at 2pm or 4pm. I need it done by 5pm.",
    "I have 5 minutes left. It takes 3 minutes or 6 hours.",
    "It arrives at 1pm or 4pm. We'll meet at 6pm.",
    "I have 5 minutes left. It takes 3 minutes or 6 minutes plus 5 minutes.",
])
def test_mixed_or_unrelated_time_limits_do_not_get_a_verdict(facts):
    assert not check_feasibility(facts + " Does it matter?").guidance
