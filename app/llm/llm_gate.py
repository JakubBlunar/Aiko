"""Priority gate in front of the shared worker LLM.

The background side of Aiko all serialises on a single local Ollama
model (one GPU): ~15 background workers plus the new nested-workflow
tasks. Without ordering, a long workflow run can sit in front of a
memory-extraction pass that feeds the next reply. This module adds a
fair priority semaphore so conversation-critical workers beat
maintenance workers beat background tasks on that single model.

Two pieces:

* :class:`LlmPriorityGate` — a fair priority semaphore reusing the
  ``BrainEventQueue`` heapq-of-waiters pattern. ``acquire(priority)``
  blocks until a slot is free AND the caller is the highest-priority
  waiter; ``release(priority)`` wakes the next. **Non-preemptive**: an
  in-flight call runs to completion — priority only decides who goes
  *next*. FIFO tie-break within a tier via a monotonic sequence.
* :class:`GatedChatClient` — a transparent :class:`ChatClient` proxy
  that acquires the gate **per generating call** (so the workflow
  daemon releases the gate while waiting on its children — no
  priority-inversion deadlock) and delegates everything else straight
  through.

Four tiers plus Live policy (lower int wins, matching ``BrainEventQueue``):

* ``USER_BLOCKING`` (0) — the user is sitting there watching a spinner
  while this runs. The current reply and its in-turn image description
  use this tier when they share the local worker resource.
  Nothing that merely *feeds* a later reply belongs here.
* ``CONVERSATION_WORKER`` (10) — per-turn / speaking-window workers
  that feed the next reply (memory extraction, dialogue-act, …).
* ``LIVE_POLICY`` (30) — Live presence policy inference on the same
  resource as the worker model, including other models on its Ollama endpoint.
* ``MAINTENANCE_WORKER`` (50) — idle-scheduler workers (decay,
  promotion, conflict, schedule-learner, day-color, dream, …).
* ``TASK`` (100) — nested-workflow planner + skills.

When the gate is disabled (``agent.worker_llm_gate_enabled=False``) the
proxy is constructed with ``gate=None`` and becomes a pure pass-through
— zero behaviour change.

Logging contract:

* DEBUG ``llm-gate acquire: tier=<n> name=<s> waited_ms=<ms> inflight=<n> queued=<n>``
* DEBUG ``llm-gate release: tier=<n> name=<s> held_ms=<ms> inflight=<n>``
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import heapq
import itertools
import logging
import threading
import time
from collections.abc import Generator
from typing import Any


from app.llm.call_scope import current_call_scope, LlmCallCancelled, LlmCallDeferred


log = logging.getLogger("app.llm_gate")


# ── priority tiers ────────────────────────────────────────────────────
USER_BLOCKING = 0
CONVERSATION_WORKER = 10
LIVE_POLICY = 30
MAINTENANCE_WORKER = 50
TASK = 100

# Stable name -> tier mapping for config overrides + stats readability.
TIER_NAMES: dict[str, int] = {
    "user_blocking": USER_BLOCKING,
    "blocking": USER_BLOCKING,
    "conversation": CONVERSATION_WORKER,
    "conversation_worker": CONVERSATION_WORKER,
    "live_policy": LIVE_POLICY,
    "maintenance": MAINTENANCE_WORKER,
    "maintenance_worker": MAINTENANCE_WORKER,
    "task": TASK,
}


def llm_resource_key(
    *,
    kind: str,
    base_url: str,
    model: str,
    contention_group: str = "",
) -> tuple[str, str, str]:
    """Identity of a contended LLM resource.

    Ollama workers share the endpoint's capacity across model switches.
    Other providers default to per-model capacity. An explicit contention
    group identifies a resource within the endpoint for either provider.
    """
    endpoint = (base_url or "").strip().rstrip("/").lower()
    group = (contention_group or "").strip()
    provider = (kind or "").strip().lower()
    identity = group if provider == "ollama" else group or (model or "").strip()
    return (provider, endpoint, identity)


def tier_from_name(name: str, default: int = MAINTENANCE_WORKER) -> int:
    """Resolve a config tier name (case-insensitive) to its int."""
    return TIER_NAMES.get((name or "").strip().lower(), default)


def tier_label(priority: int) -> str:
    """Reverse-map an int tier to a readable label (best-effort)."""
    if priority <= USER_BLOCKING:
        return "user_blocking"
    if priority <= CONVERSATION_WORKER:
        return "conversation"
    if priority <= LIVE_POLICY:
        return "live_policy"
    if priority <= MAINTENANCE_WORKER:
        return "maintenance"
    return "task"


_reply_status = ContextVar("reply_generation_status", default=None)


@contextmanager
def report_reply_wait(status):
    """Report foreground contention to the caller that owns this turn."""
    token = _reply_status.set(status)
    try:
        yield
    finally:
        _reply_status.reset(token)


class LlmPriorityGate:
    """Fair priority semaphore.

    ``acquire(priority)`` enqueues the caller in a heap keyed
    ``(priority, sequence)`` and blocks until (a) an execution slot is
    free and (b) the caller is the head of the heap (highest priority,
    FIFO within a tier). ``release()`` frees a slot and wakes the next
    head.
    """

    def __init__(self, *, max_concurrency: int = 1, name: str = "worker") -> None:
        self._max = max(1, int(max_concurrency))
        self._name = name
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._heap: list[tuple[int, int]] = []  # (priority, sequence)
        self._seq = itertools.count()
        self._inflight = 0
        # Per-tier cumulative telemetry.
        self._grants: dict[int, int] = {}
        self._wait_ms_total: dict[int, float] = {}
        self._wait_ms_max: dict[int, float] = {}
        self._timeouts: dict[int, int] = {}

    # ── acquire / release ────────────────────────────────────────────

    def set_max_concurrency(self, value: int) -> None:
        """Reconfigure admission without losing existing holders or waiters."""
        with self._cond:
            self._max = max(1, int(value))
            self._cond.notify_all()

    def acquire(
        self, priority: int, timeout: float | None = None, *, cancelled=None, on_contended=None
    ) -> float | None:
        """Block until granted. Returns the wait in seconds.

        With ``timeout`` set, returns ``None`` if the slot did not come
        free in time — and, importantly, takes the caller back out of the
        heap on the way. A waiter that gave up but stayed queued would
        become a phantom head that every later waiter has to outrank,
        which is a deadlock rather than a slow path.

        The wait is unavoidably at the mercy of whatever is in flight:
        the gate is non-preemptive, so a caller can be next in line and
        still wait out a 30-second worker call. Anything with a person
        attached to it should pass a ``timeout`` and have somewhere to
        degrade to.
        """
        prio = int(priority)
        wait_start = time.monotonic()
        deadline = None if timeout is None else wait_start + max(0.0, timeout)
        with self._cond:
            seq = next(self._seq)
            me = (prio, seq)
            heapq.heappush(self._heap, me)
            # Wake any waiters so a newly-arrived higher-priority entry
            # re-orders the head correctly.
            self._cond.notify_all()
            try:
                while True:
                    if cancelled is not None and cancelled():
                        self._heap.remove(me)
                        heapq.heapify(self._heap)
                        self._cond.notify_all()
                        raise LlmCallCancelled()
                    if self._inflight < self._max and self._heap and self._heap[0] == me:
                        heapq.heappop(self._heap)
                        self._inflight += 1
                        break
                    if on_contended is not None:
                        # Keep our place in the heap while notifying outside the scheduling lock.
                        callback, on_contended = on_contended, None
                        self._cond.release()
                        try:
                            callback()
                        finally:
                            self._cond.acquire()
                        continue
                    if deadline is not None:
                        left = deadline - time.monotonic()
                        if left <= 0.0:
                            try:
                                self._heap.remove(me)
                                heapq.heapify(self._heap)
                            except ValueError:
                                pass
                            self._timeouts[prio] = self._timeouts.get(prio, 0) + 1
                            # We may have been the head others were waiting
                            # behind; hand the position on.
                            self._cond.notify_all()
                            queued = len(self._heap)
                            log.info(
                                "llm-gate timeout: tier=%d name=%s waited_ms=%.0f "
                                "inflight=%d queued=%d",
                                prio,
                                self._name,
                                (time.monotonic() - wait_start) * 1000.0,
                                self._inflight,
                                queued,
                            )
                            return None
                        self._cond.wait(timeout=min(left, 0.1) if cancelled else left)
                        continue
                    self._cond.wait(timeout=0.1 if cancelled else None)
            except BaseException:
                if me in self._heap:
                    self._heap.remove(me)
                    heapq.heapify(self._heap)
                    self._cond.notify_all()
                raise
            waited = time.monotonic() - wait_start
            waited_ms = waited * 1000.0
            self._grants[prio] = self._grants.get(prio, 0) + 1
            self._wait_ms_total[prio] = self._wait_ms_total.get(prio, 0.0) + waited_ms
            self._wait_ms_max[prio] = max(self._wait_ms_max.get(prio, 0.0), waited_ms)
            inflight = self._inflight
            queued = len(self._heap)
        log.debug(
            "llm-gate acquire: tier=%d name=%s waited_ms=%.1f inflight=%d queued=%d",
            prio,
            self._name,
            waited_ms,
            inflight,
            queued,
        )
        return waited

    def release(self, priority: int) -> None:
        with self._cond:
            if self._inflight > 0:
                self._inflight -= 1
            inflight = self._inflight
            self._cond.notify_all()
        log.debug(
            "llm-gate release: tier=%d name=%s inflight=%d",
            int(priority),
            self._name,
            inflight,
        )

    # ── observability ────────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        with self._lock:
            queued_by_tier: dict[int, int] = {}
            for prio, _seq in self._heap:
                queued_by_tier[prio] = queued_by_tier.get(prio, 0) + 1
            per_tier: dict[str, dict[str, float]] = {}
            for prio, count in self._grants.items():
                total = self._wait_ms_total.get(prio, 0.0)
                per_tier[tier_label(prio)] = {
                    "priority": prio,
                    "grants": count,
                    "avg_wait_ms": round(total / count, 2) if count else 0.0,
                    "max_wait_ms": round(self._wait_ms_max.get(prio, 0.0), 2),
                    "timeouts": self._timeouts.get(prio, 0),
                }
            for prio, count in self._timeouts.items():
                # A tier that only ever timed out has no grants row.
                per_tier.setdefault(
                    tier_label(prio),
                    {
                        "priority": prio,
                        "grants": 0,
                        "avg_wait_ms": 0.0,
                        "max_wait_ms": 0.0,
                        "timeouts": count,
                    },
                )
            return {
                "name": self._name,
                "max_concurrency": self._max,
                "inflight": self._inflight,
                "queued": len(self._heap),
                "queued_by_tier": {tier_label(p): c for p, c in queued_by_tier.items()},
                "tiers": per_tier,
            }


class GatedChatClient:
    """Transparent :class:`ChatClient` proxy that gates generating calls.

    Wraps a real worker client + a shared :class:`LlmPriorityGate` + a
    fixed priority. The generating methods (``chat`` / ``chat_with_tools``
    / ``chat_json`` / ``chat_stream``) acquire the gate around the call;
    everything else (``update_runtime``, ``close``, ``get_context_length``,
    ``list_models``, ``base_url``, ``last_usage``, …) is forwarded
    straight through via ``__getattr__``.

    ``gate=None`` makes the proxy a pure pass-through (gate disabled).
    """

    def __init__(
        self,
        inner: Any,
        gate: LlmPriorityGate | None,
        priority: int,
        *,
        name: str = "",
        permit_generation=None,
    ) -> None:
        self._inner = inner
        self._gate = gate
        self._priority = int(priority)
        self._name = name or tier_label(priority)
        self._permit_generation = permit_generation
        self._target = (inner, gate, self._priority)
        self._routing_revision = 0

    def retarget(
        self,
        inner: Any,
        gate: LlmPriorityGate | None,
        priority: int | None = None,
    ) -> None:
        """Repoint this proxy at a new inner client / gate in place.

        Used on a route edit so the ~24 worker references that
        already hold this proxy object transparently follow the new
        worker-client topology without re-wiring every worker. The swap is
        a plain attribute write — any call already inside the gate keeps
        its captured locals.
        """
        self._inner = inner
        self._gate = gate
        if priority is not None:
            self._priority = int(priority)
        self._target = (inner, gate, self._priority)
        self._routing_revision += 1

    def bind_target(self) -> GatedChatClient:
        """Keep this call on one provider and its gate while the live route can change."""
        inner, gate, priority = self._target
        return GatedChatClient(inner, gate, priority, name=self._name,
                               permit_generation=self._permit_generation)

    @property
    def routing_revision(self):
        return self._routing_revision

    # ── gated generating calls ───────────────────────────────────────

    @contextmanager
    def _admitted(self):
        # One immutable target: retargeting cannot release a different gate or
        # send an already-admitted call to a different provider.
        inner, gate, priority = self._target
        scope = current_call_scope()
        if scope and scope.cancelled():
            raise LlmCallCancelled()
        if gate is None:
            self._check_generation(inner)
            if scope:
                scope.on_acquired()
            with self._destination_scope():
                yield inner
            return
        status = _reply_status.get() if self._name == "reply" else None
        reported_wait = False

        def report_wait():
            nonlocal reported_wait
            reported_wait = True
            status("Waiting for another local model call to finish…")

        contention = {"on_contended": report_wait} if status else {}
        queued = time.monotonic()
        if scope:
            scope.on_wait()
        try:
            waited = (
                gate.acquire(priority, timeout=scope.queue_timeout, cancelled=scope.cancelled,
                             **contention)
                if scope
                else gate.acquire(priority, **contention)
            )
        finally:
            if scope:
                scope.queue_seconds += time.monotonic() - queued
        if waited is None:
            raise LlmCallDeferred()
        started = time.monotonic()
        try:
            if reported_wait:
                status("AI is generating response...")
            if scope:
                if scope.cancelled():
                    raise LlmCallCancelled()
                scope.on_acquired()
            self._check_generation(inner)
            with self._destination_scope():
                yield inner
        finally:
            self._log_held(started, priority)
            gate.release(priority)

    def _check_generation(self, client):
        if self._permit_generation and not self._permit_generation(client):
            raise PermissionError("Confirm the worker destination in Settings → LLM routes.")

    def _destination_scope(self):
        from contextlib import nullcontext
        from app.llm.route_privacy import worker_destination

        return worker_destination() if self._permit_generation else nullcontext()

    def chat(self, *args: Any, **kwargs: Any) -> Any:
        with self._admitted() as inner:
            return inner.chat(*args, **kwargs)

    def chat_with_tools(self, *args: Any, **kwargs: Any) -> Any:
        with self._admitted() as inner:
            return inner.chat_with_tools(*args, **kwargs)

    def chat_json(self, *args: Any, **kwargs: Any) -> Any:
        with self._admitted() as inner:
            scope = current_call_scope()
            timeout = kwargs.get("timeout_seconds")
            if scope and isinstance(timeout, (int, float)):
                scope.request_deadline = time.monotonic() + timeout
            return inner.chat_json(*args, **kwargs)

    def chat_stream(self, *args: Any, **kwargs: Any) -> Generator[str, None, None]:
        with self._admitted() as inner:
            yield from inner.chat_stream(*args, **kwargs)

    def _log_held(self, t0: float, priority: int) -> None:
        held_ms = (time.monotonic() - t0) * 1000.0
        log.debug(
            "llm-gate held: tier=%d name=%s held_ms=%.1f",
            priority,
            self._name,
            held_ms,
        )

    # ── ungated passthrough (statically present so the proxy satisfies
    #    the runtime_checkable ChatClient protocol, whose 3.13 isinstance
    #    uses static attribute lookup and skips __getattr__) ───────────

    @property
    def base_url(self) -> Any:
        return self._inner.base_url

    @property
    def last_usage(self) -> Any:
        return self._inner.last_usage

    def list_models(self) -> Any:
        return self._inner.list_models()

    def get_context_length(self, model: str) -> Any:
        return self._inner.get_context_length(model)

    def update_runtime(self, *args: Any, **kwargs: Any) -> Any:
        fn = getattr(self._inner, "update_runtime", None)
        if callable(fn):
            return fn(*args, **kwargs)
        return None

    def close(self) -> Any:
        fn = getattr(self._inner, "close", None)
        if callable(fn):
            return fn()
        return None

    def __getattr__(self, item: str) -> Any:
        # Reached only for attrs not defined above (provider-specific
        # extras). Forward to the wrapped client.
        return getattr(self._inner, item)


__all__ = [
    "LlmPriorityGate",
    "GatedChatClient",
    "CONVERSATION_WORKER",
    "LIVE_POLICY",
    "MAINTENANCE_WORKER",
    "TASK",
    "TIER_NAMES",
    "llm_resource_key",
    "tier_from_name",
    "tier_label",
]
