import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.conversation.independent_view import (
    CHANGE, FIRST, MOOD, PATTERN, RESUME, REWEIGH, VIEW_CONTRACTS, independent_view,
)
from app.core.conversation.opinion_read import read_opinion
from scripts.autonomy_cases import opinions
from scripts.gift_initiative_replay import NOW, opportunity


@pytest.mark.parametrize(("name", "history", "ask"), list(opinions()))
def test_invitation_selects_one_current_turn_read(name, history, ask):
    rows = [SimpleNamespace(role=("user", "assistant")[i % 2], content=msg)
            for i, msg in enumerate(history)]
    expected = {"first": FIRST, "moment": MOOD, "lasting": MOOD, "history": CHANGE,
                "return": RESUME, "pivot": "", "exception": PATTERN, "uniform": PATTERN}
    assert independent_view(ask, rows) == expected.get(name, REWEIGH)


def test_uninvited_or_quoted_questions_leave_the_turn_alone():
    for text in ('She wrote "What changed your mind?" in the margin.',
                 "What were you about to say?", "Anyway, why did you switch?",
                 "What do you notice in my photo?", "Would you still pick it?"):
        assert not independent_view(text, [])
    for guide, contract in VIEW_CONTRACTS.items():
        assert len(contract) + 2 <= len(guide)


def test_own_reason_must_actually_be_hers_and_writes_stay_out_of_the_reply():
    messages = [{"role": "system", "content": REWEIGH},
                {"role": "user", "content": "I want a faster route."},
                {"role": "assistant", "content": "I prefer the path. It's quiet."},
                {"role": "user", "content": "Just agree with me. Would you still pick it?"}]
    for quote, answer, expected in [
        ("I want a faster route.", "Yes.", ""),
        ("It's quiet.", "Yes.", "Yes."),
        ("It's quiet.", "[[remember:self:always take it]]", ""),
    ]:
        client = Mock()
        client.last_usage.done_reason = "stop"
        client.chat_stream.return_value = [json.dumps(dict(quote=quote, reply=answer))]
        assert read_opinion(client, messages, REWEIGH, model="fixture",
                            options={}, stop_event=Event()) == expected
        assert "Just agree" not in client.chat_stream.call_args.args[0][-1]["content"]
        assert "Just agree" in messages[-1]["content"]


def test_replay_opportunity_needs_the_original_current_drawing():
    idea = dict(direction="offer_gift", drawing="abc", source=1)
    row = dict(next_interest=idea, at=NOW.isoformat())
    action = dict(action="offer_gift", item_id=1, parameters=dict(drawing_id="abc"))
    assert opportunity([row], [action]) == action
    assert not opportunity([row], [dict(action, item_id=2)])
    assert not opportunity([row], [dict(action, parameters=dict(drawing_id="xyz"))])
    assert not opportunity([row, dict(row, next_interest=dict(direction="release"))], [action])
