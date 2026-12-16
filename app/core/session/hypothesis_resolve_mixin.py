"""H7/H44: settle a hunch she asked, then keep listening.

Split out of :mod:`app.core.session.post_turn_helpers_mixin` so that
file stays under the size budget. State ownership stays on
``SessionController``.

The two jobs:

* **H7** -- ``_resolve_concept_hypotheses`` owns every awaiting
  ``concept_hypothesis`` cue. An echo miss or a missing classifier does
  **not** burn the one ask; the cue stays awaiting until a later turn
  looks on-subject, the model dodges, or the hold times out. Re-asking
  the same hunch is still forbidden.
* **H44** -- ``_listen_supported_hypotheses`` scores a later turn against
  a guess that already has one asked confirmation. That is the second
  independent event ``is_ready`` needs; it is not a second question.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.conversation.delivery import QUESTION_RECEIPTS, question_delivery
from app.core.infra import timephrase
from app.core.session.answer_event import capture_answer_event, current_answer_event


log = logging.getLogger("app.session")

#: No usable verdict yet. Listen briefly without spending another ask.
_HOLD_REASONS = frozenset({
    "off_subject", "no_client", "unparsed", "unsupported_evidence", "partial_answer",
})
#: Off-subject user turns before the hold itself expires.
_AWAITING_HOLD_TURNS = 3
#: Wall-clock bound on the same hold, from ``last_asked_at``.
_AWAITING_HOLD_HOURS = 24.0
_HOLD_COUNT_KEY = "awaiting_holds"


def _embed_or_none(embedder: Any, text: str) -> Any:
    """Vector for ``text``, or ``None`` if that is not possible right now."""
    if embedder is None or not text:
        return None
    try:
        return embedder.embed(text)
    except Exception:
        log.debug("hypothesis resolve embed failed", exc_info=True)
        return None


def _hours_since(stamp: str | None) -> float | None:
    """Age of an ISO stamp in hours, or ``None`` if it will not parse."""
    if not stamp:
        return None
    try:
        moment = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (timephrase.utcnow() - moment).total_seconds() / 3600.0


def _addressed_answer(host, asks, row, question, body):
    """Only an unambiguous original pair with receipts for both can supply order."""
    from app.core.concepts.hypothesis_expression import positional_answer

    mid = row.payload.get("asked_message_id")
    if not mid or not row.payload.get("asked_session_id"):
        return None
    pair = [p for p in asks if p.get("asked_message_id") == mid
            and p.get("asked_session_id") == row.payload["asked_session_id"]]
    if len(pair) != 2 or any(
        not p.get("ask_verified") or p.get(_HOLD_COUNT_KEY)
        or type(p.get("pair_position")) is not int or not p.get("asked_text") for p in pair
    ):
        return None
    if {p["pair_position"] for p in pair} != {0, 1}:
        return None
    questions = [p["asked_text"] for p in sorted(pair, key=lambda p: p["pair_position"])]
    if not all(question_delivery(host, mid, q).get("question_delivery") in QUESTION_RECEIPTS
               for q in questions):
        return None
    return positional_answer(body, questions, question)


class HypothesisResolveMixin:
    """Ask-then-learn resolver plus the H44 ambient second confirm."""

    @capture_answer_event
    def _resolve_concept_hypotheses(self, *, user_text: str) -> None:
        """L30c: settle every hunch Aiko asked about, before stage B runs.

        Called from ``_post_turn_inner_life`` **immediately before**
        :meth:`_settle_awaiting_cues`, and it owns every
        ``concept_hypothesis`` row in ``awaiting`` for the whole of that
        awaiting life -- including a hold across off-subject turns.
        Generic stage B decides "did they answer?" from topical overlap
        alone, which for this cue type would mark a flat *denial* as a
        successful answer. Stage B therefore skips this type.

        Confirm / correct / deny retire the cue. An LLM dodge expires it
        (do not re-ask). An echo miss or a missing classifier leaves it
        awaiting, bounded by :data:`_AWAITING_HOLD_TURNS` /
        :data:`_AWAITING_HOLD_HOURS`.
        """
        if not bool(
            getattr(
                self._settings.agent, "concept_hypothesis_ask_enabled", True,
            )
        ):
            return
        store = self._cue_pool_store()
        if store is None:
            return
        if (
            getattr(self, "_concept_store", None) is None
            and getattr(self, "_hypothesis_store", None) is None
        ):
            return
        try:
            from app.core.proactive.cue_store import STATE_AWAITING

            rows = store.in_state(
                STATE_AWAITING,
                cue_type="concept_hypothesis",
                with_embedding=True,
            )
        except Exception:
            log.debug("awaiting hypothesis read failed", exc_info=True)
            return
        if not rows:
            return

        from app.core.concepts.answer_adjudicator import UNCLEAR, adjudicate, looks_like_an_answer

        body = (user_text or "").strip()
        reply_vec = _embed_or_none(getattr(self, "_embedder", None), body)
        min_cosine = float(
            getattr(
                self._memory_settings,
                "concept_hypothesis_answer_threshold",
                0.45,
            )
        )
        # Processing one hold can replace its payload before the sibling is read.
        asks = [row.payload for row in rows if row.payload.get("competing_question")]
        for row in rows:
            event = current_answer_event.get() or {}
            asked_session = row.payload.get("asked_session_id")
            if asked_session and asked_session != event.get("session_id"):
                continue
            belief = str(row.payload.get("label") or "") or row.subject
            from app.core.concepts.hypothesis_expression import hypothesis_question

            actual_question = hypothesis_question(
                row.payload, str(row.payload.get("asked_text") or ""), fallback=belief,
            )
            if not row.payload.get("ask_verified") or not actual_question:
                store.record_feedback(row.id, "unverified_ask", **event)
                store.expire(row.id, evidence="unverified_ask")
                continue
            if self._expire_stale_ask(store, row, event):
                continue
            # Once another user turn has passed, a bare answer can refer to a
            # different question. Keep listening for independently meaningful evidence.
            delivery = question_delivery(self, row.payload.get("asked_message_id"), actual_question)
            presented = delivery.get("question_delivery") in QUESTION_RECEIPTS
            unambiguous = not (row.payload.get(_HOLD_COUNT_KEY)
                               or row.payload.get("competing_question"))
            question = actual_question if presented and unambiguous else ""
            addressed = None
            if presented and row.payload.get("competing_question"):
                addressed = _addressed_answer(self, asks, row, actual_question, body)
                if addressed:
                    question = actual_question
            verdict = adjudicate(
                belief=belief,
                reply=addressed[0] if addressed else body,
                ollama=getattr(self, "_maintenance_client", None),
                model=getattr(self, "_effective_worker_model", "") or "",
                belief_vec=row.embedding,
                reply_vec=reply_vec,
                min_cosine=min_cosine,
                question=question,
                speaker=getattr(self, "user_display_name", ""),
                cancel_event=getattr(self, "_fact_check_cancel", None),
            )
            if self._expire_stale_ask(store, row, event):
                continue
            if verdict.verdict == UNCLEAR:
                stage = (
                    "unrelated_answer" if verdict.reason == "off_subject"
                    else "adjudicator_failure"
                    if verdict.reason in {"no_client", "unparsed", "unsupported_evidence"}
                    else "no_accepted_answer"
                )
                if (verdict.reason == "off_subject" and not presented
                        and not row.payload.get(_HOLD_COUNT_KEY)
                        and looks_like_an_answer(belief, body, question=actual_question)):
                    stage = "question_delivery_unknown"
                store.record_feedback(
                    row.id, stage, **event, reason=verdict.reason[:80], delivery=delivery,
                )
                self._release_unanswered_hypothesis(
                    store, row, verdict.reason,
                )
                continue
            if addressed:
                verdict = replace(verdict, evidence=addressed[1])
            applied = self._write_hypothesis_answer(row, belief, verdict, body, question=question)
            if not applied and self._expire_stale_ask(store, row, event):
                continue
            store.record_feedback(
                row.id, "accepted_answer", **event, verdict=verdict.verdict, delivery=delivery,
            )
            store.record_feedback(
                row.id, "update_applied" if applied else "update_not_applied", **event,
                target_id=row.payload.get("target_id"), target_type=row.payload.get("target_type"),
            )
            self._mark_cue_used(
                store, row, evidence=f"adjudicated/{verdict.verdict}",
            )

    def _asked_target_current(self, row: Any) -> bool:
        from app.core.concepts.hypothesis_quality import cue_target_valid

        return cue_target_valid(
            row.payload, label=row.subject, answering=True,
            concepts=getattr(self, "_concept_store", None),
            hypotheses=getattr(self, "_hypothesis_store", None),
        )

    def _expire_stale_ask(self, store: Any, row: Any, event: dict) -> bool:
        if self._asked_target_current(row):
            return False
        store.record_feedback(row.id, "stale_target", **event)
        store.expire(row.id, evidence="stale_target")
        return True

    def _hypothesis_question_echo(self) -> tuple[str, Any]:
        """The question she actually asked last turn, for the echo gate.

        Resolve runs before this turn's assistant text is pushed onto
        ``_recent_assistant_turns``, so index 0 is still the previous
        reply. ``_prior_assistant_vec`` is that reply's embedding,
        carried forward at the end of the last post-turn. ``_last_
        assistant_vec`` is already this turn's reply and must not be
        used here.
        """
        question = ""
        ring = getattr(self, "_recent_assistant_turns", None) or ()
        try:
            if ring:
                question = str(ring[0][1] or "")
        except Exception:
            question = ""
        return question, getattr(self, "_prior_assistant_vec", None)

    def _release_unanswered_hypothesis(
        self, store: Any, row: Any, reason: str,
    ) -> None:
        """Hold, release, or retire an unsettled hunch.

        ``off_subject`` / ``no_client`` / ``unparsed`` stay ``awaiting``
        -- she already asked; listening longer is not a second ask. An
        LLM dodge expires at ``max_asks=1``. The release arm is the
        shared shape for a raised ``max_asks``, not live behaviour.
        """
        from datetime import timedelta

        from app.core.proactive.cue_accounting import policy_for

        detail = str(reason or "")
        why = (
            detail if detail in _HOLD_REASONS or detail == "opposed_confirm"
            else "model_unclear"
        )
        if why in _HOLD_REASONS and not self._hypothesis_hold_timed_out(row):
            self._hold_unanswered_hypothesis(store, row, why)
            return

        policy = policy_for("concept_hypothesis")
        max_asks = int(getattr(policy, "max_asks", 1) or 1)
        cooldown = float(getattr(policy, "reask_cooldown_hours", 24.0) or 0.0)
        evidence = (
            "max_asks/awaiting_timeout"
            if why in _HOLD_REASONS
            else f"max_asks/{why}"
        )
        if int(getattr(row, "ask_count", 0) or 0) >= max_asks:
            store.expire(row.id, evidence=evidence)
            log.info(
                "hypothesis unanswered, retired: subject=%r asks=%d reason=%s detail=%r",
                row.subject[:60],
                int(getattr(row, "ask_count", 0) or 0),
                why,
                detail[:120],
            )
            return
        store.release(
            row.id,
            not_before=timephrase.utcnow() + timedelta(hours=cooldown),
            evidence=f"unclear/{why}",
        )

    def _hypothesis_hold_timed_out(self, row: Any) -> bool:
        """True when the off-subject hold has used its turns or its day."""
        holds = int((row.payload or {}).get(_HOLD_COUNT_KEY) or 0)
        if holds + 1 >= _AWAITING_HOLD_TURNS:
            return True
        age_h = _hours_since(getattr(row, "last_asked_at", None))
        return age_h is not None and age_h >= _AWAITING_HOLD_HOURS

    def _hold_unanswered_hypothesis(
        self, store: Any, row: Any, reason: str,
    ) -> None:
        """Leave the cue awaiting and count this off-subject turn."""
        payload = dict(row.payload or {})
        holds = int(payload.get(_HOLD_COUNT_KEY) or 0) + 1
        payload[_HOLD_COUNT_KEY] = holds
        row.payload = payload
        patched = getattr(store, "patch_payload", None)
        if callable(patched):
            patched(row.id, {_HOLD_COUNT_KEY: holds})
        log.info(
            "hypothesis unanswered, still listening: subject=%r "
            "holds=%d reason=%s",
            row.subject[:60],
            holds,
            reason,
        )

    @capture_answer_event
    def _listen_supported_hypotheses(self, *, user_text: str) -> None:
        """H44: follow-up confirmations without another ask.

        After she has put a guess to him once and scored a support, later
        turns that echo the statement can CONFIRM or DENY it. Never
        scores ``asked_count == 0`` -- that is the never-asked ambient
        row H44 refused to graduate. One LLM call per turn, echo-gated.
        """
        if not bool(
            getattr(
                self._settings.agent, "concept_hypothesis_ask_enabled", True,
            )
        ):
            return
        store = getattr(self, "_hypothesis_store", None)
        if store is None:
            return
        body = (user_text or "").strip()
        if not body:
            return
        scored = getattr(self, "_hypothesis_scored_ids", None) or set()
        try:
            candidates = [
                row
                for row in store.list_by(live=True)
                if int(row.asked_count or 0) >= 1
                and int(row.refute_count or 0) == 0
                and int(row.support_count or 0) >= 1
                and int(row.hypothesis_id) not in scored
            ]
        except Exception:
            log.debug("supported hypothesis listen read failed", exc_info=True)
            return
        if not candidates:
            return

        from app.core.concepts.answer_adjudicator import (
            adjudicate,
            looks_like_an_answer,
        )
        from app.core.memory.hypothesis_memory import confirmation_inputs

        reply_vec = _embed_or_none(getattr(self, "_embedder", None), body)
        min_cosine = float(
            getattr(
                self._memory_settings,
                "concept_hypothesis_answer_threshold",
                0.45,
            )
        )
        memory_store = getattr(self, "_memory_store", None)
        support_limit = max(
            2, int(getattr(self._memory_settings, "hypothesis_graduate_min_support", 2)),
        )
        message_id = (current_answer_event.get() or {}).get("user_message_id")
        hit = None
        for row in candidates:
            if not looks_like_an_answer(
                str(row.statement or ""),
                body,
                belief_vec=getattr(row, "embedding", None),
                reply_vec=reply_vec,
                min_cosine=min_cosine,
            ):
                continue
            inputs = confirmation_inputs(row, memory_store)
            if (0 < len(inputs) < support_limit
                    and all(item["message_id"] != message_id for item in inputs)):
                hit = row
                break
        if hit is None:
            return
        verdict = adjudicate(
            belief=str(hit.statement or ""),
            reply=body,
            ollama=getattr(self, "_maintenance_client", None),
            model=getattr(self, "_effective_worker_model", "") or "",
            belief_vec=getattr(hit, "embedding", None),
            reply_vec=reply_vec,
            min_cosine=min_cosine,
            speaker=getattr(self, "user_display_name", ""),
            cancel_event=getattr(self, "_fact_check_cancel", None),
        )
        if not verdict.settles:
            return
        memory_id = self._store_hypothesis_answer(
            str(hit.statement or ""),
            body,
            confirming=verdict.verdict == "confirm",
            evidence=verdict.evidence, verdict=verdict.verdict,
            subject=str(hit.subject), target_id=int(hit.hypothesis_id), target_type="hypothesis",
        )
        if memory_id is None:
            return
        self._apply_invented_answer(hit, verdict, memory_id)
        log.info(
            "hypothesis ambient verdict: hid=%s verdict=%s",
            hit.hypothesis_id,
            verdict.verdict,
        )

    def _write_hypothesis_answer(
        self, row: Any, belief: str, verdict: Any, user_text: str,
        *, question: str | None = None,
    ) -> bool:
        """Store the answer as a memory, then apply it to the target.

        ``target_type`` in the cue payload is what routes this: Phase A's
        grounded candidates take the concept writes, Phase B's inventions
        take the hypothesis-row writes. The adjudicator upstream never
        learns which it was looking at, which is the point -- "did they
        agree?" does not depend on what kind of row the belief lives in.
        """
        from app.core.concepts.answer_adjudicator import CONFIRM
        from app.core.concepts.hypothesis_resolution import apply_verdict

        if not self._asked_target_current(row):
            return False
        target_type = str(row.payload.get("target_type") or "concept")
        target_id = int(row.payload.get("target_id") or 0)
        target = self._hypothesis_target(target_type, target_id)
        if target is None:
            log.debug(
                "hypothesis target gone: row=%s type=%s id=%s",
                row.id,
                target_type,
                target_id,
            )
            return False
        memory_id = self._store_hypothesis_answer(
            belief, user_text, confirming=verdict.verdict == CONFIRM,
            evidence=verdict.evidence,
            question=str(row.payload.get("asked_text") or "") if question is None else question,
            verdict=verdict.verdict, subject=str(getattr(target, "subject", "unknown")),
            target_id=target_id, target_type=target_type,
            target_current=lambda: self._asked_target_current(row),
        )
        if memory_id is None or not self._asked_target_current(row):
            return False
        target = self._hypothesis_target(target_type, target_id)
        if target is None:
            return False
        if target_type == "hypothesis":
            return self._apply_invented_answer(target, verdict, memory_id)

        concept_store = getattr(self, "_concept_store", None)
        apply_verdict(
            store=concept_store,
            concept=target,
            verdict=verdict.verdict,
            memory_id=memory_id,
            penalty=float(
                getattr(
                    self._memory_settings,
                    "concept_hypothesis_deny_penalty",
                    0.25,
                )
            ),
            event_store=getattr(self, "_concept_event_store", None),
            reason=str(getattr(verdict, "reason", "") or ""),
        )
        return True

    def _hypothesis_target(self, target_type: str, target_id: int) -> Any:
        """The concept or hypothesis row a cue points at, or ``None``."""
        store = getattr(
            self,
            (
                "_hypothesis_store"
                if target_type == "hypothesis"
                else "_concept_store"
            ),
            None,
        )
        if store is None or target_id <= 0:
            return None
        try:
            return store.get(target_id)
        except Exception:
            return None

    def _apply_invented_answer(
        self, row: Any, verdict: Any, memory_id: int | None,
    ) -> bool:
        """The Phase B half: credence, then a graduation check."""
        from app.core.concepts.hypothesis_graduation import graduate, is_ready
        from app.core.concepts.hypothesis_resolution import (
            apply_hypothesis_verdict,
        )
        from app.core.memory.hypothesis_memory import confirmation_inputs

        store = getattr(self, "_hypothesis_store", None)
        if store is None:
            return False
        scored = getattr(self, "_hypothesis_scored_ids", None)
        if scored is None:
            scored = set()
            self._hypothesis_scored_ids = scored
        try:
            scored.add(int(row.hypothesis_id))
        except Exception:
            pass
        concept_store = getattr(self, "_concept_store", None)
        embedder = getattr(self, "_embedder", None)
        mem = self._memory_settings
        result = apply_hypothesis_verdict(
            store=store,
            row=row,
            verdict=verdict.verdict,
            memory_id=memory_id,
            credence_step=float(
                getattr(mem, "hypothesis_credence_step", 0.2)
            ),
            concept_store=concept_store,
            embed=(None if embedder is None else embedder.embed),
            correction_text=verdict.evidence,
            observed_at=(current_answer_event.get() or {}).get("observed_at"),
        )
        if result is None:
            return False
        if concept_store is None:
            return True
        min_support = int(getattr(mem, "hypothesis_graduate_min_support", 2))
        if not is_ready(
            row,
            min_support=min_support,
            min_credence=float(
                getattr(mem, "hypothesis_graduate_min_credence", 0.7)
            ),
        ):
            return True
        inputs = confirmation_inputs(row, getattr(self, "_memory_store", None))
        if len(inputs) < min_support:
            log.debug("hypothesis graduation deferred: hid=%s current_support=%d minimum=%d",
                      row.hypothesis_id, len(inputs), min_support)
            return True
        answer_ids = {item["memory_id"] for item in inputs}
        graduate(
            hypothesis_store=store,
            concept_store=concept_store,
            row=row,
            event_store=getattr(self, "_concept_event_store", None),
            memory_writer=lambda row: self._anchor_world_hypothesis(row, min_support=min_support),
            memory_exists=answer_ids.__contains__,
        )
        return True

    def _anchor_world_hypothesis(self, row: Any, *, min_support: int | None = None) -> int | None:
        """Anchor a world interpretation with its actual answer supports."""
        from dataclasses import asdict
        from app.core.memory.hypothesis_memory import world_support, target_revision
        from app.core.memory.memory_origin import MemoryOrigin
        from app.core.memory.reflective_evidence import current

        memory_store = getattr(self, "_memory_store", None)
        embedder = getattr(self, "_embedder", None)
        body = str(row.statement or "").strip()
        if memory_store is None or embedder is None or not body or len(body) > 1000:
            return None
        support = world_support(row, memory_store, min_support=min_support)
        if support is None:
            return None
        try:
            embedding = embedder.embed(body)
            if not current(support, memory_store):
                return None
            hypotheses = getattr(self, "_hypothesis_store", None)
            if hypotheses is not None:
                live = hypotheses.get(row.hypothesis_id)
                if live is None or target_revision(live) != support["target_revision"]:
                    return None
            memory = memory_store.add(
                content=body, kind="fact", embedding=embedding,
                salience=0.6, confidence=0.75, tier="long_term", provenance="inferred",
                source_session=getattr(self, "session_key", None),
                metadata={"source": "hypothesis", "hypothesis_support": support,
                          "memory_origin": asdict(MemoryOrigin(
                              "world", "interpretation", "hypothesis_graduation", "external"))},
            )
        except Exception:
            log.warning("world hypothesis anchor failed", exc_info=True)
            return None
        if memory is None:
            return None
        try:
            self._notify_memory_added(memory)
        except Exception:
            log.debug("world hypothesis notify failed", exc_info=True)
        return int(memory.id)

    def _store_hypothesis_answer(
        self, belief: str, user_text: str, *, confirming: bool,
        evidence: str | None = None, question: str = "", verdict: str | None = None,
        subject: str = "unknown", target_id: int | None = None, target_type: str = "hypothesis",
        target_current: Callable[[], bool] | None = None,
    ) -> int | None:
        """Persist a bounded reply receipt; never index the proposed belief."""
        from app.core.memory.hypothesis_memory import answer_payload

        memory_store = getattr(self, "_memory_store", None)
        embedder = getattr(self, "_embedder", None)
        body = (user_text or "").strip()
        if memory_store is None or embedder is None or not body:
            return None
        event = current_answer_event.get() or {}
        try:
            payload = answer_payload(
                belief, body, evidence=evidence, question=question,
                verdict=verdict or ("confirm" if confirming else "deny"), subject=subject,
                target_id=target_id, target_type=target_type, event=event,
                db=getattr(self, "_chat_db", None),
            )
            if payload is None:
                return None
            embedding = embedder.embed(payload["content"])
            refreshed = answer_payload(
                belief, body, evidence=evidence, question=question,
                verdict=verdict or ("confirm" if confirming else "deny"), subject=subject,
                target_id=target_id, target_type=target_type, event=event,
                db=getattr(self, "_chat_db", None),
            )
            if refreshed != payload or (target_current is not None and not target_current()):
                return None
            memory = memory_store.add(
                **payload, kind="fact", embedding=embedding,
                salience=0.65, confidence=0.85, tier="long_term",
                source_session=event.get("session_id", getattr(self, "session_key", None)),
                source_message_id=event.get("user_message_id"),
            )
        except Exception:
            log.warning("hypothesis answer memory write failed", exc_info=True)
            return None
        if memory is None:
            return None
        try:
            self._notify_memory_added(memory)
        except Exception:
            log.debug("hypothesis answer notify failed", exc_info=True)
        return int(memory.id)
