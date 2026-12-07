from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.conversation.walkthrough import PASTE, current_card, question, tap, turn
from app.core.infra.chat_database import ChatDatabase
from app.core.session.session_text_utils import sanitize_user_text
from app.web.rest import walkthrough_routes


LIST = "1. Cut a 2.5 cm strip.\n2) Mark 1/2 cm from its edge.\n3. Fold the strip."
OPEN = "Walk me through these instructions.\n" + LIST


@pytest.fixture
def db(tmp_path):
    database = ChatDatabase(tmp_path / "chat.db")
    with closing(database._get_conn()):
        yield database


def send(db, text, key="paper"):
    source = sanitize_user_text(text)
    mid = db.add_message(key, "user", source)
    reply, duplicate = turn(db, key, mid, source)
    assert not duplicate
    if reply:
        db.add_message(key, "assistant", reply)
    return mid, reply


def test_pasted_list_requires_an_invitation_and_keeps_source_measurements(db):
    assert sanitize_user_text(LIST) == LIST
    assert send(db, "Walk me through your thinking.\nI liked that idea.")[1] == ""
    assert send(db, LIST)[1] == ""
    assert send(db, "Walk me through this list.")[1] == PASTE
    opening, reply = send(db, LIST)
    assert reply == "Step 1 of 3. Cut a 2.5 cm strip."
    assert current_card(db, "paper")["opening_id"] == opening
    assert current_card(db, "another") is None
    assert send(db, "I may take the next train.")[1] == ""
    assert send(db, "Can we go back to that story?")[1] == ""
    assert current_card(db, "paper")["version"] == 1
    assert question(db, "paper", "What did you think of the concert?").guidance == ""
    assert send(db, OPEN.replace("2)", "4)"))[1] == PASTE
    assert current_card(db, "paper")["opening_id"] == opening


def test_navigation_recovery_replacement_and_deleted_source(db):
    opening, _ = send(db, OPEN)
    mid, reply = send(db, "Next!")
    assert reply == "Step 2 of 3. Mark 1/2 cm from its edge."
    assert turn(db, "paper", mid, "Next!") == (reply, True)
    assert question(db, "paper", "How much should I cut for step 1?").reply.endswith(
        '"Cut a 2.5 cm strip."')
    assert current_card(db, "paper")["step"] == 2
    assert send(db, "Again.")[1] == reply
    assert "Step 1" in send(db, "Back.")[1]
    new, _ = send(db, OPEN)
    place, spoken = tap(db, "paper", opening, 1, "next")
    assert not spoken and place["opening_id"] == new and place["step"] == 1
    db.execute_commit("DELETE FROM messages WHERE id=?", (new,))
    assert current_card(db, "paper") is None
    assert send(db, "Next.")[1] == ""


def test_same_version_cannot_advance_twice_and_finish_stays_closed(db):
    opening, _ = send(db, OPEN)

    def advance():
        with closing(db._get_conn()):
            return tap(db, "paper", opening, 1, "next")[1]

    with ThreadPoolExecutor(2) as pool:
        requests = [pool.submit(advance) for _ in range(2)]
        replies = sorted(f.result() for f in requests)
        assert replies == ["", "Step 2 of 3. Mark 1/2 cm from its edge."]
    assert "Step 3" in send(db, "Next.")[1]
    assert send(db, "Next.")[1] == "That's the end of the walkthrough."
    assert current_card(db, "paper") is None
    assert tap(db, "paper", opening, 3, "next") == (None, "")


def test_card_reads_only_the_active_chat_and_refresh_is_silent(db):
    opening, _ = send(db, OPEN)
    spoken = []
    app = FastAPI()
    session = SimpleNamespace(session_key="paper", _chat_db=db, speak_text=spoken.append)
    walkthrough_routes.register(app, session, SimpleNamespace(broadcast=lambda _: None))
    with TestClient(app) as client:
        url = "/api/sessions/paper/walkthrough"
        assert client.get(url).json()["step"] == 1 and not spoken
        event = {"action": "next", "opening_id": opening, "version": 1}
        assert client.post("/api/sessions/elsewhere/walkthrough", json=event).status_code == 409
        assert client.post(url, json=event).json()["step"] == 2
        assert client.post(url, json=event).json()["step"] == 2
        assert spoken == ["Step 2 of 3. Mark 1/2 cm from its edge."]
