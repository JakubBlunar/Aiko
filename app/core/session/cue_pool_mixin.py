"""Session-side half of the cue pool: surfacing and consumption.

Two things happen here, at the two ends of a turn.

**Surfacing.** A T6 provider asks for the best pending cue of its type,
applies its own gate to the payload, and if it renders the cue it says so.
That marks the row ``surfaced`` and stashes it for post-turn. Marking is
separate from picking on purpose: a cue that was inspected and rejected
must not spend one of its two surfacings.

**Consumption.** After the turn, we ask whether Aiko actually used the
cue. Before the pool this question was never asked -- a cue was retired
the moment its block rendered, so ignoring one and acting on one were
indistinguishable. The verdict is two cheap local tests
(:mod:`app.core.memory.echo_detector`) against the cue's *subject*, never
an LLM: post-turn is not a place to spend a generation.

Why the subject rather than the cue line: a cue reads "we haven't talked
about film photography in ages", and almost every word of that is framing
that will never appear in Aiko's reply. What identifies the cue is ``film
photography``. Matching the sentence would dilute the overlap toward a
miss on exactly the turns where she used the cue perfectly.

And why it takes two stages for some types: if she asks about X and the
user answers about Y, she asked and got nothing. The curiosity is not
satisfied, so the cue has to survive -- see ``CuePolicy.fulfilment``.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from app.core.infra import timephrase
from app.core.conversation.question_balance import CURIOSITY_CUE_TYPES
from app.core.memory import echo_detector
from app.core.proactive.cue_accounting import (
    CUE_POLICIES,
    FULFILMENT_ANSWERED,
    FULFILMENT_EITHER,
    FULFILMENT_SPOKEN,
    MATCH_LEXICAL_OR_COSINE,
    MATCH_SCOPE_TURN,
    REASON_CADENCE_BLOCK,
    REASON_NO_STOCK,
    REASON_INELIGIBLE,
    REASON_QUESTION_BALANCE,
    REASON_TOPIC_MISS,
    CuePolicy,
    note_decline,
    policy_for,
)
from app.core.proactive import topic_match
from app.core.proactive.cue_producer import pick_pool_cue

if TYPE_CHECKING:  # pragma: no cover - import-only
    from app.core.proactive.cue_store import CueRow, CueStore


log = logging.getLogger("app.cue_pool")

# Above any real cosine, so a lexical-only policy still has its cosine
# measured and recorded as ``used_evidence`` while never being decided by
# it. That record is the calibration data the conservative types need
# before they can be promoted to ``lexical_or_cosine`` on evidence.
_UNREACHABLE_COSINE = 2.0

# Ceiling on the per-turn eavesdrop scan. Inventory targets are single
# digits, so this is slack rather than a real limit -- it exists so a
# pathological pool cannot turn a post-turn hook into a table scan.
_EITHER_PARTY_SCAN = 20

# A cue drafted inside this window is close enough to "just now" that
# saying when it was noticed would be noise. Past it, the gap is worth
# disclosing: cue text is frozen at draft time and pending rows have been
# observed surfacing up to 44 hours later.
_DRAFT_AGE_DISCLOSE_HOURS = 6.0


def _draft_age_note(created_at: str | None) -> str:
    """Timing of the draft, without assigning an experience to Aiko.

    The pool's whole design is that a worker drafts a line while the user
    is away and it waits for a fitting moment -- but the line is written
    in the present tense of the draft. Surfaced a day later, "you've been
    wondering how his interview went" reads as a thought she is having
    right now, and she relays it as fresh news.

    Disclosing the lag is cheaper and safer than rewriting the sentence:
    the text keeps whatever nuance the worker gave it, and Aiko is simply
    told how old the thought is so she can pitch it accordingly.
    """
    when = timephrase.parse_iso(created_at)
    if when is None:
        return ""
    now = timephrase.utcnow()
    if (timephrase.to_aware(now) - when) < timedelta(
        hours=_DRAFT_AGE_DISCLOSE_HOURS
    ):
        return ""
    return (
        "\nTiming only: This thought was recorded "
        f"{timephrase.humanize_past(str(created_at), now)}. "
        "Mention when only if it matters. No event time or reason follows from that."
    )


class CuePoolMixin:
    """Mixed into :class:`~app.core.session.session_controller.SessionController`."""

    # ── surfacing ─────────────────────────────────────────────────────

    def _cue_pool_store(self) -> "CueStore | None":
        return getattr(self, "_cue_store", None)

    def take_pool_cue(
        self,
        cue_type: str,
        *,
        relevant: Callable[[dict[str, Any]], bool] | None = None,
        force: bool = False,
        note_as: str | None = REASON_TOPIC_MISS,
        user_text: str = "",
        cue_id: int | None = None,
        claim_block: str | None = None,
        still_valid: Callable[[dict[str, Any]], bool] | None = None,
        eligible: Callable[[dict[str, Any]], bool] | None = None,
    ) -> "CueRow | None":
        """Claim one pending cue for the prompt, or ``None``.

        Marks the row ``surfaced`` and remembers it for the post-turn
        verdict. Callers render ``row.text``; the handling instructions for
        the type ride along separately, appended in T6 by the assembler.

        An empty pick is classified and recorded for G4 accounting right
        here, because this is where the three causes are distinguishable:
        the cadence gate, an empty shelf, and the caller's own predicate
        refusing everything on it. Doing it per-provider is what left nine
        cue types sharing one unreadable ``provider`` reason. ``note_as``
        names the predicate-rejection case -- almost always a topic gate,
        hence the default -- and ``None`` means the caller is doing its own
        accounting and this should stay quiet.

        **The three causes overlap, and the tie-break matters.** A cadence
        hold restricts the pick to cues that have already had a showing,
        which removes most of the shelf before the predicate sees any of
        it. The survivors then fail a topic test, and the old rule -- "any
        rejection means ``note_as``" -- called that a topic miss. It is
        not: the cue was under its own clock, and the shape of the shelf it
        was allowed to draw from was decided by the hold. Since
        ``topic_miss`` counts as an **eligible** decline and
        ``cadence_block`` does not, guessing wrong here inflates the
        denominator that every reach figure is measured against.

        So ``note_as`` now requires that the predicate was the *only*
        thing that refused. That makes it an undercount when both apply,
        which is the safe direction for a number this load-bearing: it is
        the largest bucket in the ledger by an order of magnitude, and the
        five cue types that share one topic gate are read as starving on
        the strength of it.
        """
        store = self._cue_pool_store()
        from app.core.session.surfacing_attempt import current_attempt

        attempt = current_attempt.get()
        seed_turn = user_text or (attempt.user_text if attempt is not None else "")
        continuation_fits = None
        if cue_type == "interest_continuation" and store is not None:
            from app.core.conversation.conversation_situation import declines_interest
            from app.core.proactive.topic_match import topical

            agent = getattr(getattr(self, "_settings", None), "agent", None)
            if bool(getattr(agent, "live_quiet", False)):
                return None
            if not user_text:
                frame = getattr(self, "_current_live_frame", None)
                interaction = getattr(frame, "interaction", None)
                user_text = str(getattr(interaction, "last_user_meaning", ""))
            if not user_text:
                return None
            session_key = str(getattr(self, "session_key", ""))
            declined = declines_interest(user_text)

            def continuation_fits(row):
                return (row.payload.get("session_id") == session_key and not declined
                        and topical(row.subject, user_text)[0])

            if attempt is None or not attempt.preview:
                for candidate in store.pending(cue_type, limit=8):
                    if (candidate.payload.get("session_id") == session_key
                            and not continuation_fits(candidate)):
                        store.expire(candidate.id, evidence="interest_declined_or_topic_changed")
            force = False
        if cue_type == "forward_curiosity":
            original_source_valid = still_valid

            def still_valid(payload):
                if original_source_valid is not None and not original_source_valid(payload):
                    return False
                if payload.get("source") != "future_plan":
                    return True
                from app.core.memory.plan_reports import plan_progress, CLOSED
                from app.core.memory.plan_timing import historical_plan

                memories = getattr(self, "_memory_store", None)
                if memories is None:
                    return True  # No owner available on legacy lightweight hosts.
                try:
                    prior = memories.get(int(payload.get("source_id")))
                except (TypeError, ValueError):
                    return False
                return (prior is not None
                        and not historical_plan(prior)
                        and plan_progress(prior, memories)["status"] not in CLOSED)
        if cue_type in {"knowledge_gap_notice", "curiosity_gradient"}:
            from app.core.proactive.topic_exploration import payload_explorable

            source_valid = still_valid

            def still_valid(payload):
                return ((source_valid is None or source_valid(payload))
                        and payload_explorable(cue_type, payload,
                                               getattr(self, "_topic_graph", None)))
        if cue_type == "associative_wander":
            previous_eligible = eligible

            def eligible(payload):
                from app.core.proactive.cue_quality import connection_usable

                return ((previous_eligible is None or previous_eligible(payload))
                        and connection_usable(payload))
        if cue_type == "curiosity_seed":
            prior_eligible = eligible

            def eligible(payload):
                from app.core.proactive.cue_quality import seed_usable

                return ((prior_eligible is None or prior_eligible(payload))
                        and seed_usable(payload))
        balance = getattr(self, "_question_balance_suppressed", None)
        if cue_type in CURIOSITY_CUE_TYPES and balance is not None and balance():
            note_decline(self, cue_type, REASON_QUESTION_BALANCE)
            return None
        blocked = self._cadence_blocked(cue_type)
        pacing = getattr(self, "_curiosity_pacing_active", None)
        paced = bool(
            not force and cue_type in CURIOSITY_CUE_TYPES
            and pacing is not None and pacing()
        )
        if paced and not user_text:
            recent_messages = getattr(self, "_inner_life_recent_messages", None)
            if recent_messages is not None:
                for message in reversed(recent_messages(2)):
                    if message.role == "user":
                        user_text = message.content
                        break
        user_vec, min_cosine = self._topic_rank_inputs(user_text)
        row_relevant: Callable[["CueRow"], bool] | None = None
        if paced:
            options = self._topic_gate_options()

            def row_relevant(row: "CueRow") -> bool:
                return topic_match.topical(
                    row.subject, user_text,
                    topic_vec=row.embedding, user_vec=user_vec,
                    min_cosine=min_cosine,
                    extra_stop=options.extra_stop,
                    drop_stopwords=options.drop_stopwords,
                )[0]

        def hypothesis_source_valid(row):
            if row.cue_type != "concept_hypothesis":
                return True
            from app.core.concepts.hypothesis_quality import cue_target_valid

            return cue_target_valid(row.payload, label=row.subject,
                                    concepts=getattr(self, "_concept_store", None),
                                    hypotheses=getattr(self, "_hypothesis_store", None))

        pacing_relevant = row_relevant
        eligibility_filtered = 0

        def row_relevant(row):
            # Relevance only chooses among admissible moves. A cosine (or debug
            # force) must not override source validity or conversational eligibility.
            nonlocal eligibility_filtered
            if continuation_fits is not None and not continuation_fits(row):
                eligibility_filtered += 1
                return False
            if cue_type == "curiosity_seed" and attempt is not None and cue_id is None:
                # The seed renderer draws twice. A staged first pick is still pending
                # in SQLite until the final prompt commits. Keep other routes eligible.
                if attempt.claim_for_block(self, row.id, "curiosity_seeds_block"):
                    eligibility_filtered += 1
                    return False
            if cue_type == "curiosity_seed" and seed_turn:
                from app.core.proactive.curiosity_answer import hold_seed_for_turn

                if hold_seed_for_turn(row, seed_turn):
                    eligibility_filtered += 1
                    return False
            if (not hypothesis_source_valid(row)
                    or (eligible is not None and not eligible(row.payload))
                    or (still_valid is not None and not still_valid(row.payload))):
                eligibility_filtered += 1
                return False
            return pacing_relevant is None or pacing_relevant(row)

        pick = pick_pool_cue(
            store,
            cue_type,
            relevant=relevant,
            row_relevant=row_relevant,
            force=force,
            allow_first_claim=force or not blocked,
            user_vec=user_vec,
            min_cosine=min_cosine,
            cue_id=cue_id,
        )
        row = pick.row
        if row is None or store is None:
            if note_as is not None:
                if eligibility_filtered:
                    reason = REASON_INELIGIBLE
                elif pick.filtered:
                    reason = REASON_QUESTION_BALANCE
                elif pick.held_for_cadence:
                    # The hold shrank the shelf before the gate ran, so
                    # whatever the gate then said is downstream of it.
                    reason = REASON_CADENCE_BLOCK
                elif pick.rejected:
                    reason = note_as
                elif blocked and not force:
                    reason = REASON_CADENCE_BLOCK
                else:
                    reason = REASON_NO_STOCK
                note_decline(self, cue_type, reason)
            # The only record of shelf depth that exists: nothing else
            # keeps per-turn availability, so a decline that is really a
            # thin-shelf problem is otherwise indistinguishable from a
            # gate problem when read back later.
            log.debug(
                "cue pick empty: type=%s shelf=%d held=%d rejected=%d filtered=%d "
                "blocked=%s",
                cue_type,
                pick.considered,
                pick.held_for_cadence,
                pick.rejected,
                pick.filtered,
                blocked,
            )
            return None
        def commit_claim():
            if store.available(row.id) is None:
                raise ValueError("cue_unavailable")
            if not hypothesis_source_valid(row):
                raise ValueError("cue_source_changed")
            if eligible is not None and not eligible(row.payload):
                raise ValueError("cue_ineligible")
            if still_valid is not None and not still_valid(row.payload):
                raise ValueError("cue_source_changed")
            if not store.mark_surfaced(row.id):
                raise RuntimeError("cue_claim_failed")
            self._register_surfaced_cue(row)

        if attempt is not None:
            policy = self._policy_for(cue_type)
            attempt.stage(
                self, row, commit_claim,
                block=(
                    claim_block or (
                        "live_talk_about_block" if cue_id is not None
                        else getattr(policy, "block", "")
                    )
                ),
            )
        else:
            commit_claim()
        if pick.admitted > 1 or pick.arm == topic_match.ARM_COSINE:
            # Only when the choice was real. Logged because H43's whole
            # claim is that picking among nominal matches on relevance
            # beats picking on recency, and that is only checkable if the
            # size of the choice and the winning margin are on the record.
            log.info(
                "cue pick: type=%s arm=%s cos=%s admitted=%d shelf=%d "
                "subject=%r",
                cue_type,
                pick.arm,
                f"{pick.cosine:.3f}" if pick.cosine is not None else "-",
                pick.admitted,
                pick.considered,
                row.subject[:60],
            )
        # K-time10. The note goes on a copy: the registered row is what
        # post-turn accounting judges, and it should see the cue exactly
        # as its producer wrote it rather than with our parenthetical
        # glued on.
        note = _draft_age_note(row.created_at)
        if note:
            return replace(row, text=f"{row.text}{note}")
        return row

    def _queue_pool_cue(
        self,
        cue_type: str,
        subject: str,
        text: str,
        *,
        payload: dict[str, Any] | None = None,
        hold_hours: float = 0.0,
    ) -> bool:
        """Queue a cue the turn path detected, ``pending``, under its TTL.

        The session-side twin of :meth:`CueProducer.publish`. Most cues
        are drafted by a worker while the user is away, but a couple are
        noticed post-turn -- a contradiction only exists once Aiko has
        said the contradicting thing -- and those have no worker to route
        through.

        Distinct from :meth:`record_surfaced_cue`, which writes a row that
        is *already* in the prompt. This one is written a turn early and
        waits to be claimed, which is what the ordinary pool cues do.

        ``hold_hours`` seals it for longer than that: a cue that has to
        ripen before it is worth saying, rather than one merely waiting
        its turn.
        """
        store = self._cue_pool_store()
        if store is None:
            return False
        policy = self._policy_for(cue_type)
        try:
            cue_id = store.add(
                cue_type,
                subject,
                text,
                payload=payload,
                ttl_hours=policy.ttl_hours if policy is not None else None,
                hold_hours=hold_hours,
            )
        except Exception:
            log.debug("cue queue failed: type=%s", cue_type, exc_info=True)
            return False
        return bool(cue_id)

    def record_surfaced_cue(
        self,
        cue_type: str,
        subject: str,
        text: str,
        *,
        payload: dict[str, Any] | None = None,
        ttl_hours: float | None = None,
    ) -> "CueRow | None":
        """Log a cue that was chosen at render time, already ``surfaced``.

        The pool's other entry point assumes a worker drafted the cue in
        advance and the prompt merely claims one. Several cues cannot work
        that way: they are armed by an event carrying no content -- a typed
        gap stores a duration and nothing else -- and *which* reflection or
        journal entry gets used is picked when the block renders, against
        the message being answered. Drafting ahead would throw that
        query-awareness away.

        So the row is written at the moment it surfaces. Everything after
        that point is shared: the same post-turn matching decides whether
        Aiko used it, and a miss releases it back to ``pending`` where the
        block's next render finds it via :meth:`take_pool_cue`. That is
        what turns a one-shot slot into something with retries.
        """
        store = self._cue_pool_store()
        if store is None:
            return None
        try:
            cue_id = store.add(
                cue_type,
                subject,
                text,
                payload=payload,
                ttl_hours=ttl_hours,
            )
            if not cue_id:
                return None
            # Read before marking, matching what ``take_pool_cue``
            # stashes: post-turn counts this surfacing itself, and a row
            # carrying it already would have the cue expire a turn early.
            row = store.get(cue_id, with_embedding=True)
            store.mark_surfaced(cue_id)
        except Exception:
            log.debug(
                "cue record_surfaced failed: type=%s", cue_type, exc_info=True,
            )
            return None
        if row is None:
            return None
        self._register_surfaced_cue(row)
        return row

    def _cadence_blocked(self, cue_type: str) -> bool:
        """Is this type too soon off its last surfacing to open a new cue?

        Rarity used to be a side effect of production: a worker drafting
        one entry a fortnight surfaced one a fortnight, and no gate was
        needed because there was never a second cue to reach for. Stocking
        the shelf against an inventory target removes that accident, so
        the types whose whole character is scarcity carry a
        ``surface_cooldown_hours`` and this is where it is spent.

        Reads the pool rather than a watermark of its own. Every row
        already records ``last_surfaced_at``, so the newest of them is the
        answer, and a second source of truth for the same fact is exactly
        the kind of drift the pool was built to end.
        """
        policy = self._policy_for(cue_type)
        hours = float(getattr(policy, "surface_cooldown_hours", 0.0) or 0.0)
        if policy is None or hours <= 0.0:
            return False
        store = self._cue_pool_store()
        if store is None:
            return False
        try:
            last = timephrase.parse_iso(store.last_surfaced_at(cue_type))
        except Exception:
            log.debug("cue cadence read failed: type=%s", cue_type, exc_info=True)
            return False
        if last is None:
            return False
        return timephrase.utcnow() - last < timedelta(hours=hours)

    def _register_surfaced_cue(self, row: "CueRow") -> None:
        """Remember a row for this turn's post-turn verdict."""
        pending = getattr(self, "_surfaced_pool_cues", None)
        if pending is None:
            pending = []
            self._surfaced_pool_cues = pending
        pending.append(row)

    # ── consumption, stage A: did Aiko raise it? ──────────────────────

    def _settle_pool_cues(
        self,
        *,
        user_text: str,
        assistant_text: str,
        reply_vec: Any = None,
        turn_vec: Any = None,
        turn_vec_provider: Callable[[], Any] | None = None,
        assistant_message_id: int | None = None,
        user_message_id: int | None = None,
    ) -> None:
        """Judge every cue that reached this turn's prompt.

        Post-turn already has the reply vector. Resolve the combined turn
        vector only if a whole-turn cue has an embedding to compare. The
        provider can reuse the vector computed by the gap resolver.
        """
        surfaced = list(getattr(self, "_surfaced_pool_cues", None) or [])
        self._surfaced_pool_cues = []
        store = self._cue_pool_store()
        if store is None:
            return
        eavesdrop = self._either_party_pending(store, skip=surfaced)
        if not surfaced and not eavesdrop:
            return

        reply_tokens = echo_detector.tokens(assistant_text or "")
        turn_tokens = reply_tokens | echo_detector.tokens(user_text or "")
        now = timephrase.utcnow()
        for row, was_surfaced in (
            [(row, True) for row in surfaced]
            + [(row, False) for row in eavesdrop]
        ):
            policy = self._policy_for(row.cue_type)
            if policy is None:
                continue
            if row.cue_type == "long_arc_callback" and row.payload.get("repair_revision"):
                from app.core.memory.detail_repair import record_ask

                if (not record_ask(self, row, assistant_message_id)
                        and (saved := store.get(row.id)) and saved.state == "surfaced"):
                    if store.expire(row.id, evidence="repair_not_asked") and assistant_message_id:
                        store.record_feedback(row.id, "not_asked",
                                              assistant_message_id=assistant_message_id)
                continue
            if row.cue_type == "curiosity_seed":
                from app.core.proactive.cue_quality import draft_contrast_text, draft_excerpt_shared

                if draft_contrast_text(row.payload):
                    drafts = row.payload["quality"]["drafts"]
                    if draft_excerpt_shared(drafts, assistant_text or ""):
                        self._mark_cue_used(store, row, evidence="writing_excerpt_shared")
                    elif was_surfaced:
                        self._retire_or_retry(store, row, policy, evidence="no_writing_excerpt")
                    continue
            whole_turn = policy.match_scope == MATCH_SCOPE_TURN
            if whole_turn and row.embedding is not None and turn_vec_provider is not None:
                if turn_vec is None:
                    turn_vec = turn_vec_provider()
                turn_vec_provider = None
            verdict = self._match_cue(
                row,
                policy,
                tokens=turn_tokens if whole_turn else reply_tokens,
                text_vec=turn_vec if whole_turn else reply_vec,
            )
            evidence = self._verdict_evidence(verdict)
            asked_text = assistant_text[:1000]
            verified_curiosity_ask = False
            if row.cue_type == "curiosity_seed":
                question = str(row.payload.get("prompt_text") or row.text)
                if "?" in question:
                    from app.core.proactive.curiosity_answer import specific_ask, volunteered_answer

                    answered = volunteered_answer(row.subject, question, user_text, verdict)
                    if user_message_id and not answered:
                        from app.core.proactive.curiosity_progress import record

                        if record(row, store, getattr(self, "_chat_db", None),
                                  getattr(self, "session_key", None), user_message_id,
                                  user_text, verdict):
                            self._mark_cue_used(store, row, evidence="answered/parts")
                            continue
                    if not answered and row.payload.get("about") == "subject":
                        answered = volunteered_answer(
                            row.subject, question, assistant_text, verdict,
                        )
                    if not answered:
                        # A want can still offer a passively expired source.
                        # For an ordinary unsurfaced seed, require the exact ask.
                        from app.core.proactive.curiosity_progress import remaining

                        direction = remaining(row, self) or question
                        exposed = (was_surfaced or row.state == "expired"
                                   or direction.casefold() in assistant_text.casefold())
                        asked_text = (specific_ask(direction, assistant_text, subject=row.subject)
                                      if exposed else "")
                        if not asked_text:
                            if was_surfaced:
                                self._retire_or_retry(store, row, policy, evidence="question_open")
                            continue
                        policy = replace(policy, fulfilment=FULFILMENT_ANSWERED)
                        verified_curiosity_ask = True
            if row.cue_type == "forward_curiosity":
                from app.core.proactive.forward_curiosity_worker import is_hers

                if is_hers(row.payload):
                    # A subject of her own is an offer, not a question waiting
                    # for an answer. This also covers pre-hers journal rows.
                    policy = replace(policy, fulfilment=FULFILMENT_SPOKEN)
            if row.cue_type == "forward_curiosity" and policy.fulfilment == FULFILMENT_ANSWERED:
                from app.core.concepts.hypothesis_expression import question_span

                asked_text = question_span(row.subject, assistant_text)
                if not asked_text:
                    store.record_feedback(
                        row.id, "not_asked", assistant_message_id=assistant_message_id,
                        reason="no_specific_question",
                    )
                    self._retire_or_retry(store, row, policy, evidence="not_asked")
                    continue
            if row.cue_type == "concept_hypothesis":
                from app.core.concepts.hypothesis_expression import hypothesis_question

                asked_text = hypothesis_question(row.payload, assistant_text, fallback=row.subject)
                if not asked_text:
                    if was_surfaced:
                        store.record_feedback(
                            row.id, "not_asked", assistant_message_id=assistant_message_id,
                            reason="no_grounded_question",
                        )
                        self._retire_or_retry(store, row, policy, evidence="not_asked")
                    continue
            if (not verdict.echoed and not verified_curiosity_ask
                    and not (row.cue_type == "concept_hypothesis" and asked_text)):
                if was_surfaced:
                    store.record_feedback(
                        row.id, "not_expressed", assistant_message_id=assistant_message_id,
                    )
                    self._retire_or_retry(
                        store, row, policy, evidence=evidence,
                    )
                continue
            if policy.fulfilment == FULFILMENT_ANSWERED:
                # She raised it. Whether that was worth anything depends on
                # what the user says next -- stage B.
                from app.core.concepts.hypothesis_expression import pair_position
                from app.core.proactive.curiosity_answer import competing_question

                store.mark_asked(row.id, now=now)
                store.patch_payload(row.id, {
                    "asked_message_id": assistant_message_id,
                    "asked_session_id": getattr(self, "session_key", None),
                    "asked_text": asked_text,
                    **({"pair_position": pair_position(assistant_text, asked_text)}
                       if row.cue_type == "concept_hypothesis" else {}),
                    "competing_question": competing_question(
                        asked_text, assistant_text, hunch=row.cue_type == "concept_hypothesis",
                    ),
                    "ask_verified": row.cue_type in {
                        "concept_hypothesis", "forward_curiosity", "curiosity_seed",
                    },
                })
                store.record_feedback(
                    row.id, "no_answer_yet", assistant_message_id=assistant_message_id,
                    observed_at=now.isoformat(),
                )
                self._stamp_hypothesis_ask(row)
                log.info(
                    "cue asked: type=%s subject=%r via=%s",
                    row.cue_type, row.subject[:60], verdict.kind,
                )
                continue
            self._mark_cue_used(store, row, evidence=evidence)

    def _stamp_hypothesis_ask(self, row: "CueRow") -> None:
        """Spend an invented hypothesis's one ask, now that it was asked.

        L30 Phase B allows each invention a single ask, and this is the
        only place that knows the ask happened. The counter used to be
        bumped when the *cue was published* instead, which deadlocked the
        whole lane on the live graph: the shelf surfaces a
        ``concept_hypothesis`` about once a day by policy while the
        proposer queues several, so 22 of 26 cues were never rendered --
        yet every one of their rows counted as asked, which made them
        simultaneously un-re-askable (the ask worker filters
        ``asked_count <= 0``) and un-expirable (TTL skips asked rows).
        Twelve of them then filled ``hypothesis_max_open`` and invention
        stopped for good, reported only as a healthy-looking
        ``skipped: max_open``.

        Best-effort: a missing store or a row deleted since the cue was
        published just means no counter to move.
        """
        try:
            payload = row.payload or {}
            if str(payload.get("target_type") or "") != "hypothesis":
                return
            store = getattr(self, "_hypothesis_store", None)
            if store is None:
                return
            target = store.get(int(payload.get("target_id") or 0))
            if target is None:
                return
            target.asked_count = int(target.asked_count) + 1
            store.update(target)
        except Exception:
            log.debug(
                "hypothesis ask stamp failed: cue=%s", row.id, exc_info=True,
            )

    def _either_party_pending(
        self, store: "CueStore", *, skip: list["CueRow"],
    ) -> list["CueRow"]:
        """Pending ``either_party`` cues that were never in the prompt.

        The one place consumption looks beyond what surfaced, and K9's
        behaviour is the reason: a curiosity seed is spent the moment the
        conversation lands on its subject, no matter who steered it there
        or whether Aiko was ever shown the cue. Holding a seed open for a
        topic the two of them just spent a turn on would be the opposite
        of curiosity.

        Restricted to ``either_party`` because for the other two
        fulfilments an unsurfaced cue genuinely has nothing to answer for
        -- nobody was asked to use it.
        """
        seen = {row.id for row in skip}
        out: list[CueRow] = []
        for cue_type, policy in CUE_POLICIES.items():
            if policy.fulfilment != FULFILMENT_EITHER:
                continue
            try:
                rows = store.pending(
                    cue_type, limit=_EITHER_PARTY_SCAN, with_embedding=True,
                )
            except Exception:
                log.debug(
                    "either-party cue read failed: type=%s",
                    cue_type,
                    exc_info=True,
                )
                continue
            out.extend(row for row in rows if row.id not in seen)
        chat_db = getattr(self, "_chat_db", None)
        if chat_db is not None and hasattr(chat_db, "kv_get"):
            from app.core.conversation.cue_wants import expired_seed_questions

            try:
                out.extend(row for row in expired_seed_questions(chat_db, store)
                           if row.id not in seen)
            except Exception:
                log.debug("seed want read failed", exc_info=True)
        return out

    def _policy_for(self, cue_type: str) -> CuePolicy | None:
        """The type's policy, with the one config key that predates it applied.

        ``agent.curiosity_seed_resolve_threshold`` has been tuning seed
        resolution since K9 shipped; the registry inherited its default
        rather than replacing it, so a user who moved it keeps their value.
        """
        policy = policy_for(cue_type)
        if policy is None or cue_type != "curiosity_seed":
            return policy
        settings = getattr(self, "_settings", None)
        agent = getattr(settings, "agent", None)
        raw = getattr(agent, "curiosity_seed_resolve_threshold", None)
        if raw is None:
            return policy
        try:
            return replace(policy, match_threshold=float(raw))
        except Exception:
            return policy

    @staticmethod
    def _verdict_evidence(verdict: "echo_detector.EchoVerdict") -> str:
        """``kind:score`` for the audit trail, plus the cosine when it adds one.

        ``score`` holds whichever signal decided the verdict, so a lexical
        hit used to record an overlap count and nothing else. That made the
        distribution stored here unusable for the job it is stored for:
        siting the semantic floor means contrasting the cosine on turns the
        lexical test fired with the cosine on turns it missed, and the
        lexical rows carried no cosine to contrast. Appended only where it
        is not already the score, to keep the semantic rows as they were.
        """
        out = f"{verdict.kind}:{verdict.score:.2f}"
        cosine = verdict.cosine
        if cosine is None or verdict.kind == echo_detector.ECHO_SEMANTIC:
            return out
        if verdict.kind == echo_detector.ECHO_NONE and cosine == verdict.score:
            return out
        return f"{out}/cos:{cosine:.2f}"

    def _match_cue(
        self,
        row: "CueRow",
        policy: CuePolicy,
        *,
        tokens: set[str],
        text_vec: Any,
    ) -> echo_detector.EchoVerdict:
        """Lexical against the subject, with cosine only where it means something.

        The cosine is asked for even when the policy will not act on it, so
        it lands in ``used_evidence`` on every verdict. That is the
        calibration data: once a few hundred have accumulated, comparing
        the distribution on turns where lexical fired against turns where
        it did not says where the real floor belongs for the two
        conservative types, and they can be promoted on evidence instead of
        on a guess.

        The first few hundred did not answer that question, because the
        cosine was skipped whenever lexical decided first and the
        lexical-fired arm of the comparison came back empty. It is measured
        unconditionally now; the read is worth retrying once verdicts have
        accumulated under this version.
        """
        # An associative wander is about a *pair*, and the half worth
        # matching is the one the conversation was not already on --
        # recorded by the provider when it picked the cue.
        subject = str(row.payload.get("match_subject") or "") or row.subject
        min_cosine = (
            policy.match_threshold
            if policy.match_mode == MATCH_LEXICAL_OR_COSINE
            else _UNREACHABLE_COSINE
        )
        return echo_detector.detect(
            reply_tokens=tokens,
            item_text=subject,
            min_overlap=policy.min_overlap,
            reply_vec=text_vec,
            item_vec=row.embedding,
            min_cosine=min_cosine,
        )

    # ── consumption, stage B: did the user answer? ────────────────────

    def _settle_awaiting_cues(self, *, user_text: str, user_message_id: int | None = None) -> None:
        """Settle questions Aiko asked on an earlier turn.

        The same two-clock shape
        :class:`~app.core.memory.surfacing_outcome_store.SurfacingOutcomeStore`
        uses -- record against turn N, settle at N+1 -- because the thing
        being measured only exists in the next message.
        """
        store = self._cue_pool_store()
        if store is None:
            return
        try:
            from app.core.proactive.cue_store import STATE_AWAITING

            rows = store.in_state(STATE_AWAITING, with_embedding=True)
        except Exception:
            log.debug("awaiting cue read failed", exc_info=True)
            return
        if not rows:
            return
        user_tokens = echo_detector.tokens(user_text or "")
        user_vec = self._user_vec_for(rows, user_text)
        now = timephrase.utcnow()
        for row in rows:
            asked_session = row.payload.get("asked_session_id")
            if asked_session and asked_session != getattr(self, "session_key", None):
                continue
            if row.cue_type == "long_arc_callback" and row.payload.get("repair_revision"):
                from app.core.memory.detail_repair import settle

                if not user_message_id or user_message_id <= row.payload.get("asked_message_id", 0):
                    continue
                if settle(self, row, user_message_id):
                    self._mark_cue_used(store, row, evidence="memory_repaired")
                else:
                    store.expire(row.id, evidence="repair_left_open")
                saved = store.get(row.id)
                if saved and saved.state in {"used", "expired"}:
                    store.record_feedback(row.id, saved.used_evidence,
                                          assistant_message_id=row.payload["asked_message_id"],
                                          user_message_id=user_message_id)
                continue
            if row.cue_type == "concept_hypothesis":
                # H7: the hypothesis resolver owns this type for the whole
                # awaiting life, including an off-subject hold. Stage B
                # would treat a denial as a satisfied question.
                continue
            policy = self._policy_for(row.cue_type)
            if policy is None:
                continue
            verdict = self._match_cue(
                row, policy, tokens=user_tokens, text_vec=user_vec,
            )
            matched = verdict.echoed
            miss = "unrelated_answer"
            feedback = {}
            if row.cue_type == "curiosity_seed":
                from app.core.conversation.delivery import QUESTION_RECEIPTS, question_delivery
                from app.core.proactive.curiosity_answer import short_answer, volunteered_answer

                question = str(row.payload.get("asked_text") or "")
                matched = volunteered_answer(row.subject, question, user_text, verdict)
                miss = "answer_unconfirmed"
                clear_ask = row.payload.get("ask_verified") and not row.payload.get(
                    "competing_question"
                )
                if not matched and clear_ask and short_answer(question, user_text):
                    delivery = question_delivery(
                        self, row.payload.get("asked_message_id"), question,
                    )
                    feedback["delivery"] = delivery
                    matched = delivery.get("question_delivery") in QUESTION_RECEIPTS
                    miss = "question_delivery_unknown"
                if matched:
                    from app.core.proactive.curiosity_progress import covers_question

                    if not covers_question(row, self, question, user_text, verdict):
                        matched = False
                        miss = "answer_incomplete"
            store.record_feedback(
                row.id, "answer_matched" if matched else miss,
                assistant_message_id=row.payload.get("asked_message_id"),
                user_message_id=user_message_id, observed_at=now.isoformat(), **feedback,
            )
            if matched:
                self._mark_cue_used(
                    store,
                    row,
                    evidence=(f"answered/{self._verdict_evidence(verdict)}" if verdict.echoed
                              else "answered/direct"),
                )
                continue
            if row.ask_count >= policy.max_asks:
                # Closing this one question makes no claim about the user's interests.
                evidence = "curiosity_let_go" if row.cue_type == "curiosity_seed" else "max_asks"
                store.expire(row.id, evidence=evidence)
                log.info(
                    "cue expired unanswered: type=%s subject=%r asks=%d",
                    row.cue_type, row.subject[:60], row.ask_count,
                )
                continue
            store.release(
                row.id,
                not_before=now
                + timedelta(hours=max(0.0, policy.reask_cooldown_hours)),
                evidence="unanswered",
            )

    def _topic_gate_options(self) -> topic_match.GateOptions:
        """Strictness and names for the lexical arm of the topic gate (H47).

        The names are the reason this lives on the session rather than in
        :mod:`~app.core.proactive.topic_match`: they are user-configurable,
        and they matter more than their two entries suggest. Cue subjects
        are written *about* the two of them -- "jacob's technical projects"
        -- and he addresses her by name constantly, which made ``aiko`` the
        fourth-largest false-match carrier in the corpus at 580 hits.

        Built per call rather than cached because it is a two-field read
        and caching it would mean a settings change needed a restart to
        take effect, which is exactly the kind of staleness that makes an
        A/B unreadable.
        """
        agent = getattr(getattr(self, "_settings", None), "agent", None)
        if not bool(getattr(agent, "cue_topic_stoplist", True)):
            return topic_match.GateOptions.shipped()
        assistant = getattr(getattr(self, "_settings", None), "assistant", None)
        names = (
            str(getattr(assistant, "name", "") or ""),
            str(getattr(assistant, "user_name", "") or ""),
        )
        return topic_match.GateOptions(
            drop_stopwords=True,
            extra_stop=tuple(n.strip().lower() for n in names if n.strip()),
        )

    def _topic_rank_inputs(
        self, user_text: str,
    ) -> tuple[Any, float | None]:
        """``(user_vec, min_cosine)`` for ranking this turn's candidates.

        One embed per turn in the worst case, and usually zero extra: the
        embedder caches on the text, and the five topic-gated providers all
        pass the same message. Returning ``(None, None)`` is a full
        fall-back to the pre-H43 first-past-the-post pick, so every reason
        this can fail -- no embedder, memory off, a message too short to
        mean anything, the setting turned off -- degrades to the behaviour
        that shipped rather than to no cue at all.
        """
        agent = getattr(getattr(self, "_settings", None), "agent", None)
        if not bool(getattr(agent, "cue_topic_ranking", True)):
            return None, None
        text = (user_text or "").strip()
        if len(text) < 4:
            return None, None
        embedder = getattr(self, "_embedder", None)
        if embedder is None:
            return None, None
        try:
            vec = embedder.embed(text[:2000])
        except Exception:
            log.debug("cue topic embed failed", exc_info=True)
            return None, None
        raw = getattr(agent, "cue_topic_min_cosine", None)
        try:
            floor = (
                topic_match.DEFAULT_MIN_COSINE if raw is None else float(raw)
            )
        except (TypeError, ValueError):
            floor = topic_match.DEFAULT_MIN_COSINE
        # Negative disables the additive arm while leaving ranking on.
        return vec, (None if floor < 0 else floor)

    def _user_vec_for(self, rows: list["CueRow"], user_text: str) -> Any:
        """Embed the user's message, but only if a cue could use it.

        The one embed in the cue path that post-turn does not already
        have in hand: stage A rides the reply and turn vectors, and this
        is a different text. It is affordable because ``awaiting`` rows
        only exist on turns after Aiko actually asked something, so the
        common case skips it entirely -- and among those, only the types
        whose policy trusts cosine make it worth the round-trip.
        """
        text = (user_text or "").strip()
        if len(text) < 4:
            return None
        wants_cosine = any(
            (policy_for(row.cue_type) or CuePolicy(name="")).match_mode
            == MATCH_LEXICAL_OR_COSINE
            and row.embedding is not None
            for row in rows
        )
        if not wants_cosine:
            return None
        embedder = getattr(self, "_embedder", None)
        if embedder is None:
            return None
        try:
            return embedder.embed(text)
        except Exception:
            log.debug("awaiting cue user embed failed", exc_info=True)
            return None

    # ── shared transitions ────────────────────────────────────────────

    def _retire_or_retry(
        self,
        store: "CueStore",
        row: "CueRow",
        policy: CuePolicy,
        *,
        evidence: str,
    ) -> None:
        """She did not raise it. One more chance, then it goes."""
        if row.surfaced_count + 1 >= policy.max_surfacings:
            store.expire(row.id, evidence=f"max_surfacings/{evidence}")
            return
        store.release(row.id, evidence=evidence)

    def _mark_cue_used(
        self, store: "CueStore", row: "CueRow", *, evidence: str,
    ) -> None:
        if not store.mark_used(row.id, evidence=evidence):
            return
        log.info(
            "cue used: type=%s subject=%r after %d surfacing(s) [%s]",
            row.cue_type, row.subject[:60], row.surfaced_count, evidence,
        )
        self._broadcast_cue_pool_update(row)

    # ── the Cues panel ────────────────────────────────────────────────

    def list_cue_pool(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        cue_type: str | None = None,
        state: str | None = None,
    ) -> dict[str, Any]:
        """Paginated pool page plus the per-type scoreboard.

        Both halves in one response because the panel needs them
        together and they come from the same table: the rows say what
        Aiko is holding, ``stats`` says whether holding it is working.
        """
        store = self._cue_pool_store()
        if store is None:
            return {
                "cues": [],
                "count": 0,
                "total": 0,
                "stats": [],
                "types": sorted(CUE_POLICIES),
                "enabled": False,
            }
        rows = store.list_for_user(
            cue_type=cue_type, state=state, limit=limit, offset=offset,
        )
        return {
            "cues": [row.as_dict() for row in rows],
            "count": len(rows),
            "total": store.count_for_user(cue_type=cue_type, state=state),
            "stats": store.stats(),
            "types": sorted(CUE_POLICIES),
            "enabled": True,
        }

    def cue_pool_cadence(self, cue_type: str) -> dict[str, Any]:
        """Where a type stands against its surfacing cooldown.

        For the per-feature MCP state tools, which used to read a
        ``last_fired_at`` watermark of their own. That watermark is gone
        for the types whose pacing moved onto ``CuePolicy``, so this is
        the replacement answer to the question those tools were really
        asking: may Aiko open a new one of these right now, and if not,
        what is she waiting on.
        """
        policy = self._policy_for(cue_type)
        store = self._cue_pool_store()
        last: str | None = None
        if store is not None:
            try:
                last = store.last_surfaced_at(cue_type)
            except Exception:
                log.debug(
                    "cue cadence read failed: type=%s", cue_type, exc_info=True,
                )
        return {
            "surface_cooldown_hours": float(
                getattr(policy, "surface_cooldown_hours", 0.0) or 0.0
            ),
            "last_surfaced_at": last,
            "blocked": self._cadence_blocked(cue_type),
        }

    def discard_cues(self, cue_type: str | None = None) -> int:
        """Retire every live cue of a type, returning how many.

        For the debug surfaces that used to wipe a feature's private kv
        key. Rows are marked ``expired`` rather than deleted, so the
        scoreboard still shows they existed and a subject Aiko already
        spent stays spent -- clearing the shelf should not also hand her
        permission to re-raise everything that was on it.
        """
        store = self._cue_pool_store()
        if store is None:
            return 0
        cleared = 0
        try:
            for state in ("pending", "surfaced", "awaiting"):
                for row in store.in_state(state, cue_type=cue_type, limit=500):
                    if store.expire(row.id, evidence="discarded"):
                        cleared += 1
        except Exception:
            log.debug("cue discard failed: type=%s", cue_type, exc_info=True)
        return cleared

    def cue_pool_stats(self) -> list[dict[str, Any]] | None:
        """The per-type scoreboard on its own, for the MCP debug view.

        Separate from :meth:`list_cue_pool` because the debug tool wants
        the aggregate without paging a single row. ``None`` means there
        is no pool at all, which an empty list would not distinguish
        from a pool nobody has written to yet.
        """
        store = self._cue_pool_store()
        if store is None:
            return None
        return store.stats()

    # ── live updates for the Cues panel ───────────────────────────────

    def add_cue_pool_listener(
        self, callback: Callable[[dict[str, Any]], None],
    ) -> None:
        listeners = getattr(self, "_cue_pool_listeners", None)
        if listeners is None:
            listeners = []
            self._cue_pool_listeners = listeners
        if callback and callback not in listeners:
            listeners.append(callback)

    def _broadcast_cue_pool_update(self, row: "CueRow") -> None:
        """Tell the UI a cue was just spent.

        The only live event the pool sends from the turn path --
        everything else is fetch-on-open, since churn is low and workers
        only write while the user is away. This one earns its wire
        because watching a cue flip to ``used`` in the same beat Aiko
        uses it is the clearest possible demonstration that the
        mechanism works.
        """
        payload = dict(row.as_dict())
        payload["state"] = "used"
        self._notify_cue_pool_added(payload)

    def _notify_cue_pool_added(self, payload: dict[str, Any]) -> None:
        """Fan one cue-shaped payload out to the panel listeners."""
        for listener in list(getattr(self, "_cue_pool_listeners", None) or []):
            try:
                listener(dict(payload))
            except Exception:
                log.debug("cue pool listener raised", exc_info=True)


__all__ = ["CuePoolMixin"]
