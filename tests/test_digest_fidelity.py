import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.core.conversation.digest_fidelity import parse_claims
from app.core.infra import timephrase
from app.core.rag.rag_retriever import _temporal_filter_drops


def row(mid=1, text="Noah reported a headache", temporal="past_event", age=1, kind="event"):
    return SimpleNamespace(id=mid, content=text, temporal_type=temporal, kind=kind, metadata={},
        created_at=(timephrase.utcnow() - timedelta(hours=age)).isoformat(),
        relevance_until=None)


def draft(scope="history", **changes):
    return json.dumps({"claims": [{"text": "Noah reported a headache on November 5.",
        "source_ids": [1], "subject": "user", "scope": scope, **changes}]})


def test_new_schema_stores_only_cited_clauses_not_unchecked_digest_text():
    data = json.loads(draft())
    data["digest"] = "A fabricated extra conclusion."
    value = parse_claims(json.dumps(data), [row()], timephrase.utcnow())
    assert value and "fabricated" not in value["text"]
    assert not parse_claims('{"digest":"An unreviewed old shape"}', [row()], timephrase.utcnow())


@pytest.mark.parametrize("text", [
    "Noah reported a headache four weeks ago.",
    "Noah reported a headache one week ago.",
    "Noah finished the run 11 hours ago.",
    "Noah set the tiles a few minutes ago.",
    "Noah put the kiln on an hour ago.",
    "Noah left 1h 20m ago.",
    "Noah plans an appointment in May next year.",
])
def test_relative_intervals_cannot_enter_stored_summary_clauses(text):
    assert parse_claims(draft(text=text), [row()], timephrase.utcnow()) is None


@pytest.mark.parametrize("text", [
    "Noah left the tiles in the kiln for eleven hours.",
    "Noah unloaded the kiln two hours after it cooled.",
    "Noah unloaded the kiln on December 4.",
])
def test_stable_durations_and_event_anchors_remain_storable(text):
    assert parse_claims(draft(text=text), [row(text=text)], timephrase.utcnow())


@pytest.mark.parametrize(("link", "ids", "accepted"), [
    (None, [1], True),
    ({"source_id": 2, "adds": "the observed result"}, [1, 2], True),
    ({"source_id": 2}, [1, 2], False),
    (None, [1, 2], False),
    ({"source_id": 2, "adds": "a reason"}, [1, 3], False),
    ({"source_id": 1, "adds": "a reason"}, [1], False),
    ({"source_id": 9, "adds": "a reason"}, [1], False),
])
def test_digest_connects_only_the_evidence_selected_for_the_focus(link, ids, accepted):
    payload = json.loads(draft(source_ids=ids))
    payload["connection"] = link
    result = parse_claims(json.dumps(payload), [row(), row(2), row(3)], timephrase.utcnow())
    assert bool(result) is accepted


def test_verbatim_focus_does_not_gain_extra_support_from_a_retelling():
    sentence = "Noah reported a headache on November 5."
    payload = json.loads(draft(text=sentence, source_ids=[1, 2]))
    payload["connection"] = {"source_id": 2, "adds": "a retelling"}
    sources = [row(text=sentence), row(2, "Noah recounted the same episode.")]
    result = parse_claims(json.dumps(payload), sources, timephrase.utcnow())
    assert result["claims"][0]["source_ids"] == [1]


@pytest.mark.parametrize(("claim", "account"), [
    ("Noah closed the blinds because the radio was on.",
     "Noah closed the blinds and noticed the radio was on."),
    ("The radio prompted Noah to close the blinds.",
     "Noah closed the blinds and noticed the radio was on."),
    ("Noah changed seats because the bus was cold.",
     "Noah said he did not change seats because the bus was cold."),
    ("Noah sealed the parcel before weighing it.",
     "Noah weighed the parcel before sealing it."),
    ("The ink smudged, causing Noah to discard the print.",
     "Noah discarded the print. The ink smudged because of a spill on another sheet."),
])
def test_digest_preserves_the_account_when_a_draft_changes_the_link(claim, account):
    value = parse_claims(draft(text=claim), [row(text=account)], timephrase.utcnow())
    assert value["text"] == account
    assert value["claims"][0]["source_ids"] == [1]


