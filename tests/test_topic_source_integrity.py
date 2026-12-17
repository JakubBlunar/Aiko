"""Topic organization must follow current source rows, not obsolete sizes/vectors."""
import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.conversation.topic_cluster_store import TopicClusterStore
from app.core.conversation.topic_graph import TopicGraph
from app.core.conversation.topic_digest_sources import capture_sources, current_digest_text
from app.core.infra import timephrase
from tests.test_topic_digest_worker import _worker, _FakeOllama, _agent_settings
from app.core.conversation.topic_label_worker import ClusterLabelWorker
from tests.test_topic_label_worker import _FakeOllama as LabelModel
from tests.test_topic_label_worker import _agent_settings as label_settings


@pytest.fixture
def setup(tmp_path):
    db = ChatDatabase(tmp_path / "topics.db")
    store = MemoryStore(tmp_path / "topics.db")
    for mid in range(6):
        store.add(f"A specific observation {mid}", "fact",
                  np.array([1., 0.] if mid < 3 else [0., 1.], dtype=np.float32),
                  skip_dedupe=True, salience=.9 if mid == 0 else .5)
    graph = TopicGraph(store, similarity=.7, min_cluster_size=2,
                       cluster_store=TopicClusterStore(db))
    graph.rebuild()
    store.add_memory_listener(graph.on_memory_added)
    store.add_update_listener(graph.on_memory_updated)
    store.add_delete_listener(graph.on_memory_deleted)
    yield db, store, graph
    store.close()


def _account_rows(*items):
    rows = {}
    for mid, (words, source) in enumerate(items, start=1):
        meta = {"source_message_ids": [71, 72, 73],
                "admission": {"source_message_ids": source}}
        rows[mid] = SimpleNamespace(id=mid, content=words, kind="fact", metadata=meta,
                                    source_session="fiction")
    return SimpleNamespace(member_ids=list(rows), representative_id=1), rows


def test_topic_budget_prefers_other_accounts_and_backfills_details():
    cluster, rows = _account_rows(("Initial estimate", [71]), ("Another detail", [71]),
                                  ("Revised estimate", [72]))
    store = SimpleNamespace(get=rows.get)
    full = capture_sources(cluster, store)
    assert full.ids == [1, 2, 3]
    assert capture_sources(cluster, store, limit=0).ids == []
    short = capture_sources(cluster, store, limit=2)
    assert short.ids == [1, 3]
    assert short.fingerprint != full.fingerprint
    assert short == capture_sources(cluster, store, limit=2)
    rows[2].content = "Initial estimate"
    assert capture_sources(cluster, store).ids == [1, 3]
    assert capture_sources(cluster, store).member_count == 3


def test_repeat_wording_across_messages_can_still_fill_available_space():
    cluster, rows = _account_rows(("First account", [71]), ("First account", [72]),
                                  ("A correction", [73]))
    store = SimpleNamespace(get=rows.get)
    assert capture_sources(cluster, store, limit=2).ids == [1, 3]
    assert capture_sources(cluster, store).ids == [1, 2, 3]
    # The collector window alone does not establish a common citation.
    for row in rows.values():
        row.metadata["admission"] = {}
    assert capture_sources(cluster, store).ids == [1, 2, 3]


def test_same_words_can_belong_to_another_speaker_or_event():
    cluster, rows = _account_rows(*[("Same wording", [71, 72])] * 4)
    rows[2].metadata["admission"]["subject"] = "assistant"
    rows[3].event_time = "2026-03-01"
    rows[4].metadata["admission"]["source_message_ids"] = [72, 71]
    assert sorted(capture_sources(cluster, SimpleNamespace(get=rows.get)).ids) == [1, 2, 3]


def test_real_update_reassigns_new_vector_and_removes_absorbed_influence(setup):
    _, store, graph = setup
    before = graph.cluster_id_for(1)
    destination = graph.cluster_id_for(4)
    assert before != destination
    store.update(1, content="A different subject", embedding=np.array([0., 1.], dtype=np.float32))
    assert graph.cluster_id_for(1) == destination
    store.update(1, metadata={"consolidated_into": 4}, metadata_merge=True)
    assert graph.cluster_id_for(1) is None
    assert store.get(1) is not None
    store.update(2, tier="archive")
    assert graph.cluster_id_for(2) is not None  # Retention tier does not invalidate history.


def test_warm_start_prunes_obsolete_assignments_without_deleting_memories(setup):
    db, store, graph = setup
    store.remove_update_listener(graph.on_memory_updated)
    store.update(1, metadata={"consolidated_into": 2}, metadata_merge=True)
    restored = TopicGraph(store, similarity=.7, min_cluster_size=2,
                           cluster_store=TopicClusterStore(db))
    assert all(1 not in c.member_ids for c in restored.topic_clusters())
    assert 1 not in restored._cluster_store.load_all()[1]
    assert store.get(1) is not None


