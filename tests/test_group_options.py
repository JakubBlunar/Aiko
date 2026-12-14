from itertools import combinations
from unittest.mock import MagicMock

import pytest

from app.core.conversation.group_options import (
    SEPARATE_NEWS, UPDATE_GUIDE, PlanUpdate, check_group_options, read_group,
)
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage
from scripts.everyday_reasoning_replay import (
    ALL_DAYS, BOTH_DAYS, CANCELLED, CONDITIONS, GROUPS, INDIRECT, LIKE, MAYBE, PREFERENCES,
    ROOM, ROSTER, TRAIN, TRIO, UNCERTAIN,
)


@pytest.mark.parametrize(("scope", "answer"), [
    ("everyone except Sol", "Friday works for Pia and you."),
    ("everyone apart from me", "Tuesday works for Pia and Sol."),
    ("everyone except Pia and Sol", "Friday works for you."),
    ("everyone except Lee", "don't see Lee"),
    ("everyone except Pia, Sol and me", "leaves nobody"),
])
def test_exclusions_apply_only_to_the_stated_roster(scope, answer):
    roster = "Pia can do Tuesday or Friday. Sol can do Tuesday. I can do Friday."
    assert answer in check_group_options(f"Which night works for {scope}?", (roster,)).reply


def test_a_free_day_can_be_tentative_or_confirmed_but_a_preference_is_neither():
    from scripts.plan_change_cases import CASES, PLAN

    outputs = {key: check_group_options(text, (PLAN,)).reply for key, _, text, _ in CASES}
    assert "Otis" in outputs["possible"] and "Thursday" in outputs["possible"]
    assert "Thursday works" in outputs["confirmed"]
    assert outputs["wish"] and "Thursday works" not in outputs["wish"]
    assert outputs["switch"] and "Friday works" not in outputs["switch"]
    assert "Monday works" in outputs["pair"] and "Thursday" in outputs["pair"]


@pytest.mark.parametrize(("case", "expected", "absent"), [
    ("soft choice", ("Monday and Thursday work", "Tao prefers Monday"), ()),
    ("changed mind", ("Monday and Thursday work", "Tao prefers Thursday"), ("prefers Monday",)),
    ("hard change", ("Thursday works",), ("Monday",)),
    ("preference only", ("Monday works",), ("Thursday",)),
    ("unavailable elsewhere", ("Thursday works",), ("Monday",)),
    ("maybe preferred", ("Thursday works", "confirmation from Tao"), ("prefers", "Monday works")),
    ("split preferences", ("Nia prefers Thursday", "Tao prefers Monday"), ("decided",)),
    ("no preference", ("Monday and Thursday work",), ("prefers",)),
    ("smaller group", ("Monday and Thursday work",), ("Tao",)),
    ("other domain", ("Drift and Moss work", "You prefer Moss"), ("prefer Drift",)),
])
def test_preferences_rank_only_confirmed_shared_options(case, expected, absent):
    _, history, question, _ = next(row for row in PREFERENCES if row[0] == case)
    reply = check_group_options(question, reversed(history)).reply
    assert all(word in reply for word in expected)
    assert not any(word in reply for word in absent)


def test_preference_does_not_restore_a_withdrawn_day_or_override_a_condition():
    reply = check_group_options(ALL_DAYS, [LIKE, TRAIN, BOTH_DAYS]).reply
    assert "his train runs" in reply and "Thursday works" in reply and "prefers" not in reply
    history = ["Tao can also do Monday.", "Tao can't make Monday.", LIKE, BOTH_DAYS]
    answer = check_group_options(ALL_DAYS, history).reply
    assert "Monday and Thursday work" in answer and "prefers" not in answer
    assert "You prefer Thursday" in check_group_options(
        "I'd rather do Thursday. " + ALL_DAYS, [BOTH_DAYS + " I can do Monday or Thursday."]
    ).reply
    for unclear in ("Tao prefers Monday if the hotel is open.", "Ari prefers Thursday.",
                    "Tao prefers Monday or Tuesday.", "Tao would rather watch Monday."):
        assert not check_group_options(unclear + " " + ALL_DAYS, [BOTH_DAYS]).reply


