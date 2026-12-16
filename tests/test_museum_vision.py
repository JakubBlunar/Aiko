"""What reaches the visual worker, and which claims survive a later turn."""
import base64
from contextlib import closing
from datetime import timedelta
import json
import random
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.vision.visual_grounding import VISIBLE
from app.core.world import museum
from app.core.world.world_store import WorldStore
from app.llm.llm_gate import GatedChatClient
from app.llm.ollama_client import OllamaClient
from app.llm.search import art_institute
from scripts.idle_shop_replay import inspiration
from scripts.museum_replay import TASTE, payload, session, view
from scripts.museum_vision_replay import picture

DETAIL = "I noticed a red circle at the left."
QUESTION = "Have you seen Rain on a Window?"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    path = tmp_path / "look.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        client = Mock(spec=OllamaClient)
        client.base_url = "http://127.0.0.1:11434"
        client.show.return_value = {"capabilities": ["vision"]}
        host = session(db, world)
        host._maintenance_client = GatedChatClient(client, None, 1)
        host._effective_worker_model = "fictional"
        host._settings.search.art_images_enabled = True
        desk = museum.MuseumDesk(host)
        now = timephrase.utcnow()
        work = art_institute.parse(payload(), now)[0]
        desk._save({"saved": [work.record()]})
        context = inspiration(db, 3, TASTE, "rain")()
        monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                            lambda _: view())
        fetch = Mock(return_value=picture())
        monkeypatch.setattr(art_institute, "fetch", fetch)
        yield SimpleNamespace(
            db=db, desk=desk, client=client, fetch=fetch, host=host, work=work,
            run=lambda: desk.apply("art_view_71", context, lambda: False),
            ask=lambda text: museum.answer(db, "mira", text)[0],
            options=lambda: desk.options(context, timephrase.utcnow(), random.Random(4)),
        )


def response(reaction="", detail=DETAIL, finish="stop"):
    return json.dumps(dict(detail=detail, reaction=reaction)), SimpleNamespace(done_reason=finish)


@pytest.mark.parametrize("reaction", ["", "I like the contrast.", "I find it harsh."])
def test_choice_separate_from_view_and_opinion(setup, reaction):
    s = setup
    s.client.chat_json.return_value = response(reaction)
    assert "art_view_71" in s.options()
    assert "listing" in s.ask(QUESTION)
    assert "reproduction" in s.run()
    assert s.fetch.call_args.args[0] == art_institute.image_url(s.work)
    message, = s.client.chat_json.call_args.args[0]
    assert s.work.title not in message["content"]
    assert TASTE in message["content"]
    assert VISIBLE in message["content"]
    assert s.work.attribution not in message["content"]
    assert base64.b64decode(message["images"][0]) == picture()
    assert DETAIL in s.ask(QUESTION)
    notice = s.ask("What did you notice in Rain on a Window?")
    assert DETAIL in notice
    if reaction:
        assert reaction not in notice
    opinion = s.ask("Did you like Rain on a Window?")
    assert opinion == (reaction or "I saw the reproduction, but I left that open.")
    assert "art_view_71" not in s.options()
    assert not s.run()
    assert s.fetch.call_count == 1
    assert message["images"][0] not in s.db.kv_get(s.desk.key)
    state = json.loads(s.db.kv_get(s.desk.key))
    state["saved"][0]["image"] = "11111111-1234-5678-abcd-000000000001"
    s.desk._save(state)
    assert DETAIL not in s.ask(QUESTION)
    assert "listing" in s.ask("Did you like Rain on a Window?")


@pytest.mark.parametrize("block", ["off", "cancel", "text", "remote", "cloud", "timeout",
                                   "expired", "quota", "alias", "proxy"])
def test_access_required_before_download(setup, block, monkeypatch):
    s = setup
    if block == "off":
        s.host._settings.search.art_images_enabled = False
    if block == "cancel":
        s.host._fact_check_cancel.set()
    if block == "alias":
        s.client.show.return_value = {"capabilities": ["vision"], "remote_host": "example.org"}
    if block == "proxy":
        monkeypatch.setattr("app.core.vision.museum_vision.get_environ_proxies",
                            lambda _: {"http": "http://example.org"})
    if block == "text":
        s.client.show.return_value = {"capabilities": ["completion"]}
    if block == "remote":
        s.client.base_url = "https://example.org"
    if block == "cloud":
        s.host._effective_worker_model = "model:cloud"
    if block == "timeout":
        s.client.show.return_value = {}
    if block == "quota":
        for _ in range(2):
            assert s.host._idle_curiosity_rate_limiter.allow()
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now + timedelta(days=31 if block == "expired" else 0)):
        assert not s.run()
    s.fetch.assert_not_called()
    s.client.chat_json.assert_not_called()


@pytest.mark.parametrize("bad", ["empty", "capped", "command", "changed", "cancelled"])
def test_no_visual_record_on_incomplete_or_stale_response(setup, bad):
    s = setup

    def complete(*args, **kwargs):
        if bad == "changed":
            s.desk._save({})
        if bad == "cancelled":
            s.host._settings.search.art_images_enabled = False
        return response(detail={"empty": "", "command": "[[remember:false]]"}.get(bad, DETAIL),
                        finish="length" if bad == "capped" else "stop")

    s.client.chat_json.side_effect = complete
    assert not s.run()
    assert not json.loads(s.db.kv_get(s.desk.key)).get("views")
    assert DETAIL not in s.ask(QUESTION)


