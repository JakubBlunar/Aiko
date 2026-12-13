from unittest.mock import MagicMock

import pytest

from app.core.conversation.contingency import check_contingency
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.narrative_reasoning_replay import CAKE, EARLY, LATE, PLANS, REVISIONS, WAITING


@pytest.mark.parametrize(("boundary", "expected"), [
    ("by", "you'll collect the backdrop"),
    ("before", "Did the studio confirm before 4 pm?"),
])
def test_uncertain_arrival_only_needs_clarifying_when_it_changes_responsibility(boundary, expected):
    agreement = (f"If the studio confirms {boundary} 4 pm, I'll collect the backdrop. "
                 "Otherwise Ada will paint one.")
    report = "The studio first confirmed at either 3:59 pm or 4 pm. Whose turn is it?"
    assert expected in check_contingency(report, (agreement,)).reply


@pytest.mark.parametrize(("case", "expected"), [
    ("corrected early", "you'll pick up"), ("corrected late", "Sam will bake"),
    ("late reading", "you'll pick up"), ("reading alone", "Did the bakery confirm by noon?"),
    ("time withdrawn", "Did the bakery confirm by noon?"),
    ("either timely", "you'll pick up"), ("either late", "Sam will bake"),
    ("straddles cutoff", "Did the bakery confirm by noon?"),
    ("no invented result", "haven't mentioned receiving"), ("changed equipment", "Noor will host"),
])
def test_reconsider_timing_without_replacing_the_agreement(case, expected):
    _, history, question, _ = next(row for row in REVISIONS if row[0] == case)
    reply = check_contingency(question, reversed(history)).reply
    assert expected in reply and ("?" in reply) == ("?" in expected)


def test_reading_establishes_an_upper_bound_and_corrections_keep_independent_evidence():
    ask = " Whose turn is it?"
    early_read = "I read the bakery's confirmation at 11:58 am."
    assert "you'll pick up" in check_contingency(early_read + ask, [CAKE]).reply
    assert not check_contingency(early_read + ask, [LATE, CAKE]).reply
    assert not check_contingency(LATE + ask, [early_read, CAKE]).reply
    assert not check_contingency("Correction, the florist confirmed at noon." + ask,
                                 [LATE, CAKE]).reply
    assert not check_contingency("Correction, the bakery confirmed at 11:45 am." + ask,
                                 [LATE, EARLY, CAKE]).reply
    past = "As of 12:05 pm, the bakery hadn't confirmed."
    assert "Sam will bake" in check_contingency("Correction, the bakery confirmed." + ask,
                                                [LATE, past, CAKE]).reply


@pytest.mark.parametrize(("case", "expected"), [
    ("still open", "still open"),
    ("missed", "Sam will bake"),
    ("past check", "Did the bakery confirm by noon?"),
    ("did it happen", "haven't mentioned receiving the cake"),
    ("in time after wait", "you'll pick up"),
    ("after missed cutoff", "Sam will bake"),
    ("new status", "Sam will bake"),
    ("strict boundary", "Noor will host"),
    ("inclusive boundary", "still open"),
    ("other party", "Did the bakery confirm by noon?"),
    ("held-out update", "Did the printer confirm by 17:00?"),
    ("held-out delivery", "Yes, you mentioned receiving the signs."),
])
def test_silence_only_reaches_the_last_reported_check(case, expected):
    _, history, question, _ = next(row for row in WAITING if row[0] == case)
    reply = check_contingency(question, reversed(history)).reply
    assert expected in reply
    assert ("?" in reply) == ("?" in expected)
    if case in {"missed", "after missed cutoff", "new status", "strict boundary"}:
        assert "if " not in reply.lower()
    if case == "other party":
        assert "Sam" not in reply


def test_same_message_update_and_later_clock_do_not_imply_the_same_knowledge():
    waiting = "It's 11:50 am and the bakery hasn't confirmed yet."
    assert "still open" in check_contingency(f"{CAKE} {waiting} Who is responsible?").reply
    reply = check_contingency("It's 12:20 pm now. Who is responsible?", [waiting, CAKE]).reply
    assert "Did the bakery confirm" in reply
    assert "cutoff passed" not in reply
    earlier = check_contingency("It's 11:55 am now. Who is responsible?", [waiting, CAKE])
    assert "still open" in earlier.reply and "?" not in earlier.reply


@pytest.mark.parametrize("update", [
    "The bakery confirmed at 11:40 am.", "As of 10:50 am, the bakery hadn't confirmed.",
    "It's 2:10 and the bakery hasn't confirmed.", "It's 10:70 am now.",
    "The bakery may have confirmed.", "It's 12:20 pm and I haven't checked.",
])
def test_uncertain_or_inconsistent_updates_defer_to_chat(update):
    assert not check_contingency(update + " Whose turn is it?", [EARLY, CAKE]).reply


def test_late_offer_still_needs_acceptance_after_a_missed_check():
    history = ["As of 12:10 pm, the bakery hadn't confirmed.", CAKE]
    proposed = "I proposed we take the bakery's late offer. Whose turn is it?"
    accepted = "Sam and I agreed to take the bakery's late offer. Whose turn is it?"
    assert "still a suggestion" in check_contingency(proposed, history).reply
    assert "you'll pick up" in check_contingency(accepted, history).reply


