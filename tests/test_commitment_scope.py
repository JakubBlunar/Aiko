from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.commitment_scope import commitment_current
from app.core.concepts.concept_store import Concept, ConceptEdge, ConceptStore
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.commitment_scope_replay import LABEL, SOURCE, scenario


@pytest.mark.parametrize("case", ["old", "renewed", "other", "wish", "edited",
                                  "withdrawn", "again", "other withdrawal"])
def test_real_selector_keeps_the_separate_routine(tmp_path, case):
    class Vectors:
        def embed(self, text):
            return np.array([1., 0.], dtype=np.float32)

    scenario(tmp_path / "scope.db", case, Vectors())


def test_midnight_and_authority(tmp_path):
    db = ChatDatabase(tmp_path / "clock.db")
    store = ConceptStore(db)
    host = SimpleNamespace(_chat_db=db, _concept_store=store, user_display_name="Robin")
    stamp = datetime(2026, 12, 1, 23, 58, tzinfo=timezone.utc)
    with closing(db._get_conn()), timephrase.scoped_now(lambda: stamp):
        cid = store.add(Concept(label=LABEL, kind="identity", subject="user"))
        c = store.get(cid)
        for key, role, sign in [
            ("other:1", "user", 1), ("replay:1", "assistant", 1),
            ("replay:1", "user", -1), ("replay:noremember", "user", 1),
            ("replay:1", "user", 1),
        ]:
            mid = db.add_message(key, role, SOURCE)
            store.add_edge(ConceptEdge("message", str(mid), "concept", str(cid), "evidence",
                                       polarity=sign))
            expected = (key, role, sign) == ("replay:1", "user", 1)
            assert commitment_current(host, c, "replay") == expected
        stamp += timedelta(minutes=3)
        assert not commitment_current(host, c, "replay")
        for qualifier, expected in (("on", True), ("until", False), ("by", True)):
            c.label = f"Robin plans to play cello {qualifier} 2026-12-02."
            assert commitment_current(host, c, "replay") == expected
        c.label = "Robin promised to play cello on 2026-12-01."
        assert not commitment_current(host, c, "replay")
        c.kind = "boundary"
        assert commitment_current(host, c, "replay")


def test_aiko_renewal_needs_the_original_message_even_through_memory(tmp_path):
    from app.core.memory.memory_store import MemoryStore

    path = tmp_path / "source.db"
    db = ChatDatabase(path)
    store = ConceptStore(db)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        host = SimpleNamespace(_chat_db=db, _concept_store=store, _memory_store=memories)
        msg = db.add_message("replay:1", "assistant", SOURCE)
        note = memories.add("Aiko made a promise.", kind="fact", embedding=np.ones(2),
                            source_message_id=msg, source_session="replay:1")
        cid = store.add(Concept(label="I promised to play cello tonight.", kind="identity",
                                subject="aiko"))
        store.add_edge(ConceptEdge("memory", str(note.id), "concept", str(cid), "evidence"))
        assert commitment_current(host, store.get(cid), "replay")
        db.update_message_content(msg, "I promise to play cello tonight if I finish early.")
        assert not commitment_current(host, store.get(cid), "replay")


@pytest.mark.parametrize("role,session,content,kept", [
    ("user", "replay:a", "I take back my promise to play cello tonight.", False),
    ("user", "replay:a", "I retract my promise to play cello tomorrow.", True),
    ("user", "replay:a", "I withdraw my plan to play cello tonight.", True),
    ("user", "replay:a", "I might withdraw my promise to play cello tonight.", True),
    ("user", "other:a", "I withdraw my promise to play cello tonight.", True),
    ("assistant", "replay:a", "I withdraw my promise to play cello tonight.", True),
])
def test_withdrawal_follows_speaker_day_and_original_order(tmp_path, role, session, content, kept):
    db = ChatDatabase(tmp_path / "order.db")
    store = ConceptStore(db)
    host = SimpleNamespace(_chat_db=db, _concept_store=store, user_display_name="Robin")
    stamp = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    with closing(db._get_conn()), timephrase.scoped_now(lambda: stamp):
        cid = store.add(Concept(label=LABEL, kind="identity", subject="user"))
        first = db.add_message("replay:a", "user", SOURCE)
        later = db.add_message(session, role, content)
        for source, polarity in [(later, -1), (first, 1)]:
            store.add_edge(ConceptEdge("message", str(source), "concept", str(cid), "evidence",
                                       polarity=polarity))
        assert commitment_current(host, store.get(cid), "replay") is kept


def test_commitment_heading_preserves_the_owner():
    from app.core.concepts.commitment_scope import commitment_heading

    assert "Sam" in commitment_heading("user", "Sam")
    assert "Your own" in commitment_heading("aiko", "Sam")
    assert "shared commitment reported by Sam" in commitment_heading("relationship", "Sam")
