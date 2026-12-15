from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from app.core.world.book_import import _palm_record, preview
from app.core.world.reading_privacy import protect_reading
from app.core.world.room_evolution import available_book_step


def package(entries):
    with BytesIO() as data:
        with ZipFile(data, "w") as archive:
            for name, value in entries.items():
                archive.writestr(name, value)
        return data.getvalue()


def epub(**extra):
    return package({
        "META-INF/container.xml": '<container><rootfile full-path="src/b.opf"/></container>',
        "src/b.opf": """<package xmlns="urn:book">
        <metadata><title>Winter's Graph</title><creator>Yuki Rose</creator></metadata>
        <manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>
        <item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest>
        <spine><itemref idref="b"/><itemref idref="a"/></spine></package>""",
        "src/a.xhtml": "<p>And a sparrow landed.</p>",
        "src/b.xhtml": "<head>discard</head><script>discard</script><p>A clock stopped.</p>",
        **extra,
    })


def test_spine_order_and_reading_receipt():
    result = preview(epub(), "epub")
    assert result["passages"] == ["A clock stopped.\nAnd a sparrow landed."]
    assert result["author"] == "Yuki Rose"
    assert result["title"] == "Winter's Graph"
    assert available_book_step({"title": result["title"]}) is None
    state, _, _, finished = available_book_step({
        "chapters": result["passages"], "private_reading": True, "title": result["title"],
    })
    assert state["last_read_excerpt"] == result["passages"][0]
    assert state["private_reading"] and finished == result["title"]
    assert available_book_step(state) is None


def test_docx_and_bounded_selection():
    doc = package({"word/document.xml": "<d><p><t>Hello</t><t>!</t></p></d>"})
    assert preview(doc, "docx")["passages"] == ["Hello!"]
    raw = b"abc " * 5200
    start, end = preview(raw, "txt"), preview(raw, "txt", 12)
    assert len(start["passages"]) == 12 and len(end["passages"]) == 1
    assert start["edition"] == end["edition"]
    with pytest.raises(ValueError):
        preview(raw, "txt", 13)
    with pytest.raises(ValueError):
        preview(epub(**{"META-INF/encryption.xml": "<protected/>"}), "epub")


def mobi(compression, encrypted=0):
    data = bytearray(94 + 112)
    data[60:68] = b"BOOKMOBI"
    data[77] = 2
    data[81] = 94
    data[89] = len(data)
    data[95] = compression
    data[101] = 5
    data[103] = 1
    data[107] = encrypted
    data[110:114] = b"MOBI"
    data[125] = 0  # UTF-8 below
    data[124:126] = (65001).to_bytes(2, "big")
    data[133] = 6
    return bytes(data) + b"Hello"


def test_plain_and_palmdoc_mobi():
    for method in (1, 2):
        assert preview(mobi(method), "mobi")["passages"] == ["Hello"]
    assert _palm_record(b"abc\x80\x18") == b"abcabc"
    for raw in (mobi(2, 1), mobi(4), b"bad"):
        with pytest.raises(ValueError):
            preview(raw, "mobi")


def test_no_search_on_private_book_terms_or_copied_text():
    provider = Mock()
    provider.search.return_value = []
    session = SimpleNamespace(_world_store=Mock())
    state = {"private_reading": True, "title": "The Paper Forest",
             "author": "Emily Winton", "chapters": ["The towers ring twelve times."]}
    session._world_store.list_items.return_value = [SimpleNamespace(state=state, name="Reading")]
    guarded = protect_reading(provider, session)
    for query in ("the paper forest", "Winton biography", "towers, ring twelve",
                  "forest publishing year"):
        with pytest.raises(ValueError, match="privacy"):
            guarded.search(query, 3)
    provider.search.assert_not_called()
    guarded.search("historical spring clocks", 2)
    provider.search.assert_called_once_with("historical spring clocks", 2)
    session._world_store.list_items.side_effect = RuntimeError()
    with pytest.raises(ValueError, match="privacy"):
        guarded.search("clock types", 1)
    session._world_store = None
    with pytest.raises(ValueError, match="unavailable"):
        guarded.search("clock types", 1)
    assert provider.search.call_count == 1


