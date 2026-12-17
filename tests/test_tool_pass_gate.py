"""Tests for the P14 heuristic tool-pass gate
(:mod:`app.core.session.tool_pass_gate`).

Contracts pinned here:

1. **Conservative bias** — every continuity signal (force flag,
   finished-task block, active tasks, previous turn dispatched a tool)
   runs the pass regardless of the user text, and any registered tool
   without a pattern family degrades to always-run.
2. **Per-family signals** — each live tool family's patterns fire on a
   representative tool-shaped message, and only families with
   registered tools are consulted (disabling ``tools.world`` in config
   deactivates the room patterns).
3. **Skip path** — pure banter with no continuity signal skips, with
   ``reason="no_signal"``.
"""
from __future__ import annotations


import unittest

import pytest

from app.core.session.tool_pass_gate import (
    BRAIN_CORE_FAMILIES,
    GateContext,
    GateDecision,
    _compile,
    families_for_tools,
    select_active_tool_names,
    should_run_tool_pass,
)


def test_optional_home_inspection_for_change_questions():
    from app.core.conversation.room_outcome import exploration_hint

    for line in ("Didn't you notice something new too?", "Your appartment got rebuilt.",
                 "What about the kitchen?"):
        assert should_run_tool_pass(line, ["look_around"], context=GateContext()).run
        assert "respond_directly" in exploration_hint(line, ["look_around"])
        assert not exploration_hint(line, ["recall"])
    assert not exploration_hint("Notice anything new about my poem?", ["look_around"])


def test_saved_sketches_can_reach_room_inspection():
    for text in ("Please check page 1 of your sketchbook.", "What changed in your saved drawing?"):
        assert should_run_tool_pass(text, ["inspect_item"], context=GateContext()).run
        assert not should_run_tool_pass(text, ["get_time"], context=GateContext()).run
    assert not should_run_tool_pass("I bought a sketchbook.", ["inspect_item"],
                                    context=GateContext()).run


def test_room_continuity_preserves_new_requests_and_indirect_followups():
    names = ["consume_item", "get_time"]
    context = GateContext(last_turn_dispatched_tool=True, room_only=True)
    decision = should_run_tool_pass("That's enough for now.", names, context=context)
    assert decision.run and decision.reason == "room_followup"
    assert should_run_tool_pass("Eat another one.", names, context=context).reason == "signal_world"
    assert should_run_tool_pass("What time is it?", names, context=context).reason == "signal_time"
    assert should_run_tool_pass("That's enough.", names, context=GateContext(
        last_turn_dispatched_tool=True, room_only=True, tasks_active=True
    )).reason == "tasks_active"


def test_material_premise_can_only_expose_enabled_readonly_recall():
    names = ["recall", "move_to", "start_workflow"]
    shadow = should_run_tool_pass("Those lenses", names, context=GateContext())
    actual = should_run_tool_pass("Those lenses", names, context=GateContext(recall_need=True))
    assert not shadow.run
    assert actual.reason == "premise_recall"
    assert select_active_tool_names(actual, names, router_enabled=False) == {"recall"}
    disabled = should_run_tool_pass(
        "Those lenses", ["move_to"], context=GateContext(recall_need=True),
    )
    assert not disabled.run


# Only brain-lane tools that actually register in the ToolRegistry. The
# filesystem task tools run in the background workflow / MCP lane and are
# intentionally NOT gate-mapped; ``web_search`` is on this lane again
# since D3.
_ALL_TOOLS = [
    "get_time", "recall", "recall_topic",
    "look_around", "move_to", "go_to_scene", "change_posture", "inspect_item",
    "consume_item", "water_plant", "plant_seed", "harvest_plant",
    "take_item", "put_item",
    "add_goal", "update_goal_progress", "archive_goal", "list_goals",
    "start_workflow", "check_my_work", "cancel_work",
    "get_weather", "get_forecast", "web_search", "get_activity",
]

_NO_CONTEXT = GateContext()


