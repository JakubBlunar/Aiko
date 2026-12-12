"""What the user likes about Aiko remains specific to their own feedback."""
from contextlib import closing
from datetime import timedelta
from unittest.mock import Mock

import pytest

from app.core.conversation.support_preferences import support_context
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.relationship_cases import APPRAISAL, PROJECT, SPARK


@pytest.fixture
def db(tmp_path):
    store = ChatDatabase(tmp_path / "style.db")
    with closing(store._get_conn()):
        yield store


@pytest.mark.parametrize("case,rows,question,_rubric", APPRAISAL)
def test_style_reading(db, case, rows, question, _rubric):
    expected = {"spark": "spark", "different": "spark", "process": "process",
                "opinion": "opinion", "changed": "restraint"}.get(case)
    ids = [db.add_message(f"r:{day}", role, line) for day, role, line in rows]
    ctx = support_context(db, "r:new", question)
    if expected:
        assert ctx.reason == "received_style_" + expected
        assert ctx.source_message_ids == tuple(ids[2:3] if case == "changed" else ids[::2])
        assert not ctx.reply
    else:
        assert ctx is None


def test_recheck_ownership_edits_and_momentary_need(db):
    line = SPARK[0][2]
    for key in ("x:old", "r:old:noremember"):
        db.add_message(key, "user", line)
    db.add_message("r:old", "assistant", line)
    past = timephrase.now() - timedelta(days=31)
    with timephrase.scoped_now(lambda: past):
        db.add_message("r:old", "user", line)
    assert not support_context(db, "r:new", PROJECT)
    mid = db.add_message("r:old", "user", line)
    assert not support_context(db, "r:new:noremember", PROJECT)
    assert not support_context(db, "r:new", PROJECT + " Keep it short.")
    assert support_context(db, "r:new", PROJECT).source_message_ids == (mid,)
    db._get_conn().execute("UPDATE messages SET content='Thanks.' WHERE id=?", (mid,))
    assert not support_context(db, "r:new", PROJECT)


def test_scoped_opinion_revision_and_unrelated_turn(db):
    db.add_message("r:one", "user", "I love it when you disagree with me about movies.")
    db.add_message("r:two", "user", "I take that back.")
    assert support_context(db, "r:new", "What do you think about films?")
    assert not support_context(db, "r:new", "What do you think about games?")
    db.add_message("r:two", "user", "I don't like it when you disagree with me about films.")
    assert not support_context(db, "r:new", "What do you think about movies?")


def test_feedback_survives_an_unrelated_change_of_mind(db):
    first = db.add_message("r:last", "user", "I love when you light up about things you make.")
    db.add_message("r:last", "assistant", "Thanks. Would you like some tea?")
    db.add_message("r:last", "user", "I take that back.")
    assert support_context(db, "r:new", PROJECT).source_message_ids == (first,)


def test_other_topics_skip_history():
    store = Mock()
    assert not support_context(store, "r:new", "How is my bicycle doing?")
    store.messages_in_range.assert_not_called()
