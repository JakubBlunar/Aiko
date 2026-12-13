"""Cross-chat context for a concern Aiko actually voiced."""
from contextlib import closing
from datetime import timedelta

import pytest

from app.core.conversation.outlook_recall import earlier_outlook, outlook_question
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.relationship_cases import INDIRECT, OUTLOOK, FILM, WORRY


@pytest.fixture
def db(tmp_path):
    store = ChatDatabase(tmp_path / "outlook.db")
    with closing(store._get_conn()):
        yield store


def lookup(db, question=WORRY, key="r:next"):
    return earlier_outlook(db, "r", key, None, outlook_question(question), question)


@pytest.mark.parametrize("case,rows,question,_rubric", OUTLOOK)
def test_mixed_outlook(db, case, rows, question, _rubric):
    for day, role, content in rows:
        db.add_message(f"r:{day}", role, content)
    result = lookup(db, question)
    if case == "unrelated":
        assert not result
    elif case in {"different_cause", "no_basis"}:
        assert "no prior feeling" in result
        assert "projector" not in result
    else:
        assert "Earlier mixed feelings" in result
        assert ("partial result" in result) == (case == "partial")
        assert ("proposed step" in result) == (case == "future")
        assert "posters" not in result
        assert ("Return to what excited you" in result) == (case == "lineup")
        if case == "future":
            assert "tomorrow" not in result
        if case in {"full", "partial_full"}:
            assert "whole film" in result
        if case == "duet":
            assert "last verse" in result


@pytest.mark.parametrize("case,rows,question,_rubric", INDIRECT)
def test_result_needs_a_single_subject(db, case, rows, question, _rubric):
    for day, role, content in rows:
        db.add_message(f"r:{day}", role, content)
    result = lookup(db, question)
    assert ("It lasted" in result) == (case == "completed")
    assert ("It worked" in result) == (case == "light")
    assert ("partial result" in result) == (case == "brief")
    assert ("proposed step" in result) == (case == "proposed")
    if case in {"other", "two", "proposed"}:
        assert "We tested" not in result
        assert "no reported result" in result


def test_recheck_ownership_role_age_and_quotes(db):
    line = FILM[-1][-1]
    past = timephrase.now() - timedelta(days=16)
    with timephrase.scoped_now(lambda: past):
        db.add_message("r:last", "assistant", line)
    for key in ("x:last", "r:last:noremember"):
        db.add_message(key, "assistant", line)
    db.add_message("r:last", "user", line)
    db.add_message("r:last", "assistant", f'Jo said "{line}"')
    assert "Earlier mixed" not in lookup(db)
    mid = db.add_message("r:last", "assistant", line)
    assert "Earlier mixed" in lookup(db)
    assert not lookup(db, key="r:last")
    assert not lookup(db, key="r:next:noremember")
    db._get_conn().execute("DELETE FROM messages WHERE id=?", (mid,))
    assert "Earlier mixed" not in lookup(db)


@pytest.mark.parametrize("text", [
    "How do you feel about it now?", "Imagine you're nervous. How do you feel about diving?",
    "How do you feel about another projector?", 'Ali asked "Are you worried about diving?"',
    "The projector is on.", "What would you pick?",
])
def test_skip_without_specific_question(text):
    assert not outlook_question(text)


def test_another_object_does_not_resolve_old_concern(db):
    db.add_message("r:last", "assistant", FILM[-1][-1])
    db.add_message("r:last", "user", "We ran another projector for hours and it worked.")
    assert "another projector" not in lookup(db)