@pytest.mark.parametrize(("case", "expected", "absent"), [
    ("train", ("no confirmed day", "For Tao, Monday depends on whether his train runs"),
     ("Monday works", "confirmation from Tao")),
    ("without Tao", ("Monday works for Nia and you",), ("Tao", "train")),
    ("other option", ("Thursday works", "For Tao, Monday depends"), ("Monday works",)),
    ("blocked elsewhere", ("no confirmed day",), ("train", "depends", "confirmation")),
    ("two requirements", ("his train runs", "For you, Monday depends on whether your shift ends"),
     ("Monday works",)),
    ("another maybe", ("his train runs", "confirmation from Nia"), ("confirmation from Tao",)),
    ("settled", ("Monday works for Nia, Tao, and you",), ("train", "depends")),
    ("withdrawn", ("no confirmed day",), ("train", "depends")),
    ("film access", ("Moss works", "For Eva, Drift depends on whether the subtitles work"),
     ("Drift works",)),
    ("initial offer", ("For Uma, Friday depends on whether the room is available",),
     ("Friday works",)),
    ("single earlier day", ("For Tao, Monday depends on whether his train runs",),
     ("Monday works",)),
])
def test_only_live_requirements_for_the_requested_group(case, expected, absent):
    _, history, question, _ = next(row for row in CONDITIONS if row[0] == case)
    reply = check_group_options(question, reversed(history)).reply
    assert all(part in reply for part in expected)
    assert not any(part in reply for part in absent)
    assert "?" not in reply


def test_conditions_survive_a_subset_question_but_not_a_replacement():
    history = [TRAIN + " Which days work for Nia and me?", ROSTER]
    assert "his train runs" in check_group_options(ALL_DAYS, history).reply
    assert "train" not in check_group_options("Tao can only do Thursday now. " + ALL_DAYS,
                                              history).reply
    assert not check_group_options("How many days are in a week?", history).guidance


def test_condition_scope_and_unsupported_evidence():
    for update in ("Tao can do Monday or Thursday if his train runs.",
                   "Tao can come if his train runs.",
                   "Tao can't do Monday if the bridge closes.",
                   "Tao can do Monday if his train runs and Nia can drive.",
                   "Tao can do Monday if his train runs, otherwise Tuesday.",
                   TRAIN + " Tao can do Monday if the road is open."):
        assert not check_group_options(update + " " + ALL_DAYS, [ROSTER]).reply
    reply = check_group_options("Tao can come on Monday only if I finish early. " + ALL_DAYS,
                                [ROSTER]).reply
    assert "Tao" in reply and "“I finish early”" in reply and "Monday works" not in reply


@pytest.mark.parametrize(("name", "expected", "absent"), [
    ("cancelled", ("His train was cancelled", "whether Monday still works for Tao"),
     ("Monday works", "can't", "whether his train runs")),
    ("next turn", ("Thursday works for Nia and Tao", "cancelled", "whether Monday"),
     ("Monday works",)),
    ("unaffected", ("Monday works for Nia and you",), ("Tao", "train")),
    ("already blocked", ("no confirmed day",), ("train", "whether")),
    ("other way", ("Monday works for Nia, Tao, and you",), ("train", "whether")),
    ("explicit no", ("no confirmed day",), ("train", "whether")),
    ("restored", ("running again", "whether Monday still works"), ("cancelled", "Monday works")),
    ("room", ("room isn't available", "whether Friday still works for Uma"), ("Friday works",)),
    ("film", ("Moss works", "subtitles stopped working", "whether Drift still works for Eva"),
     ("Drift works",)),
])
def test_indirect_report_changes_the_condition_not_the_answer(name, expected, absent):
    _, history, question, _ = next(row for row in INDIRECT if row[0] == name)
    reply = check_group_options(question, reversed(history)).reply
    assert all(part in reply for part in expected)
    assert not any(part in reply for part in absent)


def test_report_requires_one_matching_live_subject_and_property():
    for update in ("His train might be cancelled.", "Her train was cancelled.",
                   "His train was not delayed.", "His train was cancelled last year.",
                   "His train was cancelled but he found a ride."):
        assert not check_group_options(update + " " + ALL_DAYS, [TRAIN, ROSTER]).reply
    assert not check_group_options("The room is open. When can we all meet?", [ROOM]).reply
    for history in ([TRAIN, "Nia can do Monday if his train runs.", ROSTER],
                    ["Tao confirmed Monday.", TRAIN, ROSTER], [ROSTER], []):
        assert not check_group_options(CANCELLED, history).guidance
    assert not check_group_options(ALL_DAYS, [TRAIN, CANCELLED, ROSTER]).reply
    assert not check_group_options("How many letters are in Monday?", [CANCELLED, TRAIN]).guidance


