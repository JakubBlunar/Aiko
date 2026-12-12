from __future__ import annotations

import dataclasses
import re
from typing import NamedTuple

from app.core.services.history_metadata import strip_history_age_prefix
from app.core.touch.touch_gestures import TOUCH_KINDS
from app.core.services.memory_tags import (
    REMEMBER_TAG_RE as _REMEMBER_TAG_PATTERN,
    REMEMBER_OPEN_TAIL_RE as _REMEMBER_OPEN_TAIL_PATTERN,
)


# Reaction grammar: ``[[reaction:NAME]]`` for a single reaction, or
# ``[[reaction:A+B]]`` for a *stack* — the renderer takes the first
# token as the primary persistent reaction and treats subsequent
# tokens as sustained companion overlays (blush + grin, etc.).
# Stacks longer than two entries are accepted by the regex but the
# persona discourages them — see ``data/persona/aiko_companion.txt``
# for the idiom.
#
# Horizontal whitespace is tolerated around the body and around the
# ``+`` separators, because the alternative is far worse than a
# garbage token: this pattern is both the *interpreter* and (via
# :func:`strip_all_meta_tags`) the *stripper*, so a body the regex
# refuses is not "ignored", it is **spoken aloud and written into the
# transcript**. A live install emitted ``[[reaction: wistful+blush]]``
# — one stray space, an otherwise perfectly legal stack — and the tag
# reached the chat bubble, TTS and the stored history, where it then
# taught her the malformed form (the H37 lesson: the transcript is
# training data). Component names are trimmed by
# :func:`app.core.affect.reactions.split_reaction_stack`, and an
# unknown component resolves to nothing, so being permissive here
# costs a dropped expression at worst. Anything still tag-shaped is
# caught by ``_META_TAG_BACKSTOP_PATTERN`` below.
_REACTION_TAG_PATTERN = re.compile(
    r"\[\[reaction:([\w+ \t]+)\]\]",
    flags=re.IGNORECASE,
)
_REACTION_AT_START_PATTERN = re.compile(
    r"^\s*\[\[reaction:([\w+ \t]+)\]\]\s*\n*",
    flags=re.IGNORECASE | re.MULTILINE,
)
_ACTION_META_LINE_PATTERN = re.compile(
    r"^(\[plan\]|\[action\]|system:\s*step\s+\d+|step\s+\d+\s*\(|awaiting confirmation)",
    flags=re.IGNORECASE,
)
_INLINE_ACTION_META_PATTERN = re.compile(
    r"\s*\[(plan|action|note)\].*$",
    flags=re.IGNORECASE,
)


def parse_reaction_at_start(text: str) -> tuple[str | None, str]:
    """If text starts with [[reaction:X]], return (X, rest). Otherwise (None, text).
    Use for streaming: call with accumulated buffer; when tag is complete, strip
    it and use rest for TTS.

    Stack form ``[[reaction:A+B]]``: only the **primary** (first)
    component is returned as the reaction name so every existing
    consumer (TTS, affect updater, mood broadcast) keeps working
    against a single-token mood string. Callers that care about the
    full stack (e.g. to fire companion overlays) should use
    :func:`parse_reaction_stack_at_start` instead — it returns the
    same primary plus the list of stacked companions.
    """
    primary, _companions, rest = parse_reaction_stack_at_start(text)
    return primary, rest


def parse_reaction_stack_at_start(
    text: str,
) -> tuple[str | None, list[str], str]:
    """Variant of :func:`parse_reaction_at_start` that surfaces the full stack.

    Returns ``(primary, companions, rest)`` where:
      - ``primary`` is the first component (or ``None`` when no tag),
      - ``companions`` is the ordered, deduped list of remaining
        components (empty for a plain ``[[reaction:X]]``),
      - ``rest`` is the input text with the leading tag stripped
        (identical to the second element of
        :func:`parse_reaction_at_start`).

    The dispatch boundary in :mod:`app.core.session.turn_runner` uses
    ``companions`` to fire long-duration overlay pulses on top of the
    persistent reaction — see the Phase 3 entry in
    ``docs/alexia-model-notes.md`` §3 / persona stack idiom.
    """
    source = str(text or "")
    match = _REACTION_AT_START_PATTERN.match(source)
    if not match:
        return None, [], source
    # Local import avoids a circular dep between
    # ``response_text_service`` and ``reactions`` at module load.
    from app.core.affect.reactions import split_reaction_stack
    components = split_reaction_stack(match.group(1))
    rest = source[match.end() :].lstrip("\n")
    if not components:
        return None, [], rest
    primary, *companions = components
    return primary, companions, rest


def extract_tts_reaction_tag(text: str) -> tuple[str | None, str]:
    source = str(text or "")
    matches = list(_REACTION_TAG_PATTERN.finditer(source))
    if not matches:
        return None, source

    reaction = matches[-1].group(1).strip().lower()
    cleaned = _REACTION_TAG_PATTERN.sub("", source)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return reaction, cleaned


def strip_all_reaction_tags(text: str) -> str:
    """Remove all [[reaction:X]] tags from text. Use for display/streaming so
    the UI never shows tags."""
    return _REACTION_TAG_PATTERN.sub("", str(text or ""))


