"""Conversation adapters for the shared, synchronous household action service."""
from __future__ import annotations

import json
from typing import Any

from app.core.world.home_collections import NAME_SCHEMA
from app.core.world.object_history import PURPOSES
from app.llm.tools.base import ToolError, ToolSchema


class DrawingLoanTool:
    def __init__(self, session):
        self._session = session

    def schema(self):
        return ToolSchema(
            name="drawing_loans",
            description="Check who owns and holds the apartment's pencil sets. Call with no "
            "arguments to list items and available actions. To offer, request, accept, decline, "
            "cancel or return one, send its exact item_id and version. Acts synchronously as "
            "Aiko only. An offer or request waits for the other participant to accept. The "
            "person can respond in the World panel. Use holder to tell who can use the item.",
            parameters={"type": "object", "properties": {
                "action": {"type": "string", "enum": ["offer", "request", "accept", "decline",
                                                     "cancel", "return"]},
                "item_id": {"type": "integer"}, "version": {"type": "integer"}},
                "additionalProperties": False})

    def run(self, arguments):
        store = getattr(self._session, "_world_store", None)
        if store is None:
            raise ToolError("The home is unavailable")
        if not arguments:
            return json.dumps(store.drawing_loans("aiko"), ensure_ascii=False)
        try:
            result = store.act_on_loan("aiko", arguments.get("item_id"), arguments.get("version"),
                                       arguments.get("action"))
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        self._session._notify_world({"snapshot": store.snapshot()})
        return json.dumps(result, ensure_ascii=False)


class AvailableHomeActionsTool:
    def __init__(self, session: Any) -> None:
        self._session = session

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="available_home_actions",
            description=(
                "Read the supported household actions and exact live tokens, including making "
                "tea, coffee, hot chocolate, water or juice, sipping, reheating, emptying and "
                "washing reusable vessels, offering a drink or gifting a saved drawing. "
                "Synchronous, read-only. Use when choosing a home "
                "activity, brushing teeth/hair, washing your face, showering or "
                "starting/ending a bath, opening a parcel, finding something in a box, "
                "reading a card, arranging decorations, stretching on a mat or marking a passage. "
                "Name a light, window, curtains, blanket or music player to adjust its "
                "simulated setting. No real devices or audio are controlled. "
                "Name a saved short work to leave a copy as a note for your companion. "
                "Name an open box to name, revisit or retire a collection of its contents. "
                "Name materials or a target to see crafts with a harvest, drawing or wrapping. "
                "Name either of two belongings at one spot to group or revisit a corner. "
                "Name a frame, card or keepsake to see gallery actions, or a possession for "
                "placement choices. place_for_now keeps its old home. "
                "choose_home changes where it belongs. "
                "Name harvested herbs for drying hooks or a basket, the basket to carry it "
                "between garden and kitchen, or a plant for a marker. "
                "Name the drawing board to leave a working copy out, pin it, file it or "
                "recover a discarded draft. Originals stay saved. "
                "Name a book to read an available passage on a real seat. Name a chair or "
                "beanbag to sit or rearrange it. Name the bedside table to make the bed. "
                "Name a possession for free surfaces or a fixture for its actions. You can "
                "explore changes without having to say anything. Try the kitchen windowsill above "
                "the sink, counter and table. clear_surface leaves it in the room. "
                "Name a small herb or exact #id to see potting options. A first pot uses one "
                "empty pot. At the sink you can fill the watering can, water a kitchen plant, "
                "rinse a harvest, wash used cups or wipe a used counter when available. "
                "Use the returned live state to check what is possible. Each action names its "
                "location and item. Bring a vessel with take_item/put_item if needed, "
                "then refresh actions. Missing supplies/equipment never count as available."
            ),
            parameters={"type": "object", "properties": {
                "item": {"type": "string", "description":
                         "Optional visible target name. For an enclosed item, name its open box."},
            }, "required": []},
        )

    def run(self, arguments: dict[str, Any]) -> str:
        store = getattr(self._session, "_world_store", None)
        if store is None:
            raise ToolError("The home is unavailable")
        menu = store.available_home_actions(include_placements=bool(arguments.get("item")))
        if query := arguments.get("item"):
            if not isinstance(query, str):
                raise ToolError("item must be a visible item name")
            item = store.find_item(query)
            ids = {item.id} if item else set()
            plants = store.rank_items(query, kinds=("plant",))
            if plants:
                ids.update(i.id for i in plants if i.name == plants[0].name)
            menu["actions"] = [
                row for row in menu["actions"] if item and (
                    row["item_id"] in ids
                    or row.get("parameters", {}).get("seat_id") == item.id
                    or row.get("parameters", {}).get("other_id") == item.id
                    or row.get("parameters", {}).get("material_id") == item.id)
            ]
        return json.dumps(menu, ensure_ascii=False)


