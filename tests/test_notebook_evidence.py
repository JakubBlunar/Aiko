"""An existing notebook entry can gain a source but cannot borrow a nearby one."""
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.inline_memory import capture_inline_memories
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore
from app.core.memory.observation_receipts import receipt_sources_current
from app.core.rag.recall_semantics import recall_context


@pytest.mark.parametrize("difference", [
    "none", "narrow", "speaker", "later", "edited", "other", "quoted",
    "quoted_narrow", "quoted_wrong", "quoted_edited",
])
def test_collector_duplicate_must_establish_the_whole_uncited_note(tmp_path, difference):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    vector = np.ones(3)
    phrase = "I prefer striped paper."
    name = "Robin" if difference != "speaker" else "Sam"
    original = f"{name} prefers striped paper."
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        mid = db.add_message("s", "user", phrase if not difference.endswith("narrow")
                             else "I prefer striped paper only for crafts.")
        aid = db.add_message("s", "assistant", "Okay.")
        capture_inline_memories(
            "[[remember:" + original + "]]", db=db, store=store, session_key="s",
            assistant_message_id=aid, salience=.6, user_name_provider=lambda: "Robin",
            embedder=SimpleNamespace(embed=lambda _: vector))
        old, = store.list_recent()
        old_id = old.id
        assert "Unverified notebook" in recall_context(old)
        assert old.source_message_id is None
        if difference == "later":
            mid = db.add_message("s", "user", phrase)
        row = db.get_message_row(mid)
        quoted = difference.startswith("quoted")
        content = f'Robin said, “{row.content}”' if quoted else original
        if difference == "quoted_wrong":
            content = 'Robin said, “I prefer plain paper.”'
        temporal = "preference" if quoted else "durable"
        proposal = dict(content=content, kind="preference", basis="reported",
                        temporal_type=temporal, evidence=[dict(message_id=mid, quote=row.content)])
        _, decision = admit_source_note(proposal, [row], session_key="s",
                                        writer="extractor", user_name="Robin")
        assert decision.accepted
        decision.metadata["admission"]["subject_name"] = "Robin"
        if difference == "quoted_edited":
            db.update_message_content(mid, "I changed my mind.")
        elif difference == "edited":
            db.delete_message_rows("s", [mid])
        store.add(content, "preference", -vector if quoted else vector, metadata=decision.metadata,
                  temporal_type=temporal,
                  source_session="s" if difference != "other" else "other",
                  source_message_id=mid, tier="scratchpad", provenance="inferred")
    with closing(MemoryStore(path)) as reopened:
        kept = reopened.get(old_id)
        assert kept.content == original and kept.provenance == "inferred"
        assert kept.tier == "scratchpad" and kept.confidence == .5
        if difference in {"none", "quoted"}:
            assert "Unverified notebook" not in recall_context(kept)
            assert reopened.count() == 1 and kept.source_message_id == mid
            assert receipt_sources_current(kept.metadata["claim_fidelity"], reopened)
            assert kept.metadata["admission"]["source_message_ids"] == [mid]
        else:
            assert kept.source_message_id is None and not kept.metadata.get("claim_fidelity")
            if difference == "narrow" or quoted:
                assert reopened.count() == 2
