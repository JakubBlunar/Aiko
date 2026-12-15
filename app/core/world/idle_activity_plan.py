"""Shared vocabulary for K36 idle beats.

Split out of :mod:`app.core.world.idle_activity_worker` so the worker and
its candidate-building mixin can both depend on the plan types without
importing each other. Nothing here does I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.world.idle_creations import CreationDraft


# K91 — the effects a beat may have on the item it acted on. Deliberately
# a closed set: the transition math is H20's (``room_evolution``) or the
# store's (``water_plant``), so a beat can only ever move an item along a
# path the room already understands.
EFFECT_ADVANCE_BOOK = "advance_book"
EFFECT_POUR_TEA = "pour_tea"
EFFECT_WATER_PLANT = "water_plant"
VALID_EFFECTS: frozenset[str] = frozenset(
    {EFFECT_ADVANCE_BOOK, EFFECT_POUR_TEA, EFFECT_WATER_PLANT}
)

# Periods during which stepping out reads as natural (no 3 a.m. strolls).
OUTING_DAYLIGHT_PERIODS: frozenset[str] = frozenset(
    {"early_morning", "morning", "midday", "afternoon", "evening"}
)

# Varied past-tense outing flavours. She's back by the time the beat is
# journalled as imagination, not physical travel.
OUTING_BEATS: tuple[str, ...] = (
    "imagined taking a little walk somewhere quiet",
    "daydreamed about a cosy cafe for a while",
    "imagined a little street I might like to explore",
)


@dataclass(frozen=True, slots=True)
class ItemEffect:
    """A state change a beat leaves behind on one item.

    Declarative on purpose: the plan names the item and the transition,
    and the worker resolves it against the live row at apply time. That
    keeps candidate building free of writes and means a stale candidate
    can never write stale state.
    """

    item_id: int
    action: str


@dataclass(frozen=True)
class ActivityPlan:
    """One chosen idle beat + the world mutation it implies."""

    key: str
    posture: str
    activity: str
    summary: str
    consume_item_id: int | None = None
    move_item_id: int | None = None
    move_to_location_id: int | None = None
    # After the beat, put ``move_item_id`` back at home (a book she
    # took to the beanbag). False for beats whose whole point is the
    # relocation (the cat wandering to another cushion).
    restore_moved_item: bool = True
    # Room rearrangements use the household token below.
    # H13 — where Aiko herself relocates to for this beat (None = stay put).
    aiko_location_id: int | None = None
    # H14 — set when the worker LLM already composed a final summary, so
    # run() skips the rephrase pass.
    precomposed: bool = False
    # K91 — the state this beat writes back, so what she says she did and
    # what her room shows stop drifting apart.
    item_effect: ItemEffect | None = None
    creation: CreationDraft | None = None
    home_action_token: str = ""
    home_action_drawing: dict[str, Any] | None = None
    next_interest: str | dict = ""
    sip_source: str = ""
    placement_options: tuple[int, ...] = ()
    placement_purpose: str | None = None
    collection_name: str | None = None
    catalogue_choice: str = ""


@dataclass(frozen=True, slots=True)
class RoomSnapshot:
    """The room as one candidate-building pass saw it."""

    items: list[Any]
    locations: list[Any]
    candidates: dict[str, ActivityPlan]
    scene_id: int | None = None


def match_location(locations: list[Any], *keywords: str) -> Any | None:
    """First location whose slug/name contains any keyword (slug wins).

    Used by H13 to resolve a beat's cozy spot from whatever the room
    actually has, tolerant of renamed/removed locations.
    """
    if not locations:
        return None
    kws = [k.lower() for k in keywords if k]
    # Prefer an exact slug match, then substring on slug, then on name.
    for loc in locations:
        if (getattr(loc, "slug", "") or "").lower() in kws:
            return loc
    for loc in locations:
        slug = (getattr(loc, "slug", "") or "").lower()
        if any(k in slug for k in kws):
            return loc
    for loc in locations:
        name = (getattr(loc, "name", "") or "").lower()
        if any(k in name for k in kws):
            return loc
    return None


__all__ = [
    "EFFECT_ADVANCE_BOOK",
    "EFFECT_POUR_TEA",
    "EFFECT_WATER_PLANT",
    "VALID_EFFECTS",
    "OUTING_BEATS",
    "OUTING_DAYLIGHT_PERIODS",
    "ActivityPlan",
    "ItemEffect",
    "RoomSnapshot",
    "match_location",
]
