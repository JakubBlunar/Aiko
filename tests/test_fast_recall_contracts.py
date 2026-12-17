"""Brain returns keep source meaning, uncertainty and inspectable identities."""
from contextlib import closing
from dataclasses import asdict, replace
import json
from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.concepts.concept_store import Concept, ConceptStore
from app.core.conversation.topic_digest_sources import capture_sources
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_origin import MemoryOrigin
from app.core.memory.memory_store import MemoryStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.memory_reads_mixin import MemoryReadsMixin
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import RecallConceptTool, RecallTool, RecallTopicTool
from app.llm.tools.memory_inspection import InspectMemoryTool


@pytest.fixture
def env(tmp_path):
    db = ChatDatabase(tmp_path / "recall.db")
    store = MemoryStore(tmp_path / "recall.db")
    session = NS(_memory_store=store, _chat_db=db, _user_id="u")
    registry = ToolRegistry()
    registry.register(InspectMemoryTool(
        lambda **kw: MemoryReadsMixin.inspect_memory(session, **kw)))
    try:
        yield db, store, session, registry
    finally:
        store.close()


def save(store, text, **kw):
    return store.add(text, "event", np.array([1., 0.]), source_session="u:s",
                     skip_dedupe=True, **kw)


def retriever(store, db, rows, *, embed=None):
    vectors = NS(search_memories=lambda *a, **kw: [
        RagRetriever._memory_to_hit(row, score=.9) for row in rows],
        search_messages=lambda *a, **kw: [], search_documents=lambda *a, **kw: [])
    graph = NS(best_clusters_for=lambda *a, **kw: [(1, "A topic", .9)],
               cluster_member_ids=lambda cid: [row.id for row in rows], topic_clusters=lambda: [])
    return RagRetriever(vectors, NS(embed=embed or (lambda text: np.array([1., 0.]))),
                        memory_store=store, chat_db=db, topic_graph=graph,
                        include_messages=False, include_documents=False,
                        topic_expansion_enabled=False, cluster_diversity_enabled=False)


def test_whole_virtual_memory_and_dates_survive_both_fast_reads(env):
    db, store, _, _ = env
    text = "Imagining a scene in detail. " * 25 + "It did not happen physically."
    row = save(store, text, metadata={"memory_origin": asdict(MemoryOrigin(
        "aiko", "virtual_event", "test", "virtual"))})
    rag = retriever(store, db, [row])
    for tool, args in ((RecallTool(rag, "u"), {"query": "scene"}),
                       (RecallTopicTool(rag, "u"), {"topic": "scene"})):
        item = json.loads(tool.run(args))["hits"][0]
        assert item["text"] == text and item["text_complete"]
        assert item["subject"] == "aiko" and item["domain"] == "virtual"
        assert item["memory_id"] == row.id and item["created_at"] == row.created_at
        assert item["event_time"] is None
    assert store.get(row.id).use_count == 0


