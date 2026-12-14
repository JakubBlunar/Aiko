import pytest

from app.core.conversation.story_stakes import PURPOSE_GUIDANCE, check_stakes, story_purpose
from scripts.narrative_reasoning_replay import (
    DEPARTURE, FERRY, PRAISE, PURPOSE, SISTER, SOUP, STAKES,
)


@pytest.mark.parametrize(("name", "history", "ending", "expected"), PURPOSE)
def test_purpose_is_optional_guidance_only(name, history, ending, expected):
    answer = check_stakes(ending, reversed(history))
    assert not answer.reply
    if name == "no purpose":
        assert not answer.guidance
    else:
        assert answer.guidance == PURPOSE_GUIDANCE


def test_purpose_distinguishes_a_new_subject_and_the_latest_revision():
    assert story_purpose(DEPARTURE, [FERRY]) == "watch the sunrise from the deck"
    assert story_purpose(DEPARTURE, ["I changed my mind.", FERRY]) == ""
    assert story_purpose(DEPARTURE, ["I changed my mind. " + FERRY])
    assert story_purpose("The ferry museum reopened its cafe.", [FERRY]) == ""
    assert story_purpose("The early ferry arrived.", [FERRY])
    assert story_purpose("The train arrived.", [FERRY]) is None


def test_purpose_uses_the_final_report_even_after_an_earlier_reversal():
    from app.core.conversation.story_stakes import purpose_contract

    for ending in ("was cancelled.", "got canceled!", "has been cancelled"):
        assert "cancellation alone" in purpose_contract("The workshop " + ending)
    for ending in ("The workshop was cancelled but we met anyway.",
                   "The hall opened but no one was there."):
        assert "last clause" in purpose_contract(ending)
    for ending in ("Our bus arrived too late.", "The workshop never started.",
                   "The hall opened and we met."):
        assert "preliminary step" not in purpose_contract(ending)


def test_purpose_stays_with_its_speaker_and_current_story():
    assert check_stakes(FERRY + " " + DEPARTURE).guidance == PURPOSE_GUIDANCE
    assert check_stakes("The studio opened.", [
        "We rented the studio in order to practise together."]).guidance == PURPOSE_GUIDANCE
    for history in (['Mia said "' + FERRY + '"'], ['Mia said "Hello. ' + FERRY + '"'],
                    ["Something else."] * 5 + [FERRY]):
        assert not check_stakes(DEPARTURE, history).guidance
    for ending in ("What time did the ferry arrive?", "Imagine the ferry left on time.",
                   "The train left early.", "If the ferry left on time, we'd be fine."):
        assert not check_stakes(ending, [FERRY]).guidance


@pytest.mark.parametrize(("name", "history", "ending", "expected"), STAKES)
def test_grounded_story_endings(name, history, ending, expected):
    answer = check_stakes(ending, reversed(history))
    if name in {"explicit question", "no setup", "different meal"}:
        assert not answer.guidance
        return
    assert answer.reply
    if "promise" in name or name in {"both mattered", "short digression"}:
        assert "sister" in answer.reply
    if name == "both mattered":
        assert "seconds" in answer.reply.lower()
    if name == "released promise":
        assert "passed" in answer.reply
    if name == "song unwanted":
        assert "leave it out" in answer.reply


def test_different_item_correction_or_long_gap_keeps_story_open():
    assert not check_stakes(SOUP.replace("pot", "pot of lentils"), [SISTER]).reply
    assert not check_stakes(SOUP, ["Actually I already saved some for her.", SISTER]).reply
    assert not check_stakes(SOUP, ["The weather was nice."] * 5 + [PRAISE]).guidance


def test_supplied_ending_and_stake_in_one_turn():
    assert "Dad liked it" in check_stakes(PRAISE + " " + SOUP).reply


def test_celebration_requires_the_speakers_current_pick_and_a_reported_win():
    from app.core.conversation.story_stakes import WIN_GUIDANCE

    root = "I'm cheering for the duet."
    result = "The duet just won the audience prize!"
    assert check_stakes(result, [root]).guidance == WIN_GUIDANCE
    assert check_stakes(root + " " + result).guidance == WIN_GUIDANCE
    assert not check_stakes(result, ["I've changed my mind.", root]).guidance
    assert not check_stakes(result, ['Mika said “' + root + '”']).guidance
    for news in ("The trio won!", "What if the duet won?", "The duet might have won."):
        assert not check_stakes(news, [root]).guidance


def test_repeat_connects_only_to_the_hoped_for_person():
    from scripts.cognition_transfer_cases import L61

    for name, rows, message, _ in L61:
        setup = rows[0][2]
        response = check_stakes(message, iter([setup])).reply
        same = name in {"L61-met", "L61a", "June"}
        assert response and ("encouraging sign" in response) == same
        assert response == check_stakes(setup + " " + message).reply
        if not same:
            assert not any(word in response for word in ("niece", "brother", "June"))


def test_repetition_is_not_always_approval():
    hope = "I hoped Mina would enjoy my short film."
    request = "Mina asked to see it again!"
    assert not check_stakes(request, ["I changed my mind.", hope]).reply
    assert not check_stakes(request, ['Jo said "' + hope + '"']).reply
    for message in ("Mina asked for a second opinion.", "Mina asked me to fix it twice.",
                    "Mina asked to see it again because the screen went dark.",
                    "She asked to see it again!", "What if Mina asked to see it again?"):
        assert not check_stakes(message, [hope]).reply


def test_repeat_request_needs_the_same_work_and_a_reason_carries_its_own_meaning():
    from scripts.social_evidence_cases import L61

    for label, rows, message, _ in L61:
        answer = check_stakes(message, [rows[0][2]])
        if label in ("reason", "interruption"):
            assert "reason for the repeat" in answer.guidance
            assert not answer.reply
        else:
            assert ("encouraging sign" in answer.reply) == (label in {"Noel", "named"})
            if label == "other work":
                assert "the poem" in answer.reply and "story" not in answer.reply
