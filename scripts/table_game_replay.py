"""Play at Together's real game endpoint against a disposable board with model HTTP disabled."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.infra.chat_database import ChatDatabase
from app.web.rest.table_game_routes import register


URL = "/api/together/tic-tac-toe"


@contextmanager
def open_table(path, events):
    with ExitStack() as connections:
        class ReplayDatabase(ChatDatabase):
            def _get_conn(self):
                first_use = getattr(self._local, "conn", None) is None
                conn = super()._get_conn()
                if first_use:
                    connections.callback(conn.close)
                return conn

        db = ReplayDatabase(path)
        app = FastAPI()
        register(app, SimpleNamespace(_chat_db=db), SimpleNamespace(broadcast=events.append))
        with TestClient(app) as client:
            yield client


def act(client, board, action, square=None):
    response = client.post(URL, json={"version": board["version"], "action": action,
                                      "square": square})
    response.raise_for_status()
    return response.json()


def replay(path):
    events = []
    with open_table(path, events) as client:
        idle = client.get(URL).json()
        assert idle["status"] == "idle" and not events
        start = act(client, idle, "new")
        first = act(client, start, "move", 0)
        assert first["cells"] == "X...O...." and first["last_aiko"] == 4
        assert act(client, start, "move", 0) == first and len(events) == 2
        occupied = client.post(URL, json={"version": first["version"], "action": "move",
                                          "square": 4})
        assert occupied.status_code == 422 and client.get(URL).json() == first
        paused = act(client, first, "pause")
        assert client.post(URL, json={"version": paused["version"], "action": "move",
                                      "square": 1}).status_code == 422
    with open_table(path, events) as client:
        assert client.get(URL).json() == paused and len(events) == 3
        board = act(client, paused, "resume")
        for square in (1, 6, 5, 7):
            board = act(client, board, "move", square)
        assert board["status"] == "draw" and board["cells"] == "XXOOOXXXO"
        fresh = act(client, board, "new")
        n = len(events)
        assert act(client, first, "move", 1) == fresh and len(events) == n
        board = fresh
        for square in (0, 1, 3):
            board = act(client, board, "move", square)
        assert board["status"] == "aiko_won" and board["last_aiko"] == 6
        board = act(client, board, "new")
        for square in (0, 7, 6, 3):
            board = act(client, board, "move", square)
        assert board["status"] == "user_won" and board["cells"].count("O") == 3
        board = act(client, board, "new")
        resigned = act(client, board, "resign")
        assert resigned["status"] == "resigned" and resigned["cells"] == "........."
        assert [e["board"]["version"] for e in events] == list(range(1, resigned["version"] + 1))
    print("Three complete matches: draw, Aiko win, player win. Resignation recorded.")
    print("Retry, occupied square, paused move, reopen and stale pre-reset move passed.")


if __name__ == "__main__":
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (TemporaryDirectory(prefix="table-game-", dir=scratch) as root,
          patch("requests.sessions.Session.send", side_effect=AssertionError) as http):
        replay(Path(root) / "game.db")
        http.assert_not_called()
    print("Outbound model requests: 0.")
