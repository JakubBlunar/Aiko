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


def test_explicit_return_rechecks_the_pick_and_later_answers():
    request = "Which novel would you pick?"
    card = pick.offer(request).cards[0]
    pair = request, pick.reply({"pick": card.title}, [card])
    other = "I made a kite.", "What colour?"
    question = "Back to the book you picked, who wrote it?"
    answer = ask(question, pair, other)
    assert card.credit in answer
    assert not ask("Did you like it?", pair, other)
    assert card.url == ask("Where can I find it?", pair, other, (question, answer))
    assert "not sure" in ask("Where can I find it?", pair, other, (question, "Wrong."))
    assert not ask("Did you like it?", pair, other, (question, answer), other)
    assert "listing" in ask("About that novel you chose earlier - have you read it?",
                            pair, *([other] * 4))
    assert "not sure" in ask(question, pair, *([other] * 5))
    assert card.credit in ask(question, pair, pair, other)
    variation = request, pick.reply({"pick": card.title, "image": "a misty lane"}, [card])
    assert card.credit in ask(question, pair, variation, other)
    rival = pick.offer(request).cards[1]
    rival_pair = request, pick.reply({"pick": rival.title}, [rival])
    assert "not sure" in ask(question, pair, rival_pair, other)
    assert "not sure" in ask(question, pair, (request, "An uncertain reply."), other)
    assert "not sure" in ask(question, (request, "I mentioned a book."), other)
    assert "not sure" in ask(question)
    assert "didn't pick" in ask(question, (request, pick.reply({}, [card])), other)
    rows = history(pair, other)[:-1]
    assert "not sure" in reference_answer(question, (), None, "r", "r:1", 1, history=rows).reply


def test_indirect_return_needs_the_right_speaker_and_a_matching_question():
    request = "Which novel would you pick?"
    card = pick.offer(request).cards[0]
    pair = request, pick.reply({"pick": card.title}, [card])
    other = "I made a kite.", "What colour?"
    question = "That book you mentioned before — who wrote it?"
    credit = ask(question, pair, other)
    assert card.credit in credit
    assert ask("Where can I find it?", pair, other, (question, credit)) == card.url
    assert "not sure" in ask(question)
    assert "not sure" in ask(question, (request, "Never mind."), other)
    assert "Which title" in ask("Who wrote it?", pair, other)
    assert "Which title" in ask("That novel Noor recommended, who wrote it?", pair, other)
    assert not ask("That book you mentioned earlier, how was your day?", pair, other)
    assert not ask("Who wrote it?", pair, ("I wrote a story.", "Tell me more."))
    assert not ask("Did you like it?", pair, other)


def test_return_names_the_medium_without_reinterpreting_an_unrelated_question():
    request = "Which film would you pick?"
    card = pick.offer(request).cards[0]
    pair = request, pick.reply({"pick": card.title}, [card])
    other = "Which novel would you pick?", "I'll pass."
    assert card.url == ask("As for that movie you recommended, where can I find it?", pair, other)
    assert "not sure" in ask("Back to the song you chose, who wrote it?", pair)
    assert not ask("Back to that film you picked, what should we eat?", pair)
    assert not ask("Back to that film you picked, could you look it up?", pair)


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


def test_related_work_replaces_the_referent_and_cannot_loop_back():
    invitation = "Could you suggest an anime?"
    cards = pick.offer(invitation).cards
    first = invitation, pick.reply({"pick": cards[0].title}, cards)
    question = "What else did they direct?"
    other = ask(question, first)
    assert other == cards[1].description()
    pairs = first, (question, other)
    assert ask("Where can I find it?", *pairs) == cards[1].url
    saved = other.replace("“", '"').replace("”", '"')
    assert ask("Where can I find it?", first, (question, saved)) == cards[1].url
    assert "another matching" in ask("Anything else by them?", *pairs)
    assert "sure" in ask("Where can I find it?", first, (question, cards[0].description()))
    assert "only" in ask("What else did they compose?", first)
    assert "listing" in ask("Have you watched it?", *pairs)


def test_only_verified_offline_painting_picks_enter_the_credit_chain():
    from app.core.conversation.painting_choice import Card

    prompt = "Could you suggest a painting?"
    work = next(w for w in pick.candidates(prompt) if w.title.startswith("Garden"))
    line = Card.from_listing(work).describe("listing")
    assert work.credit in line
    pair = prompt, line
    follow = "What else did they paint?"
    other = ask(follow, pair)
    assert "Water Lilies" in other
    assert ask("Where can I find it?", pair, (follow, other)) == pick.another_credit(work).url
    seen = Card(work.title, work.credit, "A museum", work.url, "I saw a tree.")
    assert not pick.followup(follow, (), "", "", history((prompt, seen.describe("detail"))))


def test_another_work_requires_the_same_known_identity_and_role(monkeypatch):
    from dataclasses import replace

    from app.core.conversation import public_works

    first = public_works.find_work("the entertainer", "")
    pair = "Who composed The Entertainer?", first.description().replace("“", '"').replace("”", '"')
    assert "Maple Leaf Rag" in ask("Anything else by the same composer?", pair)
    assert "only" in ask("What else did they record?", pair)
    for other in (replace(first, title="Another work", creator_key="another-composer"),
                  replace(first, title="Another work", role="performer")):
        monkeypatch.setattr(public_works, "WORKS", (first, other))
        assert "another matching" in ask("Anything else by them?", pair)
    for line in ("Someone called Scott Joplin.", "I imagine someone playing it.",
                 "In our story, " + first.description()):
        assert not pick.followup("What else did they compose?", (), "", "",
                                 history((pair[0], line)))
