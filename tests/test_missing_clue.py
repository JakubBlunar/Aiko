import pytest

from app.core.conversation.missing_clue import check_missing_clue
from scripts.everyday_reasoning_replay import (
    AFTER_TEXT, BOOK, BREAK, CLUES, COVERED, INVITATIONS, SILENCE, SUPPER, TEXT_IF_IN,
    AMEND, DROP, HEADCOUNT, RULE_CHANGES, TEXT_IF_OUT, VISITS,
)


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


def test_unnamed_visitors_during_an_outage_remain_unknown():
    story = ("The camera footage at the gate was empty. It recorded every visit while powered. "
             "It was off for an hour.")
    reply = check_missing_clue(story + " Did nobody visit while it was unplugged?").reply
    assert "can't show visits during the outage" in reply and "birds" not in reply
    assert not check_missing_clue(story + " Did any birds visit the feeder?").reply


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


@pytest.mark.parametrize(("case", "reported"), [
    ("informal yes", "they can come"), ("informal no", "they can't come"),
    ("rule then cutoff", "deadline has passed and no one has replied to say they can't come"),
    ("same supper", "they can come"), ("silence then question", "they can come"),
    ("quoted hiking invite", "they can't come"), ("potluck acceptances", "they can come"),
    ("revised invitation", "they can't come"),
])
def test_invitation_rule_survives_wording_and_turn_boundaries(case, reported):
    _, history, ask, _ = next(row for row in INVITATIONS if row[0] == case)
    reply = check_missing_clue(ask, reversed(history)).reply
    assert reported in reply and "headcount open" in reply


@pytest.mark.parametrize(("label", "expected"), [
    ("replace", "they can't come"), ("reverse", "they can come"),
    ("withdraw", "took back the request"), ("withdraw in story", "took back the request"),
    ("old inbox", "whether anyone replied afterward"), ("rechecked", "they can't come"),
    ("fresh deadline", "deadline has passed and no one has replied to say they can come"),
    ("separate group", "same RSVP instructions?"), ("direct answer", "Nia said in person"),
])
def test_changed_rule_only_applies_to_subsequent_checks(label, expected):
    _, history, ask, _ = next(row for row in RULE_CHANGES if row[0] == label)
    for reply in (check_missing_clue(ask, reversed(history)).reply,
                  check_missing_clue(" ".join((*history, ask))).reply):
        assert expected in reply
        if label in ("old inbox", "withdraw", "withdraw in story", "direct answer"):
            assert "no one has replied to say" not in reply


def test_amendment_needs_a_matching_attendance_rule_and_fresh_timing():
    for other in ("I asked everyone to RSVP about rides.", "I might invite everyone."):
        assert not check_missing_clue(AFTER_TEXT, [DROP, other]).reply
    no_check = "Noon has passed. " + HEADCOUNT
    assert not check_missing_clue(no_check, [AMEND, TEXT_IF_IN]).reply
    assert not check_missing_clue("Noon has passed. Still nothing. " + HEADCOUNT,
                                  [AMEND, TEXT_IF_IN]).reply
    assert not check_missing_clue(AFTER_TEXT, ["I considered withdrawing the request.",
                                               TEXT_IF_IN]).reply


@pytest.mark.parametrize("intervening", [
    "The barbecue is on Saturday.", "I'm planning something else.",
    "The others replied privately.", "I withdrew the invitation.",
    "Actually, I might ask for declines instead.", "Nia said she might come.",
])
def test_rule_cannot_jump_over_an_unresolved_update_or_another_event(intervening):
    assert not check_missing_clue(AFTER_TEXT, [intervening, SUPPER + " " + TEXT_IF_IN]).reply


def test_new_invite_and_firsthand_confirmation_change_what_silence_can_support():
    for case, expected in (("unrelated group", "same RSVP instructions?"),
                           ("one direct confirmation", "Nia said in person she's coming")):
        _, history, ask, _ = next(row for row in INVITATIONS if row[0] == case)
        reply = check_missing_clue(ask, reversed(history)).reply
        assert expected in reply and "replied to say" not in reply


def test_separate_question_requires_a_silence_report_in_the_current_account():
    assert not check_missing_clue("So is anyone coming?", [TEXT_IF_IN]).reply
    assert not check_missing_clue(AFTER_TEXT, ["Noon has passed.", SUPPER, TEXT_IF_IN]).reply
    assert not check_missing_clue("Does that mean the shop closed?", [
        "Still no replies.", TEXT_IF_OUT]).guidance
    rule = 'My invitation said, “Just let me know if you’re not coming.”'
    reply = check_missing_clue(rule + " Still no replies. Should I count everyone in?").reply
    assert "they can't come" in reply
    for wording in ("I might ask them to reply if they can come.",
                    "I told my friends not to text me if they could come.",
                    "Text me if you're out.",
                    "I asked everyone to text me whether they needed a ride.",
                    'My invitation said, "Text me if they can come."'):
        assert not check_missing_clue(AFTER_TEXT, [wording]).reply


