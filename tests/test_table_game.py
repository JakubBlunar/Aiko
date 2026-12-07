from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.relationship.table_game import Board, _play, apply_action, current
from scripts.table_game_replay import replay


def test_together_game_replay(tmp_path):
    replay(tmp_path / "table.db")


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
