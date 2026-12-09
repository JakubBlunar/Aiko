"""Tests for the K52 wants ledger — pure math, feeder worker, and
prompt-assembler slot wiring.

The pure module (``app/core/conversation/wants_ledger.py``) carries
all lifecycle math; the worker tests use tiny in-memory fakes for the
kv store / memory store / goal store; the slot tests mirror the K15
``VulnerabilityBudgetProviderSlotTests`` shape.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.concepts.concept_diets import diet_for
from app.core.conversation import wants_ledger as wl
from app.core.conversation.wants_ledger_worker import WantsLedgerWorker


_NOW = datetime(2026, 6, 12, 12, 0, 0, tzinfo=timezone.utc)


def _state_with(*wants: wl.Want) -> wl.LedgerState:
    return wl.LedgerState(wants=tuple(wants))


def _want(
    text: str = "ask Jacob about the espresso machine",
    *,
    pressure: float = 0.2,
    created_at: datetime = _NOW,
    source_ref: str = "manual:x",
) -> wl.Want:
    iso = created_at.isoformat()
    return wl.Want(
        id="w" + source_ref[-4:],
        text=text,
        kind="ask",
        source="manual",
        source_ref=source_ref,
        created_at=iso,
        pressure=pressure,
        last_growth_at=iso,
    )


class SerializationTests(unittest.TestCase):
    def test_roundtrip(self) -> None:
        state, added = wl.add_want(
            wl.LedgerState(),
            text="tell Jacob about the novel you read",
            kind="share",
            source="manual",
            source_ref="manual:1",
            now=_NOW,
        )
        self.assertTrue(added)
        state = wl.mark_acted(
            wl.add_want(
                state,
                text="ask about the garden project",
                kind="ask",
                source="manual",
                source_ref="manual:2",
                now=_NOW,
            )[0],
            state.wants[0].id if state.wants else "",
            _NOW,
        )
        blob = wl.serialize(state)
        back = wl.deserialize(blob)
        self.assertEqual(len(back.wants), len(state.wants))
        self.assertEqual(back.acted_map(), state.acted_map())

    def test_corrupt_input_returns_empty(self) -> None:
        self.assertEqual(wl.deserialize(None).wants, ())
        self.assertEqual(wl.deserialize("").wants, ())
        self.assertEqual(wl.deserialize("not json").wants, ())
        self.assertEqual(wl.deserialize("[1,2]").wants, ())

    def test_deserialize_clamps_pressure(self) -> None:
        blob = json.dumps({
            "wants": [{
                "id": "a", "text": "x y z", "kind": "ask",
                "source": "manual", "source_ref": "m:1",
                "created_at": _NOW.isoformat(),
                "pressure": 7.5, "last_growth_at": _NOW.isoformat(),
            }],
            "recently_acted": {},
        })
        state = wl.deserialize(blob)
        self.assertEqual(state.wants[0].pressure, 1.0)


class AddWantTests(unittest.TestCase):
    def test_adds(self) -> None:
        state, added = wl.add_want(
            wl.LedgerState(),
            text="ask Jacob about the marathon training",
            kind="ask", source="manual", source_ref="m:1", now=_NOW,
        )
        self.assertTrue(added)
        self.assertEqual(len(state.wants), 1)
        self.assertEqual(state.wants[0].pressure, 0.15)

    def test_refuses_empty_text(self) -> None:
        _, added = wl.add_want(
            wl.LedgerState(),
            text="   ", kind="ask", source="manual",
            source_ref="m:1", now=_NOW,
        )
        self.assertFalse(added)

    def test_refuses_duplicate_source_ref(self) -> None:
        state = _state_with(_want(source_ref="seed:5"))
        _, added = wl.add_want(
            state,
            text="completely different topic entirely",
            kind="ask", source="curiosity_seed",
            source_ref="seed:5", now=_NOW,
        )
        self.assertFalse(added)

    def test_refuses_recently_acted_ref(self) -> None:
        state = wl.LedgerState(
            recently_acted=(("seed:5", _NOW.isoformat()),),
        )
        _, added = wl.add_want(
            state,
            text="ask about the violin lessons",
            kind="ask", source="curiosity_seed",
            source_ref="seed:5", now=_NOW,
        )
        self.assertFalse(added)

    def test_refuses_overlapping_text(self) -> None:
        state = _state_with(
            _want("ask Jacob about the espresso machine delivery"),
        )
        _, added = wl.add_want(
            state,
            text="ask whether the espresso machine delivery arrived",
            kind="ask", source="manual", source_ref="m:2", now=_NOW,
        )
        self.assertFalse(added)

    def test_refuses_at_cap(self) -> None:
        state = wl.LedgerState()
        topics = (
            "ask about the violin recital",
            "share the meteor shower story",
            "steer toward the jazz chord goal",
        )
        for i, topic in enumerate(topics):
            state, _ = wl.add_want(
                state,
                text=topic,
                kind="ask", source="manual",
                source_ref=f"m:{i}", now=_NOW,
            )
        self.assertEqual(len(state.wants), 3)
        _, added = wl.add_want(
            state,
            text="yet another brand new fresh idea",
            kind="ask", source="manual", source_ref="m:9",
            now=_NOW, cap=3,
        )
        self.assertFalse(added)

    def test_unknown_kind_normalises_to_ask(self) -> None:
        state, _ = wl.add_want(
            wl.LedgerState(),
            text="mention the meteor shower tonight",
            kind="demand", source="manual", source_ref="m:1", now=_NOW,
        )
        self.assertEqual(state.wants[0].kind, "ask")


class PerSourceCapTests(unittest.TestCase):
    """H29 drain 3 — a total cap belongs to the fastest producer.

    The feeder offers curiosity seeds before anything else and never
    runs short of them, so on the live install they held 7 of 8 slots
    and goals and pursuits could not claim one at all. The cap is per
    source rather than a priority order: the failure is monopoly, and
    whichever producer happened to be fastest would cause it.
    """

    def _fill(self, source: str, count: int, *, cap: int = 8,
              per_source_cap: int = 4) -> wl.LedgerState:
        state = wl.LedgerState()
        topics = (
            "the violin recital downtown",
            "that meteor shower story",
            "the jazz chord progression",
            "sourdough starter troubles",
            "the kiln at the pottery studio",
            "rooftop skyline sketching",
        )
        for i in range(count):
            state, _ = wl.add_want(
                state,
                text=f"bring up {topics[i % len(topics)]} number {i}",
                kind="ask", source=source, source_ref=f"{source}:{i}",
                now=_NOW, cap=cap, per_source_cap=per_source_cap,
            )
        return state

    def test_one_source_cannot_take_the_whole_ledger(self) -> None:
        state = self._fill("curiosity_seed", 6, cap=8, per_source_cap=4)
        self.assertEqual(len(state.wants), 4)

    def test_the_slots_it_cannot_take_stay_open_for_others(self) -> None:
        state = self._fill("curiosity_seed", 6, cap=8, per_source_cap=4)
        state, added = wl.add_want(
            state,
            text="steer toward finishing the greenhouse",
            kind="steer", source="goal", source_ref="goal:1",
            now=_NOW, cap=8, per_source_cap=4,
        )
        self.assertTrue(added)
        by_source = [w.source for w in state.wants]
        self.assertEqual(by_source.count("curiosity_seed"), 4)
        self.assertEqual(by_source.count("goal"), 1)

    def test_zero_disables_the_per_source_cap(self) -> None:
        state = self._fill("curiosity_seed", 6, cap=8, per_source_cap=0)
        self.assertEqual(len(state.wants), 6)

    def test_the_total_cap_still_binds(self) -> None:
        # Two sources, generous per-source cap, small total.
        state = self._fill("curiosity_seed", 3, cap=4, per_source_cap=4)
        state, added = wl.add_want(
            state,
            text="steer toward finishing the greenhouse",
            kind="steer", source="goal", source_ref="goal:1",
            now=_NOW, cap=4, per_source_cap=4,
        )
        self.assertTrue(added)
        _, overflow = wl.add_want(
            state,
            text="share the thing about tide pools",
            kind="share", source="pursuit", source_ref="pursuit:1",
            now=_NOW, cap=4, per_source_cap=4,
        )
        self.assertFalse(overflow)

    def test_a_freed_slot_does_not_go_back_to_the_monopolist(self) -> None:
        """The live mechanic, played forward.

        A seed want is acted on and the feeder runs minutes later. Under
        the old rule the freed slot went straight back to a seed because
        seeds are offered first; the cap means it is still there when a
        slower producer next has something.
        """
        state = self._fill("curiosity_seed", 4, cap=8, per_source_cap=4)
        state = wl.mark_acted(state, state.wants[0].id, _NOW)
        self.assertEqual(len(state.wants), 3)
        state, added = wl.add_want(
            state,
            text="bring up the harbour fog thing entirely new",
            kind="ask", source="curiosity_seed", source_ref="cue:99",
            now=_NOW, cap=8, per_source_cap=4,
        )
        self.assertTrue(added)
        _, blocked = wl.add_want(
            state,
            text="bring up a fifth completely unrelated curiosity",
            kind="ask", source="curiosity_seed", source_ref="cue:100",
            now=_NOW, cap=8, per_source_cap=4,
        )
        self.assertFalse(blocked)


class GrowthTests(unittest.TestCase):
    def test_pressure_grows_with_elapsed_days(self) -> None:
        state = _state_with(_want(pressure=0.15, created_at=_NOW))
        later = _NOW + timedelta(days=2)
        grown = wl.apply_growth(
            state, later,
            growth_per_day=0.25, max_age_days=14.0,
            reentry_cooldown_days=5.0,
        )
        self.assertAlmostEqual(grown.wants[0].pressure, 0.65, places=2)

    def test_pressure_clamps_at_one(self) -> None:
        state = _state_with(_want(pressure=0.9, created_at=_NOW))
        grown = wl.apply_growth(
            state, _NOW + timedelta(days=5),
            growth_per_day=0.25, max_age_days=14.0,
            reentry_cooldown_days=5.0,
        )
        self.assertEqual(grown.wants[0].pressure, 1.0)

    def test_stale_want_expires(self) -> None:
        state = _state_with(_want(created_at=_NOW - timedelta(days=20)))
        grown = wl.apply_growth(
            state, _NOW,
            growth_per_day=0.25, max_age_days=14.0,
            reentry_cooldown_days=5.0,
        )
        self.assertEqual(grown.wants, ())

    def test_cooldown_sweeps_after_window(self) -> None:
        state = wl.LedgerState(recently_acted=(
            ("old:1", (_NOW - timedelta(days=8)).isoformat()),
            ("new:1", (_NOW - timedelta(days=1)).isoformat()),
        ))
        grown = wl.apply_growth(
            state, _NOW,
            growth_per_day=0.25, max_age_days=14.0,
            reentry_cooldown_days=5.0,
        )
        self.assertEqual(grown.acted_map().keys(), {"new:1"})

    def test_no_growth_when_disabled(self) -> None:
        state = _state_with(_want(pressure=0.2))
        grown = wl.apply_growth(
            state, _NOW + timedelta(days=3),
            growth_per_day=0.0, max_age_days=14.0,
            reentry_cooldown_days=5.0,
        )
        self.assertEqual(grown.wants[0].pressure, 0.2)


class ActedTests(unittest.TestCase):
    def test_mark_acted_removes_and_cools(self) -> None:
        want = _want(source_ref="seed:7")
        state = _state_with(want)
        after = wl.mark_acted(state, want.id, _NOW)
        self.assertEqual(after.wants, ())
        self.assertIn("seed:7", after.acted_map())

    def test_mark_acted_unknown_id_noop(self) -> None:
        state = _state_with(_want())
        after = wl.mark_acted(state, "nope", _NOW)
        self.assertEqual(len(after.wants), 1)

    def test_detect_acted_on_overlap(self) -> None:
        want = _want("ask Jacob about the espresso machine delivery")
        state = _state_with(want)
        hits = wl.detect_acted(
            state,
            "oh hey -- did that espresso machine delivery ever show up?",
        )
        self.assertEqual(hits, [want.id])

    def test_detect_acted_short_want_adapts_threshold(self) -> None:
        # Only two content words ("violin", "lessons") -- the required
        # overlap clamps down to 2 so the want can still match.
        want = _want("ask about the violin lessons")
        state = _state_with(want)
        hits = wl.detect_acted(state, "how are the violin lessons going?")
        self.assertEqual(hits, [want.id])

    def test_detect_acted_no_overlap_silent(self) -> None:
        state = _state_with(_want("ask about the espresso machine"))
        self.assertEqual(
            wl.detect_acted(state, "the weather is nice today"), [],
        )


class BrushOffTests(unittest.TestCase):
    """An imperative she was handed and didn't take costs the want.

    Without the charge the imperative band is a ratchet: the strongest
    want crosses the threshold, renders "bring it up THIS
    conversation", grows overnight and renders again — the same
    directive every turn for a topic she has now declined repeatedly.
    """

    def test_charge_lowers_pressure_and_keeps_the_want(self) -> None:
        want = _want(pressure=0.9)
        after, dropped = wl.brush_off(
            _state_with(want), want.id, decay=0.6, floor=0.2,
        )
        self.assertFalse(dropped)
        self.assertAlmostEqual(after.wants[0].pressure, 0.3)

    def test_a_rival_want_takes_the_next_slot(self) -> None:
        loud = _want("ask about the kiln firing", pressure=0.9,
                     source_ref="m:1")
        quiet = _want("ask about the bread starter", pressure=0.75,
                      source_ref="m:2")
        after, _ = wl.brush_off(
            _state_with(loud, quiet), loud.id, decay=0.6, floor=0.2,
        )
        strongest = max(after.wants, key=lambda w: w.pressure)
        self.assertEqual(strongest.id, quiet.id)

    def test_a_thoroughly_ignored_want_leaves_the_ledger(self) -> None:
        want = _want(pressure=0.7)
        after, dropped = wl.brush_off(
            _state_with(want), want.id, decay=0.6, floor=0.2,
        )
        self.assertTrue(dropped)
        self.assertEqual(after.wants, ())

    def test_charge_never_arms_a_reentry_cooldown(self) -> None:
        # She didn't act on it, so there is nothing to cool down
        # against -- the feeder is free to re-offer the topic later.
        want = _want(pressure=0.7, source_ref="cue:3")
        after, _ = wl.brush_off(
            _state_with(want), want.id, decay=0.6, floor=0.2,
        )
        self.assertEqual(after.acted_map(), {})

    def test_unknown_id_noop(self) -> None:
        state = _state_with(_want(pressure=0.9))
        after, dropped = wl.brush_off(state, "nope", decay=0.6, floor=0.2)
        self.assertFalse(dropped)
        self.assertEqual(after.wants[0].pressure, 0.9)


class DropSourceRefsTests(unittest.TestCase):
    def test_drops_matching_refs_no_cooldown(self) -> None:
        state = _state_with(
            _want("a", source_ref="seed:1"),
            _want("b", source_ref="goal:2"),
        )
        after, dropped = wl.drop_source_refs(state, {"seed:1"})
        self.assertEqual(len(dropped), 1)
        self.assertEqual({w.source_ref for w in after.wants}, {"goal:2"})
        # Producer-gone pruning must NOT arm a re-entry cooldown.
        self.assertEqual(after.acted_map(), {})

    def test_empty_refs_noop(self) -> None:
        state = _state_with(_want(source_ref="seed:1"))
        after, dropped = wl.drop_source_refs(state, set())
        self.assertEqual(dropped, [])
        self.assertEqual(len(after.wants), 1)

    def test_unmatched_ref_noop(self) -> None:
        state = _state_with(_want(source_ref="seed:1"))
        after, dropped = wl.drop_source_refs(state, {"seed:999"})
        self.assertEqual(dropped, [])
        self.assertEqual(len(after.wants), 1)


def _sourced(
    source: str,
    *,
    kind: str = "ask",
    pressure: float = 0.2,
    text: str = "",
    wid: str = "",
) -> wl.Want:
    iso = _NOW.isoformat()
    return wl.Want(
        id=wid or f"w-{source}-{kind}",
        text=text or f"a {source} want",
        kind=kind,
        source=source,
        source_ref=f"{source}:1",
        created_at=iso,
        pressure=pressure,
        last_growth_at=iso,
    )


class SubstanceTierTests(unittest.TestCase):
    """K93 — pressure is a clock, so it cannot express substance."""

    def test_the_ordering_puts_whimsy_last(self) -> None:
        self.assertGreater(
            wl.substance_tier(_sourced("goal", kind="steer")),
            wl.substance_tier(_sourced("curiosity_seed")),
        )
        self.assertGreater(
            wl.substance_tier(_sourced("pursuit", kind="share")),
            wl.substance_tier(_sourced("curiosity_seed")),
        )

    def test_one_source_two_shapes(self) -> None:
        """K87 split forward-curiosity; the tiers follow that split.

        A ``share`` is a subject of hers. An ``ask`` is the interview
        line the worker's own comment warns about, so it must not ride
        in on the same tier.
        """
        hers = _sourced("forward_curiosity", kind="share")
        about_him = _sourced("forward_curiosity", kind="ask")
        self.assertGreater(
            wl.substance_tier(hers), wl.substance_tier(about_him),
        )

    def test_an_unknown_source_lands_in_the_middle(self) -> None:
        # A producer added later must not silently inherit whimsy's
        # demotion, nor outrank a goal without saying so.
        tier = wl.substance_tier(_sourced("something_new"))
        self.assertEqual(tier, wl.TIER_ABOUT_HIM)
        self.assertGreater(tier, wl.TIER_WHIMSY)
        self.assertLess(tier, wl.TIER_ANCHORED)


class RankForFloorTests(unittest.TestCase):
    def test_substance_beats_a_higher_pressure_seed(self) -> None:
        """The measured case, with the measured numbers.

        A live seed at 0.60 and a goal at 0.50 were exactly the same age
        (1.8 days) -- the seed led only because it was minted at 0.15
        against the goal's 0.05.
        """
        seed = _sourced("curiosity_seed", pressure=0.60)
        goal = _sourced("goal", kind="steer", pressure=0.50)
        pick = wl.strongest_for_floor([seed, goal])
        self.assertEqual(pick.source, "goal")

    def test_pressure_still_orders_within_a_tier(self) -> None:
        old = _sourced("goal", kind="steer", pressure=0.8, wid="old")
        new = _sourced("pursuit", kind="share", pressure=0.2, wid="new")
        self.assertEqual(wl.strongest_for_floor([new, old]).id, "old")

    def test_saturated_pressures_no_longer_tie_on_insertion_order(
        self,
    ) -> None:
        """The second inversion: everything hits 1.0 inside four days.

        At that point pressure carries no information at all and the
        stable sort fell through to ledger order, where seeds are ingested
        first. Substance is what breaks the tie now.
        """
        seed = _sourced("curiosity_seed", pressure=1.0)
        pursuit = _sourced("pursuit", kind="share", pressure=1.0)
        self.assertEqual(
            wl.strongest_for_floor([seed, pursuit]).source, "pursuit",
        )

    def test_the_floor_filters_before_it_ranks(self) -> None:
        """Reordering across a caller's own bar would silence it.

        K54 requires an offer at >= 0.35. A fresh goal must not displace
        a qualifying seed and then fail that gate — that turns "a better
        offer" into "no offer".
        """
        seed = _sourced("curiosity_seed", pressure=0.60)
        fresh_goal = _sourced("goal", kind="steer", pressure=0.05)
        pick = wl.strongest_for_floor(
            [seed, fresh_goal], min_pressure=0.35,
        )
        self.assertEqual(pick.source, "curiosity_seed")

    def test_an_empty_ledger_and_an_unmet_floor_both_give_none(self) -> None:
        self.assertIsNone(wl.strongest_for_floor([]))
        self.assertIsNone(
            wl.strongest_for_floor(
                [_sourced("goal", kind="steer", pressure=0.1)],
                min_pressure=0.7,
            )
        )

    def test_the_flag_restores_pressure_only_order(self) -> None:
        seed = _sourced("curiosity_seed", pressure=0.60)
        goal = _sourced("goal", kind="steer", pressure=0.50)
        pick = wl.strongest_for_floor(
            [seed, goal], substance_first=False,
        )
        self.assertEqual(pick.source, "curiosity_seed")


class ImperativeBandTests(unittest.TestCase):
    """Which want gets the scarce beat, and whether the band still fires."""

    def test_whether_the_band_fires_is_unchanged(self) -> None:
        """K93 changes the pick, never the trigger.

        The qualifying set is a prefix of pressure order, so it is
        non-empty on exactly the turns ``max(pressure) >= threshold``
        admitted. Nothing here may make her go imperative more often.
        """
        below = _state_with(
            _sourced("curiosity_seed", pressure=0.60),
            _sourced("goal", kind="steer", pressure=0.50),
        )
        block = wl.render_block(below, _NOW, imperative_threshold=0.7)
        self.assertFalse(block.startswith("Something you've been wanting"))

        above = _state_with(
            _sourced("curiosity_seed", pressure=0.95),
            _sourced("goal", kind="steer", pressure=0.75),
        )
        block = wl.render_block(above, _NOW, imperative_threshold=0.7)
        self.assertTrue(block.startswith("Something you've been wanting"))

    def test_the_imperative_spends_itself_on_the_anchored_want(self) -> None:
        state = _state_with(
            _sourced(
                "curiosity_seed", pressure=0.95, text="why fonts feel angry",
            ),
            _sourced(
                "goal", kind="steer", pressure=0.75, text="the thing of hers",
            ),
        )
        block = wl.render_block(state, _NOW, imperative_threshold=0.7)
        self.assertIn("the thing of hers", block)
        self.assertNotIn("why fonts feel angry", block)

    def test_whimsy_keeps_its_floor_in_the_soft_list(self) -> None:
        """The asymmetry is the design, not an oversight.

        Free association converts better than anything else on the shelf,
        so it keeps its voice; what it loses is the scarce slots.
        """
        state = _state_with(
            _sourced(
                "curiosity_seed", pressure=0.60, text="why fonts feel angry",
            ),
            _sourced(
                "goal", kind="steer", pressure=0.50, text="the thing of hers",
            ),
        )
        block = wl.render_block(state, _NOW, imperative_threshold=0.7)
        self.assertIn("why fonts feel angry", block)
        self.assertIn("the thing of hers", block)

    def test_the_soft_list_stays_in_pressure_order(self) -> None:
        state = _state_with(
            _sourced("curiosity_seed", pressure=0.60, text="the whim"),
            _sourced("goal", kind="steer", pressure=0.50, text="the goal"),
        )
        block = wl.render_block(state, _NOW, imperative_threshold=0.7)
        self.assertLess(block.index("the whim"), block.index("the goal"))


class RenderTests(unittest.TestCase):
    def test_empty_ledger_silent(self) -> None:
        self.assertEqual(wl.render_block(wl.LedgerState(), _NOW), "")

    def test_soft_band_lists_wants(self) -> None:
        state = _state_with(
            _want("ask about the garden", pressure=0.3, source_ref="a:1"),
            _want("share the novel thing", pressure=0.2, source_ref="b:2"),
        )
        block = wl.render_block(
            state, _NOW, user_display_name="Jacob",
            imperative_threshold=0.7,
        )
        self.assertIn("Things you've been wanting", block)
        self.assertIn("ask about the garden", block)
        self.assertIn("Jacob", block)
        self.assertNotIn("THIS conversation", block)

    def test_imperative_band_single_directive(self) -> None:
        state = _state_with(
            _want(
                "ask about the garden",
                pressure=0.85,
                created_at=_NOW - timedelta(days=3),
            ),
            _want("share the novel thing", pressure=0.2, source_ref="b:2"),
        )
        block = wl.render_block(
            state, _NOW, user_display_name="Jacob",
            imperative_threshold=0.7,
        )
        self.assertIn("THIS conversation", block)
        self.assertIn("ask about the garden", block)
        self.assertNotIn("3 days", block)
        # Waiting affects scheduling, never the apparent duration of a feeling.
        self.assertEqual(block, wl.render_block(state, _NOW + timedelta(days=4),
                                               user_display_name="Jacob"))
        self.assertNotIn("share the novel thing", block)

    def test_soft_band_caps_at_two(self) -> None:
        state = _state_with(
            _want("topic alpha entirely", pressure=0.5, source_ref="a"),
            _want("topic bravo entirely", pressure=0.4, source_ref="b"),
            _want("topic charlie entirely", pressure=0.3, source_ref="c"),
        )
        block = wl.render_block(state, _NOW, imperative_threshold=0.9)
        self.assertIn("alpha", block)
        self.assertIn("bravo", block)
        self.assertNotIn("charlie", block)


# ── feeder worker ───────────────────────────────────────────────────


class _KvStore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        self.data[key] = value


class _FakeCues:
    """Duck-typed cue pool, modelling both reads the worker makes.

    The two are not the same shelf, and the ledger has been wrong about
    the difference twice. ``pending`` answers "may I surface this now",
    which a seed stops satisfying the moment it renders (H28).
    ``resolved_ids`` answers "is this subject settled", which only
    ``used`` and ``superseded`` satisfy — an ``expired`` seed was
    offered and refused, and refusing is the state that most deserves
    to keep wanting (H29). A row carries a state so a test can put a
    seed in either gap.
    """

    class Row:
        def __init__(
            self, id: int, subject: str, state: str = "pending",
        ) -> None:
            self.id = id
            self.subject = subject
            self.text = subject
            self.state = state
            self.payload: dict = {}

    def __init__(self, rows: list["Row"] | None = None) -> None:
        self._rows = list(rows or [])
        self.raises = False

    def pending(self, cue_type: str, *, limit: int = 20) -> list["Row"]:
        assert cue_type == "curiosity_seed"
        if self.raises:
            raise RuntimeError("pool unavailable")
        return [r for r in self._rows if r.state == "pending"][:limit]

    def resolved_ids(self, ids) -> set[int]:
        if self.raises:
            raise RuntimeError("pool unavailable")
        wanted = {int(i) for i in ids}
        return {
            r.id for r in self._rows
            if r.id in wanted and r.state in {"used", "superseded"}
        }

    def get(self, cue_id):
        if self.raises:
            raise RuntimeError("pool unavailable")
        return next((row for row in self._rows if row.id == cue_id), None)


class _FakeGoals:
    class Row:
        def __init__(self, id: int, content: str) -> None:
            self.id = id
            self.content = content

    def __init__(self, rows: list["Row"]) -> None:
        self._rows = rows

    def list_active(self) -> list["Row"]:
        return list(self._rows)


class _FakeConcepts:
    """Duck-typed ``ConceptView``, serving only ``core``.

    Rows carry ``concept_id`` rather than ``id`` because that is what a
    persisted ``Concept`` carries -- the old double named it ``id``, which
    hid the fact that the want ref was reading an attribute the real row
    does not have.
    """

    class Row:
        def __init__(
            self,
            concept_id: int,
            label: str,
            *,
            confidence: float = 0.8,
            status: str = "active",
            kind: str = "pursuit",
        ) -> None:
            self.concept_id = concept_id
            self.label = label
            self.confidence = confidence
            self.status = status
            self.kind = kind
            self.subject = "aiko"

    def __init__(self, rows: list["Row"] | None = None) -> None:
        self.rows = list(rows or [])
        self.enabled = True
        self.asked: list[tuple[str | None, str | None]] = []

    def core(self, *, kind=None, subject=None, min_confidence=0.0, limit=None):
        self.asked.append((kind, subject))
        return [
            r for r in self.rows
            if r.status == "active"
            and (kind is None or r.kind == kind)
            and (subject is None or r.subject == subject)
            and float(r.confidence) >= float(min_confidence)
        ]


class PursuitWantTests(unittest.TestCase):
    """K85e -- the ledger's standing ``share`` want.

    Every other producer is event-shaped (a seed was drafted, a goal was
    opened). A pursuit is a standing fact, so the interesting behaviour
    is all in the restraint: one per tick, low starting pressure, and it
    retires the moment L3 stops calling the concept active.
    """

    def _worker(self, kv: _KvStore, **kwargs) -> WantsLedgerWorker:
        return WantsLedgerWorker(
            kv_get=kv.get,
            kv_set=kv.set,
            user_display_name_provider=lambda: "Jacob",
            **kwargs,
        )

    def test_an_active_pursuit_becomes_a_share_want(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            view_provider=lambda: _FakeConcepts([
                _FakeConcepts.Row(4, "keeping a herb garden"),
            ]),
        )
        self.assertEqual(worker.run()["added"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        want = state.wants[0]
        self.assertEqual(want.kind, "share")
        self.assertEqual(want.source, "pursuit")
        self.assertEqual(want.source_ref, "pursuit:4")
        self.assertIn("keeping a herb garden", want.text)

    def test_the_read_goes_through_the_view_under_its_diet(self) -> None:
        # The last direct ConceptStore reader in the codebase: it kept its
        # own status / subject / kind filter and its own confidence sort,
        # both of which the view already does.
        kv = _KvStore()
        view = _FakeConcepts([_FakeConcepts.Row(4, "keeping a herb garden")])
        self._worker(kv, view_provider=lambda: view).run()
        diet = diet_for("wants_ledger")
        self.assertEqual(
            set(view.asked), {(kind, diet.subject) for kind in diet.kinds}
        )

    def test_it_starts_below_the_time_sensitive_wants(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "whether he plays an instrument"),
            ]),
            view_provider=lambda: _FakeConcepts([
                _FakeConcepts.Row(4, "keeping a herb garden"),
            ]),
        )
        worker.run()
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        by_ref = {w.source_ref: w.pressure for w in state.wants}
        self.assertLess(by_ref["pursuit:4"], by_ref["cue:1"])

    def test_only_one_pursuit_lands_per_tick(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            view_provider=lambda: _FakeConcepts([
                _FakeConcepts.Row(1, "keeping a herb garden", confidence=0.7),
                _FakeConcepts.Row(2, "learning to bind books", confidence=0.9),
                _FakeConcepts.Row(3, "birdwatching from the window"),
            ]),
        )
        self.assertEqual(worker.run()["added"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        # The most settled one, not whichever row came back first.
        self.assertEqual(state.wants[0].source_ref, "pursuit:2")

    def test_candidates_and_weak_rows_are_not_offered(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            view_provider=lambda: _FakeConcepts([
                _FakeConcepts.Row(1, "seeded idea", status="candidate"),
                _FakeConcepts.Row(2, "half-formed", confidence=0.2),
                _FakeConcepts.Row(3, "a taste of his", kind="taste"),
            ]),
        )
        self.assertEqual(worker.run()["added"], 0)

    def test_a_retired_pursuit_takes_its_want_with_it(self) -> None:
        kv = _KvStore()
        concepts = _FakeConcepts([
            _FakeConcepts.Row(4, "keeping a herb garden"),
        ])
        worker = self._worker(kv, view_provider=lambda: concepts)
        worker.run()
        concepts.rows[0].status = "dormant"
        stats = worker.run()
        self.assertEqual(stats["pruned"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(state.wants, ())

    def test_an_unreadable_store_retires_nothing(self) -> None:
        kv = _KvStore()
        concepts = _FakeConcepts([
            _FakeConcepts.Row(4, "keeping a herb garden"),
        ])
        worker = self._worker(kv, view_provider=lambda: concepts)
        worker.run()

        def _boom():
            raise RuntimeError("db is gone")

        worker = self._worker(kv, view_provider=_boom)
        self.assertEqual(worker.run()["pruned"], 0)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(len(state.wants), 1)

    def test_a_cold_view_retires_nothing(self) -> None:
        # "The concept layer is off" is not "she has no pursuits left".
        kv = _KvStore()
        concepts = _FakeConcepts([
            _FakeConcepts.Row(4, "keeping a herb garden"),
        ])
        self._worker(kv, view_provider=lambda: concepts).run()
        concepts.enabled = False
        self.assertEqual(
            self._worker(kv, view_provider=lambda: concepts).run()["pruned"], 0
        )

    def test_the_switch_stops_the_producer(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            view_provider=lambda: _FakeConcepts([
                _FakeConcepts.Row(4, "keeping a herb garden"),
            ]),
            pursuit_wants_enabled_provider=lambda: False,
        )
        self.assertEqual(worker.run()["added"], 0)

    def test_the_switch_does_not_retire_wants_already_banked(self) -> None:
        # Off means "stop offering", not "throw away what she has".
        # Reading the switch as a retirement signal would make toggling
        # it destructive.
        kv = _KvStore()
        concepts = _FakeConcepts([
            _FakeConcepts.Row(4, "keeping a herb garden"),
        ])
        self._worker(kv, view_provider=lambda: concepts).run()
        worker = self._worker(
            kv,
            view_provider=lambda: concepts,
            pursuit_wants_enabled_provider=lambda: False,
        )
        self.assertEqual(worker.run()["pruned"], 0)


class WorkerTests(unittest.TestCase):
    def _worker(self, kv: _KvStore, **kwargs) -> WantsLedgerWorker:
        return WantsLedgerWorker(
            kv_get=kv.get,
            kv_set=kv.set,
            user_display_name_provider=lambda: "Jacob",
            **kwargs,
        )

    def test_ingests_seeds_and_goals(self) -> None:
        kv = _KvStore()
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "whether he plays an instrument"),
            ]),
            goal_store=_FakeGoals([
                _FakeGoals.Row(9, "Learn to recognise jazz chords"),
            ]),
        )
        stats = worker.run()
        self.assertEqual(stats["added"], 2)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        refs = {w.source_ref for w in state.wants}
        self.assertEqual(refs, {"cue:1", "goal:9"})

    def test_second_run_dedupes(self) -> None:
        kv = _KvStore()
        cues = _FakeCues([_FakeCues.Row(1, "whether he plays an instrument")])
        worker = self._worker(kv, cue_store_provider=lambda: cues)
        worker.run()
        stats = worker.run()
        self.assertEqual(stats["added"], 0)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(len(state.wants), 1)

    def test_an_empty_pool_offers_nothing(self) -> None:
        kv = _KvStore()
        worker = self._worker(kv, cue_store_provider=lambda: _FakeCues())
        stats = worker.run()
        self.assertEqual(stats["added"], 0)

    def test_ingests_forward_curiosity_ring(self) -> None:
        kv = _KvStore()
        from app.core.proactive.forward_curiosity_worker import (
            FORWARD_CURIOSITY_JOURNAL_KEY,
        )

        kv.set(FORWARD_CURIOSITY_JOURNAL_KEY, json.dumps([
            {
                "at": "2026-06-10T10:00:00",
                "question": "how the marathon training is going",
                "source": "memory",
                "source_id": "mem:4",
            },
        ]))
        worker = self._worker(kv)
        stats = worker.run()
        self.assertEqual(stats["added"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(state.wants[0].source_ref, "fc:mem:4")
        self.assertIn("Jacob", state.wants[0].text)
        self.assertEqual(state.wants[0].kind, "ask")

    def test_a_wondering_becomes_a_share_want(self) -> None:
        # K87: the only producer of a ``share`` want. Filing it as an
        # ``ask`` would hand K53 an interview line under a new label.
        kv = _KvStore()
        from app.core.proactive.forward_curiosity_worker import (
            FORWARD_CURIOSITY_JOURNAL_KEY,
        )

        kv.set(FORWARD_CURIOSITY_JOURNAL_KEY, json.dumps([
            {
                "at": "2026-06-10T10:00:00",
                "question": "Cold brew tastes better on the second day.",
                "source": "wondering",
                "source_id": "oq:11",
            },
        ]))
        worker = self._worker(kv)
        self.assertEqual(worker.run()["added"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(state.wants[0].kind, "share")
        self.assertNotIn("Jacob", state.wants[0].text)
        self.assertIn("Cold brew", state.wants[0].text)

    def test_disabled_skips(self) -> None:
        kv = _KvStore()
        worker = self._worker(kv, enabled_provider=lambda: False)
        stats = worker.run()
        self.assertTrue(stats.get("disabled"))

    def _seed_want(self, seed_id: int) -> wl.Want:
        iso = datetime.now(timezone.utc).isoformat()
        return wl.Want(
            id=f"sw{seed_id}",
            text=f"bring up what you've been curious about: topic {seed_id}",
            kind="ask",
            source="curiosity_seed",
            source_ref=f"cue:{seed_id}",
            created_at=iso,
            pressure=0.68,
            last_growth_at=iso,
        )

    def test_a_seed_missing_from_exact_source_lookup_retires_the_want(self) -> None:
        """An exact source read distinguishes deletion from a partial pending page."""
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv, cue_store_provider=lambda: _FakeCues(),
        )
        stats = worker.run()
        self.assertEqual(stats["pruned"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertNotIn("cue:1", {w.source_ref for w in state.wants})

    def test_keeps_want_when_seed_is_still_pending(self) -> None:
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "still curious topic"),
            ]),
        )
        stats = worker.run()
        self.assertEqual(stats["pruned"], 0)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertIn("cue:1", {w.source_ref for w in state.wants})

    def test_surfacing_a_seed_does_not_kill_its_want(self) -> None:
        """The bug that drained the whole pressure mechanic.

        K9's block surfaces two seeds a turn, which moves them out of
        ``pending`` — so a pruner reading the pending shelf retired
        every curiosity want within a couple of hours of birth, and no
        want ever lived the 19 hours that ``growth_per_day`` needs to
        clear K54's appetite bar, let alone the 53 for the imperative.
        Being shown a topic and not biting is the state that most
        deserves to keep wanting.
        """
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "still curious topic", state="surfaced"),
            ]),
        )
        stats = worker.run()
        self.assertEqual(stats["pruned"], 0)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertIn("cue:1", {w.source_ref for w in state.wants})

    def test_a_used_seed_still_kills_its_want(self) -> None:
        # The half of the old behaviour that was right: once the topic
        # has actually come up, the want must go with it.
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "answered topic", state="used"),
            ]),
        )
        self.assertEqual(worker.run()["pruned"], 1)

    def test_a_superseded_seed_kills_its_want_too(self) -> None:
        # The row was merged into another; the want points at nothing.
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "merged topic", state="superseded"),
            ]),
        )
        self.assertEqual(worker.run()["pruned"], 1)

    def test_an_expired_seed_leaves_its_want_behind(self) -> None:
        """H29, and the exact inverse of the state above.

        A seed expires by running out of surfacings — she was offered it
        twice and did not bite. Every one of the 110 expired seeds on the
        live install died that way, at a median 2.9 hours old, so
        retiring the want with them capped a want's life at an afternoon
        against bars needing 19 and 53 hours. ``used`` means the subject
        is done; ``expired`` means she has not got to it yet, which is
        what wanting is.
        """
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        worker = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "offered and refused", state="expired"),
            ]),
        )
        self.assertEqual(worker.run()["pruned"], 0)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertIn("cue:1", {w.source_ref for w in state.wants})

    def test_a_big_ledger_needs_no_page_defence(self) -> None:
        # The old read asked for a page of live seeds and had to treat a
        # full page as unreadable. Asking about the ids it holds removes
        # the failure mode rather than defending against it.
        kv = _KvStore()
        wants = [self._seed_want(i) for i in range(64)]
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(*wants)))
        rows = [_FakeCues.Row(i, f"topic {i}") for i in range(64)]
        rows[7].state = "used"
        worker = self._worker(kv, cue_store_provider=lambda: _FakeCues(rows))
        self.assertEqual(worker.run()["pruned"], 1)
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertNotIn("cue:7", {w.source_ref for w in state.wants})
        self.assertIn("cue:8", {w.source_ref for w in state.wants})

    def test_a_surviving_want_reaches_the_bars_that_gate_it(self) -> None:
        """The point of the fix, stated as the numbers it unblocks.

        K54's appetite slip needs 0.35 and the K52 imperative needs
        0.7; both were unreachable while wants died at two hours old.
        """
        kv = _KvStore()
        born = datetime.now(timezone.utc) - timedelta(days=3)
        want = wl.Want(
            id="sw1",
            text="bring up what you've been curious about: the kiln",
            kind="ask",
            source="curiosity_seed",
            source_ref="cue:1",
            created_at=born.isoformat(),
            pressure=0.15,
            last_growth_at=born.isoformat(),
        )
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(want)))
        worker = self._worker(
            kv,
            growth_per_day=0.25,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "the kiln", state="surfaced"),
            ]),
        )
        worker.run()
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(len(state.wants), 1)
        self.assertGreaterEqual(state.wants[0].pressure, 0.7)

    def test_the_h29_seed_lifecycle_end_to_end(self) -> None:
        """The measured shape of the live failure, played forward.

        A seed is minted, shown its two allowed times, and expires at
        ``max_surfacings`` three hours later — the median career of all
        110 expired seeds on the install. The want it fed has to still
        be there afterwards, and has to keep ageing, or the imperative
        band is unreachable by construction no matter what its threshold
        is set to.
        """
        kv = _KvStore()
        born = datetime.now(timezone.utc) - timedelta(hours=3)
        want = wl.Want(
            id="sw1",
            text="bring up what you've been curious about: the kiln",
            kind="ask",
            source="curiosity_seed",
            source_ref="cue:1",
            created_at=born.isoformat(),
            pressure=0.15,
            last_growth_at=born.isoformat(),
        )
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(want)))
        pool = _FakeCues([_FakeCues.Row(1, "the kiln", state="surfaced")])
        worker = self._worker(
            kv, growth_per_day=0.25, cue_store_provider=lambda: pool,
        )
        worker.run()

        # Two showings later the pool retires the offer, not the wanting.
        pool._rows[0].state = "expired"
        self.assertEqual(worker.run()["pruned"], 0)

        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(len(state.wants), 1)
        # Still climbing on its own clock rather than the seed's.
        self.assertGreater(state.wants[0].pressure, 0.15)

    def test_the_h29_lifecycle_against_the_real_pool(self) -> None:
        """The same walk, but through SQLite rather than ``_FakeCues``.

        Every other worker test buys its speed with a fake pool, which
        means none of them can see a query that is wrong about the real
        schema — and the prune path is the one place where being wrong
        costs the ledger its contents. One pass over the actual store
        keeps the fake honest about the contract it stands in for.
        """
        from app.core.infra.chat_database import ChatDatabase
        from app.core.proactive.cue_store import CueStore

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        store = CueStore(
            ChatDatabase(Path(tmp.name) / "chat.db"), user_id="default",
        )
        refused = store.add("curiosity_seed", "the kiln", "line")
        settled = store.add("curiosity_seed", "the espresso machine", "line")

        kv = _KvStore()
        born = datetime.now(timezone.utc) - timedelta(hours=3)
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(
            *(
                wl.Want(
                    id=f"sw{cue_id}",
                    text=f"bring up what you've been curious about: {cue_id}",
                    kind="ask",
                    source="curiosity_seed",
                    source_ref=f"cue:{cue_id}",
                    created_at=born.isoformat(),
                    pressure=0.15,
                    last_growth_at=born.isoformat(),
                )
                for cue_id in (refused, settled)
            ),
        )))
        worker = self._worker(kv, cue_store_provider=lambda: store)

        store.mark_surfaced(refused)
        self.assertEqual(worker.run()["pruned"], 0)

        store.expire(refused)
        store.mark_used(settled)
        self.assertEqual(worker.run()["pruned"], 1)

        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertEqual(
            [w.source_ref for w in state.wants], [f"cue:{refused}"],
        )

    def test_an_unreadable_pool_prunes_nothing(self) -> None:
        """A failed read must not look like an empty shelf.

        The two are one query apart and mean opposite things: retiring
        every seed want because SQLite hiccuped would silently erase the
        ledger's whole curiosity half.
        """
        kv = _KvStore()
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))))
        cues = _FakeCues([_FakeCues.Row(1, "topic")])
        cues.raises = True
        worker = self._worker(kv, cue_store_provider=lambda: cues)
        stats = worker.run()
        self.assertEqual(stats["pruned"], 0)

    def test_growth_applies_each_tick(self) -> None:
        kv = _KvStore()
        # Anchor to real "now" (not the fixed _NOW): the worker's run()
        # ticks on the wall clock, so a want seeded relative to _NOW would
        # eventually age past max_age_days and be pruned, emptying the
        # ledger. Two days old keeps it well inside the 14-day window.
        old = datetime.now(timezone.utc) - timedelta(days=2)
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(
            _state_with(_want(pressure=0.15, created_at=old)),
        ))
        worker = self._worker(kv, growth_per_day=0.25)
        worker.run()
        state = wl.deserialize(kv.get(wl.KV_WANTS_LEDGER))
        self.assertGreater(state.wants[0].pressure, 0.5)


class WorkerDemandTests(unittest.TestCase):
    """The probe dry-runs the ingest and throws the result away."""

    def _worker(self, kv: _KvStore, **kwargs) -> WantsLedgerWorker:
        return WantsLedgerWorker(
            kv_get=kv.get,
            kv_set=kv.set,
            user_display_name_provider=lambda: "Jacob",
            **kwargs,
        )

    def _probe(self, worker: WantsLedgerWorker):
        return worker.demand(
            now=datetime.now(timezone.utc), last_run_at=None,
        )

    def _seed_want(self, seed_id: int) -> wl.Want:
        iso = datetime.now(timezone.utc).isoformat()
        return wl.Want(
            id=f"sw{seed_id}",
            text=f"bring up what you've been curious about: topic {seed_id}",
            kind="ask",
            source="curiosity_seed",
            source_ref=f"cue:{seed_id}",
            created_at=iso,
            pressure=0.68,
            last_growth_at=iso,
        )

    def test_is_ready_is_the_switch_alone(self) -> None:
        kv = _KvStore()
        w = self._worker(kv)
        now = datetime.now(timezone.utc)
        self.assertTrue(w.is_ready(now=now, last_run_at=None))
        self.assertTrue(
            w.is_ready(now=now, last_run_at=now - timedelta(seconds=10))
        )
        off = self._worker(kv, enabled_provider=lambda: False)
        self.assertFalse(off.is_ready(now=now, last_run_at=None))

    def test_new_candidates_produce_pressure(self) -> None:
        kv = _KvStore()
        w = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "whether he plays an instrument"),
            ]),
            goal_store=_FakeGoals([
                _FakeGoals.Row(9, "Learn to recognise jazz chords"),
            ]),
        )
        signal = self._probe(w)
        self.assertGreaterEqual(signal.pressure, 0.5)
        self.assertEqual(signal.reason, "2 new, 0 dead")
        self.assertFalse(signal.needs_llm)

    def test_an_already_stocked_ledger_asks_for_nothing(self) -> None:
        kv = _KvStore()
        cues = _FakeCues([_FakeCues.Row(1, "whether he plays an instrument")])
        w = self._worker(kv, cue_store_provider=lambda: cues)
        w.run()
        signal = self._probe(w)
        self.assertEqual(signal.pressure, 0.0)
        self.assertEqual(signal.reason, "ledger current")

    def test_a_settled_seed_want_counts_as_work(self) -> None:
        # "Dead" is now a positive fact about the seed rather than its
        # absence from a page, so the probe needs a settled row to see
        # anything to do.
        kv = _KvStore()
        kv.set(
            wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))),
        )
        w = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "answered topic", state="used"),
            ]),
        )
        signal = self._probe(w)
        self.assertGreaterEqual(signal.pressure, 0.5)
        self.assertEqual(signal.reason, "0 new, 1 dead")

    def test_an_expired_seed_is_not_work(self) -> None:
        # H29: the offer ran out, the wanting did not.
        kv = _KvStore()
        kv.set(
            wl.KV_WANTS_LEDGER, wl.serialize(_state_with(self._seed_want(1))),
        )
        w = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "offered and refused", state="expired"),
            ]),
        )
        self.assertEqual(self._probe(w).pressure, 0.0)

    def test_growth_alone_is_not_worth_a_slot(self) -> None:
        # Growth is elapsed-time and the provider applies it lazily
        # through the same pure function, so re-persisting grown
        # pressures changes nothing observable.
        kv = _KvStore()
        old = datetime.now(timezone.utc) - timedelta(days=2)
        kv.set(wl.KV_WANTS_LEDGER, wl.serialize(
            _state_with(_want(pressure=0.15, created_at=old)),
        ))
        w = self._worker(kv, growth_per_day=0.25)
        self.assertEqual(self._probe(w).pressure, 0.0)

    def test_disabled_reports_no_pressure(self) -> None:
        kv = _KvStore()
        w = self._worker(
            kv,
            enabled_provider=lambda: False,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "whether he plays an instrument"),
            ]),
        )
        signal = self._probe(w)
        self.assertEqual(signal.pressure, 0.0)
        self.assertEqual(signal.reason, "disabled")

    def test_probing_never_persists_the_ledger(self) -> None:
        kv = _KvStore()
        w = self._worker(
            kv,
            cue_store_provider=lambda: _FakeCues([
                _FakeCues.Row(1, "whether he plays an instrument"),
            ]),
        )
        self._probe(w)
        self._probe(w)
        self.assertEqual(kv.data, {})


# ── assembler slot ──────────────────────────────────────────────────


class WantsProviderSlotTests(unittest.TestCase):
    """K52 wants block lands in the system prompt, leads the
    "things on Aiko's mind" cluster (before curiosity seeds), and is
    dropped under ``aggressive=True`` alongside the seeds."""

    _CUE = (
        "Something you've been wanting to raise THIS conversation. "
        "Ask Jacob about the garden."
    )

    def _assemble(self, *, aggressive: bool = False, **providers):
        from app.core.infra.chat_database import ChatDatabase
        from app.core.session.prompt_assembler import PromptAssembler

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = ChatDatabase(Path(tmp.name) / "chat.db")
        self.addCleanup(lambda: db._get_conn().close())
        persona = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8",
        )
        persona.write("P")
        persona.close()
        assembler = PromptAssembler(
            db, persona_path=Path(persona.name), recent_window=20,
        )
        db.add_message(
            session_id="w1", role="user", content="hi", token_count=2,
        )
        assembler.set_inner_life_providers(**providers)
        messages, _ = assembler.assemble_with_budget(
            "w1", "hello",
            context_window=4096, response_budget=256,
            aggressive=aggressive,
        )
        return messages[0]["content"]

    def test_block_lands_in_system_prompt(self) -> None:
        content = self._assemble(wants=lambda: self._CUE)
        self.assertIn(self._CUE, content)

    def test_block_precedes_curiosity_seeds(self) -> None:
        seeds = "Quiet curiosity (only if a soft pivot lands naturally):"
        content = self._assemble(
            wants=lambda: self._CUE,
            curiosity_seeds=lambda: seeds,
        )
        self.assertLess(content.index(self._CUE), content.index(seeds))

    def test_dropped_under_aggressive(self) -> None:
        content = self._assemble(wants=lambda: self._CUE, aggressive=True)
        self.assertNotIn(self._CUE, content)


if __name__ == "__main__":
    unittest.main()
