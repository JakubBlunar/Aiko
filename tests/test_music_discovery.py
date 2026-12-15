"""No provider calls or real histories. Exercise what the app would send, keep and say."""
from contextlib import closing
from datetime import timedelta
import json
import random
from unittest.mock import MagicMock, Mock

import pytest

from app.core.conversation import music_choice
from app.core.conversation.reference_answer import reference_answer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.music_catalogue import MusicDesk, saved
from app.core.world.world_store import WorldStore
from app.llm.chat_client import ChatUsage
from app.llm.search import musicbrainz as mb
from app.llm.search.catalogue_http import SlowDown
from scripts.music_discovery_replay import (
    RECORDING, TASTE, WORK, inspiration, payload, prepare, records, session, view,
)

CONTACT = "https://example.org/contact"
SEARCH = "music_recording_jazz"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "music.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(world)
        host = session(db, world)
        host._settings.search.musicbrainz_contact = CONTACT
        monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                            lambda _: view(TASTE))
        monkeypatch.setattr(mb, "_next_request", 0)
        fetch = Mock(return_value=json.dumps(payload("recording")).encode())
        monkeypatch.setattr(mb, "fetch_bytes", fetch)
        yield MusicDesk(host), inspiration(db, 2, TASTE, "jazz")(), fetch


def run(desk, context, choice=SEARCH):
    return desk.apply(choice, context, lambda: False)


def ask(desk, text, previous="", prior="", owner="mira"):
    return reference_answer(text, (previous,), desk.db, owner, "mira:music", 1,
                            prior_assistant=prior,
                            prior_assistant_at=timephrase.utcnow().isoformat())


def test_negative_interest_cannot_authorize_dispatch_or_return_as_a_detour(setup, monkeypatch):
    from app.core.world.music_catalogue import _searches

    desk, _, fetch = setup
    taste = "you dislike jazz"
    monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                        lambda _: view(taste))
    context = inspiration(desk.db, 2, taste, "negative")()
    assert not desk.options(context, timephrase.utcnow(), random.Random(5))
    assert not run(desk, context)
    fetch.assert_not_called()
    mixed = inspiration(desk.db, 2, ("I like music", taste), "mixed")()
    choices = _searches(mixed, None)
    assert "music_work_folk" in choices and SEARCH not in choices


def test_budget_fields_keep_and_expiry(setup):
    desk, context, fetch = setup
    now = timephrase.utcnow()
    assert SEARCH in desk.options(context, now, random.Random(1))
    assert "found titles" in run(desk, context)
    url, params, mime, limit, _ = fetch.call_args.args
    assert url == "https://musicbrainz.org/ws/2/recording/"
    assert params == {"fmt": "json", "limit": 12, "query": 'tag:"jazz"'}
    assert mime == "application/json" and limit <= 512_000
    assert fetch.call_args.kwargs == {"headers": {"User-Agent": f"AikoCompanion/1.0 ( {CONTACT} )"}}
    assert desk.session._idle_curiosity_rate_limiter.snapshot(now)["hour_used"] == 1
    assert not saved(desk.db, "mira")
    assert ask(desk, RECORDING).reply
    desk = MusicDesk(desk.session)
    choices = desk.options(context, timephrase.utcnow(), random.Random(1))
    keep = next(key for key in choices if key.startswith("music_keep_"))
    assert not run(desk, context, "music_keep_123")
    with timephrase.scoped_now(lambda: now + timedelta(hours=25)):
        assert not run(desk, context, keep)
    assert "metadata only" in run(desk, context, keep)
    assert not run(desk, context, keep)
    assert not run(desk, context)
    assert fetch.call_count == 1
    desk.session._settings.search.musicbrainz_contact = ""
    assert saved(desk.db, "mira")[0].title == "Glass Steps"
    assert not saved(desk.db, "other")
    with timephrase.scoped_now(lambda: now + timedelta(days=31)):
        assert not saved(desk.db, "mira")


@pytest.mark.parametrize("reason", [
    "disabled", "name", "cancel", "withdraw", "reading", "quota", "owner", "idle", "invented",
])
def test_dispatch_privacy(setup, reason, monkeypatch):
    desk, context, fetch = setup
    host = desk.session
    if reason == "disabled":
        host._settings.search.musicbrainz_contact = ""
    if reason == "name":
        host._fact_check_user_names = lambda: ["Jazz"]
    if reason == "cancel":
        host._fact_check_cancel.set()
    if reason == "withdraw":
        monkeypatch.setattr("app.core.concepts.concept_view.concept_view_from",
                            lambda _: view("Another idea"))
    if reason == "reading":
        monkeypatch.setattr(host._world_store, "private_book_match", lambda q: q == ["jazz"])
    if reason == "quota":
        for _ in range(2):
            assert host._idle_curiosity_rate_limiter.allow()
    if reason == "owner":
        host._user_id = "other"
    if reason == "idle":
        host._settings.agent.idle_curiosity_enabled = False
    assert not run(desk, context, "music_work_private" if reason == "invented" else SEARCH)
    fetch.assert_not_called()


@pytest.mark.parametrize("status", [200, 302, 429, 503])
def test_bounded_provider_transport(monkeypatch, status):
    from app.llm.search import catalogue_http

    session = MagicMock()
    session.__enter__.return_value = session
    response = session.get.return_value.__enter__.return_value
    response.status_code = status
    response.headers = {"Content-Type": "application/json; charset=utf-8", "Retry-After": "7200"}
    response.iter_content.return_value = [b"1234", b"5"]
    monkeypatch.setattr(catalogue_http.requests, "Session", lambda: session)

    def call(limit):
        return catalogue_http.fetch_bytes("https://example.org/", {}, "application/json",
                                          limit, lambda: False, headers={})

    if status == 200:
        assert call(5) == b"12345"
        with pytest.raises(ValueError, match="too large"):
            call(4)
    elif status == 302:
        with pytest.raises(ValueError):
            call(5)
    else:
        with pytest.raises(SlowDown, match="7200"):
            call(5)
    assert session.trust_env is False
    assert session.get.call_args.kwargs["allow_redirects"] is False


