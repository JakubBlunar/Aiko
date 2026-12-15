from dataclasses import replace
from datetime import date
import random
from types import SimpleNamespace

from app.core.conversation.public_geography import OUTLETS, geography_answer
from app.core.conversation.public_works import WORKS, choices, find_work, shared_credit
from app.core.conversation.reference_answer import reference_answer
from app.core.infra import timephrase
from app.core.world import idle_catalogue


def ask(text):
    db = SimpleNamespace(messages_in_range=lambda *args, **kwargs: [])
    return reference_answer(text, (), db, "m", "m:later", 3).reply or ""


def test_catalogue_provenance_and_exact_roles():
    for item in (*WORKS, *OUTLETS):
        assert item.url.startswith("https://") and date.fromisoformat(item.checked)
    assert "Miyazaki" in ask("Who directed the anime film Spirited Away?")
    assert "Chaplin" in ask("Who directed the movie Modern Times?")
    assert "Miyazaki" not in ask("Who wrote Spirited Away?")
    assert "Chaplin" not in ask("Who directed the anime Modern Times?")
    assert "Chaplin" not in ask("Is Modern Times a real filmstrip?")
    assert "Scott Joplin" in ask("Who composed The Entertainer?")
    assert "Monet" in ask("Who painted Garden at Sainte-Adresse?")
    assert "firsthand" in ask("Have you seen the movie My Neighbor Totoro?")
    assert "Miyazaki" in choices("Could you recommend an anime?")
    assert "Chaplin" not in choices("Could you recommend an anime?")
    assert "Miyazaki" in choices("Which movie would you pick for me?")
    assert "gkids.com" in ask("Where can I find My Neighbor Totoro?")


def test_everyday_credits_keep_the_requested_role_and_medium():
    assert "Wells" in ask("Who was The Time Machine written by?")
    assert "Miyazaki" in ask("Do you know who directed Spirited Away?")
    assert "Monet" in ask("Remind me, who painted Garden at Sainte-Adresse?")
    assert "Scott Joplin" in ask("Who’s the composer of The Entertainer?")
    assert "Lennon-McCartney" in ask("Who is the songwriter of Blackbird?")
    assert "Lennon" not in ask("Who is the author of Blackbird?")
    assert "Austen" not in ask("Who's the songwriter of Pride and Prejudice?")
    assert "Chaplin" not in ask("Who was the composer of Modern Times?")
    assert "Miyazaki" not in ask("Who's the author of the book Spirited Away?")
    assert "Miyazaki" not in ask("Could you look up who directed Spirited Away?")


def test_same_role_requires_a_curated_identity_and_distinct_work():
    work = find_work("spirited away", "")
    assert not work.shares_credit(replace(work, creator_key="another-person"))
    assert not work.shares_credit(replace(work, role="writer"))
    assert "Totoro" in ask("Which other anime has the same director as Spirited Away?")
    assert "Entertainer" in ask("What other composition has the same composer as Maple Leaf Rag?")
    assert "Water Lilies" in ask("Which other painting shares the same artist as "
                                "Garden at Sainte-Adresse?")
    assert not shared_credit("Which other anime has the same composer as Spirited Away?")
    assert "another matching" in ask("What other film has the same director as Modern Times?")


def test_return_can_bring_a_separate_credit_by_the_same_person():
    menu = {"Spirited Away": find_work("spirited away", "")}
    choice = dict(activity="browse_catalogue", entry="Spirited Away", revisit=True)
    plan = idle_catalogue.select(choice, menu, SimpleNamespace(id=2))
    now = timephrase.utcnow()
    journal = [dict(key=plan.key, at=now.isoformat(), **plan.next_interest)]
    options = idle_catalogue.options({}, journal, now, random.Random(17))
    assert set(options) == {"Spirited Away", "My Neighbor Totoro"}


def test_only_directed_edges_and_only_as_far_as_requested():
    direct = ask("Where does the Anacostia River flow into?")
    assert "Potomac" in direct and "Chesapeake" not in direct
    chain = ask("Where does the Anacostia River flow into, and then what?")
    assert "Potomac" in chain and "Chesapeake" in chain and "Geological Survey" in chain
    assert "next step" in ask("Where does the Potomac River empty into and then what?")
    assert "usgs.gov" in geography_answer("What's your source for the Potomac River's outlet?")
    assert not geography_answer("Where does the Chesapeake Bay flow into?")
    assert not geography_answer("Where does the Upper Potomac River flow into?")
    assert not geography_answer("Where does my imaginary Potomac River flow into?")
