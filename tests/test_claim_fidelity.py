from types import SimpleNamespace

import numpy as np
import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.memory_store import MemoryStore
from app.core.memory.observation_receipts import longitudinal_sources_current
from app.core.memory.recall_records import memory_record


def admit(text, content, **extra):
    row = SimpleNamespace(id=1, role="user", session_id="s", content=text,
                          created_at="2026-10-01T12:00:00+00:00")
    value = {"kind": "event", "content": content, "temporal_type": "past_event",
             "evidence": [{"message_id": 1, "quote": text}], **extra}
    return admit_memory(value, [row], session_key="s", writer="extractor")


@pytest.mark.parametrize("source,content,accepted", [
    ("I planned to brush my teeth and I am back.", "Noah completed brushing his teeth", False),
    ("I brushed my teeth.", "Noah completed brushing his teeth", True),
    ("I finished the report.", "Noah completed the report", True),
    ("I have not finished the report.", "Noah completed the report", False),
    ("I will finish the report.", "Noah completed the report", False),
    ("I went for a walk.", "Noah often goes for walks", False),
    ("I often go for a walk.", "Noah often goes for walks", True),
    ("I prefer brief replies when tired.", "Noah prefers brief replies", False),
    ("I prefer brief replies when tired.", "Noah prefers brief replies when tired", True),
    ("I am back.", "Noah returned", True),
])
def test_source_fidelity_preserves_actual_actions_and_limits(source, content, accepted):
    assert admit(source, content).accepted == accepted


def test_inferred_meaning_is_tentative_and_keeps_its_basis():
    assert not admit("I am back.", "Noah completed the routine", basis="inferred").accepted
    value = admit("I am back.", "Noah may be ready to rest", basis="inferred")
    assert value.accepted and value.metadata["claim_fidelity"]["basis"] == "inferred"
    assert not admit("I am back.", "Noah returned", basis=[]).accepted


def test_announcement_citation_preserves_what_the_person_said_about_participating():
    report = "The badge looks like a sail. Separately, the race is on!"
    row = SimpleNamespace(id=1, role="user", session_id="s", content=report, created_at="")
    candidate = {"kind": "preference", "content": "Robin loves competing in races.",
                 "evidence": [{"message_id": 1, "quote": "the race is on!"}]}
    note, decision = admit_source_note(candidate, [row], session_key="s", writer="extractor",
                                       user_name="Robin")
    assert decision.accepted and note["content"] == 'Robin said, “Separately, the race is on!”'
    receipt, = decision.metadata["claim_fidelity"]["sources"]
    assert receipt["quote"] == "Separately, the race is on!"

    row.content += " I just raced in it."
    candidate.update(kind="event", content="Robin raced.", evidence=[
        {"message_id": 1, "quote": "I just raced in it."}])
    note, decision = admit_source_note(candidate, [row], session_key="s", writer="extractor",
                                       user_name="Robin")
    assert decision.accepted and note["content"] == f'Robin said, “{row.content}”'


def test_corrected_request_keeps_user_wording_when_the_paraphrase_borrows_an_old_detail():
    line = "During rehearsal, I prefer you to hum the note instead."
    row = SimpleNamespace(id=1, role="user", session_id="s", content=line,
                          created_at="2026-10-01T12:00:00+00:00")
    draft = {"kind": "preference", "content": "Robin prefers Aiko to hum the note on the piano.",
             "basis": "reported", "evidence": [{"message_id": 1, "quote": line}]}
    stored, decision = admit_source_note(draft, [row], session_key="s", writer="extractor",
                                         user_name="Robin")
    assert decision.accepted and decision.source_message_id == 1
    assert stored["content"] == f"Robin asked: {line}"
    assert decision.metadata["claim_fidelity"]["sources"][0]["quote"] == line


@pytest.mark.parametrize("answer,reply,linked", [
    ("Sounds good!", "Could you pronounce the word instead?", True),
    ("Sure, I'll spell the word.", "Actually, pronounce it instead.", True),
    ("Okay.", "During reading practice, please pronounce the word instead.", True),
    ("Okay.", "During reading practice, please also print the word.", False),
    ("Okay.", "For singing practice, please pronounce the word instead.", False),
    ("Okay.", "Maybe you could pronounce the word instead.", False),
    ("Okay.", "Actually, could he pronounce the word instead?", False),
    ("Okay.", "Actually, the band played instead.", False),
    ("Okay.", "Actually, please pronounce the word instead if I get stuck.", False),
    ("Shall I record it?", "Actually, please pronounce the word instead.", False),
])
def test_capture_links_only_complete_neighboring_requests(answer, reply, linked):
    from app.core.memory.request_wording import cited_change, immediate_changes, prepare_changes

    lines = ["For reading practice, I prefer you to spell the word.", answer, reply]
    rows = [SimpleNamespace(id=i, session_id="s", role="assistant" if i == 2 else "user",
                            content=line) for i, line in enumerate(lines, 1)]
    pairs = immediate_changes(rows)
    assert bool(pairs) == linked
    drafts = [{"kind": "preference", "basis": "reported",
               "evidence": [{"message_id": r.id, "quote": r.content}]} for r in rows[::2]]
    ordered = prepare_changes(drafts, pairs)
    assert bool(cited_change(ordered[0], pairs)) == linked
    assert not cited_change(drafts[0], pairs)
    assert not cited_change(drafts[1], pairs)
    rows[-1].session_id = "other"
    assert not immediate_changes(rows)


