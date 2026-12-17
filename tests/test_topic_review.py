"""No self-votes, no silent reassignment and no double votes for one utterance."""
import sqlite3

import numpy as np

from scripts.review_topic_health import placements
from scripts.topic_placement_replay import replay


def test_persisted_placement_pair(tmp_path):
    def embed(text):
        return np.array([1., 0.] if "cello" in text else [0., 1.], dtype=np.float32)

    replay(tmp_path / "example.db", embed)


def test_same_message_is_one_vote_and_a_singleton_has_no_centroid():
    with sqlite3.connect(":memory:") as db:
        db.execute("create table memories(id, source_message_id, embedding, created_at)")
        db.execute("create table memory_topic_assignments(memory_id, cluster_id)")
        for mid, source in enumerate((5, 5, 7, 7), 1):
            vector = np.array([1., 0.], dtype=np.float32).tobytes()
            db.execute("insert into memories values(?,?,?,?)", (mid, source, vector, mid))
            db.execute("insert into memory_topic_assignments values(?,?)",
                       (mid, 1 if mid < 4 else 2))
        result = placements(db, 1)[0]
        assert result["centroid"] is None and not result["disagreement"]
        assert len(result["nearest"]) == 1
