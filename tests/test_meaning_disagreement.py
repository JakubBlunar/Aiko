import pytest

from app.core.conversation.meaning_disagreement import check_meanings
from scripts.everyday_reasoning_replay import (
    DATE, DEFINITIONS, DISPUTE, DOORS, EDIT, FRIDAY, MEANINGS, MURAL, REMY, VENUE,
)


def test_speakers_definition_supersedes_an_attributed_guess():
    history = ("I thought Nia meant when the seats were numbered.",
               "By ready I meant when the lights came on.", "I said the stage was ready at six. "
               "Nia said seven.")
    question = ("Nia clarified that she meant when the lights came on too. "
                "Are we actually disagreeing?")
    reply = check_meanings(question, history).reply
    assert "conflict" in reply and "another source" in reply and "seats" not in reply


@pytest.mark.parametrize(("case", "expected", "absent"), [
    ("my meaning only", ("six", "doors opened", "What did Lio mean by seven?"), "conflict"),
    ("their meaning only", ("seven", "doors opened", "What did you mean by six?"), "conflict"),
    ("same meaning", ("six", "seven", "accounts conflict", "another source"), "different steps"),
    ("other meaning", ("six for “the doors", "seven for “the seats", "different steps"),
     "conflict"),
    ("just a guess", ("If Lio", "Has Lio confirmed"), "both mean"),
    ("guess corrected", ("doors opened", "accounts conflict"), "seats"),
    ("reversed definitions", ("six for “the doors", "seven for “the seats"), "conflict"),
    ("longer exchange", ("doors opened", "accounts conflict"), "seats"),
    ("matching time", ("same answer", "six"), "conflict"),
    ("trailing too", ("Tuesday", "Friday", "conflict"), "different steps"),
    ("held-out delivery", ("Monday for “the courier", "Wednesday for “the office"), "conflict"),
])
def test_late_definitions_stay_with_their_speakers(case, expected, absent):
    _, history, question, _ = next(row for row in DEFINITIONS if row[0] == case)
    reply = check_meanings(question, reversed(history)).reply
    assert all(part in reply for part in expected)
    assert absent not in reply


def test_explanations_do_not_erase_new_evidence_or_mix_up_the_disputed_word():
    for update in ("By closed Lio meant when the doors opened.",
                   "By ready Mira meant when the doors opened.",
                   "Lio meant a different hall.", "I meant to ask Lio.",
                   "Lio said he meant when the doors didn't open.",
                   "The log shows six. Lio said he meant the same thing I did.",
                   "Lio said he meant when the seats were numbered. I think Lio meant otherwise."):
        assert not check_meanings(update + " " + DISPUTE, [DOORS, VENUE]).reply
    assert not check_meanings("Who is right about the new seating chart?", [DOORS, VENUE]).guidance


def test_two_similar_explanations_can_still_refer_to_different_events():
    before = 'By "ready", I meant when the front doors opened.'
    other = "By ready Lio meant when the back doors opened too."
    reply = check_meanings(other + " " + DISPUTE, [before, VENUE]).reply
    assert "front doors" in reply and "back doors" in reply and "different steps" in reply


@pytest.mark.parametrize(("case", "words"), [
    ("two milestones", ("Tuesday", "final edit", "Friday", "listeners", "different steps")),
    ("same milestone", ("conflict", "another source")),
    ("same date and meaning", ("same answer", "Tuesday")),
    ("unspecified meaning", ("final edit", "What did Jo mean by Friday?")),
    ("follow-up", ("different steps",)), ("held-out ready", ("taste", "serve")),
    ("held-out real conflict", ("conflict", "nine", "ten")),
])
def test_both_claims_and_verdict(case, words):
    _, h, q, _ = next(row for row in MEANINGS if row[0] == case)
    reply = check_meanings(q, h[-1] if h else "").reply
    assert all(word in reply for word in words)


