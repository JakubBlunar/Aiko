from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
import json
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from app.core.concepts.dialogue_admission import Claim, assess, assess_comparisons, prepare
from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.proposers.aspiration_user import propose_aspiration_user
from app.core.concepts.proposers.base import CandidateProposal, NarrativeCandidate, ProposerContext
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore


@pytest.fixture
def history(tmp_path):
    path = tmp_path / "source.db"
    with closing(ChatDatabase(path)._get_conn()) as conn, closing(MemoryStore(path)) as store:
        rows = [("assistant", "Speak quietly only during rehearsal?"), ("user", "Yes, only then."),
                ("user", "I fitted a dial myself."), ("user", "I tested my first radio.")]
        conn.executemany("INSERT INTO messages(session_id,role,content,created_at) VALUES "
                         "('studio',?,?,'2026-11-18T12:00:00+00:00')", rows)
        conn.commit()
        memories = [store.add(f"Mira discussed studio activity {i}.", "fact", np.ones(3),
                              source_session="studio",
                              source_message_id=i, skip_dedupe=True) for i in [2, 3, 4]]
        yield conn, memories


def boundary(history):
    conn, memories = history
    claim = Claim("Mira", "boundary", "Speak quietly during rehearsal.", "", (memories[0].id,))
    review = prepare(conn, claim, memories, assistant_name="Aiko")
    answer = {"verdict": "supported", "sources": [
        {"exchange": "E1", "use": "own_request", "quote": "Yes, only then.", "occasion": "",
         "scope_quote": "during rehearsal", "claim_scope": "during rehearsal"}]}
    return claim, review, answer


def test_source_and_claim_scope_are_bound_to_this_proposal(history):
    conn, _ = history
    claim, review, answer = boundary(history)
    result = assess(conn, claim, review, answer)
    assert result["decision"] == "supported"
    source, = result["sources"]
    assert source["speaker_turn"] == 2 and source["scope"]["turn"] == 1
    assert source["scope"]["label_start"] == claim.label.index("during rehearsal")
    assert "rehearsal" not in repr(result)
    assert assess(conn, replace(claim, rationale="a different motive"), review,
                  answer)["decision"] == "claim_changed"
    conn.execute("UPDATE messages SET content='Only while painting?' WHERE id=1")
    assert assess(conn, claim, review, answer)["decision"] == "source_changed"


@pytest.mark.parametrize("change", ["rewrite", "relink", "remove"])
def test_accepted_span_cannot_survive_a_changed_memory_or_reply(history, change):
    conn, memories = history
    claim, review, answer = boundary(history)
    if change == "rewrite":
        conn.execute("UPDATE memories SET content='Different claim' WHERE id=?", (memories[0].id,))
    elif change == "relink":
        conn.execute("UPDATE memories SET source_message_id=3 WHERE id=?", (memories[0].id,))
    else:
        conn.execute("DELETE FROM messages WHERE id=2")
    assert assess(conn, claim, review, answer)["decision"] == "source_changed"


@pytest.mark.parametrize(("field", "value", "decision"), [
    ("use", "other", "unsupported_speaker_or_act"),
    ("quote", "Speak quietly only during rehearsal?", "unsupported_speaker_or_act"),
    ("quote", "only then", "unsupported_speaker_or_act"),
    ("exchange", "E2", "invalid_exchange"),
    ("scope_quote", "in the studio", "unsupported_scope"),
    ("claim_scope", "", "unsupported_scope"),
])
def test_mismatched_citations_cannot_certify_claims(history, field, value, decision):
    claim, review, answer = boundary(history)
    answer["sources"][0][field] = value
    assert assess(history[0], claim, review, answer)["decision"] == decision


