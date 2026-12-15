"""An offline recommendation can travel through a short conversation."""
from types import SimpleNamespace

import pytest

from app.core.conversation import work_choice as pick
from app.core.conversation.reference_answer import reference_answer


def history(*pairs):
    return [SimpleNamespace(role=role, content=line, created_at="2026-12-01T10:00:00Z")
            for pair in pairs for role, line in zip(("user", "assistant"), pair, strict=True)]


def ask(text, *pairs):
    return reference_answer(text, (), None, "r", "r:1", 1, history=history(*pairs)).reply


def test_a_choice_can_share_an_image_but_cannot_supply_a_credit():
    offer = pick.offer("Which novel would you pick?")
    assert len(offer.cards) == 3 and len(pick.CONTRACT) + 2 <= len(pick.GUIDE)
    for result in [None, {}, {"pick": True}, {"pick": -1}, {"pick": 4}, {"pick": 0}]:
        assert "pass" in pick.reply(result, offer.cards)
    line = pick.reply({"pick": "The Time Machine", "credit": "Mira",
                       "image": "A spiral of clocks"}, offer.cards)
    assert "Time Machine" in line and "Wells" in line and "Mira" not in line
    assert "picture a spiral of clocks" in line
    for unsafe in ("I read it", "[[remember:a book]]", "dust. A true story.", None):
        result = {"pick": offer.cards[0].title, "image": unsafe}
        assert "picture" not in pick.reply(result, offer.cards)


@pytest.mark.parametrize("invitation, question, unsupported", [
    ("Could you suggest a song?", "Who performed it?", "George Harrison"),
    ("Could you pick an anime?", "Who composed it?", "Miyazaki"),
    ("Which book would you recommend?", "Who illustrated it?", "Arnim"),
])
def test_followup_role_and_experience_are_separate(invitation, question, unsupported):
    offer = pick.offer(invitation)
    pair = invitation, pick.reply({"pick": offer.cards[0].title}, offer.cards)
    answer = ask(question, pair)
    assert "only" in answer and unsupported not in answer
    assert "listing" in ask("Did you like it?", pair, (question, answer))
    assert "listing" in ask("Have you seen it?", pair)
    assert "didn't pick" in ask(question, (invitation, pick.reply({"pick": 0}, offer.cards)))


def test_question_chain_rechecks_each_exchange_and_stops_at_a_topic_change():
    prompt = "Could you suggest a book?"
    cards = pick.offer(prompt).cards
    line = pick.reply({"pick": cards[0].title, "image": "a kite in the rain"}, cards)
    pair = prompt, line
    credit = ask("Who wrote it?", pair)
    assert cards[0].credit in credit
    assert ask("And where can I find it?", pair, ("Who wrote it?", credit)) == cards[0].url
    assert "sure" in ask("Where can I find it?", pair, ("Who wrote it?", "Another person."))
    assert "sure" in ask("Where can I find it?", (prompt, line.replace("April", "March")))
    assert not pick.followup("Who wrote it?", (), "", "",
                             history(pair, ("How about dinner?", "Sure.")))
    assert not pick.followup("Who wrote Pride and Prejudice?", (), "", "", history(pair))
    assert not pick.followup("Who wrote it?", (), "", "", [])
