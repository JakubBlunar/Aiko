"""Aiko's wants ledger — desire with pressure (K52 personality backlog).

A small store of things Aiko *wants from the conversation* — "ask
{user} about X", "tell {user} about Y", "steer toward goal Z" — fed
from producers that already exist (curiosity seeds, K34 forward-
curiosity questions, K1 goals). The new ingredient over those source
blocks is **pressure**: each want carries an intensity in ``[0, 1]``
that grows per wall-clock day until acted on. Below the imperative
threshold the cue renders as today's soft "spend one when a lull
lands" framing; above it the cue flips imperative — "this has been on
your mind for days: bring it up THIS conversation" — which is the
sentence no existing block ever says, and the piece that turns a
permission slip into actual will.

Design choices (mirrors K15 ``vulnerability_budget``):

- **Pure module, no I/O.** All lifecycle math is pure functions over
  a frozen :class:`LedgerState`; callers read/write the single
  ``kv_meta`` JSON key ``aiko.wants_ledger`` themselves.
- **Acting on a want visibly relieves it.** Post-turn detection runs
  a content-word overlap between the turn's text and each want (the
  same shape as revival detection in ``post_turn_mixin``); a hit
  removes the want and records its ``source_ref`` in a re-entry
  cooldown map so the hourly feeder doesn't immediately re-add it.
- **Stale wants decay to nothing.** A want never acted on expires
  after ``max_age_days`` — an itch that old has faded, and silently
  dropping it keeps the ledger from becoming a guilt list.
- **Capped ledger, and capped per source.** At the cap (default 8) new
  wants are refused rather than evicting old ones — expiry is the only
  exit besides acting, so pressure ordering stays honest. A second cap
  limits how many slots any one *source* may hold, because a total cap
  filled in arrival order belongs to whichever producer is fastest:
  curiosity seeds are offered first and are never in short supply, so
  they held 7 of 8 slots and the goals and pursuits worth waiting on
  could not get in (H29).

The feeder worker lives in
:mod:`app.core.conversation.wants_ledger_worker`; the provider +
post-turn wiring live on the session mixins.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone


# ── kv_meta key ─────────────────────────────────────────────────────

# Namespaced under ``aiko.*`` alongside K15 / K27 state.
KV_WANTS_LEDGER = "aiko.wants_ledger"


# Want kinds — what acting on it looks like. ``ask`` = a question to
# the user, ``share`` = something Aiko wants to tell them, ``steer`` =
# nudging the conversation toward one of her goals.
WANT_KINDS = ("ask", "share", "steer")


# ── Dataclasses ─────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Want:
    """One thing Aiko wants from a conversation.

    ``text`` is the imperative body the prompt renders ("ask Jacob how
    the interview went"). ``source_ref`` is the dedup key tying the
    want back to its producer row (``seed:<id>`` / ``goal:<id>`` /
    ``fc:<at>`` / ``manual:<uuid>``); it also keys the re-entry
    cooldown after the want is acted on.
    """

    id: str
    text: str
    kind: str
    source: str
    source_ref: str
    created_at: str
    pressure: float
    last_growth_at: str

    @property
    def shares_own_writing(self) -> bool:
        return self.source == "curiosity_seed" and self.kind == "share"


@dataclass(frozen=True, slots=True)
class LedgerState:
    """The persisted ledger: live wants + recently-acted cooldowns.

    ``recently_acted`` maps ``source_ref`` -> acted-at ISO timestamp.
    Treated as immutable by convention — every mutation goes through
    the pure functions below, which build a fresh dict.
    """

    wants: tuple[Want, ...] = ()
    recently_acted: tuple[tuple[str, str], ...] = ()

    def acted_map(self) -> dict[str, str]:
        return dict(self.recently_acted)


# ── ISO helpers ─────────────────────────────────────────────────────


def _parse_iso(text: str | None) -> datetime | None:
    if not text:
        return None
    candidate = str(text).strip()
    if not candidate:
        return None
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _as_utc(now: datetime) -> datetime:
    return now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)


def age_days(want: Want, now: datetime) -> float:
    """Wall-clock age of a want in days (0.0 on parse failure)."""
    created = _parse_iso(want.created_at)
    if created is None:
        return 0.0
    return max(0.0, (_as_utc(now) - created).total_seconds() / 86400.0)


# ── Content-word overlap (acted-on detection) ───────────────────────

# Mirror of the revival-detection stopword posture in
# ``post_turn_mixin`` — kept local so the pure module has no session
# import. Tokens shorter than 4 chars are dropped by the tokenizer,
# so only longer common words need listing.
_STOPWORDS: frozenset[str] = frozenset({
    "that", "this", "these", "those", "with", "from", "about", "into",
    "than", "what", "when", "where", "which", "would", "could",
    "should", "will", "have", "been", "being", "does", "did", "your",
    "yours", "their", "them", "they", "really", "very", "much",
    "like", "just", "also", "some", "more", "most", "want", "wanting",
    "tell", "talk", "bring", "thing", "things",
})


def content_words(text: str) -> set[str]:
    """Lowercase content-word set for the overlap check."""
    if not text:
        return set()
    raw = re.findall(r"[A-Za-z][A-Za-z0-9'_-]+", str(text).lower())
    return {t for t in raw if len(t) >= 4 and t not in _STOPWORDS}


# ── Serialise / deserialise ─────────────────────────────────────────


def serialize(state: LedgerState) -> str:
    return json.dumps({
        "wants": [
            {
                "id": w.id,
                "text": w.text,
                "kind": w.kind,
                "source": w.source,
                "source_ref": w.source_ref,
                "created_at": w.created_at,
                "pressure": float(w.pressure),
                "last_growth_at": w.last_growth_at,
            }
            for w in state.wants
        ],
        "recently_acted": dict(state.recently_acted),
    })


def deserialize(text: str | None) -> LedgerState:
    """Parse a stored blob; corrupt input returns an empty ledger."""
    if not text:
        return LedgerState()
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return LedgerState()
    if not isinstance(data, dict):
        return LedgerState()
    wants: list[Want] = []
    for raw in data.get("wants") or []:
        if not isinstance(raw, dict):
            continue
        body = str(raw.get("text") or "").strip()
        if not body:
            continue
        try:
            pressure = max(0.0, min(1.0, float(raw.get("pressure", 0.0))))
        except (TypeError, ValueError):
            pressure = 0.0
        wants.append(Want(
            id=str(raw.get("id") or uuid.uuid4().hex[:8]),
            text=body,
            kind=str(raw.get("kind") or "ask"),
            source=str(raw.get("source") or "manual"),
            source_ref=str(raw.get("source_ref") or ""),
            created_at=str(raw.get("created_at") or ""),
            pressure=pressure,
            last_growth_at=str(raw.get("last_growth_at") or ""),
        ))
    acted_raw = data.get("recently_acted")
    acted: list[tuple[str, str]] = []
    if isinstance(acted_raw, dict):
        acted = [(str(k), str(v)) for k, v in acted_raw.items()]
    return LedgerState(wants=tuple(wants), recently_acted=tuple(acted))


# ── Lifecycle math ──────────────────────────────────────────────────


def apply_growth(
    state: LedgerState,
    now: datetime,
    *,
    growth_per_day: float,
    max_age_days: float,
    reentry_cooldown_days: float,
) -> LedgerState:
    """Grow pressure on every live want; expire the stale.

    For each want: ``pressure += growth_per_day * elapsed_days`` since
    ``last_growth_at`` (clamped to 1.0), then drop wants older than
    ``max_age_days``. Re-entry cooldown entries older than
    ``reentry_cooldown_days`` are also swept so the feeder can re-add
    a topic after the cooldown.
    """
    now_utc = _as_utc(now)
    now_iso = now_utc.isoformat()
    kept: list[Want] = []
    for want in state.wants:
        if age_days(want, now_utc) >= max_age_days > 0:
            continue  # the itch faded
        grown = want.pressure
        if growth_per_day > 0:
            anchor = _parse_iso(want.last_growth_at) or _parse_iso(want.created_at)
            if anchor is not None:
                elapsed_days = max(
                    0.0, (now_utc - anchor).total_seconds() / 86400.0,
                )
                grown = min(1.0, want.pressure + growth_per_day * elapsed_days)
        kept.append(replace(want, pressure=grown, last_growth_at=now_iso))

    acted: list[tuple[str, str]] = []
    for ref, at in state.recently_acted:
        acted_at = _parse_iso(at)
        if acted_at is None:
            continue
        if (now_utc - acted_at).total_seconds() / 86400.0 < reentry_cooldown_days:
            acted.append((ref, at))
    return LedgerState(wants=tuple(kept), recently_acted=tuple(acted))


def add_want(
    state: LedgerState,
    *,
    text: str,
    kind: str,
    source: str,
    source_ref: str,
    now: datetime,
    cap: int = 8,
    initial_pressure: float = 0.15,
    per_source_cap: int = 0,
) -> tuple[LedgerState, bool]:
    """Add a want; returns ``(new_state, added)``.

    Refused (``added=False``) when: the body is empty, the ledger is
    at cap, ``source`` already holds ``per_source_cap`` slots, the
    ``source_ref`` already exists (live or in re-entry cooldown), or the
    body's content words substantially overlap an existing want (>= 3
    shared, or all of the shorter side's words).

    ``per_source_cap`` (0 disables) exists because the total cap alone
    is decided by arrival order, and the sources do not arrive at
    comparable rates. The feeder offers curiosity seeds first and there
    are always more of them, so every slot freed anywhere in the ledger
    was refilled by a seed within minutes -- measured at 7 of 8 slots
    held by seeds, with goals and pursuits structurally unable to claim
    one (H29). The cap is per *source*, not a priority order, because
    the failure is monopoly rather than whimsy specifically: whichever
    producer is fastest would otherwise own the ledger, and the slow
    producers are the ones carrying anything durable.
    """
    body = (text or "").strip()
    if not body:
        return state, False
    if len(state.wants) >= max(1, cap):
        return state, False
    if per_source_cap > 0:
        held = sum(1 for w in state.wants if w.source == source)
        if held >= int(per_source_cap):
            return state, False
    ref = (source_ref or "").strip()
    if ref:
        if any(w.source_ref == ref for w in state.wants):
            return state, False
        if ref in state.acted_map():
            return state, False
    new_words = content_words(body)
    for existing in state.wants:
        shared = new_words & content_words(existing.text)
        if not shared:
            continue
        smaller = min(len(new_words), len(content_words(existing.text)))
        if len(shared) >= 3 or (smaller > 0 and len(shared) >= smaller):
            return state, False
    if kind not in WANT_KINDS:
        kind = "ask"
    now_iso = _as_utc(now).isoformat()
    want = Want(
        id=uuid.uuid4().hex[:8],
        text=body,
        kind=kind,
        source=(source or "manual"),
        source_ref=ref or f"manual:{uuid.uuid4().hex[:8]}",
        created_at=now_iso,
        pressure=max(0.0, min(1.0, float(initial_pressure))),
        last_growth_at=now_iso,
    )
    return LedgerState(
        wants=state.wants + (want,),
        recently_acted=state.recently_acted,
    ), True


def mark_acted(state: LedgerState, want_id: str, now: datetime) -> LedgerState:
    """Remove a want and start its re-entry cooldown."""
    target = next((w for w in state.wants if w.id == want_id), None)
    if target is None:
        return state
    acted = state.acted_map()
    acted[target.source_ref] = _as_utc(now).isoformat()
    return LedgerState(
        wants=tuple(w for w in state.wants if w.id != want_id),
        recently_acted=tuple(acted.items()),
    )


def brush_off(
    state: LedgerState,
    want_id: str,
    *,
    decay: float,
    floor: float,
) -> tuple[LedgerState, bool]:
    """Charge a want for an imperative Aiko was given and did not take.

    Returns ``(new_state, dropped)``. Pressure is what makes the
    imperative band fire, so without a cost the band is a ratchet: the
    strongest want crosses the threshold, renders its "bring it up THIS
    conversation" directive, grows again overnight, and renders it
    again — every turn, forever, for a topic she has now declined
    several times. Charging the surfaced want moves the next turn's
    strongest to a different want and lets a thoroughly-ignored one
    fall out of the ledger below ``floor``.

    Mirrors K89's thread stake, which had the same problem and the same
    answer: one polite attempt is not a stake, and an unlimited number
    of attempts is not one either.
    """
    target = next((w for w in state.wants if w.id == want_id), None)
    if target is None:
        return state, False
    lowered = max(0.0, target.pressure - max(0.0, float(decay)))
    if lowered < float(floor):
        return LedgerState(
            wants=tuple(w for w in state.wants if w.id != want_id),
            recently_acted=state.recently_acted,
        ), True
    return LedgerState(
        wants=tuple(
            replace(w, pressure=lowered) if w.id == want_id else w
            for w in state.wants
        ),
        recently_acted=state.recently_acted,
    ), False


def drop_source_refs(
    state: LedgerState, refs: set[str],
) -> tuple[LedgerState, list[str]]:
    """Remove wants whose ``source_ref`` is in ``refs``.

    Returns ``(new_state, dropped_ids)``. Unlike :func:`mark_acted`
    this does NOT record a re-entry cooldown: the want is pruned
    because its *producer is gone* (e.g. a curiosity seed was
    consumed/archived once its topic came up), not because Aiko acted
    on it — so there's nothing to cool down against, and the feeder
    won't re-offer a dead producer anyway. Without this, a want
    outlived its seed and kept growing pressure, driving Aiko to
    re-ask a question she'd already had answered.
    """
    if not refs or not state.wants:
        return state, []
    dropped = [w.id for w in state.wants if w.source_ref in refs]
    if not dropped:
        return state, []
    kept = tuple(w for w in state.wants if w.source_ref not in refs)
    return LedgerState(wants=kept, recently_acted=state.recently_acted), dropped


def detect_acted(
    state: LedgerState,
    turn_text: str,
    *,
    min_overlap: int = 3,
) -> list[str]:
    """Return ids of wants whose topic surfaced in ``turn_text``.

    ``turn_text`` should be the user message + Aiko's reply combined —
    a want is satisfied whether she raised it or the user happened to
    (once a topic has come up even briefly, it's done). The required
    overlap adapts to short want texts: ``max(2, min(min_overlap,
    len(want_words)))`` so "ask about the espresso machine" (3 content
    words) can match without needing more words than it has.
    """
    if not state.wants or not turn_text:
        return []
    turn_words = content_words(turn_text)
    if not turn_words:
        return []
    hits: list[str] = []
    for want in state.wants:
        want_words = content_words(want.text)
        if not want_words:
            continue
        required = max(2, min(int(min_overlap), len(want_words)))
        if len(want_words & turn_words) >= required:
            hits.append(want.id)
    return hits


# ── K93: which want is worth a scarce slot ──────────────────────────
#
# Pressure answers *how long has this sat unacted*, and nothing else:
# ``pressure += growth_per_day * elapsed_days``. Ranking by it therefore
# ranks by age, which is the right tie-break and the wrong first key --
# and measured over this install it is the wrong first key twice over,
# both times in whimsy's favour:
#
# 1. **A starting offset that never closes.** Seeds and forward-curiosity
#    wants are minted at 0.15, goals at 0.05, pursuits at 0.04, and all
#    of them then grow at the same rate. So a seed carries a permanent
#    ~0.11 lead -- about half a day -- over the two sources with the most
#    substance behind them. Read off the live ledger: a seed at 0.60 and
#    a goal at 0.50 are *exactly the same age* (1.8 days). The seed was
#    ahead because of where it started.
# 2. **Saturation makes it worse, not better.** At 0.25/day everything
#    reaches the 1.0 clamp in under four days, well inside the 14-day
#    TTL, after which every live want ties. ``sorted`` is stable, so the
#    tie-break becomes ledger insertion order -- and ``_candidates``
#    yields seeds first. Whimsy wins the top slot structurally at every
#    age.
#
# The consequence is the K93 finding: 217 of 244 genuine cue conversions
# (88.9%) are ``curiosity_seed``, and the scarce beats -- K53's "this
# turn is yours" directive and the imperative band -- spend themselves on
# free association because they ask for the strongest want and pressure
# cannot express substance.
#
# So substance is the first key and pressure the tie-break. A small
# ordered table, not a float per want: this is exactly the comparison
# K92 argued an LLM should never be handed as ``0.63`` vs ``0.58``, and
# the same logic applies to picking with it.
TIER_ANCHORED = 3
"""Hers, with accumulated state behind it -- a goal or an active pursuit."""
TIER_ABOUT_HIM = 2
"""A question for him. Substance, but the interview shape needs watching."""
TIER_WHIMSY = 1
"""Free-associative curiosity. Keeps its floor; loses the scarce slots."""

# Keyed by ``source``, and by ``(source, kind)`` where one source
# produces both shapes.
_SUBSTANCE_TIERS: dict[str, int] = {
    "goal": TIER_ANCHORED,
    "pursuit": TIER_ANCHORED,
    # K87's predicate already split this source in the worker: an entry
    # of *hers* becomes a ``share`` ("say what you've been chewing on")
    # and one about him becomes an ``ask`` ("ask {name} ..."). The
    # worker's own comment calls the ask shape "an interview line under a
    # different label", so the two do not belong on the same tier.
    "forward_curiosity:share": TIER_ANCHORED,
    "forward_curiosity:ask": TIER_ABOUT_HIM,
    "curiosity_seed": TIER_WHIMSY,
}
# Anything unrecognised -- a hand-added want, an MCP ``force_want``, a
# source added later -- sits in the middle rather than at either end. A
# new producer should not silently inherit whimsy's demotion, and should
# not outrank a goal without saying so.
_DEFAULT_TIER = TIER_ABOUT_HIM


def substance_tier(want: Want) -> int:
    """How much this want is worth spending a scarce beat on.

    Deliberately coarse. The ordering that is well evidenced is *whimsy
    last*; the gradations above it are a reading of K93's ladder and are
    meant to be arguable without the numbers moving much.

    One deviation from K93 as filed, which ranked "something she noticed
    about him" above "a pursuit of her own". Inverted here because K93's
    own shipping test is the K90 **own-material** rate, and because the
    only source on that tier produces a literal ``ask {name} ...`` line
    -- the interview shape K87 shipped a quota to suppress. Promoting it
    would move the metric K93 exists to move, in the wrong direction.
    """
    source = str(getattr(want, "source", "") or "")
    kind = str(getattr(want, "kind", "") or "")
    keyed = _SUBSTANCE_TIERS.get(f"{source}:{kind}")
    if keyed is not None:
        return keyed
    return _SUBSTANCE_TIERS.get(source, _DEFAULT_TIER)


def rank_for_floor(
    wants: "tuple[Want, ...] | list[Want]",
    *,
    min_pressure: float = 0.0,
    substance_first: bool = True,
) -> tuple[Want, ...]:
    """Wants worth the floor, best first.

    ``min_pressure`` filters *before* ordering, and that order matters
    more than it looks. Every consumer of this already had a pressure
    bar of its own -- the imperative band, K54's ``min_want_pressure``
    -- and reordering without filtering would hand them a want that
    fails their own gate, silently turning "she picked a better thing to
    say" into "she said nothing". Filter, then rank: the pick clears the
    caller's bar by construction and the caller's fire rate is untouched.

    ``substance_first=False`` restores pure pressure order for the A/B.
    """
    live = [
        w for w in wants
        if float(getattr(w, "pressure", 0.0) or 0.0) >= float(min_pressure)
    ]
    if substance_first:
        live.sort(key=lambda w: (substance_tier(w), w.pressure), reverse=True)
    else:
        live.sort(key=lambda w: w.pressure, reverse=True)
    return tuple(live)


def strongest_for_floor(
    wants: "tuple[Want, ...] | list[Want]",
    *,
    min_pressure: float = 0.0,
    substance_first: bool = True,
) -> Want | None:
    """The one want to spend a scarce beat on, or ``None``.

    Every site that picks a want to *say* goes through here. There were
    four of them picking independently with a copy of the same
    ``max(..., key=pressure)``, two of which are supposed to agree
    exactly -- ``render_block``'s imperative and the K55 thread-open that
    records what she was told to raise. Divergence there would open a
    thread on a different subject than the prompt asked for.
    """
    ranked = rank_for_floor(
        wants, min_pressure=min_pressure, substance_first=substance_first,
    )
    return ranked[0] if ranked else None


# ── Render ──────────────────────────────────────────────────────────


def render_block(
    state: LedgerState,
    now: datetime,
    *,
    user_display_name: str = "them",
    imperative_threshold: float = 0.7,
    soft_max: int = 2,
    substance_first: bool = True,
    optional_want: bool = False,
) -> str:
    """Format the prompt cue for the current ledger.

    Two bands:

    - **Imperative** — one want at or above ``imperative_threshold``
      gets a directive paragraph: bring it up this conversation, changing
      the subject is allowed. *Which* one is K93's question — the most
      substantial of those that clear the bar, not merely the oldest.
    - **Soft** — otherwise, up to ``soft_max`` wants (highest pressure
      first) render as a short list with the K56 "a lull is opening
      enough" framing.

    The asymmetry between the bands is deliberate. The imperative is a
    scarce, expensive beat and gets the substance ordering; the soft list
    stays in pressure order so free-associative curiosity keeps its floor
    — it is genuinely part of her character and still converts better
    than anything else on the shelf (K93). What it loses is the scarce
    slots, not its voice.

    Whether the band fires is unchanged: the imperative set is a prefix
    of pressure order, so it is non-empty on exactly the turns the old
    ``max(pressure) >= threshold`` test admitted.

    Empty ledger -> ``""`` (silent).
    """
    if not state.wants:
        return ""
    name = user_display_name or "them"
    ranked = sorted(state.wants, key=lambda w: w.pressure, reverse=True)
    strongest = strongest_for_floor(
        state.wants,
        min_pressure=imperative_threshold,
        substance_first=substance_first,
    )
    if strongest is not None:
        if strongest.source == "goal" or optional_want:
            return (f"Something you've been wanting: {strongest.text}. "
                    "Weigh what has changed and where the conversation is going. "
                    "You can leave this in the background.")
        days = age_days(strongest, now)
        if days >= 2:
            since = f"for about {int(round(days))} days"
        elif days >= 1:
            since = "since yesterday"
        else:
            since = "for a while now"
        return (
            f"Something you've been wanting: {strongest.text} -- this has "
            f"been on your mind {since}. Bring it up THIS conversation; "
            f"changing the subject to do it is allowed (pivot in your own "
            f"words, not a stock phrase). Once you've raised it, it's off "
            f"your mind -- don't force it mid-heavy-moment, but a normal "
            f"lull counts."
        )
    lines = [
        f"Things you've been wanting from a conversation with {name} "
        f"(spend one when a lull lands -- don't wait for a perfect segue):"
    ]
    for want in ranked[: max(1, soft_max)]:
        lines.append(f"- {want.text}")
    return "\n".join(lines)


__all__ = [
    "KV_WANTS_LEDGER",
    "WANT_KINDS",
    "LedgerState",
    "Want",
    "add_want",
    "age_days",
    "apply_growth",
    "TIER_ABOUT_HIM",
    "TIER_ANCHORED",
    "TIER_WHIMSY",
    "content_words",
    "deserialize",
    "detect_acted",
    "drop_source_refs",
    "mark_acted",
    "rank_for_floor",
    "strongest_for_floor",
    "substance_tier",
    "render_block",
    "serialize",
]