@pytest.mark.parametrize("public_first", [False, True])
@pytest.mark.parametrize("expanded", [False, True])
def test_digest_order_follows_question_through_retrieval_and_tool(env, public_first, expanded):
    db, store, _, _ = env
    own = save(store, "Mira used the green tray at the pottery class.")
    guide = store.add("The studio manual recommends the wooden tray.", "knowledge",
                      np.array([1., 0.]), skip_dedupe=True, metadata={"version": "2.1"})
    rows = (guide, own) if public_first else (own, guide)
    ids = [r.id for r in rows]
    inputs = capture_sources(NS(member_ids=ids, representative_id=ids[0]), store)
    claims = [{"source_ids": [r.id], "text": r.content,
               "scope": "history" if r.id == own.id else "world_knowledge",
               "subject": "user" if r.id == own.id else "world"} for r in rows]
    body = " ".join(r.content for r in rows)
    digest = store.add(body, "topic_digest", np.array([1., 0.]), metadata={
        "source_ids": ids, "source_revisions": dict(inputs.revisions),
        "summary_claims": {"version": 1, "text": body, "claims": claims},
    })
    with closing(retriever(store, db, [own if expanded else digest])) as rag:
        if expanded:
            rag.set_topic_graph(NS(cluster_id_for=lambda mid: 1, cluster_member_ids=lambda _: ids))
            rag.set_topic_digest_provider(lambda _: digest.id)
            rag.update_settings(topic_expansion_enabled=True, expand_trigger_score=0,
                                digest_sibling_cap=0)

        def projections(query):
            ordinary = next(h for h in rag.retrieve(query, _mark_used=False)
                            if h.record.kind == "topic_digest")
            packet = json.loads(RecallTool(rag, "u").run({"query": query}))
            packed = next(h for h in packet["hits"] if h["kind"] == "topic_digest")
            return ordinary.text.splitlines(), packed["text"].splitlines()

        for query, first in (
            ("Which tray did I use?", own), ("According to the studio manual, which tray?", guide),
            ("Which tray does the manual recommend in edition 2.1?", guide),
            ("In edition 2.1 of the studio manual, which tray is recommended?", guide),
            ("Pottery trays", rows[0]), ("Which tray did I use and what does the manual say?",
                                         rows[0]),
        ):
            for lines in projections(query):
                assert len(lines) == 2 and lines[0].endswith(first.content)
                assert f"sources={first.id}]" in lines[0]
        for question in (
            "What does the studio manual recommend in edition 2.10?",
            "In edition 2.10 of the studio manual, which tray is recommended? Which did I use?",
        ):
            for lines in projections(question):
                assert len(lines) == 2 and "No applicable external reference" in lines[0]
                assert lines[1].endswith(own.content)
        store.update(guide.id, content="The studio changed its tray guidance.")
        for lines in projections("What does the studio manual recommend?"):
            assert len(lines) == 2 and "No applicable external reference" in lines[0]
            assert lines[1].endswith(own.content)
        assert store.get(digest.id).content == body


def test_public_source_qualifiers_survive_sibling_expansion_and_topic_browsing(env):
    db, store, _, _ = env
    own = save(store, "Mira visited the craft studio.")
    guide = store.add("The guide lists a wooden tray.", "knowledge", np.array([1., 0.]),
                      skip_dedupe=True, metadata={"version": "2.1", "region": "Japan"})
    with closing(retriever(store, db, [own])) as rag:
        rag.set_topic_graph(NS(cluster_id_for=lambda mid: 1,
                               cluster_member_ids=lambda _: [own.id, guide.id],
                               best_clusters_for=lambda *a, **kw: [(1, "studio", .9)]))
        rag.update_settings(topic_expansion_enabled=True, expand_trigger_score=0, expand_max=2)
        for query, usable in (
            ("Studio in Japan, edition 2.1", True), ("Studio in Japan, edition 2.10", False),
            ("Studio in Canada, edition 2.1", False),
        ):
            hits = rag.retrieve(query, _mark_used=False)
            assert any(int(h.record.id) == guide.id for h in hits if h.expansion) == usable
            page = rag.recall_topic_page(query, user_id="u")
            assert (guide.id in [h["memory_id"] for h in page["hits"]]) == usable
            assert own.id in [h["memory_id"] for h in page["hits"]]
        archive = rag.recall_topic_page("Studio in Canada", user_id="u", include_historical=True)
        assert guide.id in [h["memory_id"] for h in archive["hits"]]


def test_long_content_is_omitted_then_read_in_revision_bound_pages(env):
    db, store, _, registry = env
    text = "A possible scene. " * 450 + "Except this was declined."
    row = save(store, text)
    payload = json.loads(RecallTool(retriever(store, db, [row]), "u").run({"query": "scene"}))
    assert payload["hits"][0]["text"] is None
    assert payload["hits"][0]["inspection_required"]
    first = registry.dispatch("inspect_memory", {"memory_id": row.id})
    page = json.loads(first.content)["memory"]
    assert page["is_fragment"] and not page["text_complete"]
    second = registry.dispatch("inspect_memory", {
        "memory_id": row.id, "content_offset": page["next_offset"], "revision": page["revision"],
    })
    assert page["text"] + json.loads(second.content)["memory"]["text"] == text
    store.update(row.id, content="The revised account", embedding=np.array([1., 0.]))
    assert not registry.dispatch("inspect_memory", {
        "memory_id": row.id, "content_offset": page["next_offset"], "revision": page["revision"],
    }).ok