@pytest.mark.parametrize("index,basis", [(0, "explicit request"), (1, "reported")])
def test_one_complete_request_locates_a_revision_in_the_same_window(index, basis):
    from app.core.memory.request_wording import immediate_changes, prepare_changes

    lines = ["For packing, please read the list.", "Could you print the list instead?"]
    rows = [SimpleNamespace(id=i, session_id="s", role="user", content=line,
                            created_at="2026-10-01T12:00:00+00:00")
            for i, line in enumerate(lines, 1)]
    draft = dict(kind="preference", basis=basis, content="Robin wants both actions.",
                 evidence=[dict(message_id=index + 1, quote=lines[index])])
    pairs = immediate_changes(rows)
    [paired] = prepare_changes([draft], pairs)
    note, outcome = admit_source_note(paired, rows, session_key="s", writer="extractor",
                                      user_name="Robin", immediate_changes=pairs)
    assert outcome.accepted and outcome.metadata["request_change"] == {
        "earlier": 1, "replacement": 2}
    assert lines[1] in note["content"] and "read" not in note["content"]
    assert len(draft["evidence"]) == 1
    full = dict(paired, basis="explicit revision")
    assert prepare_changes([full, draft], pairs) == [paired]
    broken = dict(full, evidence=[full["evidence"][0], dict(message_id=2, quote="print")])
    assert prepare_changes([broken], pairs) == [broken]
    for override in (dict(evidence=[dict(message_id=index + 1, quote="the list")]),
                     dict(destination="working"), dict(basis="guess"), dict(event_time="later"),
                     dict(kind="self"), dict(supersedes_memory_id=55)):
        other = dict(draft, **override)
        assert prepare_changes([other], pairs) == [other]
    assert prepare_changes([draft], immediate_changes(rows[:1])) == [draft]


@pytest.mark.parametrize(("source", "quote", "content", "accepted"), [
    ("My case? That was yours. I fixed your clasp.", "My case? That was yours.",
     "Robin previously confused whose case it was.", False),
    ("I meant your case. I didn't know how to fix the clasp.", "I meant your case.",
     "Robin was confused about who the case belonged to.", False),
    ("You got the cases mixed up. I repaired yours.", "I repaired yours.",
     "Robin repaired Aiko's case.", True),
    ("I thought the broken case was mine. I mixed up the owners.", "the broken case was mine.",
     "Robin confused whose case was broken.", True),
    ('You said "I mixed them up." It was yours.', 'You said "I mixed them up."',
     "Robin mixed up the owners of the cases.", False),
    ("I mixed them up? I repaired yours.", "I mixed them up?",
     "Robin mixed up the owners of the cases.", False),
])
def test_owner_correction_and_admitted_mixup(source, quote, content, accepted):
    row = SimpleNamespace(id=3, role="user", session_id="s", content=source,
                          created_at="2026-10-01T12:00:00+00:00")
    candidate = {"kind": "event", "content": content, "basis": "reported",
                 "evidence": [{"message_id": 3, "quote": quote}]}
    _, decision = admit_source_note(candidate, [row], session_key="s", writer="extractor",
                                    user_name="Robin")
    assert decision.accepted is accepted
    if not accepted:
        assert decision.metadata["claim_fidelity_refusal"] == "unsupported_role_mixup"


@pytest.mark.parametrize("source,content", [
    ("I'm on the bus.", "Noah is currently travelling by bus."),
    ("I need an appointment around May next year.", "Noah needs an appointment next year."),
    ("We spoke four weeks ago.", "Noah spoke to Mira four weeks ago."),
])
def test_unanchored_extraction_is_refused_with_a_reason_instead_of_stored(source, content):
    result = admit(source, content)
    assert not result.accepted
    assert result.metadata["claim_fidelity_refusal"] == "relative_time"


