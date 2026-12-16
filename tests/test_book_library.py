"""Whole-book reading integration with synthetic files and a disposable apartment."""
import json
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.core.conversation.reference_answer import reference_answer
from app.core.infra.chat_database import ChatDatabase
from app.core.session.world_mixin import WorldMixin
from app.core.world.book_import import extract_book
from app.core.world.idle_activity_worker import IdleAwayActivityWorker
from app.core.world.reading_privacy import protect_reading
from app.core.world.world_store import WorldStore
from app.llm.tools.world import InspectItemTool, _format_item
from app.web.rest.memory_world_routes import register

RAW = (b"A copper bird sang at dusk. " + b"moss " * 3900
       + b"The harbour master followed a silver fox.")
TITLE = "Quiet Harbour"


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    session = WorldMixin()
    session._world_store = store = WorldStore(path)
    session._notify_world = Mock()
    try:
        store.seed_default()
        store.ensure_furnished_home()
        yield session, db, store.get_location("bookshelf").id
    finally:
        session._world_store.close()
        db._get_conn().close()


def book(raw=RAW):
    return {**extract_book(raw, "txt"), "title": TITLE, "author": "Sam Shore"}


def test_explicit_import_preview_check_and_no_snapshot_copy(home):
    session, db, shelf = home
    store = session._world_store
    app = FastAPI()
    register(app, session, Mock(), Mock(), Mock())
    with TestClient(app) as client:
        peek = client.post("/api/world/book-preview/txt", content=RAW).json()
        assert len(peek["passages"]) == 12 < peek["total"]
        assert not store.find_item(TITLE)
        info = dict(edition=peek["edition"], title=TITLE, author="Sam Shore", shelf=shelf,
                    total=peek["total"])
        url = "/api/world/book-library/txt"
        header = json.dumps(info).encode() + b"\n"
        assert client.post(url, content=header + RAW + b"!").status_code == 409
        assert client.post(url, content=RAW).status_code == 422
        assert not store.find_item(TITLE)
        response = client.post(url, content=header + RAW)
        assert response.status_code == 200
        item = response.json()["item"]
        assert item["state"]["total"] == peek["total"]
        assert item["state"]["progress"] == 0
        assert "chapters" not in item["state"]
        assert "moss" not in json.dumps(store.snapshot())
        assert "moss" not in str(session._notify_world.mock_calls)
        assert client.post("/api/world/items", json=item).status_code == 400
        assert client.post(url, content=header + RAW).status_code == 409
        assert len([b for b in store.list_items() if b.name == TITLE]) == 1
        assert not store.update_item(item["id"], state={**item["state"], "progress": 10})
        assert "silver fox" in json.loads(InspectItemTool(session).run(
            {"item": TITLE, "passage": peek["total"]}))["reading"]["text"]
        assert store.get_item(item["id"]).state["progress"] == 0


def test_embedded_private_phrases_in_both_search_paths(home):
    session, _, shelf = home
    store = session._world_store
    store.import_book(dict(book(), passages=["A quiet station held",
                                             "a violet sundial beyond the gate."]), shelf)
    provider = Mock()
    search = protect_reading(provider, session)
    for send in (search.search, search.search_public):
        for phrase in ("VIOLET, sundial beyond", "held a violet", "beyond the gate"):
            with pytest.raises(ValueError, match="privacy"):
                send(f"where is {phrase} described in fiction", 2)
        send("where is the bronze sundial displayed", 2)
    assert provider.search.call_count == 2
    assert all("bronze" in c.args[0] for c in provider.search.call_args_list)


def test_private_index_includes_unread_pages_and_follows_deletion(home):
    session, db, shelf = home
    store = session._world_store
    item = store.import_book(book(), shelf)
    provider = Mock()
    search = protect_reading(provider, session)
    for query in ("quiet harbour", "harbour master followed a silver fox", "Sam Shore",
                  "A COPPER bird, sang AT dusk!", "a silver fox"):
        with pytest.raises(ValueError, match="privacy"):
            search.search(query, 2)
    provider.search.assert_not_called()
    search.search("weather in public gardens", 2)
    assert provider.search.call_count == 1
    assert store.remove_item(item.id)
    search.search("harbour master followed a silver fox", 2)
    assert provider.search.call_count == 2
    with pytest.raises(ValueError):
        store.book_page(item.id, 1)


def test_one_book_across_idle_read_seat_bookmark_restart_and_last_page(home):
    session, db, shelf = home
    store = session._world_store
    original = store.import_book(book(), shelf)
    worker = IdleAwayActivityWorker(
        world_store=store, kv_get=db.kv_get, kv_set=db.kv_set,
        user_display_name_provider=lambda: "Mira", enabled_provider=lambda: True,
        notify=None, ollama=None, model=None, cooldown_seconds=0,
    )
    worker.force_activity("read_book")
    assert worker.run()["item_effect"]["progress"] == 1
    assert store.advance_library_book(original) is None
    store.close()
    session._world_store = store = WorldStore(db._db_path)

    def options(verb):
        rows = store.available_home_actions(include_placements=True)["actions"]
        return [r for r in rows if r["item_id"] == original.id and r["action"] == verb]

    def act(verb):
        return store.perform_home_action(options(verb)[0]["token"], relocate=True,
                                         from_chat_tool=True)

    def ask(text):
        return reference_answer(text, (), db, "m", "m:test", 8, items=store.list_items)

    assert "1 of 13" in ask("How far did you get in Quiet Harbour?").reply
    thought = ask("What did you think of Quiet Harbour?")
    assert "copper bird" in thought.guidance and "silver fox" not in thought.guidance
    with pytest.raises(ValueError, match="already"):
        store.import_book(book(), shelf)
    assert store.get_item(original.id).state["progress"] == 1
    act("mark_passage")
    assert act("read_in_seat")["passage"] == book()["passages"][1]
    assert "2 of 13" in ask("How far did you get in Quiet Harbour?").reply
    info = json.loads(InspectItemTool(session).run({"item": TITLE}))
    assert info["bookmark"]["passage"] == 1 and info["reading"]["passage"] == 2
    assert "moss" not in json.dumps(_format_item(store.get_item(original.id)))
    for expected in book()["passages"][2:]:
        assert act("read_passage")["passage"] == expected
    assert not options("read_passage") and not options("read_in_seat")
    assert store.get_item(original.id).state["status"] == "finished"
    assert "end of my imported copy" in ask("Did you finish Quiet Harbour?").reply
    assert "silver fox" in ask("What did you think of Quiet Harbour?").guidance


