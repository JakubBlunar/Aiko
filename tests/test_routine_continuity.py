from contextlib import closing

from app.core.conversation.routine_continuity import check_routine, check_shortcut
from app.core.conversation.routine_continuity import SHORTCUT_VIEW, shortcut_view_reply
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.routine_continuity_cases import (
    ASK, CONTINUED, CORRECTION, LOGISTICS, OLD, READING, SHIFT,
)


def test_shortcut_uses_the_speakers_link_and_lets_a_new_routine_replace_it(tmp_path):
    from scripts.companion_contribution_replay import BREAKFAST, DELIVERY, ERRAND, WALK_ASK, WEEKEND

    db = ChatDatabase(tmp_path / "shortcut.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def offer(text=DELIVERY, previous="", key="sam:here"):
            return check_shortcut(text, previous, db, "sam", key, None)

        seed_rows(db, "other", [(2, "user", ERRAND)])
        seed_rows(db, "sam", [(2, "assistant", ERRAND), (3, "user", WEEKEND),
                              (4, "user", ERRAND.replace("Saturdays", "Sundays")),
                              (5, "user", "I get groceries on Saturdays. " + WEEKEND),
                              (5, "user", "I get groceries on Saturdays, and " + WEEKEND),
                              (5, "user", ERRAND.replace("the shop", "the guitar shop"))])
        assert not offer().guidance
        seed_rows(db, "sam", [(6, "user", ERRAND)])
        assert ERRAND in offer().guidance and not offer().reply
        assert not offer(key="sam:hidden:noremember").guidance
        assert not offer("I could get my tickets delivered. That would save an hour.").guidance
        assert not offer("How can I get my Saturday groceries delivered faster?").guidance
        assert not offer("We could have breakfast instead.", DELIVERY).guidance
        assert "let the old concern go" in offer(BREAKFAST, DELIVERY).guidance
        assert not offer(DELIVERY + " " + BREAKFAST).guidance
        seed_rows(db, "sam", [(7, "assistant", WALK_ASK), (7, "user", BREAKFAST)])
        assert not offer().guidance


def test_invited_change_keeps_each_ritual_with_its_speaker(tmp_path):
    from scripts.routine_continuity_cases import (
        BREAKFAST_PLEASURE, BREAKFAST_STORIES, ENDS, MOVES, SLEEP, VIEW,
    )

    db = ChatDatabase(tmp_path / "ritual.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def view(question=VIEW, previous=SLEEP + " " + ENDS, key="sam:current"):
            return check_routine(question, previous, db, "sam", key, None)

        seed_rows(db, "other", [(1, "assistant", BREAKFAST_STORIES)])
        seed_rows(db, "sam", [(1, "assistant", "I love sparrows. The platform was empty.")])
        assert not view().guidance
        seed_rows(db, "sam", [(2, "user", BREAKFAST_PLEASURE)])
        assert '"speaker": "user"' in view().guidance and BREAKFAST_STORIES not in view().guidance
        seed_rows(db, "sam", [(3, "assistant", BREAKFAST_STORIES)])
        assert BREAKFAST_STORIES in view("I could eat at home. " + VIEW).guidance
        moved = view(SLEEP + " " + MOVES + " " + VIEW, previous="")
        assert BREAKFAST_STORIES in moved.guidance and not moved.reply
        assert not view(previous=SLEEP).guidance
        assert not view(key="sam:hidden:noremember").guidance
        assert not view("What do you think of the new menu?").guidance
        assert not view("My new film ends at the platform. What do you think of the new film?",
                        previous="").guidance
        assert not view("What time is the new train?").guidance


def test_cost_change_leaves_spending_and_free_time_open(tmp_path):
    from scripts.ritual_cost_cases import CASES

    db = ChatDatabase(tmp_path / "cost.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for case, history, text, _ in CASES:
            seed_rows(db, case, history)
            result = check_routine(text, "", db, case, case + ":now", None)
            assert "actual payment" in result.guidance and not result.reply
            assert history[0][-1] in result.guidance
            assert f'"speaker": "{history[0][1]}"' in result.guidance


def test_ritual_quote_keeps_the_word_that_makes_an_ending_uncertain():
    from app.core.conversation.routine_continuity import cites_ritual_status

    update = "I gain an hour, but the drawing swaps might not continue."
    assert cites_ritual_status("swaps might not continue", update)
    assert not cites_ritual_status("continue", update)
    assert not cites_ritual_status("I gain an hour", update)
    ended = "The drawing swaps ended. I might have time for another group."
    assert cites_ritual_status("swaps ended. I might have time for another group", ended)
    assert not cites_ritual_status("swaps ended. I have time for another group", ended)
    assert cites_ritual_status("swaps ended", ended)
    assert not cites_ritual_status("might not continue", ended)


def test_follow_the_changed_activity_and_both_accounts(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [OLD, SHIFT, CONTINUED, READING, CORRECTION,
                  (16, "user", "I miss seeing parrots at the zoo.")])
        seed_rows(db, "other", [(12, "user", "I miss Sunday skating.")])
        result = check_routine(ASK, "", db, "sam", "sam:current", None)
        for _, _, content in (OLD, SHIFT, CONTINUED, READING, CORRECTION):
            assert content in result.guidance
        assert "parrots" not in result.guidance and "skating" not in result.guidance
        assert CORRECTION[2] in result.reply and READING[2] in result.reply
        assert not check_routine("Did we lose our keys?", "", None, "", "", None).guidance
        assert check_routine(ASK, "", db, "sam", "sam:x:noremember", None).reply
        seed_rows(db, "solo", [OLD])
        assert "don't have a later account" in check_routine(
            "What became of our Sunday calls?", "", db, "solo", "solo:now", None).reply
        seed_rows(db, "logistics", [OLD, SHIFT, LOGISTICS])
        assert LOGISTICS[2] in check_routine(ASK, "", db, "logistics", "logistics:now", None).reply


def test_shortcut_view_can_choose_whether_to_raise_the_named_value(tmp_path):
    from scripts.routine_continuity_cases import L81
    db = ChatDatabase(tmp_path / "shortcuts.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, text, _ in L81:
            seed_rows(db, label, rows)
            result = check_shortcut(text, "", db, label, label + ":current", None)
            assert result.guidance.startswith(SHORTCUT_VIEW)
            if label == "time together on errand":
                assert "talk on the way" in shortcut_view_reply({"focus": "tradeoff"},
                                                                result.guidance)
                assert "talk" not in shortcut_view_reply({"focus": "saving"}, result.guidance)
            else:
                assert "saves you time" in result.reply


def test_explicit_cost_question_follows_the_original_person_and_activity(tmp_path):
    from scripts.cognition_transfer_cases import L81
    db = ChatDatabase(tmp_path / "loss.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, message, _ in L81:
            seed_rows(db, label, [(day or 12, role, content) for day, role, content in rows])
            reply = check_shortcut(message, "", db, label, label + ":now", None).reply
            if label == "another person":
                assert "Mae" not in reply
                continue
            assert rows[0][2] in reply
            stays = label in {"L81-kept", "L81-kept-recent", "L81b", "walk stays"}
            assert ("still leaves room" in reply) == stays
            if label == "different activity":
                assert "Would that part still fit?" in reply


def test_loss_requires_the_right_owner_and_an_unchanged_account(tmp_path):
    from scripts.cognition_transfer_cases import WALK
    db = ChatDatabase(tmp_path / "loss.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer(change):
            return check_shortcut("It saves time. " + change + " What would I lose by switching?",
                                  "", db, "sam", "sam:now", None).reply

        stop = "I'd stop visiting the library."
        seed_rows(db, "else", [WALK])
        seed_rows(db, "sam", [(5, "assistant", WALK[2])])
        assert "Mae" not in answer(stop)
        seed_rows(db, "sam", [WALK])
        assert "Mae" in answer(stop)
        assert "still leaves room" not in answer("I'd still go walking without Mae.")
        seed_rows(db, "sam", [(8, "user", "I no longer walk with Mae.")])
        assert "Mae" not in answer(stop)


def test_weekday_is_not_enough_to_join_different_routines(tmp_path):
    from scripts.routine_identity_cases import GAME, L71

    db = ChatDatabase(tmp_path / "routines.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, target in L71:
            seed_rows(db, label, rows)
            answer = check_routine(question, "", db, label, label + ":now", None)
            assert "Sunday walks" not in answer.guidance
            assert "garden" not in answer.guidance and "old shifts" not in answer.guidance
            if target == GAME:
                assert "photos" in answer.reply and "guess" in answer.reply
            elif target == "misses voices":
                assert "voices" in answer.reply
            elif target == "guessing stopped":
                assert "stopped guessing" in answer.reply
            elif target == "calls have no reported change":
                assert "don't have a later account" in answer.reply
            elif target == "songs remain":
                assert "guess the songs" in answer.reply
            else:
                assert target in {"clarify", "no matching account"}
                assert answer.reply.startswith("Which")


def test_shortcut_preserves_the_activity_and_its_object_not_just_a_word(tmp_path):
    from scripts.shortcut_value_cases import CAFE, CLUB, L81

    db = ChatDatabase(tmp_path / "meaning.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, text, target in L81:
            seed_rows(db, label, rows)
            reply = check_shortcut(text, "", db, label, label + ":now", None).reply
            if target == "no link":
                assert "Dana" not in reply, label
                assert reply.endswith("?")
                continue
            assert (CAFE if label == "second setting" else CLUB)[2] in reply, label
            assert ("still leaves room" in reply) == (target == "preserved"), label
            assert ("lose that occasion" in reply) == (target == "loss"), label
            assert reply.endswith("?") == (target == "ask"), label


def test_later_report_can_settle_the_activity_beyond_a_change_of_format(tmp_path):
    db = ChatDatabase(tmp_path / "continuation.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for verb in ("continued", "stopped"):
            report = f"We {verb} sharing riddles on the cards."
            seed_rows(db, verb, [(2, "user", "Our Sunday calls were full of riddles."),
                                (4, "user", "Our Sunday calls stopped. Now we send cards."),
                                (5, "user", "We stopped sharing riddles at work."),
                                (6, "user", report)])
            result = check_routine("Did we lose our Sunday calls?", "", db,
                                   verb, verb + ":now", None)
            assert report in result.guidance and "at work" not in result.guidance
            assert "can't tell" in result.guidance
            assert report in result.reply
        seed_rows(db, "bare", [(2, "user", "Our Sunday calls were full of riddles."),
                               (4, "user", "Our Sunday calls stopped. Now we send cards.")])
        bare = check_routine("Did we lose our Sunday calls?", "", db, "bare", "bare:now", None)
        assert "can't tell" in bare.reply and "send cards" in bare.reply
