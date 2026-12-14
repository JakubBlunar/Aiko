from unittest.mock import MagicMock

import pytest

from app.core.conversation.outcome_comparison import check_outcomes
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.practical_reasoning_replay import EVENING, MEASURES, MORNING
from scripts.practical_reasoning_replay import BOUNDS, CHANCE, DRAWINGS, OUTCOMES


def test_spoken_counts_compare_each_requested_measure_across_adjacent_turns():
    split = check_outcomes(EVENING + MEASURES, MORNING).reply
    assert split == check_outcomes(MORNING + " " + EVENING + MEASURES).reply
    assert "higher for morning" in split and "higher for evening" in split
    assert "0.8 sketches per evening session" in split
    assert "was tied" in check_outcomes(EVENING.replace("four", "three") + MEASURES, MORNING).reply
    assert "Either group could be ahead" in check_outcomes(EVENING + CHANCE, MORNING).reply


@pytest.mark.parametrize(("duration", "expected"), [
    ("", "How many hours"),
    ("The morning sessions took 6 hours in total.", "1 sketch per hour"),
    ("The morning sessions took 6 hours in total. The evening sessions took 4 hours in total.",
     "hourly rates were tied"),
    ("Each morning session took two hours. Each evening session took three hours.",
     "higher for the morning sessions"),
    ("The morning sessions took 6 hours in total. Actually it took longer.", ""),
])
def test_hours_and_session_counts_are_different_denominators(duration, expected):
    question = (EVENING + " " + duration + " Which group averaged more sketches per hour?").strip()
    reply = check_outcomes(question, MORNING).reply
    assert expected in reply if expected else not reply


@pytest.mark.parametrize("other", [
    EVENING.replace("sessions", "shifts"),
    EVENING.replace("finished", "started"), EVENING.replace("evening", "morning"),
    EVENING + " Some were already finished when I arrived.",
])
def test_split_observations_require_comparable_reports(other):
    assert not check_outcomes(other + MEASURES, MORNING).reply


def test_different_output_names_leave_the_requested_count_open_in_either_order():
    posters = EVENING.replace("sketches", "posters")
    for current, prior in ((MORNING, posters), (posters, MORNING)):
        reply = check_outcomes(current + MEASURES, prior).reply
        assert "6 sketches" in reply and "evening count was for posters" in reply
        assert "averaging 0.6 per session" in reply
        assert "How many sketches" in reply and "higher" not in reply
    assert not check_outcomes(posters + " Actually, all four were sketches." + MEASURES,
                              MORNING).reply


@pytest.mark.parametrize(("case", "required"), [
    ("known beats ceiling", ["higher for evening", "2/5 evening", "at most 3 of 10 morning"]),
    ("possible tie", ["A tie is possible", "morning sessions can't be ahead",
                      "number of morning sessions with a finish"]),
    ("overlap", ["Either group", "1 to 3 of 10 morning", "1 to 5 of 5 evening"]),
    ("both bounded", ["higher for group", "at least 1 of 3 group", "at most 2 of 12 solo"]),
    ("reversed", ["higher for weekday shifts", "at most 2 of 12 weekend shifts"]),
    ("single opportunity", ["higher for morning", "1/1 morning session", "at most 3 of 5"]),
    ("other measure", ["0.3 pages per morning session", "1.6 pages per evening session"]),
])
def test_missing_exact_counts_can_still_settle_the_comparison(case, required):
    _, history, question, _ = next(row for row in BOUNDS if row[0] == case)
    reply = check_outcomes(question, next(reversed(history), "")).reply
    for phrase in required:
        assert phrase in reply
    if case in ("possible tie", "overlap"):
        assert "higher for" not in reply
    else:
        assert "need" not in reply


def test_unrelated_followup_does_not_borrow_the_denominator():
    _, history, question, _ = BOUNDS[-1]
    answer = check_outcomes(question, history[0])
    assert not answer.reply and not answer.guidance


def test_only_possible_source_of_multiple_finishes_tightens_the_ceiling():
    report = ("I made 4 cards in 10 morning sessions and 2 in 5 evening sessions. "
              "In the evenings 2 sessions had a finish. Some sessions produced several cards.")
    assert "at most 3 of 10" in check_outcomes(report + CHANCE).reply
    assert not check_outcomes(report + " In the mornings 4 sessions had a finish." + CHANCE).reply


def test_bounds_respect_incompatible_units_and_zero_opportunities():
    assert not check_outcomes("I made 3 cards in 1 morning session and 2 in 6 evening shifts."
                              + CHANCE).reply
    answer = check_outcomes("I made 3 cards in 1 morning session and 0 in 0 evening sessions."
                            + CHANCE).reply
    assert "1/1 morning session with a finish" in answer
    assert "no evening sessions" in answer and "higher" not in answer


def test_winner_matches_all_distributions_of_small_counts():
    # Independently enumerate which sessions could contain the reported outputs.
    from itertools import product

    def counts(outputs, sessions):
        return {len(set(placement)) for placement in product(range(sessions), repeat=outputs)}

    for a, b, na, nb in product(range(5), range(5), range(1, 5), range(1, 5)):
        text = f"I made {a} cards in {na} morning sessions and {b} in {nb} evening sessions."
        reply = check_outcomes(text + CHANCE).reply
        assert reply
        differences = {x * nb - y * na for x in counts(a, na) for y in counts(b, nb)}
        assert ("higher for morning" in reply) == (min(differences) > 0)
        assert ("higher for evening" in reply) == (max(differences) < 0)
        assert ("was tied" in reply) == (differences == {0})