class PerformHomeActionTool:
    def __init__(self, session: Any) -> None:
        self._session = session

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="perform_home_action",
            description=(
                "Execute one small simulated household action synchronously using an exact "
                "token returned by available_home_actions. Call when actually preparing or "
                "drinking a drink, reheating it, washing a vessel, or caring for supplies. "
                "Use stretch_on_mat to stretch on an available mat. Ordinary stretches need "
                "no equipment. Also executes bathroom routines. Starting a bath records the start; "
                "finish_bath is eligible after its soak window, or drain_bath ends it early. "
                "At the computer you can just browse_home_shop, wish for an item or place an "
                "order. Use the same action tokens to unpack "
                "deliveries, store/retrieve possessions, mark favorites, or discard/restore "
                "ordinary things. Virtual shopping spends no real money. Gifts are protected. "
                "new_sketch/revise_sketch require the drawing argument with actual bounded "
                "strokes; the app renders these locally, with no image-generation model. "
                "Boxes, cards, bookmarks and decorations use these same tokens. "
                "Only name_collection needs a collection_name of your own. "
                "Choose walk_to_action to go to its spot as part of the action. "
                "For a placement you can optionally record your own placement_purpose. "
                "For a drink you're making for the other person, set for_user=true on "
                "prepare_drink. offer_drink or offer_gift leaves an existing item for "
                "them to take. Only they can take it. Effects and receipt are saved together. "
                "Stale actions fail: inspect available actions again. already_applied means "
                "the original action was recovered, not another completed experience. "
                "A posture/activity change alone does not prepare or consume a drink."
            ),
            parameters={"type": "object", "properties": {
                "token": {"type": "string", "minLength": 64, "maxLength": 64},
                "walk_to_action": {"type": "boolean"},
                "for_user": {"type": "boolean"},
                "collection_name": NAME_SCHEMA,
                "placement_purpose": {"type": "string", "enum": list(PURPOSES)},
                "drawing": {"type": "object", "properties": {
                    "title": {"type": "string", "minLength": 2, "maxLength": 80},
                    "note": {"type": "string", "maxLength": 240},
                    "strokes": {"type": "array", "minItems": 1, "maxItems": 24,
                                "items": {"type": "object", "properties": {
                                    "points": {"type": "array", "minItems": 2, "maxItems": 32,
                                               "items": {"type": "array", "minItems": 2,
                                                         "maxItems": 2,
                                                         "items": {"type": "number"}}},
                                    "width": {"type": "number", "minimum": 0.5, "maximum": 8},
                                    "shade": {"type": "integer", "minimum": 0, "maximum": 3},
                                    "filled": {"type": "boolean"},
                                }, "required": ["points"]}},
                }, "required": ["title", "strokes"]},
            }, "required": ["token"]},
        )

    def run(self, arguments: dict[str, Any]) -> str:
        store = getattr(self._session, "_world_store", None)
        if store is None:
            raise ToolError("The home is unavailable")
        try:
            receipt = store.perform_home_action(
                arguments.get("token"), drawing=arguments.get("drawing"),
                relocate=arguments.get("walk_to_action") is True,
                for_user=arguments.get("for_user") is True,
                **({"collection_name": arguments["collection_name"]}
                   if "collection_name" in arguments else {}),
                from_chat_tool=True,
                **({"placement_purpose": arguments["placement_purpose"]}
                   if "placement_purpose" in arguments else {}),
            )
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        self._session._notify_world({"snapshot": store.snapshot()})
        return json.dumps(receipt, ensure_ascii=False)


class BrowseHomeCatalogueTool:
    def __init__(self, session: Any) -> None:
        self._session = session

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="browse_home_catalogue",
            description=(
                "Read the computer's virtual household shop, wishlist, order/delivery status, "
                "storage and recoverable bin. Synchronous and read-only; no real purchases or "
                "external browsing. Compare each item's use with your purpose and what you "
                "already have. You can pass. For a gift project, supplies, making it and offering "
                "it are separate choices. Unpack a delivered parcel before using its contents. "
                "Get live execution tokens with available_home_actions. Disposed items are past "
                "possessions, not things you still own."
            ),
            parameters={"type": "object", "properties": {}, "required": []},
        )

    def run(self, arguments: dict[str, Any]) -> str:
        store = getattr(self._session, "_world_store", None)
        if store is None:
            raise ToolError("The home is unavailable")
        return json.dumps(store.home_household_snapshot(), ensure_ascii=False)