def test_topic_paging_withdrawal_and_source_revision(env):
    db, store, _, _ = env
    rows = [save(store, f"Distinct record {i} about a musical scene") for i in range(4)]
    store.update(rows[0].id, metadata={"superseded_by": rows[1].id}, metadata_merge=True)
    tool = RecallTopicTool(retriever(store, db, rows), "u")
    first = json.loads(tool.run({"topic": "scene", "limit": 1}))
    assert first["total"] == 3 and first["withheld"] == 1 and first["has_more"]
    second = json.loads(tool.run({"topic": "scene", "limit": 1,
                                 "offset": first["next_offset"], "revision": first["revision"]}))
    assert first["hits"][0]["memory_id"] != second["hits"][0]["memory_id"]
    historical = json.loads(tool.run({"topic": "scene", "include_historical": True}))
    assert historical["hits"][0]["source_state"] == "withdrawn"
    store.update(rows[2].id, content="An edited interpretation", embedding=np.array([1., 0.]))
    from app.llm.tools.base import ToolError
    with pytest.raises(ToolError, match="restart"):
        tool.run({"topic": "scene", "offset": 1, "revision": first["revision"]})


def test_topic_recall_prefers_a_user_report_over_equally_close_research(env):
    db, store, _, _ = env
    research = store.add("How people prepare for appointments", "knowledge", np.array([1., 0.]))
    mid = db.add_message("u:s", "user", "The appointment went well.")
    report = save(store, "The appointment went well.", source_message_id=mid,
                  provenance="stated", temporal_type="past_event")
    rag = retriever(store, db, [research, report])
    try:
        payload = rag.recall_topic_page("appointment", user_id="u", limit=1)
        assert payload["hits"][0]["memory_id"] == report.id
        assert payload["hits"][0]["score"] == 1.0
        assert payload["total"] == 2 and payload["has_more"]
    finally:
        rag.close()


@pytest.mark.parametrize("size", [50, 500, 2000])
def test_topic_page_formats_only_selected_records_and_reuses_source_reads(env, monkeypatch, size):
    from app.core.memory import recall_records

    db, store, _, _ = env
    text = "I found a better place for the plants."
    mid = db.add_message("u:s", "user", text)
    template = save(store, text, source_message_id=mid,
                    metadata={"admission": {"evidence": [{"message_id": mid, "quote": text}]}})
    rows = {i: replace(template, id=i) for i in range(1, size + 1)}
    get = Mock(side_effect=rows.get)
    batch = Mock(side_effect=lambda ids: {i: rows[i] for i in ids})
    mirror = NS(get=get, get_many=batch)
    formatted = Mock(wraps=recall_records.memory_record)
    originals = Mock(wraps=db.get_message_row)
    monkeypatch.setattr(recall_records, "memory_record", formatted)
    monkeypatch.setattr(db, "get_message_row", originals)
    shared_query_vector = np.array([2., 0.], dtype=np.float32)
    rag = retriever(mirror, db, list(rows.values()), embed=lambda _: shared_query_vector)
    try:
        first = rag.recall_topic_page("plants", limit=8, user_id="u")
        assert first["total"] == size and first["scanned"] == size
        second = rag.recall_topic_page("plants", limit=8, user_id="u",
                                       offset=first["next_offset"], revision=first["revision"])
        assert [item["memory_id"] for item in first["hits"] + second["hits"]] == list(range(1, 17))
        assert batch.call_count == 2
        assert formatted.call_count == get.call_count == 16
        # Per page, one shared source lookup to rank and two per selected record
        # to recheck evidence and include the original message timestamp.
        assert originals.call_count == 2 * (1 + 2 * 8)
        np.testing.assert_array_equal(shared_query_vector, [2., 0.])
    finally:
        rag.close()


