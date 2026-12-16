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


def test_reported_rule_uses_the_estimate_even_if_the_result_went_the_other_way(tmp_path):
    from scripts.cognition_transfer_cases import L74
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, target in L74:
            seed_rows(db, label, [(day or 12, role, msg) for day, role, msg in rows])
            answer = check_hindsight(question, "", db, label, label + ":now", None)
            assert answer.reply, label
            if target.startswith("no"):
                assert answer.reply.startswith("No."), label
                expected = ("car" if "van" in question else
                            "terrace" if "lounge" in question else "courtyard")
                assert expected in answer.reply
            else:
                assert answer.reply.startswith("Yes.") or "exception applied" in answer.reply


def test_rule_verdict_requires_matching_user_evidence_and_unqualified_question():
    from app.core.conversation.decision_hindsight import _rule_review
    from scripts.cognition_transfer_cases import ASK, VAN
    report = VAN + "The estimate said heavy demand so we picked the van."
    for role, statement, question in [
        ("assistant", report, ASK),
        ("user", report, ASK.replace("van", "car")),
        ("user", report, "The estimate changed. " + ASK),
        ("user", report.replace("said", "said possibly"), ASK),
        ("user", report.replace("said heavy", "said moderate"), ASK),
        ("user", report.replace("so we", "so I"), ASK),
    ]:
        assert not _rule_review(question, {"role": role, "content": statement})
    reverse = report.replace("picked the van", "picked the car")
    reply = _rule_review(ASK.replace("van", "car"), {"role": "user", "content": reverse})
    assert reply.startswith("No.") and "van" in reply


def test_time_references_do_not_compete_with_the_choice(tmp_path):
    from app.core.conversation.decision_hindsight import _reports_choice
    from scripts.independent_thought_cases import CAMP, HILL, RAIN, RS10

    assert not _reports_choice(RAIN)
    assert _reports_choice("After we chose the date, I opted for an early train.")
    db = ChatDatabase(tmp_path / "decisions.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, _, _ in RS10[:3]:
            seed_rows(db, label, rows)
            result = check_hindsight(CAMP, "", db, label, label + ":now", None)
            assert result.reply.startswith("Which decision") == (label == "two")
            if label == "warning":
                before, choice = result.guidance.split("Choice:")
                assert RAIN in before and HILL in choice and "stayed dry" not in choice
            if label == "after":
                assert "expect" in result.reply and "muddy" not in result.guidance
            if label == "two":
                assert "could fit" in result.reply


def test_advance_warning_and_later_update_depend_on_stated_order():
    from app.core.conversation.decision_hindsight import WARNING_REVIEW, warning_review
    from scripts.choice_contrast_replay import CASES

    for topic in ("trip", "print", "hall", "fair"):
        for when in ("early", "late"):
            text = CASES[f"24_{topic}_{when}"][0]
            contract = warning_review(text)
            assert contract and len(contract) + 2 <= len(WARNING_REVIEW)
            assert ("advance warning" in contract) == (when == "early")
            assert check_hindsight(text, "", None, "", "", None).guidance == WARNING_REVIEW
            assert not warning_review(text.replace("next time", "now"))
            assert not warning_review(text.replace("warning", "false warning"))
            assert not warning_review(text + " We also saw another warning.")


def test_reference_to_a_choice_is_not_itself_a_decision_or_a_warning_date():
    from app.core.conversation.decision_hindsight import warning_review

    line = "We got a warning about weather after we chose. "
    question = "Was that a bad call? What would you do next time?"
    assert not warning_review(line + question)
    assert not warning_review("We chose the park. " + line.replace("after", "when") + question)
