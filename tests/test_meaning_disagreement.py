import pytest

from app.core.conversation.meaning_disagreement import check_meanings
from scripts.everyday_reasoning_replay import DATE, EDIT, FRIDAY, MEANINGS, MURAL, REMY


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
