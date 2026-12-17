"""An explicit revision can update the right note without inventing a historical source."""
from contextlib import closing

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.explicit_revision import prepare_revisions, retire_prior
from app.core.memory.memory_relations import reference_revision
from app.core.memory.memory_store import MemoryStore
from app.core.memory.observation_receipts import earlier_observation_current
from app.core.memory.memory_admission import admit_source_note


@pytest.mark.parametrize("difference", [
    "match", "other", "maybe", "pinned", "wrong_owner", "stale", "withdraw", "late_edit",
    "paraphrase", "qualified",
])
def test_affirmative_revision_needs_current_prior_and_current_replacement(tmp_path, difference):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    vector = np.ones(3)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        key = "other:session" if difference == "wrong_owner" else "mine:session"
        original = "My regular lesson is at Red Room."
        if difference == "qualified":
            original = "My regular lesson is at Red Room only in autumn."
        mid = db.add_message(key, "user", original)
        phrase = "is located" if difference in {"paraphrase", "qualified"} else "is"
        prior = store.add(f"Sam's regular lesson {phrase} at Red Room.", "fact", vector,
                          source_session=key, source_message_id=mid, pinned=difference == "pinned")
        offered = {prior.id: {"row": prior, "revision": reference_revision(prior)}}
        source = "A correction: my regular lesson moved from Red Room to Green Room."
        if difference == "other":
            source = source.replace("lesson", "class")
        if difference == "maybe":
            source = source.replace("my", "maybe my")
        identifier = db.add_message("mine:s", "user", source)
        rows = [db.get_message_row(identifier)]
        if difference == "withdraw":
            rows.append(db.get_message_row(db.add_message("mine:s", "user", "Ignore that.")))
        if difference == "stale":
            db.update_message_content(mid, "I may take a class there.")
        notes, links = prepare_revisions([], rows, offered, "mine", "Sam", db)
        if difference not in {"match", "late_edit", "paraphrase"}:
            assert not notes and not links
            return
        note, = notes
        item, result = admit_source_note(note, rows, session_key="mine:s", writer="extractor",
                                         user_name="Sam")
        assert result.accepted and item["content"] == "Sam's regular lesson is at Green Room."
        updated = store.add(item["content"], "fact", vector, metadata=result.metadata,
                            source_session="mine:s", source_message_id=identifier, skip_dedupe=True)
        if difference == "late_edit":
            db.update_message_content(identifier, "I may take a class there.")
        retire_prior(store, updated, links[item["content"]])
        old = store.get(prior.id)
        assert bool(old.metadata.get("superseded_by")) == (difference != "late_edit")
        assert earlier_observation_current(updated, store) == (difference != "late_edit")