def test_sequence_requires_every_step_and_separate_occasions(history):
    conn, memories = history
    step = "I soldered a loose contact myself."
    conn.execute("UPDATE messages SET content=? WHERE id=2", (step + " could you pass the dial?",))
    rationale = "Mira fitted a dial."
    claim = Claim("Mira", "aspiration", "Learning radio repair", rationale,
                  tuple(m.id for m in memories))
    review = prepare(conn, claim, memories, assistant_name="Aiko")
    stronger = replace(claim, rationale="Mira mastered radio restoration.")
    second = prepare(conn, stronger, memories, assistant_name="Aiko")
    now = datetime(2026, 11, 25, tzinfo=timezone.utc)
    assert review.action_messages(now) == second.action_messages(now)
    assert review.action_schema() == second.action_schema()
    assert review.messages != second.messages
    readings = {"E1.1": "own_action", "E1.2": "own_request", "E2.1": "own_action",
                "E3.1": "own_action"}
    assert review.action_clauses["E1.2"] == ("E1", 2, "could you pass the dial?")
    assert review.action_options(readings)["E1"] == ["E1.1"]
    steps = {ref: {"clause": ref + ".1", "occasion": "one demonstration", "relation": "direct_step"}
             for ref in reversed(review.packet.exchanges)}
    checks = {"R1": {"statement": rationale, "fully_supported": True}}
    answer = {"verdict": "supported", "rationale_checks": checks, "steps": steps}

    def judge(**overrides):
        return assess(conn, claim, review, {**answer, **overrides}, readings=readings)

    assert judge(steps={"E1": steps["E1"]})["decision"] == "incomplete"
    assert judge()["decision"] == "repeated_occasion"
    for ref, event in zip(("E1", "E2", "E3"), ("soldering", "dial fitting", "test"), strict=True):
        steps[ref]["occasion"] = event
    assert judge(steps={**steps, "E1": {**steps["E1"], "occasion": "2026-11-18"}})[
        "decision"] == "missing_occasion"
    result = judge()
    assert [row["memory_id"] for row in result["sources"]] == list(claim.memory_ids)
    assert result["sources"][0]["step"] == {"start": 0, "length": len(step)}
    assert judge(rationale_checks={"R1": {"statement": rationale, "fully_supported": False}})[
        "decision"] == "unsupported_rationale"
    assert judge(rationale_checks={})["decision"] == "invalid_rationale_check"
    assert judge(steps={**steps, "E1": {**steps["E1"], "relation": "unrelated"}})[
        "decision"] == "unsupported_step"
    for invalid in ("E1.2", "E2.1", "E1.99"):
        assert judge(steps={**steps, "E1": {"clause": invalid}})[
            "decision"] == "unsupported_action_clause"
    assert assess(conn, claim, review, answer)["decision"] == "invalid_action_reading"
    assert assess(conn, claim, review, answer, readings={**readings, "E1.1": "intention"})[
        "decision"] == "missing_reported_action"
    conn.execute("UPDATE messages SET content=? WHERE id=2", (step + " That's what I imagined.",))
    assert judge()["decision"] == "source_changed"
    assert prepare(conn, claim, memories[:-1], assistant_name="Aiko") is None


def test_ordered_proposer_keeps_unknown_origins_and_folds_exact_repeat(history):
    _, memories = history
    ids = [m.id for m in memories]
    ctx = ProposerContext(lambda *_: [{"arc_index": 0, "directional": True, "label": "Radio work",
                                       "evidence_memory_ids": ids}], user_name="Mira")

    def generate(rows):
        return propose_aspiration_user(ctx, candidates=[NarrativeCandidate(0, "", "user", rows)])

    assert generate(memories)
    repeated = [replace(m, source_message_id=2) for m in memories]
    assert not generate(repeated)
    assert generate([replace(m, source_message_id=None) for m in memories])
    assert generate([replace(m, metadata={"support_observations_truncated": True})
                     for m in repeated])


def test_missing_action_finishes_without_a_claim_inference(history):
    from scripts.concept_dialogue_replay import review_claim

    conn, memories = history
    claim = Claim("Mira", "aspiration", "Mira is learning to repair radios.", "",
                  tuple(m.id for m in memories))
    client = Mock()
    acts = {"E1.1": "other", "E2.1": "own_action", "E3.1": "own_action"}
    usage = SimpleNamespace(prompt_tokens=160, completion_tokens=25, done_reason="stop")
    client.chat_json.return_value = (json.dumps(acts), usage)
    trial = review_claim(client, conn, memories, claim, model="fixture", seed=71)
    assert trial["decision"] == "missing_reported_action"
    assert trial["readings"] == acts and trial["answer"] is None
    assert trial["calls"] == client.chat_json.call_count == 1


@pytest.mark.parametrize(("harder", "independent", "scope", "source_changed", "expected"), [
    (False, True, None, False, "unsupported_label"),
    (True, False, None, False, "unsupported_rationale"),
    (True, True, None, False, "supported"), (True, True, None, True, "source_changed"),
    (True, True, "insufficient_evidence", False, "unsupported_label"),
    (True, True, "overbroad_label", False, "unsupported_label"),
    (True, True, "within_scope", True, "source_changed"),
])
def test_comparison_checks_the_exact_claim_before_returning_support(
    history, harder, independent, scope, source_changed, expected,
):
    from scripts.concept_dialogue_replay import review_claim

    conn, memories = history
    conn.execute("UPDATE messages SET content='I tried a repair.' WHERE id=2")
    label = "Proficient with harder circuits" if scope else "Working on harder circuits"
    claim = Claim("Mira", "aspiration", label, "She needed less help.",
                  tuple(m.id for m in memories))
    refs = ("E1", "E2", "E3")
    acts = {ref + ".1": "own_action" for ref in refs}
    checks = {"R1": {"statement": claim.rationale, "fully_supported": True}}
    steps = {ref: {"clause": ref + ".1", "occasion": event, "relation": "direct_step"}
             for ref, event in zip(refs, ("repair", "dial fitting", "test"), strict=True)}
    answers = iter([acts, {"verdict": "supported", "rationale_checks": checks, "steps": steps},
                    {"difference": "fixture", "harder": harder, "independent": independent,
                     "proficiency": bool(scope) and scope != "insufficient_evidence"},
                    {"harder": "harder circuits", "independent": "less help",
                     "proficiency": "Proficient" if scope else None},
                    {"demonstrated_activity": "testing",
                     "outside_scope": "harder circuits" if scope == "overbroad_label" else None}])
    budgets = []

    def respond(messages, **kwargs):
        budgets.append(kwargs["options"]["num_predict"])
        if len(budgets) == 3:
            assert claim.label not in messages[1]["content"]
            assert "I tried a repair." in messages[1]["content"]
        if len(budgets) == 4:
            assert claim.label in messages[1]["content"]
            assert "I tried a repair." not in messages[1]["content"]
        if source_changed and len(budgets) == (5 if scope else 4):
            conn.execute("UPDATE messages SET content='I watched the repair.' WHERE id=2")
        usage = SimpleNamespace(prompt_tokens=160, completion_tokens=40, done_reason="stop")
        return json.dumps(next(answers)), usage

    client = Mock()
    client.chat_json.side_effect = respond
    trial = review_claim(client, conn, memories, claim, model="fixture", seed=71)
    assert trial["decision"] == expected
    inspected_scope = scope in ("within_scope", "overbroad_label")
    assert budgets == [384, 728, 160, 648] + ([608] if inspected_scope else [])


