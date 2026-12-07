"""Two-party handoffs of existing drawing supplies, keyed by world item ID."""
import json

from app.core.infra import timephrase
from app.core.world.home_belongings import active_item

# Generic inventory edits must preserve a set someone else owns or is considering.
FREE_TO_REPURPOSE = (
    "id NOT IN (SELECT item_id FROM world_item_loans "
    "WHERE owner='user' OR owner<>holder OR proposed_by IS NOT NULL)"
)


def _actions(owner, holder, proposer, actor):
    if proposer:
        return ["cancel"] if proposer == actor else ["accept", "decline"]
    if owner != holder:
        return ["return"] if holder == actor else []
    return ["offer"] if actor == owner else ["request"]


def _menu(conn, actor):
    rows = conn.execute(
        "SELECT i.id,i.name,i.state_json,l.owner,l.holder,l.proposed_by,l.version,"
        "i.location_id,i.home_location_id FROM world_items i "
        "LEFT JOIN world_item_loans l ON l.item_id=i.id "
        "WHERE i.kind='art_supply' AND i.consumable=0 AND i.quantity=1 "
        "AND (l.holder='user' OR i.id IN (SELECT id FROM world_exposed_items)) "
        "AND (i.location_id IS NULL OR i.location_id IN (SELECT id FROM world_locations "
        "WHERE scene_id=(SELECT scene_id FROM world_state WHERE id=1))) ORDER BY i.id")
    items = []
    for iid, name, raw, owner, holder, proposer, version, spot, home in rows:
        try:
            state = json.loads(raw or "{}")
        except (ValueError, TypeError):
            continue
        materials = state.get("home_drawing_tools") if isinstance(state, dict) else None
        if (not isinstance(materials, list) or "pencil" not in materials
                or not active_item({"state": state})
                or (spot is None and home is None)):
            continue
        owner, holder = owner or "aiko", holder or "aiko"
        items.append({"id": iid, "name": name, "owner": owner, "holder": holder,
                      "proposed_by": proposer, "version": version or 0,
                      "actions": _actions(owner, holder, proposer, actor)})
    return items


class ItemLoansMixin:
    def drawing_loans(self, actor):
        return _menu(self._get_conn(), actor)

    def can_offer_personal_pencils(self):
        scene = self.current_scene()
        return bool(scene and scene.origin == "builtin" and not self._get_conn().execute(
            "SELECT 1 FROM world_item_loans WHERE owner='user' LIMIT 1").fetchone())

    def offer_personal_pencils(self):
        """Create the user's one explicitly supplied set. Reopening never renews an offer."""
        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                prior = conn.execute("SELECT item_id FROM world_item_loans WHERE owner='user'")
                if row := prior.fetchone():
                    return row[0]
                spot = conn.execute(
                    "SELECT l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
                    "JOIN world_state w ON w.scene_id=s.id AND w.id=1 "
                    "WHERE s.origin='builtin' AND l.slug='desk'").fetchone()
                if not spot:
                    raise ValueError("Offer your set while Aiko is in the apartment.")
                stamp = timephrase.utcnow().isoformat()
                state = {"home_drawing_tools": ["pencil", "eraser"], "home_essential": True}
                iid = conn.execute(
                    "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
                    "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
                    "VALUES ('personal_loan_pencils','personal pencil set',"
                    "'A pencil and eraser set on loan when accepted.','art_supply',0,1,?,?,?,"
                    "'loan',?,?)", (spot[0], spot[0], json.dumps(state), stamp, stamp)).lastrowid
                conn.execute(
                    "INSERT INTO world_item_loans(item_id,owner,holder,proposed_by,version)"
                    " VALUES (?,'user','user','user',1)", (iid,))
            self._reload_mirror()
        return iid

    def act_on_loan(self, actor, iid, version, action):
        if (actor not in {"aiko", "user"} or type(iid) is not int or type(version) is not int
                or not isinstance(action, str)):
            raise ValueError("Choose an item ID, version and action from the loan list.")
        conn = self._get_conn()
        with self._home_action_lock:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = next((r for r in _menu(conn, actor) if r["id"] == iid), None)
                if not row:
                    raise ValueError("That pencil set is unavailable here.")
                if row["version"] != version:
                    last = conn.execute("SELECT last_actor,last_action FROM world_item_loans "
                                        "WHERE item_id=?", (iid,)).fetchone()
                    if row["version"] == version + 1 and last == (actor, action):
                        conn.rollback()
                        self._reload_mirror()
                        return {**row, "already_applied": True}
                    raise ValueError("That loan has changed. Check its current state.")
                if action not in row["actions"]:
                    raise ValueError("That participant cannot take this action now.")
                owner, holder = row["owner"], row["holder"]
                proposer = actor if action in ("offer", "request") else None
                if action == "accept":
                    holder = "user" if owner == "aiko" else "aiko"
                elif action == "return":
                    holder = owner
                conn.execute(
                    "INSERT INTO world_item_loans(item_id,owner,holder,proposed_by,version,"
                    "last_actor,last_action) VALUES (?,?,?,?,?,?,?) ON CONFLICT(item_id) DO "
                    "UPDATE SET holder=excluded.holder,proposed_by=excluded.proposed_by,"
                    "version=excluded.version,last_actor=excluded.last_actor,"
                    "last_action=excluded.last_action",
                    (iid, owner, holder, proposer, version + 1, actor, action))
                if holder != row["holder"]:
                    # Hand a carried item back at its home spot. Invalidate old action tokens.
                    conn.execute(
                        "UPDATE world_items SET location_id=coalesce(location_id,home_location_id),"
                        "state_json=json_set(json_remove(state_json,'$.display'),"
                        "'$.home_action_revision',coalesce(json_extract(state_json,"
                        "'$.home_action_revision'),0)+1),updated_at=? WHERE id=?",
                        (timephrase.utcnow().isoformat(), iid))
                result = {**row, "holder": holder, "proposed_by": proposer, "version": version + 1,
                          "actions": _actions(owner, holder, proposer, actor),
                          "already_applied": False}
            self._reload_mirror()
        return result
