"""K53 — initiative turns: deterministic floor-taking.

The structural counter to the helpful-assistant prior. Every N turns
the prompt carries an explicit one-turn directive — "this turn is
yours: open your own topic, share something unprompted, or steer the
thread where you want it; answering politely and asking a follow-up
back is NOT enough this turn" — with the content pulled from the K52
wants ledger when a want is live.

This is "may" -> "must, occasionally": the same design lesson as the
tool under-calling fix (force the choice, don't ask more nicely). A
permission slip always loses to the conversational prior; a scheduled
directive actually fires.

Cadence is deterministic with modulation, not random:

- base period ~8 turns, shortened in light arcs (``casual_check_in``
  / ``playful`` / ``silly``), lengthened when the relationship axes
  are still cold (a new relationship earns less steering);
- never during a ``support`` or ``reflection`` arc;
- suppressed while a K23 misattunement cooldown or a K8 rupture cue
  is live (pulling back and taking the floor are opposites);
- skipped silently when the user's incoming message is substantial —
  the escape hatch, mirroring the ``respond_directly`` escape-tool
  pattern: a long message deserves its answer, the directive just
  waits for the next short turn (the counter does NOT reset);
- skipped on the same terms when he **asked something directly** (K95).
  Length was the only turn-shape gate here for a long time, and it
  protects a long explanation while doing nothing at all for a short
  question — the case where taking the floor reads worst. Measured over
  K92's stance ledger, 17 of the 75 turns that carried this directive
  sat under a ceiling that had already concluded he asked her something;
  the arbiter recorded that disagreement and had no way to act on it.
  Same deferral semantics as ``user_substantial``, so this costs no
  initiative — only its placement;
- a short warmup at the start of each session so turn 1 is never a
  floor-grab.

Pure module: the :class:`InitiativeDirector` holds two ints of
per-session state and delegates every decision to :func:`decide`.
Wiring (provider, settings, MCP) lives on the session mixins.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.conversation import turn_shape


# Arcs in which taking the floor is wrong outright.
_BLOCKED_ARCS = frozenset({"support", "reflection"})
# Arcs in which a floor-taking beat is cheap and welcome.
_LIGHT_ARCS = frozenset({"casual_check_in", "playful", "silly"})


@dataclass(frozen=True, slots=True)
class InitiativeDecision:
    """Outcome of one per-turn evaluation.

    ``reason`` names the gate that decided (grep-friendly):
    ``fire`` / ``warmup`` / ``arc_blocked`` / ``misattunement`` /
    ``rupture`` / ``direct_question`` / ``user_substantial`` /
    ``not_due`` / ``wants_imperative_active``.
    """

    fire: bool
    reason: str
    effective_period: int


def compute_effective_period(
    base_period: int,
    *,
    arc: str | None,
    closeness: float | None,
    comfort: float | None,
) -> int:
    """Modulate the base cadence by arc + relationship axes.

    Light arcs shorten the period by 2 (banter invites steering);
    cold axes lengthen it (mean of closeness/comfort < -0.1 -> +4,
    < 0.25 -> +2). Floor of 3 so a hostile config can't make Aiko
    grab the floor every turn.
    """
    period = int(base_period)
    if arc in _LIGHT_ARCS:
        period -= 2
    c = float(closeness) if closeness is not None else 0.0
    f = float(comfort) if comfort is not None else 0.0
    mean = (max(-1.0, min(1.0, c)) + max(-1.0, min(1.0, f))) / 2.0
    if mean < -0.1:
        period += 4
    elif mean < 0.25:
        period += 2
    return max(3, period)


def decide(
    *,
    turns_since_initiative: int,
    session_turn_count: int,
    base_period: int,
    arc: str | None,
    closeness: float | None,
    comfort: float | None,
    misattunement_active: bool,
    rupture_active: bool,
    user_text: str,
    substantial_chars: int = 240,
    warmup_turns: int = 3,
    wants_imperative_active: bool = False,
    dialogue_act: str | None = None,
    respect_direct_question: bool = True,
    force: bool = False,
) -> InitiativeDecision:
    """One per-turn gate walk. Order matters — safety gates first.

    ``force=True`` (the MCP one-shot) bypasses every gate except the
    arc block: even a forced repro must not grab the floor mid-vent.

    The K95 question gate sits *above* ``user_substantial`` so a long
    question reports the more specific reason of the two.
    """
    period = compute_effective_period(
        base_period, arc=arc, closeness=closeness, comfort=comfort,
    )
    if arc in _BLOCKED_ARCS:
        return InitiativeDecision(False, "arc_blocked", period)
    if force:
        return InitiativeDecision(True, "fire", period)
    if misattunement_active:
        return InitiativeDecision(False, "misattunement", period)
    if rupture_active:
        return InitiativeDecision(False, "rupture", period)
    if session_turn_count < max(0, int(warmup_turns)):
        return InitiativeDecision(False, "warmup", period)
    if wants_imperative_active:
        # The K52 imperative directive IS a floor-taking beat this
        # turn; stacking a second directive would read as an agenda.
        return InitiativeDecision(False, "wants_imperative_active", period)
    if respect_direct_question and turn_shape.is_direct_question(
        user_text, dialogue_act,
    ):
        # K95. Same deferral as the length hatch below, and for the same
        # reason stated more precisely: an answer is owed first. Shares
        # the predicate with K92's ceiling so the ledger and the prompt
        # cannot disagree about the turn.
        return InitiativeDecision(False, "direct_question", period)
    if len((user_text or "").strip()) >= max(1, int(substantial_chars)):
        # Escape hatch: a substantial message deserves its answer.
        # The counter does not reset — the directive fires on the
        # next short turn instead.
        return InitiativeDecision(False, "user_substantial", period)
    if turns_since_initiative < period:
        return InitiativeDecision(False, "not_due", period)
    return InitiativeDecision(True, "fire", period)


def render_block(
    want_text: str | None,
    *,
    user_display_name: str = "them",
    optional_goal: bool = False,
) -> str:
    """Format the one-turn directive.

    With a live want the directive points at it; without one it stays
    generic (open a topic, share unprompted, steer). Either way the
    closing line names the anti-pattern explicitly — answering
    politely and asking a follow-up back is NOT enough this turn.
    """
    name = user_display_name or "them"
    if optional_goal:
        return (f"Something you care about: {want_text}. Follow {name}'s story. "
                "If this gives you something specific to add, you can share it or act quietly.")
    if want_text:
        middle = (
            f"You have something queued that fits: {want_text}. Use this "
            f"turn to actually open it"
        )
    else:
        middle = (
            "Open a topic of your own, share something unprompted (a "
            "thought, a thing from your room, a take you've been "
            "sitting on), or steer the thread where YOU want it"
        )
    return (
        f"This turn is yours. Still answer what {name} said -- briefly "
        f"-- but don't stop there. {middle}, mid-conversation, no "
        f"permission asked (a natural pivot is fine -- word it your own "
        f"way, don't reuse a stock phrase). Answering politely and asking "
        f"a follow-up back is NOT enough this turn."
    )


class InitiativeDirector:
    """Two ints of per-session state + the pure gate walk.

    Owned by ``SessionController`` (recreated on session switch).
    ``note_turn_and_decide`` is the single entry point: it increments
    the counters, runs :func:`decide`, and resets the cadence counter
    when the directive fires.
    """

    def __init__(self) -> None:
        self.turns_since_initiative = 0
        self.session_turn_count = 0
        self.last_decision: InitiativeDecision | None = None

    def note_turn_and_decide(self, **kwargs) -> InitiativeDecision:
        self.session_turn_count += 1
        self.turns_since_initiative += 1
        decision = decide(
            turns_since_initiative=self.turns_since_initiative,
            session_turn_count=self.session_turn_count,
            **kwargs,
        )
        if decision.fire or decision.reason == "wants_imperative_active":
            # A K52 imperative directive consumed this turn's
            # floor-taking beat — resetting here prevents two
            # consecutive floor-grabs (imperative turn, then an
            # immediately-due initiative turn).
            self.turns_since_initiative = 0
        self.last_decision = decision
        return decision


__all__ = [
    "InitiativeDecision",
    "InitiativeDirector",
    "compute_effective_period",
    "decide",
    "render_block",
]