def test_short_silence_report_and_revised_rule_in_one_message():
    ask = "Still nothing. So is anyone coming?"
    revised = TEXT_IF_IN + " Actually, I told them to ping me if they weren't coming."
    assert "they can't come" in check_missing_clue(ask, [revised]).reply
    assert "they can come" in check_missing_clue(
        ask, ["I asked my friends to send me a text if they could join us."]).reply
    assert not check_missing_clue(ask, ["I asked about the weather."]).reply


@pytest.mark.parametrize(("case", "expected"), [
    ("would be there", "no one has replied to say they'll be there"),
    ("wouldn't be there", "no one has replied to say they won't be there"),
    ("either answer", "no one has replied to say yes or no"),
    ("either way on invite", "no one has replied to say yes or no"),
    ("earlier inbox", "I don't know whether any replies came in after that update"),
    ("checked again", "deadline has passed and no one has replied to say they won't be there"),
])
def test_later_deadline_and_fresh_reporting_rules(case, expected):
    _, history, ask, _ = next(row for row in INVITATIONS if row[0] == case)
    assert expected in check_missing_clue(ask, reversed(history)).reply
    assert expected in check_missing_clue(" ".join((*history, ask))).reply


def test_old_silence_only_uses_the_corresponding_deadline():
    rule = "I asked them to text me by noon if they would be there."
    for update in ("Midnight has passed.", "I cancelled the game.", "Someone texted me."):
        assert not check_missing_clue(update + " Do we know who's coming?",
                                      ["Still nothing.", rule]).reply
    assert not check_missing_clue("Noon has passed. Do we know who's coming?", [rule]).reply


def test_either_way_needs_an_attendance_reference():
    quiet = "Nobody replied. What should I make of that?"
    for rule in ("I asked them to message me either way.",
                 "I asked them to text me whether or not they liked the music.",
                 'My invite said, "Let me know whether or not they can attend."'):
        assert not check_missing_clue(quiet, [rule]).reply
    assert "say yes or no" in check_missing_clue(
        quiet, ['My invite said, "Let me know whether you can attend or not."']).reply
    assert "say yes or no" in check_missing_clue(
        quiet, ["I asked everyone to text me whether they were in."]).reply


@pytest.mark.parametrize(("label", "words"), [
    ("L65-complete", "anyone else"), ("L65-gap", "optional"),
    ("L65a", "doesn't cover staff"), ("L65b", "strong evidence"),
    ("excluded", "doesn't cover guides"), ("included", "strong evidence"),
    ("covered subset", "against visits"), ("wider question", "guides"),
])
def test_presence_is_limited_to_the_population_covered(label, words):
    from scripts.cognition_transfer_cases import L65

    _, rows, ask, _ = next(case for case in L65 if case[0] == label)
    prior = [row[2] for row in rows]
    reply = check_missing_clue(ask, reversed(prior)).reply
    assert words in reply
    assert check_missing_clue(" ".join([*prior, ask])).reply == reply


def test_a_gap_change_of_group_or_second_record_prevents_a_verdict():
    empty = "The gallery log is empty."
    rule = "Everyone including guides was logged automatically."
    question = "Could guides have been there?"
    for other in ("It was off at noon.", "The other log was blank.", "I saw Pia there.",
                  "Actually that was last week."):
        assert not check_missing_clue(question, [other, rule, empty]).reply
    assert not check_missing_clue("Were dancers there?", [rule, empty]).guidance
    assert not check_missing_clue(question, [rule, "The camera saved no clips."]).reply
    assert not check_missing_clue(question, ["Every guest signs in but staff don't.", empty]).reply
    assert not check_missing_clue("Were guides there at noon?", [rule, empty]).reply


def test_guest_log_does_not_establish_that_every_visitor_was_logged():
    from scripts.social_evidence_cases import L65

    for name, rows, ask, _ in L65:
        if name != "guests":
            continue
        facts = [row[2] for row in reversed(rows)]
        reply = check_missing_clue(ask, facts).reply
        assert "guests" in reply and "performers" in reply and "visitor" not in reply
        for rule in (facts[0], "Every guest was recorded automatically all day.",
                     "Guests could sign if they wanted."):
            assert not check_missing_clue("Were visitors there?", [rule, facts[1]]).reply
