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


def test_read_only_review_separates_mapping_from_support_and_counts(tmp_path):
    import json
    from scripts.topic_health_replay import inspect_snapshot
    from app.core.memory.pattern_accounting import PREFIX

    path = tmp_path / "report.db"
    client = _FakeOllama("Mira painted a moth on the lantern.")
    with history(path, client, "fake") as (worker, cluster, store, kwargs):
        assert worker.run()["written"] == 1
        kwargs["kv_set"](PREFIX + "fiction", json.dumps({
            "links_plans_absent": 2, "irrelevant": 13,
        }))
        kwargs["kv_set"]("aiko.topic_label.1", json.dumps({"user_pinned": True}))
        report = inspect_snapshot(path)
        assert report["digest_coverage"] == {"full": 1}
        assert report["assignment"]["assigned"] == 4
        assert report["labels"] == {"pinned": 1}
        assert report["groups"]["collector"] == {"plans_absent": 2}
        assert report["digest_inputs"]["alternative_sources"] == 1
        assert "lantern" not in json.dumps(report).lower()
        assert "fiction" not in json.dumps(report)
        for mid in cluster.member_ids:
            store.update(mid, relevance_until="2001-01-01T00:00:00Z")
        report = inspect_snapshot(path)
        assert report["digest_coverage"] == {"unusable": 1}
        assert report["check_topics"] == [1]
        assert report["digest_inputs"]["thin_after_filtering"] == 1
        kwargs["kv_set"]("aiko.topic_digest_map", '{"1": 999}')
        assert inspect_snapshot(path)["digest_coverage"] == {"missing": 1}


def test_read_only_review_counts_only_current_failures(tmp_path):
    from unittest.mock import patch
    from scripts.topic_health_replay import inspect_snapshot

    path = tmp_path / "counts.db"
    client = _FakeOllama()
    with history(path, client, "fake") as (worker, cluster, store, _):
        with patch.object(client, "chat_stream", return_value=iter(['{"claims":'])):
            worker.run()
        report = inspect_snapshot(path)
        assert report["retries"] == {"incomplete_json": 1}
        assert report["digest_inputs"]["cooling"] == 1
        store.update(cluster.member_ids[-1], content="Mira used the lantern at dusk.")
        assert not inspect_snapshot(path)["retries"]


def test_cli_counts_partial_digest_and_only_measured_shadow_deltas(tmp_path, monkeypatch, capsys):
    import json
    from scripts.review_topic_health import main

    path = tmp_path / "partial.db"
    client = _FakeOllama("Mira painted a moth on the lantern.")
    with history(path, client, "fake") as (worker, _, store, kwargs):
        assert worker.run()["written"] == 1
        row = store.get(worker.digest_for_cluster(1))
        receipt = row.metadata["summary_claims"]
        claim = receipt["claims"][0]
        missing = dict(claim, source_ids=[999], text="A separate note was lost.")
        receipt = dict(receipt, claims=[claim, missing])
        store.update(row.id, metadata={"summary_claims": receipt}, metadata_merge=True)
        db = kwargs["kv_set"].__self__
        for group in ({"version": 1, "status": "incomplete"},
                      {"version": 2, "status": "would_add", "live_linked": 1,
                       "candidate_kind": "shared_experience", "linked_delta": 1}):
            uid = db.add_message("fiction:chat", "user", "A private question.")
            aid = db.add_message("fiction:chat", "assistant", "A private reply.")
            with db._get_conn() as conn:
                conn.execute("INSERT INTO concept_selection_shadow VALUES(?,?,?)",
                             (aid, uid, json.dumps({"memory_groups": group})))
        monkeypatch.setattr("sys.argv", ["review", "--db", str(path), "--digest-minimum", "3"])
        main()
        output = capsys.readouterr().out
        report = json.loads(output)
        assert report["digest_coverage"] == {"partial": 1}
        groups = report["groups"]
        assert groups["comparisons_v2"] == groups["live_linked"] == groups["linked_delta"] == 1
        assert groups["shadow_outcomes"] == {"incomplete": 1, "would_add": 1}
        assert groups["changes_by_kind"] == {"shared_experience": 1}
        assert "private" not in output and "lantern" not in output
