import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.concepts.concept_evidence_lineage import (
    SourceLineage, capture_source_manifest, consolidation_lineage, memory_lineages,
    resolve_support, support_summary,
)
from app.core.concepts.concept_store import Concept, ConceptEdge
from app.core.concepts.concept_view import ConceptView
from app.core.memory.memory_admission import admit_memory


CORPUS = json.loads((Path(__file__).parent / "fixtures" / "reasoning_l55.json").read_text())


@pytest.mark.parametrize("case", CORPUS["cases"], ids=lambda case: case["id"])
def test_l55_evidence_contract(case):
    sources = [
        SourceLineage(
            roots=frozenset(source["roots"]), category=source["category"],
            complete=source.get("complete", True),
        )
        for source in case["sources"]
        for _ in range(source.get("repeat", 1))
    ]
    result = support_summary(sources)
    assert result["mode"] == "shadow"
    for key, expected in case["expected"].items():
        assert result[key] == expected
    assert support_summary(reversed(sources)) == result


def _view(memories, edges, *, clusters=()):
    concepts = {concept_id: Concept(label="Synthetic boundary", kind="boundary", confidence=0.9)
                for concept_id in range(1, 5)}
    store = SimpleNamespace(
        get=concepts.get,
        evidence_of=lambda concept_id: [edge for edge in edges if int(edge.dst_id) == concept_id],
    )
    return ConceptView(
        store, memory_store=SimpleNamespace(get=memories.get),
        topic_graph=SimpleNamespace(
            cluster_id_for=lambda memory_id: next(
                (index for index, cluster in enumerate(clusters)
                 if memory_id in cluster.member_ids),
                None,
            ),
            cluster_member_ids=lambda cluster_id: clusters[cluster_id].member_ids,
        ),
    ), concepts


def _edge(source_id, destination=1, source_type="memory", polarity=1):
    return ConceptEdge(source_type, str(source_id), "concept", str(destination),
                       "evidence", polarity=polarity)


def _memory(message_id=None, *, metadata=None, kind="fact", provenance="inferred"):
    return SimpleNamespace(source_message_id=message_id, metadata=metadata or {},
                           kind=kind, provenance=provenance)


def test_repeated_extraction_uses_server_validated_window():
    rows = [SimpleNamespace(id=message_id, session_id="synthetic", role="user", content=text)
            for message_id, text in [(1, "Keep replies brief."), (2, "Use short answers.")]]
    memories = {}
    for memory_id in range(10):
        row = rows[memory_id % 2]
        admission = admit_memory(
            {"content": row.content, "evidence": [{"message_id": row.id, "quote": row.content}]},
            rows, session_key="synthetic", writer="extractor",
        )
        memories[memory_id] = _memory(
            admission.source_message_id, metadata=admission.metadata,
            provenance=admission.provenance,
        )
    view, concepts = _view(memories, [_edge(memory_id) for memory_id in memories])
    before = repr(concepts)
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["direct_source_count"] == 10
    assert report["complete"]
    assert repr(concepts) == before


def test_meta_concepts_and_summary_share_roots_without_new_votes():
    memories = {1: _memory(10), 2: _memory(10), 3: _memory(20),
                4: _memory(kind="topic_digest", metadata={"source_ids": [1, 2, 3]})}
    edges = [_edge(1, 2), _edge(2, 3), _edge(2, source_type="concept"),
             _edge(3, source_type="concept"), _edge(4)]
    view, _ = _view(memories, edges)
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 2
    assert report["root_count"] == 2
    assert report["complete"]


def test_cycle_cannot_self_certify_and_keeps_other_support():
    view, _ = _view({1: _memory(10)}, [_edge(2, source_type="concept"),
                                     _edge(1, 2, "concept"), _edge(1)])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["issues"] == {"cycle": 1}
    assert not report["complete"]


def test_cluster_alias_and_digest_do_not_double_support():
    cluster = SimpleNamespace(representative_id=2, member_ids=[1, 2])
    view, _ = _view({1: _memory(10), 2: _memory(10)},
                    [_edge(1, source_type="cluster"), _edge(1)], clusters=[cluster])
    assert view.evidence_independence(1)["known_support_groups"] == 1


def test_consolidation_preserves_known_roots_and_unknowns_without_inventing_observations():
    sources = [_memory(10), _memory(10), _memory(20), _memory()]
    row = _memory(10, metadata={"consolidation_lineage": consolidation_lineage(sources)})
    report = support_summary(memory_lineages(row))
    assert report["known_support_groups"] == 2
    assert report["root_count"] == 2
    assert report["unknown_sources"] == 1


