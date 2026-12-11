from itertools import permutations

import pytest

from app.core.conversation.plan_recipients import check_recipients
from scripts.story_perspective_replay import SHIFT, VENUE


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
