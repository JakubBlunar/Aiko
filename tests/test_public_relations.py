"""Synthetic catalogue responses through the actual privacy, selection and write paths."""
import json
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.infra import timephrase
from app.core.infra.settings import SearchSettings
from app.core.memory.knowledge_grounding import lookup_knowledge
from app.core.memory.memory_admission import _lookup_only_evidence
from app.core.memory.memory_origin import claim_source_refusal
from app.core.memory.public_knowledge import covered_answer, status
from app.core.memory.public_relations import admit, grounding, select
from app.core.memory.relation_curiosity import opportunity
from app.core.world.reading_privacy import protect_reading
from app.llm.search.turn_receipts import SearchReceipts
from app.llm.search.wikidata import Statement, Wikidata, intent
from app.llm.tools import ToolError
from app.llm.tools.builtins import WebSearchTool
from app.llm.tools.web_search_brain import BrainWebSearchTool
from scripts.public_relation_replay import record
from tests.test_curiosity_worker import _make
from tests.test_idle_curiosity_worker import _build_world, _seed_open_question
from tests.test_idle_knowledge_worker import _build_world as knowledge_world

QUERY = "Who composed Late Cinder?"


def provider(enabled=True):
    session = NS(_settings=NS(search=NS(wikidata_enabled=enabled)), _wikidata=Mock())
    session._wikidata.lookup.return_value = Statement(**record(101, "Late Cinder").metadata[
        "public_relation"])
    fallback = Mock()
    fallback.search.return_value = []
    return protect_reading(fallback, session)


def test_lookup_uses_exact_title_then_only_target_id_and_caches(monkeypatch):
    item = {"id": "Q101", "lastrevid": 23, "labels": {"en": {"value": "Late Cinder"}},
            "sitelinks": {"enwiki": {"title": "Late Cinder"}},
            "aliases": {"en": [{"value": "Cinder After Dark"}]},
            "claims": {"P86": [{"rank": "normal", "id": "Q101$1",
                                "mainsnak": {"property": "P86", "snaktype": "value",
                                             "datatype": "wikibase-item",
                                             "datavalue": {"value": {"id": "Q303"}}}}]}}
    target = {"id": "Q303", "lastrevid": 1, "labels": {"en": {"value": "Ida Lark"}}}
    transport = Mock(side_effect=[item, target])
    client = Wikidata()
    monkeypatch.setattr(client, "_fetch", transport)
    result = client.lookup(QUERY, 2)
    assert result.supports("Cinder After Dark composer")
    assert not result.supports("Who performed Late Cinder?")
    assert result.target_revision == 1 and "oldid=23" in result.url
    assert client.lookup(QUERY, 2) is result
    assert transport.call_count == 2
    assert transport.call_args_list[0].kwargs["titles"] == "Late Cinder"
    assert transport.call_args_list[1].kwargs["ids"] == "Q303"
    for change in ({"rank": "deprecated"}, {"qualifiers": {"P585": [{}]}}):
        client = Wikidata()
        client._fetch = Mock(return_value=item)
        original = item["claims"]["P86"][0]
        item["claims"]["P86"] = [{**original, **change}]
        assert client.lookup(QUERY, 2) is None
        item["claims"]["P86"] = [original]
    item["claims"]["P86"].append(original)
    assert client._resolve("P86", "Late Cinder", 1e20) is None
    assert not intent("Do Late Cinder and River Glass have the same composer?")
    assert intent("Where does Copper River flow into?") == ("P403", "Copper River")


def test_no_extra_egress_without_opt_in_or_public_subject():
    assert not SearchSettings().wikidata_enabled
    for enabled in (False, "true", 1):
        p = provider(enabled)
        WebSearchTool(p).run({"query": QUERY})
        p.session._wikidata.lookup.assert_not_called()
        p.provider.search.assert_called_once()
    p = provider()
    p.session._world_store = NS(list_items=lambda **_: [
        NS(name="Late Cinder", state={"private_reading": True})])
    for tool in (WebSearchTool, BrainWebSearchTool):
        with pytest.raises(ToolError):
            tool(p).run({"query": QUERY})
        with pytest.raises(ToolError):
            tool(p, user_names_provider=lambda: ["Mira"]).run({"query": "Who composed Mira?"})
    p.session._wikidata.lookup.assert_not_called()
    p.provider.search.assert_not_called()


def test_miss_falls_back_and_backoff_skips_http(monkeypatch):
    from unittest.mock import MagicMock

    response = MagicMock(status_code=429, headers={"Retry-After": "100"})
    response.__enter__.return_value = response
    get = Mock(return_value=response)
    monkeypatch.setattr("app.llm.search.wikidata.requests.get", get)
    p = provider()
    p.session._wikidata = Wikidata()
    for _ in range(2):
        WebSearchTool(p).run({"query": QUERY})
    assert get.call_count == 1 and p.provider.search.call_count == 2
    assert get.call_args.kwargs["allow_redirects"] is False