def strip_action_meta_for_tts(text: str) -> str:
    source = str(text or "")
    if not source:
        return ""

    cleaned_lines: list[str] = []
    skip_plan_block = False
    for raw_line in source.splitlines():
        stripped_inline = _INLINE_ACTION_META_PATTERN.sub("", raw_line)
        line = stripped_inline.strip()
        lowered = line.lower()

        if not line:
            if not skip_plan_block:
                cleaned_lines.append("")
            continue

        if lowered.startswith("[plan]"):
            skip_plan_block = True
            continue

        if skip_plan_block:
            # Plan blocks are line-based; stop skipping on the next non-plan section.
            if lowered.startswith("[action]") or lowered.startswith("[note]"):
                skip_plan_block = False
            else:
                continue

        if _ACTION_META_LINE_PATTERN.match(line):
            continue

        cleaned_lines.append(stripped_inline)

    cleaned = "\n".join(cleaned_lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


# Two-tier reply: [[spoken]]...[[/spoken]] and optional [[detail]]...[[/detail]]
_SPOKEN_OPEN = "[[spoken]]"
_SPOKEN_CLOSE = "[[/spoken]]"
_DETAIL_OPEN = "[[detail]]"
_DETAIL_CLOSE = "[[/detail]]"


def parse_two_tier_reply(raw: str) -> tuple[str, str]:
    """Split reply into (spoken_part, full_for_display). If no [[spoken]] block,
    the whole reply is spoken. ``full_for_display`` has tags stripped so it can
    be shown (and optionally markdown-rendered) in the transcript."""
    source = str(raw or "").strip()
    if not source:
        return "", ""

    # Find first [[spoken]] and [[/spoken]]
    so = source.find(_SPOKEN_OPEN)
    sc = source.find(_SPOKEN_CLOSE) if so >= 0 else -1

    if so >= 0 and sc > so:
        spoken_part = source[so + len(_SPOKEN_OPEN) : sc].strip()
        # Build full_for_display: strip tags but keep content (spoken + detail)
        before = source[:so].strip()
        after = source[sc + len(_SPOKEN_CLOSE) :].strip()
        # Nothing to remove from spoken_part: it is already just what sat
        # between the spoken tags. full_for_display is before (e.g. reaction)
        # + spoken content + after (which may carry the detail block).
        parts_for_display = []
        if before:
            parts_for_display.append(_strip_two_tier_tags(before))
        parts_for_display.append(spoken_part)
        if after:
            parts_for_display.append(_strip_two_tier_tags(after))
        full_for_display = "\n\n".join(p for p in parts_for_display if p).strip()
    elif so >= 0 and sc < 0:
        # [[spoken]] without closing: treat from [[spoken]] to end as spoken
        spoken_part = source[so + len(_SPOKEN_OPEN) :].strip()
        full_for_display = _strip_two_tier_tags(source)
    else:
        spoken_part = source
        full_for_display = _strip_two_tier_tags(source)

    return spoken_part, full_for_display


def _strip_two_tier_tags(text: str) -> str:
    """Remove [[spoken]]/[[/spoken]], [[detail]]/[[/detail]] and [[reaction:X]]
    tags, keeping their content."""
    s = str(text or "")
    for tag in (_SPOKEN_OPEN, _SPOKEN_CLOSE, _DETAIL_OPEN, _DETAIL_CLOSE):
        s = s.replace(tag, "")
    s = _REACTION_TAG_PATTERN.sub("", s)
    return s.strip()


_DETAIL_BLOCK_PATTERN = re.compile(
    r"\[\[detail\]\][\s\S]*?(?:\[\[/detail\]\]|\Z)",
    flags=re.IGNORECASE,
)

# Phase 3c: self-correction grammar.
#   [[correct]]old text[[/correct]]new text
# Behaviour:
#   - TTS says ONLY the ``new text`` (the old text was a slip).
#   - Chat UI keeps the structured marker so it can render the old text
#     with strikethrough and the new text as a replacement (the
#     stripped-down text-only fallback also keeps just the new text).
#   - A ``tsk`` earcon plays at the correction boundary (handled by
#     :class:`TurnRunner` on top of the existing earcon plumbing).
_CORRECTION_OPEN = "[[correct]]"
_CORRECTION_CLOSE = "[[/correct]]"
_CORRECTION_BLOCK_PATTERN = re.compile(
    r"\[\[correct\]\]([\s\S]*?)\[\[/correct\]\]",
    flags=re.IGNORECASE,
)
# Matches an unclosed [[correct]]... at end of string. Used by
# :func:`safe_visible_prefix` to hold back the in-progress correction.
_CORRECTION_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[correct\]\][\s\S]*\Z",
    flags=re.IGNORECASE,
)


def extract_corrections(text: str) -> list[tuple[str, int]]:
    """Return ``(old_text, end_offset)`` pairs for every fully-formed
    ``[[correct]]old[[/correct]]`` block in ``text``. ``end_offset`` is
    the character position **just after** ``[[/correct]]`` in the
    original string — useful for splicing in a ``tsk`` earcon at the
    boundary.
    """
    source = str(text or "")
    out: list[tuple[str, int]] = []
    for match in _CORRECTION_BLOCK_PATTERN.finditer(source):
        out.append((match.group(1), match.end()))
    return out


def strip_correction_for_tts(text: str) -> str:
    """Drop the ``old`` text from every correction block so TTS only
    speaks the corrected version. Surrounding whitespace is preserved
    so we don't merge two sentences accidentally.
    """
    source = str(text or "")
    if not source:
        return source
    return _CORRECTION_BLOCK_PATTERN.sub("", source)