@pytest.mark.parametrize(("account", "claim"), [
    ("Noah and Aiko tried playing duets.", "Noah and Aiko agreed to keep playing duets."),
    ("Aiko suggested another session.", "Noah and Aiko decided to continue the sessions."),
    ("Noah enjoyed the puzzle.", "Noah and Aiko made puzzles a weekly ritual."),
    ("Noah and Aiko agreed to go skating one more time.",
     "Noah and Aiko agreed to go skating every week."),
    ("Noah never agreed to more walks.", "Noah agreed to more walks."),
    ("Noah agreed to lend a guitar.", "Noah and Aiko agreed to lend a guitar."),
])
def test_digest_keeps_the_account_instead_of_an_inferred_agreement(account, claim):
    value = parse_claims(draft(text=claim, subject="relationship"),
                         [row(text=account)], timephrase.utcnow())
    assert value["text"] == account
    assert value["claims"][0]["source_ids"] == [1]


@pytest.mark.parametrize(("text", "kind", "subject"), [
    ("Noah and Aiko agreed to try swimming one more time.", "shared_moment", "relationship"),
    ("Aiko suggested trying a different route.", "self", "aiko"),
])
def test_verbatim_decision_or_offer_is_history_unless_source_is_a_plan(text, kind, subject):
    source = row(text=text, kind=kind)
    raw = draft("intention", text=text, subject=subject)
    value = parse_claims(raw, [source], timephrase.utcnow())
    assert value["text"] == text
    assert value["claims"][0]["scope"] == "history"
    source.temporal_type = "future_plan"
    assert parse_claims(raw, [source], timephrase.utcnow())["claims"][0]["scope"] == "intention"


def test_scope_repair_requires_the_actual_report():
    source = row(text="Noah suggested signing up for a trial.")
    for words in ("Noah suggested signing up.", "Noah agreed to sign up."):
        assert parse_claims(draft("intention", text=words), [source], timephrase.utcnow()) is None


def test_agreement_cannot_transfer_between_cited_activities():
    accounts = ["Noah and Aiko tried folding paper.", "Noah and Aiko agreed to keep a journal."]
    payload = json.loads(draft(text="Noah and Aiko agreed to keep folding paper.",
                               subject="relationship", source_ids=[1, 2]))
    payload["connection"] = {"source_id": 2, "adds": "an agreement"}
    value = parse_claims(json.dumps(payload), [row(1, accounts[0]), row(2, accounts[1])],
                         timephrase.utcnow())
    assert [(c["text"], c["source_ids"]) for c in value["claims"]] == [
        (accounts[0], [1]), (accounts[1], [2]),
    ]


@pytest.mark.parametrize("account", [
    "Noah and Aiko agreed to give duets one more try.",
    "Noah and Aiko decided to keep playing duets together.",
    "Noah and Aiko agreed to go walking if the path was dry.",
])
def test_digest_preserves_an_explicit_decision_in_its_original_scope(account):
    result = parse_claims(draft(text=account, subject="relationship"),
                          [row(text=account, kind="shared_moment")], timephrase.utcnow())
    assert result["text"] == account
    assert result["claims"][0]["subject"] == "relationship"


def test_recording_order_does_not_turn_two_events_into_one_sequence():
    accounts = ["Noah posted a letter at the station.", "Noah bought a map at the station."]
    sources = [row(1, accounts[0], age=600), row(2, accounts[1], age=1)]
    payload = json.loads(draft(text="Noah posted a letter, followed by buying a map.",
                               source_ids=[1, 2]))
    payload["connection"] = {"source_id": 2, "adds": "what came next"}
    value = parse_claims(json.dumps(payload), sources, timephrase.utcnow())
    assert [(c["text"], c["source_ids"]) for c in value["claims"]] == [
        (accounts[0], [1]), (accounts[1], [2]),
    ]


