"""The shared tic-tac-toe board. Each accepted move commits both marks together."""
from dataclasses import asdict, dataclass, replace
import json

from app.core.infra.chat_database import ChatDatabase


_KEY = "together.tic_tac_toe"
_LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8),
          (0, 4, 8), (2, 4, 6))
_PREFERENCE = (4, 0, 2, 6, 8, 1, 3, 5, 7)


@dataclass(frozen=True)
class Board:
    version: int = 0
    cells: str = "........."
    status: str = "idle"
    last_aiko: int | None = None


def current(db: ChatDatabase) -> Board:
    saved = db.kv_get(_KEY)
    return Board(**json.loads(saved)) if saved else Board()


def _won(cells, mark):
    return any(cells[a] == cells[b] == cells[c] == mark for a, b, c in _LINES)


def _mark(cells, index, mark):
    return cells[:index] + mark + cells[index + 1:]


def _aiko_move(cells):
    empty = [i for i in _PREFERENCE if cells[i] == "."]
    for mark in ("O", "X"):
        for i in empty:
            if _won(_mark(cells, i, mark), mark):
                return i
    return empty[0]


def _play(board, square):
    if board.status != "playing" or square not in range(9) or board.cells[square] != ".":
        raise ValueError("Choose an empty square in an active game.")
    cells = _mark(board.cells, square, "X")
    if _won(cells, "X"):
        return replace(board, cells=cells, status="user_won")
    if "." not in cells:
        return replace(board, cells=cells, status="draw")
    index = _aiko_move(cells)
    cells = _mark(cells, index, "O")
    return replace(board, cells=cells, last_aiko=index,
                   status="aiko_won" if _won(cells, "O") else "playing")


def apply_action(db: ChatDatabase, version: int, action: str, square: int | None = None):
    """A stale click receives the current board without replaying either player's move."""
    conn = db._get_conn()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        board = current(db)
        if board.version != version:
            return board, False
        if action == "new":
            next_board = Board(status="playing")
        elif action == "move":
            next_board = _play(board, square)
        elif action == "pause" and board.status == "playing":
            next_board = replace(board, status="paused")
        elif action == "resume" and board.status == "paused":
            next_board = replace(board, status="playing")
        elif action == "resign" and board.status in {"playing", "paused"}:
            next_board = replace(board, status="resigned")
        else:
            raise ValueError("That action is unavailable on this board.")
        next_board = replace(next_board, version=board.version + 1)
        db.kv_set(_KEY, json.dumps(asdict(next_board)), connection=conn)
        return next_board, True
