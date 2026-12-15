"""Owner, freshness and evidence boundaries for returning to saved titles."""
from contextlib import closing
from datetime import timedelta
import json
from random import Random

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.idle_shop_replay import inspiration
from scripts.saved_listing_replay import listings, shelf


@pytest.fixture(params=["art", "music"])
def catalogue(tmp_path, request):
    kind = request.param
    db = ChatDatabase(tmp_path / "shelf.db")
    with closing(db._get_conn()):
        desk = shelf(db, None, kind)
        context = inspiration(db, 2, "I enjoy the orchestra.", "trial")()
        now = timephrase.utcnow()
        with timephrase.scoped_now(lambda: now):
            state = {"saved": listings(kind, now, 3),
                     "after": (now + timedelta(days=1)).isoformat()}
            desk._save(state)
            yield desk, context, now, kind, state


def test_return_is_local_exact_and_does_not_refresh_source(catalogue):
    desk, context, now, kind, state = catalogue
    options = desk.options(context, now, Random(2))
    (key,) = options
    assert key.startswith(kind + "_revisit_")
    if kind == "art":
        assert "The Silent Orchestra" in options[key] and "Attributed to" in options[key]
    message = desk.apply(key, context, lambda: False)
    assert options[key] in message and "metadata only" in message
    assert not desk.apply(key, context, lambda: False)
    assert not desk.db.kv_get("idle_curiosity.rate_state")
    stored = json.loads(desk.db.kv_get(desk.key))
    assert stored.pop("revisited") == {key: now.isoformat()}
    assert stored == state
    assert key not in desk.options(context, now, Random(2))
    assert key in desk.options(context, now + timedelta(days=1), Random(2))
    assert key not in desk.options(context, now + timedelta(days=27), Random(2))


def test_return_revalidates_current_listing_and_authority(catalogue):
    desk, context, now, kind, state = catalogue
    (key,) = desk.options(context, now, Random(2))

    def apply():
        return desk.apply(key, context, lambda: False)

    assert not desk.apply(key, context, lambda: True)
    desk.session._user_id = "other"
    assert not apply()
    desk.session._user_id = desk.owner
    desk.session._settings.agent.idle_curiosity_enabled = False
    assert not apply() and not desk.options(context, now, Random(2))
    desk.session._settings.agent.idle_curiosity_enabled = True
    desk._save(dict(state, pending=listings(kind, now, 0)))
    assert key not in desk.options(context, now, Random(2)) and not apply()
    for days in (0, 4, 31):
        desk._save(dict(state, saved=listings(kind, now, days)))
        assert key not in desk.options(context, now, Random(2)) and not apply()
    desk.session._fact_check_cancel.set()
    desk._save(state)
    assert not apply()
    assert json.loads(desk.db.kv_get(desk.key)) == state


def test_same_title_different_credit_cannot_replace_the_chosen_one(catalogue):
    desk, context, now, kind, state = catalogue
    offers = []
    for row in state["saved"]:
        desk._save(dict(state, saved=[row]))
        options = desk.options(context, now, Random(2))
        offers.append(next(iter(options.items())))
    (first, original), (second, replacement) = offers
    assert first != second and original != replacement
    if kind == "music":
        assert "Glass Steps" in original and "Glass Steps" in replacement
    assert not desk.apply(first, context, lambda: False)
    assert replacement in desk.apply(second, context, lambda: False)
