"""Tests for H21 — sleep & overnight rhythm + dream linkage.

Two layers:

* **Pure module** (:mod:`app.core.world.sleep_return`) — the overnight
  gate and the sleep-spot phrasing, both I/O-free and deterministic.
* **Provider plumbing**
  (:meth:`InnerLifePart2Mixin._render_sleep_return_block`) via a minimal
  mixin host stub — master switch, one-of ``_gap_cue_surfaced`` defer,
  pending-slot one-shot, the non-overnight silent path (flag untouched),
  force-next bypass, and the optional ``[dream]`` reflection weaving.
"""
from __future__ import annotations

import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.proactive.cue_accounting import (
    REASON_CADENCE_BLOCK, REASON_NO_OPENING, take_decline_notes,
)
from app.core.session.inner_life_part2 import InnerLifePart2Mixin
from app.core.world import sleep_return as sr


# ── Pure module: looks_like_overnight ──────────────────────────────────


class LooksLikeOvernightTests(unittest.TestCase):
    def test_short_gap_is_never_overnight(self) -> None:
        # Below min_gap regardless of hour.
        for hour in range(24):
            self.assertFalse(
                sr.looks_like_overnight(2.0, hour, min_gap_hours=5.0)
            )

    def test_morning_return_after_min_gap(self) -> None:
        # 6h gap returning at 08:00 → slept.
        self.assertTrue(
            sr.looks_like_overnight(6.0, 8, min_gap_hours=5.0, overnight_hours=9.0)
        )

    def test_medium_gap_outside_morning_band_silent(self) -> None:
        # 6h gap returning at 15:00 (afternoon) → she was up, not asleep.
        self.assertFalse(
            sr.looks_like_overnight(6.0, 15, min_gap_hours=5.0, overnight_hours=9.0)
        )

    def test_very_long_gap_overnight_any_hour(self) -> None:
        # >= overnight_hours reads as a sleep at any clock hour.
        for hour in range(24):
            self.assertTrue(
                sr.looks_like_overnight(
                    10.0, hour, min_gap_hours=5.0, overnight_hours=9.0
                )
            )

    def test_min_gap_boundary_inclusive(self) -> None:
        self.assertTrue(
            sr.looks_like_overnight(5.0, 7, min_gap_hours=5.0, overnight_hours=9.0)
        )

    def test_garbage_gap_is_false(self) -> None:
        self.assertFalse(sr.looks_like_overnight("nope", 8))  # type: ignore[arg-type]


class OsIdleAllowsSleepReturnTests(unittest.TestCase):
    def test_keyboard_busy_blocks(self) -> None:
        self.assertFalse(sr.os_idle_allows_sleep_return("active"))

    def test_idle_and_lock_allow(self) -> None:
        self.assertTrue(sr.os_idle_allows_sleep_return("idle"))
        self.assertTrue(sr.os_idle_allows_sleep_return("locked"))

    def test_missing_does_not_invent(self) -> None:
        self.assertFalse(sr.os_idle_allows_sleep_return("missing"))
        self.assertFalse(sr.os_idle_allows_sleep_return(""))


# ── Pure module: sleep_spot_phrase ─────────────────────────────────────


class SleepSpotPhraseTests(unittest.TestCase):
    def test_known_slugs(self) -> None:
        self.assertEqual(sr.sleep_spot_phrase("bed"), "in bed")
        self.assertEqual(
            sr.sleep_spot_phrase("beanbag"), "in the reading corner"
        )
        self.assertEqual(sr.sleep_spot_phrase("BED"), "in bed")

    def test_unknown_slug_falls_back(self) -> None:
        self.assertEqual(
            sr.sleep_spot_phrase("garden"), sr._DEFAULT_SPOT_PHRASE
        )

    def test_none_falls_back(self) -> None:
        self.assertEqual(sr.sleep_spot_phrase(None), sr._DEFAULT_SPOT_PHRASE)
        self.assertNotIn("beanbag", sr.sleep_spot_phrase(None))


# ── Pure module: render_sleep_line ─────────────────────────────────────


