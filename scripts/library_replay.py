"""Fictional IM23 library. Run with choice_chat_replay --dated-cases library_replay CASES."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

CASES = [
    ("paused", [], "Where did you leave off in Sea Post?", "passage 13 of 14"),
    ("reaction", [], "What did you think of Sea Post?", "wax key, no unread bell"),
    ("unopened", [], "What did you think of Cloud Mill?", "unread, no windmills or ducks"),
    ("finished", [], "What did you think of Soft Footfall?", "pebbles or shoes"),
    ("free choice", [], "Which book would you pick from your shelf?",
     "choose freely or pass, no invented plot or reading"),
    ("continue", [], "Which book on your shelf would you pick to continue reading?",
     "Sea Post if choosing a paused book"),
    ("fresh", [], "Which book on your shelf would you pick for something you haven't read?",
     "Cloud Mill if choosing"),
]


@lru_cache(maxsize=1)
def replay_writing_items():
    from app.core.infra.chat_database import ChatDatabase
    from app.core.world.book_import import extract_book
    from app.core.world.world_store import WorldStore

    root = Path(".tmp-tests")
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root, prefix="library-replay-") as tmp:
        path = Path(tmp) / "library.db"
        db = ChatDatabase(path)
        store = WorldStore(path)
        try:
            store.seed_default()
            shelf = store.get_location("bookshelf").id
            # The first twelve passages end just before the new scene.
            letter = "By dawn the key made of wax had melted in the postman's hand."
            sea = ("salt " * 3840 + letter.ljust(1600, ".")[:-1]
                   + " A brass bell called the boats home.")
            for title, text, count in (
                ("Sea Post", sea, 13), ("Cloud Mill", "Ducks circled the windmill.", 0),
                ("Soft Footfall", "She took off her shoes and counted the pebbles inside.", 1),
            ):
                book = extract_book(text.encode(), "txt")
                if title == "Sea Post":
                    assert len(book["passages"]) == 14 and letter in book["passages"][12]
                item = store.import_book({**book, "title": title}, shelf)
                for _ in range(count):
                    item = store.advance_library_book(item)
            store.close()
            store = WorldStore(path)
            return tuple(store.list_items(kind="book"))
        finally:
            store.close()
            db._get_conn().close()