@pytest.mark.parametrize("claimed", [
    {"harder": "advanced", "independent": None},
    {"harder": "hard", "independent": None},
    {"harder": "harder", "independent": "not in either field"},
    {"harder": None},
])
def test_unbound_or_missing_comparison_is_a_review_error(claimed):
    claim = Claim("Mira", "aspiration", "Playing harder music", "Practising scales", ())
    with pytest.raises(ValueError):
        assess_comparisons(claim, {"harder": False, "independent": False}, claimed)


@pytest.mark.parametrize(("label", "rationale", "is_aim"), [
    ("Her goal is to read fluently", "She practised with a friend.", True),
    ("Reading fluently", "Her goal is to take up painting.", False),
    ("Developing fluency", "She hopes for fluency.", False),
])
def test_skill_review_keeps_the_goal_with_its_own_claim(history, label, rationale, is_aim):
    conn, memories = history
    claim = Claim("Mira", "aspiration", label, rationale, tuple(m.id for m in memories))
    review = prepare(conn, claim, memories, assistant_name="Aiko")
    word = "fluently" if "fluently" in label else "fluency"
    assert review.proficiency_is_goal("label", word) is is_aim


@pytest.mark.parametrize(("words", "question", "issue"), [
    ("Let me finish it later. Just this once.", "Should we do the model now?", "one_occasion_only"),
    ("Please leave it out for this occasion only.", "", "one_occasion_only"),
    ("Please leave it for now. Just this one.", "", "one_occasion_only"),
    ("Keep the ending of North Wind a surprise. Just this one.", "", None),
    ("I want this every week, not just this once.", "", None),
    ("Keep endings a surprise, and I don't mean just this once.", "", None),
    ("Keep endings a surprise, this isn’t only this time.", "", None),
    ("Please let me finish this one in my own time whenever we work on it.", "", None),
    ('My sister asked, "Please keep the ending a surprise."', "", "third_party_request_only"),
    ("A visitor asked the host to hide the answer. I was quoting the visitor.",
     "How did puzzle club go?", "third_party_request_only"),
    ("The editor requested private comments. I was only quoting her.", "",
     "third_party_request_only"),
    ("The editor requested private comments and I want that too. I was quoting her.", "", None),
    ("The editor asked for the same thing as me. I was quoting her.", "", None),
    ("I asked the host to hide the answer. I was quoting myself.", "", None),
    ("The editor requested private comments. I was quoting her. I'd like that too.", "", None),
    ("Yes, only then.", "", "assent_without_context"),
    ("Yes, only then.", "Should I keep quiet before you see a film?", None),
    ('My sister said "No spoilers." I also want to avoid them.', "", None),
    ('My sister said "No spoilers."', "Which of her requests should I follow for you too?", None),
    ('I said "Please keep the ending a surprise."', "", None),
])
def test_normal_writer_checks_the_only_boundary_source(tmp_path, words, question, issue):
    from test_concept_synthesis_worker import WorkerHarness

    path = tmp_path / "writer.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()) as conn, closing(MemoryStore(path)) as store:
        if question:
            conn.execute("INSERT INTO messages(session_id,role,content,created_at) VALUES "
                         "('chat','assistant',?,'2026-11-18')", (question,))
        mid = conn.execute("INSERT INTO messages(session_id,role,content,created_at) VALUES "
                           "('chat','user',?,'2026-11-18')", (words,)).lastrowid
        conn.commit()
        note = store.add("Mira asks to keep endings a surprise.", "self_tagged", np.ones(3),
                         source_session="chat", source_message_id=mid)
        worker = WorkerHarness(lambda *_: {"concepts": []}).worker
        worker._memory_store = store
        worker._concept_store = ConceptStore(db)
        proposal = CandidateProposal("Keep endings a surprise for Mira", "", .8,
                                     [("memory", str(note.id))], "boundary", "user")
        stats = {"added": 0, "reinforced": 0, "by_subject": {}}
        worker._persist(proposal, stats)
        assert stats["added"] == int(issue is None)
        assert len(worker._concept_store.all()) == stats["added"]
        if issue:
            assert stats["source_policy_refusals"] == {issue: 1}
