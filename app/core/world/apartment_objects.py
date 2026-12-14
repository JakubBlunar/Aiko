"""Physical boxes and their household actions. Contents enter the room on removal."""
from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import hashlib
import json
from app.core.world import home_collections
from app.core.world.carry import CARRY_CAP, counts_toward_cap
from app.core.world.room_arrangement import movable, target as placement_target
from app.core.world.home_belongings import active_item, organizer, room_space
from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.idle_shop import VISIT

BOX_ACTIONS = {"open_box", "close_box", "put_in_box", "take_from_box", "read_card",
               "rest_with_item"}
SEATED_ACTIONS = {"read_card", "rest_with_item", "mark_passage", "enjoy_corner"} | VISIT | {
    "sit_at_table", "sit_down", "read_in_seat", "pause_by_window",
}


def idle_home_choices(rows, now):
    """Keep repetitive reversals out of quiet time; deliberate chat actions stay available."""
    for row in rows:
        if row["action"] in VISIT:
            continue  # The model can consider the catalogue together with its own interests.
        params = row.get("parameters", {})
        if params.get("together"):
            continue
        last = parse_at(params.get("last_arranged") or params.get("last_observed"))
        if last and now - last < timedelta(hours=12):
            continue
        yield row


def contents(conn, box_id):
    rows = conn.execute(
        "SELECT i.id,i.name FROM world_box_contents c JOIN world_items i ON i.id=c.item_id "
        "WHERE c.box_id=? ORDER BY i.id", (box_id,),
    )
    return [{"id": iid, "name": name} for iid, name in rows]


def box_menu(families, intention, rng):
    """Offer up to three concrete actions per open box, across at most two boxes."""
    by_box = {}
    for verb in ("put_in_box", "take_from_box", "bring_to_box"):
        for row in families.pop(verb, []):
            box_id = row["parameters"].get("box_id", row["item_id"])
            by_box.setdefault(box_id, []).append(row)
    aim = intention.casefold()
    groups = list(by_box.values())
    if not groups:
        return []
    rng.shuffle(groups)
    groups.sort(key=lambda group: not any(
        name and name.casefold() in aim for name in (
            group[0]["parameters"]["box_name"], group[0]["parameters"].get("collection_name"))
    ))
    offered = []
    for group in groups[:2]:
        rng.shuffle(group)
        group.sort(key=lambda row: (
            row["parameters"]["child_name"].casefold() not in aim,
            row["action"] == "bring_to_box",
        ))
        offered.extend(group[:3])
    return offered


def box_actions(conn, items, locations, room, now, *, include_placements=False):
    local = {spot["id"] for spot in locations if spot["scene_id"] == room.get("scene_id")}
    visible = [i for i in items if active_item(i)
               and (i["location_id"] in local or i["location_id"] is None)]
    ledger = organizer(visible)
    hands = sum(i["location_id"] is None and counts_toward_cap(i["kind"]) for i in visible)
    actions = []
    for item in visible:
        spot = item["location_id"] or room.get("location_id")
        if spot not in local:
            continue
        state = item["state"]
        if item["kind"] != "container" and not (
            state.get("personal_card") or state.get("soft_furnishing")
        ):
            continue
        target = (_version(item),)
        if state.get("personal_card") and not state.get("card_read_at"):
            actions.append(HomeAction("read_card", item["id"], spot,
                                      f"read {item['name']}", target))
        if state.get("soft_furnishing"):
            actions.append(HomeAction("rest_with_item", item["id"], spot,
                                      f"rested with {item['name']}", target))
        if item["kind"] != "container":
            continue
        box = state.get("box", {})
        label = home_collections.label(item)
        named = {"collection_name": label} if label else {}
        if not box.get("open"):
            actions.append(HomeAction("open_box", item["id"], spot, f"opened {item['name']}",
                                      target, parameters={
                                          **named,
                                          "last_observed": box.get("observed_at"),
                                          "together": bool(box.get("together")
                                                           and not box.get("first_seen_at")),
                                      }))
            continue
        actions.append(HomeAction("close_box", item["id"], spot, f"closed {item['name']}", target,
                                  parameters={**named, "last_observed": box.get("observed_at")}))
        children = contents(conn, item["id"])
        if include_placements:
            actions.extend(home_collections.offers(item, spot, children, items))
        if len(children) < 8:
            for other in visible:
                if other["kind"] == "container" or not movable(other):
                    continue
                params = {"child_id": other["id"], "child_name": other["name"],
                          "box_name": item["name"], **named}
                if other["location_id"] in (None, spot):
                    actions.append(HomeAction(
                        "put_in_box", item["id"], spot, f"put {other['name']} in {item['name']}",
                        (*target, placement_target(other)), parameters=params,
                    ))
                elif (include_placements and item["location_id"] and hands < CARRY_CAP
                      and counts_toward_cap(other["kind"])):
                    # Arrive with the item in hand. Even a full surface can have an open box.
                    move = {"item_id": other["id"], "from": other["location_id"], "to": None}
                    actions.append(HomeAction(
                        "bring_to_box", other["id"], other["location_id"],
                        f"brought {other['name']} over to {item['name']} and kept it in hand",
                        (placement_target(other), *target), parameters={
                            **params, "box_id": item["id"], "destination_id": spot, "moves": [move],
                        },
                    ))
        capacity = ({**ledger["state"]["home_household"], "location_ids": list(local)}
                    if ledger else None)
        on_surface = not capacity or room_space(visible, capacity, spot)
        if not on_surface and hands >= CARRY_CAP:
            continue
        for child in children:
            actions.append(HomeAction(
                "take_from_box", item["id"], spot, f"took {child['name']} out of {item['name']}",
                target, parameters={"child_id": child["id"], "carry": not on_surface,
                                    "child_name": child["name"], "box_name": item["name"], **named},
            ))
    return actions