@pytest.mark.parametrize(("companion", "expected"), [
    ("Noah bought a ticket to a drum workshop.", {1}),
    ("The drum stopped rattling after Noah tightened that screw.", {1, 2}),
    ("Noah tested the drum screw and heard a clean tone.", {1, 2}),
])
def test_quoting_a_companion_needs_a_connection_to_this_event(companion, expected):
    focus = "Noah tightened a screw on his drum."
    payload = json.loads(draft(text=focus))
    payload["claims"].append(dict(payload["claims"][0], text=companion, source_ids=[2]))
    payload["connection"] = {"source_id": 2, "adds": companion}
    value = parse_claims(json.dumps(payload), [row(1, focus), row(2, companion)],
                         timephrase.utcnow())
    assert {mid for claim in value["claims"] for mid in claim["source_ids"]} == expected


def test_declared_relation_is_checked_even_when_the_verb_alone_carries_it():
    source = "Noah tested a felt pad and heard a quieter take."
    raw = draft(text="The felt pad silenced the recorder.", relation="cause")
    receipt = parse_claims(raw, [row(text=source)], timephrase.utcnow())
    assert receipt["text"] == source
    assert "relation" not in receipt["claims"][0]


def test_fallback_requires_a_standalone_account():
    raw = draft(text="Noah unplugged the cable because the lamp flickered.")
    for source in ("I unplugged the cable.", "She unplugged the cable.",
                   "Noah unplugged the cable yesterday."):
        assert parse_claims(raw, [row(text=source)], timephrase.utcnow()) is None


@pytest.mark.parametrize("account", [
    "Noah closed the blinds because the glare hurt his eyes.",
    "As a result of a downpour, Noah moved the chairs indoors.",
    "Noah weighed the parcel, then sealed it.",
])
def test_explicit_cause_and_event_order_remain_available(account):
    value = parse_claims(draft(text=account), [row(text=account)], timephrase.utcnow())
    assert value["text"] == account


@pytest.mark.parametrize("payload,sources", [
    (draft(source_ids=[99]), [row()]),
    (draft(subject="aiko"), [row()]),
    (draft("history"), [row(temporal="future_plan")]),
    (draft("current_state"), [row(temporal="ongoing", age=48)]),
    (draft("current_state"), [row(temporal="past_event")]),
    (draft("reported_pattern"), [row(), row(2)]),
    (draft("history", text="Noah's ongoing state is a headache."), [row()]),
    (draft("history"), [row(kind="goal_progress")]),
])
def test_summary_refuses_unlicensed_current_pattern_subject_and_execution(payload, sources):
    assert parse_claims(payload, sources, timephrase.utcnow()) is None


def test_current_state_cannot_ignore_later_resolution_and_expires_without_new_data():
    state = row(temporal="ongoing", age=3)
    resolved = row(2, "Noah's headache went away", age=1)
    now = timephrase.utcnow()
    assert parse_claims(draft("current_state"), [state, resolved], now) is None
    other_actor = row(2, "Aiko's headache went away", age=1, kind="self")
    assert parse_claims(draft("current_state"), [state, other_actor], now)
    unresolved = row(2, "Noah's headache has not resolved", age=1)
    assert parse_claims(draft("current_state"), [state, unresolved], now)
    value = parse_claims(draft("current_state"), [state], now)
    assert value and value["valid_until"]
    memory = SimpleNamespace(kind="topic_digest", metadata={"summary_claims": value},
                             temporal_type="durable")
    assert not _temporal_filter_drops(memory, now)
    assert _temporal_filter_drops(memory, now + timedelta(days=2))


def test_legitimate_intention_and_explicit_pattern_are_retained():
    now = timephrase.utcnow()
    assert parse_claims(draft("intention", text="Noah intended to visit the museum."),
                        [row(text="Noah intended to visit the museum", temporal="future_plan")],
                        now)
    assert parse_claims(draft("reported_pattern", text="Noah often goes walking."),
                        [row(text="Noah often goes walking")], now)


def test_expired_ongoing_memories_are_not_rendered_as_a_current_state():
    state = row(temporal="ongoing", age=72)
    state.relevance_until = (timephrase.utcnow() - timedelta(days=1)).isoformat()
    assert _temporal_filter_drops(state, timephrase.utcnow())
    assert "current applicability unknown" in timephrase.format_memory_line(state)
