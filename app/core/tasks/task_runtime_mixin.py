"""Durable workflow checkpoints and waking; the existing task remains the job."""

from __future__ import annotations

from copy import deepcopy
import logging
import threading
from typing import Any

from app.core.tasks.task_execution_mixin import _ActiveTask, task_snapshot
from app.core.tasks.work_allowance import continuation_allowance, work_expired

log = logging.getLogger("app.tasks.runtime")


class TaskRuntimeMixin:
    def start_message_work(self, **request):
        """Both entry points claim a transcript message under normal task admission."""
        metadata = request["metadata"]
        with self._lock:
            existing = self._store.workflow_for_message(
                request["user_id"], metadata["source_session"], metadata,
            )
            if existing is not None:
                return existing.id, False
            return self.start_task(**request), True

    def retry_work(self, task_id: int, user_id: str) -> int | None:
        from app.core.tasks.work_retry import retry_state

        with self._lock:
            row = self._store.get(task_id)
            if (not row or row.user_id != user_id or not row.visible_to_user
                    or row.parent_task_id is not None):
                return None
            if retry_state(row, self.list_children(task_id)) != "available":
                return None
            existing = self._store.retry_for(task_id, user_id)
            if existing is not None:
                return existing
            if row.status == "paused" and not self.resume_work(task_id, confirm_expiry=True):
                return None
            args = deepcopy(row.args)
            args["user_id"] = user_id
            args["retry_guidance"] = deepcopy(row.state.get("guidance") or [])
            cursor = row.state.get("message_cursor", 0)
            while messages := self.work_messages(task_id, after=cursor):
                for event in messages:
                    data = event.data or {}
                    if (data.get("role"), data.get("kind")) in {
                        ("user", "guidance"), ("user", "reference_answer"),
                        ("assistant", "question"),
                    }:
                        args["retry_guidance"].append({
                            "role": data["role"], "content": data["content"],
                            "created_at": event.created_at,
                        })
                cursor = messages[-1].id
            metadata = {k: v for k, v in (row.metadata or {}).items() if k in {
                "reply_when_done", "source_session", "origin_prompt", "source_message_id",
            }}
            return self.start_task(
                user_id=user_id, handler_name=row.handler_name, args=args, title=row.title,
                initiated_by="system", notify_aiko=row.notify_aiko,
                metadata={**metadata, "retry_of": task_id},
            )

    def add_shutdown_callback(self, callback):
        self._shutdown_callbacks.append(callback)

    @property
    def result_artifacts(self):
        from app.core.tasks.result_artifacts import ResultArtifacts

        return ResultArtifacts(self._store._db)

    def emit_work_outcome(self, task_id: int, epoch: int, outcome) -> None:
        with self._lock:
            row = self._store.get(task_id)
            if row and row.status == "running" and row.state.get("epoch") == epoch:
                self._dispatch_outcome(task_id, outcome)

    def claim_operation_dispatch(self) -> bool:
        from app.core.infra.log_context import get_task_id

        try:
            task_id = int(str(get_task_id()), 16)
        except (TypeError, ValueError):
            return False
        with self._lock:
            row = self._store.get(task_id)
            if row is None or row.status != "running":
                return False
            if row.parent_task_id is not None:
                parent = self._store.get(row.parent_task_id)
                if parent is None or parent.status in {
                    "cancelled",
                    "failed",
                    "done",
                    "interrupted",
                }:
                    return False
            self._append_event(
                task_id, type="operation_dispatch", data={"handler": row.handler_name}
            )
            return True

    def checkpoint(self, task_id: int, state: dict[str, Any]) -> bool:
        with self._lock:
            saved = self._store.write_checkpoint(task_id, state)
            active = self._active.get(task_id)
            if saved and active is not None:
                active.state = deepcopy(state)
            return saved

    def suspend_work(self, task_id: int, *, phase: str = "waiting_child") -> bool:
        with self._lock:
            ok = self._store.runtime_transition(task_id, status="paused", phase=phase)
        if ok:
            self._runtime_snapshot(task_id)
            self.ensure_work_waker()
        return ok

    def pause_work(self, task_id: int) -> bool:
        row = self._store.get(task_id)
        if row is None or row.state.get("harness_version") != 1:
            return False
        if row.status == "paused":
            # A manual pause owns the wait, even if a child finishes later.
            ok = self._store.runtime_transition(
                task_id, status="paused", phase="user_pause", expected="paused"
            )
            self._runtime_snapshot(task_id)
            return ok
        return self.suspend_work(task_id, phase="user_pause")

    def missing_work_capability(self, row) -> str | None:
        if row.status != "paused" or row.phase != "waiting_capability":
            return None
        handler = self.handler_for(row.handler_name)
        if handler is None:
            return row.handler_name
        return handler.missing_pending_skill(row.state)

    def resume_work(
        self, task_id: int, *, automatic: bool = False, confirm_expiry: bool | None = None
    ) -> bool:
        with self._lock:
            row = self._store.get(task_id)
            if row is None or row.status != "paused" or row.state.get("harness_version") != 1:
                return False
            if automatic and row.phase == "user_pause":
                return False
            if automatic and row.phase == "budget_exhausted":
                return False
            handler = self.handler_for(row.handler_name)
            if handler is None or (automatic and not handler.ready_to_resume(row.state)):
                return False
            expired = work_expired(row.state)
            if confirm_expiry is not None and expired != confirm_expiry:
                return False
            if not expired and not automatic and self.missing_work_capability(row):
                return False
            state = deepcopy(row.state)
            state["active_seconds"] += state.pop("active_reserved", 0)
            if row.phase == "budget_exhausted" and not expired:
                extra = continuation_allowance(state)
                if extra is None:
                    return False
                for name, increment in extra.items():
                    state["limits"][name] += increment
            state["epoch"] = int(state.get("epoch", 0)) + 1
            if not self._store.runtime_transition(
                task_id, status="running", phase="planning", state=state, expected="paused"
            ):
                return False
            active = _ActiveTask(
                task_id=task_id,
                user_id=row.user_id,
                handler_name=row.handler_name,
                notify_aiko=row.notify_aiko,
                visible_to_user=row.visible_to_user,
                state=state,
            )
            self._active[task_id] = active
            if expired:
                handler.finish_expired(task_id, state, self._make_emit_for(task_id))
                return self._store.get(task_id).status == "done"
            active.future = self._submit_invocation(
                task_id,
                lambda: handler.resume(state, self._make_emit_for(task_id)),
                "resume",
            )
        self._runtime_snapshot(task_id)
        return True

    def recover_work(self, row: Any) -> bool:
        if row.state.get("harness_version") != 1 or row.parent_task_id is not None:
            return False
        if row.status == "running":
            if not self._store.runtime_transition(row.id, status="paused", phase="recovering"):
                return False
        self.ensure_work_waker()
        return True

    def ensure_work_waker(self) -> None:
        with self._lock:
            if getattr(self, "_runtime_shutting_down", False):
                return
            thread = getattr(self, "_work_waker", None)
            if thread is not None and thread.is_alive():
                return
            stop = threading.Event()
            self._work_wake_stop = stop

            def wake() -> None:
                while not stop.wait(0.5):
                    try:
                        for row in self._store.list_non_terminal():
                            if row.status == "paused" and row.state.get("harness_version") == 1:
                                self.resume_work(row.id, automatic=True)
                    except Exception:
                        log.debug("work wake sweep failed", exc_info=True)

            self._work_waker = threading.Thread(target=wake, name="work-wakes", daemon=True)
            self._work_waker.start()

    def append_work_message(
        self,
        task_id: int,
        *,
        role: str,
        content: str,
        kind: str = "update",
        profile: str = "general",
        evidence_ids: list[int] | None = None,
    ) -> int:
        if self._event_store is None:
            return 0
        event_id = self._event_store.append(
            task_id,
            type="work_message",
            data={
                "role": role,
                "content": content[:12000],
                "kind": kind,
                "profile": profile,
                "evidence_ids": evidence_ids or [],
            },
        )
        self._runtime_snapshot(task_id)
        return event_id

    def work_messages(self, task_id: int, *, after: int | None = None) -> list[Any]:
        if self._event_store is None:
            return []
        if after is None:
            return self._event_store.latest_work_messages(task_id)
        return self._event_store.list_after(task_id, after=after, type="work_message", limit=100)

    def list_children(self, task_id: int) -> list[Any]:
        return self._store.list_children(task_id)

    def post_work_message(
        self, task_id: int, content: str, *, mode: str, client_id: str
    ) -> tuple[int, bool]:
        with self._lock:
            row = self._store.get(task_id)
            if row is None or self._event_store is None:
                raise ValueError("Work is unavailable.")
            existing = self._event_store.find_work_message(task_id, client_id)
            if existing is not None:
                data = existing.data or {}
                if data.get("content") != content or data.get("kind") != mode:
                    raise ValueError("This client message ID already belongs to another message.")
                return existing.id, False
            if mode == "guidance" and row.status not in {"running", "paused", "awaiting_input"}:
                raise ValueError(
                    "This work has finished. Ask a question or start a follow-up in chat."
                )
            handler = self.handler_for(row.handler_name)
            if handler is None or not hasattr(handler, "discuss_work"):
                raise ValueError("This work has no discussion handler.")
            message_id = self._event_store.append(
                task_id,
                type="work_message",
                data={
                    "role": "user",
                    "kind": mode,
                    "content": content,
                    "client_id": client_id,
                },
            )
        handler.discuss_work(task_id, message_id)
        self._runtime_snapshot(task_id)
        return message_id, True

    def _runtime_snapshot(self, task_id: int) -> None:
        row = self._store.get(task_id)
        if row is not None:
            self._dispatch_to_listeners("task_updated", {"task": task_snapshot(row)})