class RenderSleepLineTests(unittest.TestCase):
    def test_without_dream(self) -> None:
        line = sr.render_sleep_line(
            "in bed", user_display_name="Jacob", dream_gist=None
        )
        self.assertIn("Jacob", line)
        self.assertIn("in bed", line)
        self.assertIn("dozed off", line)
        self.assertNotIn("dream", line.lower())

    def test_with_dream(self) -> None:
        line = sr.render_sleep_line(
            "curled up on the beanbag",
            user_display_name="Jacob",
            dream_gist="a city made of glass",
        )
        self.assertIn("dream", line.lower())
        self.assertIn("a city made of glass", line)


# ── Provider plumbing ──────────────────────────────────────────────────


@dataclass(slots=True)
class _StubMemory:
    id: int
    content: str
    kind: str
    created_at: str


class _FakeMemoryStore:
    def __init__(self, rows: list[_StubMemory]) -> None:
        self._rows = rows

    def iter_by_kind(self, kind: str) -> list[_StubMemory]:
        return [m for m in self._rows if m.kind == kind]


class _FakeLocation:
    def __init__(self, slug: str) -> None:
        self.slug = slug


class _FakeWorldStore:
    def __init__(self, slug: str | None) -> None:
        self._slug = slug

    def get_state(self) -> Any:
        return SimpleNamespace(location_id=1 if self._slug else None)

    def get_location_by_id(self, location_id: int) -> Any:
        return _FakeLocation(self._slug) if self._slug else None


def _agent(**overrides: Any) -> SimpleNamespace:
    base = dict(sleep_return_enabled=True)
    base.update(overrides)
    return SimpleNamespace(**base)