def test_relevant_update_with_no_planning_question():
    answer = check_group_options(CANCELLED, [TRAIN, ROSTER])
    assert answer.guidance == UPDATE_GUIDE and not answer.reply
    assert read_group(CANCELLED, [TRAIN, ROSTER]) == PlanUpdate("Tao", "Monday")
    assert read_group("The room is no longer available.", [ROOM]) == PlanUpdate("Uma", "Friday")
    assert "cancelled" in check_group_options(
        TRAIN + " " + CANCELLED + " " + ALL_DAYS, [ROSTER]).reply


def test_reaction_respects_recent_openings_and_leaves_space_after_a_question():
    plan = PlanUpdate("Tao", "Monday")
    draft = {"reaction": "sympathy", "reply": "Ugh, that's frustrating!"}
    assert not plan.respond(draft, ["Ugh, that sounds rough."]).startswith("Ugh")
    assert "?" not in plan.respond({"reaction": "ask"}, ["Has Tao said anything yet?"])
    assert plan.respond({"reaction": "hope"}, ["I hope that works."]) == (
        "Fingers crossed for Monday.")
    assert plan.respond({"reaction": "hope", "reply": "Finally!"},
                        ["Oh no! I hope Monday still works out for Tao."]) == "Finally!"
    assert PlanUpdate("you", "Sunday").respond({"reaction": "ask"}, []) == (
        "Does Sunday still work for you?")


def test_another_cancellation_is_not_a_verdict_on_the_group():
    news = "The concert was cancelled."
    assert check_group_options(news, [TRAIN, ROSTER]).guidance == SEPARATE_NEWS
    assert not check_group_options(news, [ROSTER]).guidance
    assert not check_group_options("Her train was cancelled.", [TRAIN, ROSTER]).guidance


def test_report_preserves_other_peoples_conditions_and_transfers_to_other_subjects():
    history = ["I can do Monday if my shift ends early.", TRAIN, ROSTER]
    reply = check_group_options(CANCELLED + " " + ALL_DAYS, history).reply
    assert "whether your shift ends early" in reply and "still works for Tao" in reply
    assert "whether his train runs" not in reply
    for reason, report in (("the ferry runs", "The ferry has been canceled."),
                           ("the studio is open", "The studio is closed.")):
        history = [f"Tao can do Monday if {reason}.", ROSTER]
        assert read_group(report, history) == PlanUpdate("Tao", "Monday")