def test_ann_coverage_ignores_hypothetical_or_absorbed_nearest_hit(setup):
    db, store, _ = setup
    store.update(1, metadata={"consolidated_into": 2}, metadata_merge=True)
    ann = SimpleNamespace(knn_memories=lambda *_, **__: [(1, .99), (2, .85)])
    graph = TopicGraph(store, rag_store=ann, cluster_store=TopicClusterStore(db))
    assert graph.best_match(np.array([1., 0.])) == (.85, 2)
    assert not graph.is_close_to_any_cluster(np.array([1., 0.]), threshold=.9)


def test_digest_refreshes_on_an_edit_even_when_cluster_size_is_unchanged(setup):
    db, store, graph = setup
    model = _FakeOllama("A grounded summary of a specific subject.")
    worker = _worker(db, graph, store, model)
    assert worker.run()["written"] == 2
    old_id = worker.cluster_digest_map[graph.cluster_id_for(1)]
    store.update(1, content="A corrected specific observation")
    assert worker.run()["written"] == 1
    row = store.get(old_id)
    assert row.metadata["source_revisions"]
    assert row.metadata["source_scope"] == "summary_inputs"
    assert model.digest in current_digest_text(row, store, timephrase.utcnow())
    assert worker.run()["reused"] == 2


def test_recall_keeps_the_supported_part_of_an_old_digest(setup):
    db, store, graph = setup
    worker = _worker(db, graph, store, _FakeOllama("Mira packed the tiles."))
    worker.run()
    mid = worker.digest_for_cluster(graph.cluster_id_for(1))
    row = store.get(mid)
    receipt = row.metadata["summary_claims"]
    first = receipt["claims"][0]
    second = dict(first, text="Mira loaded a van because the tiles were packed.")
    text = first["text"] + " " + second["text"]
    revised = dict(receipt, claims=[first, second], text=text)
    store.update(mid, content=text, metadata={"summary_claims": revised}, metadata_merge=True)
    recalled = current_digest_text(store.get(mid), store, timephrase.utcnow())
    assert first["text"] in recalled
    assert second["text"] not in recalled


@pytest.mark.parametrize("stale", [
    "Mira packed the tiles eleven hours ago.",
    "Mira packed the tiles because the window was open.",
    "Mira packed the tiles, followed by loading the van.",
    "Mira and Aiko agreed to keep packing the tiles together.",
])
def test_stale_digest_is_suppressed_then_refreshed_in_place(setup, stale):
    db, store, graph = setup
    model = _FakeOllama("Mira packed the tiles.")
    worker = _worker(db, graph, store, model)
    worker.run()
    cid = graph.cluster_id_for(1)
    mid = worker.digest_for_cluster(cid)
    row = store.get(mid)
    # Simulate the old, accepted receipt with an unchanged source fingerprint.
    receipt = {**row.metadata["summary_claims"], "text": stale}
    receipt["claims"] = [dict(receipt["claims"][0], text=stale)]
    store.update(mid, content=stale, metadata={"summary_claims": receipt}, metadata_merge=True)
    assert current_digest_text(store.get(mid), store, timephrase.utcnow()) is None
    calls = model.calls
    result = worker.run()
    assert (result["written"], result["reused"], model.calls - calls) == (1, 1, 1)
    assert worker.digest_for_cluster(cid) == mid
    assert model.digest in current_digest_text(store.get(mid), store, timephrase.utcnow())
    assert worker.run()["reused"] == 2


def test_digest_cannot_commit_if_its_source_changed_during_generation(setup):
    db, store, graph = setup
    cluster = next(c for c in graph.topic_clusters() if 1 in c.member_ids)
    proxy = SimpleNamespace(persistent=True, topic_clusters=lambda: [cluster])

    class EditingModel:
        def chat_stream(self, *_args, **_kwargs):
            store.update(1, content="A changed source during the model call")
            yield json.dumps({"digest": "A summary based on the old wording."})

    worker = _worker(db, proxy, store, EditingModel())
    assert worker.run()["written"] == 0
    assert not list(store.iter_by_kind("topic_digest"))


