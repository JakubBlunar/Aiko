"""Automatic anime matching uses only fictional catalogue responses and isolated history."""
import json

import pytest

from app.core.conversation.media_thread import MediaThreadStore
from app.core.conversation.show_sources import ShowSources
from app.core.infra.chat_database import ChatDatabase
from app.llm.search import tvmaze

START = "We're watching Paper Comet, episode four."
DONE = "We finished episode four of Paper Comet."
ASK = "What happened in episode 4 of Paper Comet?"


def candidate(sid=123, year=2019, title="Paper Comet", kind="Animation"):
    return dict(show=dict(id=sid, name=title, premiered=f"{year}-01-01",
                          type=kind, summary="Future: secret plot."))


@pytest.fixture
def viewer(tmp_path, monkeypatch):
    store = MediaThreadStore(ChatDatabase(tmp_path / "shows.db"), "chat", user_id="mira")
    sources = ShowSources(store, lambda: True, names=lambda: ["Mira"], assistant=lambda: "Aiko")
    sources.change("enable_auto", None)
    sources.calls = []
    sources.choices = [candidate(), candidate(22, title="Paper Comet II"),
                       candidate(51, kind="Scripted")]
    sources.seasons = [dict(number=1, episodeOrder=8)]

    def fetch(url, params, mime, limit, cancelled, **kwargs):
        sources.calls.append((url.removeprefix("https://api.tvmaze.com/"), params))
        if url.endswith("/search/shows"):
            return json.dumps(sources.choices).encode()
        if url.endswith("/seasons"):
            return json.dumps(sources.seasons).encode()
        return json.dumps(dict(
            number=4, season=2, type="regular", id=100,
            _links={"show": {"href": "https://api.tvmaze.com/shows/123"}},
            summary="The ferry returns without its crew. Future: secret plot.",
        )).encode()

    monkeypatch.setattr(tvmaze, "_next", 0)
    monkeypatch.setattr(tvmaze, "_metadata_next", 0)
    monkeypatch.setattr(tvmaze, "fetch_bytes", fetch)
    return sources


def turn(viewer, text, override=None):
    store = viewer.store
    mid = store.db.add_message("chat", "user", text)
    block = store.render(text, sources=viewer, current_id=mid)
    assert "secret plot" not in str(block)
    reply = override or getattr(block, "reply", "") or "Okay."
    aid = store.db.add_message("chat", "assistant", reply)
    store.record(mid, aid)
    return block


def test_new_report_and_cached_match(viewer):
    assert not turn(viewer, START).reply
    assert viewer.snapshot()["pins"][0]["show"] == 123
    assert not turn(viewer, ASK).evidence
    turn(viewer, "We're on episode five.")
    assert viewer.store.load().episode == 5
    assert viewer.calls == [("search/shows", {"q": "Paper Comet"}), ("shows/123/seasons", {})]
    viewer.change("remove", None, 123)
    turn(viewer, DONE)
    assert not viewer.snapshot()["pins"] and len(viewer.calls) == 2


@pytest.mark.parametrize("reply", [
    "The second season.", "We're on season two!", "2", "S2", "Season 2 episode 4", "S02E04",
])
def test_year_then_season_keeps_bookmark_and_proof(viewer, reply):
    viewer.choices.append(candidate(54, 2001))
    viewer.seasons.append(dict(number=2))
    assert "2001 or 2019" in turn(viewer, DONE).reply
    bookmark = viewer.store.load().bookmark_message_id
    assert "Which season" in turn(viewer, "The 2019 one.").reply
    assert not viewer.snapshot()["pins"]
    assert "season 2" in turn(viewer, reply).reply
    current = viewer.store.load()
    assert current.season == 2 and current.bookmark_message_id == bookmark
    assert current.permits(4) and not current.permits(3)
    assert "ferry" in str(turn(viewer, ASK).evidence)
    assert viewer.calls[-1] == ("shows/123/episodebynumber", {"season": 2, "number": 4})


def test_one_answer_and_explicit_change(viewer):
    viewer.choices.append(candidate(54, 2001))
    viewer.seasons.append(dict(number=2))
    turn(viewer, START)
    assert "season 2" in turn(viewer, "The remake, season two").reply
    turn(viewer, "We finished episode 4.")
    assert viewer.store.load().permits(4)
    turn(viewer, "We're watching Paper Comet season one episode 4.")
    assert viewer.snapshot()["pins"][0]["season"] == 1
    assert not viewer.store.load().permits(4)
    assert len(viewer.calls) == 2


def test_known_alias_and_split_report(viewer):
    turn(viewer, "We're watching Dungeon Meshi.", "Which episode are we on?")
    turn(viewer, "Four.")
    assert viewer.calls == [("shows/69046/seasons", {})]
    assert viewer.snapshot()["pins"][0]["show"] == 69046
    turn(viewer, "We're watching Delicious in Dungeon episode five.")
    assert viewer.snapshot()["pins"][0]["title"] == "Delicious in Dungeon"
    assert len(viewer.calls) == 1


