"""Two participants, one household. Only the recipient can take an offer."""
from __future__ import annotations

from copy import deepcopy
import json

from app.core.infra import timephrase
from app.core.world.home_belongings import active_item
from app.core.world.home_drinks import HomeAction, _version, apply_drink_action, vessel_state
from app.core.world.home_sketches import drawing_hash, sketchbook_state, validate_drawing

GIFTS = "home.shared.gifts.v1"
COPY = "home.shared.drawing."


def gifts(conn):
    row = conn.execute("SELECT value FROM kv_meta WHERE key=?", (GIFTS,)).fetchone()
    return json.loads(row[0]) if row else []


def _write(conn, key, data, at):
    conn.execute("INSERT OR REPLACE INTO kv_meta(key,value,updated_at) VALUES (?,?,?)",
                 (key, json.dumps(data), at.isoformat()))


def drink_of(item):
    return (vessel_state(item) or {}).get("drink") or {}


def reserved(item):
    return drink_of(item).get("handoff") in ("offered", "held")


def note_actions(conn, items, places):
    """Offer one discoverable copy, bound to verified text and the spot of the original."""
    from types import SimpleNamespace

    from app.core.world.writing_practice import verified_revisions

    if not any(item["state"].get("creation_schema") for item in items):
        return
    saved = gifts(conn)
    if any(g["status"] == "offered" for g in saved):
        return
    used = {g["id"] for g in saved}
    for item in items:
        spot = item["location_id"]
        if spot not in places or not item["state"].get("creation_schema"):
            continue
        editions = verified_revisions(SimpleNamespace(state=item["state"]))
        if not editions:
            continue
        edition = editions[-1]
        key = edition["text_sha256"]
        if key in used or len(edition["text"]) > 500:
            continue
        yield HomeAction(
            "leave_note", item["id"], spot,
            f"left a copy of {edition['title']} at {places[spot]} for my companion to find",
            (_version(item),), parameters={
                "note_id": key, "title": edition["title"], "spot": places[spot],
                "revision": edition["revision"], "preview": edition["text"][:150],
            },
        )


def save_note(conn, action, item, at):
    edition = item["state"]["revisions"][-1]
    row = dict(id=action.parameters["note_id"], kind="note", status="offered",
               at=at.isoformat(), title=edition["title"], text=edition["text"],
               spot=action.parameters["spot"], location_id=action.location_id,
               item_id=item["id"], revision=edition["revision"])
    _write(conn, GIFTS, gifts(conn) + [row], at)
    return {"note_id": row["id"], "revision": row["revision"]}


def gift_actions(conn, items, locations, room):
    books = [item for item in items if (sketchbook_state(item) or {}).get("pages")]
    if not books:
        return []
    saved = gifts(conn)
    if any(row["status"] == "offered" for row in saved):
        return []
    used = {row["id"] for row in saved}
    local = {loc["id"] for loc in locations if loc["scene_id"] == room.get("scene_id")}
    options = []
    for book in books:
        spot = book["location_id"] or room.get("location_id")
        if spot not in local:
            continue
        for page in reversed(sketchbook_state(book)["pages"]):
            drawing = page["revisions"][-1]
            try:
                art = validate_drawing({k: drawing[k] for k in ("title", "strokes", "note")})
            except (KeyError, ValueError):
                continue
            key = drawing_hash(art)
            if key != drawing.get("sha256") or key in used:
                continue
            options.append(HomeAction(
                "offer_gift", book["id"], spot,
                f"offered a copy of my drawing “{art['title']}” as a gift",
                (_version(book),), parameters={"page_id": page["id"], "drawing_id": key,
                                               "title": art["title"]}))
            break
    return options


def save_offer(conn, action, book, at):
    pages = sketchbook_state(book)["pages"]
    page = next(p for p in pages if p["id"] == action.parameters["page_id"])
    drawing = page["revisions"][-1]
    key = action.parameters["drawing_id"]
    row = dict(id=key, title=drawing["title"], status="offered", at=at.isoformat(),
               book_id=book["id"], page_id=page["id"], revision=drawing["revision"])
    _write(conn, COPY + key, drawing, at)
    _write(conn, GIFTS, gifts(conn) + [row], at)
    return {"gift": row}