def test_source_request_exposes_web_search_and_calls_for_grounding_without_tools():
    from app.core.conversation.clarification_reply import ordinary_reply_guidance
    from app.core.conversation.lookup_request import (
        LOOKUP_GUIDANCE, asks_for_lookup, asks_for_report_only,
    )

    text = "Were you able to find anything about which press printed the atlas?"
    decision = should_run_tool_pass(text, _ALL_TOOLS, context=_NO_CONTEXT)
    assert "web_search" in select_active_tool_names(decision, _ALL_TOOLS, router_enabled=True)
    assert ordinary_reply_guidance(text) == LOOKUP_GUIDANCE
    assert asks_for_lookup("Could you look up the printer?")
    assert not asks_for_lookup('Her line was "Did you find anything about the press?"')
    assert not asks_for_lookup("I look up to the illustrator.")
    assert not asks_for_lookup("Please don't look it up.")
    assert not asks_for_report_only("Look it up and then write me a poem about it.")


@pytest.mark.parametrize("text,tool", [
    ("Compare the prices of the two workshops I mentioned.", "start_workflow"),
    ("Where did you find that price?", "check_my_work"),
])
def test_workflow_questions_expose_the_requested_tool(text, tool):
    decision = should_run_tool_pass(text, _ALL_TOOLS, context=_NO_CONTEXT)
    assert tool in select_active_tool_names(decision, _ALL_TOOLS, router_enabled=True)


@pytest.mark.parametrize("text", ["What's in our box?", "Put this moment in the box.",
                                  "How many notes are in our shared box?"])
def test_keepsake_box_requests_expose_both_tools(text):
    names = ["read_keepsake_notes", "leave_keepsake_note"]
    decision = should_run_tool_pass(text, names, context=_NO_CONTEXT)
    assert decision.reason == "signal_world"
    assert select_active_tool_names(decision, names, router_enabled=True) == set(names)


@pytest.mark.parametrize("text", [
    "Thanks!", "That works, thanks.", "Thanks, that's all.", "Goodbye!",
    "See you later.", "Thanks, that's all. A short goodbye, please.",
    "Thanks, that's all. Give me a warm, very short goodbye.",
])
def test_closing_a_finished_lookup_does_not_repeat_it(text):
    decision = should_run_tool_pass(
        text, ["get_time"], context=GateContext(last_turn_dispatched_tool=True),
    )
    assert not decision.run
    assert decision.reason == "closed_followup"


@pytest.mark.parametrize("text", [
    "Thanks, what time is it in Tokyo?", "Thanks, also Tokyo please.",
    "And the other one?", "Thanks, that's all. Check the weather too.",
    "Before you say goodbye, check the time.", "See you tomorrow at what time?",
])
def test_substantive_followups_keep_tool_continuity(text):
    assert should_run_tool_pass(
        text, ["get_time"], context=GateContext(last_turn_dispatched_tool=True),
    ).run


@pytest.mark.parametrize("flag", ["force", "tasks_active", "finished_task_block", "recall_need"])
def test_closing_never_overrides_pending_work_or_explicit_bypass(flag):
    assert should_run_tool_pass(
        "Thanks, that's all.", ["get_time", "recall"],
        context=GateContext(last_turn_dispatched_tool=True, **{flag: True}),
    ).run


def test_closing_keeps_unknown_plugin_tool_conservative():
    assert should_run_tool_pass(
        "Thanks!", ["new_plugin_tool"], context=GateContext(last_turn_dispatched_tool=True),
    ).run


def _decide(text: str, tools: list[str] | None = None,
            context: GateContext = _NO_CONTEXT) -> GateDecision:
    return should_run_tool_pass(
        text, tools if tools is not None else _ALL_TOOLS, context=context,
    )


