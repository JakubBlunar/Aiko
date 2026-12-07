"""Tests for the agent-facing world tools (look_around / move_to / ...)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.world.world_store import WorldStore
from app.llm.tools.world import (
    ChangePostureTool,
    ConsumeItemTool,
    GoToSceneTool,
    HarvestPlantTool,
    InspectItemTool,
    LookAroundTool,
    MoveToTool,
    PlantSeedTool,
    WaterPlantTool,
    build_world_tools,
)


class _Harness:
    """Lightweight stand-in for ``SessionController`` exposing only the
    methods world tools actually call."""

    def __init__(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        path = Path(self._dir.name) / "tools.db"
        ChatDatabase(path)
        self._world_store = WorldStore(path)
        self._world_store.seed_default()

    def update_world_state(self, **kwargs):
        state = self._world_store.set_state(**kwargs)
        return state.to_dict()

    def consume_world_item(self, item_id, *, amount=1):
        item, consumed = self._world_store.consume_item(item_id, amount=amount)
        if consumed <= 0:
            return None
        if item is None:
            return {"deleted_item_id": item_id, "consumed": consumed}
        return {"item": item.to_dict(), "consumed": consumed}

    # The garden tools call session-level helpers (add_world_item /
    # delete_world_item / _notify_world). Provide thin stand-ins that
    # touch the real store and record world patches for the tests.
    def __init_world_listeners(self) -> None:
        if not hasattr(self, "world_patches"):
            self.world_patches: list[dict] = []

    def _notify_world(self, patch):
        self.__init_world_listeners()
        self.world_patches.append(dict(patch))

    def add_world_item(self, **kwargs):
        self.__init_world_listeners()
        result = self._world_store.add_item(**kwargs)
        if result is None:
            return None
        item, _ = result
        snap = item.to_dict()
        self._notify_world({"item": snap})
        return snap

    def delete_world_item(self, item_id):
        self.__init_world_listeners()
        ok = self._world_store.remove_item(int(item_id))
        if ok:
            self._notify_world({"deleted_item_id": int(item_id)})
        return ok

    def cleanup(self) -> None:
        self._world_store.close()
        try:
            self._dir.cleanup()
        except PermissionError:
            pass


class BuildToolsTests(unittest.TestCase):
    def test_build_returns_world_tools(self) -> None:
        h = _Harness()
        tools = build_world_tools(h)
        self.assertEqual(len(tools), 17)
        names = {t.schema().name for t in tools}
        self.assertEqual(
            names,
            {
                "look_around",
                "move_to",
                "go_to_scene",
                "change_posture",
                "inspect_item",
                "consume_item",
                "water_plant",
                "plant_seed",
                "harvest_plant",
                "take_item",
                "put_item",
                "available_home_actions",
                "drawing_loans",
                "perform_home_action",
                "browse_home_catalogue",
                "read_keepsake_notes",
                "leave_keepsake_note",
            },
        )
        h.cleanup()


class LookAroundTests(unittest.TestCase):
    def test_look_around_includes_current_location(self) -> None:
        h = _Harness()
        tool = LookAroundTool(h)
        result = json.loads(tool.run({}))
        self.assertIn("here", result)
        self.assertIsNotNone(result["here"])
        self.assertEqual(result["here"]["name"], "the desk")
        self.assertGreater(len(result["other_locations"]), 0)
        self.assertEqual(result["scene"]["slug"], "apartment")
        h.cleanup()


class MoveToTests(unittest.TestCase):
    def test_move_to_known_slug(self) -> None:
        h = _Harness()
        tool = MoveToTool(h)
        result = json.loads(tool.run({"location": "bed"}))
        self.assertEqual(result["slug"], "bed")
        bed = h._world_store.get_location("bed")
        self.assertEqual(h._world_store.get_state().location_id, bed.id)
        h.cleanup()

    def test_move_to_unknown_raises(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = MoveToTool(h)
        with self.assertRaises(ToolError):
            tool.run({"location": "dungeon"})
        h.cleanup()

    def test_move_to_missing_arg_raises(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = MoveToTool(h)
        with self.assertRaises(ToolError):
            tool.run({})
        h.cleanup()


class ChangePostureTests(unittest.TestCase):
    def test_change_posture_valid(self) -> None:
        h = _Harness()
        tool = ChangePostureTool(h)
        result = json.loads(tool.run({"posture": "lying"}))
        self.assertEqual(result["state"]["posture"], "lying")
        h.cleanup()

    def test_change_posture_invalid_raises(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = ChangePostureTool(h)
        with self.assertRaises(ToolError):
            tool.run({"posture": "zooming"})
        h.cleanup()

    def test_change_posture_accepts_open_vocab_activity(self) -> None:
        # H14 — free-text activity is normalised, not rejected.
        h = _Harness()
        tool = ChangePostureTool(h)
        result = json.loads(
            tool.run({"posture": "sitting", "activity": "repotting the basil"})
        )
        self.assertEqual(result["state"]["activity"], "repotting_the_basil")
        # Canonical bucket is derived for downstream consumers.
        self.assertEqual(result["state"]["canonical_activity"], "tinkering")
        h.cleanup()


class InspectItemTests(unittest.TestCase):
    def _book(self):
        h = _Harness()
        self.addCleanup(h.cleanup)
        shelf = h._world_store.find_location("bookshelf")
        book, _ = h._world_store.add_item(
            name="A supplied fantasy", slug="supplied_fantasy", kind="book",
            location_id=shelf.id,
            state={
                "chapters": ["First supplied passage.", "Second supplied passage."],
                "progress": 1, "title": "A supplied fantasy",
                "source_url": "https://example.org/public-domain-book",
            },
        )
        return h, book, InspectItemTool(h)

    def test_book_inspection_returns_one_real_passage_and_provenance(self) -> None:
        h, book, tool = self._book()
        result = json.loads(tool.run({"item": book.name}))
        self.assertNotIn("chapters", result["state"])
        self.assertEqual(result["reading"]["text"], "First supplied passage.")
        self.assertEqual(result["reading"]["passage"], 1)
        self.assertEqual(result["state"]["source_url"], "https://example.org/public-domain-book")
        second = json.loads(tool.run({"item": book.name, "passage": 2}))
        self.assertEqual(second["reading"]["text"], "Second supplied passage.")
        self.assertEqual(h._world_store.get_item(book.id).state["progress"], 1)

    def test_long_passages_can_be_read_without_dumping_the_whole_book(self) -> None:
        h, book, tool = self._book()
        text = "A" * 4500
        h._world_store.update_item(book.id, state={**book.state, "chapters": [text]})
        first = json.loads(tool.run({"item": book.name}))
        self.assertEqual(first["reading"]["text"], text[:2000])
        self.assertEqual(first["reading"]["next_offset"], 2000)
        second = json.loads(tool.run({"item": book.name, "offset": 2000}))
        self.assertEqual(second["reading"]["next_offset"], 4000)
        last = json.loads(tool.run({"item": book.name, "offset": 4000}))
        self.assertEqual(len(last["reading"]["text"]), 500)
        self.assertIsNone(last["reading"]["next_offset"])

    def test_invalid_passage_inputs_fail_explicitly(self) -> None:
        from app.llm.tools.base import ToolError

        _, book, tool = self._book()
        for extra in (
            {"passage": 0}, {"passage": 3}, {"passage": True},
            {"passage": "1"}, {"offset": -1}, {"offset": True}, {"offset": 1000},
        ):
            with self.subTest(extra=extra), self.assertRaises(ToolError):
                tool.run({"item": book.name, **extra})
        with self.assertRaisesRegex(ToolError, "no supplied"):
            tool.run({"item": "cookies", "passage": 1})

    def test_look_around_does_not_dump_book_contents(self) -> None:
        h, book, _ = self._book()
        h._world_store.set_state(location_id=book.location_id)
        payload = LookAroundTool(h).run({})
        self.assertNotIn("First supplied passage", payload)
        self.assertNotIn("Second supplied passage", payload)
        self.assertIn("passage_count", payload)

    def test_inspect_known_item(self) -> None:
        h = _Harness()
        tool = InspectItemTool(h)
        result = json.loads(tool.run({"item": "cookies"}))
        # The seeded "cookies" item has slug "cookie_jar".
        self.assertIn("name", result)
        self.assertIn("location", result)
        self.assertTrue(result.get("consumable", False))
        h.cleanup()

    def test_inspect_unknown_item_raises(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = InspectItemTool(h)
        with self.assertRaises(ToolError):
            tool.run({"item": "dragon"})
        h.cleanup()


class ConsumeItemTests(unittest.TestCase):
    def test_consume_cookie_decrements(self) -> None:
        h = _Harness()
        tool = ConsumeItemTool(h)
        result = json.loads(tool.run({"item": "cookies", "amount": 1}))
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["remaining"], 0)
        h.cleanup()

    def test_consume_non_consumable_returns_refusal(self) -> None:
        h = _Harness()
        tool = ConsumeItemTool(h)
        result = json.loads(tool.run({"item": "warm_lamp"}))
        self.assertFalse(result["ok"])
        h.cleanup()

    def test_consume_until_empty(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = ConsumeItemTool(h)
        # Seed has 3 cookies; eat them all then verify the tool errors
        # when there's nothing left to consume.
        seen_last_message = False
        for _ in range(4):
            try:
                payload = json.loads(tool.run({"item": "cookies", "amount": 1}))
            except ToolError:
                # Once cookies disappear, find_item raises -- that's an
                # acceptable terminal state.
                break
            if "note" in payload and "last" in str(payload.get("note", "")):
                seen_last_message = True
        # Either we hit the "last cookie" branch or exhausted into a
        # ToolError via the loop break above. Both are valid.
        self.assertTrue(seen_last_message or h._world_store.find_item("cookies") is None)
        h.cleanup()

    def test_consume_accepts_the_name_she_narrated(self) -> None:
        """She asks for what she just described, not what the row is called.

        This is the failure the user hit: three turns of ``consume_item``
        with "fish-shaped cookie" against a row named "cookies", each one
        rejected, so the cookies never went down and she kept narrating a
        vanishing biscuit.
        """
        h = _Harness()
        tool = ConsumeItemTool(h)
        for query in ("a cookie", "warm chocolate-chip cookies"):
            with self.subTest(query=query):
                result = json.loads(tool.run({"item": query, "amount": 1}))
                self.assertTrue(result["ok"], result)
        h.cleanup()

    def test_unknown_item_error_names_what_she_does_have(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = ConsumeItemTool(h)
        with self.assertRaises(ToolError) as ctx:
            tool.run({"item": "birthday cake"})
        message = str(ctx.exception)
        self.assertIn("birthday cake", message)
        # The point of the error: it has to offer somewhere to go next.
        self.assertIn("cookies", message)
        h.cleanup()


class WaterPlantTests(unittest.TestCase):
    def test_remote_inspection_can_lead_to_walking_and_watering_in_two_rounds(self) -> None:
        from app.llm.chat_client import ChatResponse, ChatToolCall
        from app.llm.tools.base import ToolRegistry
        from tests.test_turn_runner_tool_pass import _build_runner

        h = _Harness()
        self.addCleanup(h.cleanup)
        store = h._world_store
        shelf = store.find_location("bookshelf")
        plant, _ = store.add_item(name="pot of mint", slug="spearmint_pot", kind="plant",
                                  location_id=shelf.id, state={"days_dry": 3})
        registry = ToolRegistry()
        for tool in (InspectItemTool(h), MoveToTool(h), WaterPlantTool(h)):
            registry.register(tool)
        runner, client, _ = _build_runner()
        runner.set_tool_registry(registry)
        client.tool_pass_round_limit = lambda _model: 2
        messages = [{"role": "user", "content": "Check the mint and water it if it's dry."}]

        def choose(history, **kwargs):
            if history[-1]["role"] == "user":
                return ChatResponse("", [ChatToolCall("inspect_item", {"item": plant.name})])
            inspected = json.loads(history[-1]["content"])
            self.assertFalse(inspected["within_reach"])
            self.assertEqual(inspected["location_slug"], shelf.slug)
            self.assertEqual(inspected["slug"], plant.slug)
            self.assertEqual(store.get_item(plant.id).state["days_dry"], 3)
            self.assertNotEqual(store.get_state().location_id, shelf.id)
            return ChatResponse("", [ChatToolCall(**inspected["if_you_choose_to_water"])])

        client.chat_with_tools.side_effect = choose
        runner._maybe_run_tool_pass(messages, stop_requested=None)
        outputs = [m for m in messages if m["role"] == "tool"]
        self.assertEqual([m["name"] for m in outputs], ["inspect_item", "water_plant"])
        self.assertTrue(json.loads(outputs[-1]["content"])["ok"])
        self.assertEqual(json.loads(outputs[-1]["content"])["moved_to"], shelf.slug)
        self.assertEqual(store.get_state().location_id, shelf.id)
        self.assertEqual(store.get_item(plant.id).state["days_dry"], 0)
        self.assertEqual(len(h.world_patches), 1)

    def test_failed_watering_identifies_the_actual_destination_and_preserves_state(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        self.addCleanup(h.cleanup)
        store = h._world_store
        plant = store.find_item("basil", kinds=("plant",))
        original_state = dict(plant.state)
        here = store.get_state().location_id
        with self.assertRaisesRegex(ToolError, "wasn't watered") as error:
            WaterPlantTool(h).run({"plant": plant.slug})
        self.assertIn(store.get_location_by_id(plant.location_id).name, str(error.exception))
        self.assertIn(plant.slug, str(error.exception))
        with self.assertRaisesRegex(ToolError, "isn't at that spot"):
            WaterPlantTool(h).run({"plant": plant.slug, "walk_to": "bookshelf"})
        with patch.object(h, "update_world_state", return_value=None):
            with self.assertRaisesRegex(ToolError, "move failed"):
                WaterPlantTool(h).run({"plant": plant.slug, "walk_to": "garden"})
        with (
            patch.object(store, "find_item", return_value=plant),
            patch.object(store, "get_state", side_effect=RuntimeError("unavailable")),
        ):
            with self.assertRaisesRegex(ToolError, "verify your location"):
                WaterPlantTool(h).run({"plant": plant.slug})
        self.assertEqual(store.get_item(plant.id).state, original_state)
        self.assertEqual(store.get_state().location_id, here)
        self.assertFalse(getattr(h, "world_patches", []))

    def test_walk_reports_partial_result_if_plant_was_moved(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        self.addCleanup(h.cleanup)
        store = h._world_store
        plant = store.find_item("basil", kinds=("plant",))
        original_state = dict(plant.state)
        start = store.get_state().location_id
        destination = store.get_location_by_id(plant.location_id)
        move = h.update_world_state

        def move_while_plant_is_relocated(**kwargs):
            arrived = move(**kwargs)
            store.update_item(plant.id, location_id=start)
            return arrived

        with patch.object(h, "update_world_state", side_effect=move_while_plant_is_relocated):
            with self.assertRaisesRegex(ToolError, f"moved to {destination.slug}"):
                WaterPlantTool(h).run({"plant": plant.slug, "walk_to": destination.slug})
        self.assertEqual(store.get_state().location_id, destination.id)
        self.assertEqual(store.get_item(plant.id).state, original_state)

    def test_walking_to_water_never_leaves_the_current_scene(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        self.addCleanup(h.cleanup)
        store = h._world_store
        plant = store.find_item("basil", kinds=("plant",))
        original_state = dict(plant.state)
        room = store.add_scene(name="Mira's room")
        GoToSceneTool(h).run({"scene": room.slug})
        with self.assertRaisesRegex(ToolError, "no plant matching"):
            WaterPlantTool(h).run({"plant": plant.slug, "walk_to": "garden"})
        self.assertEqual(store.current_scene_id(), room.id)
        self.assertEqual(store.get_item(plant.id).state, original_state)

    def test_water_plant_updates_state(self) -> None:
        h = _Harness()
        # seed_default already installs the garden so basil_seedling exists.
        tool = WaterPlantTool(h)
        # Move Aiko to the garden so the "must be in same location" check passes.
        garden = h._world_store.get_location("garden")
        h._world_store.set_state(location_id=garden.id)
        inspected = json.loads(InspectItemTool(h).run({"item": "basil_seedling"}))
        self.assertTrue(inspected["within_reach"])
        self.assertNotIn("if_you_choose_to_water", inspected)
        result = json.loads(tool.run({"plant": "basil"}))
        self.assertTrue(result["ok"])
        plant = h._world_store.find_item("basil_seedling")
        self.assertIn("last_watered_at", plant.state)
        h.cleanup()

    def test_water_plant_rejects_non_plant(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = WaterPlantTool(h)
        with self.assertRaises(ToolError):
            tool.run({"plant": "warm_lamp"})
        h.cleanup()


class PlantSeedTests(unittest.TestCase):
    def test_plant_seed_consumes_and_creates_plant(self) -> None:
        h = _Harness()
        tool = PlantSeedTool(h)
        # seed_default puts a sunflower seed packet in inventory.
        before = h._world_store.find_item("seed_packet_sunflower")
        self.assertIsNotNone(before)
        result = json.loads(
            tool.run({"seed": "sunflower seed packet", "where": "garden"})
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["stage"], "sprout")
        # Original seed is gone.
        self.assertIsNone(h._world_store.find_item("seed_packet_sunflower"))
        # New sunflower sprout exists in the garden.
        garden = h._world_store.get_location("garden")
        plants_in_garden = [
            i for i in h._world_store.list_items(location_id=garden.id)
            if i.kind == "plant"
            and (i.state or {}).get("species") == "sunflower"
        ]
        self.assertTrue(plants_in_garden)
        h.cleanup()

    def test_plant_seed_unknown_seed_raises(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = PlantSeedTool(h)
        with self.assertRaises(ToolError):
            tool.run({"seed": "magic bean"})
        h.cleanup()


class HarvestPlantTests(unittest.TestCase):
    def _mature(self, h, species):
        plant = next(
            i for i in h._world_store.list_items(kind="plant")
            if (i.state or {}).get("species") == species
        )
        h._world_store.update_item(
            plant.id,
            state={**(plant.state or {}), "stage": "mature"},
        )
        return plant

    def test_harvest_refuses_non_mature(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        tool = HarvestPlantTool(h)
        with self.assertRaises(ToolError):
            tool.run({"plant": "basil_seedling"})
        h.cleanup()

    def test_harvest_perennial_resets_plant(self) -> None:
        h = _Harness()
        tool = HarvestPlantTool(h)
        plant = self._mature(h, "basil")
        result = json.loads(tool.run({"plant": plant.name}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["lifecycle"], "perennial")
        self.assertFalse(result["plant_deleted"])
        self.assertTrue(result["plant_reset"])
        refreshed = h._world_store.get_item(plant.id)
        self.assertEqual(refreshed.state["stage"], "growing")
        # Produce in kitchenette.
        kitchen = h._world_store.get_location("kitchenette")
        kitchen_food = [
            i for i in h._world_store.list_items(location_id=kitchen.id)
            if i.kind == "food"
        ]
        self.assertTrue(any("basil" in i.slug for i in kitchen_food))
        h.cleanup()

    def test_harvest_annual_deletes_and_drops_seed(self) -> None:
        h = _Harness()
        tool = HarvestPlantTool(h)
        plant = self._mature(h, "tomato")
        result = json.loads(tool.run({"plant": plant.name}))
        self.assertTrue(result["plant_deleted"])
        self.assertIsNone(h._world_store.get_item(plant.id))
        new_seeds = [
            i for i in h._world_store.list_items(kind="seed")
            if (i.state or {}).get("species") == "tomato"
        ]
        self.assertTrue(new_seeds)
        h.cleanup()


class GoToSceneTests(unittest.TestCase):
    def test_travel_to_custom_scene(self) -> None:
        h = _Harness()
        scene = h._world_store.add_scene(name="Jacob's room")
        tool = GoToSceneTool(h)
        result = json.loads(tool.run({"scene": "jacob"}))
        self.assertEqual(result["slug"], scene.slug)
        self.assertEqual(h._world_store.current_scene().id, scene.id)
        h.cleanup()

    def test_travel_resolves_possessive_without_guessing_between_scenes(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        self.addCleanup(h.cleanup)
        store = h._world_store
        room = store.add_scene(name="Mira’s room")
        tool = GoToSceneTool(h)
        result = json.loads(tool.run({"scene": "miras_room"}))
        self.assertEqual(result["slug"], room.slug)
        self.assertEqual(store.current_scene().id, room.id)
        store.add_scene(name="Miras-room", slug="other_room")
        with self.assertRaises(ToolError):
            tool.run({"scene": "miras_room"})
        self.assertEqual(store.current_scene().id, room.id)
        self.assertEqual(json.loads(tool.run({"scene": "other_room"}))["slug"], "other_room")
        store.add_scene(name=room.name, slug="upstairs")
        with self.assertRaises(ToolError):
            tool.run({"scene": room.name})
        self.assertEqual(json.loads(tool.run({"scene": room.slug}))["slug"], room.slug)

    def test_move_to_does_not_leave_the_scene(self) -> None:
        from app.llm.tools.base import ToolError

        h = _Harness()
        scene = h._world_store.add_scene(name="Jacob's room")
        h._world_store.travel_to_scene(scene.id)
        tool = MoveToTool(h)
        with self.assertRaises(ToolError):
            tool.run({"location": "kitchenette"})
        h.cleanup()


class CarryToolTests(unittest.TestCase):
    def test_take_and_put_a_book(self) -> None:
        from app.llm.tools.world_carry import PutItemTool, TakeItemTool

        h = _Harness()
        take = TakeItemTool(h)
        result = json.loads(take.run({"item": "scifi_paperback"}))
        self.assertTrue(result["ok"])
        book = next(
            i for i in h._world_store.list_items()
            if i.slug == "scifi_paperback"
        )
        self.assertIsNone(book.location_id)
        put = PutItemTool(h)
        placed = json.loads(put.run({"item": "scifi_paperback", "location": "desk"}))
        self.assertTrue(placed["ok"])
        self.assertEqual(placed["where"], "the desk")
        self.assertEqual(
            h._world_store.get_item(book.id).location_id,
            h._world_store.get_location("desk").id,
        )
        h.cleanup()

    def test_take_refuses_furniture(self) -> None:
        from app.llm.tools.base import ToolError
        from app.llm.tools.world_carry import TakeItemTool

        h = _Harness()
        take = TakeItemTool(h)
        with self.assertRaises(ToolError):
            take.run({"item": "warm lamp"})
        h.cleanup()

    def test_take_cap_snaps_oldest(self) -> None:
        from app.llm.tools.world_carry import TakeItemTool

        h = _Harness()
        shelf = h._world_store.get_location("bookshelf")
        h._world_store.add_item(
            name="book a", kind="book", location_id=shelf.id,
        )
        h._world_store.add_item(
            name="book b", kind="book", location_id=shelf.id,
        )
        take = TakeItemTool(h)
        take.run({"item": "book a"})
        take.run({"item": "book b"})
        take.run({"item": "scifi_paperback"})
        held = h._world_store.carried_items(include_seeds=False)
        self.assertEqual(len(held), 2)
        names = {i.name for i in held}
        self.assertNotIn("book a", names)
        h.cleanup()


if __name__ == "__main__":
    unittest.main()