def test_topic_page_rechecks_selected_source_after_the_ranking_read(env):
    db, store, _, _ = env
    text = "The lamp is working."
    mid = db.add_message("u:s", "user", text)
    row = save(store, text, source_message_id=mid,
               metadata={"admission": {"evidence": [{"message_id": mid, "quote": text}]}})

    def get(ident):
        db.delete_message_rows("u:s", [mid])
        return store.get(ident)

    rag = retriever(NS(get=get, get_many=store.get_many), db, [row])
    try:
        with pytest.raises(ValueError, match="restart"):
            rag.recall_topic_page("lamp", limit=1, user_id="u")
    finally:
        rag.close()


def test_inspection_returns_originals_and_rechecks_edited_sources(env):
    db, store, _, registry = env
    mid = db.add_message("u:s", "user", "I imagined it, but did not do it.")
    row = save(store, "The user imagined the scene.", source_message_id=mid,
               metadata={"admission": {"evidence": [{"message_id": mid,
                         "quote": "I imagined it, but did not do it."}]}})
    payload = json.loads(registry.dispatch("inspect_memory", {"memory_id": row.id}).content)
    assert payload["original_messages"][0]["text"] == "I imagined it, but did not do it."
    db.execute_commit("UPDATE messages SET content=? WHERE id=?", ("I retract that", mid))
    payload = json.loads(registry.dispatch("inspect_memory", {"memory_id": row.id}).content)
    assert payload["memory"]["source_state"] == "changed"
    topic = RecallTopicTool(retriever(store, db, [row]), "u")
    assert json.loads(topic.run({"topic": "scene"}))["hits"] == []


def test_exact_memory_inspection_is_user_scoped(env):
    db, store, _, registry = env
    row = store.add("Another user's private account", "fact", np.array([1., 0.]),
                    source_session="other:s")
    assert json.loads(registry.dispatch("inspect_memory", {"memory_id": row.id}).content)[
        "status"] == "not_found"
    assert json.loads(RecallTool(retriever(store, db, [row]), "u").run({"query": "account"}))[
        "hits"] == []


def test_lookup_failure_does_not_claim_absence_and_other_sources_survive(env):
    db, store, _, _ = env
    def unavailable(text):
        raise RuntimeError("offline")
    rag = retriever(store, db, [], embed=unavailable)
    registry = ToolRegistry()
    for tool, args in ((RecallTool(rag, "u"), {"query": "x"}),
                       (RecallTopicTool(rag, "u"), {"topic": "x"})):
        registry.register(tool)
        assert not registry.dispatch(tool.schema().name, args).ok
    row = save(store, "A source that remains readable")
    rag = retriever(store, db, [row])
    rag._include_documents = True
    rag._store.search_documents = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("offline"))
    payload = json.loads(RecallTool(rag, "u").run({"query": "source"}))
    assert payload["status"] == "partial" and payload["hits"]


def test_concept_subject_and_exact_id_with_no_embedding_call(env):
    db, store, _, _ = env
    concepts = ConceptStore(db)
    ids = [concepts.add(Concept("Enjoys music", subject=subject, status="active",
                               embedding=np.array([1., 0.]))) for subject in ("aiko", "user")]
    rag = retriever(store, db, [])
    rag.set_concept_store(concepts)
    tool = RecallConceptTool(rag, "u")
    payload = json.loads(tool.run({"query": "music", "subject": "user"}))
    assert payload["concept"]["concept_id"] == ids[1]
    rag._embedder.embed = lambda text: (_ for _ in ()).throw(AssertionError("no model needed"))
    payload = json.loads(tool.run({"concept_id": ids[0]}))
    assert payload["concept"]["subject"] == "aiko" and payload["score"] is None


