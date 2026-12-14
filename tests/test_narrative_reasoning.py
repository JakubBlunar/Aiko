from contextlib import closing
from itertools import permutations

import pytest

from app.core.conversation.narrative_reasoning import check_timeline, timeline_guidance
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.narrative_reasoning_replay import FLASHBACK, HANDOFF, POCKET, RETURN, SPLIT, TIMELINE
from scripts.narrative_reasoning_replay import GIVEN_BACK, OTHER, PASS


@pytest.mark.parametrize("order", list(permutations((HANDOFF, GIVEN_BACK, PASS))))
def test_late_detail_keeps_the_named_return_separate_from_packing(order):
    assert check_timeline("Who has the key now?", order).reply == "You have it back."
    assert "haven't said where" in check_timeline("Where is the key now?", order).reply
    journey = check_timeline("Where was my pass on my way to rehearsal?", order).reply
    assert "in your bag" in journey


def test_same_time_can_have_two_transfers_but_an_unresolved_return_is_ambiguous():
    history = [POCKET, OTHER, HANDOFF]
    assert check_timeline("Who has the spare key now?", history).reply == "It's with Jo."
    assert check_timeline("Who has the pass now?", history).reply == "It's with Liv."
    assert not check_timeline("Who has it now?", history).reply
    assert not check_timeline("Who has the key now?", [RETURN, OTHER, HANDOFF]).reply
    assert check_timeline("Who has the key now?", [
        HANDOFF, OTHER.replace("pass", "brass key"), POCKET]).reply == "Which one do you mean?"
    assert not check_timeline("Who has the spare key now?", [
        HANDOFF, GIVEN_BACK.replace("spare key", "key")]).reply


@pytest.mark.parametrize("order", list(permutations((POCKET, HANDOFF, RETURN))))
def test_order_of_telling_does_not_change_the_requested_moment(order):
    history = order[::-1]
    assert check_timeline("Who has it now?", history).reply == "You have it back."
    assert check_timeline("Who had it at rehearsal?", history).reply == (
        "You handed it to Jo at rehearsal.")
    assert "in your coat" in check_timeline("Where was it on my way to rehearsal?", history).reply
    location = check_timeline("Where is the key now?", history).reply
    assert "haven't said where" in location and "coat" not in location
    assert check_timeline(order[-1] + " Who has it now?", history[1:]).reply == "You have it back."


@pytest.mark.parametrize(("label", "expected"), [
    ("packing last", "It's with Jo."), ("packing first", "It's with Jo."),
    ("only intended", "with Jo. The handoff was still a plan."),
    ("casual", "It's with Jo."), ("other occasion", "It's with Pia."),
])
def test_split_story_uses_the_named_item_and_the_reported_action(label, expected):
    _, history, question, _ = next(case for case in SPLIT if case[0] == label)
    assert expected in check_timeline(question, history[::-1]).reply


def test_ambiguous_stories_do_not_merge():
    for history in (
        [POCKET, "I handed Jo the spare key."],
        [POCKET, HANDOFF.replace("spare key", "pass")],
        [POCKET, HANDOFF.replace("rehearsal", "practice")],
        [HANDOFF, HANDOFF.replace("Jo", "Kai"), POCKET],
        [RETURN, HANDOFF.replace("Jo", "Kai"), POCKET],
        [RETURN, "We talked about something else.", HANDOFF],
        [RETURN, "After rehearsal I found a coin.", HANDOFF],
    ):
        assert not check_timeline("Who has it now?", history).reply
    assert not check_timeline("Where is the concert tonight?", [POCKET, HANDOFF]).guidance
    assert not check_timeline("Who had it at practice?", [POCKET, HANDOFF]).reply


def test_split_replay_uses_only_speaker_turns_in_the_normal_prompt(tmp_path):
    db = ChatDatabase(tmp_path / "split.db")
    with closing(db._get_conn()):
        persona = tmp_path / "persona.txt"
        persona.write_text("Answer briefly.", encoding="utf-8")
        assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        for statement in (RETURN, HANDOFF, POCKET):
            db.add_message("fiction", "user", statement)
            db.add_message("fiction", "assistant", "Did Kai take it?")
        question = "Who has it now?"
        mid = db.add_message("fiction", "user", question)
        _, telemetry = assembler.assemble_with_budget(
            "fiction", question, current_user_message_id=mid, context_window=8192,
            response_budget=240)
        assert telemetry.practical_reply_kind == "story_timeline"
        assert telemetry.decision_reply == "You have it back."


