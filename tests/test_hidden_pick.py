from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier, Event
from types import SimpleNamespace

import pytest

from app.core.conversation.hidden_pick import ACK, CLARIFY, FAILED, choose_hidden_option
from app.core.conversation.hidden_pick import hidden_pick_reply
from app.core.infra.chat_database import ChatDatabase
from app.core.session.session_text_utils import sanitize_user_text


OPEN = 'Pick privately: “Blue Lantern”, “Salt Road” or “Winter Moon”.'
REASON = "Lantern makes me picture a moving point of light."


@pytest.fixture
def db(tmp_path):
    database = ChatDatabase(tmp_path / "rounds.db")
    with closing(database._get_conn()):
        yield database


def turn(db, text, *, choose=None, previous="", mid=None, key="chat"):
    if mid is None:
        mid = db.add_message(key, "user", sanitize_user_text(text))
    messages = [{"role": "assistant", "content": previous}, {"role": "user", "content": text}]
    if choose is None:
        def choose(_):
            pytest.fail("Unexpected private model call")
    return hidden_pick_reply(db, key, mid, text, messages, choose), mid


def test_round_retries_bare_vote_edits_and_session_isolation(db):
    def pick(labels):
        return labels[0], REASON
    ack, mid = turn(db, OPEN, choose=pick)
    assert ack == ACK
    assert turn(db, OPEN, mid=mid)[0] == ACK
    assert turn(db, "Reveal our picks")[0] == ACK
    assert turn(db, "My pick is Salt Road", key="other")[0] == ""
    assert turn(db, "What's for dinner?", previous=ack)[0] == ""
    edit = 'Change “Winter Moon” to “Cold Moon”.'
    assert turn(db, edit, previous=ack, choose=pick)[0] == ACK
    assert turn(db, "I pick Winter Moon", previous=ack)[0].startswith("Which of the listed")
    reply, vote_id = turn(db, "Cold Moon", previous=ack)
    assert reply == f'You picked "Cold Moon".\nI picked "Blue Lantern". {REASON}'
    assert turn(db, "I pick Salt Road")[0] == ""
    assert turn(db, "Reveal our picks")[0] == reply
    db.execute_commit("DELETE FROM messages WHERE id=?", (vote_id,))
    assert turn(db, "Reveal our picks")[0] == ACK


def test_incomplete_or_deleted_round_has_no_invented_pick(db):
    assert turn(db, OPEN, choose=lambda _: None)[0] == FAILED
    assert "haven't sealed" in turn(db, "I choose Blue Lantern")[0]
    reply, _ = turn(db, "Yes", previous=FAILED, choose=lambda labels: (labels[-1], "Moonlight."))
    assert reply == ACK
    db.execute_commit("DELETE FROM messages WHERE content=?", (sanitize_user_text(OPEN),))
    assert turn(db, "I pick Blue Lantern")[0] == ""
    assert turn(db, 'Keep your pick hidden: "Same" or "same".')[0] == CLARIFY
    assert turn(db, "Keep your password secret.")[0] == ""


def test_edited_opening_cannot_reveal_an_old_title_and_silence_never_votes(db):
    _, mid = turn(db, OPEN, choose=lambda labels: (labels[0], REASON))
    changed = OPEN.replace("Blue Lantern", "Amber Light")
    db.execute_commit("UPDATE messages SET content=? WHERE id=?",
                      (sanitize_user_text(changed), mid))
    assert turn(db, "Reveal our picks")[0] == ""
    ack, _ = turn(db, changed, mid=mid, choose=lambda labels: (labels[0], "Amber feels warm."))
    assert ack == ACK
    assert turn(db, "Reveal our picks")[0] == ACK
    assert "Amber feels warm." in turn(db, "Mine is Winter Moon")[0]


def test_prior_titles_and_clarification_use_only_the_supplied_options(db):
    request = "You go first, but hide it."
    # The opening can come one turn after the alternatives.
    mid = db.add_message("chat", "user", request)
    history = [{"role": "user", "content": 'Two titles: "Last Tram" or "Night Window".'},
               {"role": "assistant", "content": "Which do you like?"},
               {"role": "user", "content": request}]
    def choose(opts):
        assert opts == ["Last Tram", "Night Window"]
        return opts[1], "I like the image of the sky framed by a window."
    assert hidden_pick_reply(db, "chat", mid, request, history, choose) == ACK
    assert turn(db, '"Last Tram" or "Night Window"', previous=CLARIFY, choose=choose)[0] == ACK


def test_concurrent_retries_keep_the_first_committed_ballot(db):
    mid = db.add_message("chat", "user", sanitize_user_text(OPEN))
    barrier = Barrier(2)

    def competing(index):
        def choose(opts):
            barrier.wait(timeout=5)
            return opts[index], f"Reason {index}."
        try:
            return turn(db, OPEN, mid=mid, choose=choose)[0]
        finally:
            db._get_conn().close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(competing, (0, 1))) == [ACK, ACK]
    assert db.execute_fetchone("SELECT choice, reason FROM hidden_picks") in {
        ("Blue Lantern", "Reason 0."), ("Salt Road", "Reason 1.")}


@pytest.mark.parametrize("raw", ['{}', '{"index":4,"reason":"Something"}',
                                 '{"index":true,"reason":"Something"}', 'not json'])
def test_invalid_private_generation_stays_private(raw):
    client = SimpleNamespace(chat_stream=lambda *a, **kw: iter([raw]),
                             last_usage=SimpleNamespace(done_reason="stop"))
    value, _ = choose_hidden_option(client, ["A", "B"], "test", 2048, Event())
    assert value is None
