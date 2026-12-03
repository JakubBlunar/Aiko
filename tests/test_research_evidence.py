from datetime import datetime, timezone

from app.core.memory.research_evidence import (
    evidence_metadata,
    researchable_question,
    source_indices,
)


def test_citation_points_to_supporting_result_not_first_hit():
    rows = [
        {"title": "Wrong topic", "url": "https://example.org/one", "snippet": "Unrelated"},
        {"title": "Supporting", "url": "https://example.org/two", "snippet": "Evidence"},
    ]
    metadata = evidence_metadata(rows, (1,), datetime.now(timezone.utc))
    assert metadata["source_url"] == "https://example.org/two"
    assert metadata["supporting_source_indices"] == [1]
    assert metadata["research_evidence"] == rows


def test_legacy_completion_does_not_invent_primary_source():
    rows = [{"url": "https://example.org/one"}, {"url": "https://example.org/two"}]
    metadata = evidence_metadata(rows, (), datetime.now(timezone.utc))
    assert metadata["source_url"] == ""
    assert metadata["evidence_support"] == "unattributed"


def test_evidence_is_bounded_and_indices_validated():
    row = {"title": "x" * 300, "url": "https://example.org", "snippet": "x" * 900}
    metadata = evidence_metadata([row] * 8, (3, 8), datetime.now(timezone.utc))
    assert len(metadata["research_evidence"]) == 4
    assert len(metadata["research_evidence"][0]["title"]) == 120
    assert len(metadata["research_evidence"][0]["snippet"]) == 400
    assert metadata["supporting_source_indices"] == [3]
    assert source_indices([True, 1, 1, -1, "2", 7]) == (1,)


def test_question_purpose_is_not_inferred_from_public_character_pronouns():
    assert researchable_question("Why does she leave in chapter three?", {})
    assert not researchable_question("Maybe ask Jacob about his favourite chapter", {})
    assert not researchable_question("A feeling to reflect on", {"curiosity_purpose": "reflection"})


def test_post_turn_facts_must_also_identify_the_actual_reply_passage():
    import json
    from app.core.proactive.idle_knowledge_worker import IdleKnowledgeWorker

    passage = "The observatory opened in 1932."
    hit = [{"url": "https://example.org", "snippet": passage}]
    item = {"text": passage, "confidence": 0.9, "source_indices": [0], "answers_question": True,
            "supporting_quote": passage, "claim_scope": "stable", "reply_quote": "in 1932"}
    raw = json.dumps({"facts": [item]})
    parse = IdleKnowledgeWorker._parse_facts
    assert parse(raw, snippets=hit, reply="It opened in 1932.")[0].source_indices == (0,)
    unanswered = "I could only find the building name."
    assert parse(raw, snippets=hit, reply=unanswered) == []
    invented = json.dumps({"facts": [{**item, "reply_quote": unanswered}]})
    assert parse(invented, snippets=hit, reply=unanswered) == []


def test_a_reviewers_opinion_requires_an_attributed_speaker():
    from app.core.memory.research_evidence import admitted_passage

    quote = "A remarkable collection of maps."
    hits = [{"url": "https://example.org", "title": "Atlas Review", "snippet": quote}]
    opinion = {"text": "Atlas Review called it a remarkable collection of maps.",
               "answers_question": True, "claim_scope": "opinion", "supporting_quote": quote}
    assert not admitted_passage(opinion, hits, (0,))
    assert admitted_passage({**opinion, "attribution": "Atlas Review"}, hits, (0,))
    assert not admitted_passage({**opinion, "attribution": "Aiko"}, hits, (0,))


def test_year_only_evidence_can_answer_the_year_but_leaves_country_open():
    from app.core.memory.research_evidence import passage_covers_scope

    quote = "The film premiered in 1988."
    assert passage_covers_scope("The film premiered in 1988.", quote)
    assert not passage_covers_scope("The film premiered in Japan in 1988.", quote)


def test_approximate_numbers_cannot_be_promoted_as_exact_even_from_a_shorter_quote():
    from app.core.memory.research_evidence import admitted_passage

    hits = [{"url": "https://museum.example", "snippet": "Around 300 copies were printed in 1912."}]
    fact = {"text": "300 copies were printed.", "supporting_quote": "300 copies were printed",
            "answers_question": True, "claim_scope": "stable"}
    assert not admitted_passage(fact, hits, (0,))
    assert admitted_passage({**fact, "text": "Roughly 300 copies were printed."}, hits, (0,))
    assert admitted_passage({**fact, "text": "Copies were printed in 1912.",
                             "supporting_quote": hits[0]["snippet"]}, hits, (0,))


def test_promotion_requires_question_relevance_and_an_exact_supporting_passage():
    from app.core.memory.research_evidence import admitted_passage

    quote = "The original edition contains twelve maps."
    hit = [{"url": "https://example.org/maps", "snippet": quote}]
    fact = {"text": quote, "answers_question": True, "supporting_quote": quote,
            "claim_scope": "stable"}
    assert admitted_passage(fact, hit, (0,))
    assert not admitted_passage({**fact, "answers_question": False}, hit, (0,))
    assert not admitted_passage({**fact, "supporting_quote": "It contains thirty maps."}, hit, (0,))
    assert not admitted_passage({**fact, "text": "The 2024 edition contains 15 maps."}, hit, (0,))
    assert not admitted_passage({**fact, "claim_scope": "dated"}, hit, (0,))
    assert not admitted_passage({**fact, "text": "The edition in Japan contains twelve maps."},
                                hit, (0,))