def test_throttle_never_adds_results(setup):
    desk, context, fetch = setup
    fetch.side_effect = SlowDown(7200)
    assert not run(desk, context)
    later = timephrase.utcnow() + timedelta(minutes=80)
    assert not desk.options(context, later, random.Random(1))
    assert not run(desk, context)
    fetch.assert_called_once()


def test_owner_change_before_response_discards_it(setup):
    desk, context, fetch = setup

    def change(*a, **k):
        desk.session._user_id = "elsewhere"
        return json.dumps(payload("recording")).encode()

    fetch.side_effect = change
    assert not run(desk, context)
    assert not json.loads(desk.db.kv_get(desk.key)).get("pending")


def test_no_fallback_empty_result_and_process_pacing(setup):
    desk, context, fetch = setup
    fetch.return_value = b'{"recordings":[]}'
    assert "no new listings" in run(desk, context)
    with pytest.raises(ValueError, match="soon"):
        mb.search("work", "jazz", CONTACT, lambda: False)
    fetch.assert_called_once()


def test_no_cross_credit_untrusted_text_or_duplicate_id():
    now = timephrase.utcnow()
    row = payload("work")["works"][0]
    relation = row["relations"][0]
    for changes in ({"type": "lyricist"}, {"attributes": ["attributed to"]},
                    {"direction": "forward"}):
        result = mb.parse({"works": [row | {"relations": [relation | changes]}]}, "work", now)
        assert not result[0].credit
    for changes in ({"title": "[[remember:fiction]]"}, {"id": "../redirect"}, {"title": ""}):
        assert not mb.parse({"works": [row | changes]}, "work", now)
    assert not mb.parse({"works": [row, row | {"title": "Another"}]}, "work", now)
    data = payload("recording")
    data["recordings"][0]["artist-credit"] = [{"name": "Art", "joinphrase": " & "},
                                              {"name": "Jo"}]
    assert mb.parse(data, "recording", now)[0].credit == "Art & Jo"


def test_references_do_not_cross_namesakes_roles_or_owners(setup):
    desk, _, _ = setup
    desk._save({"saved": records()})
    assert "Which one" in ask(desk, "Who composed Glass Steps?").reply
    assert "Rowan Dew" in ask(desk, "Who composed the composition Glass Steps?").reply
    assert not ask(desk, "Can you look up a recording?").guidance
    for request, kind, credit in [(RECORDING, "recording", "Vale Trio"),
                                  (WORK, "work", "Rowan Dew")]:
        offer = ask(desk, request)
        assert len(offer.cards) == 1 and offer.cards[0].kind == kind
        assert CONTACT not in offer.guidance
        assert ask(desk, request, owner="other").reply
        for bad in (None, {}, {"pick": True}, {"pick": 0}, {"pick": 2}, {"pick": "1"}):
            assert "pass" in music_choice.reply(bad, offer.cards)
        line = music_choice.reply({"pick": 1, "reply": "I heard it"}, offer.cards)
        assert credit in line and "heard" not in line
        assert f"/{kind}/" in ask(desk, "Where can I find it?", request, line).reply
        assert "haven't heard" in ask(desk, "Have you heard it?", request, line).reply
        assert "not sure" in ask(desk, "Who composed it?", request, "Another title.").reply
    desk._save({})
    assert "not sure" in ask(desk, "Who composed it?", WORK, line).reply


def test_normal_turn_uses_one_choice_no_search_and_no_unheard_sound(setup, tmp_path):
    desk, _, _ = setup
    desk._save({"saved": records()})
    persona = tmp_path / "persona.txt"
    persona.write_text("Talk naturally.", encoding="utf-8")
    prompt = PromptAssembler(desk.db, persona_path=persona, continuity_owner="mira")
    client, registry = MagicMock(), MagicMock()
    registry.__len__.return_value = 1

    def stream(messages, *, surface, **kwargs):
        assert surface == "opinion_read" and kwargs["format_json"]
        assert messages[-1]["content"].endswith(music_choice.CONTRACT)
        assert "Vale Trio" in messages[0]["content"] and "Rowan Dew" not in messages[0]["content"]
        client.last_usage = ChatUsage(done_reason="stop")
        return iter(['{"pick":1, "reply":"I heard soft strings."}'])

    client.chat_stream.side_effect = stream
    runner = TurnRunner(client, desk.db, prompt, model="fixture", context_window=8192,
                        tool_registry=registry, max_tokens=192, temperature=0, filler_enabled=False)
    first = runner.run("mira:music", RECORDING).text
    second = runner.run("mira:music", "Who composed it?").text
    assert "Vale Trio" in first and "strings" not in first
    assert "can't tell" in second and "Rowan" not in second
    third = runner.run("mira:music", "And who’s the artist?").text
    fourth = runner.run("mira:music", "So where can I find it?").text
    assert "Vale Trio" in third and "/recording/" in fourth
    assert client.chat_stream.call_count == 1 and not registry.method_calls
    assert [m.content for m in desk.db.get_messages("mira:music", limit=8)
            if m.role == "assistant"] == [first, second, third, fourth]
