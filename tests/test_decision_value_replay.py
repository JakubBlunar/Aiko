from contextlib import closing

import pytest

from app.core.infra.chat_database import ChatDatabase
from scripts.decision_value_replay import PROBLEMS, prepare


@pytest.mark.parametrize("task", PROBLEMS)
@pytest.mark.parametrize("arm", ["ask", "known", "recall", "wait", "irrelevant"])
def test_one_turn_decision_value(tmp_path, task, arm):
    db = ChatDatabase(tmp_path / "test.db")
    with closing(db._get_conn()):
        host, goal, question, result = prepare(db, task, arm)
        assert bool(host.recall_information_need(goal)) == (arm == "recall")
        context = host._render_conversation_situation_block(goal)
        assert ("this question, once" in context) == (arm == "ask")
        assert ("same step" in context) == (arm == "irrelevant")
        assert (result in context) == (arm == "known")
        if arm == "wait":
            assert question not in context and "asking another" in context
