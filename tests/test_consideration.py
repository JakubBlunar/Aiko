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


def test_combined_wish_and_offer_preserve_only_the_unconditional_wish():
    from scripts.cognition_transfer_cases import OFFER, REASON

    rows = [Message("assistant", OFFER[0][2])]
    current = check_consideration(REASON + "Either works for me.", rows)
    assert '"your earlier personal preference": ["I\'d love to hear the reading"]' in (
        current.guidance)
    assert not check_consideration("What should I cook?", rows).guidance
    conditional = "I'd love to leave if you're tired, but we can stay if you prefer."
    response = check_consideration(REASON, [Message("assistant", conditional)])
    assert '"your earlier personal preference": []' in response.guidance


@pytest.mark.parametrize(("timing", "short"), [
    ("My only train leaves in two minutes and the talk is ten minutes long.", True),
    ("I have 1 hour left and the tour takes seventy-five minutes.", True),
    ("I have sixty seconds left but the call lasts 2 minutes.", True),
    ("I have twenty minutes left and the talk takes 20 minutes.", False),
    ("I have 50 minutes and the talk takes 15 minutes.", False),
    ("If I have 5 minutes left and the talk takes 15 minutes.", False),
    ("I have 5 minutes left and the talk takes 15 minutes. Actually I have 30.", False),
    ("Their train leaves in two minutes and the talk lasts ten minutes.", False),
])
def test_time_pressure_requires_a_real_conflict_in_the_speakers_own_window(timing, short):
    answer = check_consideration(WHY + " " + timing + " Shall we stay?", HISTORY)
    assert answer.guidance.startswith(LIMIT_GUIDANCE if short else CHOICE_GUIDANCE)
    assert ("won't fit" in answer.reply) == short
    assert bool(answer.reply) == short


def test_immediate_priority_does_not_decide_somebody_elses_availability():
    from scripts.cognition_transfer_cases import LIMITS
    for label, rows, text, _ in LIMITS:
        history = [Message(role, words) for _, role, words in rows]
        result = check_consideration(text, history)
        if label in {"confirmed", "hope alone"}:
            assert "I'd love to hear the reading" in result.reply
            assert ("said they'd wait fifteen minutes" in result.reply) == (label == "confirmed")
            assert ("wouldn't count" in result.reply) == (label == "hope alone")
            continue
        if label in {"tentative", "agreed"}:
            assert ("said they'd wait." in result.reply) == (label == "agreed")
            assert ("wouldn't count" in result.reply) == (label == "tentative")
            continue
        assert result.guidance.startswith(LIMIT_GUIDANCE)
        assert result.reply and "wait" not in result.reply and "stay" not in result.reply
        if label == "pickup":
            assert "pick up Eli" in result.reply
        if label == "deadline":
            assert "submit your entry" in result.reply


@pytest.mark.parametrize("detail", [
    "I must leave now if the others are ready.",
    "I need to leave now. Actually they extended the deadline.",
    "I have to leave now or in five minutes.",
    "I have to leave now. Can you check the timetable?",
    "I need to leave now. They've agreed to wait. Should we stay?",
    "If I have to leave now, should we stay?",
])
def test_urgent_acknowledgment_yields_to_conditions_changes_and_new_requests(detail):
    assert not check_consideration(WHY + " " + detail, HISTORY).reply


def test_only_compare_a_confirmed_wait_with_an_explicit_duration():
    from scripts.cognition_checkpoint_cases import L91

    for (_, rows, text, _), marker in zip(
            L91, ("5 minutes short", "no time to spare", "wouldn't count"), strict=True):
        result = check_consideration(text, [Message(*rows[0][1:])])
        assert marker in result.reply and "love to hear" in result.reply
    _, rows, text, _ = L91[0]
    history = [Message(*rows[0][1:])]
    assert "itself fits" in check_consideration(text.replace("ten minutes", "1 hour"),
                                               history).reply
    assert "1 second short" in check_consideration(text.replace("ten minutes", "899 seconds"),
                                                  history).reply
    assert "short" not in check_consideration(text.replace("15 minutes", "15"), history).reply


def test_agreement_without_length_is_only_missing_one_piece():
    from scripts.creative_boundary_cases import CONCERT, L91

    history = [Message(*CONCERT[0][1:])]
    for label, _, ask, _ in L91:
        reply = check_consideration(ask, history).reply
        assert "love to hear the duet" in reply
        assert reply.endswith("?") == (label == "how long")
        if label == "how long":
            assert "they'd wait." in reply and "full 8 minutes" in reply
            shortened = ask.replace("8 minutes", "6 seconds")
            assert "full 6 seconds" in check_consideration(shortened, history).reply
            no_unit = ask.replace("8 minutes", "8")
            assert "full 8" not in check_consideration(no_unit, history).reply


@pytest.mark.parametrize("offer", [
    "Let's try the aisle if that works for you.",
    "We could take the aisle if this suits you.",
    "I'm happy to take the aisle if it's easier for you.",
])
def test_an_offer_for_convenience_is_not_a_personal_wish(offer):
    history = HISTORY[:-1] + [Message("assistant", offer)]
    closing = WHY + " I'd love the window."
    assert check_consideration(closing, history).guidance.startswith(CHOICE_GUIDANCE)
    rows = history + [Message("user", closing), Message("assistant", "Okay.")]
    assert WISH in check_consideration(RECALL, rows).reply
    history[-1] = Message("assistant", "Let's take the aisle if the window is broken.")
    assert not check_consideration(closing, history).guidance


def test_two_fresh_wishes_displace_the_courtesy_option_for_this_read_only():
    from app.core.conversation.consideration import STATED_WISHES

    line = WHY + " I'd love the window."
    guide = check_consideration(line, HISTORY).guidance
    assert STATED_WISHES in guide and "aisle" not in guide and WISH in guide
    for extra in (" if it's warm.", " unless it's taken.", " But I need to leave soon."):
        text = line[:-1] + extra
        assert STATED_WISHES not in check_consideration(text, HISTORY).guidance


def test_a_direct_question_can_return_to_the_wish_without_overriding_limits():
    rows = HISTORY + [Message("user", WHY + " I'd love the window."),
                      Message("assistant", "I'm happy to take the aisle for you.")]
    assert check_consideration("What would you prefer yourself?", rows).reply == WISH
    assert not check_consideration("I need the aisle.", rows).reply
    rows[-1] = Message("assistant", "I've changed my mind.")
    assert not check_consideration("What suits you?", rows).reply
