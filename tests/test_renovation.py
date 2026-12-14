"""An existing fictional apartment, including pre-renovation mistakes."""
import json
from types import SimpleNamespace

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolError
from app.llm.tools.world_carry import PutItemTool


@pytest.fixture
def flat(tmp_path):
    path = tmp_path / "home.db"
    db = ChatDatabase(path)
    world = WorldStore(path)
    try:
        world.seed_default(user_display_name="Mira")
        world.ensure_home_bathroom()
        world.ensure_home_drinks()
        world.ensure_home_sketchbook()
        world.ensure_home_stretch_mat()
        world.ensure_home_lifecycle()
        world.ensure_home_kitchen()
        world.ensure_keepsake_box()
        yield world
    finally:
        world.close()
        db._get_conn().close()


def test_only_held_objects_can_be_put_down_and_legacy_kit_is_repaired(flat):
    bed = flat.get_location("bed").id
    flat.set_state(location_id=bed)
    kit = flat.find_item("bathroom fixtures")
    assert kit.home_location_id != bed
    conn = flat._get_conn()
    with conn:
        conn.execute("UPDATE world_items SET location_id=? WHERE id=?", (bed, kit.id))
    assert flat.ensure_home_bathroom()
    assert not flat.ensure_home_bathroom()
    assert flat.get_item(kit.id).state == kit.state
    assert flat.get_item(kit.id).location_id == kit.home_location_id
    tool = PutItemTool(SimpleNamespace(_world_store=flat))
    with pytest.raises(ToolError):
        tool.run({"item": "hairbrush"})
    assert not flat.put_down(kit.id)
    assert not flat.update_item(kit.id, location_id=bed)
    book = flat.find_item("scifi_paperback")
    with pytest.raises(ToolError):
        tool.run({"item": book.slug})
    flat.take_into_hands(book.id)
    assert json.loads(tool.run({"item": book.slug}))["ok"]
    assert flat.get_item(book.id).location_id == bed


def test_harvest_stacks_keep_individual_locations(flat):
    for slug in ("kitchenette", "bed"):
        flat.add_item(name="test herb", kind="food", consumable=True,
                      state={"from_plant": "herb"}, location_id=flat.get_location(slug).id)
    flat.consolidate_consumables()
    assert len([i for i in flat.list_items() if i.name == "test herb"]) == 2