def test_concept_recall_filters_inactive_scopes_before_ranking(env, monkeypatch):
    from app.core.concepts.concept_applicability import parse_applicability
    from app.core.concepts.concept_store import ConceptEdge
    from app.core.concepts.replacement_evidence import for_reply
    from app.core.conversation.clarification_reply import (
        clarification_question, is_clarification_question,
    )
    from app.core.infra import timephrase

    db, store, _, _ = env
    concepts = ConceptStore(db)

    def scoped(label, vector, *, time_phrase=None, validity=None):
        content = f"When troubleshooting, {label}."
        line = f"{content} {time_phrase}" if validity else content
        message_id = db.add_message("u:s", "user", line)
        row = save(store, line, source_message_id=message_id)
        payload = {"contexts": [{"name": "troubleshooting", "memory_id": row.id,
                                 "quote": "When troubleshooting"}]}
        if validity:
            payload["validity"] = {**validity, "memory_id": row.id, "quote": time_phrase}
        scope = parse_applicability(payload, {row.id: row})
        assert scope is not None
        cid = concepts.add(Concept(label, kind="communication_style", subject="user",
                                   status="active", embedding=np.array(vector)))
        concepts.add_edge(ConceptEdge("memory", str(row.id), "concept", str(cid), "evidence"))
        concepts.applicability.record(cid, scope)
        return cid, row

    old, old_source = scoped("give one step at a time", [1., 0.])
    expired, _ = scoped("use only bullet points", [.96, .28], time_phrase="Until 2026-10-06",
                        validity={"until": "2026-10-06"})
    new, new_source = scoped("give me a checklist instead", [.8, .6],
                             time_phrase="From 2026-10-06", validity={"from": "2026-10-06"})
    concepts.applicability.supersede(old, new, {"memory_id": new_source.id,
                                                "quote": new_source.content})
    concepts.add_edge(ConceptEdge("concept", str(old), "concept", str(new), "evidence"))
    rag = retriever(store, db, [])
    rag.set_concept_store(concepts)
    tool = RecallConceptTool(rag, "u")

    def recall(**args):
        return json.loads(tool.run(args))

    monkeypatch.setattr(timephrase, "now", lambda: timephrase.parse_iso("2026-10-05"))
    assert recall(query="how much detail when debugging")["concept"]["concept_id"] == old
    assert "previous_request" not in recall(query="debugging")
    assert recall(concept_id=new)["applicability_state"] == "outside_validity"

    monkeypatch.setattr(timephrase, "now", lambda: timephrase.parse_iso("2026-10-06"))
    selected = recall(query="how much detail when debugging")
    assert selected["concept"]["concept_id"] == new
    assert selected["applicability_state"] == "unknown_context"
    assert selected["applicability_sources_valid"] is True
    assert not selected["related"]
    previous = selected["previous_request"]
    assert previous["previous_concept_id"] == old
    assert previous["earlier"]["quote"] == old_source.content
    assert previous["replacement"]["message_id"] == new_source.source_message_id
    assert previous["replacement"]["quote"] == new_source.content
    assert previous["earlier"]["revision"] and previous["earlier"]["said_at"]
    assert "previous_request" not in recall(concept_id=expired)
    intact = json.dumps(selected)
    assert for_reply(intact, "What did I originally want?") == intact
    old_mid = old_source.source_message_id
    db.execute_commit("UPDATE messages SET role='assistant' WHERE id=?", (old_mid,))
    unknown = recall(concept_id=new)["previous_request"]
    assert unknown["status"] == "insufficient_evidence" and "earlier" not in unknown
    partial = json.dumps(recall(concept_id=new))
    for question in ("What do I want now?", "What did I originally want and what changed?"):
        assert for_reply(partial, question) == partial
    earlier_only = json.loads(for_reply(partial, "What did I originally want?"))
    assert earlier_only["earlier_request"] is None and earlier_only["later_concept_id"] == new
    clarification = clarification_question("[[clarify:earlier_request]]")
    assert is_clarification_question(clarification) and "originally" in clarification
    assert "checklist" not in str(earlier_only)
    db.execute_commit("UPDATE messages SET role='user', content=? WHERE id=?",
                      (f"I never said: {old_source.content}", old_mid))
    assert recall(concept_id=new)["previous_request"] == unknown
    db.delete_message_rows("u:s", [old_mid])
    assert recall(concept_id=new)["previous_request"] == unknown
    assert recall(concept_id=old)["applicability_state"] == "superseded"
    assert recall(concept_id=expired)["applicability_state"] == "outside_validity"

    store.update(new_source.id,
                 content="When troubleshooting, do something else instead. From 2026-10-06")
    assert recall(query="how much detail when debugging")["status"] == "no_match"
    changed = recall(concept_id=new)
    assert changed["applicability_state"] == "source_changed"
    assert changed["applicability_sources_valid"] is False


