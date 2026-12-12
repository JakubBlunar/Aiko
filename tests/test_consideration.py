from dataclasses import dataclass

import pytest

from app.core.conversation.consideration import CHOICE_GUIDANCE, LIMIT_GUIDANCE, check_consideration


@dataclass
class Message:
    role: str
    content: str
    created_at: str = "2026-03-20T13:00:00Z"


WISH = "I'd love to take the window seat."
WHY = "I only offered the aisle because I thought you wanted more room."
OFFER = "We can take the aisle if you'd like."
HISTORY = [
    Message("user", "These are the seats on the ferry."), Message("assistant", WISH),
    Message("user", "We could take the aisle if you want."), Message("assistant", OFFER),
]
RECALL = "Looking back to the ferry, what did we each want?"


@pytest.mark.parametrize(("ending", "header"), [
    (WHY + " I'd love the window.", CHOICE_GUIDANCE),
    ("Either's fine.", CHOICE_GUIDANCE),
    (WHY + " But I need to leave early.", LIMIT_GUIDANCE),
    ("I need to take the aisle.", LIMIT_GUIDANCE),
])
def test_distinguishes_a_wish_from_an_offer_and_a_constraint(ending, header):
    direct = check_consideration(ending, HISTORY)
    assert direct.guidance.startswith(header) and not direct.reply
    rows = [*HISTORY, Message("user", ending), Message("assistant", "You love the aisle.")]
    later = check_consideration(RECALL, rows)
    assert f'You said, “{ending}”' in later.reply and f'I said, “{WISH}”' in later.reply
    assert "You love the aisle" not in later.guidance + later.reply
    assert not check_consideration(RECALL.replace("ferry", "opera"), rows).guidance
    assert not check_consideration(RECALL.replace("?", ", and can you write a song?"), rows).reply


def test_original_speakers_and_qualifications_matter():
    ending = WHY + " Had you said you wanted the aisle?"
    for own in [Message("user", WISH), Message("assistant", 'Jo said, "I want the aisle."'),
                Message("assistant", "I'd love the aisle if I could stretch my legs."),
                Message("assistant", WISH + " Actually, I changed my mind."),
                Message("assistant", WISH, created_at="2026-02-01T10:00:00Z")]:
        result = check_consideration(ending, [HISTORY[0], own, *HISTORY[2:]])
        assert "left my own preference open" in result.reply
    assert not check_consideration("Either's fine.", [HISTORY[-1]]).guidance
    assert not check_consideration(WHY, [Message("assistant", "Do you like your seat?")]).guidance
    assert not check_consideration('Robin wrote, "' + WHY + '"', HISTORY).guidance
    assert not check_consideration(WHY + " [[remember:the aisle]]", HISTORY).guidance


def test_later_user_revision_and_unrelated_questions_get_ordinary_reasoning():
    rows = [*HISTORY, Message("user", WHY), Message("assistant", "I see."),
            Message("user", "I changed my mind about the seats."), Message("assistant", "Okay.")]
    assert not check_consideration(RECALL, rows).guidance
    assert not check_consideration("I need to buy stamps.", HISTORY).guidance


def test_archived_choice_requires_same_owner_and_one_named_occasion(tmp_path):
    from contextlib import closing

    from app.core.infra import timephrase
    from app.core.infra.chat_database import ChatDatabase
    from scripts.longitudinal_reasoning_replay import NOW, seed_rows

    db = ChatDatabase(tmp_path / "choices.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def visit(owner, day):
            seed_rows(db, owner, [(day, r.role, r.content) for r in HISTORY] + [(day, "user", WHY)])

        def recall(owner):
            return check_consideration(RECALL, [], db=db, owner=owner, key=owner + ":new").reply

        visit("visitor", 2)
        assert not recall("mira")
        visit("mira", 3)
        assert WISH in recall("mira") and WHY in recall("mira")
        visit("mira", 9)
        assert "Which occasion" in recall("mira")
