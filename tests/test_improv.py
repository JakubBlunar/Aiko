import pytest
from threading import Event

from app.core.conversation.improv import CONTRACT, DUET, IMPROV, LEAVE, improv_guidance, parts
from app.core.conversation.opinion_read import read_opinion
from app.core.session.turn_runner import TurnRunner
from scripts.improv_cases import HOTEL, K120, RADIO
from tests.test_opinion_read import Client


@pytest.mark.parametrize("case,history,question,_", K120)
def test_role_assignment_and_a_bounded_followup(case, history, question, _):
    prior = tuple(text for _, role, text in reversed(history) if role == "user")
    assert improv_guidance(question, prior) == {"both": DUET, "exit": LEAVE}.get(case, IMPROV)
    assert len(CONTRACT) + 2 <= len(IMPROV)


def test_roles_come_from_the_invitation_and_expire_on_a_pivot():
    assert parts(HOTEL) == {"i": "guest", "you": "clerk"}
    assert parts(RADIO) == {"i": "host", "you": "caller"}
    assert not improv_guidance("Guest: I'll stay.", ("New topic.", HOTEL))
    assert not improv_guidance("Clerk: I'll stay.", (HOTEL,))
    assert not improv_guidance("I'm going home.", (HOTEL,))
    assert not improv_guidance("She said “" + HOTEL + "”", ())
    assert not improv_guidance(HOTEL + " Play both roles.", ())
    assert improv_guidance("Out of character. What time is it?", (HOTEL,)) == LEAVE


def test_explicit_swap_needs_a_recent_matching_scene_and_respects_exits():
    from scripts.improv_cases import NEXT_TURNS

    turns = NEXT_TURNS["lobby"]
    swap, leave = turns[2][0], turns[3][0]
    assert improv_guidance(swap, (turns[1][0], turns[0][0], HOTEL)) == IMPROV
    assert improv_guidance(leave, (swap, turns[1][0], turns[0][0])) == LEAVE
    for recent in ((), (RADIO,), ("Out of character.", HOTEL), (RADIO, HOTEL)):
        assert not improv_guidance(swap, recent)


def test_acted_lines_do_not_dispatch_tools_or_emit_real_actions():
    runner = object.__new__(TurnRunner)
    runner._tool_gate_turns = 0
    assert not runner._gate_tool_pass(HOTEL, [], decision_reason="fictional_scene").run
    messages = [{"role": "system", "content": IMPROV}, {"role": "user", "content": HOTEL}]
    client = Client({"part": "clerk", "reply": "[[hum]Room 12. [[touch:pat]]"}, "stop")
    assert read_opinion(client, messages, IMPROV, model="test", options={},
                        stop_event=Event()) == "Room 12."
