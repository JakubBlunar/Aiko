"""The public surface ``app/web/`` is allowed to use on :class:`SessionController`.

The REST and WebSocket layers grew by reaching through the controller into its
private attributes -- 67 such reaches when this mixin was written, and nothing
noticed, because the web tests build sessions out of ``MagicMock``, which
answers any attribute name at all. Renaming a controller attribute was a
runtime surprise waiting for whichever route happened to run first.

This mixin is the answer to "what may a route call?". Two rules follow from it:

* A route talks to the controller through names declared here. New needs get a
  method here, not a new reach; ``tests/test_private_reach_guard.py`` keeps
  ``app/web/`` at zero private reaches so that stays true.
* Anything that has to be *synced* after a settings change belongs here rather
  than at the call site. The settings PATCH route used to know that toggling
  earcons means also poking ``_earcons``, that a proactive cooldown means
  ``_proactive.update_runtime``, and so on -- four subsystems it had no
  business holding handles to. Those live in the ``set_*`` methods below, so
  the knowledge sits next to the state instead of in a route body.

Deliberately *not* here: ``settings`` hands back the live ``AppSettings``, which
callers still mutate in place. That is the existing contract of the PATCH route
and untangling it is a separate job; what this buys today is that the attribute
can be renamed, and that every route reaching for configuration is visible as
one declared property instead of 33 scattered accesses.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.core.infra.settings import persist_user_overrides
from app.core.session.message_history import MessageHistoryMixin
from app.core.session.archive_mixin import ArchiveMixin

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.core.infra.settings import AppSettings
    from app.core.tasks.task_events import TaskEventStore
    from app.core.tasks.task_inputs import TaskInputStore
    from app.core.tasks.task_orchestrator import TaskOrchestrator
    from app.core.tasks.task_store import TaskStore


log = logging.getLogger("app.session.web_facade")


class WorkerUnavailable(RuntimeError):
    """An on-demand worker was asked to run while it is not wired up.

    Distinct from a worker that ran and failed: routes answer 503 for this and
    500 for anything else, and collapsing the two would report a disabled
    feature as a server fault.
    """


@dataclass(frozen=True, slots=True)
class TaskHandles:
    """The task stores the REST layer needs, bundled so routes take one hop.

    Every handle is optional because ``agent.tasks_enabled=False`` installs a
    disabled stub: ``store`` and ``orchestrator`` become ``None`` and the event
    and input stores are never created at all. Routes check ``enabled`` once
    and answer with an empty, ``enabled: false`` payload.
    """

    store: "TaskStore | None"
    orchestrator: "TaskOrchestrator | None"
    event_store: "TaskEventStore | None"
    input_store: "TaskInputStore | None"

    @property
    def enabled(self) -> bool:
        return self.store is not None


class WebFacadeMixin(MessageHistoryMixin, ArchiveMixin):
    """Public accessors and settings-with-sync operations for the web layer."""

    # ── configuration ────────────────────────────────────────────────

    @property
    def settings(self) -> "AppSettings":
        """The live settings object. Mutations take effect immediately.

        Fields backed by a running subsystem need that subsystem told as well;
        use the ``set_*`` methods below for those rather than assigning here.
        """
        return self._settings  # type: ignore[attr-defined]

    @property
    def user_id(self) -> str:
        """The configured user id, never blank.

        REST rows and background task rows must agree on this or a task
        created by one path becomes invisible to the other. Stripped to match
        how ``__init__`` normalises it, so the two cannot disagree.
        """
        return str(getattr(self, "_user_id", "") or "").strip() or "default"

    @property
    def missing_chat_model(self) -> str:
        """The configured local chat model if it is not installed, else "".

        Non-empty means the next turn would 404; the onboarding flow offers to
        pull it. Read via ``getattr`` because it is set during LLM wiring, and
        a client can connect before that has run.
        """
        return str(getattr(self, "_missing_chat_model", "") or "")

    # ── settings that need a live subsystem told ─────────────────────

    def runtime_readiness(self) -> dict[str, Any]:
        """Report observed state without contacting a model, queue or database."""
        reasons = []
        missing = self.missing_chat_model
        warmup = getattr(self, "_warmup_state", "pending")
        if missing:
            reasons.append("Install the chat model in Settings.")
        if warmup in {"pending", "running"}:
            reasons.append("Aiko is warming up.")
        elif warmup == "failed":
            component = getattr(self, "_warmup_component", "") or "model"
            reasons.append(f"Startup warmup failed ({component}). Check model and audio settings.")

        retrieval = "disabled"
        if self._memory_settings.enabled:
            retrieval = "ready" if self._rag_retriever is not None else "unavailable"
            if retrieval == "unavailable":
                reasons.append("Memory search is unavailable. Check the retrieval index.")

        loop = getattr(self, "_brain_loop", None)
        brain = "disabled"
        if getattr(self, "_task_orchestration_enabled", self._settings.agent.tasks_enabled):
            brain = "alive" if loop is not None and loop.alive else "stopped"
            if brain == "stopped":
                reasons.append("Background work stopped. Restart Aiko.")

        session_key = self.session_key
        timed_out = getattr(self, "_timed_out_turn", None)
        future = timed_out[1]() if timed_out and timed_out[0] == session_key else None
        waiting = future is not None and not future.done()
        last_error = getattr(self, "_failed_turn_session", None) == session_key
        if waiting:
            reasons.append("The reply timed out and is still pending.")
        elif last_error:
            reasons.append("The last reply failed. You can retry it.")
        return {"ready": not reasons, "reasons": reasons, "warmup": warmup,
                "missing_chat_model": missing, "retrieval": retrieval, "brain": brain,
                "last_turn_error": last_error, "timed_out_turn_pending": waiting}

    def set_memory_enabled(self, enabled: bool) -> None:
        # Store, extraction workers and embedding index are constructed at startup.
        persist_user_overrides({"memory": {"enabled": enabled}})
        self._settings.memory.enabled = enabled

    def set_background_work_enabled(self, enabled: bool) -> None:
        # The task queue, worker handles and WebSocket subscription are built at startup.
        persist_user_overrides({"agent": {"tasks_enabled": enabled}})
        self._settings.agent.tasks_enabled = enabled

    def set_earcons_enabled(self, enabled: bool) -> None:
        """Toggle earcons, sync the player, and persist the override."""
        enabled = bool(enabled)
        self._settings.audio.earcons_enabled = enabled  # type: ignore[attr-defined]
        earcons = getattr(self, "_earcons", None)
        if earcons is not None:
            try:
                earcons.enabled = enabled
            except Exception:
                log.debug("earcons enable toggle failed", exc_info=True)
        try:
            persist_user_overrides({"audio": {"earcons_enabled": enabled}})
        except Exception:
            log.debug("persist earcons override failed", exc_info=True)

    def backchannel_audio_enabled(self) -> bool:
        agent = getattr(getattr(self, "_settings", None), "agent", None)
        return bool(getattr(agent, "backchannel_audio_enabled", True))

    def set_backchannel_audio_enabled(self, enabled: bool) -> None:
        """Toggle H6 continuer earcons and persist the override."""
        enabled = bool(enabled)
        agent = getattr(getattr(self, "_settings", None), "agent", None)
        if agent is not None:
            agent.backchannel_audio_enabled = enabled
        try:
            persist_user_overrides(
                {"agent": {"backchannel_audio_enabled": enabled}},
            )
        except Exception:
            log.debug("persist backchannel audio override failed", exc_info=True)

    def set_proactive_runtime(
        self,
        *,
        cooldown_seconds: float | None = None,
        cooldown_seconds_typed: float | None = None,
    ) -> None:
        """Push new proactive cooldowns into settings and the running director.

        The director caches its cooldowns, so a settings-only write would not
        take effect until the next restart.
        """
        settings_agent = self._settings.agent  # type: ignore[attr-defined]
        runtime: dict[str, float] = {}
        if cooldown_seconds is not None:
            settings_agent.proactive_cooldown_seconds = float(cooldown_seconds)
            runtime["cooldown_seconds"] = float(cooldown_seconds)
        if cooldown_seconds_typed is not None:
            settings_agent.proactive_cooldown_seconds_typed = float(
                cooldown_seconds_typed,
            )
            runtime["cooldown_seconds_typed"] = float(cooldown_seconds_typed)
        if not runtime:
            return
        proactive = getattr(self, "_proactive", None)
        if proactive is None:
            return
        try:
            proactive.update_runtime(**runtime)
        except Exception:
            log.debug("proactive update_runtime failed", exc_info=True)

    def set_shared_moments_runtime(
        self,
        *,
        min_turn_gap: int | None = None,
        cooldown_seconds: float | None = None,
    ) -> None:
        """Update shared-moment pacing in settings and the live detector.

        The detector is absent when shared moments are disabled, in which case
        the settings write still lands so enabling it later picks up the value.
        """
        settings_agent = self._settings.agent  # type: ignore[attr-defined]
        runtime: dict[str, Any] = {}
        if min_turn_gap is not None:
            settings_agent.shared_moments_min_turn_gap = int(min_turn_gap)
            runtime["min_turn_gap"] = int(min_turn_gap)
        if cooldown_seconds is not None:
            settings_agent.shared_moments_cooldown_seconds = float(cooldown_seconds)
            runtime["cooldown_seconds"] = float(cooldown_seconds)
        if not runtime:
            return
        detector = getattr(self, "_moment_detector", None)
        if detector is None:
            return
        try:
            detector.update_runtime(**runtime)
        except Exception:
            log.debug("moment detector update_runtime failed", exc_info=True)

    def set_grounding_line_mode(self, mode: str) -> None:
        """Set the grounding-line mode and tell the prompt assembler.

        The assembler decides per build whether to emit the line, so it has to
        hear about the change or the next prompt keeps the old mode.
        """
        self._settings.agent.grounding_line_mode = mode  # type: ignore[attr-defined]
        assembler = getattr(self, "_prompt_assembler", None)
        if assembler is None:
            return
        try:
            assembler.set_grounding_line_mode(mode)
        except Exception:
            log.debug("set_grounding_line_mode failed", exc_info=True)

    # ── history ──────────────────────────────────────────────────────

    def list_sessions(self) -> list[dict[str, Any]]:
        """Every stored session, for the session switcher."""
        return self._chat_db.list_sessions()  # type: ignore[attr-defined]

    def get_session_messages(
        self,
        session_id: str,
        *,
        limit: int = 200,
        before_id: int | None = None,
        after_id: int | None = None,
    ) -> list[Any]:
        """Messages for a session, oldest-first.

        Without ``before_id`` this is the most recent ``limit`` rows (the
        initial-load contract); with it, up to ``limit`` rows immediately older
        than that id, which is how the chat UI pages backwards.
        """
        if after_id is not None:
            return self._chat_db.get_messages_after(session_id, after_id=after_id, limit=limit)
        if before_id is not None:
            return self._chat_db.get_messages_before(  # type: ignore[attr-defined]
                session_id, before_id=int(before_id), limit=limit,
            )
        return self._chat_db.get_messages(  # type: ignore[attr-defined]
            session_id, limit=limit,
        )

    def delete_session(self, session_id: str) -> None:
        """Delete a stored session and its messages."""
        self._chat_db.delete_session(session_id)  # type: ignore[attr-defined]

    def export_chat_transcript(self, session_id: str):
        return self._chat_db.export_session(session_id)

    def erase_stored_chat(self, session_id: str, *, memories=False, diary=False, active_only=False):
        from app.core.infra.conversation_erasure import clean_vectors, delete_transcript
        from app.core.session.message_history import HistoryConflict, history_lock

        lock = history_lock(self)
        if not lock.acquire(blocking=False):
            raise HistoryConflict("Wait for the current reply to finish, or stop it first.")
        try:
            with self._session_transition_lock:
                self._check_history_idle()
                if active_only and session_id != self.session_key:
                    raise HistoryConflict("The active chat changed. Select the chat again.")
                _, retired = delete_transcript(self._chat_db, session_id, memories=memories,
                                               diary=diary)
                store = getattr(self, "_memory_store", None)
                if retired and store is not None:
                    store.forget_committed(retired)
                if session_id == self.session_key:
                    self._clear_active_conversation(session_id, transcript_erased=True)
                prefetch = getattr(self, "_rag_prefetcher", None)
                if prefetch is not None:
                    prefetch.reset()
                clean_vectors(self._chat_db, getattr(self, "_rag_store", None))
        finally:
            lock.release()

    # ── tasks ────────────────────────────────────────────────────────

    @property
    def idle_scheduler(self) -> Any:
        """The :class:`IdleWorkerScheduler`, or ``None`` when not running.

        ``None`` whenever ``memory.tiers_enabled`` is off or memory
        failed to wire, so callers must handle it. Read via ``getattr``
        because the scheduler is built partway through init and a debug
        tool can arrive before that.
        """
        return getattr(self, "_idle_scheduler", None)

    @property
    def debug_clock(self) -> Any:
        """The DT1 :class:`DebugClock`, or ``None`` if it failed to install.

        Public for the MCP debug tools, which are its only consumers — a
        shifted "now" is something you drive from outside the app, never
        from a code path inside it. Read via ``getattr`` because init
        tolerates the clock failing to build.
        """
        return getattr(self, "_debug_clock", None)

    @property
    def tasks(self) -> TaskHandles:
        """The task stores, or a bundle of ``None`` when tasks are disabled."""
        return TaskHandles(
            store=getattr(self, "_task_store", None),
            orchestrator=getattr(self, "_task_orchestrator", None),
            event_store=getattr(self, "_task_event_store", None),
            input_store=getattr(self, "_task_input_store", None),
        )

    # ── turn plumbing ────────────────────────────────────────────────

    def notify_user_message(
        self, speaker: str, text: str, message_id: int | None = None, *,
        send_info: dict | None = None,
    ) -> None:
        """Announce a chat message to every message listener.

        Drives the chat transcript for both typed and voice input, and for
        Aiko's own replies.
        """
        if send_info:
            self._notify_message(speaker, text, message_id, send_info=send_info)
        else:
            self._notify_message(speaker, text, message_id)  # type: ignore[attr-defined]

    def request_turn_stop(self) -> None:
        """Ask the in-flight turn to stop generating at its next checkpoint."""
        runner = getattr(self, "_turn_runner", None)
        if runner is None:
            return
        runner.request_stop()

    def weather_public_snapshot(self) -> dict[str, Any]:
        """Weather state with API keys masked, safe to send to a browser."""
        return self._weather_public_snapshot()  # type: ignore[attr-defined]

    # ── on-demand workers ────────────────────────────────────────────

    def run_curiosity_seed_worker_now(self) -> dict[str, Any]:
        """Run one curiosity-seed pass now, bypassing the idle-window gate."""
        return self._run_worker_now("_curiosity_seed_worker", "curiosity seed")

    def run_goal_worker_now(self) -> dict[str, Any]:
        """Run one goal pass now.

        Skips the idle gate but not the worker's own rate limiter, so calling
        this repeatedly cannot exceed the configured per-period caps.
        """
        return self._run_worker_now("_goal_worker", "goal")

    def run_concept_synthesis_worker_now(self) -> dict[str, Any]:
        """Run one concept-synthesis pass now, forced.

        ``force`` matters for the manual trigger: a normal pass short-circuits
        when no source memory changed, which looks broken to someone who just
        pressed the button.
        """
        return self._run_worker_now("_concept_synthesis_worker", "concept synthesis", force=True)

    def run_hypothesis_proposer_now(self) -> dict[str, Any]:
        """Invent one batch of hypotheses now, bypassing the idle window.

        Skips the pacing interval but not the open-count cap or the
        novelty rejections — a manual run on a full shelf correctly
        reports ``max_open`` rather than inventing past the cap.
        """
        return self._run_worker_now(
            "_hypothesis_proposer_worker", "hypothesis proposer",
        )

    def run_hypothesis_ask_worker_now(self) -> dict[str, Any]:
        """Stock the ask shelf now: pick testable rows and queue cues.

        Arms the worker's one-shot force flag first, so the run ignores
        the already-asked filter and re-publishes for rows whose cue has
        already been spoken for. Without that a second manual run on a
        stocked pool looks like a no-op.
        """
        worker = getattr(self, "_concept_hypothesis_worker", None)
        if worker is not None:
            worker.force_next()
        return self._run_worker_now(
            "_concept_hypothesis_worker", "hypothesis ask",
        )

    def _run_worker_now(
        self, attr: str, label: str, **kwargs: Any,
    ) -> dict[str, Any]:
        worker = getattr(self, attr, None)
        if worker is None:
            raise WorkerUnavailable(f"{label} worker unavailable")
        return worker.run(**kwargs) or {}
