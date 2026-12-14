"""What her room affords right now — the K36 beat candidate builder.

Split out of :class:`app.core.world.idle_activity_worker.
IdleAwayActivityWorker` when K91 needed the seam: episodes have to know
the *whole* set of beats the room can currently support so a chain can
pick a plausible continuation, not just the one beat that got drawn.

Every candidate is grounded in a real row: no book on the shelf means no
reading beat, an empty tea pot means no pouring one. Two beats always
survive an empty room (``doodle`` and ``wander``) so she is never left
with nothing to have done.
"""
from __future__ import annotations

import logging
from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any

from app.core.world import beat_detail, kitchen, room_arrangement
from app.core.world.apartment_objects import SEATED_ACTIONS, idle_home_choices
from app.core.world.room_evolution import available_book_step
from app.core.world.idle_activity_plan import (
    EFFECT_ADVANCE_BOOK,
    EFFECT_POUR_TEA,
    OUTING_BEATS,
    ActivityPlan,
    ItemEffect,
    RoomSnapshot,
    match_location,
)


log = logging.getLogger("app.idle_activity_worker")


class ActivityCandidatesMixin:
    """Builds the ``key -> ActivityPlan`` map for the current room."""

    def _paused_book(self, books, now):
        from app.core.world.idle_activity_worker import load_journal
        from app.core.world.home_drinks import parse_at

        for row in reversed(load_journal(self._kv_get)):
            note = row.get("paused_book")
            if not isinstance(note, dict):
                continue
            at = parse_at(note.get("read_at"))
            if at is None or not timedelta(0) <= now - at <= timedelta(days=3):
                return None
            return next((book for book in books if book.id == note.get("id")
                         and book.location_id == note.get("location_id")
                         and book.state.get("last_read_at") == note.get("read_at")
                         and available_book_step(book.state) is not None), None)
        return None

    def _usual_reading_spot(self, locations):
        from app.core.world.idle_activity_worker import load_journal

        spots = {loc.id for loc in locations if loc.slug in {"beanbag", "window_seat"}}
        if len(spots) < 2:
            return None
        choices = [entry["reading_spot_choice"] for entry in load_journal(self._kv_get)
                   if entry.get("reading_spot_choice") in spots]
        if len(choices) >= 2 and choices[-1] == choices[-2]:
            return choices[-1]
        return None

    def _build_candidates(
        self, user_name: str, now: datetime,
    ) -> RoomSnapshot:
        try:
            items = deepcopy(self._world_store.list_items())
        except Exception:
            items = []
        try:
            locations = self._world_store.list_locations()
        except Exception:
            locations = []
        scene_id = None
        current_scene = getattr(self._world_store, "current_scene_id", None)
        if callable(current_scene):
            try:
                scene_id = current_scene()
            except Exception:
                scene_id = None
        if scene_id is not None:
            locations = [
                loc for loc in locations
                if getattr(loc, "scene_id", scene_id) == scene_id
            ]
            local_ids = {loc.id for loc in locations}
            items = [
                item for item in items
                if getattr(item, "location_id", None) is None
                or item.location_id in local_ids
            ]

        candidates: dict[str, ActivityPlan] = {}

        # H13 — resolve the cozy spots once so each beat can actually move
        # Aiko there (not just change her posture at the desk).
        loc_kitchen = match_location(locations, "kitchenette", "kitchen")
        loc_bookshelf = match_location(locations, "bookshelf", "shelf")
        loc_beanbag = match_location(locations, "beanbag")
        loc_window = match_location(locations, "window")
        loc_desk = match_location(locations, "desk")
        loc_bed = match_location(locations, "bed")

        self._add_snack(candidates, items, loc_kitchen, self._read_period())
        self._add_tea(candidates, items, loc_kitchen)
        available = getattr(self._world_store, "available_home_actions", None)
        if callable(available):
            offered = available(now=now)
            if any("home_drink_station" in item.state for item in items):
                candidates.pop("tea", None)
            grouped: dict[str, list[dict[str, Any]]] = {}
            purchases = {item.id for item in items if item.state.get("home_origin")}
            recent = room_arrangement.recent_moves(self._world_store, now)
            for action in idle_home_choices(offered["actions"], now):
                if action["action"] in kitchen.VERBS or action["action"] == "explore_room":
                    continue  # Let the model choose a visit without extra random weight.
                if action.get("parameters", {}).get("collection_name"):
                    continue  # Leave named boxes and their membership to deliberate choices.
                if room_arrangement.reconsiders(action, recent):
                    continue  # Leave a change of mind to a deliberate choice.
                if action["action"] == "discard_item" and action["item_id"] in purchases:
                    continue  # Let her deliberately part with a purchase.
                if action["action"] in {"stretch_on_mat", "cancel_home_order", "keep_item"}:
                    # No duplicate stretch weight, random favorites or order reversal.
                    continue
                if action.get("parameters", {}).get("drawing_required"):
                    continue  # Creative output needs a real model draft, not a fabricated fallback.
                grouped.setdefault(action["action"], []).append(action)
            for name, choices in grouped.items():
                action = self._rng.choice(choices)
                key = name if name == "tidy_desk" else "home_" + name
                candidates[key] = ActivityPlan(
                    key=key, posture="sitting" if name in SEATED_ACTIONS else "standing",
                    activity=name, precomposed=name == "tidy_desk",
                    summary=action["summary"], aiko_location_id=action["location_id"],
                    home_action_token=action["token"],
                )
        self._add_book(candidates, items, loc_beanbag, loc_bookshelf, now)
        reading = candidates.get("read_book")
        usual = self._usual_reading_spot(locations) if reading else None
        if usual and self._rng.random() < 0.6:
            from dataclasses import replace

            candidates["read_book"] = replace(reading, aiko_location_id=usual,
                                              move_to_location_id=usual)
        self._add_pet(candidates, items, locations)

        # Window — look outside.
        window = match_location(locations, "window")
        if window is not None:
            candidates["look_outside"] = ActivityPlan(
                key="look_outside",
                posture="leaning",
                activity="looking_outside",
                summary="sat by the window for a bit, watching the world go by",
                aiko_location_id=window.id,
            )

        # Awake rest only. SleepLifecycleWorker owns actual sleep transitions.
        if loc_bed is not None:
            candidates["nap"] = ActivityPlan(
                key="nap",
                posture="lying",
                activity="idle",
                summary="curled up on the bed for a quiet rest",
                aiko_location_id=loc_bed.id,
            )

        # Imagining a drawing needs no drawing tool or invented notebook.
        candidates["doodle"] = ActivityPlan(
            key="doodle",
            posture="sitting",
            activity="thinking",
            summary="thought about something I might draw for a while",
            aiko_location_id=(
                loc_beanbag.id if loc_beanbag
                else (loc_desk.id if loc_desk else None)
            ),
        )

        # H22 — light outing. Only offered when its own daylight + cooldown
        # + daily-cap gates pass (or it's MCP-forced), so it stays rare. No
        # A furnished entrance can be her return spot. No physical item goes on an outing.
        outing_forced = (
            self._forced_activity_key == "outing" and self._outings_enabled()
        )
        if outing_forced or self._outing_eligible(now):
            hall = next((i.location_id for i in items
                         if i.slug == "hall_console" and i.state.get("home_area")), None)
            candidates["outing"] = ActivityPlan(
                key="outing", aiko_location_id=hall,
                posture="standing" if hall else "sitting",
                activity="idle",
                summary=self._rng.choice(OUTING_BEATS),
            )

        # Fallback — let her thoughts wander. Always available.
        candidates["stretching"] = ActivityPlan(
            key="stretching", posture="standing", activity="stretching",
            summary="took a quiet break to stretch and loosen up",
        )
        candidates["wander"] = ActivityPlan(
            key="wander",
            posture="curled_up",
            activity="thinking",
            summary="let my thoughts wander without trying to turn them into a task",
            aiko_location_id=(
                loc_window.id if loc_window
                else (loc_beanbag.id if loc_beanbag else None)
            ),
        )

        return RoomSnapshot(
            items=items, locations=locations, candidates=candidates,
            scene_id=scene_id,
        )

    # ── individual inventory-backed beats ────────────────────────────

    def _add_snack(
        self,
        candidates: dict[str, ActivityPlan],
        items: list[Any],
        loc_kitchen: Any,
        period: str,
    ) -> None:
        """Eat something the user (or a harvest) left in the kitchenette.

        K91 — what she reaches for and how she describes it both follow
        the hour: breakfast and dinner lean on what the garden gave her,
        a 2 a.m. raid leans on the biscuit tin.
        """
        food = beat_detail.pick_food(items, period=period)
        if food is None:
            return
        candidates["snack"] = ActivityPlan(
            key="snack",
            posture="sitting",
            activity="eating" if period in ("morning", "midday", "evening")
            else "snacking",
            summary=beat_detail.snack_summary(food, period=period),
            consume_item_id=food.id,
            aiko_location_id=loc_kitchen.id if loc_kitchen else None,
        )

    def _add_tea(
        self,
        candidates: dict[str, ActivityPlan],
        items: list[Any],
        loc_kitchen: Any,
    ) -> None:
        """Pour from the pot — but only while there's tea left in it.

        The pot is a gadget, so the food-based snack beat never sees it,
        and an empty pot yields no candidate rather than a cup she
        couldn't have poured.
        """
        pot = next(
            (
                i
                for i in items
                if (
                    getattr(i, "slug", "") == "tea_pot"
                    or "tea pot" in (getattr(i, "name", "") or "").lower()
                ) and beat_detail.tea_summary(i)
            ),
            None,
        )
        if pot is None:
            return
        tea_line = beat_detail.tea_summary(pot)
        if not tea_line:
            return
        candidates["tea"] = ActivityPlan(
            key="tea",
            posture="standing",
            activity="making_tea",
            summary=tea_line,
            aiko_location_id=loc_kitchen.id if loc_kitchen else None,
            item_effect=ItemEffect(item_id=pot.id, action=EFFECT_POUR_TEA),
        )

    def _add_book(
        self,
        candidates: dict[str, ActivityPlan],
        items: list[Any],
        loc_beanbag: Any,
        loc_bookshelf: Any,
        now: datetime,
    ) -> None:
        """Curl up with a readable book, retaining its own progress."""
        books = [
            item for item in items
            if (
                getattr(item, "kind", "") == "book"
                or "book" in (getattr(item, "name", "") or "").lower()
            ) and available_book_step(getattr(item, "state", None)) is not None
        ]
        if not books:
            return
        book = self._paused_book(books, now)
        if book is None:
            book = books[0] if len(books) == 1 else self._rng.choice(books)
        dest_id = (
            loc_beanbag.id if loc_beanbag
            else (loc_bookshelf.id if loc_bookshelf else None)
        )
        candidates["read_book"] = ActivityPlan(
            key="read_book",
            posture="curled_up",
            activity="reading",
            summary=beat_detail.read_book_summary(book),
            aiko_location_id=dest_id,
            move_item_id=book.id,
            move_to_location_id=dest_id,
            item_effect=ItemEffect(
                item_id=book.id, action=EFFECT_ADVANCE_BOOK,
            ),
        )

    def _add_pet(
        self,
        candidates: dict[str, ActivityPlan],
        items: list[Any],
        locations: list[Any],
    ) -> None:
        """Wander the cat to another spot for company."""
        pet = next(
            (
                i
                for i in items
                if getattr(i, "kind", "") in ("pet", "animal")
                or "cat" in (getattr(i, "name", "") or "").lower()
            ),
            None,
        )
        if pet is None or not locations:
            return
        pet_scene = None
        pet_loc_id = getattr(pet, "location_id", None)
        if pet_loc_id is not None:
            for loc in locations:
                if loc.id == pet_loc_id:
                    pet_scene = getattr(loc, "scene_id", None)
                    break
        other = [
            loc for loc in locations
            if loc.id != pet_loc_id
            and (
                pet_scene is None
                or getattr(loc, "scene_id", pet_scene) == pet_scene
            )
        ]
        target = self._rng.choice(other) if other else None
        if target is None:
            return
        candidates["move_cat"] = ActivityPlan(
            key="move_cat",
            posture="sitting",
            activity="idle",
            summary=pet.name + " curled up next to me and kept me company",
            move_item_id=pet.id,
            move_to_location_id=target.id,
            restore_moved_item=False,
        )


__all__ = ["ActivityCandidatesMixin"]
