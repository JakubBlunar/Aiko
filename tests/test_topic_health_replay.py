"""Clock and failure replays paired with the local topic worker trial."""
from datetime import timedelta

from app.core.conversation.topic_digest_sources import capture_sources
from app.core.infra import timephrase
from scripts.topic_health_replay import history
from tests.test_topic_digest_worker import _FakeOllama


def test_relevance_is_checked_before_sampling_without_losing_archival_members(tmp_path):
    with history(tmp_path / "paper.db", _FakeOllama(), "fake") as (worker, cluster, store, _):
        assert len(capture_sources(cluster, store).rows) == 4
        packet = worker._sources(cluster)
        assert len(packet.rows) == 3 and cluster.representative_id not in packet.ids
        assert all(store.get(i).tier == "archive" for i in packet.ids)
        assert "campsite" not in worker._snippets_block(cluster)
        yesterday = timephrase.utcnow() - timedelta(days=2)
        earlier = capture_sources(cluster, store, digest_at=yesterday)
        assert earlier.fingerprint != packet.fingerprint


def test_expired_evidence_cannot_drive_idle_demand(tmp_path):
    client = _FakeOllama()
    with history(tmp_path / "thin.db", client, "fake", 2) as (worker, _, _, _):
        assert worker.run()["written"] == client.calls == 0
        now = timephrase.utcnow()
        assert worker.demand(now=now, last_run_at=now).pressure == 0
