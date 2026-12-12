from contextlib import closing
from threading import RLock
from types import MethodType

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.infra.conversation_erasure import clean_vectors
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_store import RagStore
from app.core.session.web_facade_mixin import WebFacadeMixin
from tests.test_web_server_presence_activity import _build_client


@pytest.mark.parametrize("enabled", [False, True])
def test_turn_output_log_mode_keeps_the_tag_summary(monkeypatch, caplog, enabled):
    from app.core.infra import crash_logging
    from app.core.session.turn_runner import log_turn_output

    monkeypatch.setattr(crash_logging, "private_text_enabled", enabled)
    with caplog.at_level("INFO", logger="app.turn_runner"):
        for grounded in (True, False):
            log_turn_output("Fictional moon [[reaction:happy]]", grounded=grounded)
    assert caplog.text.count("llm tags: reaction=Y") == 2
    assert ("Fictional moon" in caplog.text) == enabled


@pytest.mark.parametrize(("memories", "diary"), [(False, False), (True, False), (False, True)])
def test_export_and_erase_via_normal_routes(tmp_path, memories, diary):
    client, session = _build_client()
    db = ChatDatabase(tmp_path / "chat.db")
    session._chat_db = db
    session._session_transition_lock = RLock()
    session.session_key = "alice:another"
    for method in ("export_chat_transcript", "erase_stored_chat", "_check_history_idle"):
        setattr(session, method, MethodType(getattr(WebFacadeMixin, method), session))
    source = "alice:story"
    mid = db.add_message(source, "user", "There was a paper moon.")
    other = db.add_message(session.session_key, "user", "Another conversation.")
    rag = RagStore(tmp_path / "rag", embedding_model="fixture", vector_dim=2)
    session._rag_store = rag
    for key, message in [(source, mid), (session.session_key, other)]:
        rag.add_message(session_id=key, message_id=message, role="user", content="paper moon",
                        embedding=[1, 0])
    with closing(MemoryStore(db._db_path)) as store:
        session._memory_store = store
        store.attach_rag_store(rag)
        vector = np.array([1., 0.])
        fact = store.add("Paper moon", "fact", vector, source_message_id=mid, skip_dedupe=True)
        page = store.add("A journal page", "diary", vector, skip_dedupe=True,
                         metadata={"reflective_derivation": {"message_sources": [
                             {"message_id": mid, "session_id": source}]}})
        uncited = store.add("An unrelated observation", "fact", vector, source_session=source,
                            skip_dedupe=True)
        route = "/api/sessions/" + source
        rows = client.get(route + "/export").json()
        assert rows == [{"content": "There was a paper moon.", "role": "user",
                         "created_at": db.get_message_row(mid).created_at}]
        assert client.delete(route, params={"active_only": True}).status_code == 409
        assert db.get_message_row(mid)
        result = client.delete(route, params={"memories": memories, "diary": diary})
        assert result.status_code == 200 and result.json()["deleted"] == source
        assert not db.get_message_row(mid) and db.get_message_row(other)
        assert not rag.has_message(source, mid) and rag.has_message(session.session_key, other)
        assert (store.get(fact.id) is None) == memories
        assert (store.get(page.id) is None) == diary
        assert store.get(uncited.id)
        assert client.delete(route).status_code == 200
    db._get_conn().close()


def test_delayed_cleanup_preserves_new_messages_in_reused_chat(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    session = "sample:again"
    old = db.add_message(session, "user", "before")
    db.clear_messages(session)
    new = db.add_message(session, "user", "after")
    rag = RagStore(tmp_path / "rag", embedding_model="fixture", vector_dim=2)
    for mid in (old, new):
        rag.add_message(session_id=session, message_id=mid, role="user", content="row",
                        embedding=[1, 0])
    clean_vectors(db, rag)
    assert not rag.has_message(session, old) and rag.has_message(session, new)
    assert db.execute_fetchall("SELECT * FROM erased_vectors") == []
    db._get_conn().close()
