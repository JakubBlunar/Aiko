"""Memory facade mixin for :class:`app.core.session.session_controller.SessionController`.

Houses the thin pass-through methods the UI / REST / MCP layers use to
read, create, edit, pin, and listen for changes on long-term memory
rows. The underlying storage is :class:`app.core.memory.memory_store.MemoryStore`;
this mixin just adapts the call sites that historically lived directly
on ``SessionController``.

State ownership (``self._memory_store``, ``self._memory_extractor``,
``self._embedder``, ``self._memory_listeners``,
``self._memory_updated_listeners``, ``self._settings``) lives in
``SessionController.__init__`` -- do not move it here.
"""
from __future__ import annotations

from app.core.session.memory_reads_mixin import MemoryReadsMixin

import json
import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any
from app.core.infra import timephrase


def _now_iso_for_conflict() -> str:
    return timephrase.utcnow().isoformat()


def _memory_field(memory: Any, name: str, default: Any = None) -> Any:
    """Read ``name`` off a memory that may be a ``Memory`` or its dict form.

    ``_notify_memory_added`` is called with both shapes: the turn path and
    the REST facade pass the object, while the knowledge / topic-digest /
    pre-thought / K1-goal workers pass ``mem.to_dict()``. The WS listener in
    ``app.web.server`` already accepts either, so the ambiguity is part of
    the contract rather than a caller bug -- consumers have to cope.
    """
    if isinstance(memory, dict):
        value = memory.get(name, default)
    else:
        value = getattr(memory, name, default)
    return default if value is None else value


if TYPE_CHECKING:  # pragma: no cover - import-cycle guard
    from app.core.memory.memory_extractor import MemoryExtractor
    from app.core.memory.memory_store import MemoryStore


log = logging.getLogger("app.session")