def test_brain_receipt_promotion_preserves_source_and_never_uses_an_unanswered_result():
    world = knowledge_world()
    store = world["memory_store"]
    try:
        p = provider()
        receipt = SearchReceipts("s", "t")
        tool = BrainWebSearchTool(p, on_results=lambda q, h: receipt.searches.append((q, h)))
        visible = json.loads(tool.run({"query": QUERY}))
        assert "public_relation" not in visible["results"][0]
        query, hits = next(receipt.for_promotion())
        assert not admit(query, [dict(hits[0], snippet="Another person composed it.")])
        assert not admit("Who directed Late Cinder?", hits)
        save = world["worker"].distil_and_store
        assert not save(query, hits, reply="I'm not sure.")
        assert not save(query, hits, reply="It isn't true that Ida Lark composed Late Cinder.")
        assert not save(query, hits, reply=hits[0]["snippet"], can_save=lambda: False)
        assert save(query, hits, reply="Ida Lark composed *Late Cinder*.") == 1
        assert not save(query, hits, reply=hits[0]["snippet"])
        row, = store.iter_by_kind("knowledge")
        assert status(row) == "current"
        assert covered_answer(store, "Late Cinder composer").id == row.id
        assert not covered_answer(store, "Late Cinder performer")
        assert row.metadata["retrieved_at"] == hits[0]["public_relation"]["retrieved_at"]
        assert status(row, now=timephrase.utcnow() + timedelta(days=31)) == "expired"
        assert claim_source_refusal(row, subject="aiko", kind="preference") == "world_fact"
        row.content = "I heard it and loved it."
        assert status(row) == "unverified"
        assert not covered_answer(store, query)
    finally:
        store.close()


def test_comparison_rechecks_role_work_identity_revision_and_current_source():
    from app.core.memory.credit_comparison import CreditQuestion, compare
    from scripts.credit_comparison_replay import credit

    first = credit(1, "P175")
    follow = "Is that the composer too?"
    previous = first.metadata["source_query"]
    request = CreditQuestion(follow, previous, first.content)
    same = credit(2, "P86")
    assert compare(request, [first, same], 2).startswith("Yes,")
    alias = credit(3, "P86", person="I. Lark")
    assert compare(request, [first, alias], 2).startswith("Yes,")
    namesake = credit(4, "P86", target="Q888")
    assert "separate entries" in compare(request, [first, namesake], 2)
    assert not compare(request, [first, same, namesake], 2)
    assert not compare(request, [first, same], 1)
    assert not compare(request, [first, credit(5, "P86", work="Q404")], 2)
    assert not compare(request, [first, credit(6, "P86", revision=56)], 2)
    assert not compare(CreditQuestion(follow, previous, "Maybe " + first.content),
                       [first, same], 2)
    same.metadata["flags"] = {"conflict": True}
    assert not compare(request, [first, same], 2)


def test_music_listing_without_a_work_link_keeps_composer_open():
    from app.core.memory.credit_comparison import followup, with_previous

    request = "Is that the composer too?"
    artist = 'MusicBrainz lists "Ida Lark" as the artist credit.'
    assert "confirm" in followup(request, "", ["Who's the artist?"], artist)
    assert not followup(request, "", ["Can you recommend a film?"], "Maybe!")
    assert not followup("Were they excited too?", "", ["Who composed Amber?"], artist)
    assert type(with_previous(request, [])) is str


def test_comparison_is_local_and_never_a_new_claim_or_a_join_by_name():
    a, b = record(101, "Late Cinder"), record(102, "River Glass")
    question = "What do Late Cinder and River Glass have in common?"
    assert select([a, b], question, 1) == []
    hits, count = lookup_knowledge([a, b], np.ones(2), question=question, limit=2, threshold=.8)
    assert count == len(hits) == 2
    assert not grounding(hits, []).distinct_ids
    assert not select([a, b], "What is glass?", 2)
    assert not select([a, b], "Who performed Late Cinder?", 2)
    c = record(102, "River Glass", "Q312")
    assert grounding([(1., a), (1., c)], []).distinct_ids
    assert not select([a, record(104, "Late Cinder")], QUERY, 2)
    assert not select([a, record(101, "Late Cinder", "Q311")], QUERY, 2)
    b.metadata["flags"] = {"conflict": True}
    assert not select([a, b], question, 2)


