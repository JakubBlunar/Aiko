"""Cross-writer checks for requests quoted, adopted or answered by someone else."""
from contextlib import closing
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.concepts.concept_evidence_lineage import memory_lineages
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore


def write(source, span, proposed, writer):
    row = SimpleNamespace(id=1, role="user", session_id="s", content=source,
                          created_at="2026-10-01T12:00:00+00:00")
    proposal = {"kind": "self_tagged" if writer == "inline" else "preference",
                "content": proposed, "basis": "reported", "temporal_type": "preference",
                "evidence": [{"message_id": 1, "quote": span}]}
    return admit_source_note(proposal, [row], session_key="s", writer=writer, user_name="Mira")


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source, span, claim", [
    ('Jo texted, "For weekend rides, I need the directions in writing."',
     "I need the directions in writing.", "Mira requested written directions on weekend rides."),
    ("My aunt said, “Please read the menu aloud.”",
     "Please read the menu aloud.", "Mira asks for the menu to be read aloud."),
    ('The carpenter wrote: "I prefer hand tools."', "I prefer hand tools.",
     "Mira prefers hand tools."),
])
def test_reported_request_is_not_the_messengers_preference(writer, source, span, claim):
    _, decision = write(source, span, claim, writer)
    assert not decision.accepted
    assert decision.metadata["claim_fidelity_refusal"] == "quoted_speaker"


@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_accept_attributed_reports_and_independent_requests(writer):
    quote = "I prefer hand tools."
    line = f'Jo said, "{quote}"'
    _, attributed = write(line, quote, "Jo prefers hand tools.", writer)
    assert attributed.accepted
    _, independent = write(line + " I prefer power tools.", "I prefer power tools.",
                           "Mira prefers power tools.", writer)
    assert independent.accepted
    _, own = write(f'I wrote: "{quote}"', quote, "Mira prefers hand tools.", writer)
    assert own.accepted


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source", [
    "Remember this: when we rehearse, please pause after each line.",
    "During practice, I prefer you to wait for my signal.",
])
def test_undertaking_inferred_from_just_a_request_preserves_request(writer, source):
    note, decision = write(source, source, "Aiko will wait during practice.", writer)
    assert decision.accepted
    assert note["content"] == "Mira asked: " + source
    assert decision.metadata["admission"]["source_message_ids"] == [1]
    assert decision.metadata["source_note_fallback"] == "request_as_commitment"


def test_an_actual_report_of_an_agreement_can_stand():
    source = "Aiko agreed to wait during practice."
    note, decision = write(source, source, source, "extractor")
    assert decision.accepted and note["content"] == source
    assert "source_note_fallback" not in decision.metadata


@pytest.mark.parametrize("source", [
    "Remember this: for our weekend rides, I need the directions in writing.",
    "When we practise lines, please give me the opening word first.",
    "When we read music, please count me in before the first bar unless I'm playing solo.",
])
def test_one_scoped_request_has_the_same_full_wording_from_both_writers(source):
    span = source.split(", ")[-1]
    inline, first = write(source, span, "Mira asks for help.", "inline")
    collected, second = write(source, source, "Mira requests assistance.", "extractor")
    assert first.accepted and second.accepted
    assert inline["content"] == collected["content"] == "Mira asked: " + source.split(": ")[-1]
    assert first.metadata["admission"]["evidence"] == [{"message_id": 1, "quote": source}]
    assert first.provenance == second.provenance == "inferred"


@pytest.mark.parametrize("source", [
    "For this ride, I need printed directions.",
    "When we travel, please check the map and please pack water.",
    "When we travel, please check the map. I prefer trains.",
    "When we meet tomorrow, please bring water.",
])
def test_no_shared_rendering_of_temporary_or_multiple_requests(source):
    content = "Mira requests assistance."
    note, _ = write(source, source, content, "extractor")
    assert not note["content"].startswith("Mira asked: ")


def test_a_limit_is_material_even_with_nearly_identical_embeddings():
    from app.core.memory.merge_details import details_allow_merge

    old = "Mira wants to be counted in before the first bar when reading music"
    new = old + " unless playing solo."
    assert not details_allow_merge(old + ".", new)
    assert not details_allow_merge(new, old + ".")
    assert not details_allow_merge(new, old + " unless playing a duet.")
    assert details_allow_merge(new, new)


def test_a_request_retains_its_direction_when_the_writer_calls_it_a_preference():
    source = "When we play games, please read the instructions aloud."
    note, verdict = write(source, source, "Mira prefers reading the instructions.", "inline")
    assert verdict.accepted and note["content"] == "Mira asked: " + source


def test_repeated_observations_and_exception_survive_identical_vectors(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    original = "When we travel, please print the map"
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        for i, suffix in enumerate([".", ".", " unless I'm driving."]):
            key = f"fiction:trip{i}"
            source = original + suffix
            mid = db.add_message(key, "user", source)
            for writer, kind, temporal, claim in (
                ("inline", "self_tagged", "preference", "Mira asks for printed maps."),
                ("extractor", "fact", "durable", "Mira requires printed maps for travel."),
            ):
                candidate, decision = admit_source_note(
                    dict(kind=kind, content=claim, temporal_type=temporal,
                         evidence=[dict(message_id=mid, quote=source)]),
                    [db.get_message_row(mid)], session_key=key, writer=writer, user_name="Mira")
                assert decision.accepted
                store.add(candidate["content"], kind, np.ones(3), metadata=decision.metadata,
                          source_session=key, source_message_id=mid, tier=decision.tier,
                          provenance=decision.provenance, temporal_type=candidate["temporal_type"])
    with closing(MemoryStore(path)) as store:
        first, limited = sorted(store.list_recent(), key=lambda row: row.id)
        assert [sorted(r.roots) for r in memory_lineages(first)] == [["message:1"], ["message:2"]]
        assert "unless I'm driving" in limited.content
        assert [sorted(r.roots) for r in memory_lineages(limited)] == [["message:3"]]


def test_scope_can_precede_the_speaker_in_a_paraphrase():
    source = "When we cook, please read the ingredients before the recipe."
    note, outcome = write(source, source, "While cooking, Mira requests the ingredients first.",
                          "extractor")
    assert outcome.accepted and note["content"] == "Mira asked: " + source


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("source", [
    "Please slow down when I read aloud.",
    "Please take notes while we practise.",
])
def test_requested_action_preserves_who_does_what_with_a_trailing_condition(writer, source):
    note, outcome = write(source, source, "Mira prefers to slow down.", writer)
    assert outcome.accepted and note["content"] == "Mira asked: " + source
    assert outcome.metadata["source_note_fallback"] == "single_request"


@pytest.mark.parametrize("source", [
    "I'm glad you spoke up this time.",
    "Please pause when I read and start again when I wave.",
    "Please stop when I say so, unless we're rehearsing.",
])
def test_appreciation_and_compound_requests_do_not_become_a_single_rule(source):
    from app.core.memory.request_wording import single_request

    candidate = {"content": "Mira wants to pause.", "kind": "preference"}
    assert single_request(candidate, source, source, "Mira") is None