def test_consolidated_reflections_cannot_become_user_testimony():
    source = _memory(10, kind="diary")
    row = _memory(kind="diary", metadata={"consolidation_lineage": consolidation_lineage([source])})
    report = support_summary(memory_lineages(row))
    assert report["known_support_groups"] == 0
    assert report["excluded_reflections"] == 2


def test_diary_transcript_is_traceable_without_an_independent_vote():
    memories = {
        1: _memory(10),
        2: _memory(kind="diary", metadata={"reflective_derivation": {
            "version": 1, "scope": "generation_context",
            "message_sources": [{"message_id": 10}, {"message_id": 11}],
        }}),
    }
    view, _ = _view(memories, [_edge(1), _edge(2)])

    report = view.evidence_independence(1)
    assert report["root_count"] == 2
    assert report["unknown_sources"] == 0
    assert report["excluded_reflections"] == 1
    assert report["known_support_groups"] == 1
    manifest = capture_source_manifest(None, SimpleNamespace(get=memories.get), None, ("memory", 2))
    assert manifest["sources"] == [{"roots": ["message:10", "message:11"],
                                    "category": "model_reflection", "complete": True}]


def test_historical_lineage_is_bounded_and_truncation_remains_visible():
    history = consolidation_lineage([_memory(mid) for mid in range(1, 100)])
    assert len(history["sources"]) <= 64 and history["truncated"]
    report = support_summary(memory_lineages(_memory(metadata={"consolidation_lineage": history})))
    assert report["unknown_sources"] > 0


def test_unknown_deleted_and_opposing_evidence_are_not_support():
    view, _ = _view({1: _memory(), 2: _memory(20)},
                    [_edge(1), _edge(2, polarity=-1), _edge(3)])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 0
    assert report["unknown_sources"] == 2
    assert report["issues"] == {"missing_memory": 1}


def test_assistant_statement_is_reflection_not_testimony():
    admission = admit_memory(
        {"kind": "self", "content": "I prefer quiet."},
        [SimpleNamespace(id=4, session_id="synthetic", role="assistant",
                         content="I prefer quiet.")],
        session_key="synthetic", writer="inline",
    )
    view, _ = _view({1: _memory(4, metadata=admission.metadata, kind="self")}, [_edge(1)])
    assert view.evidence_independence(1)["known_support_groups"] == 0
    assert view.evidence_independence(1)["excluded_reflections"] == 1


def test_bounded_and_disabled_resolution():
    view, _ = _view({1: _memory(10)}, [_edge(1)])
    report = view.evidence_independence(1, max_nodes=1)
    assert report["known_support_groups"] == 0
    assert report["issues"] == {"node_limit": 1}
    assert not report["complete"]
    assert ConceptView(None).evidence_independence(1)["issues"] == {"missing_concept": 1}


def test_external_sources_are_citations_not_new_votes_per_summary():
    memories = {
        1: _memory(kind="knowledge", metadata={"source_url": "https://example.org/fact"}),
        2: _memory(kind="knowledge", metadata={"source_urls": ["https://example.org/fact#part"]}),
        3: _memory(kind="knowledge", metadata={"source_url": "file:///not-an-observation"}),
    }
    view, _ = _view(memories, [_edge(memory_id) for memory_id in memories])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["unknown_sources"] == 1
    assert report["by_category"] == {"external_observation": 3}


def test_empty_citations_do_not_turn_an_input_window_into_support():
    admission = admit_memory(
        {"content": "A speculative preference."},
        [SimpleNamespace(id=1, session_id="synthetic", role="user", content="Hello.")],
        session_key="synthetic", writer="extractor",
    )
    assert not admission.accepted
    # Historical rows can still carry the old source-free admission receipt.
    metadata = {"admission": {"source_message_ids": [], "evidence": [],
                              "input_message_ids": [1]}}
    view, _ = _view({1: _memory(1, metadata=metadata)}, [_edge(1)])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 0
    assert report["unknown_sources"] == 1


def test_explicit_boundary_admission_is_unchanged_after_one_statement():
    content = "Do not use nicknames."
    admission = admit_memory(
        {"content": content},
        [SimpleNamespace(id=1, session_id="synthetic", role="user", content=content)],
        session_key="synthetic", writer="inline",
    )
    assert admission.accepted
    assert admission.provenance == "stated"
    assert admission.tier == "long_term"
    view, concepts = _view({1: _memory(1, metadata=admission.metadata,
                                      provenance=admission.provenance)}, [_edge(1)])
    before = repr(concepts)
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["by_category"] == {"testimony": 1}
    assert repr(concepts) == before


