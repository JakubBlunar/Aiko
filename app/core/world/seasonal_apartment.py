"""Calendar availability for a small, rearrangeable Christmas kit."""
from __future__ import annotations

from datetime import date
import json

from app.core.world.apartment_mixin import deliver_due, insert_item

SETTINGS = "world.christmas_kit.v1"
DEFAULT = {"enabled": False, "start": "12-01", "end": "01-06", "cycle": None, "layout": {}}
PIECES = {
    "tree": ("Christmas tree", "window_seat"),
    "star": ("folded paper star", "bookshelf"),
    "ribbon": ("red velvet ribbon", "bookshelf"),
    "lights": ("string of Christmas lights", "bookshelf"),
}
DISPLAY_SPOTS = ("bookshelf", "window_seat", "beanbag", "desk")


def settings(conn):
    row = conn.execute("SELECT value FROM kv_meta WHERE key=?", (SETTINGS,)).fetchone()
    return {**DEFAULT, **(json.loads(row[0]) if row else {})}


def save(conn, config, at):
    conn.execute("INSERT INTO kv_meta(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) "
                 "DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",
                 (SETTINGS, json.dumps(config), at.isoformat()))


def season_cycle(config, day):
    if not config["enabled"]:
        return None
    md = day.strftime("%m-%d")
    start, end = config["start"], config["end"]
    if start <= end:
        return day.year if start <= md <= end else None
    if md >= start:
        return day.year
    return day.year - 1 if md <= end else None


def configure(conn, payload, at):
    config = settings(conn)
    if type(payload.get("enabled")) is not bool:
        raise ValueError("Choose whether the Christmas kit is enabled")
    for key in ("start", "end"):
        value = payload.get(key, config[key])
        if (not isinstance(value, str)
                or date.fromisoformat("2001-" + value).isoformat()[5:] != value):
            raise ValueError("Season dates use MM-DD")
        config[key] = value
    config["enabled"] = payload["enabled"]
    save(conn, config, at)


def due(conn, now):
    day = now.astimezone().date()
    config = settings(conn)
    return config["cycle"] != season_cycle(config, day) or bool(conn.execute(
        "SELECT 1 FROM world_packages WHERE delivered_at IS NULL AND cancelled_at IS NULL "
        "AND due_on<=? LIMIT 1",
        (day.isoformat(),),
    ).fetchone())


def reconcile(conn, now):
    config = settings(conn)
    wanted = season_cycle(config, now.astimezone().date())
    changed = False
    if config["cycle"] != wanted:
        spots = dict(conn.execute(
            "SELECT l.slug,l.id FROM world_locations l JOIN world_scenes s ON s.id=l.scene_id "
            "WHERE s.origin='builtin'"))
        if not spots:
            return bool(deliver_due(conn, now))
        existing = list(conn.execute(
            "SELECT m.piece,i.id,l.slug,i.state_json FROM world_season_members m "
            "JOIN world_items i ON i.id=m.item_id LEFT JOIN world_locations l "
            "ON l.id=i.location_id"))
        for piece, iid, slug, raw in existing:
            config["layout"][piece] = "tree" if json.loads(raw).get("display") else slug
            # Personal possessions keep their existing surface when a support goes away.
            conn.execute("UPDATE world_items SET state_json=json_remove(state_json,'$.display'), "
                         "updated_at=? WHERE json_extract(state_json,'$.display.anchor_id')=?",
                         (now.isoformat(), iid))
        conn.execute("DELETE FROM world_items WHERE id IN "
                     "(SELECT item_id FROM world_season_members)")
        if wanted is not None:
            tree = None
            for piece, (name, default) in PIECES.items():
                place = config["layout"].get(piece) or default
                state = {"kit_piece": piece}
                if place == "tree" and tree:
                    spot = tree[1]
                    state["display"] = {"anchor_id": tree[0], "relation": "on"}
                else:
                    spot = spots.get(place) or spots.get(default) or next(iter(spots.values()))
                iid = insert_item(conn, name=name, kind="decor", spot=spot, state=state,
                                  stamp=now.isoformat(), giver="household", slug="christmas_"+piece)
                conn.execute("INSERT INTO world_season_members VALUES(?,?)", (piece, iid))
                if piece == "tree":
                    tree = (iid, spot)
        config["cycle"] = wanted
        save(conn, config, now)
        changed = True
    return bool(deliver_due(conn, now)) or changed
