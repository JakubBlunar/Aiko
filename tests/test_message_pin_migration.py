import json
from contextlib import closing
from types import SimpleNamespace

import numpy as np

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_store import RagStore
from app.core.relationship.shared_moments import SharedMomentsStore


def test_v53_pin_copies_reconcile_across_sqlite_memory_and_search(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    rag = RagStore(tmp_path / "index", embedding_model="fixture", vector_dim=4)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        moments = SharedMomentsStore(memory_store=memories, embedder=SimpleNamespace(
            embed=lambda text: np.eye(4)[int(text == "First press run")]))
        memories.attach_rag_store(rag)
        body = "Paper from the old press. " + "x" * 170
        mid = db.add_message("robin:studio", "assistant", "  " + body)
        old = f"I said to Robin: {body[:160]}"

        def pin(caption, *, session="robin:studio"):
            return moments.add(summary=caption, vibe="warm", source_message_ids=[mid],
                               source_session=session, source_message_id=mid).id

        copied, edited, mismatch = pin(old), pin(old), pin(old, session="other")
        partial = pin(old[:-1])
        moments.update(edited, summary="First press run")
        assert old in str(memories.get(edited).metadata["original_content"])
        db.execute_commit("UPDATE schema_version SET version = 53")

    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        migrated = memories.get(copied)
        assert migrated.metadata["what"] == "A message I wrote to Robin"
        assert "old press" not in str(migrated.to_dict())
        assert not migrated.embedding.any()
        authored = memories.get(edited)
        assert authored.metadata["what"] == "First press run"
        assert "old press" not in json.dumps(authored.metadata)
        assert authored.embedding[1] == 1
        assert memories.get(mismatch).metadata["what"] == old
        assert memories.get(partial).metadata["what"] == old[:-1]
        assert memories.migrate_to_rag(rag) == 1
        records = {row["id"]: row for row in rag._memories.to_arrow().to_pylist()}
        assert records[str(copied)]["content"] == migrated.content
        assert not any(records[str(copied)]["vector"])
        assert records[str(edited)]["content"] == authored.content
        assert memories.migrate_to_rag(rag) == 0