def test_public_facade_has_no_learning_store_dependency():
    from app.core.session.memory_facade_mixin import MemoryFacadeMixin

    report = MemoryFacadeMixin().concept_evidence_independence(1)
    assert report["mode"] == "shadow"
    assert report["issues"] == {"missing_concept": 1}


def test_depth_limit_is_unknown_not_fabricated_support():
    store = SimpleNamespace(get=lambda concept_id: Concept(label="Synthetic abstraction"),
                            evidence_of=lambda concept_id: [_edge(concept_id + 1,
                                                                  concept_id, "concept")])
    report = resolve_support(store, None, None, 1, max_depth=2)
    assert report["visited_nodes"] == 3
    assert report["issues"] == {"depth_limit": 1}
    assert report["known_support_groups"] == 0


def test_malformed_import_remains_unknown():
    view, _ = _view({1: _memory(metadata=["invalid"])}, [_edge(1)])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 0
    assert report["issues"] == {"invalid_metadata": 1}


def test_capture_freezes_cluster_roots_without_copying_private_text():
    cluster = SimpleNamespace(representative_id=1, member_ids=[1])
    memories = {1: _memory(10), 2: _memory(20)}
    view, _ = _view(memories, [_edge(1, source_type="cluster")], clusters=[cluster])
    manifest = capture_source_manifest(view._store, view._memory_store, view._topic_graph,
                                       ("cluster", "1"))
    cluster.member_ids.append(2)
    memories[1].source_message_id = 30
    assert manifest["sources"][0]["roots"] == ["message:10"]
    assert manifest["issues"] == {}
    assert view.evidence_independence(1)["known_support_groups"] == 2
    assert set(manifest["sources"][0]) == {"roots", "category", "complete"}


def test_capture_bounds_large_manifests_and_marks_them_unknown():
    memory = _memory(metadata={"source_message_ids": list(range(1, 10000))})
    view, _ = _view({1: memory}, [_edge(1)])
    manifest = capture_source_manifest(view._store, view._memory_store, view._topic_graph,
                                       ("memory", "1"))
    assert manifest["sources"] == []
    assert manifest["issues"] == {"manifest_bytes": 1}


def test_frozen_admission_survives_cluster_and_memory_lineage_changes(tmp_path):
    from app.core.infra.chat_database import ChatDatabase
    from app.core.concepts.concept_support import SupportLedger

    cluster = SimpleNamespace(representative_id=1, member_ids=[1])
    memories = {1: _memory(10), 2: _memory(20)}
    view, _ = _view(memories, [_edge(1, source_type="cluster")], clusters=[cluster])
    ledger = SupportLedger(ChatDatabase(tmp_path / "lineage.db"))
    view._store.support = ledger
    manifest = capture_source_manifest(view._store, view._memory_store, view._topic_graph,
                                       ("cluster", "1"))
    assert ledger.observe(1, ("cluster", "1"), revision="first", manifest=manifest)
    cluster.member_ids.append(2)
    memories[1].source_message_id = 30
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["lineage_basis"] == "frozen"
    assert report["frozen_source_count"] == 1
    assert not ledger.observe(1, ("cluster", "1"), revision="first",
                              manifest={"sources": [], "issues": {}})
    assert view.evidence_independence(1)["known_support_groups"] == 1


def test_capped_observations_are_shadow_support_without_more_edges(tmp_path):
    from app.core.infra.chat_database import ChatDatabase
    from app.core.concepts.concept_support import SupportLedger

    view, _ = _view({1: _memory(10), 2: _memory(20)}, [_edge(1)])
    ledger = SupportLedger(ChatDatabase(tmp_path / "lineage.db"))
    view._store.support = ledger
    for ident in (1, 2):
        node = ("memory", str(ident))
        manifest = capture_source_manifest(view._store, view._memory_store, view._topic_graph, node)
        ledger.observe(1, node, revision="first", manifest=manifest)
    report = view.evidence_independence(1)
    assert report["direct_source_count"] == 1
    assert report["known_support_groups"] == 2
    assert report["frozen_source_count"] == 2