class ContinuityRuleTests(unittest.TestCase):
    """Continuity signals beat the text heuristic in priority order."""

    def test_force_flag_runs_on_pure_banter(self) -> None:
        decision = _decide(
            "hey, how are you?", context=GateContext(force=True),
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "force")

    def test_finished_task_block_runs(self) -> None:
        decision = _decide(
            "nice!", context=GateContext(finished_task_block=True),
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "finished_task")

    def test_tasks_active_runs(self) -> None:
        decision = _decide(
            "the second one", context=GateContext(tasks_active=True),
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "tasks_active")

    def test_last_turn_tool_runs(self) -> None:
        # Follow-up with no tool-shaped token of its own.
        decision = _decide(
            "and the other one?",
            context=GateContext(last_turn_dispatched_tool=True),
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "last_turn_tool")

    def test_force_beats_finished_task_in_reason(self) -> None:
        decision = _decide(
            "hi",
            context=GateContext(force=True, finished_task_block=True),
        )
        self.assertEqual(decision.reason, "force")


class UnknownToolTests(unittest.TestCase):
    def test_unknown_registered_tool_always_runs(self) -> None:
        # A future tool with no pattern family must degrade to the
        # status quo (always run) instead of silently never being
        # callable.
        decision = _decide(
            "hey, how are you?", tools=["get_time", "brand_new_tool"],
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "unknown_tool")
        self.assertIn("brand_new_tool", decision.matched)

    def test_families_for_tools_splits_known_and_unknown(self) -> None:
        families, unknown = families_for_tools(
            ["get_time", "recall", "mystery"],
        )
        self.assertEqual(families, {"time", "recall"})
        self.assertEqual(unknown, {"mystery"})

    def test_background_lane_tools_are_unknown(self) -> None:
        # The filesystem task tools are background-only, so the gate does
        # not map them (they never register on the brain lane).
        _, unknown = families_for_tools(
            ["list_file_roots", "start_file_read"],
        )
        self.assertEqual(unknown, {"list_file_roots", "start_file_read"})

    def test_web_search_maps_to_the_web_family(self) -> None:
        # D3 put ``web_search`` back on the brain lane, so it must be
        # mapped -- an unmapped tool forces the pass on every turn.
        families, unknown = families_for_tools(["web_search"])
        self.assertEqual(families, {"web"})
        self.assertEqual(unknown, set())

    def test_get_activity_maps_to_the_activity_family(self) -> None:
        families, unknown = families_for_tools(["get_activity"])
        self.assertEqual(families, {"activity"})
        self.assertEqual(unknown, set())


