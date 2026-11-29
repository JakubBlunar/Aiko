"""Agent tool-registry mixin.

Extracted from :mod:`app.core.session.session_controller`. Owns the
per-turn agent tool registry rebuild + accessors. State ownership stays
on ``SessionController.__init__``.

NB: tests that patched ``app.core.session.session_controller.<symbol>``
for any moved method must patch
``app.core.session.tools_registry_mixin.<symbol>`` instead."""
from __future__ import annotations

import logging


log = logging.getLogger("app.session")


class ToolsRegistryMixin:
    """rebuild_tool_registry + tool_registry / available_tool_names."""

    @property
    def tool_registry(self):
        return getattr(self, "_tool_registry", None)

    def available_tool_names(self) -> list[str]:
        registry = getattr(self, "_tool_registry", None)
        if registry is None:
            return []
        try:
            return registry.names()
        except Exception:
            return []

    def _sync_workflow_fast_tools(self):
        from app.core.tasks.workflow.fast_tools import shared_fast_skills

        skills = getattr(self, "_workflow_skill_registry", None)
        if skills is not None:
            tools = getattr(self._settings, "tools", None)
            skills.set_web_search_enabled(
                bool(getattr(tools, "enabled", True) and getattr(tools, "web_search", True))
            )
            skills.replace_fast(shared_fast_skills(self._tool_registry))

    def rebuild_tool_registry(self) -> None:
        """Rebuild the tool registry after settings change.

        Reads the current ``settings.tools`` block, constructs a fresh
        registry, and hands it to the active :class:`TurnRunner`.
        """
        try:
            from app.llm.tools import ToolRegistry
        except Exception:
            log.warning("tool registry import failed", exc_info=True)
            self._tool_registry = None
            self._sync_workflow_fast_tools()
            if hasattr(self, "_turn_runner"):
                self._turn_runner.set_tool_registry(None)
            return

        tools_cfg = getattr(self._settings, "tools", None)
        if tools_cfg is None or not getattr(tools_cfg, "enabled", True):
            self._tool_registry = ToolRegistry()
            self._sync_workflow_fast_tools()
            self._turn_runner.set_tool_registry(self._tool_registry)
            return

        from app.core.persona.speech_guide import digest

        registry = ToolRegistry(workflow_scope=digest([
            self._user_id, self.session_key, repr(tools_cfg),
            repr(getattr(self._settings, "search", None)),
        ]))
        try:
            if (
                getattr(tools_cfg, "conversation_history", True)
                and getattr(self, "_chat_db", None) is not None
            ):
                from app.llm.tools.conversation_history import ConversationHistoryTool

                registry.register(ConversationHistoryTool(
                    self._chat_db, self._user_id,
                    getattr(tools_cfg, "archive_timezone", "system"),
                ), workflow_read_only=True)
            if (
                getattr(tools_cfg, "calendar", False)
                and getattr(self, "_chat_db", None) is not None
            ):
                from app.llm.tools.calendar import CalendarTool

                registry.register(CalendarTool(self._chat_db, self._user_id, self.session_key))
            if (
                getattr(tools_cfg, "reminders", True)
                and getattr(self, "_chat_db", None) is not None
            ):
                from app.llm.tools.reminders import RemindersTool

                registry.register(RemindersTool(self._chat_db, self._user_id, self.session_key))
            from app.llm.tools.builtins import (
                GetTimeTool,
                RecallConceptTool,
                RecallHypothesesTool,
                RecallSelfHistoryTool,
                RecallTool,
                RecallTopicTool,
            )
            if getattr(tools_cfg, "get_time", True):
                registry.register(GetTimeTool(), workflow_read_only=True)
            has_retriever = getattr(self, "_rag_retriever", None) is not None
            if getattr(tools_cfg, "recall", True) and has_retriever:
                registry.register(RecallTool(self._rag_retriever, self._user_id),
                                  workflow_read_only=True)
            if (
                getattr(tools_cfg, "recall", True)
                and getattr(getattr(self._settings, "memory", None), "enabled", False)
                and getattr(self, "_memory_store", None) is not None
            ):
                from app.llm.tools.diary import ReadDiaryTool, WriteDiaryTool

                registry.register(ReadDiaryTool(self), workflow_read_only=True)
                if getattr(self, "_embedder", None) is not None:
                    registry.register(WriteDiaryTool(self))
            if (any(getattr(tools_cfg, name, True) for name in (
                    "recall", "recall_topic", "recall_concept"))
                    and getattr(getattr(self._settings, "memory", None), "enabled", False)
                    and getattr(self, "_memory_store", None) is not None):
                from app.llm.tools.memory_inspection import InspectMemoryTool

                registry.register(InspectMemoryTool(self.inspect_memory), workflow_read_only=True)
            # F10d cluster-scoped recall. Gated by its own switch but needs
            # the same retriever; only useful once the topic graph is wired
            # (the tool returns an empty result otherwise, so it is safe to
            # register regardless).
            if getattr(tools_cfg, "recall_topic", True) and has_retriever:
                registry.register(RecallTopicTool(self._rag_retriever, self._user_id),
                                  workflow_read_only=True)
            # L5 concept recall. Same retriever; useful once the concept
            # store is wired (empty result otherwise, so safe to register
            # regardless).
            if getattr(tools_cfg, "recall_concept", True) and has_retriever:
                registry.register(RecallConceptTool(self._rag_retriever, self._user_id),
                                  workflow_read_only=True)
            # L19 self-history. Reads the concept + learning-event stores
            # rather than the retriever, so it is gated on those being
            # wired: without them the arc would always be a thin record,
            # and offering the tool would only invite a dead end.
            if (
                getattr(tools_cfg, "recall_self_history", True)
                and getattr(self, "_concept_store", None) is not None
                and getattr(self, "_concept_learning_store", None) is not None
            ):
                registry.register(
                    RecallSelfHistoryTool(self.self_history, self.understanding_history),
                    workflow_read_only=True,
                )
            # L30 Phase B open guesses. Gated on the concept store only:
            # the facade serves grounded candidates even with no invented
            # rows, and "she has hunches but has never invented one" is a
            # normal state rather than a reason to withhold the tool.
            if (
                getattr(tools_cfg, "recall_hypotheses", True)
                and getattr(self, "_concept_store", None) is not None
            ):
                registry.register(
                    RecallHypothesesTool(self.open_hypotheses), workflow_read_only=True,
                )
            if (getattr(tools_cfg, "recall", True)
                    and getattr(self, "_belief_store", None) is not None
                    and getattr(getattr(self._settings, "agent", None),
                                "belief_tracking_enabled", True)):
                from app.llm.tools.belief_reads import RecallBeliefsTool

                registry.register(RecallBeliefsTool(self.recall_beliefs), workflow_read_only=True)
            # ``calculate`` moved to the bundled ``calculator`` plugin
            # (see ``plugins/calculator/``) — it now registers via the
            # ToolPlugin SDK fast-tool path below, not as a core builtin.
            # H11 weather tools (get_weather / get_forecast). Synchronous
            # single-GET tools — safe on the brain lane. Independent of the
            # passive ambient feed (agent.weather_sync_enabled): the tools
            # answer on-demand "what's the forecast?" even with the overlay
            # off. They geocode arbitrary place names at call time.
            if getattr(tools_cfg, "weather", True):
                try:
                    from app.llm.tools.weather import build_weather_tools

                    for tool in build_weather_tools(self):
                        registry.register(tool, workflow_read_only=True)
                except Exception:
                    log.warning(
                        "weather tools failed to register", exc_info=True
                    )
            if getattr(tools_cfg, "activity", True):
                try:
                    from app.llm.tools.activity import GetActivityTool

                    registry.register(
                        GetActivityTool(self.pull_activity_for_tool), workflow_read_only=True,
                    )
                except Exception:
                    log.warning(
                        "activity tool failed to register", exc_info=True
                    )
            # D3: web_search is a brain tool again. It was pulled from
            # this lane when the only backend was a DuckDuckGo HTML
            # scrape; LangSearch answers in ~2.7s, the P14 gate keeps the
            # decision pass off banter turns, and the brain lane gets its
            # own fallback-free provider (see
            # ``build_brain_search_provider``) so a LangSearch outage
            # can't quietly reinstate the slow scrape. Needs both
            # ``tools.web_search`` (the family switch, shared with the
            # background workflow skill) and ``search.brain_tool_enabled``
            # (the latency switch for this lane alone). The fact-checker
            # and curiosity workers keep their own WebSearchTool
            # instances — those are background workers, not the brain.
            search_cfg = getattr(self._settings, "search", None)
            if (
                getattr(tools_cfg, "web_search", True)
                and getattr(search_cfg, "brain_tool_enabled", True)
            ):
                try:
                    from app.llm.search.turn_receipts import capture
                    from app.llm.tools.web_search_brain import BrainWebSearchTool

                    registry.register(self._register_brain_search_consumer(
                        BrainWebSearchTool(
                            self._get_brain_search_provider(),
                            user_names_provider=self._fact_check_user_names,
                            assistant_name_provider=self._fact_check_assistant_name,
                            on_results=capture,
                        )
                    ), workflow_read_only=True)
                except Exception:
                    log.warning(
                        "brain web_search failed to register", exc_info=True
                    )
            if (
                getattr(tools_cfg, "world", True)
                and getattr(self, "_world_store", None) is not None
            ):
                try:
                    from app.llm.tools.world import build_world_tools

                    for tool in build_world_tools(self):
                        registry.register(tool)
                except Exception:
                    log.warning("world tools failed to register", exc_info=True)
            # K1: goal tools (list_goals / add_goal / update_goal_progress
            # / archive_goal). Gated on ``tools.goals`` (default True)
            # and skipped silently when the goal store didn't wire
            # (no embedder / memory disabled).
            if (
                getattr(tools_cfg, "goals", True)
                and getattr(self, "_goal_store", None) is not None
            ):
                try:
                    from app.llm.tools.goals import build_goal_tools

                    for tool in build_goal_tools(self):
                        registry.register(tool)
                except Exception:
                    log.warning("goal tools failed to register", exc_info=True)
            # Nested goal workflows — ``start_workflow`` / ``check_my_work``
            # / ``cancel_work``. The brain-facing control surface for the
            # background ``GoalWorkflowHandler`` (multi-step goals: search →
            # read → summarise) — the workflow tools kick off a planned chain
            # that reports asynchronously; file work (and any MCP tool) runs
            # in that background lane, never as a fast brain tool.
            # Gated on ``tools.workflow`` AND a live orchestrator AND the
            # handler actually being registered (``agent.workflow_enabled``).
            if getattr(tools_cfg, "workflow", True) and (
                getattr(self, "_task_orchestrator", None) is not None
            ):
                try:
                    from app.core.tasks.handler_names import (
                        HANDLER_GOAL_WORKFLOW,
                    )
                    from app.llm.tools.workflow_tools import (
                        build_workflow_tools,
                    )

                    if (
                        self._task_orchestrator.handler_for(
                            HANDLER_GOAL_WORKFLOW
                        )
                        is not None
                    ):
                        for tool in build_workflow_tools(self):
                            registry.register(tool)
                except Exception:
                    log.warning(
                        "workflow tools failed to register", exc_info=True
                    )
            # Brain-lane fast tools contributed by code plugins (SDK
            # ``register_fast_tool``). Registered last; their P14 gate
            # families / patterns are pushed to the TurnRunner below.
            for spec in getattr(self, "_plugin_fast_tools", []) or []:
                try:
                    from app.llm.tools.plugin_tool import PluginFastTool

                    registry.register(
                        PluginFastTool(spec),
                        workflow_read_only=getattr(spec, "workflow_read_only", False),
                        workflow_generation=getattr(spec, "workflow_generation", ""),
                    )
                except Exception:
                    log.warning(
                        "plugin fast tool failed to register: %s",
                        getattr(spec, "name", "?"),
                        exc_info=True,
                    )
        except Exception:
            log.warning("tool registry build failed", exc_info=True)
        self._tool_registry = registry
        self._sync_workflow_fast_tools()
        if hasattr(self, "_turn_runner"):
            self._turn_runner.set_tool_registry(registry)
            self._turn_runner.set_plugin_tool_gate(
                getattr(self, "_plugin_tool_families", {}),
                getattr(self, "_plugin_family_patterns", {}),
            )
        log.info("tool registry rebuilt: %s", registry.names())
