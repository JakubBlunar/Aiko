"""Author and deliver sealed packages without exposing drafts to the companion."""
from __future__ import annotations

from datetime import date
import hashlib
import json
from uuid import uuid4

from app.core.infra import timephrase


def insert_item(conn, *, name, kind, spot, state, stamp, giver, description="", slug=None):
    return conn.execute(
        "INSERT INTO world_items (slug,name,description,kind,location_id,home_location_id,"
        "state_json,given_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (slug or "item_" + uuid4().hex, name, description, kind, spot, spot,
         json.dumps(state, ensure_ascii=False), giver, stamp, stamp),
    ).lastrowid


def _text(payload, key, limit, required=False):
    value = payload.get(key, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"Invalid {key} (maximum {limit} characters)")
    return value.strip()


def deliver_due(conn, now):
    rows = conn.execute(
        "SELECT p.box_id,i.name FROM world_packages p JOIN world_items i ON i.id=p.box_id "
        "WHERE delivered_at IS NULL AND cancelled_at IS NULL AND due_on<=? "
        "ORDER BY due_on,p.box_id",
        (now.astimezone().date().isoformat(),),
    ).fetchall()
    for iid, name in rows:
        stamp = now.isoformat()
        tree = conn.execute("SELECT i.id,i.location_id FROM world_season_members m "
                            "JOIN world_items i ON i.id=m.item_id "
                            "JOIN world_locations l ON l.id=i.location_id "
                            "JOIN world_scenes s ON s.id=l.scene_id "
                            "WHERE m.piece='tree' AND s.origin='builtin'").fetchone()
        if tree:
            conn.execute("UPDATE world_items SET location_id=?,home_location_id=?,"
                         "state_json=json_set(json_remove(state_json,'$.under_tree_on_delivery'),"
                         "'$.display',json(?)) WHERE id=? AND "
                         "json_extract(state_json,'$.under_tree_on_delivery')=1",
                         (tree[1], tree[1], json.dumps({"anchor_id": tree[0], "relation": "under"}),
                          iid))
        conn.execute("UPDATE world_items SET state_json=json_set(json_remove(state_json,"
                     "'$.under_tree_on_delivery'),'$.box.delivered_at',?) WHERE id=?", (stamp, iid))
        conn.execute("UPDATE world_packages SET delivered_at=? WHERE box_id=?", (stamp, iid))
        # The existing notice worker reads only the exterior, exactly as with a direct gift.
        conn.execute("INSERT INTO kv_meta(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) "
                     "DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",
                     ("world.last_user_gift", json.dumps({"id": iid, "name": name, "at": stamp,
                                                          "package_exterior": True}), stamp))
    return len(rows)