class SignalFamilyTests(unittest.TestCase):
    """One representative phrase per family fires its patterns."""

    def test_pencil_handoffs_use_world_tools(self) -> None:
        for text in ("You can borrow my pencil.", "Whose drawing supplies are these?",
                     "I brought your pencil set back."):
            self._assert_runs(text, "world")
        self.assertFalse(_decide("Pencil me in for Friday.", tools=["drawing_loans"]).run)

    def _assert_runs(self, text: str, family: str) -> None:
        decision = _decide(text)
        self.assertTrue(decision.run, f"{text!r} should run the pass")
        self.assertIn(family, decision.matched)

    def test_time_signal(self) -> None:
        self._assert_runs("what time is it over there?", "time")

    def test_time_date_signal(self) -> None:
        self._assert_runs("do you know what day it is?", "time")

    def test_weather_signal(self) -> None:
        # H11: weather/forecast route to the dedicated weather family,
        # not web (so the fast weather tool wins over a slow DDG round-trip).
        self._assert_runs("how's the weather tomorrow?", "weather")

    def test_forecast_signal(self) -> None:
        self._assert_runs("what's the forecast for the weekend?", "weather")

    def test_activity_looking_at_signal(self) -> None:
        self._assert_runs("what am I looking at?", "activity")

    def test_activity_screen_signal(self) -> None:
        self._assert_runs("what's on my screen right now?", "activity")

    def test_activity_does_not_fire_on_bare_doing(self) -> None:
        decision = _decide("what are you doing?", tools=["get_activity"])
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "no_signal")

    def test_bare_window_is_world_not_activity(self) -> None:
        decision = _decide("go sit by the window")
        self.assertTrue(decision.run)
        self.assertIn("world", decision.matched)
        self.assertNotIn("activity", decision.matched)

    def test_weather_phrase_skips_when_weather_tools_disabled(self) -> None:
        # With the weather tools removed, "weather" patterns aren't
        # consulted and the phrase matches no other live family.
        decision = _decide(
            "is it going to rain later?", tools=["get_time", "recall"],
        )
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "no_signal")

    def test_recall_signal(self) -> None:
        self._assert_runs("do you remember what I told you about mika?", "recall")

    def test_recall_did_i_tell_signal(self) -> None:
        self._assert_runs("did I tell you about the interview?", "recall")

    def test_questions_about_a_prior_request_expose_recall(self) -> None:
        self._assert_runs("How did I ask you to introduce the speaker?", "recall")
        self._assert_runs("What did I originally want you to bring?", "recall")
        self._assert_runs("What did I originally want for practice?", "recall")
        self._assert_runs("What was my original request for the meeting?", "recall")

    def test_world_signal(self) -> None:
        self._assert_runs("go sit by the window", "world")

    def test_world_carry_signal(self) -> None:
        self._assert_runs("can you pick that up and put it back?", "world")

    def test_world_consume_signal(self) -> None:
        self._assert_runs("have a cookie!", "world")

    def test_goals_signal(self) -> None:
        self._assert_runs("how's the progress on your goals?", "goals")

    def test_tasks_signal(self) -> None:
        self._assert_runs("cancel that workflow", "tasks")

    def test_web_new_season_signal(self) -> None:
        # D3's motivating case: the user doesn't ask her to search, they
        # just bring up a show that aired after her training cutoff.
        self._assert_runs("have you seen the new Dandadan season?", "web")

    def test_web_release_date_signal(self) -> None:
        self._assert_runs("do you know the release date?", "web")

    def test_web_explicit_lookup_signal(self) -> None:
        self._assert_runs("can you look that up for me?", "web")

    def test_web_search_request_variants_keep_search_exposed(self) -> None:
        for text in (
            "Search about it to know the whole name and what it is about",
            "Search it for me",
            "You should be able to do it. web_search tool",
            "Remember that show? Search about it while I get tea",
        ):
            with self.subTest(text=text):
                decision = _decide(text)
                self.assertTrue(decision.run)
                self.assertIn("web", decision.matched)
                active = select_active_tool_names(
                    decision, _ALL_TOOLS, router_enabled=True,
                )
                self.assertIn("web_search", active)

    def test_search_request_does_not_enable_a_disabled_web_tool(self) -> None:
        for text in ("Search about it", "Use the web_search tool"):
            with self.subTest(text=text):
                decision = _decide(text, tools=["get_time", "recall"])
                self.assertFalse(decision.run)

    def test_web_announcement_signal(self) -> None:
        self._assert_runs("did they announce a second season yet?", "web")

    def test_web_phrase_skips_when_brain_search_disabled(self) -> None:
        # With ``search.brain_tool_enabled`` off the tool never registers,
        # so the web patterns aren't consulted and a search-shaped turn
        # costs nothing.
        decision = _decide(
            "is there a season 3 of Frieren?", tools=["get_time", "recall"],
        )
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "no_signal")

    def test_multiple_families_join_in_reason(self) -> None:
        decision = _decide("what time is it, and how's the weather?")
        self.assertTrue(decision.run)
        # "what time"/"time is it" -> time, "weather" -> weather.
        self.assertIn("time", decision.matched)
        self.assertIn("weather", decision.matched)
        self.assertTrue(decision.reason.startswith("signal_"))

    def test_generic_request_runs(self) -> None:
        decision = _decide("can you check whether that thing worked?")
        self.assertTrue(decision.run)
        # "check (the|if|whether|what)" lands either via the tasks
        # family or the generic fallback — both are acceptable run
        # verdicts; what matters is it runs.

    def test_show_me_generic_runs(self) -> None:
        decision = _decide("show me what you've got", tools=["get_time"])
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "generic_request")


class FamilyGatingTests(unittest.TestCase):
    """Only families with registered tools are consulted."""

    def test_world_phrase_skips_when_world_tools_disabled(self) -> None:
        decision = _decide(
            "go sit by the window", tools=["get_time", "recall"],
        )
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "no_signal")

    def test_time_phrase_still_fires_with_only_get_time(self) -> None:
        decision = _decide("what time is it?", tools=["get_time"])
        self.assertTrue(decision.run)
        self.assertEqual(decision.matched, ("time",))


