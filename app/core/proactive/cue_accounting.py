"""Did the cue this worker produced ever reach Aiko? (G4)

There are 50-odd workers on the
:class:`~app.core.proactive.idle_worker_scheduler.IdleWorkerScheduler`,
many of them making LLM calls, and until now nothing could answer the only
question that matters about any of them. We could see that a worker **ran**
-- ``get_idle_workers_status`` reports overdue seconds, a duration EMA,
error counts -- but not that it **mattered**.

The gap is structural rather than a missing dashboard. A worker writes a
finding to a ``kv_meta`` journal ring; a T6 provider later decides whether
to render it, usually behind a topic gate that returns ``""`` when the live
conversation has moved on; the four gap cues run a priority mutex where
only one may fire; ``_question_balance_suppressed`` vetoes several more.
Every one of those is a legitimate design decision, and every one of them
discards work **without leaving a trace** -- so a worker whose gate never
matches is indistinguishable from one quietly doing its job. Cooldowns and
daily caps are all hand-picked constants with no evidence behind them,
LLM-calling workers can burn budget producing cues that are structurally
unreachable, and there is no way to retire a cue type that does not work.

The armed-to-surfaced ratio is the diagnostic that did not exist
------------------------------------------------------------------
"Armed" here means *there was material waiting* -- not that a worker ran.
That distinction is the whole point: a worker that runs every ten minutes
and writes a finding every time is not producing nine wasted findings, it
is producing one that gets through and eight that were superseded.

Rather than instrument ~50 workers at their write sites, arming is read
back out of the state the providers themselves consult: the journal ring
and its ``<feature>.last_surfaced_at`` watermark. If the newest ring entry
is not the one the watermark names, there is unsurfaced material -- the
cue is armed. This is deliberately the *provider's own* definition of
"something to say", so the ratio cannot drift away from what the provider
actually saw.

Two arming paths, because there are two kinds of cue
----------------------------------------------------
- **Journal-backed** (most of them) -- a ring in ``kv_meta`` plus a
  watermark, as above.
- **Slot-backed** (the four gap cues) -- ``turning_over``,
  ``sleep_return``, ``away_activities`` and ``forward_curiosity`` are armed
  post-turn by writing a gap duration onto an in-memory
  ``_pending_*_seconds`` attribute. Nothing is journalled, so arming is
  read straight off the session.

``away_activities`` and ``forward_curiosity`` are **both** -- a slot arms
the opportunity and a journal supplies the content -- so they are armed
only when both agree, which matches what their providers require to fire.

On the gap-cue mutex, which is not a lottery
--------------------------------------------
The backlog called this a "one-of lottery". It is not: it is a
deterministic priority order (``turning_over`` -> ``sleep_return`` ->
``away_activities`` -> ``forward_curiosity``) enforced by the shared
``_gap_cue_surfaced`` flag. So the loser is not random -- the *same* cue
loses every time both are armed, which is a systematic bias and a far more
actionable finding than noise. Recording ``lost_priority`` against the
winner's name is what makes it visible.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("app.cue_accounting")


# ── outcomes and decline reasons ──────────────────────────────────────

OUTCOME_SURFACED = "surfaced"
OUTCOME_DECLINED = "declined"

# Structural declines -- the cue had something to say and the *assembly*
# refused it, for reasons visible from outside the provider. These are the
# ones worth having first: they are the machinery overruling the content,
# which is exactly the class of decision that was invisible.
REASON_LOST_PRIORITY = "lost_priority"
REASON_QUESTION_BALANCE = "question_balance"
# The provider declined for its own reasons and did not say which. Still
# the fallback, so an armed-but-unsurfaced cue is never unaccounted -- but
# a provider that reaches for it is one nobody can debug. It was 86% of
# `concept_hypothesis`'s 342 declines, which is how a cue type ran at a
# 1.5% spend rate for months with no readable cause (H7).
REASON_PROVIDER = "provider"

# ── provider-set reasons ──────────────────────────────────────────────
# What the provider itself knows and the assembler cannot see. Set at the
# bail point via :func:`note_decline`; the first one recorded wins, since
# that is the gate that actually decided.
#
# Deliberately a small closed vocabulary rather than free text. These are
# counted and compared across cue types -- "which of the seven providers
# is losing its cues to a cadence knob" is the question the split exists
# to answer, and it only stays answerable if the buckets are shared.

# Nothing in stock cleared the *topical* gate: the cue had material, but
# not about anything the live message is about.
REASON_TOPIC_MISS = "topic_miss"
# Reflections exist but none fall inside the picker's configured age window.
REASON_AGE_WINDOW = "age_window"
# Stock existed and was topical enough, but nothing cleared the weight
# bar the provider applies before spending a slot.
REASON_IMPORTANCE_FLOOR = "importance_floor"
# A cooldown, watermark or minimum-gap said not yet. About the clock
# rather than the content.
REASON_CADENCE_BLOCK = "cadence_block"
# The pool or ring came back empty at the moment of asking. Distinct from
# unarmed: the snapshot saw stock and it was gone or unusable by
# assembly, which is a supply-timing finding rather than a gate.
REASON_NO_STOCK = "no_stock"
REASON_INELIGIBLE = "ineligible"
# The slot was armed, but the source corpus had no candidates to pick.
REASON_NO_CANDIDATES = "no_candidates"
# Another lane already claimed this material in the same assembly, so the
# cue stood down to avoid saying the same thing twice.
REASON_CROSS_LANE = "cross_lane"
# The cue waits for a conversational condition -- a K18 standing lull --
# and the conversation was still moving. Named apart from
# ``cadence_block`` because the two are the same word for opposite
# findings: a clock resolves itself by waiting, a lull may simply never
# come. ``dormant_interest`` reported both as a cadence and read as "never
# in play", which hid the actual question (does the conversation ever go
# quiet enough?) behind a knob (is the cooldown too long?).
REASON_NO_OPENING = "no_opening"

# ── which declines were ever a missed chance ───────────────────────────
# Armed says the cue had something to say. It does not say Aiko could
# have said it, and for the scarce types those are wildly different
# numbers: ``self_callback`` carries a ten-day ``surface_cooldown_hours``,
# so on 96 armed turns it was inside its own cooldown on nearly all of
# them and its 2% reach rate is the design working exactly as specified.
# Reading that as a broken cue is how H30's first pass mistook four
# healthy cues for starving ones.
#
# So the reach view needs a second denominator: the turns where the cue
# was *eligible* and still did not surface. A reason belongs here when it
# means the cue never had a chance this turn:
#
# - ``cadence_block`` -- its own clock said not yet. The rarity is the
#   feature; counting it as a miss makes every rare cue look broken.
# - ``question_balance`` -- K47 vetoed the question-shaped cues
#   wholesale, which is a fact about the turn rather than about this cue.
# - ``no_opening`` -- the cue waits for a lull and the conversation was
#   moving. Not the cue's to fix, and not a chance it passed up.
# - ``no_stock`` -- arming and claiming disagreed. There was nothing to
#   put in the prompt, so there was nothing to decline.
#
# Everything else stays in the eligible denominator, because it is the
# cue (or its lane) making a judgement it could have made differently:
# ``topic_miss`` is the gate that a structurally unreachable cue fails
# forever and is exactly what the ratio exists to find; ``lost_priority``
# is a real competition it entered and lost; ``importance_floor`` and
# ``cross_lane`` are judgements on live material. ``provider`` stays too,
# deliberately -- an undiagnosed decline must never be able to flatter
# the number by disappearing from the denominator.
INELIGIBLE_REASONS: frozenset[str] = frozenset({
    REASON_CADENCE_BLOCK,
    REASON_NO_OPENING,
    REASON_NO_STOCK,
    REASON_INELIGIBLE,
    REASON_NO_CANDIDATES,
    REASON_QUESTION_BALANCE,
})


def is_eligible_decline(reason: str) -> bool:
    """Was this decline a turn the cue could have surfaced on?

    Reasons are stored with a suffix in one case (``lost_priority:<cue>``
    names the winner), so this compares on the part before the colon
    rather than on equality -- a check that silently stopped matching
    when the winner's name was appended would quietly move every mutex
    loss into whichever bucket the default is.
    """
    head = str(reason or "").split(":", 1)[0]
    return head not in INELIGIBLE_REASONS


_PROVIDER_REASONS = "_cue_provider_reasons"


def note_decline(session: Any, cue: str, reason: str) -> None:
    """Record *why* a provider stood down, for this turn's accounting.

    Called from the bail points inside a T6 provider, whose reasons are
    invisible to the block-chars attribution that derives everything
    else. First writer wins: a provider walks its gates in order, so the
    first one to refuse is the one that decided, and a later gate the cue
    would also have failed is not what happened to it.

    Best-effort by construction -- accounting must never be able to break
    an assembly.
    """
    try:
        from app.core.session.surfacing_attempt import current_attempt

        attempt = current_attempt.get()
        if attempt is not None:
            attempt.declines.setdefault(str(cue), str(reason))
        notes = getattr(session, _PROVIDER_REASONS, None)
        if notes is None:
            notes = {}
            setattr(session, _PROVIDER_REASONS, notes)
        notes.setdefault(str(cue), str(reason))
    except Exception:
        log.debug("cue decline note failed", exc_info=True)


def take_decline_notes(session: Any) -> dict[str, str]:
    """Drain the turn's provider reasons. Clearing is the point: a note
    left behind would be attributed to the next assembly, where the cue
    may well have surfaced."""
    try:
        notes = dict(getattr(session, _PROVIDER_REASONS, None) or {})
        setattr(session, _PROVIDER_REASONS, {})
        return notes
    except Exception:
        log.debug("cue decline drain failed", exc_info=True)
        return {}


@dataclass(frozen=True, slots=True)
class CueSpec:
    """How to tell whether one cue had something to say.

    ``journal_key`` / ``watermark_key`` describe the ring-plus-watermark
    pattern; ``slot_attr`` names the in-memory pending attribute. A cue may
    set either or both -- when both are set, both must indicate material,
    matching what the provider itself requires.
    """

    name: str
    journal_key: str = ""
    watermark_key: str = ""
    slot_attr: str = ""
    # True for the four cues that contend for the single gap-cue slot, in
    # the priority order they appear in ``GAP_CUE_ORDER``.
    gap_cue: bool = False
    # An extra, independent way to be armed, for a cue whose material is
    # a live fact about the world rather than a ring, a watermark or a
    # pending slot. OR'd in like a pool retry row; see ``armed_cues``.
    #
    # It exists because the three declarative shapes above are all
    # *proxies*, and a proxy that disagrees with the provider produces a
    # ratio about the wrong population. ``caught_mid_activity`` armed on
    # ``away_activities``' gap slot while its provider ignores that slot
    # entirely and asks whether a beat is open right now, so "armed" was
    # counting returns rather than opportunities.
    armed_when: "Callable[[Any], bool] | None" = None


# The gap cues in the order the assembler runs them. Order is the
# mechanism, not documentation -- earlier entries win the mutex.
#
# ``concept_hypothesis`` sits last on purpose: probing a belief about the
# user is the heaviest thing she can open a gap with, so it yields to
# every lighter beat. It is also the only dual-mode entry -- it can reach
# the prompt on topic *without* the gap slot -- which is why its spec
# carries no ``slot_attr``; see the note there.
# ``caught_mid_activity`` sits above ``away_activities`` because the two
# make contradictory claims -- one that a beat finished, one that it is
# still running -- and only the first is checkable: an open beat is a
# live fact about the world state, not a journal entry about the past.
# It also fires far less often (only when a return lands inside a beat's
# window), so giving it precedence costs the lighter cues very little.
GAP_CUE_ORDER: tuple[str, ...] = (
    "turning_over",
    "sleep_return",
    "caught_mid_activity",
    "away_activities",
    "forward_curiosity",
    "concept_hypothesis",
)


def _gap_rank(cue: str) -> int:
    """Position in :data:`GAP_CUE_ORDER`; unknown names sort last.

    Only the mutex attribution needs this, and it needs it to be a
    *comparison* rather than a membership test: "did a gap cue win" and
    "did a gap cue that outranks this one win" are different questions,
    and the second is the one the reason claims to answer.
    """
    try:
        return GAP_CUE_ORDER.index(cue)
    except ValueError:
        return len(GAP_CUE_ORDER)


# Cue name -> how to detect arming. Names match the ``_PROMPT_BLOCK_TIERS``
# entry minus the ``_block`` suffix, so the ledger keys line up with the
# prompt-cost view and a rename shows up in both.
CUE_SPECS: dict[str, CueSpec] = {
    spec.name: spec
    for spec in (
        # Gap cues: slot-armed, and two of them also need journal content.
        CueSpec(
            "turning_over",
            slot_attr="_pending_turning_over_seconds",
            gap_cue=True,
        ),
        CueSpec(
            "sleep_return",
            slot_attr="_pending_sleep_return_seconds",
            gap_cue=True,
        ),
        CueSpec(
            "away_activities",
            journal_key="aiko.away_activities",
            watermark_key="away_activity.last_surfaced_at",
            slot_attr="_pending_away_activities_seconds",
            gap_cue=True,
        ),
        # H26, and the one cue armed by a live world fact. It used to
        # share ``away_activities``' gap slot on the reasoning that both
        # answer "what was she doing while he was gone" -- but a shared
        # slot made this cue read as armed on *every* return, while its
        # provider never consults that slot at all ("this one has no
        # minimum-absence bar"). The two conditions barely overlap: a
        # return is common, a return that lands inside an open beat is
        # rare. So 7 of 7 declines came out as gap-mutex losses on turns
        # where there was very likely no beat to be caught at.
        CueSpec(
            "caught_mid_activity",
            gap_cue=True,
            armed_when=lambda session: _open_beat_armed(session),
        ),
        CueSpec(
            "forward_curiosity",
            journal_key="aiko.forward_curiosity",
            watermark_key="forward_curiosity.last_surfaced_at",
            slot_attr="_pending_forward_curiosity_seconds",
            gap_cue=True,
        ),
        # L30b, and the one gap cue with no ``slot_attr``. It is dual-mode:
        # the topic path surfaces it mid-conversation with no gap involved,
        # and only the fallback path spends the gap slot. Naming the slot
        # here would make ``armed_cues`` demand it on every turn, so a
        # perfectly stocked shelf would read as unarmed throughout the
        # *primary* path. Pool stock is the honest arming signal; the gap
        # mutex is still exact, because the provider reads and sets
        # ``_gap_cue_surfaced`` only on the path that actually spends it.
        CueSpec("concept_hypothesis", gap_cue=True),
        # Journal-backed cues with an explicit watermark.
        CueSpec(
            "follow_up",
            journal_key="aiko.follow_up_cues",
            watermark_key="follow_up.last_surfaced_at",
        ),
        CueSpec(
            "growth_witness",
            journal_key="aiko.growth_witness",
            watermark_key="growth_witness.last_surfaced_at",
        ),
        CueSpec(
            "self_callback",
            journal_key="aiko.self_callback",
            watermark_key="self_callback.last_surfaced_at",
        ),
        # Pool-only: no ring, no slot. The post-turn detector writes
        # straight to ``cue_pool``, so a queued row is the whole of the
        # arming signal -- see the pure-pool branch in ``armed_cues``.
        CueSpec("self_correction"),
        # Pool-only, same shape as self_correction: K82's post-turn
        # completeness detector writes straight to ``cue_pool`` when the
        # reply missed a separable ask, so a queued row is the whole of
        # the arming signal.
        CueSpec("dropped_topic"),
        # Pool-only, same shape as self_correction: the F13 worker writes
        # straight to ``cue_pool`` once a correction is confirmed, so a
        # queued row is the whole of the arming signal.
        CueSpec("user_correction"),
        # Pool-only, same shape: the F14 fact-checker writes straight to
        # ``cue_pool`` when its own research reverses a surfaced claim, so a
        # queued row is the whole of the arming signal.
        CueSpec("fact_reversal"),
        # Same shape: banked on the turn path when a pushback or a light
        # offence lands, so a waiting row is the whole opportunity. Its
        # rows also sit under a ``not_before`` for the first hour, which
        # ``count_pending`` already honours -- a debt too fresh to be a
        # callback correctly reports as unarmed.
        CueSpec("tease_ledger"),
        # Also pool-only, and the one entry whose arming is knowably
        # under-reported: whether an aged memory relevant to this turn
        # exists is the *result* of the provider's vector search, so
        # there is nothing to inspect beforehand. A pending row means a
        # previous callback went unused and is worth a second offer,
        # which is the only arming signal that can be read cheaply.
        CueSpec("long_arc_callback"),
        CueSpec("shared_ritual"),
        # Pool-only, same shape as ``self_correction``: K96's post-reply
        # think pass writes straight to ``cue_pool`` from a background job,
        # so a queued row is the whole of the arming signal. Nothing about
        # it can be inspected before the pass has run.
        CueSpec("second_thought"),
        CueSpec("research_result"),
        CueSpec("interest_continuation"),
        CueSpec("calendar_anticipation"),
        CueSpec(
            "aspiration_momentum",
            journal_key="aiko.aspiration_momentum",
            watermark_key="aspiration_momentum.last_surfaced_at",
        ),
        # Pooled, so the stock answers and the watermark it used to carry
        # is gone; the ring stays as the no-store fallback, the same way
        # the five topic-gated cues below keep theirs.
        CueSpec("wellbeing_concern", journal_key="aiko.wellbeing_concern"),
        CueSpec(
            "tension",
            journal_key="aiko.tension_cue",
            watermark_key="tension_cue.last_surfaced_at",
        ),
        # C6 Level-3 companion intake. Pool-only: the idle worker writes
        # straight to ``cue_pool`` from a Level-2 reading, so a queued
        # row is the whole arming signal. NOT a gap cue -- putting it on
        # ``GAP_CUE_ORDER`` would starve it behind turning_over.
        CueSpec("companion_activity"),
        # These five used to dedupe by a per-topic key set rather than a
        # single watermark, so arming degraded to "the ring is non-empty"
        # and over-counted. They are pooled now and ``armed_cues`` reads
        # their stock instead, which is exact; the journal keys stay for
        # the case where no store is wired.
        CueSpec("curiosity_seed"),
        CueSpec("interest_drift", journal_key="aiko.interest_drifts"),
        CueSpec("associative_wander", journal_key="aiko.associative_wanders"),
        CueSpec("curiosity_gradient", journal_key="aiko.curiosity_gradients"),
        CueSpec("dormant_interest", journal_key="aiko.dormant_interests"),
        CueSpec(
            "knowledge_gap_notice", journal_key="aiko.knowledge_gap_notices",
        ),
    )
}

# ── the cue pool policy registry ──────────────────────────────────────
#
# CueSpec above answers "did this cue have anything to say"; CuePolicy
# answers everything that happens after. How much stock the worker should
# keep, how long a cue stays good, what counts as Aiko having used it, and
# which slab of persona travels with it when it surfaces.
#
# The reason this is one table rather than seven implementations is that
# the equivalent knowledge exists today as hardcoded cooldowns and daily
# caps scattered across seven workers and seven renderers -- two per day
# here, a 3600-second gate there, a 0.50 cosine somewhere else -- and none
# of it can be compared, tuned, or even found. "Surfacing behaves
# differently per cue type" only stops being a slogan once the differences
# are written down next to each other.


# How a cue is judged used.
#
# ``spoken`` -- Aiko saying it is the whole point. She wanted to drift onto
# the subject and she drifted; whether the user takes the bait is a
# separate question and not this cue's business.
#
# ``answered`` -- the cue is a question, so she has only done her part when
# she asks. If she asks about X and the reply is about Y, she still does
# not know, the curiosity is not satisfied, and the cue has to survive.
# That is what the ``awaiting`` state is for.
#
# ``either_party`` -- spent once the subject gets discussed at all, by
# whoever raises it. Curiosity seeds already work this way.
FULFILMENT_SPOKEN = "spoken"
FULFILMENT_ANSWERED = "answered"
FULFILMENT_EITHER = "either_party"

# Whether a cosine hit is trustworthy for this cue, and the axis is not
# the obvious one. ``echo_detector``'s docstring warns that a surfaced item
# was selected for topical similarity, so cosine against the reply mostly
# measures "was on topic". True -- but only for cues whose subject IS the
# live topic. Several of these exist precisely to introduce something the
# conversation is *not* on, and for those a high cosine is the signal we
# want: it means she pivoted.
MATCH_LEXICAL = "lexical"
MATCH_LEXICAL_OR_COSINE = "lexical_or_cosine"

# Which text the subject is matched against.
MATCH_SCOPE_REPLY = "reply"
MATCH_SCOPE_TURN = "turn"

# Which of several waiting cues to offer first. Newest is right for
# almost everything: a cue is built from context, and the freshest
# framing is the one that still fits the conversation.
#
# ``oldest`` exists for the one type where the wait is the point. A
# tease collected an hour after it was banked is a comeback; the same
# line a week later is a callback, which is the whole joke.
PICK_NEWEST = "newest"
PICK_OLDEST = "oldest"


@dataclass(frozen=True, slots=True)
class CuePolicy:
    """Everything type-specific about a pooled cue's life.

    Defaults are the conservative choice at every field: lexical matching
    only, one repeat of each failure mode, and no persona text hoisted.
    A type that wants more says so.
    """

    name: str
    # How many pending cues counts as stocked. The worker reports pressure
    # from the shortfall against this, which is what retires the old daily
    # caps -- inventory is the thing those constants were approximating.
    inventory_target: int = 3
    # How long a cue stays worth saying. A dormant topic keeps for weeks;
    # "did the espresso machine arrive" does not.
    ttl_hours: float = 168.0
    # Times the cue may sit in the prompt without Aiko raising it.
    max_surfacings: int = 2
    # Times she may raise it without getting an answer. Only meaningful
    # for ``answered``.
    max_asks: int = 2
    # How long an unanswered question waits before she may ask again.
    reask_cooldown_hours: float = 24.0
    # How long after any cue of this type reached the prompt before
    # another *new* one may. Zero, the default, means the shelf alone
    # decides -- fine for a type Aiko can reasonably raise several of in
    # an evening.
    #
    # Some types are rare by nature rather than by scarcity, and before
    # the pool their rarity came from the producer: a worker that drafts
    # one cue a fortnight surfaces one a fortnight. Deficit-driven
    # production removes that accident, so a type whose whole character is
    # "this happens twice a month" has to say so here or a full shelf will
    # empty itself over consecutive turns.
    #
    # Gates first claims only. A released row is a cue Aiko was already
    # shown and did not take, and the retry is the point of holding it --
    # cadence governs how often she opens a new one, not how long she
    # takes to finish one.
    surface_cooldown_hours: float = 0.0
    fulfilment: str = FULFILMENT_SPOKEN
    match_mode: str = MATCH_LEXICAL
    match_scope: str = MATCH_SCOPE_REPLY
    # Cosine floor, used only when ``match_mode`` allows it. Provisional
    # everywhere except ``curiosity_seed``, which inherits a value that has
    # been running in production; the rest are recorded as ``used_evidence``
    # on every verdict so the real floors can be read off the distribution
    # later rather than guessed now.
    match_threshold: float = 0.55
    # Shared content words needed for a lexical hit. One, because the
    # subject is matched rather than the whole cue sentence, and a subject
    # term is distinctive by construction -- it survived stopword filtering
    # and topic clustering to become a subject in the first place.
    min_overlap: int = 1
    # Which waiting cue to reach for first. Independent of the
    # already-surfaced-last rule, which always leads: this only orders
    # cues that have had the same number of chances.
    pick_order: str = PICK_NEWEST
    # The persona header whose handling text rides along with this cue
    # instead of sitting in the cache prefix on every turn, and the prompt
    # block whose presence is the trigger for sending it. The block name
    # is stated rather than derived from ``name`` because the two differ
    # (``curiosity_seed`` renders as ``curiosity_seeds_block``), and a
    # silent near-miss here would drop the note without any error.
    handling_section: str = ""
    block: str = ""
    essential_handling: str = ""
    substance: int = 0


CUE_POLICIES: dict[str, CuePolicy] = {
    policy.name: policy
    for policy in (
        CuePolicy(
            "research_result",
            inventory_target=2,
            ttl_hours=168.0,
            surface_cooldown_hours=6.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            block="idle_seeds_block",
            essential_handling=(
                "Research is an optional thing of your own to offer, not an owed report. "
                "Stay with the user when it does not fit. These are search excerpts, not "
                "full articles, personal observations or verified facts."
            ),
        ),
        # ── on-topic by construction: cosine is confounded, lexical decides
        CuePolicy(
            "knowledge_gap_notice",
            # "I keep circling X and never dug in" -- X is the live topic,
            # so a high cosine against her reply says nothing at all.
            fulfilment=FULFILMENT_ANSWERED,
            match_mode=MATCH_LEXICAL,
            inventory_target=3,
            handling_section="Topics you keep circling but never dug into:",
            block="knowledge_gap_notice_block",
        ),
        CuePolicy(
            "interest_drift",
            # May or may not be current; gets the conservative treatment
            # until the recorded cosines say otherwise.
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL,
            inventory_target=2,
            ttl_hours=168.0,
            handling_section="When your interests shift over time:",
            block="interest_drift_block",
            substance=1,
            essential_handling=(
                "Interest drift is an optional personal impression, not user testimony or "
                "permission to change activities. Stay with an owed answer; silence is valid."
            ),
        ),
        # ── off-topic by construction: a high cosine means she pivoted
        CuePolicy(
            "associative_wander",
            # Matched against the *distant* half of the pair, which is by
            # definition not what the conversation is about.
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            inventory_target=3,
            ttl_hours=72.0,
            handling_section="When your mind wanders and connects two things:",
            block="associative_wander_block",
            essential_handling=(
                "An association is an optional connection, not an established fact or a task "
                "request. Do not invent shared experience or displace an owed answer."
            ),
        ),
        CuePolicy(
            "dormant_interest",
            # A topic that has gone quiet -- the opposite of the live one.
            # Reopening it is the point, so silence means it failed.
            fulfilment=FULFILMENT_ANSWERED,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            inventory_target=2,
            ttl_hours=336.0,
            reask_cooldown_hours=72.0,
            handling_section=(
                "When something {user_name} used to love has gone quiet:"
            ),
            block="dormant_interest_block",
        ),
        CuePolicy(
            "curiosity_gradient",
            # The thin edge beside the dense cluster: adjacent to the live
            # topic, deliberately not it.
            fulfilment=FULFILMENT_ANSWERED,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            inventory_target=3,
            handling_section=(
                "When you're curious about the edge of something familiar:"
            ),
            block="curiosity_gradient_block",
        ),
        CuePolicy(
            "self_callback",
            # An aged note of her own, chosen for its age rather than for
            # the live thread -- so unlike the on-topic types above, a
            # high cosine here genuinely means she brought it up.
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            # The excerpt runs to 140 characters, so it is a sentence and
            # not a topic. Same reasoning as ``turning_over``: one shared
            # word between a sentence and a reply is noise.
            min_overlap=3,
            inventory_target=2,
            ttl_hours=336.0,
            # The one type whose whole character is scarcity. Ten days is
            # what ``self_callback_cooldown_days`` defaulted to when the
            # producer held the rarity; moving it here keeps the observed
            # cadence while letting the shelf stay stocked, so a good
            # moment inside the window finds something rather than
            # nothing.
            surface_cooldown_hours=240.0,
            handling_section="Closing the loop on myself (my own continuity):",
            block="self_callback_block",
        ),
        CuePolicy(
            "forward_curiosity",
            # Something in the user's life she has been wondering about,
            # fired on a conversational gap rather than on topic.
            fulfilment=FULFILMENT_ANSWERED,
            max_asks=1,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            inventory_target=2,
            ttl_hours=72.0,
            handling_section="Things I've been wondering about you:",
            block="forward_curiosity_block",
        ),
        CuePolicy(
            "growth_witness", inventory_target=1, ttl_hours=72.0,
            max_surfacings=1, surface_cooldown_hours=336.0,
            fulfilment=FULFILMENT_SPOKEN, min_overlap=2,
            block="growth_witness_block",
            essential_handling=("This reflects Aiko's own recorded feelings over the dated "
                "comparison, not proof of user growth. Keep it optional and tentative; "
                "do not attribute Aiko goals, mood or trust to the user."),
        ),
        CuePolicy(
            "concept_hypothesis",
            # L30b: a belief she half-holds and wants settled. The answer
            # rarely repeats the label back ("do you find walking
            # meditative?" -> "it's the only time my head goes quiet"), so
            # lexical alone would score most real answers as silence.
            fulfilment=FULFILMENT_ANSWERED,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            inventory_target=2,
            ttl_hours=168.0,
            # One ask, not two. Every other question type may circle back
            # after a day; this one may not, because re-asking someone
            # whether a hunch about *them* is true reads as doubting the
            # first answer rather than as curiosity.
            max_asks=1,
            # A hunch worth testing is worth testing about once a day. The
            # backlog's "at most one concept-testing question per
            # conversation" as a shelf rule rather than a worker constant.
            surface_cooldown_hours=20.0,
            handling_section="Testing a hunch you have about {user_name}:",
            block="concept_hypothesis_block",
        ),
        CuePolicy(
            "wellbeing_concern",
            # Read off *behaviour* over days -- small-hours activity, a
            # daytime coding grind, "I haven't eaten" said twice in a
            # week -- so the subject has no relationship to what the
            # conversation is currently on and a cosine hit is real
            # signal. It also does the work the lexical path cannot here:
            # the subject is the pattern ("eating") and the check-in is
            # the natural sentence ("have you actually eaten today"),
            # which do not share a token.
            inventory_target=1,
            ttl_hours=72.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            # Rare by nature. Seven days is what the producer-side
            # ``wellbeing_concern_cooldown_days`` defaulted to, and the
            # anti-nag discipline is the whole feature, so it keeps that
            # cadence rather than inheriting the shelf's.
            surface_cooldown_hours=168.0,
            handling_section="When I'm worried about you:",
            block="wellbeing_concern_block",
        ),
        CuePolicy(
            "companion_activity",
            # Off-topic by construction: noticing desktop activity that
            # the conversation is not currently on. A cosine hit is the
            # pivot we want. Ephemeral "now" rather than a weekly K72
            # concern -- stale by the next sitting.
            inventory_target=1,
            ttl_hours=12.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            surface_cooldown_hours=12.0,
            handling_section=(
                "When you notice what {user_name} is doing on the machine:"
            ),
            block="companion_activity_block",
        ),
        CuePolicy(
            "shared_ritual",
            # The ritual's own label -- "our Friday wind-downs" -- which
            # is a standing pattern rather than the live topic. Two words
            # to match, since a label is a phrase and one shared word is
            # as likely to be the weekday as the ritual.
            inventory_target=1,
            ttl_hours=336.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            surface_cooldown_hours=72.0,
            handling_section="Our things (shared rituals):",
            block="shared_ritual_block",
        ),
        CuePolicy(
            "interest_continuation", inventory_target=1, ttl_hours=1.0,
            max_surfacings=1, max_asks=1, fulfilment=FULFILMENT_SPOKEN,
            min_overlap=2, surface_cooldown_hours=1.0,
            handling_section="When an answer advances a shared interest:",
            block="interest_continuation_block",
            substance=2,
            essential_handling=(
                "Their answer stands. Share what it changes only if it adds to the subject "
                "they are still exploring. You can leave the thought unspoken."
            ),
        ),
        CuePolicy(
            "calendar_anticipation", inventory_target=2, ttl_hours=48.0,
            max_surfacings=1, max_asks=1, fulfilment=FULFILMENT_SPOKEN,
            min_overlap=2, surface_cooldown_hours=24.0,
            handling_section="When a confirmed calendar event approaches:",
            block="calendar_anticipation_block", substance=4,
            essential_handling=(
                "An optional brief acknowledgment of a confirmed local event, not an alarm "
                "or an owed task. Answer the user first. Do not invent feelings, outcomes, "
                "preparation duties or an external booking; stop after a pivot."
            ),
        ),
        CuePolicy(
            "second_thought",
            # K96: what she was still chewing on after a reply had already
            # gone out, drafted by the post-reply think pass. The subject is
            # a short topic phrase the pass names explicitly (rather than
            # the note's own sentence), so two shared words is the right
            # bar -- the same reasoning as ``shared_ritual`` and unlike
            # ``turning_over``, whose subject IS a sentence.
            inventory_target=2,
            # A day. Long enough to carry into tomorrow's conversation --
            # which is the entire point, since a thought that survives the
            # turn boundary is what the feature adds -- and short enough
            # that she is not reopening Tuesday's loose end on Friday.
            ttl_hours=24.0,
            fulfilment=FULFILMENT_SPOKEN,
            # Legitimately cosine-trusting, and worth stating why, because
            # the on-topic-by-construction trap is close by. The subject is
            # drawn from the turn that just ended, but it is claimed on a
            # LATER turn, by which point the conversation has usually
            # moved -- so a high cosine means she actually returned to it
            # rather than that she stayed put.
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            # The pacing gate, and the one number here most likely to want
            # tuning from real use. A produced-every-turn shelf could
            # otherwise empty itself over consecutive turns, and "still
            # thinking about what you said" lands once; four times an hour
            # it is a tic.
            surface_cooldown_hours=4.0,
            handling_section="Picking up a thought I didn't finish:",
            block="second_thought_block",
            substance=3,
            essential_handling=(
                "This is an optional unfinished thought, not a new fact or an owed task. "
                "Do not displace the current answer or insist after a pivot."
            ),
        ),
        # ── event-armed: nothing stocks these, the pool is a retry buffer
        #
        # ``inventory_target=0`` is the discriminator, not a tuning
        # choice. No worker drafts these ahead of time: the arming event
        # (a typed gap) carries a duration and nothing else, and *which*
        # reflection or journal beat gets used is picked when the block
        # renders, against the message being answered. A row appears only
        # once one has surfaced, so the shelf is empty by design and the
        # scheduler must never read that as a deficit to fill.
        #
        # Their TTLs are hours rather than days for the same reason a
        # welcome-back is not worth saying on Thursday: the moment they
        # belong to is the return itself.
        CuePolicy(
            "turning_over",
            # A reflection she was mulling. The subject is the reflection
            # text, which is a sentence rather than a topic -- hence the
            # raised overlap, since one shared word between a sentence and
            # a reply means nothing.
            inventory_target=0,
            ttl_hours=12.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=3,
            handling_section="What I've been turning over (between sessions):",
            block="turning_over_block",
        ),
        CuePolicy(
            "sleep_return",
            # The dream, or failing that the spot she dozed off in.
            inventory_target=0,
            ttl_hours=6.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            handling_section="When I dozed off:",
            block="sleep_return_block",
        ),
        CuePolicy(
            "away_activities",
            # The journal entry's summary clause: "repotted the basil".
            inventory_target=0,
            ttl_hours=12.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            handling_section="Things I did while you were away:",
            block="away_activities_block",
        ),
        CuePolicy(
            "caught_mid_activity",
            # The open beat's activity clause: "reading on the sofa".
            # Short TTL: "I'm in the middle of this" stops being true
            # quickly, so an unused row should expire rather than come
            # back as a retry claiming she is still at it.
            inventory_target=0,
            ttl_hours=2.0,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            min_overlap=2,
            handling_section="What I was in the middle of:",
            block="caught_mid_activity_block",
        ),
        CuePolicy(
            "long_arc_callback",
            # Picked at render like the three above, but by a vector
            # search against the live message rather than off a gap. That
            # is also why it is the one type here that must stay lexical:
            # the candidate was *selected* for cosine similarity to what
            # the user just said, so a high cosine against Aiko's reply
            # measures her staying on topic and would score every turn a
            # hit. Three shared words, because the subject is a quoted
            # snippet rather than a topic.
            inventory_target=0,
            # Long enough to outlast the thread that summoned it, short
            # enough that a callback about hiking is gone by the time the
            # conversation is about anything else. The relevance gate on
            # the retry is the real bound; this is the backstop.
            ttl_hours=12.0,
            max_surfacings=2,
            fulfilment=FULFILMENT_SPOKEN,
            match_mode=MATCH_LEXICAL,
            min_overlap=3,
            # Was ``long_arc_callback_cooldown_hours``, spent at render
            # whether or not she used what she was shown. Here it gates
            # opening a *new* callback only, so an ignored one gets its
            # second chance on the next turn about the same thread
            # instead of costing six hours of silence.
            surface_cooldown_hours=6.0,
            handling_section="When something reaches way back:",
            block="long_arc_callback_block",
        ),
        CuePolicy(
            "self_correction",
            # Also event-armed, but by a post-turn detector rather than a
            # gap, and the content is settled the moment the slip is
            # found -- so unlike the three above this one is queued a turn
            # ahead and claimed normally.
            inventory_target=0,
            # The line opens "a moment ago you said", which survives one
            # turn and is a fiction by the next. Both bounds say the same
            # thing; the surfacing budget is the one that will bite.
            ttl_hours=0.5,
            max_surfacings=2,
            fulfilment=FULFILMENT_SPOKEN,
            # Lexical only, and not for want of calibration: the
            # contradiction is about whatever they are talking about, so
            # her staying on topic would push the cosine up whether or not
            # she ever corrected anything.
            match_mode=MATCH_LEXICAL,
            min_overlap=2,
            handling_section="Catching myself:",
            block="self_correction_block",
        ),
        CuePolicy(
            "dropped_topic",
            # K82: event-armed by a post-turn completeness detector, same
            # shape as self_correction -- the skipped ask is settled the
            # moment the miss is found, so the cue is queued a turn ahead
            # and claimed normally. Repair, not an initiative offer, which
            # is why it stays out of stance._OFFERS.
            inventory_target=0,
            # The line opens "last turn they also asked", which survives
            # one turn and is a fiction by the next. Both bounds say the
            # same thing; the surfacing budget is the one that will bite.
            ttl_hours=0.5,
            max_surfacings=2,
            fulfilment=FULFILMENT_SPOKEN,
            # Lexical only: the subject is the skipped ask, which is
            # whatever they were talking about, so a cosine hit would
            # mostly measure her staying on topic rather than circling
            # back to the missed bit.
            match_mode=MATCH_LEXICAL,
            min_overlap=2,
            handling_section="When you skipped past something:",
            block="dropped_topic_block",
        ),
        CuePolicy(
            "user_correction",
            # F13: armed off-turn by the UserCorrectionWorker once it has
            # confirmed the user corrected a stored fact and superseded it.
            # Like self_correction the content is settled at write time, so
            # it is queued ahead and claimed normally rather than picked at
            # render.
            inventory_target=0,
            # The line opens "just corrected you", apt for a turn or two and
            # a fiction after that. The worker also runs at seconds cadence,
            # so a confirmed correction usually surfaces on the very next
            # turn; this bound is the backstop.
            ttl_hours=1.0,
            max_surfacings=2,
            fulfilment=FULFILMENT_SPOKEN,
            # Lexical only: the subject is the corrected fact, which is
            # whatever they are talking about, so a cosine hit would mostly
            # measure her staying on topic rather than owning the slip.
            match_mode=MATCH_LEXICAL,
            min_overlap=2,
            handling_section="Owning a correction (the user set me straight):",
            block="user_correction_block",
        ),
        CuePolicy(
            "fact_reversal",
            # F14: armed off-turn by the F1 fact-checker when its own web
            # research contradicts and rewrites a claim Aiko had already
            # surfaced to the user. Like the two correction cues the content
            # is settled at write time, so it is queued ahead and claimed
            # normally.
            inventory_target=0,
            # Unlike a same-turn slip, a reversal she discovered on her own
            # is still worth mentioning a couple of days later -- but three
            # weeks on it is no longer a conversational event, so it expires.
            ttl_hours=72.0,
            max_surfacings=2,
            fulfilment=FULFILMENT_SPOKEN,
            # Lexical only: the subject is the corrected fact, so a cosine
            # hit would mostly measure her staying on topic rather than her
            # actually owning the reversal.
            match_mode=MATCH_LEXICAL,
            min_overlap=2,
            # Rare by nature and easy to overdo -- two "actually I was wrong"
            # beats in one evening reads as a nervous tic -- so a new one
            # only opens a day after the last surfaced.
            surface_cooldown_hours=24.0,
            handling_section="Owning a fact-check reversal (I looked into it myself):",
            block="fact_reversal_block",
        ),
        CuePolicy(
            "tease_ledger",
            # Banked on the turn path like ``self_correction``, and the
            # only entry in the table that wants its cues *stale*. A
            # mock-grudge collected an hour after it was banked is a
            # comeback; the gap between banking and collecting is what
            # makes it a callback, which is the whole joke.
            inventory_target=0,
            pick_order=PICK_OLDEST,
            # Was ``agent.tease_expiry_days``. An old grudge stops being
            # funny, and two weeks is where it stops.
            ttl_hours=336.0,
            # Deliberately looser than the default two. For every other
            # cue an unused surfacing is a small failure; here the note
            # itself says to skip it entirely when no opening shows up,
            # so a miss is the expected outcome and retiring a debt after
            # two of them would throw away good material.
            max_surfacings=3,
            fulfilment=FULFILMENT_SPOKEN,
            # Lexical, and the subject is the user's own quoted words --
            # collecting means echoing them back ("like the time you
            # swore my playlist was objectively chaotic"). Three shared
            # words for the same reason ``long_arc_callback`` uses three:
            # the subject is a phrase, not a topic label.
            match_mode=MATCH_LEXICAL,
            min_overlap=3,
            # Zero, not because there is no cadence but because this
            # one's cannot live here: ``tease_collect_cooldown_hours`` is
            # divided by the J11 affection-style bias, so the interval
            # moves with how well teasing lands for this user. The
            # renderer spends it against ``last_surfaced_at``.
            surface_cooldown_hours=0.0,
            handling_section="Collecting on the ledger:",
            block="tease_ledger_block",
        ),
        # ── whole-turn, unchanged from what already runs
        CuePolicy(
            "curiosity_seed",
            fulfilment=FULFILMENT_EITHER,
            max_asks=1,
            match_mode=MATCH_LEXICAL_OR_COSINE,
            match_scope=MATCH_SCOPE_TURN,
            # The threshold K9 has been resolving seeds at since it
            # shipped. Overridden from
            # ``agent.curiosity_seed_resolve_threshold`` at read time so the
            # existing config key keeps working.
            match_threshold=0.50,
            # Overridden from ``agent.curiosity_seed_max_active``.
            inventory_target=6,
            ttl_hours=336.0,
            handling_section="Quiet curiosity:",
            block="curiosity_seeds_block",
            essential_handling=(
                "Let their new story lead. Bring up a curiosity only if it adds something "
                "and its premise still holds. Leave answered questions alone. "
                "A report about someone else puts neither of you in the scene. "
                "If asking, use their description and ask directly for one missing "
                "detail. Leave possible answers out."
            ),
        ),
    )
}

# The cue types that live in ``cue_pool``. Everything else in
# ``CUE_SPECS`` still rides its kv_meta journal, and -- more importantly --
# is still exempt from consumption matching. The old reasoning that "echo
# is meaningless for a cue, because a cue is an instruction" is correct for
# a tone or posture instruction; it is wrong only for a cue that names a
# specific subject, which is exactly the set below.
POOLED_CUES: frozenset[str] = frozenset(CUE_POLICIES)

# Cues whose arming signal is coarse -- a ring with no watermark, so
# "armed" can only mean "the ring is non-empty", which over-counts when
# the provider has already shown that entry's topic. Surfaced in the
# debug view so the ratio is never read as more precise than it is.
# Pooled cues are excluded: their stock is an exact count of unspent
# material, which is what the heuristic was reaching for.
COARSE_ARMING: frozenset[str] = frozenset(
    name for name, spec in CUE_SPECS.items()
    if spec.journal_key and not spec.watermark_key
) - POOLED_CUES


def policy_for(cue_type: str) -> CuePolicy | None:
    """The policy for a pooled cue type, or ``None`` if it is not pooled."""
    return CUE_POLICIES.get(str(cue_type or ""))


def _newest_entry_stamp(chat_db: Any, journal_key: str) -> str | None:
    """The ``at`` of the newest ring entry, or ``None`` when there is none.

    Journals are JSON arrays of dicts appended in time order, so the newest
    entry is the last one. Returns ``None`` on any failure -- an unreadable
    journal must read as "nothing waiting" rather than raise into a turn.
    """
    if chat_db is None or not journal_key:
        return None
    try:
        raw = chat_db.kv_get(journal_key)
    except Exception:
        return None
    if not raw:
        return None
    try:
        ring = json.loads(raw)
    except Exception:
        return None
    if not isinstance(ring, list) or not ring:
        return None
    newest = ring[-1]
    if not isinstance(newest, dict):
        return None
    stamp = str(newest.get("at") or "")
    return stamp or None


def _journal_has_material(chat_db: Any, spec: CueSpec) -> bool:
    """Is there a ring entry the provider has not already surfaced?

    Uses the provider's own watermark so this cannot drift from what the
    provider considers new. Cues without a watermark degrade to "the ring
    is non-empty" -- see :data:`COARSE_ARMING`.
    """
    stamp = _newest_entry_stamp(chat_db, spec.journal_key)
    if stamp is None:
        return False
    if not spec.watermark_key:
        return True
    try:
        watermark = chat_db.kv_get(spec.watermark_key)
    except Exception:
        watermark = None
    return not (watermark and str(watermark) == stamp)


def _open_beat_armed(session: Any) -> bool:
    """Is one of Aiko's activity beats running right now?

    ``caught_mid_activity``'s arming condition, and the same read its
    provider makes. Imported lazily and swallowed whole: arming is a
    diagnostic, and a diagnostic that can raise on the prompt-assembly
    path is worse than one that occasionally reads ``False``.
    """
    chat_db = getattr(session, "_chat_db", None)
    if chat_db is None or not hasattr(chat_db, "kv_get"):
        return False
    try:
        from app.core.infra import timephrase
        from app.core.world import in_progress_beat

        beat = in_progress_beat.load(chat_db.kv_get)
        if beat is None or not beat.activity:
            return False
        return bool(beat.is_open_at(timephrase.utcnow()))
    except Exception:
        log.debug("open-beat arming read failed", exc_info=True)
        return False


def _armed_by_event(session: Any, spec: CueSpec) -> bool:
    """Evaluate ``spec.armed_when``, or ``False`` when there is none."""
    if spec.armed_when is None:
        return False
    try:
        return bool(spec.armed_when(session))
    except Exception:
        log.debug("cue armed_when raised: cue=%s", spec.name, exc_info=True)
        return False


def _pool_stock(session: Any, name: str) -> int | None:
    """Pending cues of this type, or ``None`` when the pool cannot answer.

    ``None`` is not "no stock": it means this cue type does not live in
    the pool, or the session has no store, and the caller should fall
    back to the journal ring.
    """
    if name not in POOLED_CUES:
        return None
    if name == "curiosity_seed":
        agent = getattr(getattr(session, "_settings", None), "agent", None)
        if not bool(getattr(agent, "curiosity_seed_enabled", True)):
            return 0
    store = getattr(session, "_cue_store", None)
    if store is None:
        return None
    try:
        return int(store.count_pending(name))
    except Exception:
        log.debug("cue pool arming read failed: cue=%s", name, exc_info=True)
        return None


def armed_cues(session: Any) -> set[str]:
    """Which cues had something to say at assembly time.

    Read before the T6 providers run, since several of them *consume* the
    state this inspects -- ``turning_over`` clears its pending slot and the
    journal-backed ones advance their watermark. Reading afterwards would
    report almost nothing as armed, and the ratio would come out looking
    perfect precisely when the machinery was busiest.

    For pooled cues the pool answers instead of the ring, and answers
    better: a pending row is by definition one the provider has not spent,
    which is the exact question the ring-plus-watermark heuristic was
    approximating. ``forward_curiosity`` still needs both halves -- the
    slot arms the opportunity, the pool supplies the content -- which is
    the same conjunction it needed when the content came from a ring.

    The event-armed types invert that. Nothing stocks them, so their
    shelf is empty on the arming turn and a conjunction would report them
    unarmed exactly when they are about to fire. For those the pool is a
    second, independent way to be armed: a row exists only because a
    previous surfacing went unused, and that retry is an opportunity in
    its own right, slot or no slot.

    A cue may also declare ``armed_when``, a predicate over live state,
    which is a third and again independent path. It is for the case where
    every declarative signal available is a *proxy* for the provider's
    real condition rather than the condition itself -- and a proxy that is
    true far more often than the provider's own test does not make the
    ratio conservative, it makes it a ratio over the wrong population.
    """
    chat_db = getattr(session, "_chat_db", None)
    out: set[str] = set()
    for name, spec in CUE_SPECS.items():
        stock = _pool_stock(session, name)
        policy = CUE_POLICIES.get(name)
        # A live world fact arms its cue on its own, independently of
        # every path below -- the same standing a released pool row has.
        # Checked first so the shape of the cue's *other* signals cannot
        # suppress it; a cue may legitimately have none.
        if _armed_by_event(session, spec):
            out.add(name)
            continue
        retry_pool = (
            stock is not None
            and policy is not None
            and policy.inventory_target <= 0
        )
        if retry_pool:
            if not spec.journal_key and not spec.slot_attr:
                # Nothing outside the pool arms this one, so the row is
                # the whole opportunity. Without this branch the two
                # "no signal to check" defaults below would both come out
                # true and the cue would read as armed on every turn.
                if stock > 0:
                    out.add(name)
                continue
            # Content comes from wherever it always did; the pool only
            # adds the released rows on top.
            fresh = not spec.journal_key or _journal_has_material(
                chat_db, spec,
            )
            slot_armed = (
                not spec.slot_attr
                or getattr(session, spec.slot_attr, None) is not None
            )
            if (slot_armed and fresh) or stock > 0:
                out.add(name)
            continue
        has_content = (
            stock > 0
            if stock is not None
            else bool(spec.journal_key)
            and _journal_has_material(chat_db, spec)
        )
        if spec.slot_attr:
            if getattr(session, spec.slot_attr, None) is None:
                continue
            # Slot armed. When the cue also needs content, both have to
            # agree -- which is what its provider requires.
            if (spec.journal_key or stock is not None) and not has_content:
                continue
            out.add(name)
            continue
        if has_content:
            out.add(name)
    return out


@dataclass(slots=True)
class CueTurnDecisions:
    """One turn's worth of cue decisions, before they are persisted.

    Built at assembly time and drained post-turn, mirroring how L37's
    surfaced items are stashed and settled. Kept as a plain record rather
    than written straight through, because the ``assistant_message_id``
    these rows key against does not exist yet when the prompt is built.
    """

    armed: set[str] = field(default_factory=set)
    surfaced: set[str] = field(default_factory=set)
    # cue -> reason, for armed cues that did not surface.
    declined: dict[str, str] = field(default_factory=dict)
    # A family may have more than one committed pool row on this turn.
    pool_ids: dict[str, set[int]] = field(default_factory=dict)

    def rows(self) -> list[tuple[str, str, str]]:
        """``(cue, outcome, reason)`` for every armed cue.

        Only armed cues produce rows: "not armed" is the common case and
        carries no information, and recording it would multiply the table
        by the cue count on every turn for nothing.
        """
        out: list[tuple[str, str, str]] = []
        for cue in sorted(self.armed):
            if cue in self.surfaced:
                out.append((cue, OUTCOME_SURFACED, ""))
            else:
                out.append((
                    cue,
                    OUTCOME_DECLINED,
                    self.declined.get(cue, REASON_PROVIDER),
                ))
        return out


def decisions_from_block_chars(
    armed: set[str],
    block_chars: dict[str, int] | None,
    *,
    question_balance_suppressed: bool = False,
    provider_reasons: dict[str, str] | None = None,
    final_claims: list[dict] | None = None,
) -> CueTurnDecisions:
    """Turn an armed set plus rendered sizes into a decision record.

    ``block_chars`` already records a character count for every registered
    block on every assembly, where ``0`` means the block rendered empty.
    So "was this cue surfaced?" is a question the prompt assembler has been
    answering all along -- it just was not being kept. That is why this
    needs no instrumentation inside the 60-odd T6 providers.

    Decline reasons are attributed structurally, in the order that
    actually decided the outcome:

    - **lost_priority** -- an armed gap cue that did not surface while an
      earlier one in :data:`GAP_CUE_ORDER` did. The reason names the winner,
      turning "the cue vanished" into "it lost to ``turning_over``", which
      is the difference between a shrug and a decision to make.
    - **question_balance** -- the share-first countdown was active, which
      vetoes the question-shaped cues wholesale.
    - **the provider's own reason** -- ``topic_miss`` / ``importance_floor``
      / ``cadence_block`` / ``no_stock`` / ``cross_lane``, as reported by
      :func:`note_decline` from inside the provider. Ranked below the two
      structural reasons above, which is the right order: a cue that lost
      the gap mutex never reached the gate it would have reported.
    - **provider** -- a provider that declined without saying why.
    """
    chars = block_chars or {}
    notes = provider_reasons or {}

    def _rendered(cue: str) -> bool:
        # Registered under either the bare name or the ``_block`` suffix,
        # except for pooled cues whose block uses a different spelling.
        policy = CUE_POLICIES.get(cue)
        for key in (cue, f"{cue}_block", policy.block if policy else ""):
            if key in chars:
                return int(chars.get(key) or 0) > 0
        return False

    direct = {cue for cue in CUE_SPECS if _rendered(cue)}
    claims = final_claims or []
    tracked = {claim.get("cue_type") for claim in claims}
    committed = set()
    pool_ids: dict[str, set[int]] = {}
    for claim in claims:
        cue = claim.get("cue_type")
        if (cue not in CUE_SPECS or claim.get("state") != "committed"
                or not any(chars.get(block, 0) > 0 for block in claim.get("blocks", []))):
            continue
        committed.add(cue)
        row_id = claim.get("cue_id")
        if type(row_id) is int and row_id > 0:
            pool_ids.setdefault(cue, set()).add(row_id)
    surfaced = (direct - tracked) | committed
    gap_winner = next(
        (cue for cue in GAP_CUE_ORDER if cue in surfaced & direct), "",
    )
    winner_rank = _gap_rank(gap_winner) if gap_winner else len(GAP_CUE_ORDER)

    declined: dict[str, str] = {}
    for cue in armed - surfaced:
        spec = CUE_SPECS.get(cue)
        # The mutex only explains a cue that a *higher-priority* one shut
        # out. Attributing it whenever any gap cue won reads the order
        # backwards for the cues near the top: ``sleep_return`` is second
        # of six and cannot be blocked by ``away_activities``, so those
        # rows recorded a defeat that the mechanism makes impossible --
        # and worse, they overwrote the reason the cue actually gave,
        # since this branch is ranked above ``notes``. It was 7 of 129
        # lost_priority rows on the live ledger, all of them on the two
        # cues whose real gates nobody could then see.
        blocked = (
            spec is not None
            and spec.gap_cue
            and bool(gap_winner)
            and cue != gap_winner
            and winner_rank < _gap_rank(cue)
        )
        if blocked:
            declined[cue] = f"{REASON_LOST_PRIORITY}:{gap_winner}"
        elif question_balance_suppressed:
            declined[cue] = REASON_QUESTION_BALANCE
        else:
            declined[cue] = notes.get(cue) or REASON_PROVIDER

    return CueTurnDecisions(
        # A cue that surfaced without being detected as armed is a gap in
        # the arming model -- and it definitionally *had* material, or it
        # could not have rendered. Folding it in keeps the ratio at or
        # below 100% and keeps the row: ``rows()`` only walks ``armed``, so
        # leaving it out would silently drop a real surfacing.
        armed=set(armed) | surfaced,
        surfaced=surfaced,
        declined=declined,
        pool_ids=pool_ids,
    )


__all__ = [
    "COARSE_ARMING",
    "CUE_POLICIES",
    "CUE_SPECS",
    "INELIGIBLE_REASONS",
    "FULFILMENT_ANSWERED",
    "FULFILMENT_EITHER",
    "FULFILMENT_SPOKEN",
    "GAP_CUE_ORDER",
    "MATCH_LEXICAL",
    "MATCH_LEXICAL_OR_COSINE",
    "MATCH_SCOPE_REPLY",
    "MATCH_SCOPE_TURN",
    "OUTCOME_DECLINED",
    "OUTCOME_SURFACED",
    "POOLED_CUES",
    "REASON_CADENCE_BLOCK",
    "REASON_AGE_WINDOW",
    "REASON_CROSS_LANE",
    "REASON_INELIGIBLE",
    "REASON_IMPORTANCE_FLOOR",
    "REASON_LOST_PRIORITY",
    "REASON_NO_CANDIDATES",
    "REASON_NO_OPENING",
    "REASON_NO_STOCK",
    "REASON_PROVIDER",
    "REASON_QUESTION_BALANCE",
    "REASON_TOPIC_MISS",
    "CuePolicy",
    "CueSpec",
    "CueTurnDecisions",
    "armed_cues",
    "decisions_from_block_chars",
    "is_eligible_decline",
    "note_decline",
    "policy_for",
    "take_decline_notes",
]
