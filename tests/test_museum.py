"""Source and privacy checks with synthetic results and a disposable shelf."""
from contextlib import closing
from datetime import timedelta
import json
import random
from unittest.mock import Mock

import pytest

from app.core.conversation.reference_answer import reference_answer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world import museum
from app.core.world.world_store import WorldStore
from app.llm.search import art_institute as art
from scripts.idle_shop_replay import inspiration, prepare
from scripts.museum_replay import TASTE, payload, session, view


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "museum.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(world)
        desk = museum.MuseumDesk(session(db, world))
        context = inspiration(db, 2, TASTE, "rain")()
        monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                            lambda _: view())
        fetch = Mock(return_value=json.dumps(payload()).encode())
        monkeypatch.setattr(art, "fetch", fetch)
        yield desk, context, fetch


def run(desk, context, key="art_search_rainy_day"):
    return desk.apply(key, context, lambda: False)


def test_search_refreshes_only_a_newer_label_for_the_same_saved_work(setup):
    desk, context, fetch = setup
    now = timephrase.utcnow()
    records = [w.record() for w in art.parse(payload(), now - timedelta(days=3))]
    records[0].update(attribution="Older credit",
                      revision=(timephrase.parse_iso(records[0]["revision"])
                                - timedelta(days=1)).isoformat())
    records[1].update(attribution="Unchanged credit")
    desk._save({"saved": records})
    assert run(desk, context)
    _, saved, _ = museum.catalogue(desk.db, "mira")
    assert saved[71].attribution == "Attributed to Ava Merle"
    assert saved[72].attribution == "Unchanged credit"
    assert fetch.call_count == 1


def test_select_restart_and_recall(setup):
    desk, context, fetch = setup
    now = timephrase.utcnow()
    assert "art_search_rainy_day" in desk.options(context, now, random.Random(1))
    assert "found titles" in run(desk, context)
    url, params, *_ = fetch.call_args.args
    assert url == art.API and params["q"] == "rainy day"
    assert params["query[term][is_public_domain]"] == "true"
    assert TASTE not in str(params)
    desk = museum.MuseumDesk(desk.session)
    assert not run(desk, context)
    assert not run(desk, context, "art_keep_3")
    assert not museum.answer(desk.db, "mira", "What painting did you keep?")[0]
    assert "Rain on a Window" in run(desk, context, "art_keep_71")
    assert not run(desk, context, "art_keep_72")
    assert not desk.options(context, now, random.Random(1))
    assert fetch.call_count == 1

    def ask(text, user="mira"):
        return reference_answer(text, (), desk.db, user, "s", 1)

    assert "Rain on a Window" in ask("Which painting did you save?").reply
    assert "Attributed to Ava Merle" in ask("Who painted Rain on a Window?").reply
    assert "listing" in ask("Have you seen Rain on a Window?").reply
    assert "artworks/71" in ask("Where can I find Rain on a Window?").reply
    assert "Rain on a Window" in ask("Could you recommend a painting?").guidance
    assert "Rain on a Window" not in ask("Could you recommend a painting?", "other").guidance
    with timephrase.scoped_now(lambda: now + timedelta(days=31)):
        assert "Rain on a Window" not in ask("Could you recommend a painting?").guidance


@pytest.mark.parametrize("reason", ["disabled", "name", "cancel", "withdraw", "reading",
                                    "quota", "owner", "idle"])
def test_dispatch_checks(setup, reason, monkeypatch):
    desk, context, fetch = setup
    s = desk.session
    if reason == "disabled":
        s._settings.search.art_enabled = False
    if reason == "idle":
        s._settings.agent.idle_curiosity_enabled = False
    if reason == "name":
        s._fact_check_user_names = lambda: ["Rainy"]
    if reason == "owner":
        s._user_id = "other"
    if reason == "cancel":
        s._fact_check_cancel.set()
    if reason == "withdraw":
        monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                            lambda _: view("Another idea"))
    if reason == "reading":
        monkeypatch.setattr(s._world_store, "private_book_match", lambda words: True)
    if reason == "quota":
        for _ in range(2):
            assert s._idle_curiosity_rate_limiter.allow()
    assert not run(desk, context)
    fetch.assert_not_called()


@pytest.mark.parametrize("label", [
    "I dislike rainy paintings.", "I no longer enjoy rain.", "I love playing jazz.",
    "I enjoy a quiet day.",
])
def test_dispatch_requires_a_positive_direction(setup, monkeypatch, label):
    desk, _, fetch = setup
    monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                        lambda _: view(label))
    context = inspiration(desk.db, 2, label, "rain")()
    options = desk.options(context, timephrase.utcnow(), random.Random(1))
    assert "art_search_rainy_day" not in options
    assert not run(desk, context)
    fetch.assert_not_called()


def test_broad_curiosity_does_not_restore_an_explicit_dislike():
    directions = museum._directions(["I like paintings", "I dislike rainy scenes"], None)
    assert "rainy day" not in directions and "woodland" in directions


def test_expiry_and_dismissal(setup):
    desk, context, fetch = setup
    now = timephrase.utcnow()
    assert not run(desk, context, "art_search_private_name")
    assert run(desk, context)
    with timephrase.scoped_now(lambda: now + timedelta(hours=25)):
        assert not run(desk, context, "art_keep_71")
    assert run(desk, context, "art_dismiss")
    assert not run(desk, context, "art_keep_71")
    assert fetch.call_count == 1


def test_no_fallback_or_repeated_dispatch(setup):
    desk, context, fetch = setup
    fetch.side_effect = art.SlowDown(7200)
    assert not run(desk, context)
    assert not run(desk, context)
    assert fetch.call_count == 1
    assert not desk.options(context, timephrase.utcnow() + timedelta(minutes=80), random.Random())


def test_empty_is_not_absence(setup):
    desk, context, fetch = setup
    fetch.return_value = b'{"data":[]}'
    assert "without finding" in run(desk, context)
    assert not run(desk, context, "art_keep_71")


def test_only_public_paintings_with_valid_identity():
    base = payload()["data"][0]
    for fields in ({"is_public_domain": 1}, {"artwork_type_title": "Print"},
                   {"title": "[[remember:test]]"}, {"image_id": "../redirect"},
                   {"title": " "}, {"artist_display": None}, {"id": True}):
        assert not art.parse({"data": [base | fields]}, timephrase.utcnow())
    assert not art.parse({"data": [base, base | {"title": "Other"}]}, timephrase.utcnow())