def test_similar_plans_do_not_establish_a_replacement(env):
    from app.core.concepts.concept_applicability import parse_applicability
    from app.core.concepts.concept_store import ConceptEdge

    db, store, _, _ = env
    concepts = ConceptStore(db)
    rag = retriever(store, db, [])
    rag.set_concept_store(concepts)
    ids = []
    for action in ("use cards", "use a board", "use chalk instead"):
        line = f"When learning, {action}."
        mid = db.add_message("u:s", "user", line)
        row = save(store, line, source_message_id=mid)
        cid = concepts.add(Concept(action, subject="user", kind="communication_style",
                                   status="active", embedding=np.array([1., 0.])))
        citation = {"memory_id": row.id, "quote": line}
        scope = parse_applicability({"contexts": [{"name": "learning", **citation}]}, {row.id: row})
        concepts.applicability.record(cid, scope)
        concepts.add_edge(ConceptEdge("memory", str(row.id), "concept", str(cid), "evidence"))
        ids.append(cid)
    tool = RecallConceptTool(rag, "u")

    def history():
        return json.loads(tool.run({"concept_id": ids[-1]})).get("previous_request")

    assert history() is None
    concepts.applicability.supersede(ids[0], ids[-1], citation)
    assert history()["earlier"]["quote"] == "When learning, use cards."
    concepts.applicability.supersede(ids[1], ids[-1], citation)
    assert history()["status"] == "insufficient_evidence" and "earlier" not in history()


@pytest.mark.parametrize("anchor", [0, 1])
def test_additive_requests_recheck_both_owned_messages(env, anchor):
    from app.core.concepts.concept_store import ConceptEdge
    from app.core.concepts.request_evidence import literal_request
    from app.core.memory.memory_admission import admit_source_note

    db, store, _, _ = env
    lines = ["For packing, I prefer you to read the list.",
             "For packing, please also print the labels."]
    concepts = ConceptStore(db)
    rag = retriever(store, db, [])
    rag.set_concept_store(concepts)
    ids = []
    for i, line in enumerate(lines):
        mid = db.add_message("u:s", "user", line)
        ids.append(mid)
        draft = dict(kind="preference", content="Robin asked: " + line, basis="reported",
                     evidence=[dict(message_id=mid, quote=line)])
        fixed, decision = admit_source_note(
            draft, [db.get_message_row(mid)], session_key="u:s", writer="extractor",
            user_name="Robin")
        assert decision.accepted
        note = store.add(fixed["content"], "preference", np.array([1., 0.]),
                         source_session="u:s", source_message_id=mid, metadata=decision.metadata)
        if i == anchor:
            _, scope = literal_request(note)
            cid = concepts.add(Concept(line, subject="user", kind="communication_style",
                                       status="active", embedding=np.array([1., 0.])))
            concepts.add_edge(ConceptEdge("memory", str(note.id), "concept", str(cid), "evidence"))
            concepts.applicability.record(cid, scope)
        db.add_message("u:s", "assistant", "Okay.")

    def lookup(owner="u"):
        return rag.recall_concept_packet("packing", user_id=owner, concept_id=cid)

    packet = lookup()
    assert "previous_request" not in packet
    assert [r["quote"] for r in packet["separate_requests"]["requests"]] == lines
    assert "separate_requests" not in lookup("other")
    db.update_message_content(ids[1 - anchor], "For swimming, please also bring towels.")
    assert "separate_requests" not in lookup()