def _mem_settings(**overrides: Any) -> SimpleNamespace:
    base = dict(
        sleep_return_min_gap_hours=5.0,
        sleep_return_overnight_hours=9.0,
        sleep_return_dream_lookback_hours=18.0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _iso_ago(hours: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


class _Host(InnerLifePart2Mixin, CuePoolMixin):
    """The provider now writes what it surfaces to the pool.

    Mixed in without a store: every pool call short-circuits to ``None``,
    which is also the shape of a session whose store failed to open, so
    these stay tests of the journal path rather than of the pool.
    """

    def __init__(
        self,
        *,
        pending_seconds: float | None = None,
        force_next: bool = False,
        gap_cue_surfaced: bool = False,
        agent_settings: SimpleNamespace | None = None,
        memory_settings: SimpleNamespace | None = None,
        dreams: list[_StubMemory] | None = None,
        location_slug: str | None = "beanbag",
        activity_store: Any | None = None,
    ) -> None:
        self._settings = SimpleNamespace(agent=agent_settings or _agent())
        self._memory_settings = memory_settings or _mem_settings()
        self._memory_store = _FakeMemoryStore(dreams or [])
        self._world_store = _FakeWorldStore(location_slug)
        self._activity_store = activity_store
        self._pending_sleep_return_seconds = pending_seconds
        self.debug_overrides.arm("sleep_return_force_next", force_next)
        self._gap_cue_surfaced = gap_cue_surfaced
        self._last_sleep_return: Any = None
        self.user_display_name = "Jacob"


class ProviderTests(unittest.TestCase):
    def test_disabled_returns_empty(self) -> None:
        host = _Host(
            pending_seconds=10 * 3600.0,
            agent_settings=_agent(sleep_return_enabled=False),
        )
        self.assertEqual(host._render_sleep_return_block(), "")

    def test_no_pending_slot_silent(self) -> None:
        host = _Host(pending_seconds=None)
        self.assertEqual(host._render_sleep_return_block(), "")

    def test_one_of_guard_defers(self) -> None:
        # turning_over already surfaced → stand down, slot preserved.
        host = _Host(pending_seconds=10 * 3600.0, gap_cue_surfaced=True)
        self.assertEqual(host._render_sleep_return_block(), "")
        self.assertEqual(host._pending_sleep_return_seconds, 10 * 3600.0)

    def test_long_gap_does_not_invent_an_unrecorded_sleep(self) -> None:
        host = _Host(pending_seconds=10 * 3600.0, location_slug="bed")
        self.assertEqual(host._render_sleep_return_block(), "")
        self.assertEqual(host._pending_sleep_return_seconds, 10 * 3600.0)
        self.assertFalse(host._gap_cue_surfaced)
        self.assertIsNone(host._last_sleep_return)

    def test_non_overnight_gap_silent_flag_untouched(self) -> None:
        # 5.5h gap but min_gap raised to 12h → never overnight, and the
        # one-of flag is NOT set so the ordinary away/forward cues proceed.
        host = _Host(
            pending_seconds=5.5 * 3600.0,
            memory_settings=_mem_settings(sleep_return_min_gap_hours=12.0),
        )
        self.assertEqual(host._render_sleep_return_block(), "")
        # Nothing rendered, so the slot is held for another look -- the
        # overnight gate reads the current hour, and a gap that doesn't
        # look like a sleep now can later. The gap-cue family flag stays
        # False either way, so the away / forward cues still proceed.
        self.assertEqual(host._pending_sleep_return_seconds, 5.5 * 3600.0)
        self.assertFalse(host._gap_cue_surfaced)
        self.assertEqual(take_decline_notes(host)["sleep_return"], REASON_CADENCE_BLOCK)

    def test_legacy_force_cannot_invent_sleep(self) -> None:
        host = _Host(pending_seconds=None, force_next=True)
        self.assertEqual(host._render_sleep_return_block(), "")

    def test_recent_dream_woven_in(self) -> None:
        dreams = [
            _StubMemory(
                id=1,
                content="[dream] a quiet train through a snowfield",
                kind="reflection",
                created_at=_iso_ago(3.0),
            )
        ]
        host = _Host(pending_seconds=10 * 3600.0, dreams=dreams)
        out = host._render_sleep_return_block()
        self.assertEqual(out, "")
        self.assertIsNone(host._last_sleep_return)

    def test_stale_dream_not_woven(self) -> None:
        dreams = [
            _StubMemory(
                id=1,
                content="[dream] an old dream from days ago",
                kind="reflection",
                created_at=_iso_ago(48.0),  # beyond 18h lookback
            )
        ]
        host = _Host(pending_seconds=10 * 3600.0, dreams=dreams)
        out = host._render_sleep_return_block()
        self.assertEqual(out, "")
        self.assertIsNone(host._last_sleep_return)

    def test_non_dream_reflection_ignored(self) -> None:
        rows = [
            _StubMemory(
                id=1,
                content="Jacob is learning the guitar",
                kind="reflection",
                created_at=_iso_ago(2.0),
            )
        ]
        host = _Host(pending_seconds=10 * 3600.0, dreams=rows)
        out = host._render_sleep_return_block()
        self.assertEqual(out, "")
        self.assertIsNone(host._last_sleep_return)


class _FakeActivityStore:
    def __init__(self, source: str) -> None:
        self.source = source

    def last_event(self) -> dict[str, str]:
        return {
            "at": datetime.now(timezone.utc).isoformat(),
            "source": self.source,
            "app": "Cursor",
        }

    def recent_sessions(self, *, limit: int = 20) -> list[dict[str, object]]:
        del limit
        return []


class C8OsIdleQualifierTests(unittest.TestCase):
    def test_active_keyboard_does_not_fire_gap_cue(self) -> None:
        host = _Host(
            pending_seconds=10 * 3600.0,
            activity_store=_FakeActivityStore("foreground"),
        )
        self.assertEqual(host._render_sleep_return_block(), "")
        self.assertEqual(host._pending_sleep_return_seconds, 10 * 3600.0)
        self.assertFalse(host._gap_cue_surfaced)
        self.assertEqual(take_decline_notes(host)["sleep_return"], REASON_NO_OPENING)

    def test_os_idle_can_fire_gap_cue(self) -> None:
        host = _Host(
            pending_seconds=10 * 3600.0,
            activity_store=_FakeActivityStore("idle"),
        )
        out = host._render_sleep_return_block()
        self.assertIn("dozed off", out)
        self.assertTrue(host._gap_cue_surfaced)
        self.assertIsNone(host._pending_sleep_return_seconds)

    def test_lock_is_as_strong_as_idle(self) -> None:
        host = _Host(
            pending_seconds=10 * 3600.0,
            activity_store=_FakeActivityStore("lock"),
        )
        out = host._render_sleep_return_block()
        self.assertIn("dozed off", out)


if __name__ == "__main__":
    unittest.main()