def recipient_choices(item):
    """IDs are bound to this exact drink and revision, distinct from Aiko's tools."""
    drink = drink_of(item)
    if not active_item(item) or not item["quantity"] or not drink.get("amount_ml"):
        return {}
    vessel = vessel_state(item)
    choices = ["take"] if drink.get("handoff") != "held" else []
    if reserved(item):
        choices.append("return")
    if drink.get("handoff") == "held":
        choices += (["open"] if vessel.get("has_lid") and vessel.get("lid_closed")
                    else ["sip", "finish"])
    return {verb: HomeAction("recipient_" + verb, item["id"], item["location_id"],
                             verb, (_version(item),)).token for verb in choices}


def _drink_change(item, verb, at):
    drink = drink_of(item)
    name = str(drink.get("name") or "drink")
    if verb in ("open", "sip"):
        action = HomeAction("sip_drink" if verb == "sip" else "toggle_lid",
                            item["id"], item["location_id"], verb, ())
        updated, = apply_drink_action(action, {item["id"]: item}, at)
    else:
        updated = deepcopy(item)
        if verb == "finish":
            vessel_state(updated).update(drink=None, clean=False)
        else:
            drink_of(updated)["handoff"] = "held" if verb == "take" else "returned"
    remaining = drink_of(updated).get("amount_ml", 0)
    consumed = drink["amount_ml"] - remaining
    previous = item["state"].get("recipient_action")
    total = previous.get("total_ml", 0) if isinstance(previous, dict) else 0
    if type(total) not in (int, float) or not 0 <= total <= 2000:
        total = 0
    event = dict(verb=verb, drink=name, at=at.isoformat(), consumed_ml=consumed,
                 total_ml=total + consumed,
                 remaining_ml=remaining)
    state = updated["state"]
    state["recipient_action"] = event
    state["home_action_revision"] = int(state.get("home_action_revision", 0)) + 1
    return state, event


class SharedTableMixin:
    def gift_drawing(self, key):
        row = self._get_conn().execute("SELECT value FROM kv_meta WHERE key=?",
                                       (COPY + key,)).fetchone()
        return json.loads(row[0]) if row else None

    def respond_to_offer(self, verb, token):
        from app.core.world.home_actions_mixin import RECEIPTS_KEY, save_receipts

        if not isinstance(token, str) or len(token) != 64 or not isinstance(verb, str):
            raise ValueError("Invalid handoff")
        at = timephrase.utcnow()
        conn = self._get_conn()
        with self._home_action_lock:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if verb in ("keep", "decline"):
                    records = gifts(conn)
                    row = next((r for r in records if r["id"] == token), None)
                    status = "kept" if verb == "keep" else "declined"
                    if not row or row["status"] not in ("offered", status):
                        raise ValueError("This gift is no longer available")
                    repeated = row["status"] == status
                    if not repeated:
                        row.update(status=status, answered_at=at.isoformat())
                        _write(conn, GIFTS, records, at)
                    result = {"gift": row, "already_applied": repeated}
                else:
                    prior = self.home_action_receipt(token)
                    if prior:
                        if prior.get("actor") != "user" or prior["action"] != verb:
                            raise ValueError("This is not your action")
                        result = {**prior, "already_applied": True}
                    else:
                        items, locations, room = self._home_rows(conn)
                        local = {loc["id"] for loc in locations
                                 if loc["scene_id"] == room["scene_id"]}
                        item = next((i for i in items if i["location_id"] in local
                                     and recipient_choices(i).get(verb) == token), None)
                        if not item:
                            raise ValueError("This drink has changed. Check the table again.")
                        state, event = _drink_change(item, verb, at)
                        conn.execute("UPDATE world_items SET state_json=?,updated_at=? WHERE id=?",
                                     (json.dumps(state), at.isoformat(), item["id"]))
                        result = dict(token=token, actor="user", action=verb, item_id=item["id"],
                                      **event)
                        old = conn.execute("SELECT value FROM kv_meta WHERE key=?",
                                           (RECEIPTS_KEY,)).fetchone()
                        save_receipts(conn, RECEIPTS_KEY,
                                      (json.loads(old[0]) if old else []) + [result], at)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            self._reload_mirror()
        return result