@pytest.mark.parametrize("edit", ["earlier", "replacement"])
def test_immediate_request_uses_both_owned_messages_and_detects_edits(env, edit):
    from app.core.concepts.concept_store import ConceptEdge
    from app.core.concepts.request_evidence import literal_request
    from app.core.memory.memory_admission import admit_source_note
    from app.core.memory.request_wording import immediate_changes

    db, store, _, _ = env
    original = "For packing, I prefer you to read the list."
    change = "Actually, please print the list instead."
    rows = [db.get_message_row(db.add_message("u:s", role, line)) for role, line in (
        ("user", original), ("assistant", "Got it."), ("user", change))]
    evidence = [{"message_id": row.id, "quote": row.content} for row in reversed(rows[::2])]
    draft = {"kind": "preference", "content": "Robin likes printed lists read aloud.",
             "basis": "reported", "evidence": evidence}
    fixed, decision = admit_source_note(
        draft, rows, session_key="u:s", writer="extractor", user_name="Robin",
        immediate_changes=immediate_changes(rows))
    assert decision.accepted and decision.source_message_id == rows[-1].id
    assert "read" not in fixed["content"] and change in fixed["content"]
    memory = store.add(fixed["content"], "preference", np.array([1., 0.]), source_session="u:s",
                       source_message_id=decision.source_message_id, metadata=decision.metadata)
    quote, scope = literal_request(memory)
    assert quote == change and scope["contexts"][0]["name"] == "packing"
    concepts = ConceptStore(db)
    cid = concepts.add(Concept(fixed["content"], subject="user", kind="communication_style",
                               status="active", embedding=np.array([1., 0.])))
    concepts.add_edge(ConceptEdge("memory", str(memory.id), "concept", str(cid), "evidence"))
    concepts.applicability.record(cid, scope)
    rag = retriever(store, db, [])
    rag.set_concept_store(concepts)
    packet = rag.recall_concept_packet("packing", user_id="u", concept_id=cid)
    pair = packet["previous_request"]
    assert [pair[k]["message_id"] for k in ("earlier", "replacement")] == [rows[0].id, rows[-1].id]
    assert [pair[k]["quote"] for k in ("earlier", "replacement")] == [original, change]
    assert rag.recall_concept_packet("packing", user_id="other", concept_id=cid) == {
        "status": "no_match", "concept": None}
    db.update_message_content(pair[edit]["message_id"], "Something else.")
    packet = rag.recall_concept_packet("packing", user_id="u", concept_id=cid)
    assert not packet["applicability_sources_valid"] and "previous_request" not in packet


def test_failed_memory_hydration_preserves_available_message_results(env):
    from app.core.rag.rag_store import MessageRecord, RagHit

    db, store, _, _ = env
    mid = db.add_message("u:s", "user", "A source that remains readable.")
    row = save(store, "A memory whose source join becomes unavailable")
    memory_hit = RagRetriever._memory_to_hit(row, score=.9)
    message_hit = RagHit("message", .8, MessageRecord(
        "u:s:1", "u:s", mid, "user", "A source that remains readable.", row.created_at))
    rag = retriever(store, db, [])
    rag.retrieve = lambda *a, **kw: [memory_hit, message_hit]
    def unavailable(mid):
        raise RuntimeError("memory mirror unavailable")
    rag._memory_store = NS(get=unavailable)
    payload = json.loads(RecallTool(rag, "u").run({"query": "source"}))
    assert payload["status"] == "partial"
    assert payload["hits"][0]["source"] == "message"
    assert payload["unavailable_sources"] == ["memory"]


def test_vector_only_memory_is_withheld_after_canonical_deletion(env):
    db, store, _, _ = env
    old = save(store, "An obsolete draft note.")
    rag = retriever(store, db, [old])
    try:
        assert rag.retrieve("draft", _mark_used=False)
        store.delete(old.id)
        assert rag.retrieve("draft", _mark_used=False) == []
        packet = rag.recall_packet("draft", user_id="u")
        assert packet["status"] == "no_match" and packet["withheld"] == 1
        assert not packet["unavailable_sources"]
    finally:
        rag.close()
