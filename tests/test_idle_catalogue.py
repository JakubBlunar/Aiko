"""An offered title is never a completed experience."""
from datetime import datetime, timedelta, timezone
import random
from types import SimpleNamespace

from app.core.world import idle_catalogue, idle_continuity

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
DESK = SimpleNamespace(id=76)


def options(journal=(), *labels):
    refs = {str(i): label for i, label in enumerate(labels)}
    return idle_catalogue.options(refs, journal, NOW, random.Random(4))


def test_offer_and_checked_choice_are_separate():
    assert not options([], "I enjoy baking bread")
    menu = options([], "I enjoy music by Scott Joplin")
    assert len(menu) <= 2 and "Maple Leaf Rag" in menu
    assert "I enjoy" not in idle_catalogue.prompt(menu)
    choice = dict(activity="browse_catalogue", entry="Maple Leaf Rag", revisit=True)
    for invalid in ({"entry": "Unlisted"}, {"revisit": "no"}, {"changed_item": "book"},
                    {"activity": "reading"}, {"entry": []}, {"credit": "Somebody"}):
        assert idle_catalogue.select(choice | invalid, menu, DESK) is None
    assert idle_catalogue.select(choice, menu, None) is None
    assert idle_catalogue.select(choice, {}, DESK) is None
    plan = idle_catalogue.select(choice, menu, DESK)
    assert plan.aiko_location_id == DESK.id and plan.precomposed
    assert not plan.item_effect and not plan.home_action_token
    assert "Scott Joplin" in plan.summary and "listened" not in plan.summary


def test_revisit_is_short_lived_and_source_bound():
    menu = options([], "I enjoy books.")
    title = next(iter(menu))
    choice = dict(activity="browse_catalogue", entry=title, revisit=True)
    plan = idle_catalogue.select(choice, menu, DESK)
    entry = dict(key=plan.key, at=NOW.isoformat())
    idle_continuity.record(entry, plan.next_interest, [], None)
    assert entry["catalogue"]["work"]["url"] == menu[title].url
    assert title in options([entry])
    assert not options([entry, {"key": "stretching"}])
    assert not options([dict(entry, at=(NOW - timedelta(days=2)).isoformat())])
    assert not options([dict(entry, interrupted=True)])
    entry["catalogue"]["work"]["credit"] = "Changed"
    assert not options([entry])
    no = idle_catalogue.select(dict(choice, revisit=False), menu, DESK)
    idle_continuity.record(entry, no.next_interest, [], None)
    assert not options([entry], "I enjoy books.")
    interrupted = dict(key=plan.key, interrupted=True)
    idle_continuity.record(interrupted, plan.next_interest, [], None)
    assert "catalogue" not in interrupted


def test_interest_can_cross_media_and_leave_room_for_a_detour():
    assert not options([], "you dislike gardens")
    assert not options([], "I no longer enjoy writing.")
    assert not options([], "I like taking time for myself")
    for interest, target in [
        ("gardens", "Garden at Sainte-Adresse"),
        ("drawing bridges", "Bridge over a Pond of Water Lilies"),
    ]:
        for seed in range(10):
            menu = idle_catalogue.options({"a": "you like " + interest}, [], NOW,
                                          random.Random(seed))
            assert target in menu and len(menu) == 2
            assert any(w.kind != "painting" for w in menu.values())
    for activity, medium in [("writing", "book"), ("sketching", "painting")]:
        assert medium in {w.kind for w in options([], "you like " + activity).values()}


def test_novelty_uses_completed_inspections_and_respects_a_requested_return():
    taste = "you like books"
    menu = options([], taste)
    title = next(w.title for w in menu.values() if w.kind == "book")
    choice = dict(activity="browse_catalogue", entry=title, revisit=True)
    plan = idle_catalogue.select(choice, menu, DESK)
    row = dict(key=plan.key, at=NOW.isoformat())
    idle_continuity.record(row, plan.next_interest, [], None)
    assert title in options([row], taste)
    journal = [row, {"key": "stretching"}]
    assert title not in options(journal, taste)
    assert title in options([dict(row, interrupted=True), journal[-1]], taste)
    assert title in options([dict(row, catalogue={}), journal[-1]], taste)
