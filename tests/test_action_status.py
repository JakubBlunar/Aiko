from contextlib import closing

import pytest

from app.core.conversation.action_status import garden_status, previous_garden_action
from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore


@pytest.mark.parametrize(("question", "expected"), [
    ("Before I put the can away, did you water the lemon thyme, or is that still open?",
     "water_plant"),
    ("Did you get to water the basil?", "water_plant"),
    ("Have you already harvested the beans?", "harvest_plant"),
    ("Were you able to plant the lemon seeds?", "plant_seed"),
    ("Did you water the thyme, or not yet?", "water_plant"),
    ("Please water the lemon thyme.", ""),
    ("Can you water the thyme?", ""),
    ("Did you water the thyme? If not, please do.", ""),
    ("Did you harvest the beans or could you do that now?", ""),
    ("Did you plant the seeds and can you plant the others now?", ""),
    ("She asked, 'Did you water the basil?'", ""),
    ("What would you like to do with the thyme?", ""),
])
def test_prior_outcome_is_distinct_from_a_new_action(question, expected):
    assert previous_garden_action(question) == expected


def test_plant_status_uses_current_exact_source_and_replaces_actor(tmp_path):
    path = tmp_path / "chat.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        shelf = world.get_location("bookshelf")
        herb, _ = world.add_item(name="Lemon thyme", slug="lemon_thyme", kind="plant",
                                 location_id=shelf.id)
        question = "Did you water the lemon thyme?"
        assert "no verified watering time" in garden_status(question, db).guidance
        world.water_plant(herb.id, by_aiko=True)
        assert "You watered it at" in garden_status(question, db).guidance
        assert "no verified watering time" in garden_status("Did you water the thyme?", db).guidance
        world.water_plant(herb.id)
        guidance = garden_status(question, db).guidance
        assert "Watering was recorded" in guidance and "You watered it" not in guidance
        world.add_item(name="Lemon thyme", slug="another_thyme", kind="plant", location_id=shelf.id)
        assert "no verified watering time" in garden_status(question, db).guidance
