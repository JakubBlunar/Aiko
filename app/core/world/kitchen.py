"""Add the kitchen in place. The existing location is still the drink and harvest hub."""
import json

from app.core.infra import timephrase

DESCRIPTION = ("A kitchen with a wide windowsill above the sink, a work counter, "
               "a cupboard and a small table with a stool.")
FIXTURES = ("kitchen_sink", "kitchen_cupboard")


def install(conn, *, renovation):
    """Inside the household write lock. Preserve custom labels and individual possessions."""
    room = conn.execute(
        "SELECT l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
        "WHERE s.origin='builtin' AND l.slug='kitchenette' LIMIT 1"
    ).fetchone()
    if not room:
        return False
    spot = room[0]
    existing = {slug for slug, in conn.execute(
        "SELECT slug FROM world_items WHERE location_id=? AND given_by='household' "
        "AND json_extract(state_json,'$.kitchen_fixture')=1", (spot,))}
    if set(FIXTURES) <= existing:
        return False
    conn.execute(
        "UPDATE world_locations SET name=CASE WHEN name='the kitchenette' THEN 'the kitchen' "
        "ELSE name END, description=CASE WHEN description=? THEN ? ELSE description END WHERE id=?",
        ("a tiny corner with a kettle, mugs, and a cookie jar", DESCRIPTION, spot),
    )
    at = timephrase.utcnow().isoformat()
    kitchen = {
        "surfaces": {
            "windowsill": {"name": "kitchen windowsill above the sink", "capacity": 3},
            "counter": {"name": "kitchen counter", "capacity": 3},
            "table": {"name": "kitchen table", "capacity": 2},
        },
        "pots": 2, "installed_at": at, "renovation": renovation,
    }
    for slug, name, kind, description, state in (
        ("kitchen_sink", "kitchen sink", "furniture", DESCRIPTION, {"home_kitchen": kitchen}),
        ("kitchen_cupboard", "kitchen cupboard", "container",
         "A fitted cupboard for small belongings.", {"box": {"open": False}}),
    ):
        if slug in existing:
            continue
        state.update(home_essential=True, kitchen_fixture=True)
        conn.execute(
            "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
            "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
            "VALUES (?,?,?,?,0,1,?,?,?,'household',?,?)",
            (slug, name, description, kind, spot, spot, json.dumps(state), at, at),
        )
    return True
