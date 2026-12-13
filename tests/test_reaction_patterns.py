from contextlib import closing
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.relationship.reaction_patterns import reaction_fit, style_of
from scripts.response_style_cases import CASES, CHOICE, MEANING, PLAY, seed_reactions


@pytest.fixture
def db(tmp_path):
    store = ChatDatabase(tmp_path / "clicks.db")
    with closing(store._get_conn()):
        yield store


@pytest.mark.parametrize("case,rows,question,_rubric", CASES + MEANING)
def test_style_replay(db, case, rows, question, _rubric):
    for day, role, content in rows:
        db.add_message(f"replay:day-{day}", role, content)
    host = seed_reactions(case, db)
    answer = host._reaction_answer(host.session_key, question, [])
    expected = {"wordplay": "wordplay", "tease": "gentle tease", "warm": "a hug",
                "baker": "wordplay", "absurd": "unexpected twist",
                "rival": "gentle tease", "enjoyed": "gentle tease",
                "restored": "gentle tease", "pun-liked": "wordplay"}.get(case)
    if expected:
        assert expected in answer.guidance
        assert not answer.reply
        assert not host._reaction_answer(host.session_key, "Can we stop now?", [])
        host._settings.agent.intimacy_ceiling = 0.1
        assert not host._reaction_answer(host.session_key, question, [])
        host._settings.agent.intimacy_ceiling = 0.7
        host._settings.agent.user_reactions_enabled = False
        assert not host._reaction_answer(host.session_key, question, [])
    elif case == "limit":
        assert "Skip wordplay" in answer.guidance
    else:
        assert not answer


def test_edits_mixed_clicks_and_scopes(db):
    def lookup(key="r:next"):
        return reaction_fit(db, key, PLAY, SimpleNamespace())

    for key in ("x:chat", "r:chat:noremember", "r:chat", "r:old"):
        mid = db.add_message(key, "assistant", "Tea time. Pun intended.")
        db.update_message_reactions(mid, '{"laugh":2}')
    assert lookup()
    assert not lookup("r:chat:noremember")
    db.update_message_reactions(mid, '{"laugh":2,"eyeroll":1}')
    assert not lookup()
    db.update_message_reactions(mid, '{"laugh":1}')
    db.update_message_content(mid, "Revised. Pun intended.")
    assert not lookup()


def test_choice_cannot_bypass_standing_boundary(db):
    for _ in range(2):
        mid = db.add_message("r:last", "assistant", "")
        db.update_message_gestures(mid, '[{"kind":"hug"}]')
        db.update_message_reactions(mid, '{"heart":1}')
    assert reaction_fit(db, "r:new", CHOICE, SimpleNamespace())
    db.add_message("r:last", "user", "Don't hug me unless I ask.")
    assert not reaction_fit(db, "r:new", CHOICE, SimpleNamespace())


def test_ambiguous_gestures_and_feedback_are_not_style():
    row = SimpleNamespace(gestures='[{"kind":"hug"},{"kind":"wave"}]', content="")
    assert not style_of(row, "heart")
    row.gestures = '[{"kind":"hug"}]'
    assert not style_of(row, "laugh")
    row.content = "Pun intended."
    assert not style_of(row, "laugh")
    row.gestures = None
    assert not style_of(row, "eyeroll")


def test_stop_and_reconsider(db):
    for line in ("Hello, pun intended.", "Tea time, pun intended."):
        mid = db.add_message("r:last", "assistant", line)
        db.update_message_reactions(mid, '{"laugh":1}')
    db.add_message("r:last", "user", "No more puns.")
    assert "Skip wordplay" in reaction_fit(db, "r:new", PLAY, SimpleNamespace()).guidance
    db.add_message("r:last", "user", "Actually, puns are fine again.")
    assert "optional idea" in reaction_fit(db, "r:new", PLAY, SimpleNamespace()).guidance


def test_expression_prompt_offers_only_unblocked_options():
    from app.core.touch.conversation_gestures import expression_prompt

    messages = [{"role": "user", "content": CHOICE}]
    result = expression_prompt(messages, CHOICE, blocked=("hug",))
    assert "[[touch:high_five]]" in result[-1]["content"]
    assert "[[touch:hug]]" not in result[-1]["content"]
    assert expression_prompt(messages, CHOICE, blocked=("hug", "high_five")) == messages


def test_no_query_on_unrelated_turns():
    db = Mock()
    for words in ("How are you?", "Don't tease me.", 'She said "tell me a joke".'):
        assert not reaction_fit(db, "r:chat", words, SimpleNamespace())
    db.execute_fetchall.assert_not_called()
