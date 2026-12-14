from contextlib import closing

from app.core.conversation.personal_milestone import (
    QUIET_OUTCOME, check_milestone, check_preparation, preparation_reply, quiet_outcome_reply,
)
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.personal_perspective_replay import GOAL, UPDATE


def test_quiet_reaction_drops_speculation_without_accepting_a_qualified_claim():
    assert quiet_outcome_reply({"reply": "That sounds lovely, Bea. You must have saved the day."}
                               ) == "That sounds lovely."
    assert quiet_outcome_reply({"reply": "What a relief if your spare worked!"}) == "I hear you."


def test_preparation_for_a_named_group_stops_at_the_intended_benefit(tmp_path):
    source = "I tested the lantern before the night walk so our neighbours could see the path."
    db = ChatDatabase(tmp_path / "walk.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(2, "user", source)])
        offer = check_preparation("The night walk went smoothly. I barely did anything.",
                                  "", db, "sam", "sam:here", None)
        for earlier in (source.replace("I tested", "I meant to test"),
                        source.replace("I tested", "My neighbour tested")):
            quiet = check_preparation("The night walk went smoothly. I barely did anything.",
                                      earlier, db, "sam", "sam:here", None)
            assert quiet.guidance == QUIET_OUTCOME
    assert "I tested the lantern before the night walk" in offer.guidance
    assert "neighbours could see" not in offer.guidance


def test_preparation_is_optional_attributed_scoped_and_current(tmp_path):
    from scripts.companion_contribution_replay import OTHER, PLAN, SIGN_WORK, SUPPER

    db = ChatDatabase(tmp_path / "prep.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def read(text=SUPPER, previous="", key="sam:here"):
            return check_preparation(text, previous, db, "sam", key, None)

        seed_rows(db, "someone", [(2, "user", SIGN_WORK)])
        seed_rows(db, "sam", [(3, "assistant", SIGN_WORK)])
        assert not read().guidance
        seed_rows(db, "sam", [(4, "user", PLAN)])
        assert read().guidance == QUIET_OUTCOME
        seed_rows(db, "sam", [(5, "user", OTHER)])
        assert read().guidance == QUIET_OUTCOME
        seed_rows(db, "sam", [(6, "user", SIGN_WORK)])
        action = SIGN_WORK.split(" so people")[0]
        assert action in read().guidance and "so people" not in read().guidance and not read().reply
        assert NOW.replace(day=6).date().isoformat() not in read().guidance
        generic = "Everyone found the room. I barely did anything tonight."
        assert not read(generic).guidance
        assert action in read(generic, "Back from the community supper!").guidance
        assert not read("Everyone found the hotel. I barely did anything.").guidance
        assert not read(SUPPER.replace("supper", "concert")).guidance
        assert not read(key="sam:private:noremember").guidance
        seed_rows(db, "sam", [(7, "user", "Actually my neighbour did the community supper sign.")])
        assert read().guidance == QUIET_OUTCOME
        assert not read("How do I pack the signs away?").guidance
        assert "replace any earlier guess" in read("Turns out everyone used the kitchen.",
                                                   SUPPER).guidance


def test_optional_credit_is_bound_to_the_source_even_when_the_reader_invents_an_effect():
    context = '\nTheir words from the earlier conversation: "I packed my spare cable"'
    update = "The stream went smoothly. I hardly did anything."
    guess = {"mention_preparation": True, "reply": "Everybody saw you save the stream!"}
    assert preparation_reply(guess, context, update) == (
        "You packed your spare cable. That counts, too.")
    assert preparation_reply(dict(guess, reply="Good thinking!"), context, update).endswith(
        "Good thinking!")
    assert preparation_reply(dict(guess, mention_preparation=False, reply="Nice!"),
                             context, update) == "Nice!"
    assert preparation_reply(guess, "no source", update) == ""
    assert "cable" not in preparation_reply(guess, context, update, revision=True)
    for ending in ("No compliments please.", "Please don't praise me.",
                   "I wasn't looking for credit."):
        assert "cable" not in preparation_reply(guess, context, update + " " + ending)
    for ending in ("No credit card needed.", 'Jo said "Please do not thank me."'):
        assert "cable" in preparation_reply(guess, context, update + " " + ending)
    for who in ("Two guests", "Several people", "Both guests"):
        report = who + " told me the sign helped them find the supper."
        assert "directly from them" in preparation_reply(guess, context, report)
        assert "directly from them" not in preparation_reply(
            guess, context, report + " Actually they meant a different sign.")
    assert "directly from them" not in preparation_reply(
        guess, context, "I hope two guests tell me the sign helped them.")


def test_requires_the_users_goal_actor_subject_and_qualifier(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def guidance(text=UPDATE, key="sam:now"):
            return check_milestone(text, db, "sam", key, None).guidance

        seed_rows(db, "other", [(2, "user", GOAL)])
        seed_rows(db, "sam", [(3, "assistant", GOAL)])
        assert not guidance()
        seed_rows(db, "sam", [(5, "user", GOAL)])
        assert GOAL in guidance()
        answer = check_milestone(UPDATE, db, "sam", "sam:now", None).reply
        assert "doors open at eight" in answer and "Italian" in answer
        assert not guidance(key="sam:private:noremember")
        assert not guidance(UPDATE.replace("Italian", "French"))
        assert not guidance(UPDATE.replace("I rang", "my friend rang"))
        assert not guidance(UPDATE.replace("No time to write a script", "I read a script"))
        seed_rows(db, "sam", [(9, "user", "Unscripted calls in Italian are already routine.")])
        assert not guidance()


def test_goal_evidence_is_scoped_to_the_achievement_and_the_person(tmp_path):
    from app.core.conversation.personal_milestone import MILESTONE, OCCASION, occasion_guidance
    from scripts.cognition_transfer_cases import L76, PIECE

    db = ChatDatabase(tmp_path / "goals.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for index, (label, rows, text, _) in enumerate(L76):
            owner = f"pilot-{index}"
            seed_rows(db, owner, [(day or 10, actor, line) for day, actor, line in rows])
            answer = check_milestone(text, db, owner, owner + ":now", None)
            if label in ("L76-met", "L76-met-recent", "L76a", "performance"):
                assert answer.guidance.startswith(MILESTONE), label
                assert rows[0][2] in answer.guidance
            else:
                assert not answer.guidance
                assert occasion_guidance(text) == OCCASION
        seed_rows(db, "sam", [PIECE, (4, "user", "I want to ride 1.5 miles without stopping.")])

        def check(text):
            return check_milestone(text, db, "sam", "sam:now", None).guidance

        assert not check("I rode 1.1 miles without stopping.")
        assert check("I rode 1.5 miles without stopping.")
        assert not check("I played North Wind from memory but forgot the last page.")
        assert not check("I played North Wind with the score.")
        assert not check("I almost played North Wind from memory!")
        assert not occasion_guidance("I played North Wind from memory. No compliments please.")
        assert not occasion_guidance("What did I play from memory?")


def test_unclaimed_preparation_can_keep_just_the_reaction():
    news = "The event went smoothly. I hardly did anything."
    response = {"mention_preparation": False, "reply": "Nice! You saved the day."}
    assert preparation_reply(response, "", news) == "Nice!"
    assert preparation_reply(response, "", news + " No compliments please.") == "I hear you."


def test_partial_report_keeps_the_scope_and_leaves_the_full_goal_open(tmp_path):
    from app.core.conversation.personal_milestone import activity_reply
    from scripts.cognition_independence_cases import SCORE

    db = ChatDatabase(tmp_path / "scope.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [SCORE])
        for portion in ("opening", "second movement", "final bars"):
            part = f"I played the {portion} of Blue Hour from memory!"
            assert not check_milestone(part, db, "sam", "sam:now", None).guidance
            assert portion in activity_reply({"emphasize_condition": True}, part, goal=False)
        assisted = "I played Blue Hour with the score open!"
        assert not check_milestone(assisted, db, "sam", "sam:now", None).guidance
        assert "played Blue Hour with the score open" in activity_reply(
            {"emphasize_condition": True}, assisted, goal=False)
        seed_rows(db, "sam", [(7, "user", part), (8, "user", assisted)])
        full = "I played Blue Hour from memory!"
        assert check_milestone(full, db, "sam", "sam:now", None).guidance
        seed_rows(db, "other", [(3, "user", "I want to read the first chapter of Stone.")])
        assert check_milestone("I read the first chapter of Stone.", db, "other",
                               "other:now", None).guidance


def test_only_a_completed_matching_attempt_can_retire_a_goal(tmp_path):
    from scripts.milestone_progress_cases import FULL, L76, PIECE

    db = ChatDatabase(tmp_path / "attempts.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, text, target in L76:
            seed_rows(db, label, rows)
            answer = check_milestone(text, db, label, label + ":now", None)
            assert bool(answer.guidance) == (target == "goal available"), label

        seed_rows(db, "sam", [PIECE])

        def check(text):
            return check_milestone(text, db, "sam", "sam:now", None).guidance

        for attempt in ("I played North Wind, not from memory.",
                        "I played North Wind without help, with the score open.",
                        "I played North Wind and my cousin played South Wind from memory."):
            assert not check(attempt)
        assert check(FULL)
        seed_rows(db, "sam", [(8, "user", "I played South Wind with notes. " + FULL)])
        assert not check(FULL)


def test_preparation_does_not_borrow_another_sentences_actor_or_occasion(tmp_path):
    from app.core.conversation.personal_milestone import PREPARATION
    from scripts.preparation_scope_cases import L80, WALK, WORK

    db = ChatDatabase(tmp_path / "occasion.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, text, target in L80:
            seed_rows(db, label, rows)
            answer = check_preparation(text, "", db, label, label + ":now", None)
            if target == "no user credit":
                assert answer.guidance == QUIET_OUTCOME, label
            else:
                assert answer.guidance.startswith(PREPARATION), label
                assert "I tested the lantern before the night walk" in answer.guidance
                assert "lunch" not in answer.guidance and "follow the path" not in answer.guidance

        seed_rows(db, "sam", [(4, "user", WORK)])
        for latest in ("I packed lunch and Jo tested the lantern before the night walk.",
                       "I left the house before the night walk.",
                       "I was wrong about the night walk.",
                       "I meant to test the lantern before the night walk."):
            assert check_preparation(WALK, latest, db, "sam", "sam:now",
                                     None).guidance == QUIET_OUTCOME
        seed_rows(db, "sam", [(9, "user", "I was wrong about the night walk."),
                              (11, "user", WORK)])
        assert check_preparation(WALK, "", db, "sam", "sam:now",
                                 None).guidance.startswith(PREPARATION)
