import pytest

from app.core.conversation.missing_clue import check_missing_clue
from scripts.everyday_reasoning_replay import BOOK, BREAK, CLUES, COVERED, SILENCE, VISITS


@pytest.mark.parametrize(("case", "phrases"), [
    ("optional record", ["without signing"]), ("continuous record", ["strong evidence"]),
    ("uncovered interval", ["on duty", "during the break"]), ("staffed only", ["staffed hours"]),
    ("witness in gap", ["Ada says", "can fit"]), ("coverage unknown", ["Was every visitor"]),
    ("held-out sensor", ["powered", "unplugged"]), ("contradictory report", ["accounts conflict"]),
])
def test_conclusion_coverage_and_report(case, phrases):
    _, h, q, _ = next(row for row in CLUES if row[0] == case)
    answer = check_missing_clue(q, reversed(h))
    assert all(s in answer.reply for s in phrases)
    assert ("?" in answer.reply) == (case == "coverage unknown")


def test_adjacent_reports_pivot_and_conflicting_facts():
    assert "break" in check_missing_clue(VISITS, [BREAK, BOOK]).reply
    assert not check_missing_clue(VISITS, ["Now we're talking about rehearsal.", BOOK]).guidance
    assert not check_missing_clue(CLUES[-1][2], [BOOK]).guidance
    assert not check_missing_clue(f"{BOOK} {COVERED} Actually the attendant went home. "
                                  f"{VISITS}").reply
    assert not check_missing_clue(f"{BOOK} Nobody had to sign except staff. {VISITS}").reply


def test_sensor_coverage_cannot_extend_to_another_period_or_camera():
    story = ("The bird feeder camera saved no clips this morning. "
             "It recorded every visit while powered. It was unplugged for an hour.")
    answer = check_missing_clue(story + " Did any birds visit the feeder while it was powered?")
    assert "while the camera was powered" in answer.reply and "unplugged" not in answer.reply
    assert not check_missing_clue(story + " Did any birds visit the feeder all day?").reply
    assert not check_missing_clue(story.replace("bird feeder", "porch") +
                                  " Did any birds visit the feeder?").reply


def test_report_from_staffed_hours_does_not_settle_break():
    answer = check_missing_clue("Ada says she visited during staffed hours. "
                                "Did anyone come during the break?", [BOOK + " " + BREAK])
    assert "can't tell you" in answer.reply


@pytest.mark.parametrize(("case", "expected"), [
    ("reply if coming", "no one has replied to say they can come"),
    ("reply if absent", "no one has replied to say they can't come"),
    ("deadline ahead", "ten in the morning, with replies due by noon"),
    ("no convention", "didn't ask for replies"),
    ("no agreed default", "Did you agree"),
    ("agreed silence", "the leaflet is cleared for printing"),
    ("review still open", "review is still open"),
])
def test_silence_uses_the_reporting_convention(case, expected):
    _, history, question, _ = next(row for row in SILENCE if row[0] == case)
    assert expected in check_missing_clue(question, reversed(history)).reply
    assert expected in check_missing_clue(" ".join((*history, question))).reply


def test_unanswered_question_keeps_corrections_and_objections_in_scope():
    rule = "I asked everyone to respond only if they could attend."
    question = "Nobody replied. Does that mean everyone is coming?"
    assert "to say they can come" in check_missing_clue(question, [rule]).reply
    decline_only = rule.replace("could", "can't")
    assert "to say they can't come" in check_missing_clue(question, [decline_only]).reply
    for update in ("Actually Jo already confirmed in person.", "I later changed my request."):
        assert not check_missing_clue(question, [rule + " " + update]).reply
    assert not check_missing_clue(question.replace("replied", "objected"), [rule]).reply
    assert not check_missing_clue("Nobody replied. Can you draft a reminder?", [rule]).guidance
    assert not check_missing_clue("Does that mean the bakery is closed?", [rule]).guidance
    assert check_missing_clue("What should I make of their silence?", ["No one replied."]).guidance
    assert not check_missing_clue("What should I make of their silence?", ["The choir paused."]
                                  ).guidance


def test_review_default_only_supports_its_stated_scope():
    rule = "We agreed if nobody objects by the end of review, the film is approved for screening."
    update = "Review has closed. Nobody objected. Does that mean I can sell the rights?"
    answer = check_missing_clue(update, [rule]).reply
    assert "the film is approved for screening" in answer and "sell" not in answer
    for other in (rule.replace("agreed", "suggested"), rule + " We withdrew the agreement."):
        assert not check_missing_clue(update, [other]).reply
    assert not check_missing_clue(update.replace("objected", "replied"), [rule]).reply
