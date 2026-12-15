"""Only an actual discovery can supply a cross-day visual connection."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.conversation.independent_association import guidance, reply
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.discovery_desk import interests
from app.core.world.idle_life_context import IdleLifeContextProvider
from scripts.discovery_association_replay import PAST, seed_pair

NOW = "I spotted two amber windows above a dark hedge."


@pytest.fixture
def setup(tmp_path):
    db = ChatDatabase(tmp_path / "ideas.db")
    settings = SimpleNamespace(idle_life_context_ratio=1.)
    provider = IdleLifeContextProvider(
        chat_db=db, session_provider=lambda: "mira:1", view_provider=lambda: None,
        memory_provider=lambda: None, settings_provider=lambda: settings)
    with closing(db._get_conn()):
        yield db, settings, provider.build


def test_source_pair_is_optional_attributed_and_revocable(setup):
    db, settings, build = setup
    seed_pair(db, "view")
    old, = db.get_messages("mira:earlier")
    ctx = build()
    assert PAST in ctx.text and "green stripe" in ctx.text
    assert timephrase.age_prefix(old.created_at, timephrase.utcnow()) in ctx.text
    assert ctx.sources[0]["source_message_id"] == old.id
    assert not interests(ctx) and not ctx.biases and PAST not in json.dumps(ctx.trace())
    assert PAST in guidance(NOW, [], "", db, "mira")
    assert PAST not in guidance(NOW, [], "", db, "other")
    assert PAST not in guidance(NOW, [SimpleNamespace(role="user", content="I take that back.")],
                                "", db, "mira")
    db.update_message_content(old.id, "I pictured amber flowers.")
    assert not build().sources and PAST not in guidance(NOW, [], "", db, "mira")
    db.update_message_content(old.id, PAST)
    assert PAST in build().text
    db.delete_message_rows("mira:earlier", [old.id])
    assert not build().sources and PAST not in guidance(NOW, [], "", db, "mira")


@pytest.mark.parametrize("case", ["listing", "foreign", "revised"])
def test_listing_different_user_and_replaced_image_cannot_supply_a_pair(setup, case):
    db, _, build = setup
    seed_pair(db, case)
    assert not build().sources and PAST not in guidance(NOW, [], "", db, "mira")


def test_no_scan_on_ordinary_chat_unsampled_or_unseen(setup):
    db, settings, build = setup
    with patch.object(db, "messages_in_range", wraps=db.messages_in_range) as scan:
        build()
        seed_pair(db, "view")
        settings.idle_life_context_enabled = False
        build()
        guidance("How was your day?", [], "", db, "mira")
        guidance("I noticed a moth circling around the moon.", [], "", db, "mira")
        scan.assert_not_called()
        settings.idle_life_context_enabled = True
        build()
        assert scan.call_count == 1 and scan.call_args.kwargs == {"user_id": "mira", "limit": 64}


def test_comparison_preserves_the_present_subject():
    mixed = "Two amber squares glowing above a dark hedge, like lanterns waiting."
    good = "The amber windows above that hedge remind me of lanterns over a quiet harbour."
    assert not reply(dict(share=1, connection=mixed), [PAST], NOW)
    assert reply(dict(share=1, connection=good), [PAST], NOW) == good
    shorter = "Those amber windows remind me of amber squares glowing over a quiet harbour."
    assert reply(dict(share=1, connection=shorter), [PAST], NOW) == shorter


def test_skip_private_withdrawn_or_expired(setup):
    db, _, build = setup
    seed_pair(db, "view")
    row, = db.get_messages("mira:earlier")
    db.update_message_content(row.id, "I love private sketches of amber squares.")
    assert not build().sources
    db.update_message_content(row.id, PAST)
    db.add_message("mira:1", "user", "Please forget that.")
    assert not build().sources
    later = timephrase.utcnow() + timedelta(days=31)
    with timephrase.scoped_now(lambda: later):
        assert not build().sources