# Phase 1c: stage-direction earcons. ``[[laugh]]`` / ``[[sigh]]`` etc.
# are stripped from chat text and surfaced as side-channel markers
# routed to ``EarconPlayer``. ``[[tsk]]`` is reserved for Phase 3c
# (self-correction) but lives in the same grammar so we don't have
# to re-thread the parser later.
STAGE_DIRECTION_KINDS: tuple[str, ...] = (
    "laugh", "sigh", "gasp", "hum", "tsk",
    # Layer 4: expanded palette (chuckle / soft_sigh / sharp_gasp /
    # breath / mm). The synth recipes live in :mod:`app.audio.earcons`;
    # the cadence layer auto-sprinkles ``breath`` / ``soft_sigh`` on
    # opening melancholy / wistful / sad sentences but the LLM can
    # still emit any of them inline via ``[[chuckle]]`` etc.
    "chuckle", "soft_sigh", "sharp_gasp", "breath", "mm",
)
_STAGE_DIRECTION_PATTERN = re.compile(
    r"\[\[[ \t]*(" + "|".join(STAGE_DIRECTION_KINDS) + r")[ \t]*\]\]",
    flags=re.IGNORECASE,
)
# Phase 4a: [[agenda:goal]] / [[agenda:0.7:goal]] — extracted by
# AgendaStore in SessionController and stripped from user-visible text.
_AGENDA_TAG_PATTERN = re.compile(
    r"\[\[agenda(?::[0-9.]+)?:[^\]]*?\]\]",
    flags=re.IGNORECASE,
)
_AGENDA_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[agenda(?::[0-9.]+)?:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# Schema v7: [[moment:vibe:short summary]] — Aiko-curated shared moment
# (see :mod:`app.core.relationship.shared_moment_extractor`). Stripped from chat text
# and TTS; persisted to a ``shared_moment`` memory row by
# SessionController. The grammar matches the [[remember:…]] family so
# the streaming hold logic in :func:`safe_visible_prefix` already covers
# the in-progress tail.
_MOMENT_TAG_PATTERN = re.compile(
    r"\[\[moment:[^\]]*?\]\]",
    flags=re.IGNORECASE,
)
_MOMENT_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[moment:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# H9: [[diary:entry text]] — an intentional first-person diary entry Aiko
# chooses to write. Stripped from chat text and TTS; persisted to a
# ``diary`` memory row by :class:`TurnRunner`. Matches the [[remember:…]]
# family so the streaming hold in :func:`safe_visible_prefix` already
# covers the in-progress tail.
_DIARY_TAG_PATTERN = re.compile(
    r"\[\[diary:[^\]]*?\]\]",
    flags=re.IGNORECASE,
)
_DIARY_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[diary:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# Capturing variant used by :func:`extract_diary_entries` to pull the body.
_DIARY_TAG_CAPTURE = re.compile(
    r"\[\[diary:(?P<body>[^\]]+?)\]\]",
    flags=re.IGNORECASE,
)

# Schema v43: model-proposed sleep lifecycle decisions. Code validates the
# edge against SleepStore; this parser only extracts the closed proposal.
_SLEEP_TAG_PATTERN = re.compile(
    r"\[\[sleep:[ \t]*(wake|stay_asleep|fully_awake|back_to_sleep|"
    r"wind_down|fall_asleep|cancel)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_SLEEP_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[sleep:[^\]]*\Z",
    flags=re.IGNORECASE,
)


def extract_sleep_decisions(text: str) -> list[str]:
    """Return normalized, closed ``[[sleep:...]]`` proposals in order."""
    return [match.group(1).strip().lower() for match in _SLEEP_TAG_PATTERN.finditer(
        str(text or "")
    )]


def extract_diary_entries(text: str) -> list[str]:
    """Return the body of every fully-formed ``[[diary:...]]`` tag.

    H9 — Aiko's self-authored diary channel. Each returned string is the
    entry text (trimmed) in the order it appeared. Whitespace-only bodies
    are dropped; deduplication / length gating is the caller's job (the
    :class:`TurnRunner` harvest applies a minimum length and a per-turn
    seen-set).
    """
    source = str(text or "")
    if not source:
        return []
    out: list[str] = []
    for match in _DIARY_TAG_CAPTURE.finditer(source):
        body = (match.group("body") or "").strip()
        if body:
            out.append(body)
    return out

# Layer 3 (expressive speech): [[prosody:NAME]] — per-sentence vocal
# delivery tag, orthogonal to [[reaction:X]] (mood label) and the
# stage-direction earcons. Five values for v1: ``whisper``, ``soft``,
# ``slow``, ``fast``, ``firm``. Each maps to a small overlay applied
# by :class:`app.core.voice.cadence.ProsodyDispatcher` (speed multiplier +
# gain dB + sometimes a pause hint). Leading position in the
# sentence wins; trailing tags are still stripped from chat / TTS by
# :func:`strip_all_meta_tags` so a misplaced tag never leaks audio.
PROSODY_TAG_VALUES: tuple[str, ...] = (
    "whisper", "soft", "slow", "fast", "firm", "pause",
)
# Every value-bearing pattern below tolerates horizontal whitespace
# around its body for the reason spelled out at ``_REACTION_TAG_PATTERN``:
# these regexes double as the strippers, so a body they refuse gets
# spoken rather than ignored. Consumers already ``.strip()`` the group.
_PROSODY_TAG_PATTERN = re.compile(
    r"\[\[prosody:[ \t]*(?P<label>[a-z_]+)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_PROSODY_LEADING_PATTERN = re.compile(
    r"^\s*\[\[prosody:[ \t]*(?P<label>[a-z_]+)[ \t]*\]\]\s*",
    flags=re.IGNORECASE,
)
_PROSODY_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[prosody:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# A complete prosody tag *with* any horizontal whitespace flanking it.
# Used by :func:`strip_all_meta_tags` to collapse a mid-sentence tag and
# the spaces on both sides ("cute. [[prosody:soft]] I" -> "cute. I") into
# a single space, so the live-streamed text doesn't show a double space
# where the tag used to be. (The persisted copy is whitespace-collapsed by
# ``sanitize_assistant_text`` regardless; this fixes the streamed bubble.)
_PROSODY_TAG_SURROUNDED_PATTERN = re.compile(
    r"[ \t]*\[\[prosody:[ \t]*[a-z_]+[ \t]*\]\][ \t]*",
    flags=re.IGNORECASE,
)


def parse_prosody_tag(text: str) -> str | None:
    """Return the leading ``[[prosody:LABEL]]`` value (if any).

    The cadence dispatcher consumes this as a per-sentence overlay
    on top of the reaction-derived ``ProsodyParams``. Single-valued
    per sentence -- a sentence can carry at most one prosody tag,
    and only when the tag is at the *start* of the sentence (a
    middle-of-the-sentence tag still gets stripped by
    :func:`strip_all_meta_tags` but doesn't drive prosody, mirroring
    the leading-tag idiom of :func:`parse_reaction_at_start`).

    Returns the lowercased label when valid, else ``None``.
    """
    source = str(text or "")
    match = _PROSODY_LEADING_PATTERN.match(source)
    if not match:
        return None
    label = (match.group("label") or "").strip().lower()
    if not label or label not in PROSODY_TAG_VALUES:
        return None
    return label


def consume_leading_prosody_tag(text: str) -> tuple[str | None, str]:
    """Strip the leading ``[[prosody:LABEL]]`` from ``text``.

    Returns ``(label_or_None, remainder)``. Used by the cadence
    dispatcher: consume the leading tag, route it through the
    overlay table, then dispatch the remainder as the spoken
    sentence. A non-leading or malformed tag returns
    ``(None, text)`` and is dropped only by
    :func:`strip_all_meta_tags` later in the pipeline.
    """
    label = parse_prosody_tag(text)
    if label is None:
        return None, str(text or "")
    source = str(text or "")
    rest = _PROSODY_LEADING_PATTERN.sub("", source, count=1)
    return label, rest


# H1: [[arc:NAME]] — Aiko's optional self-tag of the conversation arc
# (one of the six values in :data:`app.core.conversation.conversation_arc.VALID_ARCS`).
# Stripped from display + TTS like the other meta tags; consumed by
# :class:`ArcStore.set_from_self_tag` at confidence 0.85 so a regex hit
# can't immediately overwrite it. Tag is single-valued per turn -- if
# Aiko emits more than one, callers take the last and ignore the rest.
_ARC_TAG_PATTERN = re.compile(
    r"\[\[arc:[ \t]*(?P<arc>[a-z_]+)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_ARC_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[arc:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# F2 personality backlog: [[gap:topic:short question]] — knowledge-gap
# journal entry (see :mod:`app.core.memory.knowledge_gap_extractor`). Same
# stripping treatment as [[remember:...]] and [[moment:...]]: invisible
# to chat / TTS, persisted to a ``knowledge_gap`` memory row by
# SessionController._post_turn_inner_life. F1's background fact-checker
# may later resolve the gap and write the answer alongside it.
_GAP_TAG_PATTERN = re.compile(
    r"\[\[gap:[^\]]*?\]\]",
    flags=re.IGNORECASE,
)
_GAP_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[gap:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# F5 personality backlog: [[conflict:reason]] — Aiko self-flag for a
# memory contradiction she noticed mid-turn ("hold on, that doesn't
# match what you told me last week"). The body is a short free-text
# reason (4-200 chars, no square brackets / newlines) the worker
# logs alongside the auto-detected pair. Stripped from chat / TTS
# the same way as ``[[gap:...]]``; the SessionController dispatch
# (``_post_turn_inner_life``) logs the reason and force_runs the
# F5 worker so the conflict surfaces in the next idle window.
_CONFLICT_TAG_PATTERN = re.compile(
    r"\[\[conflict:([^\[\]\n]{4,200}?)\]\]",
    flags=re.IGNORECASE,
)
_CONFLICT_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[conflict:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# K1 personality backlog: [[goal:summary]] — Aiko self-tag declaring
# one of her own long-term personal goals (something she wants to grow
# into / explore / become better at). Single colon, body is a short
# free-text summary (4-200 chars, no square brackets / newlines).
# Stripped from chat / TTS the same way as ``[[gap:...]]``. The
# SessionController dispatch (``_post_turn_inner_life``) hands every
# extracted tag to :meth:`app.core.goals.goal_store.GoalStore.add_goal`.
_GOAL_TAG_PATTERN = re.compile(
    r"\[\[goal:([^\[\]\n]{4,200}?)\]\]",
    flags=re.IGNORECASE,
)
_GOAL_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[goal:[^\]]*\Z",
    flags=re.IGNORECASE,
)


# K2 personality backlog: [[predict:kind:topic:state:confidence]] —
# Aiko self-tag for a theory-of-mind prediction about the user
# ("I think Jacob is excited about the tokyo trip"). The grammar
# uses four colon-separated fields mirroring the existing
# ``[[moment:vibe:summary]]`` precedent:
#
#   kind        -- 'mood' | 'opinion' (canonical, lowercased)
#   topic       -- short topic phrase, 2-80 chars, no '[' / ']' / '\n'
#   state       -- predicted state phrase, 2-120 chars, same character set
#   confidence  -- decimal in [0, 1], one or two digit fraction OK
#
# Examples::
#
#   [[predict:mood:tokyo trip:excited:0.8]]
#   [[predict:opinion:rust language:overhyped:0.6]]
#
# Stripped from chat / TTS the same way as ``[[conflict:...]]``.
# The SessionController dispatch (``_post_turn_inner_life``) calls
# :func:`extract_predict_tags` and upserts each tuple via
# :class:`app.core.relationship.belief_store.BeliefStore`, then force_runs the
# K2 worker so any belief Aiko already inferred gets a fresh
# gap-detector evaluation in the same tick.
_PREDICT_TAG_PATTERN = re.compile(
    r"\[\[predict:[ \t]*"
    r"([a-zA-Z]{3,12})[ \t]*:"     # kind
    r"([^:\[\]\n]{2,80}?):"        # topic
    r"([^:\[\]\n]{2,120}?):"       # predicted state
    r"[ \t]*(\d{1}(?:\.\d{1,3})?)[ \t]*"  # confidence (0, 1, 0.7, 0.85, ...)
    r"\]\]",
    flags=re.IGNORECASE,
)
_PREDICT_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[predict:[^\]]*\Z",
    flags=re.IGNORECASE,
)

# Alexia bundle: [[overlay:NAME]] fires a transient overlay pulse on
# the avatar (sweat / blush / dizzy / question / ...). The grammar
# is identical in shape to ``[[reaction:X]]`` — the LLM emits one
# inline and the renderer pulses the corresponding parameter for
# ~1.5s. Stripped from chat text and TTS; surfaced to the avatar via
# the ``avatar_overlay`` WS event by :class:`TurnRunner`.
#
# Stacked form ``[[overlay:A+B]]`` (Phase 3 expression overhaul):
# the body matches ``X+Y[+Z…]`` and the dispatch path
# (``turn_runner._emit_overlay_stack``) splits on ``+`` so each
# component fires a separate overlay pulse. ``OverlayChannel``
# already supports concurrent param pulses, so ``blush+grin`` runs
# them additively (blush is a Param58 pulse; grin is an
# ``expr:lzx`` pulse and locks the expression slot for its
# lifetime, the others paint their own params alongside it).
_OVERLAY_TAG_PATTERN = re.compile(
    r"\[\[overlay:[ \t]*([A-Za-z_][A-Za-z0-9_+ \t]*?)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_OVERLAY_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[overlay:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# Alexia bundle: [[outfit:NAME]] is a persistent outfit override.
# Same shape as overlay but the SessionController treats it as
# sticky state (until the next circadian boundary) rather than a
# transient pulse.
_OUTFIT_TAG_PATTERN = re.compile(
    r"\[\[outfit:[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_OUTFIT_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[outfit:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# Alexia bundle: [[motion:NAME]] plays a Live2D motion file.
_MOTION_TAG_PATTERN = re.compile(
    r"\[\[motion:[ \t]*([A-Za-z_][A-Za-z0-9_]*)[ \t]*\]\]",
    flags=re.IGNORECASE,
)
_MOTION_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[motion:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# K31 soft physicality: ``[[touch:KIND]]`` reaches toward the user with
# a small physical gesture (hug, head_pat, poke, wave, ...). B7 opened
# the vocabulary: the KIND can be one of the curated built-ins OR a
# fresh kind Aiko coins in the moment, with two optional trailing
# fields -- ``[[touch:KIND]]``, ``[[touch:KIND:emoji]]``, or
# ``[[touch:KIND:emoji:label phrase]]`` (empty emoji slot is allowed:
# ``[[touch:KIND::label phrase]]``). The label may contain spaces and
# colons (it's the last field). The dispatch path threads through
# ``TurnRunner.on_touch`` -> ``avatar_mixin._emit_avatar_touch`` -> WS
# ``avatar_touch`` event. The literal touch is sold by the bubble footer
# badge + persona action banner; the avatar lean-in is an approximation
# because the Alexia rig has no real reach params.
_TOUCH_TAG_PATTERN = re.compile(
    r"\[\[touch:[ \t]*([A-Za-z_][A-Za-z0-9_]*(?: [^:\[\]\r\n]{1,160}?)?)[ \t]*"
    r"(?::([^:\]\[]*))?(?::([^\]\[]*))?\]\]",
    flags=re.IGNORECASE,
)
_TOUCH_OPEN_TAIL_PATTERN = re.compile(
    r"\[\[touch:[^\]]*\Z",
    flags=re.IGNORECASE,
)
# A model sometimes uses the gesture kind as the tag name. Suppress its
# private payload on display only. Side effects still require the touch grammar.
_MISNAMED_TOUCH_PATTERN = re.compile(
    r"\[\[(?:" + "|".join(map(re.escape, TOUCH_KINDS))
    + r")(?:\]\]|:[^\[\]\n]*(?:\]\]|\]?\Z))",
    re.IGNORECASE,
)


class TouchCommand(NamedTuple):
    """One parsed ``[[touch:...]]`` marker.

    ``kind`` is lowercased; ``emoji`` / ``label`` are the optional
    trailing fields (empty string when the tag omitted them). ``offset``
    is the char position of the tag in the source string (list order is
    preserved so consecutive tags read as separate entries).
    """

    kind: str
    emoji: str
    label: str
    offset: int


def extract_overlays(text: str) -> list[tuple[str, int]]:
    """Return ``(name, char_offset)`` overlay markers from ``text``.

    Position is the offset *into the original string* so callers can
    splice the dispatch in at the right point in the stream.
    """
    source = str(text or "")
    if not source:
        return []
    return [
        (m.group(1).strip().lower(), m.start())
        for m in _OVERLAY_TAG_PATTERN.finditer(source)
    ]


def extract_outfit_commands(text: str) -> list[tuple[str, int]]:
    """Return ``(name, char_offset)`` ``[[outfit:NAME]]`` markers."""
    source = str(text or "")
    if not source:
        return []
    return [
        (m.group(1).strip().lower(), m.start())
        for m in _OUTFIT_TAG_PATTERN.finditer(source)
    ]


def extract_motion_commands(text: str) -> list[tuple[str, int]]:
    """Return ``(name, char_offset)`` ``[[motion:NAME]]`` markers."""
    source = str(text or "")
    if not source:
        return []
    return [
        (m.group(1).strip().lower(), m.start())
        for m in _MOTION_TAG_PATTERN.finditer(source)
    ]


def touch_command(match: re.Match) -> TouchCommand:
    """Free text and the original kind:emoji:label grammar share one dispatch."""
    action = match.group(1).strip()
    label = (match.group(3) or "").strip()
    if " " in action:
        # A phrase is the movement itself, never a new built-in command.
        label = action
        action = "act"
    return TouchCommand(kind=action.lower(), emoji=(match.group(2) or "").strip(),
                        label=label, offset=match.start())


def extract_touch_commands(text: str) -> list[TouchCommand]:
    """Return :class:`TouchCommand` markers for every ``[[touch:...]]``.

    Captures the open-vocabulary fields (B7): ``kind`` (lowercased) plus
    the optional ``emoji`` / ``label`` trailing fields. Stays in
    canonical list-order so consecutive ``[[touch:hug]] [[touch:hug]]``
    reads as two entries.
    """
    source = str(text or "")
    if not source:
        return []
    return [touch_command(m) for m in _TOUCH_TAG_PATTERN.finditer(source)]


# H14 — ``[[activity:short verb]]`` lets the chat model set what Aiko is
# doing right now, inline during a turn (open-vocab, snake_cased downstream).
# Parsed + stripped here, applied post-turn via ``update_world_state`` so it
# never leaks into the chat transcript / TTS.
_ACTIVITY_TAG_PATTERN = re.compile(r"\[\[activity:([^\]\[]+)\]\]", re.IGNORECASE)
_ACTIVITY_OPEN_TAIL_PATTERN = re.compile(r"\[\[activity:[^\]]*\Z", re.IGNORECASE)

# Every colon-style tag name Aiko can emit. The specific patterns above
# each *interpret* one of these; this list is what makes stripping a
# separate, deliberately permissive job — see
# ``_META_TAG_BACKSTOP_PATTERN``.
_META_TAG_NAMES: tuple[str, ...] = (
    "reaction", "remember", "agenda", "moment", "diary", "arc", "gap",
    "conflict", "goal", "predict", "overlay", "outfit", "motion",
    "touch", "activity", "prosody", "sleep", "clarify",
)
#: Backstop for the whole family, including single or mismatched brackets
#: emitted by models that do not follow the canonical ``[[name:body]]`` grammar.
#:
#: Stripping and interpreting are different jobs with opposite risk
#: profiles — an unrecognised body should cost a side-effect, never a
#: leak — and sharing one regex for both silently coupled them. The
#: value of being strict about a body is that garbage does not drive
#: behaviour; the *cost* was that garbage got spoken aloud and stored,
#: because the same refusal that skipped the side-channel also skipped
#: the strip. Whitespace was merely the variant that showed up in the
#: wild (``[[reaction: wistful+blush]]``); this catches the next one
#: too — a stray character, a wrong-cased name, a body no taxonomy
#: knows — without weakening any interpreter.
_META_TAG_BACKSTOP_PATTERN = re.compile(
    r"\[{1,2}[ \t]*(?:" + "|".join(_META_TAG_NAMES) + r")[ \t]*:[^\]]*\]{1,2}",
    flags=re.IGNORECASE,
)
# Apply the same vocabulary and whitespace tolerance to unfinished tags.
# These tails are private even when no interpreter accepts their body.
_META_TAG_BACKSTOP_OPEN_TAIL_PATTERN = re.compile(
    r"\[{1,2}[ \t]*(?:" + "|".join(_META_TAG_NAMES) + r")[ \t]*:[^\]]*\Z",
    flags=re.IGNORECASE,
)


def extract_activity_tag(text: str) -> str | None:
    """Return the LAST ``[[activity:...]]`` verb in ``text``, or None.

    Single-valued per turn by intent: if Aiko emits more than one, the
    most recent wins (it reflects what she ended the turn doing).
    """
    if not text:
        return None
    last: str | None = None
    for m in _ACTIVITY_TAG_PATTERN.finditer(str(text)):
        value = (m.group(1) or "").strip()
        if value:
            last = value
    return last


def parse_arc_tags(text: str) -> list[str]:
    """Return every well-formed ``[[arc:NAME]]`` value from ``text``.

    Values are lowercased and trimmed; validation against
    :data:`app.core.conversation.conversation_arc.VALID_ARCS` happens at the dispatch
    site (this module avoids the import cycle). Tag is intentionally
    single-valued per turn -- if Aiko emits more than one, the dispatcher
    takes ``parse_arc_tags(...)[-1]`` and ignores the rest.
    """
    source = str(text or "")
    if not source:
        return []
    out: list[str] = []
    for m in _ARC_TAG_PATTERN.finditer(source):
        value = (m.group("arc") or "").strip().lower()
        if value:
            out.append(value)
    return out


def extract_goal_tags(text: str) -> list[str]:
    """Return the trimmed body of every ``[[goal:summary]]`` tag in ``text``.

    Duplicates within a single text (case-insensitive) are collapsed
    so a repeated tag inside the same reply doesn't flood the goal
    journal. Empty / malformed tags are silently skipped.
    """
    source = str(text or "")
    if not source:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for m in _GOAL_TAG_PATTERN.finditer(source):
        body = (m.group(1) or "").strip()
        if not body:
            continue
        key = body.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(body)
    return out


def extract_conflict_tags(text: str) -> list[str]:
    """Return the body of every well-formed ``[[conflict:reason]]`` tag.

    The body is trimmed but preserves the original case (the F5 worker
    logs it verbatim alongside the auto-detected pair). Empty / mal-
    formed tags are skipped.
    """
    source = str(text or "")
    if not source:
        return []
    out: list[str] = []
    for m in _CONFLICT_TAG_PATTERN.finditer(source):
        body = (m.group(1) or "").strip()
        if body:
            out.append(body)
    return out


@dataclasses.dataclass(frozen=True, slots=True)
class PredictTag:
    """Parsed ``[[predict:kind:topic:state:confidence]]`` tuple.

    The K2 dispatch path on :class:`SessionController` hands these
    straight to :meth:`BeliefStore.upsert`. ``kind`` and ``topic`` are
    lowercased + trimmed; ``predicted_state`` preserves its original
    casing because UI / TTS render it back to the user. ``confidence``
    is clamped to ``[0, 1]``.
    """

    kind: str
    topic: str
    predicted_state: str
    confidence: float


def extract_predict_tags(text: str) -> list[PredictTag]:
    """Return every well-formed ``[[predict:kind:topic:state:conf]]`` tag.

    Malformed tags (kind outside ``{mood, opinion}``, empty topic/state,
    confidence outside ``[0, 1]``) are silently skipped so a partial
    LLM emission can never break the turn.
    """
    source = str(text or "")
    if not source:
        return []
    out: list[PredictTag] = []
    for m in _PREDICT_TAG_PATTERN.finditer(source):
        kind = (m.group(1) or "").strip().lower()
        topic = (m.group(2) or "").strip().lower()
        state = (m.group(3) or "").strip()
        try:
            confidence = float(m.group(4))
        except ValueError:
            continue
        if kind not in ("mood", "opinion"):
            continue
        if not topic or not state:
            continue
        confidence = max(0.0, min(1.0, confidence))
        out.append(
            PredictTag(
                kind=kind,
                topic=topic,
                predicted_state=state,
                confidence=confidence,
            )
        )
    return out


def strip_all_meta_tags(text: str, *, streaming: bool = False) -> str:
    """Remove every closed meta tag the assistant emits.

    Behaviour:
      - ``[[reaction:X]]`` markers: removed (content is the marker itself).
      - ``[[spoken]]`` / ``[[/spoken]]`` markers: removed, content kept (so a
        legacy two-tier reply degrades into spoken-only).
      - ``[[detail]]...[[/detail]]`` block: marker AND content removed.
      - ``[[detail]]`` opener with no closing tag yet (end of text): everything
        from the opener to end is suppressed (private detail-in-progress).
      - ``[[remember:...]]`` block: marker AND content removed (private).
      - ``[[remember:...`` opener with no closing ``]]`` yet: suppressed
        through end of text.
      - any other *closed* ``[[name:body]]`` from :data:`_META_TAG_NAMES`
        whose body no interpreter accepted: removed by
        ``_META_TAG_BACKSTOP_PATTERN``. A tag we cannot parse must still
        never be visible. Single or mismatched brackets are stripped too,
        without making malformed tags eligible for control side-effects.

    Bare leading history clock and known mood labels are also removed. ``streaming=True``
    holds unresolved prefixes until they can be distinguished from literal
    brackets and Markdown links.

    Does NOT call ``.strip()`` on ordinary prose, so streaming callers can keep
    monotonic ``len(visible)`` offsets across deltas. Recognized colon-style
    openers suppress an unclosed tail too. Shorter, ambiguous prefixes need
    :func:`safe_visible_prefix` for streaming display.
    """
    s = str(text or "")
    if not s:
        return s
    # Phase 3c: drop ``[[correct]]old[[/correct]]`` blocks entirely so
    # only the corrected text survives in plain-text views (TTS, DB
    # transcript). The chat UI receives the raw text upstream and is
    # expected to render strikethrough on the ``old`` span itself.
    s = _CORRECTION_BLOCK_PATTERN.sub("", s)
    # Unclosed correction opener at end of stream: hide the in-progress
    # ``old`` text until the close arrives.
    s = _CORRECTION_OPEN_TAIL_PATTERN.sub("", s)
    # Drop fully-formed detail blocks first (greedy on the *content*).
    s = _DETAIL_BLOCK_PATTERN.sub("", s)
    # Drop an unclosed detail opener that runs off the end of the string.
    open_idx = s.lower().rfind("[[detail]]")
    if open_idx >= 0 and "[[/detail]]" not in s[open_idx:].lower():
        s = s[:open_idx]
    # Drop fully-formed remember tags + content.
    s = _REMEMBER_TAG_PATTERN.sub("", s)
    # Drop an unclosed remember opener that runs off the end.
    s = _REMEMBER_OPEN_TAIL_PATTERN.sub("", s)
    # Phase 4a: same treatment for [[agenda:...]].
    s = _AGENDA_TAG_PATTERN.sub("", s)
    s = _AGENDA_OPEN_TAIL_PATTERN.sub("", s)
    # Schema v7: same treatment for [[moment:vibe:summary]].
    s = _MOMENT_TAG_PATTERN.sub("", s)
    s = _MOMENT_OPEN_TAIL_PATTERN.sub("", s)
    # H9: same treatment for [[diary:entry] self-authored journal entries.
    s = _DIARY_TAG_PATTERN.sub("", s)
    s = _DIARY_OPEN_TAIL_PATTERN.sub("", s)
    # Schema v43: sleep decisions are an invisible control side-channel.
    s = _SLEEP_TAG_PATTERN.sub("", s)
    s = _SLEEP_OPEN_TAIL_PATTERN.sub("", s)
    # H1: same treatment for [[arc:NAME]] self-tags.
    s = _ARC_TAG_PATTERN.sub("", s)
    s = _ARC_OPEN_TAIL_PATTERN.sub("", s)
    # Layer 3: per-sentence [[prosody:LABEL]] vocal-delivery tags.
    # The leading tag at sentence start has already been consumed by
    # :func:`consume_leading_prosody_tag` upstream and routed into the
    # cadence overlay; this strip catches misplaced / trailing tags
    # so they don't reach TTS or the chat transcript. Collapse the tag
    # together with any flanking horizontal whitespace into a single
    # space first (so a mid-sentence tag doesn't leave a double space),
    # then fall back to the bare-tag strip for any tag missed by the
    # whitespace variant, and finally drop an unclosed trailing opener.
    s = _PROSODY_TAG_SURROUNDED_PATTERN.sub(" ", s)
    s = _PROSODY_TAG_PATTERN.sub("", s)
    s = _PROSODY_OPEN_TAIL_PATTERN.sub("", s)
    # F2: same treatment for [[gap:topic:question]].
    s = _GAP_TAG_PATTERN.sub("", s)
    s = _GAP_OPEN_TAIL_PATTERN.sub("", s)
    # F5: same treatment for [[conflict:reason]] self-tags.
    s = _CONFLICT_TAG_PATTERN.sub("", s)
    s = _CONFLICT_OPEN_TAIL_PATTERN.sub("", s)
    # K1: same treatment for [[goal:summary]] self-tags. The body is
    # extracted upstream by :func:`extract_goal_tags` and dispatched
    # in ``_post_turn_inner_life``; the strip here makes the tag
    # invisible to chat / TTS regardless of whether the side-channel
    # ran.
    s = _GOAL_TAG_PATTERN.sub("", s)
    s = _GOAL_OPEN_TAIL_PATTERN.sub("", s)
    # K2: same treatment for [[predict:kind:topic:state:confidence]].
    s = _PREDICT_TAG_PATTERN.sub("", s)
    s = _PREDICT_OPEN_TAIL_PATTERN.sub("", s)
    # Alexia bundle: drop fully-formed overlay / outfit / motion tags
    # + their unclosed openers at end-of-stream. Side-channel
    # (TurnRunner) extracted them earlier; stripping here guarantees
    # they never leak into the chat transcript or TTS even if that
    # side-channel was skipped.
    s = _OVERLAY_TAG_PATTERN.sub("", s)
    s = _OVERLAY_OPEN_TAIL_PATTERN.sub("", s)
    s = _OUTFIT_TAG_PATTERN.sub("", s)
    s = _OUTFIT_OPEN_TAIL_PATTERN.sub("", s)
    s = _MOTION_TAG_PATTERN.sub("", s)
    s = _MOTION_OPEN_TAIL_PATTERN.sub("", s)
    # K31 soft physicality: drop ``[[touch:KIND]]`` tags so they never
    # leak into chat / TTS. The side-channel (``TurnRunner.on_touch``)
    # extracted them earlier; this is the belt-and-braces strip.
    s = _TOUCH_TAG_PATTERN.sub("", s)
    s = _TOUCH_OPEN_TAIL_PATTERN.sub("", s)
    s = _MISNAMED_TOUCH_PATTERN.sub("", s)
    # H14: drop ``[[activity:verb]]`` self-tags (applied post-turn via
    # update_world_state). Never leaks into chat / TTS.
    s = _ACTIVITY_TAG_PATTERN.sub("", s)
    s = _ACTIVITY_OPEN_TAIL_PATTERN.sub("", s)
    # Phase 1c: stage-direction earcons are stripped from display text;
    # the audio side-channel pulls them via :func:`extract_stage_directions`
    # before this stripping runs. Stripping here keeps the chat
    # transcript clean even if the side-channel was skipped.
    s = _STAGE_DIRECTION_PATTERN.sub("", s)
    # Strip the spoken/reaction markers (content kept for spoken).
    for tag in (_SPOKEN_OPEN, _SPOKEN_CLOSE):
        s = re.sub(re.escape(tag), "", s, flags=re.IGNORECASE)
    s = _REACTION_TAG_PATTERN.sub("", s)
    # Last line of defence: anything still shaped like a closed meta tag
    # had a body no interpreter above accepted. Drop it rather than let
    # it reach the bubble, the transcript or TTS.
    s = _META_TAG_BACKSTOP_PATTERN.sub("", s)
    s = _META_TAG_BACKSTOP_OPEN_TAIL_PATTERN.sub("", s)
    return strip_history_age_prefix(s, streaming=streaming)


def split_text_with_stage_directions(text: str) -> list[tuple[str, str]]:
    """Split ``text`` into a sequence of ``("text", chunk)`` /
    ``("earcon", kind)`` pairs preserving order.

    Used by :class:`TtsQueue` to interleave short audio cues (laughs,
    sighs, gasps) into spoken playback. The text chunks still carry
    everything else (reaction tags, etc.); the caller is expected to
    run :func:`strip_all_meta_tags` on them before synthesis.

    Example::

        >>> split_text_with_stage_directions("Yeah [[laugh]] right.")
        [("text", "Yeah "), ("earcon", "laugh"), ("text", " right.")]
    """
    source = str(text or "")
    if not source:
        return []
    pieces: list[tuple[str, str]] = []
    cursor = 0
    for match in _STAGE_DIRECTION_PATTERN.finditer(source):
        if match.start() > cursor:
            pieces.append(("text", source[cursor : match.start()]))
        pieces.append(("earcon", match.group(1).strip().lower()))
        cursor = match.end()
    if cursor < len(source):
        pieces.append(("text", source[cursor:]))
    return pieces


def extract_stage_directions(text: str) -> list[tuple[str, int]]:
    """Return ``(kind, char_position)`` markers as they appear in
    ``text``. Position is the offset *into the original string* (not the
    cleaned one) so callers can choose to splice them in pre- or
    post-strip. Most callers should prefer
    :func:`split_text_with_stage_directions`.
    """
    source = str(text or "")
    return [
        (m.group(1).strip().lower(), m.start())
        for m in _STAGE_DIRECTION_PATTERN.finditer(source)
    ]


# Tokens that mark the start of a meta block but might not yet be complete in
# a streaming buffer. If we see any of these prefixes (or a partial form like
# ``[[de``) we have to hold the tail back until we have enough chars to decide.
_META_OPENERS = (
    "[[reaction:",
    "[[spoken]]",
    "[[/spoken]]",
    "[[detail]]",
    "[[/detail]]",
    "[[remember:",
    "[[laugh]]",
    "[[sigh]]",
    "[[gasp]]",
    "[[hum]]",
    "[[tsk]]",
    "[[chuckle]]",
    "[[soft_sigh]]",
    "[[sharp_gasp]]",
    "[[breath]]",
    "[[mm]]",
    "[[correct]]",
    "[[/correct]]",
    "[[overlay:",
    "[[outfit:",
    "[[motion:",
    "[[moment:",
    "[[diary:",
    "[[sleep:",
    "[[arc:",
    "[[gap:",
    "[[conflict:",
    "[[predict:",
    "[[prosody:",
    "[[goal:",
    "[[touch:",
    "[[activity:",
)


def _looks_like_partial_opener(suffix: str) -> bool:
    """Return True if ``suffix`` could still grow into a known meta opener.

    The streaming holdback uses this to decide which characters can be safely
    emitted *now* vs held until more deltas arrive. We're permissive on
    purpose: any string that is a prefix of any known opener forces a hold.
    """
    if not suffix:
        return False
    lowered = suffix.lower()
    # Single ``[`` or ``[[`` could be the start of any opener.
    if lowered in {"[", "[["}:
        return True
    if lowered.startswith("[") and not lowered.startswith("[["):
        candidate = lowered[1:].lstrip(" \t")
        name, colon, _body = candidate.partition(":")
        if colon:
            return name.rstrip(" \t") in _META_TAG_NAMES and "]" not in candidate
        return any(
            known.startswith(name) or name.rstrip(" \t") == known
            for known in _META_TAG_NAMES
        )
    for opener in _META_OPENERS:
        if opener.startswith(lowered):
            return True
    # ``[[reaction:foo`` (no closing yet) -- still ambiguous; hold.
    if lowered.startswith("[[reaction:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[remember:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[overlay:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[moment:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[diary:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[sleep:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[arc:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[gap:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[conflict:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[prosody:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[goal:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[touch:") and "]]" not in lowered:
        return True
    if lowered.startswith("[[activity:") and "]]" not in lowered:
        return True
    # Mid-tag like ``[[d`` / ``[[de`` / ``[[s`` etc.
    if lowered.startswith("[["):
        return True
    return False


def safe_visible_prefix(text: str) -> str:
    """Return the prefix of ``text`` that is safe to display *right now*.

    Used by the streaming UI/TTS pipeline. Any tail that could still grow
    into a meta tag is held back; once the next delta arrives the caller
    re-runs this on the new cumulative text. The full text after stream
    completion goes through :func:`strip_all_meta_tags` for final cleanup.

    Algorithm: strip every *complete* meta tag, then find the leftmost ``[``
    whose suffix could still grow into a known opener. Hold back from there.
    """
    if not text:
        return ""
    cleaned = strip_all_meta_tags(text, streaming=True)
    if not cleaned:
        return ""
    holdback_start = len(cleaned)
    for i, ch in enumerate(cleaned):
        if ch != "[":
            continue
        if _looks_like_partial_opener(cleaned[i:]):
            holdback_start = i
            break
    return cleaned[:holdback_start]