def test_preview_to_shelf_inspection_idle_read_and_reopen(tmp_path):
    import json

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.core.infra.chat_database import ChatDatabase
    from app.core.session.world_mixin import WorldMixin
    from app.core.world.idle_activity_worker import IdleAwayActivityWorker
    from app.core.world.world_store import WorldStore
    from app.llm.tools.world import InspectItemTool, _format_item
    from app.web.rest.memory_world_routes import register

    path = tmp_path / "reading.db"
    db = ChatDatabase(path)
    store = WorldStore(path)
    try:
        store.seed_default()
        session = WorldMixin()
        session._world_store = store
        session._notify_world = Mock()
        app = FastAPI()
        register(app, session, Mock(), Mock(), Mock())
        before = len(store.list_items())
        with TestClient(app) as client:
            url = "/api/world/book-preview/epub"
            assert client.post(url, content=b"broken").status_code == 422
            response = client.post(url, content=epub())
            assert response.headers["cache-control"] == "no-store"
            data = response.json()
            assert len(store.list_items()) == before
            state = {"chapters": data["passages"], "private_reading": True,
                     "author": data["author"], "title": data["title"], "progress": 0,
                     "edition": data["edition"], "text_unit": "passage"}
            payload = {"name": data["title"], "kind": "book", "state": state,
                       "location_id": store.get_location("bookshelf").id}
            item = client.post("/api/world/items", json=payload).json()["item"]
        info = json.loads(InspectItemTool(session).run({"item": item["name"]}))
        assert info["reading"]["text"] == data["passages"][0]
        assert "Private" in info["reference"]
        assert store.get_item(item["id"]).state["progress"] == 0
        worker = IdleAwayActivityWorker(
            world_store=store, kv_get=db.kv_get, kv_set=db.kv_set,
            user_display_name_provider=lambda: "Mira", enabled_provider=lambda: True,
            notify=None, ollama=None, model=None, cooldown_seconds=0,
        )
        book = store.get_item(item["id"])
        other = SimpleNamespace(id=book.id + 1, name=book.name, kind="book",
                                slug="selection", state=state)
        assert worker._resolve_named_effect(book.name, [book, other]) is None
        found = worker._resolve_named_effect(f"{book.name} #{other.id}", [book, other])
        assert found.item_id == other.id
        worker.force_activity("read_book")
        assert worker.run()["item_effect"]["finished"] == data["title"]
        store.close()
        store = WorldStore(path)
        saved = store.get_item(item["id"])
        assert saved.state["progress"] == 1
        assert saved.state["last_read_excerpt"] == data["passages"][0]
        assert "sparrow" not in json.dumps(_format_item(saved))
    finally:
        store.close()


def test_private_search_boundary_survives_provider_reconfiguration(monkeypatch):
    from app.core.session import search_provider_mixin as mixin
    from app.llm.tools.base import ToolError
    from app.llm.tools.web_search_brain import BrainWebSearchTool

    session = mixin.SearchProviderMixin()
    session._settings = SimpleNamespace(search=None)
    session._world_store = Mock()
    session._world_store.list_items.return_value = [SimpleNamespace(
        state={"private_reading": True, "chapters": ["The towers ring twelve times."]},
        name="The Paper Forest")]
    session._hydrate_search_key = Mock()
    session._account_usage = Mock()
    provider = Mock()
    provider.search.return_value = []
    for factory in ("build_search_provider", "build_brain_search_provider"):
        monkeypatch.setattr(mixin, factory, Mock(return_value=provider))
    brain = session._register_brain_search_consumer(
        BrainWebSearchTool(session._get_brain_search_provider()))
    for _ in range(2):
        with pytest.raises(ToolError, match="privacy filter blocked"):
            brain.run({"query": "The Paper Forest publication history"})
        with pytest.raises(ValueError, match="privacy"):
            session._get_search_provider().search("towers ring twelve", 2)
        session._rebuild_search_provider()
    provider.search.assert_not_called()
    brain.run({"query": "historical spring clocks"})
    assert provider.search.call_count == 1