def test_standalone_change_and_followup_in_a_normal_turn(tmp_path):
    db = ChatDatabase(tmp_path / "update.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    model = MagicMock(last_usage=OllamaUsage(done_reason="stop"))
    model.chat_stream.return_value = iter(['{"reaction":"hope"}'])
    runner = TurnRunner(model, db, PromptAssembler(db, persona_path=persona), model="fixture",
                        context_window=8192, max_tokens=200, temperature=0, filler_enabled=False)
    for statement in (ROSTER, TRAIN):
        db.add_message("fiction", "user", statement)
        db.add_message("fiction", "assistant", "He could get a lift.")
    update = runner.run("fiction", CANCELLED, on_token=lambda _: None)
    assert update.telemetry.opinion_guidance == UPDATE_GUIDE
    assert update.text == db.get_message_row(update.assistant_message_id).content
    assert "Monday" in update.text and "Tao" in update.text
    followup = runner.run("fiction", "Which days work for Nia and Tao?", on_token=lambda _: None)
    assert "Thursday works" in followup.text and "cancelled" in followup.text
    assert "lift" not in followup.text
    model.chat_stream.assert_called_once()
    assert model.chat_stream.call_args.kwargs["format_json"]


def test_two_conditions_in_one_turn_do_not_replace_the_rest_of_the_roster():
    updates = TRAIN + " Nia can do Monday provided that the shop closes early."
    reply = check_group_options(updates + " " + ALL_DAYS, [ROSTER]).reply
    assert "train" in reply and "shop" in reply and "you" in reply
    assert "Thursday works" not in reply


@pytest.mark.parametrize(("case", "confirmed", "pending"), [
    ("downgrade", "", "Tao"),
    ("keep alternative", "Thursday works for Nia and Tao.", "Tao"),
    ("unaffected pair", "Monday works for Nia and you.", ""),
    ("uncertain again", "", "Tao"),
    ("two pending", "", "Tao and you"),
    ("one reconfirmed", "", "Nia"),
    ("after a question", "Monday works for Nia, Tao, and you.", ""),
    ("withdrawal", "", ""),
    ("movie", "Moss works for you and Eva.", "Eva"),
])
def test_changed_certainty_is_local_to_a_person_and_option(case, confirmed, pending):
    _, history, question, _ = next(row for row in UNCERTAIN if row[0] == case)
    reply = check_group_options(question, reversed(history)).reply
    expected = confirmed or "There's no confirmed day in common for Nia, Tao, and you."
    if pending:
        option = "Drift" if case == "movie" else "Monday"
        expected += f" {option} could work with confirmation from {pending}."
    assert reply == expected


def test_uncertainty_is_not_an_extra_attendee_or_a_blanket_withdrawal():
    for update in ("Monday is a maybe for me.", "I am not sure about Monday.",
                   "I might do Monday."):
        assert check_group_options(update + " " + ALL_DAYS, [ROSTER]).reply.endswith(
            "Monday could work with confirmation from you.")
    for update in ("Monday is a maybe for Bea.", "She isn't sure about Monday.",
                   "Tao isn't sure about Monday after six.", "Tao can't make Tuesday if it rains."):
        assert not check_group_options(update + " " + ALL_DAYS, [ROSTER]).reply
    assert not check_group_options("How many letters are in Monday?", [MAYBE, ROSTER]).guidance
    assert not check_group_options(ALL_DAYS, ["What can we all watch?", ROSTER]).reply


def test_changed_availability_can_recover_after_a_withdrawal():
    history = ["Tao can't do Monday.", MAYBE, ROSTER]
    reply = check_group_options("Tao might do Monday. " + ALL_DAYS, history).reply
    assert reply.endswith("Monday could work with confirmation from Tao.")
    assert check_group_options("Tao confirmed Monday. " + ALL_DAYS, history).reply == (
        "Monday works for Nia, Tao, and you.")
    assert check_group_options("Tao might switch to Monday. " + ALL_DAYS, [ROSTER]).reply == (
        "Monday works for Nia, Tao, and you.")


@pytest.mark.parametrize(("case", "phrases"), [
    ("pairwise only", ("no confirmed day",)), ("subset", ("Thursday works for Lea and Ben",)),
    ("possible switch", ("no confirmed day", "Wednesday could work", "confirmation from Ben")),
    ("confirmed switch", ("Wednesday works",)), ("withdrawn", ("no confirmed day",)),
    ("multiple common options", ("Monday and Tuesday work",)), ("unknown attendee", ("Val",)),
    ("films", ("no confirmed film",)), ("films subset", ("Moss works for Ben and you",)),
])
def test_intersections_and_group_members(case, phrases):
    _, history, question, _ = next(row for row in GROUPS if row[0] == case)
    answer = check_group_options(question, reversed(history))
    assert all(p in answer.reply for p in phrases)


@pytest.mark.parametrize(("case", "reply"), [
    ("another night", "Monday and Thursday work for Nia and Tao."),
    ("only remaining night", "Thursday works for Nia and Tao."),
    ("superseded maybe", "Thursday works for Nia and Tao."),
    ("remaining film", "Ember works for Nia and Tao."),
])
def test_revision_intersects_current_options(case, reply):
    _, history, question, _ = next(row for row in GROUPS if row[0] == case)
    assert check_group_options(question, reversed(history)).reply == reply


def test_two_restrictions_keep_the_other_participants_and_their_options():
    history = ["Nia can meet on Monday. Tao can meet on Monday. I can meet on Monday."]
    changes = "Nia can only meet on Friday now. Tao can only meet on Friday now."
    assert "no confirmed day in common for Nia, Tao, and you" in check_group_options(
        changes + " When can we all meet?", history).reply
    assert not check_group_options(
        "Tao can only do Friday after lunch now. When can we all meet?", history).reply
    assert not check_group_options(
        "May can only do Friday. Lou can only do Friday. Which days work for everyone?",
        history).reply


def test_individual_turns_keep_whole_group_and_open_changes():
    history = ["I can do Friday.", "Nia can do Monday or Friday.", "Ken can do Monday."]
    assert "no confirmed day" in check_group_options("When can we all meet?", history).reply
    assert "Ken and you" in check_group_options("I might do Monday. Ken might do Friday. "
                                                "Which night works for Ken and me?", history).reply
    assert not check_group_options("When can we all meet?", ["We finished rehearsal.", TRIO]).reply


def test_different_pairs_of_excluded_days():
    days = ("Monday", "Tuesday", "Friday")
    for excluded in combinations(days, 2):
        a, b = (set(days) - {d} for d in excluded)
        listings = f"Nia can do {' or '.join(sorted(a))}. Tao can do {' or '.join(sorted(b))}."
        result = check_group_options(listings + " Which nights work for everyone?").reply
        assert result == f"{(a & b).pop()} works for Nia and Tao."


def test_two_people_in_one_turn_do_not_hide_an_earlier_participant():
    history = ["Ben can do Thursday. I can do Thursday.", "Lea can do Monday."]
    assert "no confirmed day" in check_group_options("When can we all meet?", history).reply


def test_incomplete_roster_ambiguous_update_and_quoted_titles():
    assert not check_group_options("Which night works for all four of us?", [TRIO]).reply
    assert "What works for you" in check_group_options(
        "When can we all meet?", ["Lea can do Monday. Val can do Monday."]).reply
    assert not check_group_options("Ben confirmed I can do Wednesday. When can we all meet?",
                                   [TRIO]).reply
    assert not check_group_options("I can do Friday after six. When can we all meet?", [TRIO]).reply
    assert not check_group_options("Write a limerick about Friday.", [TRIO]).guidance
    films = ('Lea can watch "Pride and Prejudice" or "Friday". '
             'Ben can watch "Friday" or "Love, Actually". Which film works for everyone?')
    assert check_group_options(films).reply == "Friday works for Lea and Ben."


def test_checked_reply_streams_and_persists(tmp_path):
    db = ChatDatabase(tmp_path / "group.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    model = MagicMock()
    runner = TurnRunner(model, db, PromptAssembler(db, persona_path=persona), model="fixture",
                        context_window=8192, max_tokens=200, temperature=0, filler_enabled=False)
    db.add_message("fiction", "user", TRIO)
    db.add_message("fiction", "assistant", "Go on.")
    tokens = []
    turn = runner.run("fiction", "Which night works for Lea and Ben?", on_token=tokens.append)
    assert turn.text == "Thursday works for Lea and Ben."
    assert turn.telemetry.practical_reply_kind == "group_options"
    assert "".join(tokens) == db.get_message_row(turn.assistant_message_id).content == turn.text
    model.chat_stream.assert_not_called()


def test_counted_group_can_include_a_first_tentative_or_confirmed_offer():
    from scripts.cognition_transfer_cases import L66

    for label, rows, ask, _ in L66:
        reply = check_group_options(ask, [row[2] for row in reversed(rows)]).reply
        if label in ("L66-maybe", "L66a", "open"):
            person = {"L66-maybe": "Eli", "L66a": "Ray", "open": "Uma"}[label]
            assert "no confirmed day" in reply and f"confirmation from {person}" in reply
        elif label in ("wrong day", "later no"):
            assert "no confirmed day" in reply and "could work" not in reply
        else:
            assert " works for you" in reply and "confirmation" not in reply
        assert "Aiko" not in reply


def test_new_report_respects_group_size_and_existing_participants():
    offers = "I can do Tuesday. Jan can only do Tuesday."
    ask = "What works for the three of us?"
    for update in ("Max can't do Monday.", "Max prefers Tuesday.", "Max might switch to Tuesday.",
                   "Max just confirmed Tuesday but isn't sure.", "They might manage Tuesday.",
                   "Max confirmed Tuesday. Ava confirmed Tuesday.", "Max might manage Tuesday if "
                   "he's free.", "Max confirmed Tuesday after lunch."):
        assert not check_group_options(f"{update} {ask}", [offers]).reply
    assert not check_group_options("Max confirmed Tuesday. When can we all meet?", [offers]).reply
    assert not check_group_options("Max confirmed Tuesday. What works for the two of us?",
                                   [offers]).reply
    assert "confirmation from Jan" in check_group_options(
        "Jan might manage Tuesday. What works for the two of us?", [offers]).reply
    films = "I can watch Moss. Jan can watch Moss. Max might watch Moss."
    assert "Moss could work" in check_group_options(
        films + " Which film works for the three of us?").reply


def test_new_member_can_confirm_a_previously_declined_day():
    from scripts.cognition_checkpoint_cases import L66

    for (_, rows, text, _), marker in zip(
            L66, ("no confirmed day", "Monday works", "confirmation from Uma"), strict=True):
        assert marker in check_group_options(text, [rows[0][2]]).reply
    _, rows, text, _ = L66[1]
    for change in ("Leo confirmed Monday", "Uma confirmed Tuesday", "Uma prefers Monday"):
        assert not check_group_options(text.replace("Uma confirmed Monday", change),
                                       [rows[0][2]]).reply