class ApartmentMixin:
    def apartment_settings(self):
        from app.core.world.seasonal_apartment import settings

        return settings(self._get_conn())

    def apartment_due(self, now):
        from app.core.world.seasonal_apartment import due

        return due(self._get_conn(), now)

    def reconcile_apartment(self, *, config=None, now=None):
        from app.core.world.seasonal_apartment import configure, reconcile

        now = now or timephrase.utcnow()
        conn = self._get_conn()
        with self._home_action_lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            if config is not None:
                configure(conn, config, now)
            changed = reconcile(conn, now)
            conn.commit()
            if changed:
                self._reload_mirror()
        return changed

    def prepare_package(self, payload):
        name = _text(payload, "name", 100, True)
        tag = _text(payload, "tag", 300)
        key = _text(payload, "request_key", 100, True)
        children = payload.get("contents")
        if not isinstance(children, list) or not 1 <= len(children) <= 8:
            raise ValueError("A package holds one to eight items")
        now = timephrase.utcnow()
        due = _text(payload, "deliver_on", 10)
        if due and date.fromisoformat(due).isoformat() != due:
            raise ValueError("Delivery dates use YYYY-MM-DD")
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        conn = self._get_conn()
        with self._home_action_lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            prior = conn.execute("SELECT box_id,request_digest,cancelled_at FROM world_packages "
                                 "WHERE request_key=?", (key,)).fetchone()
            if prior:
                if digest != prior[1]:
                    raise ValueError("This delivery request already has different contents")
                if prior[2]:
                    raise ValueError("This delivery was cancelled")
                return {"id": prior[0], "already_prepared": True}
            spot = payload.get("location_id")
            if type(spot) is not int or not conn.execute(
                "SELECT 1 FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
                "WHERE l.id=? AND s.origin='builtin'", (spot,),
            ).fetchone():
                raise ValueError("Choose an apartment spot")
            state = {"gift_wrapping": True, "box": {"open": False,
                     "together": payload.get("together") is True}}
            if payload.get("under_tree") is True:
                state["under_tree_on_delivery"] = True
            stamp = now.isoformat()
            box_id = insert_item(conn, name=name, kind="container", spot=spot, state=state,
                                 stamp=stamp, giver="user", description=tag)
            delivery_day = due or now.astimezone().date().isoformat()
            conn.execute("INSERT INTO world_packages(box_id,request_key,due_on,request_digest) "
                         "VALUES(?,?,?,?)", (box_id, key, delivery_day, digest))
            for child in children:
                if not isinstance(child, dict):
                    raise ValueError("Invalid enclosed item")
                title = _text(child, "name", 100, True)
                kind = child.get("kind")
                if kind not in ("card", "soft_furnishing", "keepsake", "toy"):
                    raise ValueError("Choose a supported gift item type")
                body = _text(child, "text", 4000, required=kind == "card")
                desc = _text(child, "description", 500)
                props = {"personal_card": True} if kind == "card" else {}
                props["wrapped_in"] = box_id
                if kind == "soft_furnishing":
                    props["soft_furnishing"] = True
                iid = insert_item(conn, name=title, kind="toy" if kind == "toy" else "keepsake",
                                  spot=None, state=props, stamp=stamp, giver="user",
                                  description=desc)
                conn.execute("INSERT INTO world_box_contents VALUES(?,?)", (iid, box_id))
                if kind == "card":
                    conn.execute("INSERT INTO world_card_text VALUES(?,?)", (iid, body))
            from app.core.world.seasonal_apartment import reconcile

            changed = reconcile(conn, now)
            delivered = conn.execute("SELECT delivered_at FROM world_packages WHERE box_id=?",
                                     (box_id,)).fetchone()[0]
            conn.commit()
            self._reload_mirror()
        return {"id": box_id, "delivered": bool(delivered), "room_changed": changed}

    def cancel_package(self, box_id: int) -> bool:
        conn = self._get_conn()
        with self._home_action_lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT delivered_at,cancelled_at FROM world_packages WHERE box_id=?", (box_id,),
            ).fetchone()
            if row is None:
                return False
            if row[0]:
                raise ValueError("This package has already been delivered.")
            if not row[1]:
                conn.execute("UPDATE world_packages SET cancelled_at=? WHERE box_id=?",
                             (timephrase.utcnow().isoformat(), box_id))
        return True

    def authored_packages(self):
        conn = self._get_conn()
        result = []
        for iid, name, due, at, seen, cancelled in conn.execute(
            "SELECT i.id,i.name,p.due_on,p.delivered_at,p.first_opened_at,p.cancelled_at "
            "FROM world_packages p "
            "JOIN world_items i ON i.id=p.box_id ORDER BY p.box_id DESC",
        ):
            children = conn.execute(
                "SELECT i.name,t.body FROM world_box_contents c JOIN world_items i "
                "ON i.id=c.item_id LEFT JOIN world_card_text t ON t.item_id=i.id "
                "WHERE c.box_id=? ORDER BY i.id", (iid,),
            )
            result.append({"id": iid, "name": name, "deliver_on": due, "delivered_at": at,
                           "cancelled_at": cancelled, "opened_at": seen,
                           "contents": [{"name": n, "text": t}
                                                          for n, t in children]})
        return result

    def rearrangeable_boxes(self):
        """Only the giver sees the current inventory of a closed box."""
        from app.core.world.apartment_objects import contents

        conn = self._get_conn()
        rows = conn.execute(
            "SELECT i.id,i.name,l.scene_id FROM world_exposed_items i "
            "JOIN world_locations l ON l.id=i.location_id WHERE i.kind='container' "
            "AND COALESCE(json_extract(i.state_json,'$.box.open'),0)=0 "
            "AND COALESCE(json_extract(i.state_json,'$.home_lifecycle.status'),'') "
            "NOT IN ('stored','discarded') AND (json_extract(i.state_json,'$.gift_wrapping') "
            "IS NOT 1 OR json_extract(i.state_json,'$.box.first_seen_at') IS NOT NULL) "
            "ORDER BY i.id")
        return [{"id": iid, "name": name, "scene_id": scene, "contents": contents(conn, iid)}
                for iid, name, scene in rows]

    def rearrange_boxes(self, source_id, destination_id, item_id):
        """Move one possession privately. Aiko's previous observations remain historical."""
        if (any(type(i) is not int for i in (source_id, destination_id, item_id))
                or source_id == destination_id):
            raise ValueError("Choose two different closed boxes and an item")
        conn = self._get_conn()
        with self._home_action_lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            boxes = {b["id"]: b for b in self.rearrangeable_boxes()}
            source, dest = boxes.get(source_id), boxes.get(destination_id)
            if not source or not dest or source["scene_id"] != dest["scene_id"]:
                raise ValueError("Choose closed boxes in the same scene")
            if any(child["id"] == item_id for child in dest["contents"]):
                return
            if len(dest["contents"]) >= 8:
                raise ValueError("The destination box is full")
            moved = conn.execute("UPDATE world_box_contents SET box_id=? "
                                 "WHERE box_id=? AND item_id=?",
                                 (destination_id, source_id, item_id))
            if not moved.rowcount:
                raise ValueError("That item is no longer in the source box")
