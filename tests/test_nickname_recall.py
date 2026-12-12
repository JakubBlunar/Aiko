"""A nickname is a directed, scoped invitation. Only the recipient can grant it."""
from contextlib import closing
from datetime import timedelta
from unittest.mock import Mock

import pytest

from app.core.conversation.nickname_recall import nickname_answer, nickname_style
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.nickname_recall_replay import CASES, QUESTION


@pytest.fixture
def db(tmp_path):
    store = ChatDatabase(tmp_path / "names.db")
    with closing(store._get_conn()):
        yield store


@pytest.mark.parametrize("role,words,answer,expected", [
    ("user", "You can call me Finch.", "", "Finch"),
    ("assistant", "May I call you Lark?", "Yes, please.", "Lark"),
    ("assistant", "Can I call you Lark?", "Only on stage.", ""),
    ("user", "Can I call you Lark?", "Yes.", ""),
    ("assistant", "Can I call you Lark?", "No.", ""),
    ("user", "Please call me later.", "", ""),
    ("user", "Call me Tomorrow.", "", ""),
    ("user", "Call me Pip just this once.", "", ""),
    ("user", "They said you can call me Pip.", "", ""),
    ("user", "Call me Wren instead of Pip.", "", "Wren"),
])
def test_optional_address(db, role, words, answer, expected):
    db.add_message("robin:old", role, words)
    if answer:
        db.add_message("robin:old", "assistant" if role == "user" else "user", answer)
    cue = nickname_style(db, "robin", "robin:chat", None)
    assert bool(cue) == bool(expected)
    assert expected in cue


@pytest.mark.parametrize("withdrawal", [
    "Please stop calling me Finch.", "No more nicknames.", "I'd rather just be Robin.",
    "Please don't use that nickname.", "I don't like Finch anymore.",
])
def test_address_uses_latest_permission(db, withdrawal):
    db.add_message("robin:old", "user", "You can call me Finch.")
    db.add_message("robin:later", "user", withdrawal)
    assert not nickname_style(db, "robin", "robin:chat", None)


def test_address_respects_age_privacy_and_recent_use(db):
    for key in ("other:old", "robin:old:noremember"):
        db.add_message(key, "user", "Call me Wren.")
    mid = db.add_message("robin:old", "user", "Call me Pip.")
    db._get_conn().execute("UPDATE messages SET created_at=? WHERE id=?",
                           ((timephrase.utcnow() - timedelta(days=15)).isoformat(), mid))
    assert not nickname_style(db, "robin", "robin:chat", None)
    db.add_message("robin:new", "user", "Call me Finch.")
    assert not nickname_style(db, "robin", "robin:chat:noremember", None)
    db.add_message("robin:new", "assistant", "Hi, Finch!")
    assert "Skip nicknames" in nickname_style(db, "robin", "robin:chat", None)


def test_contextual_pause_honors_the_actor_and_reopens(tmp_path):
    path = tmp_path / "rehearsal.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        db.add_message("r:last", "user", "Call me Pip.")
        db.add_message("r:last", "user", "Just use my name while we're rehearsing.")
        db.add_message("r:last", "user", "I'm done rehearsing.")
        db.add_message("r:last", "assistant", "We're done rehearsing.")
        db.add_message("r:later", "user", "We're done packing.")
        assert "Skip" in nickname_style(db, "r", "r:later", None)
        db.add_message("r:later", "user", "We're done rehearsing.")
    reopened = ChatDatabase(path)
    with closing(reopened._get_conn()):
        before = reopened._get_conn().total_changes
        assert "Pip" in nickname_style(reopened, "r", "r:later", None)
        assert reopened._get_conn().total_changes == before


def test_a_pause_never_grants_or_renews_a_name(db):
    from scripts.relationship_cases import PAUSES

    for case, rows, _, _ in PAUSES:
        for day, role, text in rows:
            past = timephrase.now() - timedelta(days=22 - day)
            with timephrase.scoped_now(lambda past=past: past):
                db.add_message(case + ":old", role, text)
        hint = nickname_style(db, case, case + ":new", None)
        assert ("Finch" in hint) == (case in {"after", "offline"}), case