@pytest.mark.parametrize(("name", "history", "question", "expected"), TIMELINE)
def test_timeline_routing(name, history, question, expected):
    guidance = timeline_guidance(question, history[-1] if history else "")
    assert bool(guidance) == (name != "pivot")


def test_journey_and_unrelated_time_questions():
    assert "journey" in timeline_guidance("Where was it on my way to rehearsal?", FLASHBACK)
    assert not timeline_guidance("Where was your office before you moved?")
    assert not timeline_guidance("What time is it?", FLASHBACK)


def test_timeline_in_ordinary_followup(tmp_path):
    db = ChatDatabase(tmp_path / "timeline.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Answer briefly.", encoding="utf-8")
    assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
    db.add_message("fiction", "user", FLASHBACK)
    db.add_message("fiction", "assistant", "Go on.")
    q = "Who has the spare key now?"
    mid = db.add_message("fiction", "user", q)
    messages, telemetry = assembler.assemble_with_budget(
        "fiction", q, current_user_message_id=mid, context_window=8192, response_budget=240)
    assert "Put the reported events" in telemetry.system_prompt
    assert messages[-1] == {"role": "user", "content": q}
    assert not telemetry.story_read and telemetry.decision_reply == "It's with Jo."


def test_transfer_needs_a_matching_object_and_confirmed_returner():
    previous = "At dance class I handed Kim the folder."
    assert check_timeline("After dance class Kim gave it back. Who has the folder now?",
                          previous).reply == "You have it back."
    for mismatch in ("After practice Kim gave it back. Who has the folder now?",
                     "After dance class Ana gave it back. Who has the folder now?",
                     "After dance class Kim gave it back. Who has the pass now?",
                     "After dance class Kim almost gave it back. Who has the folder now?"):
        assert not check_timeline(mismatch, previous).reply


def test_forgotten_order_explained_only_for_matching_handoffs():
    account = ("I lent the folder to Nia at one lesson and to Kai at another lesson. "
               "I can't remember which lesson came first.")
    answer = check_timeline("Who last had the folder?", account)
    assert "Either Nia or Kai" in answer.reply and "?" not in answer.reply
    assert not check_timeline("Who last had the notebook?", account).reply
    assert not check_timeline("Who last had the folder?", account.replace("which lesson",
                                                                          "which concert")).reply
    assert not check_timeline(account + " Later I took it home. Who has the folder now?").reply


def test_ambiguous_return_cannot_resolve_a_named_items_holder():

    history = ("After rehearsal they gave it back.", "At rehearsal I handed Ren the chalk.",
               "At rehearsal I handed Jo the ruler.")
    reply = check_timeline("Who has the ruler now?", history).reply
    assert reply == "You handed the ruler to Jo. Which item came back?"


def test_earlier_packing_does_not_override_a_real_or_promised_return():
    given = "At practice I lent Sol the red cap."
    packed = "Before practice I packed the red cap."
    promise = "After practice Sol promised to give it back."
    question = "Who has the cap now?"
    for history in permutations([given, packed, promise]):
        assert "with Sol" in check_timeline(question, history).reply
    history = [packed, "After practice Sol gave it back.", given]
    assert check_timeline(question, history).reply == "You have it back."
    assert not check_timeline(question, [packed]).reply
    assert not check_timeline(question, [packed, promise, given.replace("Sol", "Jo")]).reply
    assert not check_timeline("Where is the cap now?", [packed, promise, given]).reply


def test_return_intentions_are_not_confirmed_transfers():
    from scripts.social_evidence_cases import L62

    for label, rows, question, _ in L62:
        for history in permutations(row[2] for row in rows):
            answer = check_timeline(question, history).reply
            if label in {"intention", "planned"}:
                assert "with Tia" in answer and "plan" in answer
            else:
                assert answer == "You have it back."
    different = ["At choir I lent Tia the green folder.",
                 "After choir Mel promised to return it to me."]
    assert not check_timeline(question, different).reply
