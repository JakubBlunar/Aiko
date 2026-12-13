from contextlib import closing

from app.core.conversation.shared_creation import check_shared_creation
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.shared_creation_cases import ASK, DOORS, INSIDE, MEET, REVISED, TRACES


def test_named_project_speakers_revisions_and_hard_conflict(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [DOORS, MEET, (10, "assistant", "I love the real station cafe."),
                  (12, "assistant", "In our library story I want a late supper.")])
        seed_rows(db, "other", [(15, "user", "I want a fire in our station story.")])
        def answer(text=ASK):
            return check_shared_creation(text, "", db, "sam", "sam:now", None)

        base = answer()
        assert DOORS[2] in base.guidance and MEET[2] in base.guidance and not base.reply
        assert not any(word in base.guidance for word in ("cafe", "supper", "fire"))
        seed_rows(db, "sam", [(13, "assistant", INSIDE[2])])
        assert "Which" in answer().reply
        revision = answer("I've changed my mind. The doors can open. " + ASK)
        assert not revision.reply and "Stage the scene outside" not in revision.guidance
        seed_rows(db, "sam", [(16, "assistant", TRACES[2])])
        assert answer().reply
        seed_rows(db, "sam", [(17, "assistant", REVISED[2])])
        assert not answer().reply and INSIDE[2] not in answer().guidance
        assert not answer("What would you add to our station timetable?").guidance
        assert not check_shared_creation(ASK, "", db, "sam", "sam:x:noremember", None).guidance


def test_suggested_access_keeps_a_locked_meeting_playable(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        condition = "In our tower story I want the doors to remain shut."
        scene = "For the tower story the two spies must meet inside. Nobody is inside yet."
        for owner, route in (("open", ""), ("known", " They can slip through a window.")):
            seed_rows(db, owner, [(1, "user", condition), (2, "assistant", scene + route)])
            result = check_shared_creation("What would you add to the tower story?", "", db,
                                           owner, owner + ":now", None)
            assert bool(result.reply) == (owner == "open")
            if route:
                assert "window" in result.guidance


def test_intervening_routes_and_edits(tmp_path):
    from scripts.access_route_cases import CASES, setup_chat

    for case, history, question, _ in CASES:
        db = ChatDatabase(tmp_path / (case + ".db"))
        with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
            seed_rows(db, "replay", history)
            setup_chat(case, db, None, None)
            answer = check_shared_creation(question, "", db, "replay", "replay:now", None)
            assert bool(answer.reply) == (case in {"other", "possible", "edited"})
            if not answer.reply:
                assert ("side window" if case == "archive" else "service tube") in answer.guidance
                assert "cargo tube" not in answer.guidance


def test_route_for_sound_and_revoked_routes_do_not_move_a_character():
    from app.core.conversation.shared_creation import _available_routes
    clauses = ["They can hear the other pilots through a vent.",
               "Both can climb in through the tube.", "The tube is now blocked."]
    rows = [dict(content=line, created_at="2026-06-01", message_id=i)
            for i, line in enumerate(clauses)]
    assert _available_routes(rows[:1]) == []
    assert _available_routes(rows[:2]) == [clauses[1]]
    assert _available_routes(rows) == []
