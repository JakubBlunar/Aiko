from types import SimpleNamespace as NS

import pytest

from app.core.conversation.recall_question import with_recall_scope
from app.core.memory.activity_reports import (
    feature_reminder, literal_update, reason_report, regular_return, separate_aspirations,
)
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.name_scope import news_reminder


def test_relationship_reminder_requires_attributed_news():
    line = "My neighbour Jo won the contest!"
    assert news_reminder([NS(role="user", content=line)])
    assert not news_reminder([NS(role="assistant", content=line)])
    assert not news_reminder([NS(role="user", content="Jo won the contest!")])
    assert not news_reminder([NS(role="user", content="My neighbour Jo could win.")])


@pytest.mark.parametrize("line", [
    "I take the train to read books.",
    "I also take the train to save time.",
    "I'm very used to climbing stairs. It's part of my routine.",
    "I've been putting off visiting the tower for months.",
    "I felt uneasy about the tower.",
    "I finally visited the tower.",
    "The back room has no heating.",
    "The entrance to the main hall is covered.",
])
def test_scoped_updates_replace_an_inferred_claim_with_the_direct_statement(line):
    row = NS(id=5, role="user", session_id="s", content=line)
    note = dict(kind="fact", content="Jo feels proud and confident.",
                evidence=[dict(message_id=5, quote=line)])
    saved = literal_update(note, [row], "s", "Jo")
    assert saved["content"] == f'Jo said, “{line}”'
    assert literal_update(note, [row], "other", "Jo") is note
    for data in (dict(observation={}), dict(evidence=[]), dict(basis="imagined"),
                 dict(destination="working"), dict(contextual_relation={}),
                 dict(evidence=[dict(message_id=5, quote=line[:10])])):
        other = {**note, **data}
        assert literal_update(other, [row], "s", "Jo") is other


def test_feature_reminder_does_not_treat_a_guess_or_comparison_as_a_description():
    assert feature_reminder([NS(role="user", content="The garden path has shade.")])
    assert not feature_reminder([
        NS(role="assistant", content="The garden path has shade."),
        NS(role="user", content="The garden path is better."),
        NS(role="user", content="The garden path might have shade."),
    ])


def test_correction_guidance_leaves_the_details_open():
    line = "It was you who booked the cabin, not me."
    messages = [dict(role="user", content=line)]
    assert "motive" in with_recall_scope(messages, line)[0]["content"]
    assert with_recall_scope(messages, "Who booked the cabin?") is messages
    line = "You pinned the photo to my jacket."
    reply = with_recall_scope([dict(role="user", content=line)], line)
    assert "I pinned the photo to your jacket." in reply[0]["content"]


@pytest.mark.parametrize(("words", "kind", "temporal"), [
    ("Yes, I walk to work because I like the quiet.", "fact", "durable"),
    ("I chose the corner because I love the light.", "event", "past_event"),
    ("I bought the lamp to see the keys.", "event", "past_event"),
    ("I prefer the corner because I like the quiet.", "preference", "preference"),
])
def test_taste_in_the_reason_does_not_change_the_action(words, kind, temporal):
    row = NS(id=5, role="user", session_id="s", content=words)
    note = dict(kind="preference", temporal_type="preference", content="Jo likes music.",
                evidence=[dict(message_id=5, quote=words)])
    saved = literal_update(note, [row], "s", "Jo")
    assert (saved["kind"], saved["temporal_type"]) == (kind, temporal)
    assert saved["content"] == f'Jo said, “{words}”'


def test_wrong_basis_only_recovers_a_complete_cited_decision():
    words = "I picked the window seat to see the mountains."
    row = NS(id=5, role="user", session_id="s", content=words)
    note = dict(kind="event", basis="stated", content="Jo wants a cheap seat.",
                evidence=[dict(message_id=5, quote=words)])
    saved = literal_update(note, [row], "s", "Jo")
    assert saved["basis"] == "reported" and saved["content"] == f'Jo said, “{words}”'
    assert literal_update(note, [row], "other", "Jo") is note
    row.content = words + " Or so my sister thinks."
    assert literal_update(note, [row], "s", "Jo") is note


