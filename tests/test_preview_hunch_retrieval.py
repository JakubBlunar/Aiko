from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.diagnostic_return_replay import Host
from scripts.preview_hunch_replay import NOW, OLD, QUESTION
from scripts.preview_hunch_retrieval import indexed_history, seed_history


@pytest.mark.parametrize("prior", [True, False])
def test_archived_incident_only_surfaces_when_present(tmp_path, prior):
    def embed(text):
        return np.array([1, 0] if "poster" in text else [0, 1], dtype=np.float32)

    embedder = SimpleNamespace(embed=embed)
    path = tmp_path / "chat.db"
    host = Host()
    host._chat_db = db = ChatDatabase(path)
    host._conversation_situation_store = None
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        spring = NOW - timedelta(days=60)
        with timephrase.scoped_now(lambda: spring):
            seed_history(db, memories, embedder, OLD if prior else None, spring)
        with (timephrase.scoped_now(lambda: NOW),
              indexed_history(tmp_path / "index", host, memories, embedder)):
            context = host.build_relevant_context(user_text=QUESTION, recent_turns=[],
                                                  session_key=host.session_key, budget_tokens=600)
            assert (OLD in context.text) == prior
            assert "studio lights" not in context.text