def test_view_pending_does_not_save_or_create_a_taste(setup):
    s = setup
    s.desk._save({"pending": [s.work.record()]})
    assert "listing" in s.ask(QUESTION)
    assert "can't confirm" in s.ask("Which painting did you see?")
    s.client.chat_json.return_value = response()
    assert s.run()
    assert not s.ask("Which painting did you keep?")
    assert DETAIL in s.ask("Which painting did you look at?")
    assert not json.loads(s.db.kv_get(s.desk.key)).get("saved")
    assert not museum.answer(s.db, "someone else", QUESTION)[0]


@pytest.mark.parametrize("second", ["I find it harsh.", "I like the contrast.", ""])
def test_a_second_look_keeps_both_reactions_independent(setup, second):
    s = setup
    first = "I like the contrast."
    change = "Has your impression of Rain on a Window changed?"
    s.client.chat_json.side_effect = [response(first), response(second)]
    assert s.run()
    assert "only have one" in s.ask(change)
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now + timedelta(days=6)):
        assert "art_view_71" not in s.options() and not s.run()
    with timephrase.scoped_now(lambda: now + timedelta(days=8)):
        assert "again" in s.options()["art_view_71"]
        assert s.run()
        assert first not in s.client.chat_json.call_args.args[0][-1]["content"]
        assert s.ask("What was your first impression of Rain on a Window?") == first
        assert first in s.ask(change)
        assert (second or "left my reaction open") in s.ask(change)
        assert "changed" not in s.ask(change)
        assert (second or "left that open") in s.ask("Did you like Rain on a Window?")
    with timephrase.scoped_now(lambda: now + timedelta(days=16)):
        assert "art_view_71" not in s.options() and not s.run()
        state = json.loads(s.db.kv_get(s.desk.key))
        state["views"][0]["earlier"]["sha256"] = "0" * 64
        s.desk._save(state)
        assert "can't reliably" in s.ask(change)
    with timephrase.scoped_now(lambda: now + timedelta(days=31)):
        assert not s.ask(change)
    assert s.fetch.call_count == 2


def test_a_changed_image_does_not_replace_the_first_look(setup):
    s = setup
    s.client.chat_json.side_effect = [response("I like it."), response("I find it harsh.")]
    assert s.run()
    later = timephrase.utcnow() + timedelta(days=8)
    with timephrase.scoped_now(lambda: later):
        s.fetch.return_value = picture(True)
        assert not s.run()
        assert s.ask("Did you like Rain on a Window?") == "I like it."
        assert "earlier" not in json.loads(s.db.kv_get(s.desk.key))["views"][0]


def test_withdrawn_taste_is_not_given_to_vision(setup, monkeypatch):
    s = setup
    monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                        lambda _: view("I changed my mind."))
    s.client.chat_json.return_value = response()
    assert s.run()
    message, = s.client.chat_json.call_args.args[0]
    assert TASTE not in message["content"]
    assert "self-interpretations" not in message["content"]


def test_relabel_does_not_restart_the_view_clock_or_replace_its_source(setup):
    s = setup
    s.client.chat_json.side_effect = [response("I like it."), response("I find it harsh.")]
    assert s.run()
    state = json.loads(s.db.kv_get(s.desk.key))
    original = state["views"][0]
    now = timephrase.utcnow()
    refresh = now + timedelta(days=2)
    state["saved"][0].update(attribution="New artist", revision=refresh.isoformat(),
                             fetched=refresh.isoformat())
    s.desk._save(state)
    with timephrase.scoped_now(lambda: refresh):
        assert "New artist" in s.ask("Who painted Rain on a Window?")
        assert DETAIL in s.ask(QUESTION)
        assert not s.run()
    with timephrase.scoped_now(lambda: now + timedelta(days=8)):
        assert "again" in s.options()["art_view_71"]
        assert s.run()
        assert "I like it." not in str(s.client.chat_json.call_args)
        assert original == json.loads(s.db.kv_get(s.desk.key))["views"][0]["earlier"]
        first = s.ask("What was your first impression of Rain on a Window?")
        assert original["at"][:10] in first and "I like it." in first
        assert "harsh" in s.ask("Has your impression of Rain on a Window changed?")
    with timephrase.scoped_now(lambda: now + timedelta(days=31)):
        assert "reliably" in s.ask("What was your first impression of Rain on a Window?")


@pytest.mark.parametrize("change", ["title", "image", "revision", "fetched"])
def test_conflicting_listing_cannot_take_a_reaction(setup, change):
    s = setup
    s.client.chat_json.return_value = response("I like it.")
    assert s.run()
    state = json.loads(s.db.kv_get(s.desk.key))
    row = state["saved"][0]
    later = timephrase.utcnow() + timedelta(days=1)
    old = row.copy()
    row.update(attribution="New artist", revision=later.isoformat(), fetched=later.isoformat())
    row[change] = {"title": "New title", "image": "0" * 8 + row["image"][8:]}.get(
        change, old[change])
    s.desk._save(state)
    with timephrase.scoped_now(lambda: later):
        assert not museum.catalogue(s.db, "mira")[2]