def test_destinations_do_not_establish_a_reason():
    assert not reason_report("I moved my seat to the left.")
    assert not reason_report("I also took the letter to my office.")
    assert reason_report("Actually I moved my desk to save space.")


def test_schedule_needs_an_assertion():
    assert regular_return("We swim every week again.")
    for modal in ["might", "won't", "never", "hope to", "would", "no longer"]:
        assert not regular_return(f"We {modal} swim every week again.")


@pytest.mark.parametrize("line", [
    "My feet hurt after walking another mile.",
    "I meant that same mile when I said my feet hurt.",
])
def test_another_instance_or_the_same_instance_keeps_its_qualifier(line):
    row = NS(id=5, role="user", session_id="s", content=line,
             created_at="2026-04-04T10:00:00+00:00")
    note = dict(kind="fact", content="Jo's feet hurt after walking miles.",
                evidence=[dict(message_id=5, quote=line)])
    saved, verdict = admit_source_note(note, [row], session_key="s", writer="extractor",
                                       user_name="Jo")
    assert verdict.accepted and line in saved["content"]
    assert saved["temporal_type"] == "past_event"


def test_completed_weekday_drops_calculated_prose_and_keeps_shared_actor():
    line = "We visited the museum on Tuesday."
    row = NS(id=5, role="user", session_id="s", content=line,
             created_at="2026-04-04T10:00:00+00:00")
    note = dict(kind="event", content="Jo visited the museum on Tuesday, April 7, 2026.",
                evidence=[dict(message_id=5, quote=line)])
    saved, verdict = admit_source_note(note, [row], session_key="s", writer="extractor",
                                       user_name="Jo")
    assert verdict.accepted and saved["content"] == f'Jo said, “{line}”'
    assert verdict.metadata["claim_fidelity"]["event_time"].startswith("2026-03-31")


def test_a_step_and_an_aspiration_do_not_supply_a_reason_or_restart():
    rows = [NS(id=i, role="user", session_id="s", content=text,
               created_at="2026-04-04T10:00:00+00:00")
            for i, text in enumerate(("I used to take photographs.",
                                      "I rented a lens again. I hope to exhibit my work."), 1)]
    evidence = [dict(message_id=row.id, quote=row.content) for row in rows]
    note = dict(kind="fact", content="Jo rented a lens to exhibit photos.", evidence=evidence)
    split = separate_aspirations([note, dict(note, evidence=evidence[1:])], rows, "s", "Jo")
    assert len(split) == 2
    for row, item in zip(rows, split, strict=True):
        assert item["content"] == f'Jo said, “{row.content}”'
        assert item["evidence"] == [evidence[row.id - 1]]
        assert item["temporal_type"] == "past_event"
        assert admit_source_note(item, rows, writer="extractor", session_key="s",
                                 user_name="Jo")[1].accepted


@pytest.mark.parametrize("line", [
    "I rented a lens again. I hope to exhibit my work.",
    "I rented a lens today. I hope to exhibit my work.",
    "I rented a lens because I want to exhibit my work.",
])
def test_never_bypass_invalid_or_uncited_evidence(line):
    row = NS(id=5, role="user", session_id="s", content=line)
    note = dict(kind="event", content="Jo took photos.",
                evidence=[dict(message_id=5, quote="I tried a lens.")])
    assert separate_aspirations([note], [row], "s", "Jo") == [note]
    note["evidence"][0]["quote"] = line
    assert separate_aspirations([note], [row], "other", "Jo") == [note]
    if "today" in line or "because" in line:
        assert separate_aspirations([note], [row], "s", "Jo") == [note]


def test_scope_can_follow_recall_without_changing_the_question_or_tool_output():
    q = "Do I still swim with the club? What have I said about my plans?"
    messages = [dict(role="user", content=q), dict(role="assistant", tool_calls=[{}]),
                dict(role="tool", name="recall", content="{}")]
    updated = with_recall_scope(messages, q)
    assert "schedule" in updated[0]["content"]
    assert messages[0]["content"] == q
    assert updated[1:] == messages[1:]
    unrelated = "Do I still have time to catch the bus?"
    original = [dict(role="user", content=unrelated)]
    assert with_recall_scope(original, unrelated) is original
