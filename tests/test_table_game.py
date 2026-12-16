from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.conversation.shared_game import shared_game
from app.core.relationship.table_game import Board, _play, apply_action, current
from scripts.table_game_replay import replay


def test_together_game_replay(tmp_path):
    replay(tmp_path / "table.db")


@pytest.mark.parametrize(("user", "prior"), [
    ("Not right now.", "Want to play tic-tac-toe?"),
    ("My film got into the festival!", "Want to play tic-tac-toe?"),
    ("Sure, but later.", "Want to play tic-tac-toe?"),
    ("Yes.", "Want to play tic-tac-toe? Did the parcel arrive?"),
    ("Sure.", "Do you remember tic-tac-toe?"),
    ("Yes.", 'Eli asked "Want to play tic-tac-toe?"'),
    ("Yes.", "Want to hear why I love tic-tac-toe?"),
    ("I don't want to play tic-tac-toe.", ""),
    ("The sink is leaking. What shall we do?", ""),
    ("No games for a bit. What shall we do together?", ""),
    ("What could we do together about the leaking sink?", ""),
    ("Can we play tic-tac-toe? Actually, let's talk instead.", ""),
])
def test_unrelated_or_unaccepted_turn_skips_even_board_read(user, prior):
    assert not shared_game(user, prior, None).guidance


def test_ambiguous_uptake_leaves_board_alone():
    choice = shared_game("Sure.", "Want to play tic-tac-toe or cards?", None)
    assert choice.reply.endswith("?") and "Settings" not in choice.reply


def test_choice_is_optional_and_acceptance_uses_current_version(tmp_path):
    db = ChatDatabase(tmp_path / "table.db")
    with closing(db._get_conn()):
        choice = shared_game("What shall we do together?", "", db)
        assert choice.guidance and not choice.reply
        assert "Play with Aiko" not in choice.guidance and "square" not in choice.guidance
        assert "Which" in shared_game("Sure!", "Want to play tic-tac-toe or draw?", db).reply
        assert not shared_game("Maybe later.", "Want to play tic-tac-toe?", db).guidance
        assert current(db).version == 0
        board, _ = apply_action(db, 0, "new")
        played, _ = apply_action(db, board.version, "move", 0)
        paused, _ = apply_action(db, played.version, "pause")
        for invite in ("We could play noughts and crosses. Are you in?",
                       "Since we have time, how about we play our shared tic-tac-toe game? "
                       "I'll follow as O. Ready to give it a go?"):
            assert "Resume" in shared_game("Sounds fun!", invite, db).reply
        assert current(db) == paused
        ended, _ = apply_action(db, paused.version, "resign")
        assert "Play again" in shared_game("Where can I play tic-tac-toe?", "", db).reply
        assert current(db) == ended


def test_concurrent_clicks_place_one_pair_of_marks(tmp_path):
    db = ChatDatabase(tmp_path / "table.db")
    with closing(db._get_conn()):
        board, _ = apply_action(db, 0, "new")

        def place(square):
            with closing(db._get_conn()):
                return apply_action(db, board.version, "move", square)

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(place, (0, 8)))
        assert sum(changed for _, changed in results) == 1
        assert results[0][0] == results[1][0] == current(db)
        assert current(db).cells.count("X") == current(db).cells.count("O") == 1
        for invalid in (-1, 9, None):
            with pytest.raises(ValueError):
                apply_action(db, current(db).version, "move", invalid)
        assert current(db).version == board.version + 1


def test_every_legal_sequence_preserves_marks_and_stops_at_first_win():
    lines = ("012", "345", "678", "036", "147", "258", "048", "246")

    def winner(cells, mark):
        return any(all(cells[int(i)] == mark for i in line) for line in lines)

    def check(board):
        for i, old in enumerate(board.cells):
            if old != ".":
                continue
            new = _play(board, i)
            assert new.cells[i] == "X"
            assert all(old == "." or new.cells[j] == old for j, old in enumerate(board.cells))
            assert new.cells.count("X") == board.cells.count("X") + 1
            user_ended = winner(new.cells, "X") or board.cells.count(".") == 1
            assert new.cells.count("O") == board.cells.count("O") + (not user_ended)
            if winner(new.cells, "X"):
                assert new.status == "user_won"
            elif winner(new.cells, "O"):
                assert new.status == "aiko_won"
            elif "." not in new.cells:
                assert new.status == "draw"
            else:
                assert new.status == "playing"
                check(new)

    check(Board(status="playing"))


def test_spare_time_leaves_the_choice_open_and_skips_game_setup():
    from app.core.conversation.shared_game import FREE_TIME, shared_game

    for line in ("We're both free for a little while.", "We have some time now."):
        opening = shared_game(line, "", None)
        assert opening.guidance == FREE_TIME and not opening.reply
    for line in ("We have some time before the appointment. No games.", "We're off!",
                 "We are both free agents.", "She said 'we have time'."):
        assert not shared_game(line, "", None).guidance