def test_unparsed_evidence_and_other_subjects_stay_in_chat():
    account = EDIT + " " + FRIDAY
    for extra in ("The release log shows Wednesday.", "Jo meant a different episode."):
        assert not check_meanings(f"{account} {extra} {DATE}").reply
    assert not check_meanings("Who is right about the new budget?", account).guidance
    assert not check_meanings("Do we actually disagree?", "The garden looks great.").guidance
    assert not check_meanings(EDIT + " Who is right?").guidance
    assert not check_meanings(f"{account} Who is right and can you send the edit?").reply


@pytest.mark.parametrize(("case", "required", "excluded"), [
    ("guessed meaning", ("If Remy", "Has Remy confirmed"), ("both mean",)),
    ("confirmed meaning", ("Tuesday", "Friday", "accounts conflict"), ("Has Remy",)),
    ("different meaning", ("Tuesday", "paint dried", "Friday", "gallery opened"), ("conflict",)),
    ("guess then confirmation", ("paint dried", "accounts conflict"), ("gallery opened",)),
    ("confirmed after question", ("final edit", "accounts conflict"), ("Has Jo",)),
    ("bread ready", ("same answer", "six"), ("conflict",)),
])
def test_comparison_revises_only_from_the_relevant_speakers_account(case, required, excluded):
    _, history, question, _ = next(row for row in MEANINGS if row[0] == case)
    reply = check_meanings(question, reversed(history)).reply
    assert all(s in reply for s in required)
    assert not any(s in reply for s in excluded)


def test_unknown_speaker_and_intervening_evidence_prevent_short_verdict():
    confirmed = "Remy told me she meant when the paint dried. Do we actually disagree?"
    for detail, history in (
        (confirmed.replace("Remy", "Bea"), [REMY, MURAL]),
        (confirmed, ["A photo shows the mural still wet on Friday.", REMY, MURAL]),
        (confirmed, ["That was a different mural.", REMY, MURAL]),
        (confirmed, [REMY, "Which gallery are we talking about?", MURAL]),
        (confirmed, ["Remy said it was finished on Friday, when the gallery opened.", MURAL]),
    ):
        assert not check_meanings(detail, history).reply
    assert not check_meanings("Who is right about a different mural?", [REMY, MURAL]).guidance


def test_alternative_interpretation_stays_with_the_person_guessing():
    reply = check_meanings("I suspect Remy meant when the gallery opened. Who is right?",
                           [REMY, MURAL]).reply
    assert "guess" in reply and "gallery opened" in reply and "Has Remy said" in reply
    assert "Remy said Friday for" not in reply


def test_date_after_action_and_explicit_references_in_indirect_speech():
    from scripts.cognition_transfer_cases import L64

    for label, rows, text, _ in L64:
        reply = check_meanings(text, [row[2] for row in reversed(rows)]).reply
        if label == "unknown":
            assert "What did Pia mean" in reply
        elif label == "agreement":
            assert "same answer" in reply
        elif label.endswith(("different", "a")) or label == "arrival":
            assert "different steps" in reply, label
        else:
            assert "accounts conflict" in reply and "another source" in reply, label


def test_repeated_object_cannot_erase_a_change_of_actor_action_or_qualifier():
    from scripts.cognition_transfer_cases import DELIVERY, DISPUTE

    for action in ("I opened that same parcel", "I shipped that same parcel again",
                   "Roy shipped that same parcel", "I shipped that same crate",
                   "I shipped that same parcel on Monday and again"):
        report = f"{DELIVERY} Pia said it was complete when {action} on Friday."
        assert "accounts conflict" not in check_meanings(report + " " + DISPUTE).reply
    repeat = "Pia said it was complete when I shipped that same parcel again on Friday."
    assert "accounts conflict" not in check_meanings(
        DELIVERY.replace("the parcel", "it") + " " + repeat + " " + DISPUTE).reply
    assert not check_meanings(DELIVERY + " Pia said Friday. The receipt says Thursday. "
                              + DISPUTE).reply