@pytest.mark.parametrize(("case", "expected"), [
    ("before cutoff", "you'll pick up"), ("at cutoff", "you'll pick up"),
    ("after cutoff", "Sam will bake"), ("time unknown", "Did the bakery confirm by noon?"),
    ("cake not observed", "haven't mentioned receiving"),
    ("proposed exception", "Sam will bake"), ("accepted exception", "you'll pick up"),
    ("finished fallback", "Yes"), ("text without confirmation", "Did the bakery confirm"),
    ("strict cutoff", "Nina will bring"), ("held-out equipment", "Nina will bring"),
    ("current outcome only", "Yes"), ("explicitly missed", "Sam will bake"),
])
def test_conditional_outcomes(case, expected):
    _, history, q, _ = next(row for row in PLANS if row[0] == case)
    answer = check_contingency(q, reversed(history)).reply
    assert expected in answer
    if case in {"cake not observed", "current outcome only"}:
        assert "?" not in answer


def test_no_stale_or_unrelated_answers():
    assert not check_contingency("Do we have a bike yet?", [CAKE]).guidance
    assert not check_contingency("Whose turn is it?", ["We started playing cards.", CAKE]).guidance
    assert not check_contingency("What makes a good birthday card?", [CAKE]).guidance
    assert not check_contingency("Whose turn is it?", ["Nothing happened."] * 4 + [CAKE]).guidance


@pytest.mark.parametrize("update", [
    "Sam vetoed that plan.", "The cafe confirmed at 10 am.",
    "The bakery confirmed at 9 am yesterday.", "Please order it too.",
    "The bakery confirmed at 9 am. The bakery confirmed at 4 pm.",
    "The bakery declined to confirm by noon.",
])
def test_unrecognized_updates_do_not_settle_the_plan(update):
    assert not check_contingency(update + " Whose turn is it?", [CAKE]).reply


@pytest.mark.parametrize(("status", "gap"), [
    ("Ada is away all week.", True), ("Ada is free.", False), ("Leo is busy.", False),
])
def test_availability_qualifies_the_selected_branch_only(status, gap):
    source = ("If the studio confirms by noon, Leo will collect the backdrop. "
              "Otherwise Ada will paint one. The studio confirmed at 1 pm. ")
    reply = check_contingency(source + status + " Which plan applies?").reply
    assert "Ada will paint one" in reply
    assert ("new arrangement" in reply) == gap
    assert not check_contingency(source + "Ada is busy. Ada is free. Which plan applies?").reply
    assert not check_contingency(source + "Nina is away. Which plan applies?").reply


def test_ambiguous_clock_and_missing_completion():
    assert "Did the bakery confirm" in check_contingency(
        "The bakery first confirmed at 2:10. Who is responsible?", [CAKE]).reply
    answer = check_contingency("Do we have a cake yet?", [CAKE])
    assert "haven't mentioned receiving" in answer.reply


def test_single_message_and_public_followup(tmp_path):
    given = CAKE + " The bakery's first confirmation arrived at 12:20."
    assert "Sam will bake" in check_contingency(given + " Who is responsible?").reply
    db = ChatDatabase(tmp_path / "plan.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    model = MagicMock()
    runner = TurnRunner(model, db, PromptAssembler(db, persona_path=persona),
                        model="fixture", context_window=8192, max_tokens=200,
                        temperature=0, filler_enabled=False)
    db.add_message("fiction", "user", given)
    db.add_message("fiction", "assistant", "Go on.")
    tokens = []
    result = runner.run("fiction", "Do we have a cake yet?", on_token=tokens.append)
    assert "haven't mentioned receiving the cake" in result.text
    assert result.telemetry.practical_reply_kind == "conditional_agreement"
    assert "".join(tokens) == db.get_message_row(result.assistant_message_id).content == result.text
    model.chat_stream.assert_not_called()


@pytest.mark.parametrize(("rule", "time", "place"), [
    ("by", "15:00", "the courtyard"), ("by", "15:01", "the cafe"),
    ("before", "14:59", "the courtyard"), ("before", "15:00", "the cafe"),
])
def test_location_question_obeys_the_confirmations_actual_cutoff(rule, time, place):
    plan = (f"If the courtyard confirms {rule} 15:00, we use it. "
            "Otherwise we meet at the cafe.")
    question = f"The courtyard first confirmed at {time}. Where should we meet under that plan?"
    reply = check_contingency(question, [plan]).reply
    assert place in reply and ("the cafe" in reply) != ("the courtyard" in reply)


def test_location_is_not_guessed_after_a_changed_plan_or_wrong_confirmation():
    plan = "If the cabin confirms by noon, we use it. Otherwise we meet in the lobby."
    ask = "Where should we meet?"
    for fact in ("The studio confirmed at 11:00.", "The lobby is closed.",
                 "The cabin might have confirmed at 10:00."):
        assert not check_contingency(fact + " " + ask, [plan]).reply
    assert not check_contingency(ask, [CAKE]).guidance
    assert "Did the cabin confirm" in check_contingency(ask, [plan]).reply
    correction = "The cabin first confirmed at 11:55. Actually, the cabin confirmed at 12:05. "
    assert "lobby" in check_contingency(correction + ask, [plan]).reply
