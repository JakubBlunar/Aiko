from types import SimpleNamespace

import pytest

from app.core.world.writing_practice import practice_answer
from scripts.draft_update_cases import ASK, FIRST, K118, LATEST, TITLE, draft, replay_writing_items


@pytest.mark.parametrize("case,history,question,_", K118)
def test_start_with_the_change_only_after_the_listener_picked_it_up(case, history, question, _):
    rows = [SimpleNamespace(role=r, content=t) for _, r, t in history]
    answer = practice_answer(question, replay_writing_items, history=rows)
    if case == "pivot":
        assert not answer.guidance
    elif case == "engaged":
        assert "launched" not in answer.reply
        assert "shortened" in answer.reply
    else:
        assert LATEST in answer.reply
    assert "sank" not in answer.reply


def test_only_adjacent_same_chat_pickup_survives_reopen(tmp_path):
    from contextlib import closing

    from app.core.conversation.perspective_sources import remarks
    from app.core.infra.chat_database import ChatDatabase

    path = tmp_path / "passage.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        db.add_message("r:last", "assistant", "Here's Crosswind: " + FIRST)
        db.add_message("r:other", "user", "I remember that tall mast.")
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        def answer():
            return practice_answer(ASK, replay_writing_items,
                                   archive=lambda: remarks(db, "r", "r:new", None)).reply

        assert LATEST in answer()
        mid = db.add_message("r:last", "assistant", "Here's Crosswind: " + FIRST)
        db.add_message("r:last", "user", "I liked how the tall mast capsized it.")
        assert "launched" not in answer() and "shortened" in answer()
        db.update_message_content(mid, "Here's Crosswind: A girl launched a paper boat.")
        assert LATEST in answer()


def test_exact_title_and_intact_authorship_are_required():
    item = draft(TITLE, FIRST, LATEST)
    assert "Which draft" in practice_answer(ASK, lambda: [item, item]).reply
    item.state["revisions"][0]["author"] = "user"
    assert LATEST not in practice_answer(ASK, lambda: [item]).reply
    assert not practice_answer(ASK + " Never mind, the bus is here.", lambda: [item]).reply
    assert not practice_answer("Hi!", lambda: pytest.fail("unnecessary work read")).guidance


def test_longer_title_and_unrelated_uptake_cannot_shorten_the_story():
    for name, response in (("The Crosswind", "I liked the tall mast."),
                           ("Crosswind", "I liked the drawing.")):
        history = [SimpleNamespace(role="assistant", content=f"Here's {name}: {FIRST}"),
                   SimpleNamespace(role="user", content=response)]
        assert LATEST in practice_answer(ASK, replay_writing_items, history=history).reply