def test_research_access_does_not_transfer_to_personal_taste():
    origin = {"subject": "aiko", "mode": "declaration", "version": 1, "writer": "inline"}
    row = NS(kind="self", metadata={"memory_origin": origin})
    assert not claim_source_refusal(row, subject="aiko", kind="preference")
    for field in ({"reflective_derivation": {"note_kind": "research_reflection"}},
                  {"pursuit_evidence": {"activity_mode": "research"}}):
        row.metadata = {"memory_origin": origin, **field}
        assert claim_source_refusal(row, subject="aiko", kind="preference") == "world_fact"

    def blocked(quote, claim, lookup=True):
        return _lookup_only_evidence(
            {"kind": "self", "content": claim}, [{"message_id": 1, "quote": quote}],
            [NS(id=1, session_id="s", role="assistant", content=quote)], lookup_turn=lookup)

    assert blocked("I love the music.", "Aiko loves the music.")
    assert blocked("I've heard that song.", "Aiko has heard that song.")
    assert blocked("I love the title.", "Aiko loves the music.")
    assert blocked("I love Late Cinder.", "I love Late Cinder.")
    assert blocked("I love how it sounds.", "I love how it sounds.")
    assert not blocked("I prefer quiet rooms.", "I prefer quiet rooms.")
    assert not blocked("I love the title.", "Aiko loves the title.")
    assert not blocked("I love the music.", "Aiko loves the music.", False)


@pytest.mark.parametrize("outcome", [
    "pass", "fragment", "wrong_subject", "answered", "timeout", "deleted", "expired", "empty",
])
def test_worker_opportunity_is_optional_single_use_and_stops(outcome):
    world = _build_world()
    store = world["memory_store"]
    try:
        p = provider()
        worker = world["worker"]
        worker._web_search = WebSearchTool(p)
        _seed_open_question(store, world["embedder"], QUERY)
        result = worker.run()
        assert result["outcome"] == "resolved"
        parent = store.get(result["answer_memory_id"])
        assert status(parent) == "current"
        from app.core.memory.relation_curiosity import follow_up

        offer = opportunity(store, "Late Cinder", "")
        assert offer
        assert not follow_up(store, offer, "Did Ida Lark compose Late Cinder?")
        assert not follow_up(store, offer, "Did Ida Lark compose Late Cinder in 2026?")
        assert follow_up(store, offer, "What else did Ida Lark compose besides Late Cinder?")
        assert not opportunity(store, "Great!", "Moving on.")
        output = "Research: What is a notable work by Ida Lark?"
        if outcome == "pass":
            output = "PASS"
        elif outcome == "fragment":
            output = "Ida Lark's teachers?"
        elif outcome == "wrong_subject":
            output = "Who taught Nora Clay?"
        elif outcome == "answered":
            output = "What is a notable work by Ida Lark?"
        speaking, client, _ = _make(ollama_output=output, subject_quota=1.)
        speaking._memory_store = store
        speaking._embedder = world["embedder"]
        speaking.maybe_run(session_key="s", user_text="Late Cinder, yeah.",
                           assistant_text="I like that title.", arc_label="casual_check_in")
        assert client.calls == 1
        payload = client.last_messages[-1]["content"]
        assert payload.index("Optional public catalogue") < payload.index("You replied:")
        questions = store.iter_by_kind("open_question")
        if outcome in {"pass", "fragment", "wrong_subject"}:
            assert len(questions) == 1
            return
        assert len(questions) == 2
        child = questions[-1]
        assert child.content == "What is a notable work by Ida Lark?"
        assert child.metadata["relation_parent"]["id"] == parent.id
        from app.core.proactive.prepared_nudge import NarrativeWeaver

        weaver = NarrativeWeaver(ollama=None, store=None, memory_store=store,
                                 agenda_store=None, model="test")
        assert not weaver._collect_candidates("local")
        assert not opportunity(store, "Late Cinder", "")
        from app.core.memory.relation_curiosity import subject_context

        assert subject_context(store, "Late Cinder", "I like the title.") == (None, False)
        assert subject_context(store, "", "Ida Lark composed Late Cinder.") == (None, True)
        again, stub, _ = _make(ollama_output="Maybe bring up the music.", subject_quota=1.)
        again._memory_store = store
        again._embedder = world["embedder"]
        again.maybe_run(session_key="s", user_text="Yes, that one.",
                        assistant_text="Ida Lark composed Late Cinder.",
                        arc_label="casual_check_in")
        assert not stub.calls and again.stats()["skipped_no_topic"] == 1
        p.session._wikidata.lookup.reset_mock()
        if outcome == "deleted":
            store.delete(parent.id)
        if outcome == "expired":
            worker._clock = lambda: timephrase.utcnow() + timedelta(days=4)
        if outcome in {"deleted", "expired"}:
            assert worker.run()["skipped"]
            p.session._wikidata.lookup.assert_not_called()
            return
        if outcome == "answered":
            p.session._wikidata.lookup.return_value = Statement(
                "Q303", "Ida Lark", "P800", "Q102", "River Glass", 9, 7, "Q303$2",
                timephrase.utcnow().isoformat())
            assert worker.run()["outcome"] == "resolved"
            assert not opportunity(store, "Ida Lark", "")
        else:
            p.session._wikidata.lookup.return_value = None
            if outcome == "timeout":
                p.provider.search.side_effect = TimeoutError
            worker.run()
            assert not store.get(child.id).metadata.get("curiosity_resolved_at")
        assert store.get(child.id).metadata["relation_attempted_at"]
        assert worker.run()["skipped"]
        p.session._wikidata.lookup.assert_called_once()
    finally:
        store.close()