def test_digest_inputs_keep_roles_event_time_and_only_actual_offered_source_ids(setup):
    _, store, _ = setup
    ids = []
    for index in range(20):
        row = store.add(f"A general public fact number {index}", "knowledge",
                        np.array([1., 0.]), skip_dedupe=True)
        ids.append(row.id)
    plan = store.add("Noah plans a mountain walk", "event", np.array([1., 0.]),
                     temporal_type="future_plan", event_time="2099-01-01T12:00:00Z",
                     skip_dedupe=True)
    draft = store.add("If Noah asks about a mountain walk", "pre_thought", np.array([1., 0.]),
                      skip_dedupe=True)
    cluster = SimpleNamespace(member_ids=[*ids, plan.id, draft.id], representative_id=ids[0])
    sources = capture_sources(cluster, store, limit=4)
    rendered = sources.render(max_chars=200, now=None)
    assert len(sources.ids) == 4
    assert plan.id in sources.ids and draft.id not in sources.ids
    assert "subject=world" in rendered and "subject=user" in rendered
    assert "event_time=2099-01-01" in rendered
    assert all(f"ID {mid} " in rendered for mid in sources.ids)


def test_digest_keeps_an_existing_summary_on_transient_generation_failure(setup):
    db, store, graph = setup
    model = _FakeOllama("A grounded summary of a specific subject.")
    worker = _worker(db, graph, store, model, settings=_agent_settings(topic_digest_max_per_run=1))
    worker.run()
    old_ids = list(worker.cluster_digest_map.values())
    store.update(1, content="A corrected specific observation")
    model.digest = ""
    worker.run()
    assert all(store.get(mid) is not None for mid in old_ids)


def test_topic_labels_refresh_on_edits_but_respect_user_pinned_names(setup):
    db, store, graph = setup
    model = LabelModel("Quiet music")
    worker = ClusterLabelWorker(topic_graph=graph, memory_store=store, ollama=model,
        chat_model="stub", cancel_event=threading.Event(),
        agent_settings=label_settings(), kv_get=db.kv_get, kv_set=db.kv_set)
    assert worker.run()["labeled"] == 2
    store.update(1, content="A corrected observation about the subject")
    assert worker.run()["labeled"] == 1
    assert model.calls == 3
    db.kv_set("aiko.topic_label.1", json.dumps({"label": "My own label", "size": 3,
                                               "user_pinned": True}))
    store.update(1, content="Another corrected observation about the subject")
    worker.run()
    assert model.calls == 3
    assert any(c.summary == "My own label" for c in graph.topic_clusters())


def test_pinned_digest_wording_survives_a_source_refresh(setup):
    db, store, graph = setup
    worker = _worker(db, graph, store, _FakeOllama("A generated subject summary."))
    worker.run()
    cid = graph.cluster_id_for(1)
    old_id = worker.cluster_digest_map[cid]
    store.set_pinned(old_id, True)
    store.update(old_id, content="A hand-curated subject summary", provenance="stated")
    store.update(1, content="A corrected source observation")
    worker.run()
    assert worker.cluster_digest_map[cid] != old_id
    assert store.get(old_id).content == "A hand-curated subject summary"
    assert store.get(old_id).provenance == "stated"


def test_metadata_only_updates_keep_a_singleton_topics_identity(setup):
    _, store, graph = setup
    original = graph.cluster_id_for(3)
    store.update(1, metadata={"consolidated_into": 3}, metadata_merge=True)
    store.update(2, metadata={"consolidated_into": 3}, metadata_merge=True)
    assert graph.cluster_member_ids(original) == [3]
    store.update(3, salience=.95, confidence=.8,
                 metadata={"a_later_annotation": "same subject"}, metadata_merge=True)
    assert graph.cluster_id_for(3) == original
    assert graph._cluster_store.load_all()[1][3] == original


def test_repeated_add_notifications_cannot_move_or_reweight_an_existing_point(setup):
    _, store, graph = setup
    row = store.add("A related point", "fact", np.array([.95, .3], dtype=np.float32),
                    skip_dedupe=True)
    cid = graph.cluster_id_for(row.id)
    centroid = graph._live[cid].centroid.copy()
    members = set(graph.cluster_member_ids(cid))
    for _ in range(3):
        graph.on_memory_added(row)
    assert set(graph.cluster_member_ids(cid)) == members
    np.testing.assert_allclose(graph._live[cid].centroid, centroid)
    group = [store.get(mid) for mid in members]
    np.testing.assert_allclose(centroid, graph._compute_centroid(group), atol=1e-6)


def test_repeated_unassigned_notification_does_not_inflate_refit_demand(setup):
    _, store, graph = setup
    row = store.add("An orthogonal subject", "fact", np.array([-1., 0.]), skip_dedupe=True)
    before = graph.pending_count()
    assert before > 0
    graph.on_memory_added(row)
    assert graph.pending_count() == before


