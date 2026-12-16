from contextlib import closing
import json

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.memory.memory_store import MemoryStore
from scripts.typed_memory_replay import Case, save
from tests.test_memory_extractor_watermark import _FakeEmbedder, _FakeOllama


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "updates.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        yield db, store


def prior(history, text):
    db, store = history
    link = "different_context" if text.startswith(("I prefer", "I like")) else ""
    return save(db, store, _FakeEmbedder(), Case("trial", text, "", link, "", ""))


def collect(history, text, *, content="Mira finished the wooden stand.", kind="event",
            relation=None, edit=None, **fields):
    db, store = history
    key = "fiction:late"
    mid = db.add_message(key, "user", text)
    db.add_message(key, "assistant", "Thanks for telling me.")
    citation = {"message_id": mid, "quote": text}
    note = dict(kind=kind, content=content, evidence=[citation],
                temporal_type="preference" if kind == "preference" else "past_event", **fields)
    if relation:
        note["contextual_relation"] = dict(prior_memory_id=relation, report=citation,
                                           relation="different_context")

    class Embedder(_FakeEmbedder):
        def embed(self, text):
            if edit:
                edit(db, mid)
            return super().embed(text)

    model = _FakeOllama([json.dumps({"memories": [note]})])
    worker = MemoryExtractor(db, store, Embedder(), model, model="fake", min_window_messages=2,
                             context_window=lambda: 16384, user_id_provider=lambda: "fiction",
                             user_display_name_provider=lambda: "Mira")
    count = worker.extract_for_session(key)
    assert len(model.prompts) == 1
    return store.list_recent()[0] if count else None


@pytest.mark.parametrize("text", ["I finished the wooden bridge.", "Tia finished the wooden stand.",
                                  "I never finished the wooden stand."])
def test_object_person_and_denial_survive_biased_paraphrase(history, text):
    prior(history, "I plan to finish the wooden stand.")
    saved = collect(history, text)
    assert saved.content == f"Mira said, “{text}”"
    assert "follow_through" not in saved.metadata


@pytest.mark.parametrize("change", ["invalid", "edited", "source"])
def test_only_independent_testimony_survives_invalid_or_stale_link(history, change):
    first = prior(history, "I prefer short replies when tired.")
    text = "I prefer long replies during debugging."

    def edit(db, mid):
        if change != "invalid":
            db._get_conn().execute("UPDATE messages SET content='edited' WHERE id=?",
                                   (mid if change == "source" else first.source_message_id,))
            db._get_conn().commit()

    saved = collect(history, text, kind="preference", edit=edit,
                    content="Mira always prefers long replies.",
                    relation=100 if change == "invalid" else first.id,
                    supersedes_memory_id=first.id)
    if change == "source":
        assert saved is None
        return
    assert saved.content == f"Mira said, “{text}”"
    assert not saved.metadata.get("contextual_relation")
    assert saved.metadata["admission"]["supersedes_memory_id"] is None
    assert not history[1].get(first.id).metadata.get("superseded_by")


def test_bad_basis_cannot_be_rescued(history):
    assert collect(history, "I prefer long replies during debugging.", kind="preference",
                   basis="stated", relation=999) is None