def test_dated_paraphrase_can_retain_a_relative_source_quote():
    result = admit("I need an appointment around May next year.",
                   "Noah needs an appointment around May 2027.", temporal_type="future_plan")
    assert result.accepted
    assert "next year" in result.metadata["claim_fidelity"]["sources"][0]["quote"]


def test_event_time_requires_source_timing_and_does_not_inherit_model_precision():
    assert admit("I returned.", "Noah returned", event_time="2026-10-01T12:07:22Z"
                 ).metadata["claim_fidelity"]["event_time"] is None
    value = admit("I returned yesterday.", "Noah returned", event_time="2026-09-30T12:07:22Z",
                  event_time_evidence={"message_id": 1, "quote": "yesterday"})
    # The deadline helper intentionally supports a bounded vocabulary; the date
    # comes from the literal source and is explicitly day precision.
    receipt = value.metadata["claim_fidelity"]
    assert receipt["precision"] == "day"
    assert receipt["event_time"].startswith("2026-09-30T00:00:00")
    value = admit("I returned on September 30 at 18:30.", "Noah returned",
                  event_time_evidence={"message_id": 1, "quote": "September 30 at 18:30"})
    assert value.metadata["claim_fidelity"]["precision"] == "minute"
    assert "18:30" in value.metadata["claim_fidelity"]["event_time"]


def test_edited_testimony_invalidates_the_new_source_receipt(tmp_path):
    path = tmp_path / "sources.db"
    db = ChatDatabase(path)
    mid = db.add_message("s", "user", "I returned.")
    row = db.get_message_row(mid)
    value = admit_memory({"kind": "event", "content": "Noah returned",
        "evidence": [{"message_id": mid, "quote": row.content}]}, [row],
        session_key="s", writer="extractor")
    store = MemoryStore(path)
    try:
        memory = store.add("Noah returned", "event", np.ones(4), metadata=value.metadata)
        assert longitudinal_sources_current(memory, store)
        db.execute_commit("UPDATE messages SET content=? WHERE id=?", ("A correction", mid))
        assert not longitudinal_sources_current(memory, store)
        db.execute_commit("UPDATE messages SET content=?,created_at=? WHERE id=?",
                          (row.content, "2026-01-01T00:00:00Z", mid))
        assert not longitudinal_sources_current(memory, store)
        db.execute_commit("UPDATE messages SET created_at=? WHERE id=?", (row.created_at, mid))
        assert longitudinal_sources_current(memory, store)
    finally:
        store.close()


@pytest.mark.parametrize("phrase,day", [
    ("last Thursday", "2026-09-24"),
    ("Thursday", "2026-10-01"),
    ("on September 30 at 00:00", None),
])
def test_past_weekday_and_day_only_recall(phrase, day):
    quote = f"I returned {phrase}."
    receipt = admit(
        quote, "Noah returned", event_time_evidence={"message_id": 1, "quote": phrase},
    ).metadata["claim_fidelity"]
    row = SimpleNamespace(
        id=1, content="Noah returned", kind="event", temporal_type="past_event",
        created_at="2026-10-01T12:01:00Z", event_time=receipt["event_time"],
        metadata={"claim_fidelity": receipt},
    )
    packet = memory_record(row)
    if day:
        assert packet["event_time_precision"] == "day"
        assert packet["event_date"] == day
        assert packet["event_time"] is None
    else:
        assert packet["event_date"] is None
        assert packet["event_time_precision"] == "minute"
        assert "T00:00:00" in packet["event_time"]


def test_an_action_in_the_same_turn_is_not_a_second_request():
    claim = "Mira asks Aiko to hold the screen and turn the dial."
    result = admit("Hold the screen. *I turn the dial.*", claim)
    assert result.metadata["claim_fidelity_refusal"] == "speaker_action_as_request"
    assert admit("Please hold the screen and turn the dial.", claim).accepted
    assert admit("Hold the screen. I turn the dial.", "Mira turns the dial.").accepted
    assert admit("I turn the dial. You turn it next.", "Mira asks Aiko to turn it.").accepted


@pytest.mark.parametrize("reason, expected", [
    ("I used a notebook instead of the app.", False),
    ("I always plan early. I used a notebook instead of the app.", False),
    ("I did plan early like you suggested, but I used a notebook instead of the app.", False),
    ("I prefer paper. I used a notebook instead of the app.", True),
])
def test_one_substitution_does_not_make_a_preference(reason, expected):
    decision = admit(reason, "Mira prefers paper.", kind="preference", temporal_type="preference")
    assert decision.accepted == expected
    assert admit(reason, "Mira used a notebook instead of the app.").accepted