def ask(db, question=QUESTION, *, key="robin:new"):
    return nickname_answer(question, db, "robin", key, None).reply


@pytest.mark.parametrize("case,required", [
    ("aiko", ["yes to you calling me Lark"]),
    ("robin", ["I could call you Lark"]),
    ("withdrawn", ["stop calling you Lark"]),
    ("stage_only", ["for you", "on stage only"]),
    ("joke", ["can't find"]),
    ("changed", ["Finch instead of Lark"]),
    ("one_show", ["for you", "for that performance only"]),
    ("only_once", ["for me", "just that once"]),
    ("on_stage", ["for me", "only on stage"]),
    ("declined", ["I turned down Moss"]),
    ("reversed", ["calling me Reed", "call you Reed"]),
    ("unanswered", ["for me", "can't find a clear yes"]),
    ("retired", ["stop calling you Kit"]),
    ("pivot", []),
])
def test_named_recall(db, case, required):
    history, question = CASES[case]
    for index, pair in enumerate(history):
        for role, line in zip(("user", "assistant"), pair, strict=True):
            db.add_message(f"robin:old{index}", role, line)
    reply = ask(db, question)
    assert bool(reply) == bool(required)
    for words in required:
        assert words in reply
    if case not in {"reversed", "aiko"}:
        assert "calling me " not in reply


@pytest.mark.parametrize("text", [
    "Who was dinner for?", "Who was it for?", "Was that your nickname or mine?",
    "Can you call me Lark?", "Who was the nickname Lark for? Anyway, what's for dinner?",
    "My sister asked, 'Who was Lark a nickname for?'", "Good morning, Lark!",
    "The first green shoot poked out of my balcony planter!",
])
def test_no_lookup_for_conversation_or_a_new_invitation(text):
    db = Mock()
    assert not ask(db, text)
    db.messages_in_range.assert_not_called()


def test_sources_are_owned_current_and_bounded(db):
    now = timephrase.now()
    with timephrase.scoped_now(lambda: now - timedelta(days=190)):
        db.add_message("robin:old", "assistant", "Please call me Lark.")
    db.add_message("robin:private:noremember", "user", "Please call me Lark.")
    db.add_message("other:one", "user", "Please call me Lark.")
    db.add_message("robin:old", "user", 'The line was "Please call me Lark."')
    db.add_message("robin:old", "assistant", "If we ever perform, you can call me Lark.")
    assert "can't find" in ask(db)
    mid = db.add_message("robin:old", "user", "Please call me Lark.")
    assert "call you Lark" in ask(db)
    assert not ask(db, key="robin:hidden:noremember")
    assert not ask(db, key="other:fresh")
    db.update_message_content(mid, "Please call me Wren.")
    assert "can't find" in ask(db)
    assert "call you Wren" in ask(db, "Who was the nickname Wren for?")
    db.delete_message_rows("robin:old", [mid])
    assert "can't find" in ask(db, "Who was the nickname Wren for?")


@pytest.mark.parametrize("gap", ["other-session", "interrupted", "too-late", "filtered"])
def test_yes_cannot_be_borrowed_from_a_different_exchange(db, gap):
    db.add_message("robin:old", "assistant", "May I call you Lark?")
    if gap == "filtered":
        db.add_message("robin:old", "assistant", "long " * 120)
    if gap == "interrupted":
        db.add_message("robin:old", "assistant", "Would you like tea?")
    key = "robin:elsewhere" if gap == "other-session" else "robin:old"
    if gap == "too-late":
        now = timephrase.now()
        with timephrase.scoped_now(lambda: now + timedelta(hours=1)):
            db.add_message(key, "user", "Yes!")
            assert "can't find a clear yes" in ask(db)
    else:
        db.add_message(key, "user", "Yes!")
        assert "can't find a clear yes" in ask(db)