class MemoryFacadeMixin(MemoryReadsMixin):
    """Memory CRUD + listener surface, peeled out of ``SessionController``."""

    @property
    def memory_store(self) -> "MemoryStore | None":
        return self._memory_store

    @property
    def memory_extractor(self) -> "MemoryExtractor | None":
        return self._memory_extractor

    def list_memories(
        self,
        *,
        limit: int = 50,
        order: str = "recent",
        offset: int = 0,
        kind: str | None = None,
        tier: str | None = None,
        q: str | None = None,
    ) -> list[dict[str, Any]]:
        store = self._memory_store
        if store is None:
            return []
        # Tier is filtered inside the store (before the offset/limit slice)
        # so a paginated tier view stays consistent with
        # ``memory_count(tier=...)`` — filtering post-slice only caught the
        # rows of that tier that happened to land in the current page.
        # ``q`` is inside the store for exactly the same reason.
        tier_norm = tier.strip().lower() if tier else None
        if order == "top":
            mems = store.list_top(
                limit=limit, offset=offset, kind=kind, tier=tier_norm, q=q,
            )
        else:
            mems = store.list_recent(
                limit=limit, offset=offset, kind=kind, tier=tier_norm, q=q,
            )
        return [m.to_dict() for m in mems]

    def memory_count(
        self,
        kind: str | None = None,
        *,
        tier: str | None = None,
        q: str | None = None,
    ) -> int:
        store = self._memory_store
        if store is None:
            return 0
        return store.count_memories(kind=kind, tier=tier, q=q)

    # H9 — Aiko's diary. The journal-flavoured memory kinds that read as
    # first-person inner-life entries (as opposed to the factual /
    # relationship rows the Memory tab surfaces). ``reflection`` covers
    # both ReflectionWorker and DreamWorker output (the latter carries a
    # ``[dream] `` content prefix), plus knowledge-map ``[mindmap] ``
    # noticings — the render side strips those prefixes into badges.
    # ``pursuit_note`` (K85b) is here because it is the same thing a
    # diary entry is -- first person, about her own time -- and reading
    # the diary without them would hide the half of her inner life that
    # happened while he was away.
    # ``curiosity_finding`` is a separate research-note kind, with its
    # source metadata preserved; surfacing it does not verify its claims.
    DIARY_KINDS: tuple[str, ...] = (
        "diary", "reflection", "shared_moment", "open_question",
        "pursuit_note", "curiosity_finding",
    )

    def _diary_kinds(self, kind: str | None) -> list[str]:
        """Resolve the diary kind filter to a concrete allow-list.

        A blank / unrecognised ``kind`` falls back to the full journal
        set so ``GET /api/diary`` can never be used to pull non-journal
        rows (e.g. ``fact``) through this surface.
        """
        norm = (kind or "").strip().lower()
        if norm and norm in self.DIARY_KINDS:
            return [norm]
        return list(self.DIARY_KINDS)

    def _diary_rows(
        self, kind: str | None, q: str | None,
        start_at: datetime | None, end_at: datetime | None,
    ) -> list[Any]:
        store = self._memory_store
        if store is None:
            return []
        rows = store.iter_by_kinds(self._diary_kinds(kind))
        query = (q or "").strip().casefold()
        if query:
            rows = [row for row in rows if query in row.content.casefold()]
        if start_at or end_at:
            rows = [row for row in rows if (stamp := timephrase.parse_iso(row.created_at))
                    and (start_at is None or stamp >= start_at)
                    and (end_at is None or stamp < end_at)]
        return rows

    def list_diary(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        kind: str | None = None,
        q: str | None = None,
        start_at: datetime | None = None, end_at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Return journal-flavoured memories newest-first (H9 diary view).

        Read-only surfacing of the inner-life kinds; no editing, no
        dedupe, no extraction. Content prefixes (``[dream] `` /
        ``[mindmap] ``) are left on the row — the frontend strips them
        into badges so the functional discriminator survives for RAG /
        turning-over while the diary reads clean. ``q`` is a literal,
        case-insensitive content substring, applied before pagination.
        """
        mems = self._diary_rows(kind, q, start_at, end_at)
        mems.sort(key=lambda m: m.created_at, reverse=True)
        start = max(0, int(offset))
        stop = start + max(1, int(limit))
        return [m.to_dict() for m in mems[start:stop]]

    def diary_count(
        self, *, kind: str | None = None, q: str | None = None,
        start_at: datetime | None = None, end_at: datetime | None = None,
    ) -> int:
        """Total journal-flavoured memories matching the diary filter."""
        return len(self._diary_rows(kind, q, start_at, end_at))

    def memory_cap(self) -> int:
        """Return the current ``memory.max_memories`` cap (UI hint).

        ``0`` means uncapped, which the memory list renders by omitting
        the "cap N" suffix rather than by printing a ceiling that will
        never be reached.
        """
        return int(getattr(self._settings.memory, "max_memories", 0))

    def delete_memory(self, memory_id: int) -> bool:
        if self._memory_store is None:
            return False
        return self._memory_store.delete(int(memory_id))

    def update_memory(
        self,
        memory_id: int,
        *,
        content: str | None = None,
        kind: str | None = None,
        salience: float | None = None,
        tier: str | None = None,
        confidence: float | None = None,
    ) -> dict[str, Any] | None:
        """Patch fields on a memory and notify listeners.

        Re-embeds the row when ``content`` is provided so retrieval picks up
        the edit on the next turn. Returns the new ``to_dict()`` snapshot,
        or ``None`` when the row doesn't exist or the embedder is offline
        and content was changed.
        """
        store = self._memory_store
        if store is None:
            return None
        new_embedding = None
        if content is not None and self._embedder is not None:
            try:
                new_embedding = self._embedder.embed(str(content))
            except Exception:
                log.warning(
                    "memory update: re-embedding failed for id=%s",
                    memory_id,
                    exc_info=True,
                )
                # Refuse to silently keep the stale embedding -- the editor
                # surfaces a real error and the user can retry.
                return None
        updated = store.update(
            int(memory_id),
            content=content,
            kind=kind,
            salience=salience,
            embedding=new_embedding,
            tier=tier,
            confidence=confidence,
            provenance="stated" if content is not None else None,
        )
        if updated is None:
            return None
        snapshot = updated.to_dict()
        self._notify_memory_updated(snapshot)
        return snapshot

    def add_memory(
        self,
        content: str,
        *,
        kind: str = "fact",
        salience: float = 0.6,
        tier: str = "long_term",
        confidence: float | None = None,
    ) -> dict[str, Any] | None:
        """Manually insert a memory through the editor surface.

        Mirrors the dedupe semantics of :meth:`MemoryStore.add` -- if the new
        row collapses into an existing near-duplicate, the existing memory's
        salience is bumped and we return its snapshot under the
        ``"deduped_into"`` key so the UI can toast "merged into memory #N".
        Returns ``None`` when the embedder is offline or content is empty.

        ``tier`` defaults to ``long_term`` (manual additions are
        user-confirmed). Pass ``"scratchpad"`` from the UI to test the
        probationary lane manually.

        ``confidence`` defaults to ``1.0`` for manual creates (the user
        explicitly anchored the row in the editor — strongest signal
        we have). Pass an explicit value to override.
        """
        store = self._memory_store
        if store is None or self._embedder is None:
            return None
        cleaned = (content or "").strip()
        if len(cleaned) < 4:
            return None
        try:
            embedding = self._embedder.embed(cleaned)
        except Exception:
            log.warning("memory add: embed failed", exc_info=True)
            return None
        before_ids = set()
        try:
            before_ids = {m.id for m in store.list_recent(limit=store.count() or 1)}
        except Exception:
            before_ids = set()
        memory = store.add(
            cleaned,
            kind,
            embedding,
            salience=salience,
            tier=tier,
            confidence=1.0 if confidence is None else float(confidence),
            # F16 (v30): a manual editor / MCP add is the user explicitly
            # anchoring the row himself -- testimony, not something Aiko
            # inferred, so it never renders the ``(inferred)`` hedge.
            provenance="stated",
        )
        if memory is None:
            # Dedupe path: find which existing row absorbed this one. We
            # search by content equality because cosine dedupe doesn't
            # surface the matched id directly.
            existing = next(
                (m for m in store.list_recent(limit=store.count() or 1)
                 if m.content == cleaned),
                None,
            )
            if existing is None:
                return None
            return {"deduped_into": existing.to_dict()}
        snapshot = memory.to_dict()
        # Reuse the existing memory_added pipeline so other listeners (the
        # WS hub, in particular) emit the same shape they already do for
        # extractor-driven inserts.
        if memory.id not in before_ids:
            self._notify_memory_added(memory)
        return {"memory": snapshot}

    def set_memory_pinned(
        self,
        memory_id: int,
        pinned: bool,
    ) -> dict[str, Any] | None:
        store = self._memory_store
        if store is None:
            return None
        updated = store.set_pinned(int(memory_id), bool(pinned))
        if updated is None:
            return None
        snapshot = updated.to_dict()
        self._notify_memory_updated(snapshot)
        return snapshot

    def add_memory_listener(self, callback: Callable[[Any], None]) -> None:
        if callback and callback not in self._memory_listeners:
            self._memory_listeners.append(callback)

    def add_memory_updated_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_memory_updated_listeners", None)
        if listeners is None:
            listeners = []
            self._memory_updated_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    # K2 personality backlog: belief CRUD listener hooks ─────────────
    # The web layer subscribes to these so the Beliefs sub-tab can
    # broadcast belief_added / belief_updated / belief_deleted over
    # WebSocket without polling.

    def add_belief_added_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_belief_added_listeners", None)
        if listeners is None:
            listeners = []
            self._belief_added_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    def add_belief_updated_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_belief_updated_listeners", None)
        if listeners is None:
            listeners = []
            self._belief_updated_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    def add_belief_deleted_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_belief_deleted_listeners", None)
        if listeners is None:
            listeners = []
            self._belief_deleted_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    def _notify_belief_added(self, payload: dict[str, Any]) -> None:
        listeners = getattr(self, "_belief_added_listeners", None) or []
        for listener in list(listeners):
            try:
                listener(payload)
            except Exception:
                log.debug("belief added listener raised", exc_info=True)

    def _notify_belief_updated(self, payload: dict[str, Any]) -> None:
        listeners = getattr(self, "_belief_updated_listeners", None) or []
        for listener in list(listeners):
            try:
                listener(payload)
            except Exception:
                log.debug("belief updated listener raised", exc_info=True)

    def _notify_belief_deleted(self, payload: dict[str, Any]) -> None:
        listeners = getattr(self, "_belief_deleted_listeners", None) or []
        for listener in list(listeners):
            try:
                listener(payload)
            except Exception:
                log.debug("belief deleted listener raised", exc_info=True)

    def _notify_memory_added(self, memory: Any) -> None:
        concept_store = getattr(self, "_concept_store", None)
        if concept_store is not None:
            metadata = _memory_field(memory, "metadata", None) or {}
            for name in ("follow_through", "contextual_relation"):
                receipt = metadata.get(name)
                if isinstance(receipt, dict) and type(receipt.get("prior_memory_id")) is int:
                    try:
                        concept_store.reconsider_memory_dependents(receipt["prior_memory_id"])
                    except Exception:
                        log.debug("concept review scheduling failed for new memory", exc_info=True)
        for listener in list(self._memory_listeners):
            try:
                listener(memory)
            except Exception:
                log.debug("memory listener raised", exc_info=True)
        # F1: opportunistic fact-check enqueue. Cheap (regex over a
        # short content string) and absorbing failure here keeps the
        # ordinary memory-write path safe.
        queue = getattr(self, "_fact_check_queue", None)
        if queue is None:
            return
        try:
            self._maybe_enqueue_claims(memory)
        except Exception:
            log.debug("fact-check enqueue failed", exc_info=True)

    def _maybe_enqueue_claims(self, memory: Any) -> None:
        """Pull claims out of ``memory.content`` (or its gap question)
        and append to the fact-check queue.

        The privacy gate (:mod:`app.core.memory.fact_check_privacy`) runs
        before anything is queued so personal memories never leak to
        the outbound search path. Knowledge-gap questions still go
        through the gate too — most gap questions are public-facing,
        but a question like "what's Jacob's birthday" should not be
        sent to DuckDuckGo.
        """
        queue = getattr(self, "_fact_check_queue", None)
        if queue is None or memory is None:
            return
        memory_id = _memory_field(memory, "id")
        if memory_id is None:
            return

        from app.core.memory.fact_check_privacy import (
            classify_memory_for_fact_check,
            scrub_claim_for_search,
            web_safe_probe,
        )

        user_names = self._fact_check_user_names()
        assistant_name = self._fact_check_assistant_name()
        from app.core.memory.fact_check_queue import claim_revision

        kind = str(_memory_field(memory, "kind", "")).lower()
        revision = claim_revision(memory)
        meta = _memory_field(memory, "metadata", {}) or {}
        urgent = bool((meta.get("flags") or {}).get("conflict")
                      or _memory_field(memory, "relevance_until")
                      or _memory_field(memory, "last_used_at"))
        if kind == "knowledge_gap":
            meta = _memory_field(memory, "metadata", None) or {}
            question = (
                str(meta.get("question") or "").strip()
                if isinstance(meta, dict)
                else ""
            )
            if not question:
                question = str(_memory_field(memory, "content", "")).strip()
            if not question:
                return
            # Knowledge gaps run through the *claim* gate (not the memory
            # classifier) because the kind itself isn't personal — the
            # question is. If the question can't be published the gap
            # simply doesn't get a queue entry; the user can still resolve
            # it manually. The raw question is what gets stored, so this
            # is a gate, not a rewrite.
            if not scrub_claim_for_search(
                question, user_names=user_names, assistant_name=assistant_name, require_intact=True,
            ) and not web_safe_probe(
                question,
                user_names=user_names,
                assistant_name=assistant_name,
            ):
                # The privacy module already logged the reason at INFO;
                # we add the enqueue-side context so the audit trail
                # threads from "memory written" -> "privacy refused".
                log.info(
                    "fact-check enqueue skip: knowledge_gap memory_id=%s "
                    "refused by privacy gate",
                    memory_id,
                )
                return
            queue.enqueue(
                memory_id=int(memory_id),
                claim_text=question,
                claim_kind="knowledge_gap", revision=revision,
            )
            log.info(
                "fact-check enqueued: kind=knowledge_gap memory_id=%s",
                memory_id,
            )
            return

        content = str(_memory_field(memory, "content", "")).strip()
        if not content:
            return

        decision = classify_memory_for_fact_check(
            kind=kind,
            content=content,
            user_names=user_names,
            assistant_name=assistant_name,
        )
        if decision.personal and (kind not in {"fact", "knowledge"} or decision.reason not in {
            "first_person_pronoun", "user_name", "assistant_name", "phone",
        }):
            return

        from app.core.memory.claim_extractor import find_claims

        enqueued = 0
        skipped = 0
        sentences = set()
        for claim in find_claims(content):
            if claim.sentence in sentences:
                continue
            if decision.personal and claim.sentence.lower().startswith((
                "he ", "she ", "they ", "it ", "his ", "her ", "their ", "this ", "that ",
            )):
                continue
            # Belt-and-braces: even after the memory cleared the
            # classifier, individual claim spans (especially
            # proper_noun) can still be personal. Re-check each span and
            # drop the ones the gate refuses. The span is queued verbatim
            # (the search-time path does its own scrubbing), so this only
            # needs the yes/no answer.
            if not scrub_claim_for_search(
                claim.sentence, user_names=user_names, assistant_name=assistant_name,
                require_intact=True,
            ):
                skipped += 1
                continue
            queue.enqueue(
                memory_id=int(memory_id),
                claim_text=claim.text,
                claim_kind=claim.kind,
                claim_sentence=claim.sentence, revision=revision,
                partial=claim.sentence != content, urgent=urgent,
            )
            sentences.add(claim.sentence)
            enqueued += 1
        if enqueued or skipped:
            log.info(
                "fact-check enqueue done: memory_id=%s kind=%s enqueued=%d "
                "skipped_by_scrub=%d",
                memory_id,
                kind,
                enqueued,
                skipped,
            )

    def _fact_check_user_names(self) -> list[str]:
        """User name + any user-aware aliases the worker should scrub."""
        out: list[str] = []
        try:
            name = self.user_display_name  # property on SessionController
            if isinstance(name, str) and name.strip():
                out.append(name.strip())
        except Exception:
            pass
        # Fall back to ``settings.assistant.user_display_name`` so the
        # mixin still works in tests that don't expose the property.
        try:
            settings_obj = getattr(self, "_settings", None)
            assistant_cfg = getattr(settings_obj, "assistant", None)
            cfg_name = getattr(assistant_cfg, "user_display_name", "") or ""
            if isinstance(cfg_name, str) and cfg_name.strip():
                out.append(cfg_name.strip())
        except Exception:
            pass
        # Dedupe while preserving order.
        seen: set[str] = set()
        deduped: list[str] = []
        for n in out:
            key = n.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(n)
        return deduped

    def _fact_check_assistant_name(self) -> str | None:
        try:
            settings_obj = getattr(self, "_settings", None)
            assistant_cfg = getattr(settings_obj, "assistant", None)
            name = getattr(assistant_cfg, "name", "") or ""
            return name.strip() or None
        except Exception:
            return None

    def _fact_reversal_was_surfaced(self, memory_id: int) -> bool:
        """F14 gate: did Aiko ever surface this memory to the user?

        Late-bound read of the L37 surfacing ledger so the F1 fact-checker
        never arms a reversal cue for a claim she quietly fixed before it
        ever left her lips. Lifetime window -- a reversal is worth owning
        however long ago the claim was said. Fails closed (no ledger, any
        error -> no cue).
        """
        store = getattr(self, "_surfacing_outcome_store", None)
        if store is None:
            return False
        try:
            mid = int(memory_id or 0)
            if mid <= 0:
                return False
            stats = store.stats_for("memory", [mid], window_days=None)
            entry = stats.get(mid)
            return bool(entry is not None and entry.surfaced > 0)
        except Exception:
            return False

    def _notify_memory_updated(self, snapshot: dict[str, Any]) -> None:
        listeners = getattr(self, "_memory_updated_listeners", None) or []
        for listener in list(listeners):
            try:
                listener(snapshot)
            except Exception:
                log.debug("memory updated listener raised", exc_info=True)

    # ── Knowledge gaps (F2 personality backlog) ──────────────────────

    def list_knowledge_gaps(
        self,
        *,
        include_resolved: bool = False,
    ) -> list[dict[str, Any]]:
        """Return ``knowledge_gap`` rows for the Memory tab panel."""
        store = getattr(self, "_knowledge_gap_store", None)
        if store is None:
            return []
        try:
            rows = store.list_all(include_resolved=include_resolved)
        except Exception:
            log.debug("knowledge gap list failed", exc_info=True)
            return []
        return [m.to_dict() for m in rows]

    def delete_knowledge_gap(self, gap_id: int) -> bool:
        store = getattr(self, "_knowledge_gap_store", None)
        if store is None:
            return False
        ok = store.delete(int(gap_id))
        if ok:
            self._notify_knowledge_gap({"deleted_gap_id": int(gap_id)})
        return ok

    def resolve_knowledge_gap(
        self,
        gap_id: int,
        *,
        answer: str | None = None,
    ) -> dict[str, Any] | None:
        """Save a contextual manual answer, or deliberately dismiss a gap."""
        from app.core.memory.manual_gap_answer import answer_payload, gap_revision

        store = getattr(self, "_knowledge_gap_store", None)
        memory_store = getattr(self, "_memory_store", None)
        embedder = getattr(self, "_embedder", None)
        if store is None or memory_store is None:
            return None
        gap = memory_store.get(int(gap_id))
        if gap is None or gap.kind != "knowledge_gap":
            return None
        if (gap.metadata or {}).get("resolved_at"):
            return gap.to_dict()
        cleaned = (answer or "").strip()
        answer_memory_id: int | None = None
        if cleaned:
            if embedder is None:
                raise RuntimeError("The answer could not be saved; the question remains open.")
            payload = answer_payload(gap, cleaned, timephrase.utcnow())
            before = gap_revision(gap)
            try:
                emb = embedder.embed(payload["content"])
            except Exception as exc:
                raise RuntimeError(
                    "The answer could not be saved; the question remains open."
                ) from exc
            current = memory_store.get(int(gap_id))
            if (current is None or gap_revision(current) != before
                    or (current.metadata or {}).get("resolved_at")):
                raise RuntimeError("The question changed while saving. Refresh and try again.")
            try:
                mem = memory_store.add(
                    **payload, kind="fact", embedding=emb, salience=0.7, confidence=0.85,
                    tier="long_term", skip_dedupe=True,
                    source_session=getattr(self, "session_key", None),
                )
            except Exception as exc:
                raise RuntimeError(
                    "The answer could not be saved; the question remains open."
                ) from exc
            if mem is None:
                raise RuntimeError("The answer could not be saved; the question remains open.")
            answer_memory_id = int(mem.id)
            self._notify_memory_added(mem)
        ok = store.mark_resolved(
            int(gap_id), answer_memory_id=answer_memory_id,
            resolved_by="manual_answer" if cleaned else "manual_dismissal",
        )
        if not ok:
            raise RuntimeError("The question could not be closed. Refresh and try again.")
        # Re-fetch the resolved gap snapshot for the response payload.
        try:
            gap = memory_store.get(int(gap_id))
        except Exception:
            gap = None
        snapshot = gap.to_dict() if gap is not None else None
        if snapshot is not None:
            self._notify_knowledge_gap({"gap": snapshot})
        return snapshot

    # ── Fact-checker status (F1 personality backlog) ─────────────────

    def fact_checker_status(self) -> dict[str, Any]:
        """Return a snapshot for the Memory tab footer.

        Shape::

            {
              "enabled": bool,
              "pending": int,            # claims awaiting verification
              "queue_total": int,        # alias for ``pending``
              "last_verified_at": str|None,
              "hour_used": int,
              "hour_cap": int,
              "day_used": int,
              "day_cap": int
            }

        Pulls counters from the persisted :class:`FactCheckRateLimiter`
        and the claim queue. When the worker is disabled (or the
        web-search tool isn't available) the counts still render so
        the user can see what *would* be processed.
        """
        agent_settings = getattr(self, "_settings", None)
        agent = getattr(agent_settings, "agent", None) if agent_settings else None
        enabled = bool(getattr(agent, "fact_checker_enabled", False)) if agent else False
        queue = getattr(self, "_fact_check_queue", None)
        pending = 0
        if queue is not None:
            try:
                pending = len(queue.peek_all())
            except Exception:
                pending = 0
        limiter = getattr(self, "_fact_check_rate_limiter", None)
        if limiter is not None:
            try:
                buckets = limiter.snapshot()
            except Exception:
                buckets = {
                    "hour_used": 0,
                    "hour_cap": int(getattr(agent, "fact_checker_per_hour_cap", 10)),
                    "day_used": 0,
                    "day_cap": int(getattr(agent, "fact_checker_per_day_cap", 50)),
                }
        else:
            buckets = {
                "hour_used": 0,
                "hour_cap": int(getattr(agent, "fact_checker_per_hour_cap", 10)),
                "day_used": 0,
                "day_cap": int(getattr(agent, "fact_checker_per_day_cap", 50)),
            }
        last_verified_at: str | None = None
        memory_store = getattr(self, "_memory_store", None)
        if memory_store is not None:
            try:
                last_verified_at = self._last_verified_at_from_store(memory_store)
            except Exception:
                last_verified_at = None
        return {
            "enabled": enabled,
            "pending": int(pending),
            "queue_total": int(pending),
            "last_verified_at": last_verified_at,
            **buckets,
        }

    @staticmethod
    def _last_verified_at_from_store(memory_store: Any) -> str | None:
        """Return the most recent ``metadata.last_verified_at`` ISO string.

        Walks the mirror once (cheap; in-memory) and picks the max
        timestamp. Returns ``None`` when no memory has been verified
        yet (typical right after F1 ships).
        """
        latest: str | None = None
        try:
            mirror = getattr(memory_store, "_mirror", None) or {}
            items = list(mirror.values()) if hasattr(mirror, "values") else list(mirror)
        except Exception:
            items = []
        for mem in items:
            metadata = getattr(mem, "metadata", None) or {}
            stamp = metadata.get("last_verified_at") if isinstance(metadata, dict) else None
            if isinstance(stamp, str) and (latest is None or stamp > latest):
                latest = stamp
        return latest

    # ── Memory conflicts (F5 personality backlog) ────────────────────

    def list_memory_conflicts(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
        include_recently_resolved: bool = True,
    ) -> dict[str, Any]:
        """Return open conflicts plus a recently-auto-resolved tail.

        Shape::

            {
              "open": [pair_dict, ...],
              "recently_auto_resolved": [pair_dict, ...],  # if asked
              "counts": {"open": int, "auto_resolved": int, ...}
            }

        ``pair_dict`` includes the two memory snapshots inline so the
        UI can render the side-by-side card without a second round
        trip. Returns empty lists when the store hasn't booted (e.g.
        the worker / config is disabled).
        """
        store = getattr(self, "_memory_conflict_store", None)
        memory_store = getattr(self, "_memory_store", None)
        if store is None or memory_store is None:
            return {
                "open": [],
                "recently_auto_resolved": [],
                "counts": {
                    "open": 0,
                    "auto_resolved": 0,
                    "user_resolved": 0,
                    "dismissed": 0,
                },
            }

        def _to_payload(pair: Any) -> dict[str, Any] | None:
            try:
                mem_a = memory_store.get(int(pair.memory_a_id))
                mem_b = memory_store.get(int(pair.memory_b_id))
            except Exception:
                mem_a = None
                mem_b = None
            return {
                "id": int(pair.id),
                "memory_a_id": int(pair.memory_a_id),
                "memory_b_id": int(pair.memory_b_id),
                "memory_a": mem_a.to_dict() if mem_a is not None else None,
                "memory_b": mem_b.to_dict() if mem_b is not None else None,
                "similarity": float(pair.similarity),
                "confidence_delta": float(pair.confidence_delta),
                "heuristic_label": str(pair.heuristic_label),
                "heuristic_signals": list(pair.heuristic_signals),
                "llm_verdict": pair.llm_verdict,
                "llm_reason": pair.llm_reason,
                "status": str(pair.status),
                "winner_id": pair.winner_id,
                "loser_id": pair.loser_id,
                "resolution_action": pair.resolution_action,
                "flagged_by": str(pair.flagged_by),
                "detected_at": str(pair.detected_at),
                "resolved_at": pair.resolved_at,
            }

        try:
            if status is None:
                open_pairs = store.list_open(limit=limit, offset=offset)
            else:
                open_pairs = store.list_recent(
                    limit=limit, offset=offset, status=status,
                )
        except Exception:
            log.debug("memory conflicts list failed", exc_info=True)
            open_pairs = []

        recently_resolved: list[dict[str, Any]] = []
        if include_recently_resolved and status is None:
            try:
                rr = store.list_recently_auto_resolved(limit=10)
                recently_resolved = [
                    p for p in (_to_payload(x) for x in rr) if p is not None
                ]
            except Exception:
                log.debug(
                    "memory conflicts recent list failed", exc_info=True,
                )

        try:
            counts = store.count_by_status()
        except Exception:
            counts = {
                "open": 0,
                "auto_resolved": 0,
                "user_resolved": 0,
                "dismissed": 0,
            }

        open_payload = [
            p for p in (_to_payload(x) for x in open_pairs) if p is not None
        ]
        return {
            "open": open_payload,
            "recently_auto_resolved": recently_resolved,
            "counts": counts,
        }

    def topic_graph_snapshot(self) -> dict[str, Any]:
        """K9: serialise the topic-cluster graph for the browser surface.

        Backs ``GET /api/topic-graph`` + the ``get_topic_graph`` MCP
        tool. Delegates to the pure
        :func:`app.core.conversation.topic_graph.build_topic_graph_snapshot`
        helper, which returns an empty-but-valid shape (``enabled=False``)
        when the graph is disabled / failed to init or the memory store
        is absent. Best-effort: any failure collapses to the same
        disabled shape rather than raising into the request handler.
        """
        topic_graph = getattr(self, "_topic_graph", None)
        memory_store = getattr(self, "_memory_store", None)
        try:
            from app.core.conversation.topic_graph import (
                build_topic_graph_snapshot,
            )

            return build_topic_graph_snapshot(topic_graph, memory_store)
        except Exception:
            log.debug("topic graph snapshot failed", exc_info=True)
            return {
                "enabled": False,
                "total_memories": 0,
                "total_clusters": 0,
                "clustered_memories": 0,
                "similarity": 0.0,
                "min_cluster_size": 0,
                "filter_threshold": 0.0,
                "clusters": [],
            }

    # ── concepts (L1/L2 debug surface) ───────────────────────────────────

    def concept_synthesis_diagnostics(self) -> dict[str, Any]:
        """Content-free evidence routing and bounded reconsideration outcomes."""
        worker = getattr(self, "_concept_synthesis_worker", None)
        if worker is None:
            return {"enabled": False}
        return {"enabled": True, **worker.synthesis_diagnostics()}

    def concepts_snapshot(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        status: str | None = None,
        subject: str | None = None,
        kind: str | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        """Serialise one page of the higher-order concept layer.

        Backs ``GET /api/concepts`` (and mirrors the data the
        ``get_concepts_state`` MCP tool exposes). Delegates to the pure
        :func:`app.core.concepts.concept_snapshot.build_concepts_snapshot`
        helper, which returns an empty ``enabled=False`` shape when the
        concept store is absent (``agent.concepts_enabled`` off or init
        failed). Best-effort: any failure collapses to that same disabled
        shape rather than raising into the request handler.

        Paging matters here: the snapshot never truncates text, so a
        mature graph is megabytes of resolved evidence. Callers that mean
        "the whole graph" pass no ``limit``; everything user-facing pages.
        """
        store = getattr(self, "_concept_store", None)
        memory_store = getattr(self, "_memory_store", None)
        topic_graph = getattr(self, "_topic_graph", None)
        try:
            from app.core.concepts.concept_snapshot import (
                build_concepts_snapshot,
            )

            chat_db = getattr(self, "_chat_db", None)
            return build_concepts_snapshot(
                store,
                memory_store,
                topic_graph,
                limit=limit,
                offset=offset,
                status=status,
                subject=subject,
                kind=kind,
                q=q,
                # L32: enables the derived importance axis on each row. It
                # needs the cluster-affect maps, which live in ``kv_meta``.
                kv_get=(
                    chat_db.kv_get if chat_db is not None else None
                ),
            )
        except Exception:
            log.debug("concepts snapshot failed", exc_info=True)
            return {
                "enabled": False,
                "total": 0,
                "matched": 0,
                "offset": 0,
                "limit": 0,
                "counts": {"by_status": {}, "by_subject": {}},
                "concepts": [],
            }

    def concept_importance_context(self, concepts: "list[Any]"):
        """L32: an :class:`ImportanceContext` covering ``concepts``.

        The public seam for anything that wants to rank by *stakes* rather
        than confidence, outside the turn-relevant scorer that builds its
        own. Three bounded reads, none per-concept: the two cluster-affect
        kv maps, the member -> cluster bridge off the topic graph, and one
        bulk query for the candidates' cluster evidence.

        Returns ``None`` when the concept layer is off or any read fails --
        importance is derived, so its absence is a missing lens rather
        than missing data, and every caller is expected to carry on.
        """
        store = getattr(self, "_concept_store", None)
        chat_db = getattr(self, "_chat_db", None)
        if store is None or chat_db is None or not concepts:
            return None
        try:
            from app.core.concepts.concept_snapshot import (
                importance_context_for,
            )

            return importance_context_for(
                store.cluster_evidence_for(
                    [c.concept_id for c in concepts]
                ),
                getattr(self, "_topic_graph", None),
                chat_db.kv_get,
            )
        except Exception:
            log.debug("concept importance context failed", exc_info=True)
            return None

    def concept_quality(self) -> dict[str, Any]:
        """L22 quality scoreboard for the concept layer.

        Backs ``GET /api/concepts/quality`` and the ``get_concept_quality``
        MCP tool. Where :meth:`concepts_snapshot` lists what Aiko believes,
        this measures whether the *layer* is healthy: production vs.
        pruning rates, confidence and evidence distributions, paraphrase
        twins under the dedupe bar, per-kind label-template concentration,
        and the spurious-concept signals.

        Read-only and advisory -- nothing here demotes or deletes; the L3
        lifecycle worker stays the single writer. Thresholds come from the
        live settings so the report always measures against what is
        actually running. Best-effort, collapsing to the disabled shape.
        """
        store = getattr(self, "_concept_store", None)
        memory_store = getattr(self, "_memory_store", None)
        topic_graph = getattr(self, "_topic_graph", None)
        event_store = getattr(self, "_concept_event_store", None)
        try:
            from app.core.concepts.concept_quality import QualityThresholds
            from app.core.concepts.concept_snapshot import (
                build_concept_quality,
            )
            from app.core.concepts.concept_synthesis_worker import _DEDUPE_COS

            memory_settings = getattr(self, "_memory_settings", None)

            def _setting(name: str, default: float) -> float:
                return float(getattr(memory_settings, name, default))

            thresholds = QualityThresholds(
                promote_min_sources=int(
                    _setting("concept_promote_min_sources", 2)
                ),
                dedupe_cos=float(_DEDUPE_COS),
                dormant_confidence_floor=_setting(
                    "concept_dormant_confidence_floor", 0.35
                ),
                confidence_halflife_days=_setting(
                    "concept_confidence_halflife_days", 7.5
                ),
            )
            chat_db = getattr(self, "_chat_db", None)
            return build_concept_quality(
                store,
                memory_store,
                topic_graph,
                event_store,
                thresholds=thresholds,
                kv_get=(chat_db.kv_get if chat_db is not None else None),
            )
        except Exception:
            log.debug("concept quality report failed", exc_info=True)
            try:
                from app.core.concepts.concept_quality import (
                    disabled_quality_report,
                )

                return disabled_quality_report()
            except Exception:
                return {"enabled": False}

    def delete_concept(self, concept_id: int) -> int:
        """Delete a single concept (and its edges) -- never any memories.

        Delegates to :meth:`ConceptStore.delete`, which removes only the
        ``concepts`` row + the ``concept_edges`` touching it. Evidence
        edges are ``memory -> concept``, so the memory is left untouched.
        Returns 1 if the concept existed, else 0.

        Also releases any L30 hypothesis linked to it. A linked row is
        deliberately invisible everywhere -- it would otherwise keep
        pointing at a dead id, unreachable and holding a slot against
        ``hypothesis_max_open`` for good. See
        :meth:`HypothesisStore.unlink_concept`.
        """
        store = getattr(self, "_concept_store", None)
        if store is None:
            return 0
        if store.get(int(concept_id)) is None:
            return 0
        store.delete(int(concept_id))
        hypotheses = getattr(self, "_hypothesis_store", None)
        if hypotheses is not None:
            try:
                hypotheses.unlink_concept(int(concept_id))
            except Exception:
                log.debug("hypothesis unlink after delete failed", exc_info=True)
        return 1

    def concept_timeline(
        self,
        *,
        limit: int = 200,
        subject: str | None = None,
        event_type: str | None = None,
        before_id: int | None = None,
        concept_id: int | None = None,
    ) -> dict[str, Any]:
        """Serialise the concept discovery timeline for the browser.

        Backs ``GET /api/concepts/timeline`` -- an append-only feed of
        Aiko's "aha!" moments (see
        :class:`app.core.concepts.concept_event_store.ConceptEventStore`),
        newest first, paged backwards via ``before_id``. Passing
        ``concept_id`` narrows the feed to one belief's own history, which
        is the L17a trajectory read seen from the browser. Returns an empty
        ``enabled=False`` shape when the event store is absent so callers
        never special-case the disabled path; best-effort otherwise.
        """
        store = getattr(self, "_concept_event_store", None)
        if store is None:
            return {"enabled": False, "total": 0, "events": []}
        try:
            events = store.list(
                limit=limit,
                subject=subject,
                event_type=event_type,
                before_id=before_id,
                concept_id=concept_id,
            )
            return {
                "enabled": True,
                "total": store.count(),
                "events": [
                    {
                        "id": e.event_id,
                        "concept_id": e.concept_id,
                        "event_type": e.event_type,
                        "kind": e.kind,
                        "subject": e.subject,
                        "label": e.label,
                        "confidence": float(e.confidence),
                        "novelty": float(e.novelty),
                        "evidence_count": int(e.evidence_count),
                        "distinct_source_count": int(e.distinct_source_count),
                        "source_kinds": e.source_kinds,
                        "reason": e.reason,
                        "created_at": e.created_at,
                    }
                    for e in events
                ],
            }
        except Exception:
            log.debug("concept timeline failed", exc_info=True)
            return {"enabled": False, "total": 0, "events": []}

    # ── L17e: history of thought (how a belief evolved) ──────────────────

    def concept_learning_events(
        self,
        *,
        limit: int = 100,
        subject: str | None = None,
        shape: str | None = None,
        concept_id: int | None = None,
        min_salience: float | None = None,
        before_id: int | None = None,
    ) -> dict[str, Any]:
        """The L17c learning feed -- what changed about a belief, and why.

        Backs ``GET /api/concepts/learning``. Distinct from
        :meth:`concept_timeline`, which is the raw lifecycle log: this is
        the far rarer causal record the L17b classifier judged to be real
        evolution. Newest first, paged backwards via ``before_id``.
        Returns the ``enabled=False`` shape when the store is absent.
        """
        store = getattr(self, "_concept_learning_store", None)
        if store is None:
            return {"enabled": False, "total": 0, "counts": {}, "events": []}
        try:
            events = store.list(
                limit=limit,
                subject=subject,
                shape=shape,
                concept_id=concept_id,
                min_salience=min_salience,
                before_id=before_id,
            )
            return {
                "enabled": True,
                "total": store.count(),
                "counts": store.counts_by_shape(),
                "events": [e.as_dict() for e in events],
            }
        except Exception:
            log.debug("concept learning feed failed", exc_info=True)
            return {"enabled": False, "total": 0, "counts": {}, "events": []}

    def concept_evidence_independence(self, concept_id: int) -> dict[str, Any]:
        """On-demand L49 counts; no raw text, model calls or lifecycle writes."""
        from app.core.concepts.concept_view import ConceptView, concept_view_from

        view = concept_view_from(self) or ConceptView(None)
        return view.evidence_independence(int(concept_id))

    def concept_provenance(self, concept_id: int) -> dict[str, Any]:
        """Everything known about how one belief got to where it is.

        Backs ``GET /api/concepts/{id}/provenance`` -- the history-of-
        thought drill-down. Joins four things the UI would otherwise have
        to stitch together itself: the learning events on either endpoint,
        the raw lifecycle trajectory, every wording the belief has worn,
        and the alias chain that keeps it reachable after a merge.

        Deliberately survives a deleted or merged-away concept: the alias
        map resolves the id, and the snapshots in the learning events stay
        readable even when nothing is left in ``concepts`` to point at.
        """
        learning = getattr(self, "_concept_learning_store", None)
        events = getattr(self, "_concept_event_store", None)
        store = getattr(self, "_concept_store", None)
        if learning is None:
            return {"enabled": False, "concept_id": int(concept_id)}
        from app.core.concepts.generalization_reviews import last_premise_reviews
        from app.core.concepts.proposers.self_patterns import meta_subtype

        cid = int(concept_id)
        db = getattr(self, "_chat_db", None)
        try:
            resolved = learning.resolve_alias(cid)
            concept = store.get(resolved) if store is not None else None
            lifecycle = (
                events.drift_window(resolved, anchor=40, recent=80)
                if events is not None else []
            )
            # Every wording this belief has worn, oldest first. The
            # timeline snapshots ``label`` per event, so this is free.
            prior: list[str] = []
            for event in lifecycle:
                text = str(event.label or "").strip()
                if text and text not in prior:
                    prior.append(text)
            return {
                "enabled": True,
                "concept_id": cid,
                "resolved_id": resolved,
                "exists": concept is not None,
                "label": (concept.label if concept is not None else ""),
                "kind": (concept.kind if concept is not None else ""),
                "subject": (concept.subject if concept is not None else ""),
                "status": (concept.status if concept is not None else ""),
                "dependencies": (store.dependencies.assess(resolved)
                                 if store is not None else {}),
                "generalization_reviews": (last_premise_reviews(
                    db.kv_get, cid, concept.subject if concept is not None else None,
                ) if db is not None else []),
                "meta_subtype": meta_subtype(store, concept),
                "alias_chain": learning.alias_chain(cid),
                "absorbed": [
                    {
                        "absorbed_id": a.absorbed_id,
                        "absorbed_label": a.absorbed_label,
                        "merged_at": a.merged_at,
                    }
                    for a in learning.absorbed_into(resolved)
                ],
                "prior_labels": prior,
                "learning_events": [
                    e.as_dict() for e in learning.history_for(cid, limit=100)
                ],
                "lifecycle": [
                    {
                        "id": e.event_id,
                        "event_type": e.event_type,
                        "label": e.label,
                        "confidence": float(e.confidence),
                        "reason": e.reason,
                        "created_at": e.created_at,
                    }
                    for e in lifecycle
                ],
            }
        except Exception:
            log.debug("concept provenance failed", exc_info=True)
            return {"enabled": False, "concept_id": cid}

    def concept_drift_state(self) -> dict[str, Any]:
        """Debug view of the L17 drift worker: watermark and pending set."""
        worker = getattr(self, "_concept_drift_worker", None)
        chat_db = getattr(self, "_chat_db", None)
        learning = getattr(self, "_concept_learning_store", None)
        if worker is None or chat_db is None:
            return {"enabled": False}
        try:
            from app.core.concepts.concept_drift_worker import (
                DRIFT_PENDING_KEY,
                DRIFT_SWEEP_KEY,
                DRIFT_WATERMARK_KEY,
                SWEEP_DONE,
            )

            raw_pending = chat_db.kv_get(DRIFT_PENDING_KEY) or "[]"
            raw_sweep = chat_db.kv_get(DRIFT_SWEEP_KEY)
            sweep_cursor = int(raw_sweep) if raw_sweep else 0
            return {
                "enabled": True,
                "watermark": int(chat_db.kv_get(DRIFT_WATERMARK_KEY) or 0),
                "latest_event_id": (
                    self._concept_event_store.max_event_id()
                    if getattr(self, "_concept_event_store", None) is not None
                    else 0
                ),
                "pending": json.loads(raw_pending),
                "recorded": (learning.count() if learning is not None else 0),
                "by_shape": (
                    learning.counts_by_shape() if learning is not None else {}
                ),
                # Cold-start backfill progress: the cursor is the highest
                # concept id already walked, so a done sweep is the signal
                # that every historical arc has been offered to L17b once.
                "sweep_cursor": sweep_cursor,
                "sweep_done": sweep_cursor == SWEEP_DONE,
            }
        except Exception:
            log.debug("concept drift state failed", exc_info=True)
            return {"enabled": False}

    def run_concept_drift(self) -> dict[str, Any]:
        """Force one drift-worker pass (debug). Returns its stats."""
        worker = getattr(self, "_concept_drift_worker", None)
        if worker is None:
            return {"enabled": False}
        try:
            return {"enabled": True, "stats": worker.run() or {}}
        except Exception:
            log.warning("forced concept drift run failed", exc_info=True)
            return {"enabled": True, "stats": {"error": "run_failed"}}

    # ── L45: self-tuning concept gates ───────────────────────────────────

    def gate_tuning_state(self) -> dict[str, Any]:
        """Debug view of the L45 tuner: cadence, learned gates, live values.

        ``live`` is read off the running ``MemorySettings`` rather than off the
        file, because those are the two things that can disagree: a gate whose
        file entry says ``applied`` but whose live value still shows the
        default means the apply path did not reach it, which is the failure
        this view exists to make visible in one read.
        """
        from app.core.concepts.gate_tuning import GATE_SPECS
        from app.core.infra.gate_tuning_store import (
            gates_path,
            load_gates,
            population_path,
            user_memory_overrides,
        )
        from app.core.concepts.gate_tuner_worker import LAST_RUN_KEY

        worker = getattr(self, "_concept_gate_tuner", None)
        chat_db = getattr(self, "_chat_db", None)
        settings = getattr(self, "_memory_settings", None)
        document = load_gates()
        overrides = user_memory_overrides()
        return {
            "enabled": worker is not None,
            "gates_file": str(gates_path()),
            "population_file": str(population_path()),
            "last_run_at": (
                chat_db.kv_get(LAST_RUN_KEY) if chat_db is not None else None
            ),
            "cadence_seconds": (
                worker.cadence_seconds if worker is not None else None
            ),
            "heartbeat_seconds": (
                worker.interval_seconds if worker is not None else None
            ),
            "graph_mature": (
                worker.is_ready(now=timephrase.utcnow(), last_run_at=None)
                if worker is not None
                else None
            ),
            "updated_at": document.get("updated_at"),
            "gates": document.get("gates") or {},
            "user_overridden": sorted(
                spec.setting
                for spec in GATE_SPECS
                if spec.is_setting_field and spec.setting in overrides
            ),
            "live": {
                spec.setting: getattr(settings, spec.setting, None)
                for spec in GATE_SPECS
                if spec.is_setting_field
            },
        }

    def run_gate_tuning(self, *, force: bool = True) -> dict[str, Any]:
        """Run one L45 tuning pass now (debug). Returns its stats.

        ``force`` clears the internal cadence stamp first, since the worker's
        own ``run()`` is a no-op until the day is up -- without this the tool
        would silently do nothing on any day the tuner already ran, which
        looks identical to a broken tuner.
        """
        worker = getattr(self, "_concept_gate_tuner", None)
        if worker is None:
            return {"enabled": False}
        chat_db = getattr(self, "_chat_db", None)
        if force and chat_db is not None:
            try:
                from app.core.concepts.gate_tuner_worker import LAST_RUN_KEY

                chat_db.kv_set(LAST_RUN_KEY, "")
            except Exception:
                log.debug("gate tuning cadence clear failed", exc_info=True)
        try:
            return {"enabled": True, "stats": worker.run() or {}}
        except Exception:
            log.warning("forced gate tuning run failed", exc_info=True)
            return {"enabled": True, "stats": {"error": "run_failed"}}

    # ── L19: self-history (the autobiography traversal) ──────────────────

    def self_history(
        self,
        *,
        subject: str = "aiko",
        max_eras: int = 6,
        max_entries_per_era: int = 8,
    ) -> dict[str, Any]:
        """Aiko's own history as eras of classified change.

        Backs both ``GET /api/concepts/self-history`` and the
        ``recall_self_history`` tool. Always returns the arc shape --
        ``thin_record: true`` when the trail is too sparse to narrate --
        because the caller's contract is to say "I have no record" rather
        than improvise, and a missing key cannot express that.
        """
        store = getattr(self, "_concept_store", None)
        learning = getattr(self, "_concept_learning_store", None)
        if store is None or learning is None:
            return {
                "enabled": False,
                "subject": subject,
                "thin_record": True,
                "eras": [],
            }
        try:
            from app.core.concepts.self_history import build_self_history

            arc = build_self_history(
                concept_store=store,
                learning_store=learning,
                subject=subject,
                max_eras=max_eras,
                max_entries_per_era=max_entries_per_era,
            )
            return {"enabled": True, **arc.as_dict(), **self._choice_history_payload(arc.subject)}
        except Exception:
            log.debug("self-history build failed", exc_info=True)
            return {
                "enabled": False,
                "subject": subject,
                "thin_record": True,
                "eras": [],
            }

    # ── L17f: the evolution diary ────────────────────────────────────────

    def evolution_diary(
        self, *, limit: int = 50, before_id: int | None = None
    ) -> dict[str, Any]:
        """Aiko's periodic account of how her understanding has changed.

        Backs ``GET /api/concepts/evolution-diary``. Each entry carries the
        learning-event and concept ids it was composed from, so the UI can
        hand them to the existing L17e provenance drill-down instead of
        needing a second inspection surface.
        """
        store = getattr(self, "_evolution_diary_store", None)
        if store is None:
            return {"enabled": False, "total": 0, "entries": []}
        try:
            entries = store.list(limit=limit, before_id=before_id)
            return {
                "enabled": True,
                "total": store.count(),
                "watermark": store.latest_watermark(),
                "entries": [entry.as_dict() for entry in entries],
            }
        except Exception:
            log.debug("evolution diary read failed", exc_info=True)
            return {"enabled": False, "total": 0, "entries": []}

    def evolution_diary_state(self) -> dict[str, Any]:
        """Debug view of the L17f worker: gates, watermark, pending count."""
        worker = getattr(self, "_evolution_diary_worker", None)
        if worker is None:
            return {"enabled": False}
        try:
            return worker.state()
        except Exception:
            log.debug("evolution diary state failed", exc_info=True)
            return {"enabled": False}

    def run_evolution_diary(self, *, force: bool = True) -> dict[str, Any]:
        """Compose one diary entry now (debug), bypassing the cooldown.

        The salient-event floor still applies: forcing must not be able to
        manufacture an entry out of a period that had nothing in it.
        """
        worker = getattr(self, "_evolution_diary_worker", None)
        if worker is None:
            return {"enabled": False}
        try:
            if force:
                worker.force_next()
            return {"enabled": True, "stats": worker.run() or {}}
        except Exception:
            log.warning("forced evolution diary run failed", exc_info=True)
            return {"enabled": True, "stats": {"error": "run_failed"}}

    # ── F10l: cluster management (user agency over the topic graph) ──────

    def _resolve_cluster(self, cluster_id: int) -> Any | None:
        """Find a live :class:`TopicCluster` by id, or ``None``.

        Best-effort: returns ``None`` when the graph is disabled / absent /
        non-persistent or no live cluster matches. Cluster management is a
        persistent-mode-only feature (the in-memory mode has no stable
        cluster identity to act on).
        """
        graph = getattr(self, "_topic_graph", None)
        if graph is None or not getattr(graph, "persistent", False):
            return None
        try:
            for cluster in graph.topic_clusters():
                if int(cluster.cluster_id) == int(cluster_id):
                    return cluster
        except Exception:
            log.debug("_resolve_cluster failed", exc_info=True)
        return None

    def rename_topic_cluster(
        self, cluster_id: int, label: str
    ) -> dict[str, Any] | None:
        """F10l: override a cluster's label and make the rename sticky.

        Sets the label on the live cluster (persisted via the cluster
        store), and also writes it into the F10a label cache keyed by the
        cluster's *representative* id with ``user_pinned=True`` so it (a)
        survives a batch refit that resets live labels, and (b) is never
        overwritten by the :class:`ClusterLabelWorker`'s drift-driven
        regeneration. Returns ``{cluster_id, summary}`` or ``None`` when
        the cluster can't be found / the label is blank.
        """
        graph = getattr(self, "_topic_graph", None)
        cluster = self._resolve_cluster(cluster_id)
        if graph is None or cluster is None:
            return None
        clean = (label or "").strip()
        if not clean:
            return None
        if not graph.set_cluster_label(int(cluster_id), clean):
            return None
        rep = int(cluster.representative_id)
        size = int(len(cluster.member_ids))
        chat_db = getattr(self, "_chat_db", None)
        if chat_db is not None:
            try:
                chat_db.kv_set(
                    "aiko.topic_label." + str(rep),
                    json.dumps(
                        {"label": clean, "size": size, "user_pinned": True}
                    ),
                )
            except Exception:
                log.debug("rename_topic_cluster cache write failed", exc_info=True)
        log.info(
            "topic cluster renamed: cluster=%s rep=%s label=%r",
            cluster_id,
            rep,
            clean,
        )
        return {"cluster_id": int(cluster_id), "summary": clean}

    def set_topic_cluster_pinned(
        self, cluster_id: int, pinned: bool
    ) -> dict[str, Any] | None:
        """F10l: pin (or unpin) every member of a cluster in one action.

        Pinned rows are immune to decay / prune and get a small RAG boost,
        so pinning a whole cluster says "this topic matters, always keep
        it". Reuses :meth:`set_memory_pinned` per member (so each emits the
        usual ``memory_updated`` WS event and the Memory tab stays live).
        Returns ``{cluster_id, pinned, affected}`` or ``None`` when the
        cluster can't be found.
        """
        cluster = self._resolve_cluster(cluster_id)
        if cluster is None:
            return None
        affected = 0
        for mid in list(cluster.member_ids):
            try:
                if self.set_memory_pinned(int(mid), bool(pinned)) is not None:
                    affected += 1
            except Exception:
                log.debug(
                    "cluster pin: member %s failed", mid, exc_info=True
                )
        log.info(
            "topic cluster %s: cluster=%s affected=%d",
            "pinned" if pinned else "unpinned",
            cluster_id,
            affected,
        )
        return {
            "cluster_id": int(cluster_id),
            "pinned": bool(pinned),
            "affected": affected,
        }

    def forget_topic_cluster(self, cluster_id: int) -> dict[str, Any] | None:
        """F10l: bulk-archive a topic ("forget this").

        Demotes every *non-pinned* member to ``tier=archive`` (kept in the
        DB for audit, dropped from active prompt/retrieval surfacing).
        Pinned members are deliberately spared — a pin is an explicit
        "always keep" that outranks a forget. Reuses :meth:`update_memory`
        per member so each broadcasts ``memory_updated``. Returns
        ``{cluster_id, archived, skipped_pinned}`` or ``None`` when the
        cluster can't be found.
        """
        cluster = self._resolve_cluster(cluster_id)
        if cluster is None:
            return None
        store = self._memory_store
        archived = 0
        skipped_pinned = 0
        for mid in list(cluster.member_ids):
            mem = None
            if store is not None:
                try:
                    mem = store.get(int(mid))
                except Exception:
                    mem = None
            if mem is not None and bool(getattr(mem, "pinned", False)):
                skipped_pinned += 1
                continue
            try:
                if self.update_memory(int(mid), tier="archive") is not None:
                    archived += 1
            except Exception:
                log.debug(
                    "cluster forget: member %s failed", mid, exc_info=True
                )
        log.info(
            "topic cluster forgotten: cluster=%s archived=%d skipped_pinned=%d",
            cluster_id,
            archived,
            skipped_pinned,
        )
        return {
            "cluster_id": int(cluster_id),
            "archived": archived,
            "skipped_pinned": skipped_pinned,
        }

    def resolve_memory_conflict(
        self,
        pair_id: int,
        *,
        winner_id: int,
        action: str = "demote",
    ) -> dict[str, Any] | None:
        """Apply a user-chosen resolution to a conflict pair.

        ``action`` is ``'demote'`` (clamp loser confidence to 0.20,
        archive tier) or ``'delete'`` (remove the loser memory). The
        cascade-cleanup hook on ``MemoryStore.delete`` keeps the
        ``memory_conflicts`` row coherent in the delete case --
        ``mark_user_resolved`` is still called first so the resolved
        row carries the correct winner/action stamp before the
        cascade-cleanup might wipe it.
        """
        store = getattr(self, "_memory_conflict_store", None)
        memory_store = getattr(self, "_memory_store", None)
        if store is None or memory_store is None:
            return None
        action_norm = str(action or "").strip().lower()
        if action_norm not in {"demote", "delete"}:
            raise ValueError(
                f"invalid action {action!r} (use 'demote' or 'delete')"
            )
        pair = store.get(int(pair_id))
        if pair is None:
            return None
        winner_int = int(winner_id)
        if winner_int not in (pair.memory_a_id, pair.memory_b_id):
            raise ValueError(
                "winner_id must equal memory_a_id or memory_b_id of the pair",
            )
        loser_int = (
            pair.memory_b_id if winner_int == pair.memory_a_id
            else pair.memory_a_id
        )
        store.mark_user_resolved(
            int(pair_id),
            winner_id=winner_int,
            loser_id=loser_int,
            action=action_norm,
        )
        try:
            if action_norm == "demote":
                memory_store.update(
                    loser_int,
                    confidence=0.20,
                    tier="archive",
                    metadata={
                        "superseded_by": int(winner_int),
                        "superseded_at": _now_iso_for_conflict(),
                        "superseded_reason": "user_resolved_conflict",
                    },
                    metadata_merge=True,
                )
                self._notify_memory_updated({"memory_id": int(loser_int)})
            else:  # delete
                memory_store.delete(loser_int)
                # cascade-cleanup deletes the conflict row, so we can't
                # re-fetch it. Return the snapshot we already have.
                self._notify_memory_updated({"deleted_memory_id": int(loser_int)})
                return {
                    "pair_id": int(pair_id),
                    "winner_id": winner_int,
                    "loser_id": loser_int,
                    "action": action_norm,
                    "deleted": True,
                }
        except Exception:
            log.debug(
                "resolve_memory_conflict apply failed pair_id=%s",
                pair_id,
                exc_info=True,
            )
            return None
        snap = store.get(int(pair_id))
        return {
            "pair_id": int(pair_id),
            "winner_id": winner_int,
            "loser_id": loser_int,
            "action": action_norm,
            "status": snap.status if snap is not None else "user_resolved",
        }

    def dismiss_memory_conflict(self, pair_id: int) -> bool:
        store = getattr(self, "_memory_conflict_store", None)
        if store is None:
            return False
        return bool(store.dismiss(int(pair_id)))

    # ── K2 theory-of-mind belief facade ──────────────────────────────

    def list_beliefs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        kind: str | None = None,
        status: str | None = None,
        include_counts: bool = True,
        include_legacy: bool = True,
    ) -> dict[str, Any]:
        """Return a paginated belief list + per-status counts.

        Mirrors the shape of ``list_memory_conflicts`` so the
        Beliefs sub-tab can render counts + paginated rows from a
        single REST call.
        """
        store = getattr(self, "_belief_store", None)
        if store is None:
            return {
                "beliefs": [],
                "counts": {
                    "active": 0,
                    "confirmed": 0,
                    "contradicted": 0,
                    "stale": 0,
                },
                "enabled": False,
            }
        rows = store.list_recent(
            user_id=self._user_id,
            kind=kind,
            status=status,
            limit=int(limit),
            offset=int(offset), interpretations_only=not include_legacy,
        )
        payload: dict[str, Any] = {
            "beliefs": [r.to_payload() for r in rows],
            "enabled": True,
        }
        if include_counts:
            payload["counts"] = store.count_by_status(
                user_id=self._user_id, interpretations_only=not include_legacy,
            )
        return payload

    def add_belief(
        self,
        *,
        kind: str,
        topic: str,
        predicted_state: str,
        confidence: float | None = None,
    ) -> dict[str, Any] | None:
        """Manual belief create (REST POST /api/beliefs)."""
        store = getattr(self, "_belief_store", None)
        if store is None:
            return None
        embedder = getattr(self, "_embedder", None)
        embedding = None
        if embedder is not None:
            try:
                embedding = embedder.embed(topic)
            except Exception:
                log.debug("belief manual embed failed", exc_info=True)
        belief = store.upsert(
            user_id=self._user_id,
            kind=kind,
            topic=topic,
            predicted_state=predicted_state,
            confidence=confidence,
            source="manual",
            topic_embedding=embedding,
        )
        if belief is None:
            return None
        payload = belief.to_payload()
        try:
            self._notify_belief_added(payload)
        except Exception:
            log.debug("manual belief notify failed", exc_info=True)
        return payload

    def update_belief(
        self,
        belief_id: int,
        *,
        predicted_state: str | None = None,
        confidence: float | None = None,
        status: str | None = None,
        situation: str | None = None,
        uncertainty: str | None = None,
    ) -> dict[str, Any] | None:
        """Apply a partial belief edit (REST PATCH /api/beliefs/{id})."""
        store = getattr(self, "_belief_store", None)
        if store is None:
            return None
        belief = store.update(
            int(belief_id),
            predicted_state=predicted_state,
            confidence=confidence,
            status=status, situation=situation, uncertainty=uncertainty,
        )
        if belief is None:
            return None
        payload = belief.to_payload()
        try:
            self._notify_belief_updated(payload)
        except Exception:
            log.debug("belief update notify failed", exc_info=True)
        return payload

    def delete_belief(self, belief_id: int) -> bool:
        store = getattr(self, "_belief_store", None)
        if store is None:
            return False
        ok = bool(store.delete(int(belief_id)))
        if ok:
            try:
                self._notify_belief_deleted({"id": int(belief_id)})
            except Exception:
                log.debug("belief delete notify failed", exc_info=True)
        return ok

    # ── Phase 4a agenda facade (I3) ──────────────────────────────────
    #
    # The agenda store fires ``on_change`` on every write (inline
    # ``[[agenda:...]]`` tags, the LLM grooming worker, and these REST
    # methods all funnel through it), wired to ``_notify_agenda`` in
    # ``SpeakingWorkersInitMixin``. The web layer subscribes via
    # ``add_agenda_listener`` so the Agenda sub-tab stays live with a
    # single ``agenda_updated`` event (upsert by id).

    def add_agenda_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_agenda_listeners", None)
        if listeners is None:
            listeners = []
            self._agenda_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    def _notify_agenda(self, item: Any) -> None:
        """``AgendaStore.on_change`` sink: fan a row dict to listeners."""
        try:
            payload = item.to_dict() if hasattr(item, "to_dict") else dict(item)
        except Exception:
            return
        listeners = getattr(self, "_agenda_listeners", None) or []
        for listener in list(listeners):
            try:
                listener(payload)
            except Exception:
                log.debug("agenda listener raised", exc_info=True)

    def list_agenda(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Return agenda items (open-first) for the REST GET.

        ``status`` filters to a single status (``open`` / ``done`` /
        ``dropped`` / ``snoozed``); ``None`` returns all. Mirrors the MCP
        ``list_agenda`` shape: ``{"items": [...], "enabled": bool}``.
        """
        store = getattr(self, "_agenda_store", None)
        if store is None:
            return {"items": [], "enabled": False}
        clamped = max(1, min(int(limit), 200))
        status_norm = (status or "").strip().lower() or None
        if status_norm == "all":
            status_norm = None
        if status_norm == "open":
            rows = store.list_open(self._user_id, limit=clamped)
        else:
            rows = store.list_all(
                self._user_id, limit=clamped if status_norm is None else clamped * 4
            )
            if status_norm is not None:
                rows = [r for r in rows if r.status == status_norm][:clamped]
        return {"items": [r.to_dict() for r in rows], "enabled": True}

    def add_agenda(
        self,
        *,
        goal: str,
        importance: float = 0.5,
        due_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Manual agenda create (REST POST /api/agenda)."""
        store = getattr(self, "_agenda_store", None)
        if store is None:
            return None
        item = store.add(
            self._user_id,
            goal=goal,
            importance=importance,
            due_at=due_at,
            source_session=getattr(self, "session_key", None),
        )
        return item.to_dict() if item is not None else None

    def update_agenda(
        self,
        agenda_id: int,
        *,
        status: str | None = None,
        importance: float | None = None,
        goal: str | None = None,
        due_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Apply a partial agenda edit (REST PATCH /api/agenda/{id})."""
        store = getattr(self, "_agenda_store", None)
        if store is None:
            return None
        ok = store.update(
            int(agenda_id),
            status=status,
            importance=importance,
            goal=goal,
            due_at=due_at,
        )
        if not ok:
            return None
        item = store.get(int(agenda_id))
        return item.to_dict() if item is not None else None

    def agenda_stats(self) -> dict[str, Any]:
        """Mirror the MCP ``get_agenda_stats`` shape for the REST GET."""
        worker = getattr(self, "_agenda_worker", None)
        if worker is None:
            return {"enabled": False}
        try:
            stats = dict(worker.stats())
        except Exception:
            stats = {}
        return {"enabled": True, **stats}