@pytest.mark.parametrize("writer", ["inline", "extractor"])
@pytest.mark.parametrize("context_only", [True, False])
def test_action_echo_cannot_import_the_questioners_motive(writer, context_only):
    def row(mid, role, content):
        return SimpleNamespace(id=mid, role=role, session_id="s", content=content,
                               created_at="2026-10-01T12:00:00+00:00")

    question = row(1, "assistant", "Do you cycle to work because you dislike traffic?")
    reply = row(2, "user", "Yes, I cycle to work.")
    candidate = {"kind": "preference", "content": "Robin cycles to work to avoid traffic.",
                 "temporal_type": "preference",
                 "evidence": [{"message_id": 2, "quote": reply.content}]}
    rows, context = ([reply], [question]) if context_only else ([question, reply], [])
    kw = dict(session_key="s", writer=writer, context_rows=context)
    note, decision = admit_source_note(candidate, rows, user_name="Robin", **kw)
    assert decision.accepted and decision.metadata["source_note_fallback"] == "borrowed_reason"
    assert note["content"] == 'Robin said, “Yes, I cycle to work.”'
    assert note["kind"] == "fact" and note["temporal_type"] == "durable"
    assert decision.metadata["admission"]["source_message_ids"] == [2]
    comparison = dict(candidate, content="Robin prefers cycling over driving.")
    note, checked = admit_source_note(comparison, rows, user_name="Robin", **kw)
    assert checked.accepted and checked.metadata["source_note_fallback"] == "borrowed_reason"
    assert note["content"] == 'Robin said, “Yes, I cycle to work.”'
    action = dict(candidate, kind="fact", content="Robin cycles to work.")
    assert admit_source_note(action, rows, **kw)[0] == action
    for reason in ("because I dislike traffic", "because I love the exercise"):
        reply.content = f"I cycle to work {reason}."
        full = dict(candidate, kind="fact", content=reply.content,
                    evidence=[{"message_id": 2, "quote": reply.content}])
        assert admit_memory(full, rows, **kw).accepted


@pytest.mark.parametrize("writer", ["inline", "extractor"])
def test_a_report_can_gain_detail_without_the_speaker_joining_in(writer):
    def row(mid, line):
        return SimpleNamespace(id=mid, role="user", session_id="s", content=line,
                               created_at="2026-10-01T12:00:00+00:00")

    first = row(1, "Noel's recital is on Friday.")
    detail = row(3, "It's a guitar recital.")
    rows = [first, detail]

    def admit_claim(text, *sources):
        claim = {"kind": "event", "content": text, "temporal_type": "future_plan",
                 "evidence": [{"message_id": r.id, "quote": r.content} for r in sources]}
        return admit_source_note(claim, rows, session_key="s", writer=writer, user_name="Mira")

    note, checked = admit_claim("Mira is attending Noel's guitar recital.", detail, first)
    assert checked.accepted
    assert note["content"] == 'Mira said, “Noel\'s recital is on Friday.” “It\'s a guitar recital.”'
    assert checked.metadata["admission"]["source_message_ids"] == [1, 3]
    assert note["temporal_type"] == "past_event"
    assert "hosting" not in admit_claim("Mira is hosting Noel's recital.", first)[0]["content"]
    assert "friend" not in admit_claim("Mira's friend Noel has a recital.", first)[0]["content"]
    for valid in ("Mira mentioned Noel's recital.", "Noel's guitar recital is on Friday."):
        assert admit_claim(valid, first, detail)[0]["content"] == valid
    detail.content = "I'm joining him."
    joined = "Mira is joining Noel's recital."
    note, checked = admit_claim(joined, first, detail)
    assert checked.accepted and note["content"] == joined
    detail.content = "He'll play guitar. I'll be there too."
    wrong = "Mira plans to play guitar."
    note, checked = admit_claim(wrong, detail)
    assert checked.accepted and note["content"] != wrong
    detail.content = "He'll play guitar. I'll play guitar too."
    assert admit_claim(wrong, detail)[0]["content"] == wrong
    detail.content = "My friend Noel will play guitar."
    friend = "Mira's friend Noel will play guitar."
    assert admit_claim(friend, detail)[0]["content"] == friend


def test_an_attendance_guess_cannot_promote_a_cropped_announcement():
    row = SimpleNamespace(id=1, role="user", session_id="s",
                          content="Pat's talk was moved to Friday. I'll miss it.",
                          created_at="2026-10-01T12:00:00+00:00")
    claim = {"kind": "event", "temporal_type": "future_plan",
             "content": "Lee will attend Pat's talk on Friday.",
             "evidence": [{"message_id": 1, "quote": "Pat's talk was moved to Friday."}]}
    _, checked = admit_source_note(claim, [row], session_key="s", writer="extractor",
                                   user_name="Lee")
    assert not checked.accepted
    assert checked.metadata["claim_fidelity_refusal"] == "reporter_role"
