from contextlib import closing

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.concept_analogy_replay import seed_episodes
from scripts.group_association_replay import TRIALS, contexts, guidance, scoped_guidance


def test_action_fit_is_separate_from_explicit_history(tmp_path):
    path = tmp_path / "source.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        notes = seed_episodes(db, store)
        before = store._get_conn().total_changes
        for trial in TRIALS:
            note = notes[trial.source]
            arms = contexts(trial, note, store, timephrase.utcnow())
            assert not arms["absent"]
            assert arms["offered"]
            if trial.recall or trial.label in {"score", "silk", "held-out ink"}:
                assert arms["reviewed"] == arms["offered"]
                assert arms["reviewed"] in guidance(arms["reviewed"])
            else:
                assert not arms["reviewed"]
                assert arms["offered"] not in guidance(arms["reviewed"])
            scoped = scoped_guidance(trial, arms["reviewed"])
            assert ("No advice" in scoped) == trial.recall
            assert ("this limit" in scoped) == (trial.label in {
                "silk blocked", "score blocked", "held-out surface",
            })
            if "this limit" in scoped:
                assert any(f.quote in scoped and f.quote in trial.turn and not f.holds
                           for f in trial.facts)
            assert note.use_count == 0
        assert store._get_conn().total_changes == before


def test_explicit_recall_still_requires_current_evidence(tmp_path):
    path = tmp_path / "stale.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        notes = seed_episodes(db, store)
        for trial in TRIALS:
            if trial.recall:
                note = notes[trial.source]
                assert db.update_message_content(note.source_message_id, "I don't recall.")
                assert not any(contexts(trial, note, store, timephrase.utcnow()).values())
                assert "unavailable" in scoped_guidance(trial, "")