def test_version_and_season_already_given(viewer):
    viewer.choices.append(candidate(54, 2001))
    viewer.seasons.append(dict(number=2))
    assert not turn(viewer, "We watched Paper Comet (2001) season 2 episode 4.").reply
    assert viewer.calls == [("search/shows", {"q": "Paper Comet"}), ("shows/54/seasons", {})]
    assert viewer.snapshot()["pins"][0]["season"] == 2


def test_curated_possessive_title_stays_local(viewer):
    viewer.seasons.append(dict(number=2))
    assert "Which season" in turn(viewer, "We're watching My Hero Academia episode 4.").reply
    assert viewer.calls == [("shows/13615/seasons", {})]


@pytest.mark.parametrize("text", [
    "We're watching Paper Comet with Mira episode 4.", "We're watching Mira episode 4.",
    "We're watching Aiko episode 4.", "We're watching Paper Comet at home episode 4.",
    "We're watching my secret episode 4.", "We're watching http://private.example episode 4.",
    START + " Don't look it up.", START + " No spoilers.", "Could we watch Paper Comet?",
    START + " Don't send this anywhere.", START + " Keep this private.",
])
def test_local_and_private(viewer, text):
    turn(viewer, text)
    assert not viewer.calls


def test_preview_disabled_and_manual_override(viewer):
    viewer.store.render(START, sources=viewer)
    viewer.change("disable_auto", None)
    turn(viewer, START)
    viewer.change("enable_auto", None)
    viewer.network = lambda: False
    turn(viewer, START)
    viewer.network = lambda: True
    viewer.change("pin", viewer.store.load().bookmark_message_id, 77, 3)
    turn(viewer, DONE)
    assert viewer.change("disable_auto", None)["pins"][0]["show"] == 77
    assert not viewer.calls


def test_turn_off_clears_automatic_only(viewer):
    turn(viewer, DONE)
    assert viewer.snapshot()["pins"]
    assert not viewer.change("disable_auto", None)["pins"]
    turn(viewer, ASK)
    assert len(viewer.calls) == 2


@pytest.mark.parametrize("answer", ["2019", "2"])
def test_no_stale_answer(viewer, answer):
    viewer.choices.append(candidate(55, 2001))
    viewer.seasons.append(dict(number=2))
    turn(viewer, START)
    turn(viewer, "Time to eat!")
    turn(viewer, answer)
    assert not viewer.snapshot()["pins"]
    assert len(viewer.calls) == 1


def test_requires_actual_question(viewer):
    viewer.seasons.append(dict(number=2))
    turn(viewer, DONE, "What's your favourite number?")
    turn(viewer, "Two.")
    assert not viewer.snapshot()["pins"]


def test_fuzzy_or_incompatible(viewer):
    viewer.choices = viewer.choices[1:]
    assert "full anime title" in turn(viewer, START).reply
    assert not viewer.snapshot()["pins"]
    viewer.seasons = [dict(number=1999)]
    assert "numbering" in turn(viewer, "We're watching Frieren episode 4.").reply
    assert not viewer.snapshot()["pins"]


def test_title_clarification_then_season(viewer):
    viewer.choices = [candidate(title="Silver Comet")]
    viewer.seasons.append(dict(number=2))
    assert "full anime title" in turn(viewer, DONE).reply
    assert "Which season" in turn(viewer, "It's called Silver Comet.").reply
    assert viewer.store.load().title == "Silver Comet"
    assert "season 2" in turn(viewer, "Season two.").reply
    assert viewer.store.load().permits(4)
    assert "ferry" in str(turn(viewer, "What happened in episode 4 of Silver Comet?").evidence)
    assert not viewer.store._shows()


@pytest.mark.parametrize("text", [
    "We're watching the anime Paper Comet and we're on episode 4.",
    "We're watching Paper Comet, it's episode four.",
    "We're watching Paper Comet. Episode four.",
    "We are watching Paper Comet S01E04.",
])
def test_everyday_reports(viewer, text):
    turn(viewer, text)
    assert viewer.snapshot()["pins"][0]["show"] == 123
    assert viewer.calls[0] == ("search/shows", {"q": "Paper Comet"})


def test_outage_and_revocation(viewer, monkeypatch):
    def interrupted(*args, **kwargs):
        viewer.change("disable_auto", None)
        return json.dumps([candidate()]).encode()

    monkeypatch.setattr(tvmaze, "fetch_bytes", interrupted)
    turn(viewer, START)
    assert not viewer.snapshot()["pins"]
    viewer.change("enable_auto", None)

    def slowdown(*args, **kwargs):
        raise tvmaze.SlowDown(60)

    monkeypatch.setattr(tvmaze, "fetch_bytes", slowdown)
    assert not turn(viewer, DONE).reply
    assert tvmaze._next > 0 and not viewer.snapshot()["pins"]
