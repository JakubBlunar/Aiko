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


def test_partial_draft_or_expiry_during_embedding_cannot_replace_a_summary(tmp_path):
    from unittest.mock import Mock, patch

    client = _FakeOllama("Mira painted a moth on the lantern.")
    with history(tmp_path / "draft.db", client, "fake") as (worker, cluster, store, _):
        sources = worker._sources(cluster)
        clean = worker._call_llm(sources)
        assert clean
        broken = dict(clean, claims=[*clean["claims"], dict(clean["claims"][0], source_ids=[999])])
        embed = Mock(wraps=worker._embedder.embed)
        worker._embedder.embed = embed
        with patch.object(worker, "_call_llm", return_value=broken):
            assert worker.run()["written"] == 0
            assert not embed.called
        assert worker._write_digest(cluster, clean["text"], None, sources=sources,
                                    summary_receipt=clean)
        before = timephrase.utcnow()
        worker._clock = lambda: before
        clean["valid_until"] = (before + timedelta(seconds=1)).isoformat()

        def advance(words):
            worker._clock = lambda: before + timedelta(seconds=2)
            return embed(words)

        worker._embedder.embed = advance
        assert not worker._write_digest(cluster, clean["text"], None, sources=sources,
                                        summary_receipt=clean)
        assert embed.call_count == 2


def test_repeated_bad_drafts_back_off_across_restart_and_new_evidence_resets(tmp_path):
    from unittest.mock import patch
    from app.core.conversation.topic_digest_worker import TopicDigestWorker

    client = _FakeOllama("Mira painted a moth on the lantern.")
    now = timephrase.utcnow()
    with history(tmp_path / "retry.db", client, "fake") as (worker, cluster, store, kwargs):
        for count, intervals in enumerate((1, 2, 4, 8, 8), 1):
            worker = TopicDigestWorker(**kwargs, clock=lambda now=now: now)
            with patch.object(client, "chat_stream", return_value=iter(['{"claims":'])):
                result = worker.run()
            assert result["failures"] == {"incomplete_json": 1}
            cache = worker._read_cache(cluster.representative_id)
            assert cache["retry_count"] == count
            assert cache["retry_reason"] == "incomplete_json"
            deadline = now + timedelta(seconds=worker.interval_seconds * intervals)
            assert timephrase.parse_iso(cache["retry_at"]) == deadline
            assert not worker.run()["failures"] and not client.calls
            if count < 5:
                now = deadline
        store.update(cluster.member_ids[-1], content="Mira used the lantern at dusk.")
        assert worker.run()["written"] == 1
        assert "retry_count" not in worker._read_cache(cluster.representative_id)


def test_refused_claim_and_empty_result_are_different(tmp_path):
    from unittest.mock import patch

    client = _FakeOllama()
    for i, (raw, expected) in enumerate((("", "empty"), ('{"claims":[]}', "rejected_claims"))):
        with history(tmp_path / f"{i}.db", client, "fake") as (worker, _, _, _):
            with patch.object(client, "chat_stream", return_value=iter([raw])):
                assert worker.run()["failures"] == {expected: 1}
