"""Exercise the actual reaction click path against a private chat store."""

from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.relationship import humor_style
from app.core.session.world_mixin import WorldMixin
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin


@pytest.fixture
def host(tmp_path):
    db = ChatDatabase(tmp_path / "reactions.db")
    controller = WorldMixin()
    controller.session_key = "mira:main"
    controller._user_id = "mira"
    controller.user_display_name = "Mira"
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
    if kind == "laugh":
        assert state.weights[expected] > 0.2
    else:
        assert db.kv_get(humor_style.KV_HUMOR_STYLE) is None
    assert host._prev_humor_kinds == ["absurdist"]
    host._relationship_axes_updater.apply_user_reaction.assert_called_once()


@pytest.mark.parametrize("reply", ["Is the train here?", "Plot twist. Pun intended."])
def test_no_confirmation_without_a_single_supported_kind(host, reply):
    db = host._chat_db
    mid = db.add_message(host.session_key, "assistant", reply)
    assert host.apply_user_reaction(mid, "laugh")["reactions"] == {"laugh": 1}
    assert db.kv_get(humor_style.KV_HUMOR_STYLE) is None


def test_repeated_click_does_not_stack_style_confirmation(host):
    db = host._chat_db
    mid = db.add_message(host.session_key, "assistant", "Tea time. Pun intended.")
    host.apply_user_reaction(mid, "laugh")
    state = db.kv_get(humor_style.KV_HUMOR_STYLE)
    assert state
    host.apply_user_reaction(mid, "laugh")
    assert db.kv_get(humor_style.KV_HUMOR_STYLE) == state


def render(host):
    return InnerLifeProvidersMixin._render_user_reactions_block(host, host.session_key, [])


@pytest.mark.parametrize("change", ["delete", "edit", "gesture", "undo", "switch", "restart"])
def test_stale_feedback_is_silent(host, change):
    db = host._chat_db
    mid = db.add_message(host.session_key, "assistant", "An old joke")
    host.apply_user_reaction(mid, "laugh")
    if change == "delete":
        db.delete_message_rows(host.session_key, [mid])
    elif change == "edit":
        db.update_message_content(mid, "A new joke")
    elif change == "gesture":
        db.update_message_gestures(mid, '["hug"]')
    elif change == "undo":
        host.remove_user_reaction(mid, "laugh")
    elif change == "switch":
        host.session_key = "other"
    else:
        host._pending_user_reactions.clear()
    assert render(host) == ""
    if change in {"edit", "gesture", "undo"}:
        assert not db.get_message_row(mid).reactions


def test_undo_old_count_and_newer_clicks(host):
    mid = host._chat_db.add_message(host.session_key, "assistant", "Old line")
    host.apply_user_reaction(mid, "laugh")
    assert render(host)
    host.apply_user_reaction(mid, "laugh")
    host.remove_user_reaction(mid, "laugh")
    assert not render(host)
    host.apply_user_reaction(mid, "laugh")
    host.apply_user_reaction(mid, "laugh")
    host.remove_user_reaction(mid, "laugh")
    assert render(host).count("Old line") == 1


def test_final_context_is_grouped_and_consumed_once(host, tmp_path):
    from app.core.session.prompt_assembler import PromptAssembler

    db = host._chat_db
    mid = db.add_message(host.session_key, "assistant", "Joke about a bicycle.")
    db.update_message_gestures(mid, '[{"kind":"act","label":"mimes steering"}]')
    latest = db.add_message(host.session_key, "assistant", "Did the train arrive?")
    for kind in ("laugh", "laugh", "heart"):
        host.apply_user_reaction(mid, kind)
    host.apply_user_reaction(latest, "thumbs")
    persona = tmp_path / "persona.txt"
    persona.write_text("You are Aiko.", encoding="utf-8")
    assembler = PromptAssembler(db, persona_path=persona)
    assembler.set_inner_life_providers(
        user_reactions=lambda key, rows: InnerLifeProvidersMixin._render_user_reactions_block(
            host, key, rows),
    )

    def prompt():
        return assembler.assemble_with_budget(
            host.session_key, "Still waiting.", context_window=8192, response_budget=256,
        )[0][0]["content"]

    block = prompt()
    assert block.count("heart, laugh on your reply in chat") == 1
    assert 'in chat: "Joke about a bicycle.", your gesture "mimes steering"' in block
    assert 'thumbs on your reply in chat: "Did the train arrive?"' in block
    assert "reactions to whole replies" not in prompt()
    assert host._relationship_axes_updater.apply_user_reaction.call_count == 4


def test_bound_and_discard_even_if_prompt_omits_feedback(host):
    for number in range(10):
        mid = host._chat_db.add_message(host.session_key, "assistant", str(number) + "x" * 800)
        host.apply_user_reaction(mid, "laugh")
    block = render(host)
    assert block.count("laugh on") == 3 and len(block) < 640
    assert not render(host)


def test_stale_writes_and_cross_session_feedback_do_not_apply(host):
    db = host._chat_db
    mid = db.add_message("mira:elsewhere", "assistant", "Another conversation")
    assert host.apply_user_reaction(mid, "heart") is None
    assert host.remove_user_reaction(mid, "heart") is None
    row = db.get_message_row(mid)
    db.update_message_content(mid, "Replacement")
    assert not db.update_message_reactions(mid, '{"heart":1}', expected=row)
    assert db.get_message_row(mid).reactions is None
    host._relationship_axes_updater.apply_user_reaction.assert_not_called()


def test_direct_question_respects_switch_and_does_not_repeat_click_effects(host):
    mid = host._chat_db.add_message(host.session_key, "assistant", "A remembered line")
    host.apply_user_reaction(mid, "laugh")
    assert render(host)
    ask = InnerLifeProvidersMixin._reaction_answer
    history = host._chat_db.get_messages(host.session_key)
    question = "What did I laugh at?"
    for _ in range(2):
        assert "remembered line" in ask(host, host.session_key, question, history).reply
    assert not ask(host, "other", question, history)
    host._settings.agent.user_reactions_enabled = False
    assert not ask(host, host.session_key, question, history)
    assert not render(host)
    host._relationship_axes_updater.apply_user_reaction.assert_called_once()