def test_deduplication_preserves_new_observations_without_new_memory_rows(tmp_path):
    import numpy as np
    from app.core.infra.chat_database import ChatDatabase
    from app.core.memory.memory_store import MemoryStore

    ChatDatabase(tmp_path / "memories.db")
    store = MemoryStore(tmp_path / "memories.db")
    vector = np.array([1.0, 0.0], dtype=np.float32)
    memory = store.add("Synthetic preference", kind="fact", embedding=vector,
                       source_message_id=10, provenance="stated")
    ident = memory.id
    for _ in range(10):
        assert store.add("Synthetic preference", kind="fact", embedding=vector,
                 source_message_id=10, provenance="stated") is None
    view, _ = _view({ident: store.get(ident)}, [_edge(ident)])
    assert view.evidence_independence(1)["known_support_groups"] == 1
    assert store.add("Synthetic preference", kind="fact", embedding=vector, source_message_id=20,
                     provenance="stated") is None
    view, _ = _view({ident: store.get(ident)}, [_edge(ident)])
    assert view.evidence_independence(1)["known_support_groups"] == 2
    assert len(store._mirror) == 1


def test_deleted_frozen_source_stays_unknown_not_permanent_support(tmp_path):
    from app.core.infra.chat_database import ChatDatabase
    from app.core.concepts.concept_support import SupportLedger

    memories = {1: _memory(10)}
    view, _ = _view(memories, [_edge(1)])
    view._store.support = SupportLedger(ChatDatabase(tmp_path / "lineage.db"))
    manifest = capture_source_manifest(view._store, view._memory_store, view._topic_graph,
                                       ("memory", "1"))
    view._store.support.observe(1, ("memory", "1"), revision="first", manifest=manifest)
    memories.clear()
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 0
    assert report["issues"] == {"missing_frozen_source": 1}


def test_l55_scoring_rejects_invented_sources_and_unattributed_assertions():
    from scripts.evaluate_concept_reasoning import decision_payload, score_decision

    case = next(row for row in CORPUS["cases"] if row["id"] == "separate_observation")
    payload = decision_payload(case, "accounted")
    assert score_decision(case, payload, '{"supported":true,"sources":["invented"]}')[
        "invalid_sources"] == 1
    assert not score_decision(case, payload, '{"supported":true,"sources":[]}')["correct"]
    assert not score_decision(case, payload, '{"supported":true,"sources":["source:0"]}')["correct"]
    assert score_decision(case, payload,
                          '{"supported":true,"sources":["source:0","source:1"]}')["correct"]
    assert not score_decision(case, payload, '{"supported":"true","sources":[]}')["valid"]


def test_l55_model_calls_are_opt_in_bounded_and_do_not_store_generated_text():
    from scripts.evaluate_concept_reasoning import evaluate

    client = SimpleNamespace(chat=lambda *args, **kwargs: '{"supported":false,"sources":[]}')
    cases = [row for row in CORPUS["cases"] if "decision" in row]
    report = evaluate(client, cases, model="synthetic", variants=["baseline", "accounted"],
                      repeats=3, max_calls=2)
    assert len(report["rows"]) == 2
    assert report["stopped"] == "budget"
    assert all("answer" not in row for row in report["rows"])


@pytest.mark.parametrize("case", CORPUS["working_model_cases"], ids=lambda case: case["id"])
def test_l55_working_model_fixed_criteria_and_invented_citations(case):
    from scripts.evaluate_concept_reasoning import score_working_model

    assert score_working_model(case, json.dumps(case["expected"]))["correct"]
    wrong = {**case["expected"], "sources": [999]}
    scored = score_working_model(case, json.dumps(wrong))
    assert not scored["correct"] and scored["invalid_sources"] == 1
    assert not score_working_model(case, '{"action":"invented"}')["valid"]


def test_l55_working_model_ablations_keep_the_same_transcript_and_budget():
    from scripts.evaluate_concept_reasoning import evaluate, working_model_payload

    cases = CORPUS["working_model_cases"]
    variants = ["baseline", "working-model", "no-constraints", "no-hypotheses", "no-result"]
    case = cases[1]
    original = json.dumps(case, sort_keys=True)
    payloads = {variant: working_model_payload(case, variant) for variant in variants}
    assert "working_set" not in payloads["baseline"]
    assert "constraints" not in payloads["no-constraints"]["working_set"]
    assert "hypotheses" not in payloads["no-hypotheses"]["working_set"]
    assert "check_result" not in payloads["no-result"]["working_set"]
    assert len({payload["transcript"] for payload in payloads.values()}) == 1
    assert json.dumps(case, sort_keys=True) == original
    answers = iter(json.dumps(case["expected"]) for case in cases for _ in variants)
    calls = []

    def chat(messages, **kwargs):
        calls.append((messages, kwargs))
        return next(answers)

    report = evaluate(SimpleNamespace(chat=chat), cases, model="synthetic", variants=variants)
    assert report["stopped"] == "complete" and len(report["rows"]) == 30
    assert all(row["correct"] for row in report["rows"])
    assert all(call[1]["options"] == {"temperature": 0, "num_predict": 256} for call in calls)
    assert all(not call[1]["think"] for call in calls)
    assert all("answer" not in row and "transcript" not in row for row in report["rows"])


