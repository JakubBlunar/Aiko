from contextlib import closing

from app.core.conversation.decision_hindsight import _headcount_choice, check_hindsight
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.hindsight_cases import AFTER, MOVE, RAIN, SHELTER, SUN, THEN
from scripts.longitudinal_reasoning_replay import NOW, seed_rows


def test_timing_roles_scope_and_question_lens(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [RAIN, SHELTER, MOVE, SUN,
                  (4, "user", "The picnic forecast was revised the next day."),
                  (5, "user", "The concert turned out badly.")])
        seed_rows(db, "else", [(1, "user", "The picnic forecast mentioned snow.")])
        def answer(text):
            return check_hindsight(text, "", db, "sam", "sam:now", None)

        result = answer(THEN).guidance
        assert RAIN[2] in result.split("Choice:")[0] and SHELTER[2] in result.split("Choice:")[0]
        assert SUN[2] not in result
        assert SUN[2] in answer(AFTER).guidance.split("Reported outcome:")[1]
        assert "revised" in result.split("Other remarks")[1]
        assert "concert" not in result and "snow" not in result
        assert "eventual result known" in answer(AFTER).guidance
        assert not answer("Write about the picnic.").guidance
        assert not answer("In hindsight, can you write a song about the picnic?").guidance
        pronoun = check_hindsight("Would you make that call again with the same information?",
                                  "We moved the picnic indoors.", db, "sam", "sam:now", None)
        assert RAIN[2] in pronoun.guidance


def test_requesting_an_earlier_basis_does_not_supply_one(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(2, "user", "We decided to hire a van for the market."),
                              (4, "user", "The market turned out quiet.")])
        question = "Was hiring the van reasonable, given what we knew?"
        def answer(text):
            return check_hindsight(text, "", db, "sam", "sam:now", None)

        assert "What did we expect" in answer(question).reply
        assert "What did we expect" not in answer("We expected heavy crates. " + question).reply


def test_headcount_review_needs_a_single_matching_estimate():
    choice = {"content": "We decided to reserve 45 seats."}
    basis = {"role": "user", "content": "We expected 45 students."}
    assert "If you were allowing one per person" in _headcount_choice(choice, [basis], "Why?")
    for note in ("We expected 54 students.", "We expected at most 45 students."):
        assert not _headcount_choice(choice, [dict(basis, content=note)], "Why?")
    assert not _headcount_choice(choice, [basis], "We also needed spare seats. Was it reasonable?")
    assert not _headcount_choice(choice, [basis], "Was it reasonable despite the budget?")


def test_spoken_counts_and_per_person_rate_require_matching_units():
    choice = {"content": "We decided to reserve 42 seats."}
    basis = {"role": "user", "content": "We expected forty two visitors."}
    assert "one per person" in _headcount_choice(choice, [basis], "Was it reasonable?")
    for who, what in (("visitor", "tickets"), ("guide", "seats")):
        question = f"Each {who} needed two {what}. Was it reasonable?"
        assert not _headcount_choice(choice, [basis], question)
    assert "84 seats" in _headcount_choice(choice, [basis], "Each visitor needed two seats. Why?")
