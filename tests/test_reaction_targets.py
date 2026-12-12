"""Exercise the actual reaction click path against a private chat store."""

from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.relationship import humor_style
from app.core.session.world_mixin import WorldMixin


@pytest.fixture
def host(tmp_path):
    db = ChatDatabase(tmp_path / "reactions.db")
    controller = WorldMixin()
    controller.session_key = "mira:main"
    controller._user_id = "mira"
    controller._settings = SimpleNamespace(agent=SimpleNamespace(
        affection_style_enabled=False, intimacy_pacing_enabled=False,
    ))
    controller._chat_db = db
    controller._message_reaction_listeners = []
    controller._pending_user_reactions = deque(maxlen=10)
    controller._relationship_axes_updater = Mock()
    controller._relationship_axes_updater.apply_user_reaction.return_value = None
    controller._prev_humor_kinds = ["absurdist"]
    try:
        yield controller
    finally:
        db._get_conn().close()


@pytest.mark.parametrize("kind", ["laugh", "eyeroll"])
@pytest.mark.parametrize("delayed", [True, False])
def test_confirmation_follows_clicked_reply(host, kind, delayed):
    db = host._chat_db
    first = db.add_message(host.session_key, "assistant", "Tea time. Pun intended.")
    last = db.add_message(host.session_key, "assistant", "Plot twist, it's cocoa.")
    host.apply_user_reaction(first if delayed else last, kind)
    state = humor_style.deserialize(db.kv_get(humor_style.KV_HUMOR_STYLE))
    expected = "pun" if delayed else "absurdist"
    assert state.weights[expected] > 0.2
    assert host._prev_humor_kinds == ["absurdist"]
    host._relationship_axes_updater.apply_user_reaction.assert_called_once()


@pytest.mark.parametrize("reply", ["Is the train here?", "Plot twist. Pun intended."])
def test_no_confirmation_without_a_single_supported_kind(host, reply):
    db = host._chat_db
    mid = db.add_message(host.session_key, "assistant", reply)
    assert host.apply_user_reaction(mid, "laugh")["reactions"] == {"laugh": 1}
    assert db.kv_get(humor_style.KV_HUMOR_STYLE) is None