def test_reading_options_and_corrupt_receipts(home):
    session, db, shelf = home
    store = session._world_store
    item = store.import_book(book(), shelf)
    story = store.advance_library_book(item)
    for i in range(8):
        store.import_book({**book(str(i).encode()), "title": f"Atlas {i}"}, shelf)

    def options(text):
        return reference_answer(text, (), db, "m", "m:test", 8, items=store.list_items)

    resume = options("Which book would you pick from your shelf to continue?")
    assert TITLE in resume.guidance and "Atlas" not in resume.guidance
    fresh = options("Which unread book on your shelf would you pick?")
    assert "haven't started" in options("Have you read Atlas 1?").reply
    assert "1 of 13" in options("Have you finished Quiet Harbour?").reply
    assert TITLE not in fresh.guidance and "Atlas" in fresh.guidance
    free = options("Which book on your shelf would you pick?")
    assert TITLE in free.guidance and "Atlas" in free.guidance
    assert "copper bird" not in free.guidance
    # Tampered or stale positions cannot establish reading progress.
    story = store.get_item(story.id)
    story.state["last_read_excerpt"] = "A completely different page."
    assert "different page" not in options("What did you think of Quiet Harbour?").guidance
    assert options("Which book would you pick from your shelf to continue?").reply


def test_content_answer_is_bound_to_the_actual_passage():
    from app.core.conversation import passage_answer as evidence

    data = evidence.guidance("Fall", "I was in Porto. We met at six.", 2, 4)
    after = data.removeprefix(evidence.GUIDE)

    def answer(value, source=after):
        return evidence.read(source, "Where did she go in Fall?", lambda _: value)

    result = {"evidence": "direct", "line": 1}
    assert "“I was in Porto.”" in answer(result)
    assert answer(result, "") == evidence.OPEN
    for invalid in (None, {}, {**result, "evidence": "hint"}, {**result, "line": True},
                    {**result, "line": 0}, {**result, "line": 3}, {**result, "line": "1"}):
        assert answer(invalid) == evidence.OPEN


def test_content_explanation_needs_both_sides_in_one_sentence():
    from app.core.conversation import passage_answer as evidence

    data = evidence.guidance("Fall", "Jules nodded. The gust scattered the cards.", 1, 2)
    after = data.removeprefix(evidence.GUIDE)

    def answer(cause):
        return evidence.read(after, "Why were the cards scattered in Fall?", lambda _: {
            "evidence": "direct", "line": 2, "cause": cause, "effect": "cards scattered"})

    assert "gust" in answer("the gust")
    assert answer("Jules nodded") == answer("cards scattered") == evidence.OPEN


def test_content_questions_use_only_the_verified_position_in_a_single_copy(home):
    from app.core.conversation.reference_answer import ReadingAnswer
    from scripts.passage_evidence_replay import ANSWER, CASES, HINT, prepare

    session, db, shelf = home
    world = session._world_store
    ident = prepare(world, "hint", 1)

    def consult(text=CASES[0][2]):
        return reference_answer(text, (), db, "m", "m:test", 8, items=world.list_items)

    for question in (CASES[0][2], 'In the book "Glass Current", who sings?'):
        result = consult(question)
        assert isinstance(result, ReadingAnswer)
        assert HINT in result.guidance and ANSWER not in result.guidance
    for other in ("Who sings in a concert?", "Search online for the singer in Glass Current?",
                  "What is in Glass?", "What happened in Glass Current yesterday?"):
        assert HINT not in consult(other).guidance
    current = world.get_item(ident)
    assert current.state["progress"] == 1
    current = world.advance_library_book(current)
    assert ANSWER in consult().guidance and HINT not in consult().guidance
    edition = current.state["edition"]
    current.state["edition"] = "different"
    assert ANSWER not in consult().guidance
    current.state["edition"] = edition
    world.import_book(dict(book(), title="Glass Current"), shelf)
    assert "Which" in consult().reply and ANSWER not in consult().guidance


def test_failed_index_write_rolls_back_shelf_and_text(home):
    session, db, shelf = home
    store = session._world_store
    conn = store._get_conn()
    with conn:
        conn.execute("CREATE TABLE world_book_search (wrong_column TEXT)")
    import sqlite3

    with pytest.raises(sqlite3.OperationalError):
        store.import_book(book(), shelf)
    assert not store.find_item(TITLE)
    assert not conn.execute("SELECT id FROM world_items WHERE name=?", (TITLE,)).fetchone()
    assert not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name='world_book_pages'").fetchone()