def test_l55_working_model_budget_stops_without_another_model_call():
    from scripts.evaluate_concept_reasoning import evaluate

    calls = []
    client = SimpleNamespace(chat=lambda *args, **kwargs: calls.append(kwargs) or "{}")
    report = evaluate(client, CORPUS["working_model_cases"], model="synthetic",
                      variants=["baseline", "working-model"], max_calls=1)
    assert report["stopped"] == "budget" and len(calls) == 1


@pytest.mark.parametrize("observations", [None, "bad", [{"roots": [{}]}]])
def test_malformed_observation_history_is_unknown(observations):
    view, _ = _view({1: _memory(10, metadata={"support_observations": observations})}, [_edge(1)])
    report = view.evidence_independence(1)
    assert report["known_support_groups"] == 1
    assert report["unknown_sources"] == 1
    assert not report["complete"]


def test_independent_observations_survive_reopen_without_multiplying_across_lanes(tmp_path):
    from contextlib import closing
    from datetime import datetime, timedelta, timezone

    import numpy as np

    from app.core.infra import timephrase

    from app.core.concepts.concept_store import ConceptStore
    from app.core.infra.chat_database import ChatDatabase
    from app.core.memory.memory_store import MemoryStore

    path = tmp_path / "reading.db"
    label = "Robin prefers quiet reading rooms."
    vector = np.ones(3, dtype=np.float32)
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        cid = concepts.add(Concept(label=label, subject="user", kind="taste", user_id="robin"))
        first = datetime(2026, 11, 6, tzinfo=timezone.utc)
        with timephrase.scoped_now(lambda: first):
            source = db.add_message("robin:a", "user", "I prefer a quiet room for reading.")
        note = memories.add(label, kind="fact", embedding=vector, provenance="stated",
                            source_session="robin:a", source_message_id=source)
        concepts.add_edge(_edge(note.id, cid))
        concepts.add_edge(_edge(source, cid, "message"))
        report = ConceptView(concepts, memory_store=memories).evidence_independence(cid)
        assert report["complete"] and report["known_support_groups"] == 1, report
        with timephrase.scoped_now(lambda: first + timedelta(days=4)):
            later = db.add_message("robin:b", "user", "I still prefer a quiet place to read.")
        for mid in (later, later):
            assert memories.add(label, kind="fact", embedding=vector, provenance="stated",
                                source_session="robin:b", source_message_id=mid) is None
        assert memories.count() == 1
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        concepts = ConceptStore(db)
        concepts.load_all()
        report = ConceptView(concepts, memory_store=memories).evidence_independence(cid)
        assert report["complete"] and report["known_support_groups"] == 2, report
        assert len(concepts.evidence_of(cid)) == 2
        assert concepts.get(cid).label == label


@pytest.mark.parametrize("session,role,known,excluded", [
    ("robin:one", "user", True, 0), ("robin:one", "assistant", True, 1),
    ("else:one", "user", False, 0), ("robin:noremember", "user", False, 0),
    ("robin:", "user", False, 0),
])
def test_direct_message_independence_is_owner_scoped(session, role, known, excluded):
    row = SimpleNamespace(role=role, session_id=session, content="I like quiet rooms.")
    concept = Concept(label="A quiet room", kind="taste", user_id="robin")
    store = SimpleNamespace(get=lambda cid: concept,
                            evidence_of=lambda cid: [_edge(1, 1, "message")],
                            _db=SimpleNamespace(get_message_row=lambda mid: row))
    report = resolve_support(store, None, None, 1)
    assert report["complete"] is known
    assert report["excluded_reflections"] == excluded
    assert report["known_support_groups"] == int(known) - excluded
    assert "quiet" not in json.dumps(report)
    concept.user_id = None
    assert not resolve_support(store, None, None, 1)["complete"]