@pytest.mark.parametrize(("case", "required"), [
    ("totals", ["higher for morning", "6 drawings", "4 drawings"]),
    ("opposite winners", ["higher for morning", "higher for evening", "4/5 evening sessions"]),
    ("denominator reversal", ["higher for morning", "6/10 morning", "4/8 evening"]),
    ("tie", ["higher for morning", "was tied", "6/9", "4/6"]),
    ("missing opportunities", ["higher for morning", "6/10", "number of evening sessions"]),
    ("multiple finishes", ["higher for morning", "morning sessions with a finish",
                           "evening sessions with a finish"]),
    ("throughput", ["higher for evening", "0.6 drawings per morning", "0.8 drawings per evening"]),
    ("no opportunities", ["0.5 sketches per weekday", "no weekend sessions"]),
    ("follow-up", ["higher for evening", "0.6 drawings", "0.8 drawings"]),
    ("known successes", ["higher for morning", "5/10", "2/5"]),
    ("causal claim", ["can't establish", "time spent", "0.8 pages", "0.6 pages"]),
    ("labelled runs", ["higher for indoor", "4 laps per indoor run", "2 laps per outdoor run"]),
])
def test_requested_quantity_and_units(case, required):
    _, history, question, _ = next(row for row in OUTCOMES if row[0] == case)
    answer = check_outcomes(question, next(reversed(history), "")).reply
    for phrase in required:
        assert phrase in answer
    if case in ("denominator reversal", "no opportunities"):
        assert "higher for evening" not in answer
        assert "higher for weekday" not in answer


@pytest.mark.parametrize("extra", [
    "Actually I lost track on Fridays.", "Please send this to the group.",
    "The units are estimates.", "Each session had at most one page.",
    "In the evenings 7 sessions had a finish.", "In the mornings 0 sessions had a finish.",
])
def test_unrecognized_or_inconsistent_report_stays_in_chat(extra):
    assert not check_outcomes(f"{DRAWINGS} {extra} When did I finish more?").reply


def test_followup_uses_only_the_requested_metric_and_item():
    prior = DRAWINGS + " When did I finish more?"
    assert "total" not in check_outcomes("Which had higher throughput?", prior).reply
    assert "0.8 drawings" in check_outcomes("Which had higher throughput?", prior).reply
    assert not check_outcomes("Which group averaged more pages per session?", prior).guidance
    assert not check_outcomes("Which hat looks better?", prior).guidance
    assert not check_outcomes(DRAWINGS + " Which hat looks better?").guidance
    assert not check_outcomes("Which had higher throughput?", "I bought a hat.").guidance


def test_success_counts_unknown_without_single_output_condition():
    answer = check_outcomes(DRAWINGS + " When was I more likely to finish one?").reply
    assert answer.count("with a finish") == 2
    assert "higher" not in answer


def test_first_group_can_have_the_missing_denominator():
    reply = check_outcomes("I finished 12 tasks in the mornings and 10 in 5 evening shifts. "
                           "When did I finish more tasks per shift?").reply
    assert "2 tasks per evening shift" in reply and "number of morning shifts" in reply


@pytest.mark.parametrize(("prior", "question", "expected"), [
    (DRAWINGS, "Which had higher throughput?", "0.8 drawings per evening session"),
    (MORNING, EVENING + MEASURES, "0.8 sketches per evening session"),
    (MORNING, EVENING.replace("sketches", "posters") + MEASURES, "How many sketches"),
])
def test_checked_comparison_streamed_and_saved(tmp_path, prior, question, expected):
    db = ChatDatabase(tmp_path / "outcomes.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    model = MagicMock()
    runner = TurnRunner(model, db, PromptAssembler(db, persona_path=persona),
                        model="fixture", context_window=8192, max_tokens=200,
                        temperature=0, filler_enabled=False)
    db.add_message("fiction", "user", prior)
    db.add_message("fiction", "assistant", "Go on.")
    tokens = []
    result = runner.run("fiction", question, on_token=tokens.append)
    assert expected in result.text
    assert "".join(tokens) == db.get_message_row(result.assistant_message_id).content == result.text
    model.chat_stream.assert_not_called()


def test_minutes_and_hours_mix_without_inventing_missing_shift_lengths():
    from scripts.cognition_checkpoint_cases import L60

    for (_, rows, text, _), marker in zip(L60, ("tied", "higher for the short", "How many hours"),
                                          strict=True):
        reply = check_outcomes(text, rows[0][2]).reply
        assert marker in reply and "4 cards per hour" in reply
    assert not check_outcomes(L60[1][2].replace("30 minutes", "0 minutes"), L60[1][1][0][2]).reply


def test_mixed_durations_keep_group_totals_separate_from_each_session():
    from scripts.decision_boundary_cases import L60

    for (_, rows, text, _), marker in zip(L60, (
        "4 bowls per hour", "16 bowls per hour", "How many hours",
        "16/3 bowls per hour", "4/3 bowls per hour",
    ), strict=True):
        reply = check_outcomes(text, rows[0][2]).reply
        assert marker in reply and "4.5 bowls per hour" in reply
    for invalid in ("1 minute 30 minutes", "1 hour 95 minutes", "1 hour and a break"):
        assert not check_outcomes(text.replace("1 hour 30 minutes", invalid), rows[0][2]).reply
