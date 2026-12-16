"""Source reports follow real merges without copying an edited explanation."""
from contextlib import closing
import json

import pytest

from app.core.concepts.concept_learning_event_store import ConceptLearningEventStore
from app.core.concepts.concept_store import ConceptStore
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session.understanding_reads_mixin import UnderstandingReadsMixin
from app.llm.tools.builtins import RecallSelfHistoryTool
from scripts.returning_preference_replay import CASES, seed


@pytest.mark.parametrize("merge", [False, True])
@pytest.mark.parametrize("change", ["kept", "edited", "other", "removed", "superseded"])
def test_historical_statements_follow_their_sources(tmp_path, merge, change):
    path = tmp_path / "history.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        current, former = seed(path, db, CASES[1], merge)
    host = UnderstandingReadsMixin()
    host._chat_db = db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        host._memory_store = memories
        host._concept_store = ConceptStore(db)
        host._concept_store.load_all()
        host._concept_learning_store = ConceptLearningEventStore(db)
        host._user_id = "elsewhere" if change == "other" else "fiction"
        note = next(m for m in memories.list_recent() if "noisy" in m.content)
        if change == "edited":
            assert db.update_message_content(note.source_message_id, "I have no idea.")
        elif change == "removed":
            memories.delete(note.id)
        elif change == "superseded":
            memories.update(note.id, metadata={"superseded_by": 500}, metadata_merge=True)
        args = {"concept_id": former, "limit": 4}
        tool = RecallSelfHistoryTool(None, host.understanding_history)
        result = json.loads(tool.run(args))
        assert args == {"concept_id": former, "limit": 4}
        item = result["eras"][0]["entries"][0]
        assert "aiko_said" in result["reply_guidance"]
        if change == "kept":
            first, loss, return_ = item["changes"]
            assert loss["aiko_said"] == CASES[1][3]
            assert first["cause"] == return_["cause"] == "not established by this statement"
            assert "cause" not in loss
        assert item["concept_id"] == current
        assert item["change"] == "revived"
        assert [c["shape"] for c in item["changes"]] == ["emergence", "loss", "revival"]
        assert [c["id"] for c in item["changes"]] == item["learning_event_ids"]
        assert ("noisy" in json.dumps(result)) == (change == "kept")
        if change == "other":
            assert all("aiko_said" not in c for c in item["changes"])