class SkipPathTests(unittest.TestCase):
    def test_pure_banter_skips(self) -> None:
        for text in (
            "hey, how are you?",
            "lol that's so true",
            "I had a rough morning honestly",
            "you're sweet",
            "good night aiko",
        ):
            decision = _decide(text)
            self.assertFalse(decision.run, f"{text!r} should skip")
            self.assertEqual(decision.reason, "no_signal")

    def test_empty_text_skips(self) -> None:
        decision = _decide("   ")
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "empty_text")

    def test_as_event_shapes(self) -> None:
        run = _decide("what time is it?")
        skip = _decide("hey!")
        self.assertEqual(run.as_event(), "run:signal_time")
        self.assertEqual(skip.as_event(), "skip:no_signal")


class SelectActiveToolNamesTests(unittest.TestCase):
    """Brain-lane progressive disclosure (the SkillRouter)."""

    def _decide(self, text: str, tools: list[str] | None = None) -> GateDecision:
        return should_run_tool_pass(
            text, tools if tools is not None else _ALL_TOOLS, context=_NO_CONTEXT,
        )

    def test_router_disabled_returns_none(self) -> None:
        decision = self._decide("what time is it?")
        self.assertIsNone(
            select_active_tool_names(
                decision, _ALL_TOOLS, router_enabled=False,
            )
        )

    def test_widen_reasons_return_none(self) -> None:
        # Every continuity / fallback reason widens to the full toolset.
        for ctx, _reason in (
            (GateContext(force=True), "force"),
            (GateContext(finished_task_block=True), "finished_task"),
            (GateContext(tasks_active=True), "tasks_active"),
            (GateContext(last_turn_dispatched_tool=True), "last_turn_tool"),
        ):
            decision = should_run_tool_pass("hi", _ALL_TOOLS, context=ctx)
            self.assertIsNone(
                select_active_tool_names(
                    decision, _ALL_TOOLS, router_enabled=True,
                ),
                f"reason={decision.reason} should widen",
            )

    def test_unknown_tool_widens(self) -> None:
        decision = should_run_tool_pass(
            "hey", ["get_time", "brand_new_tool"], context=_NO_CONTEXT,
        )
        self.assertEqual(decision.reason, "unknown_tool")
        self.assertIsNone(
            select_active_tool_names(
                decision, ["get_time", "brand_new_tool"], router_enabled=True,
            )
        )

    def test_generic_request_widens(self) -> None:
        decision = should_run_tool_pass(
            "show me what you've got", ["get_time"], context=_NO_CONTEXT,
        )
        self.assertEqual(decision.reason, "generic_request")
        self.assertIsNone(
            select_active_tool_names(
                decision, ["get_time"], router_enabled=True,
            )
        )

    def test_time_signal_narrows_to_core_only(self) -> None:
        decision = self._decide("what time is it?")
        allow = select_active_tool_names(
            decision, _ALL_TOOLS, router_enabled=True,
        )
        assert allow is not None
        # Core = time/recall/world. No goals/tasks/weather tools.
        self.assertIn("get_time", allow)
        self.assertIn("recall", allow)
        self.assertIn("consume_item", allow)  # world is core
        self.assertNotIn("get_weather", allow)
        self.assertNotIn("get_activity", allow)
        self.assertNotIn("add_goal", allow)
        self.assertNotIn("start_workflow", allow)

    def test_weather_signal_includes_weather_plus_core(self) -> None:
        decision = self._decide("what's the forecast for tomorrow?")
        allow = select_active_tool_names(
            decision, _ALL_TOOLS, router_enabled=True,
        )
        assert allow is not None
        self.assertIn("get_weather", allow)  # weather family matched
        # World is always-on core even though this is a weather turn.
        self.assertIn("consume_item", allow)
        self.assertIn("recall", allow)
        # Goals are not relevant -> excluded.
        self.assertNotIn("add_goal", allow)
        self.assertNotIn("get_activity", allow)

    def test_activity_signal_includes_activity_plus_core(self) -> None:
        decision = self._decide("what am I looking at?")
        allow = select_active_tool_names(
            decision, _ALL_TOOLS, router_enabled=True,
        )
        assert allow is not None
        self.assertIn("get_activity", allow)
        self.assertIn("consume_item", allow)
        self.assertNotIn("get_weather", allow)
        self.assertNotIn("add_goal", allow)

    def test_world_always_present_via_core(self) -> None:
        # A goals-only turn still exposes world so Aiko can act in her room.
        decision = self._decide("how's the progress on your goals?")
        allow = select_active_tool_names(
            decision, _ALL_TOOLS, router_enabled=True,
        )
        assert allow is not None
        self.assertIn("look_around", allow)
        self.assertIn("add_goal", allow)  # matched family

    def test_custom_core_families_respected(self) -> None:
        decision = self._decide("what time is it?")
        allow = select_active_tool_names(
            decision, _ALL_TOOLS, core_families={"time"}, router_enabled=True,
        )
        assert allow is not None
        self.assertIn("get_time", allow)
        # world dropped from core -> not present on a time-only turn.
        self.assertNotIn("consume_item", allow)

    def test_default_core_is_time_recall_world(self) -> None:
        self.assertEqual(BRAIN_CORE_FAMILIES, frozenset({"time", "recall", "world"}))


