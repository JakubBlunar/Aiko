from dataclasses import asdict

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "fiction.db"
    db = ChatDatabase(path)
    world = WorldStore(path)
    try:
        world.seed_default()
        world.ensure_home_drinks()
        yield world
    finally:
        world.close()
        db._get_conn().close()


def test_kitchen_upgrade_preserves_belongings_and_is_repeatable(home):
    room = home.get_location("kitchenette")
    previous = {i.id: asdict(i) for i in home.list_items()}
    assert home.ensure_home_kitchen(renovation=True)
    assert not home.ensure_home_kitchen(renovation=True)
    assert home.get_location("kitchenette").id == room.id
    assert home.get_location("kitchenette").name == "the kitchen"
    assert all(asdict(home.get_item(i)) == row for i, row in previous.items())
    sink = home.find_item("kitchen sink")
    assert sink.state["home_kitchen"]["renovation"]
    cupboard = home.find_item("kitchen cupboard")
    for item in (sink, cupboard):
        assert not home.remove_item(item.id)
        assert not home.update_item(item.id, location_id=None)
        assert not home.take_into_hands(item.id)
    home.seed_default(force=True)
    home.reset_home_life()
    assert not home.find_item("kitchen sink").state["home_kitchen"]["renovation"]
    assert len([i for i in home.list_items() if i.state.get("kitchen_fixture")]) == 2