@pytest.mark.parametrize("change", ["delete", "merge", "place", "edit"])
def test_refit_pressure_tracks_only_live_unplaced_additions(setup, change):
    _, store, graph = setup
    far = store.add("A new subject", "fact", np.array([-1., 0.]), skip_dedupe=True)
    store.add("Another new subject", "fact", np.array([0., -1.]), skip_dedupe=True)
    assert graph.pending_count() == 2
    if change == "delete":
        store.delete(far.id)
    elif change == "merge":
        store.update(far.id, metadata={"consolidated_into": 2}, metadata_merge=True)
    elif change == "place":
        store.update(far.id, embedding=np.array([1., 0.]))
        assert graph.cluster_id_for(far.id) == graph.cluster_id_for(1)
    else:
        store.update(far.id, embedding=np.array([-.8, -.2]))
    assert graph.pending_count() == (2 if change == "edit" else 1)
    graph.rebuild()
    assert graph.pending_count() == 0


def test_restored_graph_also_preserves_membership_on_metadata_update(setup):
    db, store, _ = setup
    graph = TopicGraph(store, similarity=.7, min_cluster_size=2,
                       cluster_store=TopicClusterStore(db))
    graph.topic_clusters()
    cid = graph.cluster_id_for(1)
    graph.on_memory_added(store.get(1))  # Replayed delivery after warm-start.
    store.get(1).salience = .7
    graph.on_memory_updated(store.get(1))
    assert graph.cluster_id_for(1) == cid


@pytest.mark.parametrize("change", ["edit", "delete", "merge"])
def test_automatic_topic_title_tracks_its_source_across_restart(setup, change):
    db, store, graph = setup
    old = store.get(1).content
    cid = graph.cluster_id_for(1)
    assert old in {entry.label for entry in graph.interest_map()}
    if change == "edit":
        store.update(1, content="Mira corrected the subject.")
    elif change == "delete":
        store.delete(1)
    else:
        store.update(1, metadata={"consolidated_into": 2}, metadata_merge=True)
    restored = TopicGraph(store, similarity=.7, min_cluster_size=2,
                          cluster_store=TopicClusterStore(db))
    for candidate in (graph, restored):
        labels = {entry.label for entry in candidate.interest_map()}
        cluster = next(c for c in candidate.topic_clusters() if c.cluster_id == cid)
        assert old not in labels
        assert cluster.summary in labels
        assert cluster.summary in {store.get(mid).content for mid in cluster.member_ids}


def test_label_draft_cannot_overwrite_a_rename_or_a_changed_group(setup, monkeypatch):
    db, store, graph = setup
    worker = ClusterLabelWorker(
        topic_graph=graph, memory_store=store, ollama=LabelModel(), chat_model="test",
        cancel_event=threading.Event(), agent_settings=label_settings(),
        kv_get=db.kv_get, kv_set=db.kv_set)
    original = graph.cluster_id_for(1)

    def generate(snippets):
        if store.get(1).content in snippets:
            graph.set_cluster_label(original, "My own topic")
        else:
            store.add("A fresh observation", "fact", np.array([0., 1.]), skip_dedupe=True)
        return "Obsolete name"

    monkeypatch.setattr(worker, "_call_llm", generate)
    assert worker.run()["labeled"] == 0
    labels = {entry.label for entry in graph.interest_map()}
    assert "My own topic" in labels and "Obsolete name" not in labels


def test_choosing_the_placeholder_as_a_name_makes_it_sticky(setup):
    db, store, graph = setup
    title = store.get(1).content
    assert graph.set_cluster_label(graph.cluster_id_for(1), title)
    store.update(1, content="Edited source text")
    restored = TopicGraph(store, similarity=.7, min_cluster_size=2,
                          cluster_store=TopicClusterStore(db))
    for candidate in (graph, restored):
        assert title in {entry.label for entry in candidate.interest_map()}


def test_expired_cached_summaries_repair_one_at_a_time_after_restart(setup):
    db, store, graph = setup
    model = _FakeOllama("A specific observation about the tiles.")
    worker = _worker(db, graph, store, model)
    assert worker.run()["written"] == 2
    original = dict(worker.cluster_digest_map)
    for mid in original.values():
        receipt = dict(store.get(mid).metadata["summary_claims"],
                       valid_until="2001-01-01T00:00:00Z")
        store.update(mid, metadata={"summary_claims": receipt}, metadata_merge=True)
    worker = _worker(db, graph, store, model, _agent_settings(topic_digest_max_per_run=1))
    first = worker.run()
    assert (first["unusable"], first["repaired"], first["pending"]) == (2, 1, 1)
    assert model.calls == 3 and len(worker.cluster_digest_map) == 1
    assert all(store.get(mid) for mid in original.values())
    assert worker.run()["repaired"] == 1
    assert worker.cluster_digest_map == original
    assert worker.run()["reused"] == 2 and model.calls == 4