class PluginExtraFamiliesTests(unittest.TestCase):
    """Plugin-contributed fast tools gate via extra_families / extra_patterns.

    A plugin fast tool (e.g. the bundled ``calculator``) supplies a family
    name + regexes at runtime; ``TurnRunner`` threads them through as
    ``extra_families`` / ``extra_patterns`` so the tool gates / narrows like
    a builtin — without the gate module hardcoding the tool.
    """

    def setUp(self) -> None:
        # Mirror what the calculator plugin registers.
        self._families = {"calculate": "math"}
        self._patterns = {
            "math": _compile([
                r"calculate", r"percent", r"how much is",
                r"\d+\s*[-+*/x^]\s*\d+",
            ])
        }

    def _decide(self, text: str) -> GateDecision:
        return should_run_tool_pass(
            text,
            ["get_time", "calculate"],
            context=_NO_CONTEXT,
            extra_families=self._families,
            extra_patterns=self._patterns,
        )

    def test_plugin_tool_with_family_is_not_unknown(self) -> None:
        # With a family + patterns supplied, pure banter skips (no_signal),
        # not the always-run ``unknown_tool`` degrade.
        decision = self._decide("hey, how are you?")
        self.assertFalse(decision.run)
        self.assertEqual(decision.reason, "no_signal")

    def test_plugin_family_keyword_signal(self) -> None:
        decision = self._decide("can you calculate the compound interest?")
        self.assertTrue(decision.run)
        self.assertIn("math", decision.matched)

    def test_plugin_family_numeric_operator_signal(self) -> None:
        decision = self._decide("what's 2340 * 0.185")
        self.assertTrue(decision.run)
        self.assertIn("math", decision.matched)

    def test_plugin_tool_without_family_degrades_to_unknown(self) -> None:
        # No extra_families for the plugin tool -> the gate can't map it and
        # falls back to always-run (safe), naming the unmapped tool.
        decision = should_run_tool_pass(
            "hey, how are you?",
            ["get_time", "calculate"],
            context=_NO_CONTEXT,
        )
        self.assertTrue(decision.run)
        self.assertEqual(decision.reason, "unknown_tool")
        self.assertIn("calculate", decision.matched)

    def test_router_narrows_to_plugin_family(self) -> None:
        decision = self._decide("what's 2340 * 0.185")
        allow = select_active_tool_names(
            decision,
            ["get_time", "calculate"],
            core_families={"time"},
            router_enabled=True,
            extra_families=self._families,
        )
        assert allow is not None
        self.assertIn("calculate", allow)  # matched math family
        self.assertIn("get_time", allow)  # core


if __name__ == "__main__":
    unittest.main()
