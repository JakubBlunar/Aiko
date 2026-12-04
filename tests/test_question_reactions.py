from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.proactive.question_reactions import explicit_reaction
from app.core.session.session_text_utils import sanitize_user_text


QUESTION = "How did the lantern parade go?"
WELCOME = "I'm glad you asked about the lantern parade."


@pytest.mark.parametrize(("reply", "expected"), [
    (WELCOME, "welcomed"), (WELCOME + " We stayed for all three bands.", "welcomed"),
    ("I’d rather you hadn’t asked about the lantern parade.", "unwelcome"),
    ("I appreciated you asking about the lantern parade!", "welcomed"),
    ("I wasn't glad you asked about the lantern parade.", None),
    ("I'm glad you asked about the garden party.", None),
    ('My friend said "I appreciated you asking about the lantern parade."', None),
    (WELCOME + " Just kidding.", None), (WELCOME + " I wish you hadn't asked.", None),
    (WELCOME + " The timing was awful though.", None),
    ("Thanks! The lantern parade was great.", None),
    ("If I said I appreciated you asking about the lantern parade, would you believe me?", None),
])
def test_reaction_targets_the_question_in_the_speakers_own_words(reply, expected):
    assert explicit_reaction(QUESTION, sanitize_user_text(reply)) == expected


@pytest.fixture
def exchange(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        pool = CueStore(db, user_id="mira")
        session = "mira:lanterns"
        aid = db.add_message(session, "assistant", QUESTION)
        uid = db.add_message(session, "user", WELCOME)
        cid = pool.add("forward_curiosity", "parade", QUESTION)
        pool.mark_surfaced(cid)
        assert pool.mark_asked(cid, references=dict(asked_session_id=session, asked_message_id=aid,
                                                    ask_verified=True, asked_text=QUESTION))
        pool.record_feedback(cid, "unrelated_answer", assistant_message_id=aid, user_message_id=uid)
        yield db, pool, session, cid, aid, uid


def test_report_counts_one_reaction_and_rechecks_edits(exchange):
    db, pool, _, cid, aid, uid = exchange
    pool.record_feedback(cid, "unrelated_answer", assistant_message_id=aid, user_message_id=uid)
    report = pool.question_reactions(window_days=7)
    assert report == dict(retained_asks=1, linked_pairs=1, welcomed=1, unwelcome=0, unknown=0,
                          recent_explicit=[dict(cue_id=cid, cue="forward_curiosity",
                                                assistant_message_id=aid, user_message_id=uid,
                                                reaction="welcomed")])
    assert CueStore(db, user_id="other").question_reactions()["retained_asks"] == 0
    with db._get_conn() as conn:
        conn.execute("UPDATE messages SET content='Thanks!' WHERE id=?", (uid,))
    report = pool.question_reactions()
    assert report["linked_pairs"] == report["unknown"] == 1 and not report["recent_explicit"]


def test_window_counts_retained_asks_by_ask_time(exchange):
    db, pool, _, cid, _, _ = exchange
    with db._get_conn() as conn:
        conn.execute("UPDATE cue_pool SET last_asked_at='2000-01-01' WHERE id=?", (cid,))
    assert pool.question_reactions(window_days=7)["retained_asks"] == 0
    assert pool.question_reactions()["welcomed"] == 1


@pytest.mark.parametrize("change", ["different_question", "competing", "deleted", "intervening",
                                    "session", "wrong_role", "duplicate_owner", "missing_feedback"])
def test_untraceable_or_ambiguous_showings_stay_unknown(exchange, change):
    db, pool, session, cid, aid, uid = exchange
    with db._get_conn() as conn:
        if change == "different_question":
            conn.execute("UPDATE messages SET content='How did the evening go?' WHERE id=?", (aid,))
        elif change == "competing":
            conn.execute("UPDATE messages SET content=? WHERE id=?",
                         (QUESTION + " Was it fun?", aid))
        elif change == "deleted":
            conn.execute("DELETE FROM messages WHERE id=?", (uid,))
        elif change == "intervening":
            later = db.add_message(session, "user", WELCOME)
            pool.patch_payload(cid, {"feedback": [dict(assistant_message_id=aid,
                                                       user_message_id=later)]})
        elif change == "session":
            conn.execute("UPDATE messages SET session_id='other:lanterns' WHERE id=?", (uid,))
        elif change == "wrong_role":
            conn.execute("UPDATE messages SET role='assistant' WHERE id=?", (uid,))
        elif change == "duplicate_owner":
            second = pool.add("curiosity_seed", "following up", QUESTION)
            pool.mark_surfaced(second)
            pool.mark_asked(second, references={"asked_message_id": aid})
        else:
            pool.patch_payload(cid, {"feedback": []})
    report = pool.question_reactions(cue="forward_curiosity")
    assert report["linked_pairs"] == 0 and report["unknown"] == report["retained_asks"] == 1
    assert not report["recent_explicit"]
