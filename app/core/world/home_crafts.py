"""Small transformations with finite ingredients and a single transactional outcome."""
from copy import deepcopy
from uuid import uuid4

from app.core.world.home_belongings import organizer, room_space
from app.core.world.home_drinks import HomeAction, _version, parse_at, vessel_state
from app.core.world.home_prints import print_rack_view
from app.core.world.home_sketches import sketchbook_state


VERBS = {"add_mint", "press_sprig", "arrange_sprig", "make_bookmark", "reuse_wrapping"}


def offers(items, local, filled, now, occupants):
    visible = [i for i in items if i["location_id"] in local]
    ingredients = [i for i in visible if i["kind"] == "food" and i["consumable"]
                   and i["quantity"] > 0 and i["state"].get("from_plant")
                   and (at := parse_at(i["state"].get("harvested_at"))) and at <= now]
    rack = next((i for i in visible if print_rack_view(i, now)), None)
    ledger = organizer(visible)
    for target in visible:
        state = target["state"]
        spot = target["location_id"]
        name = target["name"]
        vessel = vessel_state(target) or {}
        drink = vessel.get("drink") or {}
        for source in ingredients:
            species = source["state"].get("species")
            if (species == "mint_leaves" and drink.get("recipe") == "tea"
                    and drink.get("amount_ml", 0) > 0 and not drink.get("infusion")
                    and not vessel.get("lid_closed")):
                verb, summary = "add_mint", f"added fresh mint to the tea in {name}"
            elif species == "lavender_sprigs" and target["kind"] == "book" and not state.get(
                "pressed_sprig"
            ):
                verb, summary = "press_sprig", f"put a lavender sprig between the pages of {name}"
            elif (species == "lavender_sprigs" and not state.get("sprig")
                  and state.get("home_origin", {}).get("product") == "plant_pot"):
                verb, summary = "arrange_sprig", f"arranged a lavender sprig in {name}"
            else:
                continue
            yield HomeAction(verb, target["id"], spot, summary,
                             (_version(target), _version(source)),
                             parameters={"material_id": source["id"], "material": source["name"],
                                         "species": species, "remaining": source["quantity"] - 1})
        if rack and target["kind"] == "book" and not state.get("illustrated_bookmark"):
            for source in visible:
                if not (book := sketchbook_state(source)):
                    continue
                for page in book["pages"]:
                    edition = page["revisions"][-1]
                    yield HomeAction(
                        "make_bookmark", target["id"], spot,
                        f"made a bookmark for {name} with a copy of {edition['title']}",
                        (_version(target), _version(rack)), parameters={
                            "material_id": source["id"], "material": edition["title"],
                            "page_id": page["id"], "revision": len(page["revisions"]),
                            "source_sha256": edition["sha256"],
                        },
                    )
        box = state.get("box", {})
        if (state.get("gift_wrapping") and box.get("open") and box.get("first_seen_at")
                and target["id"] not in filled and not state.get("display") and ledger
                and room_space(occupants, {**ledger["state"]["home_household"],
                                       "location_ids": list(local)}, spot)):
            yield HomeAction(
                "reuse_wrapping", target["id"], spot,
                f"folded a blank card from the wrapping and kept {name} as a storage box",
                (_version(target),), parameters={"material": "wrapping paper"},
            )


def apply(action, items, now):
    target = deepcopy(items[action.item_id])
    state = target["state"]
    params = action.parameters
    result = {**params, "made_at": now.isoformat()}
    changes = [target]
    additions = []
    if action.action == "reuse_wrapping":
        state.pop("gift_wrapping")
        state["repurposed_at"] = now.isoformat()
        additions.append({"slug": "folded_card_" + uuid4().hex,
                          "name": "folded card from " + target["name"][:65],
                          "kind": "keepsake", "given_by": "aiko",
                          "description": "A blank card folded from saved wrapping paper.",
                          "location_id": target["location_id"],
                          "state": {"paper_card": True, "source_box_id": target["id"]}})
    elif action.action == "make_bookmark":
        state["illustrated_bookmark"] = result
    else:
        source = deepcopy(items[params["material_id"]])
        source["quantity"] -= 1
        changes.append(source)
        if action.action == "add_mint":
            state["home_vessel"]["drink"].update(infusion=result, name="mint tea")
        else:
            state["pressed_sprig" if action.action == "press_sprig" else "sprig"] = result
    return changes, additions, {"transformation": result}