def apply_box_action(conn, action, items, at):
    item = deepcopy(items[action.item_id])
    state = item["state"]
    stamp = at.isoformat()
    details = {}
    if action.action == "read_card":
        row = conn.execute("SELECT body FROM world_card_text WHERE item_id=?", (item["id"],)
                           ).fetchone()
        if row is None:
            raise ValueError("This card has no saved text")
        state.update(card_read_at=stamp, card_text=row[0])
        details["text"] = row[0]
    elif action.action == "rest_with_item":
        state["last_used_at"] = stamp
    else:
        box = state.setdefault("box", {})
        if action.action == "open_box":
            box["open"] = True
            box.setdefault("first_seen_at", stamp)
            conn.execute("UPDATE world_packages SET first_opened_at=COALESCE(first_opened_at,?) "
                         "WHERE box_id=?", (stamp, item["id"]))
            if state.get("gift_wrapping"):
                conn.execute(
                    "UPDATE world_items SET state_json="
                    "json_set(state_json,'$.gift_origin',json(?)) "
                    "WHERE id IN (SELECT item_id FROM world_box_contents WHERE box_id=?) "
                    "AND json_extract(state_json,'$.gift_origin') IS NULL AND given_by='user' "
                    "AND json_extract(state_json,'$.wrapped_in')=?",
                    (json.dumps({"box_id": item["id"], "giver": "user", "recipient": "aiko",
                                 "delivered_at": box.get("delivered_at"), "seen_at": stamp}),
                     item["id"], item["id"]),
                )
        elif action.action == "close_box":
            box["open"] = False
        elif action.action == "put_in_box":
            child = action.parameters["child_id"]
            conn.execute("INSERT INTO world_box_contents VALUES (?,?)", (child, item["id"]))
            conn.execute("UPDATE world_items SET location_id=NULL,"
                         "state_json=json_remove(state_json,'$.display'),updated_at=? WHERE id=?",
                         (stamp, child))
        else:
            child = action.parameters["child_id"]
            conn.execute("DELETE FROM world_box_contents WHERE box_id=? AND item_id=?",
                         (item["id"], child))
            conn.execute("UPDATE world_items SET location_id=?,"
                         "home_location_id=COALESCE(home_location_id,?),updated_at=? "
                         "WHERE id=?", (None if action.parameters["carry"] else action.location_id,
                                        action.location_id, stamp, child))
        if action.action in {"put_in_box", "take_from_box"}:
            details["child_id"] = child
        observed = contents(conn, item["id"])
        box.update(last_seen=observed, observed_at=stamp)
        if box["open"]:
            details["contents"] = observed
    if action.action in {"open_box", "read_card"}:
        # A replay can start with an identical exterior and a different private interior.
        observed_data = json.dumps(details, sort_keys=True, ensure_ascii=False).encode()
        details["observation_sha256"] = hashlib.sha256(observed_data).hexdigest()
    return [item], details
