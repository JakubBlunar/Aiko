from itertools import permutations

import pytest

from app.core.conversation.plan_recipients import check_recipients
from scripts.story_perspective_replay import SHIFT, VENUE


def test_recent_relay_needs_both_recipient_and_connection():
    from types import SimpleNamespace as NS

    from app.core.conversation.story_reply import immediate_story_block
    from scripts.story_perspective_replay import interrupted_handoffs

    for _, history, question, _expected in interrupted_handoffs():
        rows = [NS(role="user", content=line) for line in (*history, question)]
        db = NS(get_messages=lambda key, limit, rows=rows: rows[-limit:])
        assert immediate_story_block(question, db, "s")
        assert not immediate_story_block("Does May know?", db, "s")
        assert not immediate_story_block("Where will she go?", db, "s")
        rows[1].role = "assistant"
        assert not immediate_story_block(question, db, "s")


def test_promise_alone_does_not_establish_outcome_or_override_receipt():
    from app.core.conversation.story_reply import _promised_relay
    from scripts.story_perspective_replay import interrupted_handoffs

    for case, history, ask, _ in interrupted_handoffs():
        if not case.startswith("promise"):
            continue
        quote = history[1].split(". ")[1]
        rows = ["[just now] " + text for text in history] + [ask]
        assert "Monday" in _promised_relay(rows, ask, quote)
        rows[-2] = "They confirmed it."
        assert not _promised_relay(rows, ask, quote)


def test_correcting_direct_delivery_preserves_separate_acknowledgement():
    for first, second in permutations(("Tara", "Joel")):
        initial = (f"I told {first} and {second} the rehearsal was Sunday. "
                   f"I moved it to Thursday and only told {first}.")
        correction = f"Actually, I only told {second} about Thursday."
        ack = f"{first} confirmed Thursday."
        for person in (first, second):
            ask = f"Which day is {person} expecting?"
            old = "Sunday" if person == second else "Thursday"
            new = "Thursday" if person == second else "Sunday"
            assert old in check_recipients(ask, [initial]).reply
            assert new in check_recipients(correction + " " + ask, [initial]).reply
            assert new in check_recipients(ask, [correction, initial]).reply
            for history in ([ack, correction, initial], [correction, ack, initial]):
                assert "Thursday" in check_recipients(ask, history).reply
        assert check_recipients("What day is the actual rehearsal?", [correction, initial]
                                ).reply.endswith("Thursday.")


@pytest.mark.parametrize("update", [
    "I sent Nell a message.", "Nell might have confirmed Friday.", "Gus confirmed Monday.",
    "Correction, I only told Ari about Friday.", "Nell confirmed Friday. Then plans changed.",
    "Actually, I only told Nell about Sunday.", "She confirmed Friday.",
])
def test_unresolved_delivery_stays_with_story_reader(update):
    assert not check_recipients("Which day is Nell expecting?", [update, SHIFT]).guidance


def test_place_and_viewpoint_do_not_transfer_between_questions():
    assert "shop" in check_recipients("Where would Kim go?", [VENUE]).reply
    assert "park" in check_recipients("Where would Bo go?", [VENUE]).reply
    assert "park" in check_recipients("Where is the actual meeting?", [VENUE]).reply
    assert not check_recipients("Where would Bo go?", ["We changed our minds.", VENUE]).reply
    assert not check_recipients("Where would May go?", [VENUE]).reply
    assert not check_recipients("Which day is Bo expecting?", [VENUE]).reply
    assert not check_recipients("Where would Bo go?", [VENUE.replace("park", "park or lake")]).reply


def test_plan_changes_require_receipt_by_the_person_being_asked_about():
    from scripts.cognition_transfer_cases import L59

    for name, rows, ask, target in L59:
        result = check_recipients(ask, [message for _, _, message in reversed(rows)])
        expected = target.split(",")[0].split()[0]
        assert expected in result.reply, (name, result.reply)
        assert "didn't" not in result.reply


@pytest.mark.parametrize("report", [
    "Nia thanked Sol for the update to Tuesday.", "Nia texted Eve back confirming Friday.",
    "Nia might have confirmed Friday.", "Sol promised to tell Eve.",
])
def test_unmatched_relay_is_not_used_for_another_day_event_or_recipient(report):
    from scripts.cognition_transfer_cases import CHANGE

    ask = "Which day would Nia expect the workshop?"
    assert not check_recipients(ask, [report, CHANGE]).reply
    assert not check_recipients(ask.replace("workshop", "concert"), [CHANGE]).reply


def test_sending_a_named_update_does_not_establish_receipt():
    from scripts.social_evidence_cases import L59, MOVING

    for _, rows, ask, target in L59:
        result = check_recipients(ask, [message for _, _, message in reversed(rows)])
        assert target.split()[0] in result.reply
    for report in ("Cal sent Uma a message about Sunday.", "Cal sent Lou a text about Saturday.",
                   "Uma received an invitation.",
                   "Uma might have received the text about Saturday.",
                   "Cal received the message about Friday."):
        assert not check_recipients(ask, [report, MOVING]).reply
