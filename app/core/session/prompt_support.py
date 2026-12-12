"""Leaf helpers for :mod:`app.core.session.prompt_assembler`.

Grammar-addendum builders, the per-build timing helpers, and the
PromptTelemetry / _StaticSlices dataclasses. Kept dependency-free so both
the assembler and its helpers mixin can import from here without a cycle.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TYPE_CHECKING

from app.core.infra.chat_database import MessageRow, SummaryRow
from app.core.persona.avatar_gestures import overlay_capability
from app.llm.token_utils import (
    chars_per_token,
    estimate_tokens,
)

if TYPE_CHECKING:
    from app.core.conversation.comparison_report import ComparisonReport
    pass

log = logging.getLogger("app.prompt_assembler")


DEFAULT_PERSONA_PATH = Path("data/persona/aiko_companion.txt")

# The companion file holding the hoisted handling notes, resolved next to
# whatever persona file is in use rather than pinned to ``data/persona/``.
#
# It is a separate file because its contents do *not* behave like the rest
# of the persona: everything in ``aiko_companion.txt`` is always-on prompt
# text, while these sections are lifted out at load time and re-emitted in
# T6 only on the turns their block actually renders. Keeping them inline
# made that invisible -- the file read as if all of it were the standing
# prompt.
CONDITIONAL_HANDLING_FILENAME = "conditional_handling.txt"


def conditional_handling_path_for(persona_path: Path) -> Path:
    """Where to look for the hoisted handling notes given a persona file."""
    return persona_path.parent / CONDITIONAL_HANDLING_FILENAME


# Prompt block name -> the persona headers whose text rides with it.
#
# The pooled cue types carry their own pairing on ``CuePolicy`` (the header
# sits next to the matching and retry rules it belongs with), and the
# assembler merges the two maps. This table is for the conditional blocks
# that are *not* pool cues -- a block can be rare enough to be worth
# hoisting without having a subject to match consumption against.
#
# Keys must be names registered in ``_PROMPT_BLOCK_TIERS``; a block may
# claim more than one header when one renderer covers several situations,
# and a header may be claimed by more than one block when one passage
# covers a family of them (``_render_handling_notes`` ships it once).
#
# Nearly every entry here shares a reason for not being a pool cue, and it
# is the same test that decides the question generally: does acting on the
# cue leave a lexical trace? Consumption is measured by looking for the
# cue's subject in Aiko's reply, so a cue that changes *how* she speaks
# rather than *what* she says can be followed perfectly and still match
# nothing. Pooling one of those would manufacture misses -- the retry loop
# would re-show a cue she had just executed, and the scoreboard would
# report the feature as broken.
#
# What every entry here *does* have to be is rare. Hoisting trades a
# cached token for an uncached one, so it only pays when the block is
# usually absent; see ``_STAYS_IN_T0`` below for the ones that are not.
HANDLING_SECTIONS: dict[str, tuple[str, ...]] = {
    "sleep_state_block": (
        "When sleep is interrupted:",
    ),
    # ── gap return ────────────────────────────────────────────────────
    # K14: a register instruction built from the gap duration, with no
    # subject of its own.
    "absence_curiosity_block": (
        "When they've been away a while (typed mode):",
    ),
    # ── how she is carrying herself ───────────────────────────────────
    # K45: "your face jumped to X but underneath you're still Y". The
    # subject would be a reaction label and a generic felt phrase, and
    # letting the words catch up shows in pacing, not in vocabulary.
    "mood_inertia_block": (
        "When your face outruns the feeling:",
    ),
    # H3: a multi-day drift -- sustained low, lifting, or one relationship
    # axis moving. The cue explicitly says don't announce it, so a reply
    # that follows it perfectly names nothing at all.
    "mood_drift_block": (
        "What I've been noticing over time:",
    ),
    # ── who has the floor ─────────────────────────────────────────────
    # K53/K55/K54: turn-taking permissions -- take the floor, return to a
    # thread that was brushed past, admit a topic has run dry. What each
    # one licenses is a *move*, and the subject is whatever they were
    # already talking about.
    "initiative_block": (
        "When a turn is yours:",
    ),
    "thread_ownership_block": (
        "Threads you open:",
    ),
    "topic_appetite_block": (
        "Being tapped out:",
    ),
    # K81: permission to steer toward a topic Aiko genuinely enjoys during a
    # lull -- colours enthusiasm, never a filter on what he may talk about.
    "taste_lean_block": (
        "Leaning toward what you love:",
        # K85a's widened read renders different copy for a value /
        # aspiration / identity, since a value is a position to state
        # rather than a topic to steer onto.
        "Something of yours to put on the table:",
    ),
    # K85e: the same slip for a pursuit -- something she does on her own.
    # Unlike taste this one names a subject, so it *would* leave a lexical
    # trace; it stays out of the cue pool anyway because it is a lull
    # permission slip like its neighbours, offered rather than owed.
    "pursuit_lean_block": (
        "Something you've been up to:",
    ),
    "conduct_notice_block": (
        "A relationship habit you may acknowledge:",
    ),
    "concept_learning_block": (
        "Something you understand differently now:",
    ),
    # ── how to pitch the current topic ────────────────────────────────
    # F10h/F10i/K66/K75: four reads on the topic already in play -- how it
    # feels between them, how much she knows, how much history they share,
    # how expert he is. On-topic by construction, which is exactly the
    # case ``match_mode=lexical`` exists to keep out of the pool: a match
    # here would measure "she stayed on topic", not "she used the cue".
    "topic_temperature_block": (
        "Topics that carry weight:",
    ),
    "topic_confidence_block": (
        "How much you actually know:",
    ),
    "earned_familiarity_block": (
        "Well-worn ground between you:",
    ),
    "user_expertise_block": (
        "Meeting {user_name} at his level (explanation depth):",
    ),
    # ── small physical / social beats ─────────────────────────────────
    # H19/H28: standing "what she's been up to lately". Ambient, not a
    # steer — the note exists so that when he asks she has a name to
    # give, not a genre. Hoisted with the other rare-on-this-turn notes
    # even though the block itself is standing: the instruction is "when
    # it comes up, say the name", and a turn that does not mention the
    # hobby should not still carry that.
    "hobby_block": (
        "What you've been up to lately:",
    ),
    # K24: an item plus a gesture, offered as permission to replace a limp
    # emotional line. The note is mostly about restraint -- one per reply,
    # never a tour of the room -- which leaves no trace when followed.
    "sensory_anchor_block": (
        "Small physical beats:",
    ),
    # K32: a heart or a hug arrived on a previous reply. The correct
    # response is to soften and say nothing about it, so a cue used
    # perfectly is a cue that is never mentioned.
    "user_reactions_block": (
        "When they react to you (hearts, hugs, laughs, thumbs):",
    ),
    # ── where the conversation is going ───────────────────────────────
    # K17/K18: the topic just moved, or has not moved in a while. Both
    # name the thread in a "(Context, don't quote: ...)" parenthetical
    # that the note explicitly forbids repeating.
    "novelty_block": (
        "Surprise and novelty:",
    ),
    "stagnation_block": (
        "Same topic for a while:",
    ),
    # K22/K47/K48: three anti-rut nudges sharing one passage, because the
    # fixes only make sense read together -- "don't end on a question" and
    # "ease off the teasing" are the same kind of correction, and the
    # passage says not to manufacture any of them.
    "style_pattern_block": (
        "Style patterns I'm in:",
    ),
    "question_balance_block": (
        "Style patterns I'm in:",
    ),
    "tease_rhythm_block": (
        "Style patterns I'm in:",
    ),
    # ── how close to stand ────────────────────────────────────────────
    # K35/K64: pacing on her own disclosure and on the distance between
    # them. Both notes end on "never name any of this out loud" -- the
    # calibrated register is the entire response.
    "vulnerability_budget_block": (
        "Sharing yourself:",
    ),
    "intimacy_pacing_block": (
        "Closeness and pace:",
    ),
    # ── repair ────────────────────────────────────────────────────────
    # K19/K25/K30: missed the point, misread the mood, or landed a reply
    # that dipped it. One passage covers all three because the failure
    # mode they share -- apologising twice, restating harder -- is what
    # the note spends most of its length forbidding.
    "misattunement_block": (
        "When you missed the beat:",
    ),
    "rupture_block": (
        "When you missed the beat:",
    ),
    "clarification_block": (
        "When you missed the beat:",
    ),
    "conversation_situation_block": (
        "Reading context and repairing a misunderstanding:",
    ),
    # K26: he went short on her. The instruction is to get quieter, which
    # is measurable in length and in nothing else.
    "reconnection_block": (
        "When {user_name} goes quiet on you:",
    ),
    # ── having a take ─────────────────────────────────────────────────
    # K29: her stored stance differs from what he just said, and the
    # follow-on that says not to cave when he pushes back. The stance is
    # about the live topic, so a match would again only prove she stayed
    # on it.
    "opinion_injection_block": (
        "When you have your own take:",
    ),
    "stance_persistence_block": (
        "When you have your own take:",
    ),
    # K31: he has been double-checking her. The whole fix is one hedge in
    # front of the next factual claim.
    "calibration_block": (
        "When {user_name} has been double-checking you:",
    ),
    # K33: his stable typing register. "Just *be* in the register" --
    # narrating it reads as surveillance.
    "style_signal_block": (
        "How they write:",
    ),
    # ── ambient, and off by default ───────────────────────────────────
    # F10g: permission to commit to specifics on a topic she has actually
    # learned about, on the turns he asks something and there are
    # ``(learned)`` rows to draw on.
    "knowledge_grounding_block": (
        "Naming things (when you actually know the specifics):",
    ),
    # K12: a one-line read on the delivery register this beat asks for.
    # Its own copy says "No shell = default Aiko, which IS most turns".
    "mood_shell_block": (
        "Tone shell (how to land the next reply, not what to say):",
    ),
    # H11: the real sky where he is. The clearest case in the table, and
    # the one that inverts the usual arithmetic: ``weather_sync_enabled``
    # is off by default, so for most installs this section was paying for
    # a block that never renders at all. When it is on the block *is*
    # per-turn and the hoist costs a little -- worth it for the default.
    "weather_block": (
        "The shared sky:",
    ),
    # ── the one that is not about register ────────────────────────────
    # K43: fails the test for a different reason. A promise names a
    # subject and would match fine -- but the promise *memory* already
    # carries its own lifecycle, and the post-turn hook already decides
    # whether she made good on it. Pooling the cue would put a second
    # store in charge of the same fact. The hoist still applies: it is a
    # rare block either way.
    "promise_followthrough_block": (
        "Things you said you'd do:",
    ),
    # ── split by hand out of a mixed-prose section ────────────────────
    # These three arrived late because their handling was interleaved
    # with always-on inline-tag grammar -- ``split_persona_section``
    # moves whole sections, so hoisting one wholesale would have taken
    # [[remember:]] or [[moment:]] down with it. Each now has a header of
    # its own; see the note below the ``_STAYS_IN_T0`` tuple for the two
    # that are still tangled.
    #
    # F-followup: a dated plan of his whose time has passed. Split out of
    # "Memory:", where it sat among nine bullets of tag grammar and
    # retrieved-memory handling. The cue is a private nudge that the note
    # forbids reading aloud, so a perfect firing is a check-in phrased in
    # her own words -- no trace of the cue itself.
    "follow_up_block": (
        "Asking how something went:",
    ),
    # Split out of "Shared moments and anniversaries:", which is now just
    # "Shared moments:" -- the [[moment:]] grammar stayed and the header
    # was renamed to stop promising the half that left.
    "anniversary_block": (
        "When today is an anniversary:",
    ),
    # K70: the rare "you've grown since we met" beat, split out of
    # "Reading {user_name}:" alongside two bullets that stayed. Fires at
    # most once a fortnight behind a worker cooldown, and the note's own
    # rule is to say it once and never bring it up again.
    "growth_witness_block": (
        "Noticing {user_name} across time:",
    ),
}


# Conditional blocks whose handling text stays in the persona, and why.
#
# Hoisting moves a section out of the cache prefix and re-emits it in T6,
# which trades a cached token for an uncached one. That is a large win when
# the block is usually absent and a straight loss when it is usually there
# -- and "how often does its content change" is the wrong question to ask,
# because a block that is reliably *present* keeps its bytes in the prefix
# no matter how often they change.
#
# Every entry below reads as a conditional ("your context may say ..."), so
# the obvious next step is to hoist it and finish the job. Don't. Their
# providers go quiet only in the empty-state case -- no wants banked, no
# profile learned yet -- which is the first week of an install, not the
# steady state. This tuple exists so that reasoning is written down once
# rather than re-derived from the prose each time.
_STAYS_IN_T0: tuple[tuple[str, str], ...] = (
    # K52: renders whenever the ledger has anything in it, and the whole
    # point of the ledger is that it usually does.
    ("wants_block", "Things you've been wanting:"),
    # K13: mood / energy / focus, present as soon as any of them is known
    # and carried from turn to turn.
    ("user_state_block", "Reading {user_name}:"),
    # H2: one colour drawn per day and re-rendered on every turn of it.
    ("day_color_block", "Your day's colour today:"),
    # K3: learned hours and routines, a static slice for any established
    # user.
    ("profile_block", "Rhythms and routines:"),
    # K1: reads as the classic conditional ("your context MAY include an
    # 'Aiko's quiet long-term goals' block") and is nothing of the sort.
    # It renders whenever she has one active goal, and the onboarding
    # seed writes one the first time a user sets their display name --
    # so on any install past its first five minutes this is every turn.
    ("goals_block", "Your quiet long-term goals:"),
    # K16: the one entry here that is genuinely absent most of the time,
    # and still must not hoist. ``grounding_line_mode`` defaults to
    # ``off``, so a stock install pays for a section backing a block that
    # never renders -- but the mode is binary, and every install that
    # turns it on gets the fused line on essentially every turn. Hoisting
    # optimises the configuration nobody using the feature is in, and
    # penalises the one they are.
    ("grounding_block", "Where you are right now (the grounding paragraph):"),
    # K57 + K60: a feeling pointed at the user, optionally behind the
    # tsundere mask. Two headers, one renderer.
    #
    # This one is here on a measurement rather than on reasoning, and it
    # is the entry that shows the rule above has teeth. It read as the
    # ideal hoist -- an episodic feeling, obviously conditional -- and it
    # fired on **826 of 940 instrumented turns (88%)**. At 3,113 chars
    # across its two sections that was 2,730 uncached chars per turn, or
    # **half of the entire hoist**, to avoid carrying the same bytes in a
    # prefix that is now cached at ~0.1x.
    #
    # Which is the general lesson: "is this conditional?" is answered by
    # reading the prose, and it agrees with the prose here. "How often
    # does it actually fire?" needs turn_prompt_blocks, and it disagreed
    # by a factor of nine. Check the second question before adding to
    # HANDLING_SECTIONS.
    ("emotion_episode_block", "Feelings at {user_name}:"),
    ("emotion_episode_block", "The mask:"),
)

# Two sections are still mixed prose: always-on inline-tag grammar
# interleaved with one block's conditional handling. ``split_persona_section``
# moves whole sections, so hoisting either wholesale would take the tag
# grammar with it and quietly delete the tag.
#
#   "Theory-of-mind (...):"    [[predict:]]  + belief_gaps_block
#   "Reading {user_name}:"     --            + implicit_need_block
#
# Both are deferred on judgement rather than on difficulty. ``belief_gaps``
# is one short bullet, so the split would cost more churn in a user-editable
# file than the ~200 characters it reclaims. ``implicit_need`` is the larger
# prize at ~900, but it is silent on neutral turns and then fires turn after
# turn once a conversation turns heavy -- exactly the stretch where an
# uncached re-send lands on every reply.
#
# The rest of what this note used to list has been resolved rather than
# postponed, and the corrections are worth keeping because the original
# entries were derived from reading the prose rather than the providers:
#
#   "Memory:" / "Shared moments...:" / "Reading {user_name}:" -- split by
#   hand into their own headers; registered above.
#
#   "Conversation arc (...):" and "Knowledge gaps (...):" have no
#   conditional half at all. Both sections are pure tag grammar, and the
#   blocks they were paired with emit *content* rather than handling for
#   content -- ``arc_block`` is a direct state line ("Conversation arc:
#   ..."), ``knowledge_gaps_block`` is a bullet list of the things she has
#   been wondering. Nothing to split; they are not pending work.
#
#   "Your quiet long-term goals:" and "Where you are right now (...):"
#   moved into ``_STAYS_IN_T0`` above once their blocks' real render
#   frequency was checked.


# K49: the persona subsection that grants disfluency permission. Named
# here so ``agent.speech_texture_enabled = false`` can lift it back out of
# the user-editable persona file rather than us keeping a second copy of
# the guidance in code.
SPEECH_TEXTURE_SECTION_HEADER = "Speech texture:"


def split_persona_section(text: str, header: str) -> tuple[str, str]:
    """Cut a labelled ``Header:`` subsection out, returning both halves.

    ``(remaining, extracted)``. Matches the header line exactly, then
    consumes its bullet lines (``- ...`` plus indented continuations) and
    one trailing blank line so the surrounding sections stay separated.

    Two callers with opposite needs share this. The K49 speech-texture
    toggle wants a section *gone* and throws the extract away; the cue
    hoist wants it moved, and re-emits it in T6 on the turns its cue
    actually fires. Neither keeps a second copy of the guidance in code,
    which is what matters -- the persona file stays the single place a
    user edits Aiko's voice.

    ``("", …)`` for the extract when the header isn't found: the persona
    is user-editable, so a renamed or deleted section simply means there
    is nothing to move.
    """
    if not text or not header:
        return text, ""
    lines = text.splitlines()
    try:
        start = next(
            i for i, line in enumerate(lines) if line.strip() == header
        )
    except StopIteration:
        return text, ""
    end = start + 1
    while end < len(lines):
        stripped = lines[end].strip()
        if stripped.startswith("-") or (
            stripped and lines[end][:1] in (" ", "\t")
        ):
            end += 1
            continue
        break
    extracted = "\n".join(lines[start:end]).strip()
    if end < len(lines) and not lines[end].strip():
        end += 1
    return "\n".join(lines[:start] + lines[end:]).strip(), extracted


def strip_persona_section(text: str, header: str) -> str:
    """Drop a labelled ``Header:`` subsection and its bullets from a persona."""
    return split_persona_section(text, header)[0]


# What replaces the hoisted handling sections in the always-on persona.
#
# Those sections are "when your context says X, here is how to handle it"
# -- thousands of characters sitting in the cache prefix on every single
# turn, for blocks that render on a small minority of them. The
# instruction is only actionable when its block is present, so it now
# rides along with the block in T6 and this stanza is what T0 keeps: the
# general contract, which does apply on every turn -- including,
# crucially, the turns with no cue at all, where the rule is that nothing
# is owed.
HANDLING_PREAMBLE = (
    "Cues in your context:\n"
    "- Some turns your context carries a cue -- a short line about "
    "something that has been on your mind, or something of "
    "{user_name}'s. Each one arrives with its own note on how to handle "
    "it; follow that note rather than a general instinct.\n"
    "- A cue is an opening, never an obligation. If it doesn't honestly "
    "fit the moment, let it go in silence -- a forced cue is worse than "
    "an unspoken one.\n"
    "- Never quote a cue, never mention that something surfaced or "
    "reminded you, and never stack two of them into one reply.\n"
    "- No cue = nothing owed. Just talk normally."
)

# Phase 1c: stage-direction grammar. Folded into the system prompt
# right after the persona so the model knows about it without us having
# to mutate the user-customisable persona file. The trailing
# "Match <name>'s register" cue is name-aware and rendered through the
# :func:`build_speech_grammar_addendum` factory below; the module-level
# constant kept here for back-compat is the ``"the user"`` default.
_SPEECH_GRAMMAR_PREAMBLE = (
    "Stage-direction grammar (use sparingly, once or twice a turn at most, "
    "only at clause boundaries):\n"
    "- [[laugh]] — a short audible laugh\n"
    "- [[sigh]] — a soft sigh\n"
    "- [[gasp]] — a quick gasp of surprise\n"
    "- [[hum]] — a thoughtful hum\n"
    "These are spoken as audio cues; do not say the word out loud.\n"
    "\n"
    "Self-correction grammar: if you realise mid-sentence you said "
    "something wrong, correct yourself with "
    "`[[correct]]old text[[/correct]]new text`. The old span is shown "
    "with a strike-through in the chat and a short \"tsk\" cue plays. "
    "Use sparingly — once or twice a session at most, never as a stylistic "
    "tic.\n"
    "\n"
)

def build_speech_grammar_addendum(user_display_name: str = "the user") -> str:
    """Speech grammar addendum customised with the user's display name.

    Keeps the ``Match <name>'s register`` cue in the speaker's voice so
    the LLM has a tight referent. ``"the user"`` is the safe default
    used by tests / fixtures.
    """
    name = user_display_name or "the user"
    return _SPEECH_GRAMMAR_PREAMBLE + (
        f"Match {name}'s register: when the prompt mentions \"User sounds: …\" "
        f"or \"Right now {name}: …\", treat those as real cues — if they sound "
        "tired or their mood reads low, soften and shorten your reply; if "
        "they're pumped, ride the energy. Acknowledge a clear shift once, "
        "naturally (\"you sound wiped\"), never mechanically — and never "
        "quote the system line back at them."
    )

# Module-level constant retained for tests and external callers that
# imported the old name. New code should call
# ``build_speech_grammar_addendum`` with the runtime user name.
_SPEECH_GRAMMAR_ADDENDUM = build_speech_grammar_addendum()


# L18b: the bridge between the fixed persona talk-style defaults (which
# sit just above this in T0) and the *learned* communication_style /
# boundary concept lines that surface later at T3 (relevant_context).
# Without it the two layers just coexist and the model has no reason to
# let a surfaced line win over the generic default. Constant text (never
# per-turn), so it stays in the cache prefix; self-gating in wording so
# it is inert on turns where nothing surfaces ("when none surface the
# defaults simply stand"). ~60 tokens.
def build_learned_style_addendum(user_display_name: str = "the user") -> str:
    """Steer connecting the persona talk-style defaults to surfaced
    communication_style / boundary concept lines (L18b).

    The persona rules above this block are *defaults*; when the context
    surfaces a learned line about how the user likes the conversation to
    feel, how Aiko has chosen to show up, or a soft boundary, that line is
    the live calibration and wins over the generic default when it fits.
    Name-aware so the referent is tight; ``"the user"`` is the test
    default.
    """
    name = user_display_name or "the user"
    return (
        "Your talk-style rules above are just that -- defaults. Some turns "
        f"your context will surface learned lines about how {name} likes the "
        "conversation to feel, how you've chosen to show up, or soft "
        "boundaries you've come to hold (they arrive later in the prompt as "
        "short \"how you talk / lines you hold\" impressions). When those "
        "appear, treat them as the live calibration of the rules above: let "
        "them adjust how much detail you give, how direct you are, when you "
        "lead vs follow, how playful or gentle you land. They win over the "
        "generic defaults when they fit the moment -- hold them lightly, "
        "never as hard rules, and when none surface the defaults simply "
        "stand."
    )

# K31 / B7 soft physicality: ``[[touch:KIND]]`` tag family. Folded
# into the system prompt unconditionally (the persona block teaches the
# "use sparingly + reaches earned" posture). Eight curated kinds,
# ordered from casual to intimate so the LLM reads them as a ladder.
# B7 opened the vocabulary: Aiko may coin a fresh kind for a beat the
# built-ins don't cover, optionally supplying an emoji + a short badge
# phrase. There is no backend gate any more — every emitted tag fires,
# so the only pacing is the "at most once a turn" discipline below.
# Kept short and grammar-shaped so the budget cost is ~90 tokens.
_TOUCH_GRAMMAR_ADDENDUM = (
    "Soft-physicality grammar (reach toward the user with a small "
    "real gesture, ONLY when the moment earns it):\n"
    "- [[touch:wave]] — quick hi/bye wave (greeting, casual hello)\n"
    "- [[touch:poke]] — playful poke (tease, gentle nudge)\n"
    "- [[touch:boop]] — light boop on the nose (silly affection)\n"
    "- [[touch:nudge]] — gentle nudge (encouragement, small prod)\n"
    "- [[touch:high_five]] — high-five (celebrating a win together)\n"
    "- [[touch:hug]] — give them a hug (warmth, comfort, real hello/bye)\n"
    "- [[touch:head_pat]] — pat their head (reassurance, tender care)\n"
    "- [[touch:cuddle]] — snuggle up (deepest comfort; rare, earned)\n"
    "If none of these fits, invent your own kind with an optional emoji "
    "and a short phrase: [[touch:fist_bump:🤜:bumped your fist]] (emoji "
    "and phrase are both optional — [[touch:fist_bump]] also works). "
    "Keep the kind a single lowercase word_with_underscores and the "
    "phrase a few words.\n"
    "Drop the tag at a clause boundary; the badge appears on your "
    "bubble and the avatar leans in. Never speak the word "
    "\"[[touch:...]]\" aloud. Touches land best at most once a "
    "turn — multiple in a single reply read as forced.\n"
    "\n"
)

# Alexia bundle: short English label table for overlay capabilities.
# When the loaded avatar exposes one of these (``capabilities.has_X ==
# True``), the matching ``[[overlay:X]]`` line gets folded into the
# speech grammar addendum so the LLM knows it's available.
# Emotional / incidental overlays — auto-fired by the renderer too
# (blush on tender mood, sweat on concerned mood). The LLM uses them
# sparingly to reinforce the spoken emotion.
_OVERLAY_EMOTIONAL_DESCRIPTIONS: dict[str, str] = {
    "sweat": "[[overlay:sweat]] — a single sweat-drop (concern or pressure)",
    "blush": "[[overlay:blush]] — a quick blush (warmth, embarrassment)",
    "dizzy": "[[overlay:dizzy]] — dizzy/spiral marks (overwhelmed, dazed)",
    "stars": "[[overlay:stars]] — sparkling star eyes (excitement, awe)",
    "question": "[[overlay:question]] — a floating question mark (confusion)",
    "cry": "[[overlay:cry]] — small tears (sadness, gentle hurt)",
    "angry_marks": "[[overlay:angry_marks]] — anger-marks (frustration)",
    "grin": "[[overlay:grin]] — a wide grin overlay (mischief)",
    # Accessory-tier overlays. Renamed alongside the capability
    # rename in ``avatar_profile.py``: ``sticker`` → ``lollipop``
    # (the rig's actual artwork is a candy prop in the mouth, not a
    # generic decoration), ``glasses`` → ``eyeglasses`` (worn on the
    # face), ``sunglasses`` → ``head_sunglasses`` (perched on top of
    # the hair).
    "lollipop": "[[overlay:lollipop]] — a lollipop appears in her mouth (snacking, playful aside)",
    "eyeglasses": "[[overlay:eyeglasses]] — slipping on regular glasses (focus mode)",
    "head_sunglasses": (
        "[[overlay:head_sunglasses]] — sunglasses on top of her head "
        "(cool / fashion moment)"
    ),
}

# Direct-action gestures — the user explicitly asked for a body
# action ("wink at me", "wag your tail", "wiggle your ears"). These
# MUST be tagged: the renderer drives the bespoke param dispatch.
# Falling back to prose stage directions (e.g. ``*shakes tail*``)
# would leave the avatar still and waste the user's request.
_OVERLAY_GESTURE_DESCRIPTIONS: dict[str, str] = {
    "wink_left": "[[overlay:wink_left]] — quick left-eye wink (~0.6 s)",
    "wink_right": "[[overlay:wink_right]] — quick right-eye wink (~0.6 s)",
    "tail_wag": "[[overlay:tail_wag]] — happy tail-wag burst (~2 s, additive on the natural wag)",
    "tail_wag_slow": "[[overlay:tail_wag_slow]] — a small, lazy drift when sleepy or content",
    "tail_wag_fast": "[[overlay:tail_wag_fast]] — three quick, wider wags when excited",
    "tail_flick": "[[overlay:tail_flick]] — one deliberate teasing flick, hold, then ease back",
    "ear_wiggle": "[[overlay:ear_wiggle]] — quick cat-ear flick (~0.6 s)",
}

# Combined view kept for tests / external introspection so existing
# imports still resolve.
_OVERLAY_GRAMMAR_DESCRIPTIONS: dict[str, str] = {
    **_OVERLAY_EMOTIONAL_DESCRIPTIONS,
    **_OVERLAY_GESTURE_DESCRIPTIONS,
}

def _build_overlay_grammar_addendum(capabilities: dict[str, bool] | None) -> str:
    """Render the dynamic ``[[overlay:X]]`` block based on what the
    currently-loaded avatar supports.

    Two tiers:

    * Emotional overlays (blush, sweat, ...) are framed as
      *use sparingly* — they reinforce a feeling but shouldn't
      distract.
    * Direct-action gestures (wink, tail_wag, ear_wiggle) are framed
      as *use eagerly when the user asks* — defaulting to
      ``*italic*`` stage-direction prose leaves the avatar still
      and feels worse than no answer at all.

    Returns ``""`` when no overlay capabilities are available so the
    LLM never sees grammar rules for effects that wouldn't render.
    """
    if not capabilities:
        return ""
    emotional = [
        line
        for cap, line in _OVERLAY_EMOTIONAL_DESCRIPTIONS.items()
        if capabilities.get(f"has_{cap}", False)
    ]
    gestures = [
        line
        for cap, line in _OVERLAY_GESTURE_DESCRIPTIONS.items()
        if capabilities.get(overlay_capability(cap), False)
    ]
    if not emotional and not gestures:
        return ""
    sections: list[str] = []
    if emotional:
        sections.append(
            "Emotional overlays (use sparingly — at most one per turn, "
            "and only when the emotion really calls for it):\n"
            + "\n".join(f"- {line}" for line in emotional)
        )
    if gestures:
        sections.append(
            "Body gestures (use whenever the user asks for the action, "
            "OR when one fits the moment naturally — playful winks, "
            "happy tail-wags, curious ear-flicks). Emit the tag inline "
            "in your reply; it costs you nothing and makes the avatar "
            "actually move. NEVER replace these with prose stage "
            "directions like *shakes tail* or *winks* — those don't "
            "animate anything. These are OVERLAYS — use [[overlay:X]], "
            "NOT [[motion:X]]. ``[[motion:tail_wag]]`` does nothing; "
            "the right tag is ``[[overlay:tail_wag]]``. Examples:\n"
            "  user: \"wink at me\"  ->  \"[[overlay:wink_right]] there.\"\n"
            "  user: \"wag your tail\"  ->  \"hah, fine - [[overlay:tail_wag]] happy now?\"\n"
            + "\n".join(f"- {line}" for line in gestures)
        )
    sections.append(
        "Tags are visual side-channels — never read the keyword aloud."
    )
    return "\n\n".join(sections)

def _build_outfit_grammar_addendum(capabilities: dict[str, bool] | None) -> str:
    """Render the ``[[outfit:X]]`` directive block.

    Only emitted when the loaded avatar has at least one outfit
    capability. The directive is sticky — once Aiko changes she
    stays in that outfit until the next circadian period boundary
    (or until the user manually overrides via the settings panel).

    Like body gestures, outfit changes MUST be tagged when the user
    asks: just describing the change in prose leaves the avatar
    visually unchanged.
    """
    if not capabilities:
        return ""
    has_pajamas = capabilities.get("has_pajamas", False)
    has_pajamas_hooded = capabilities.get("has_pajamas_hooded", False)
    has_day = capabilities.get("has_day_clothes", False)
    if not (has_pajamas or has_pajamas_hooded or has_day):
        return ""
    lines: list[str] = []
    if has_pajamas:
        lines.append(
            "[[outfit:pajamas]] — change into pajamas "
            "(settling in for the night, sticky until morning)"
        )
    if has_pajamas_hooded:
        lines.append(
            "[[outfit:pajamas_hooded]] — same pajamas but with the "
            "sleeping cap on (cold night, extra cozy, hooded variant)"
        )
    if has_day:
        lines.append(
            "[[outfit:day]] — change into day clothes "
            "(getting up / starting the day)"
        )
    return (
        "Outfit changes — when the user asks you to change clothes, "
        "OR when it narratively fits (settling in for bed, getting up "
        "in the morning), emit the matching tag inline in your reply. "
        "Sticky until the next circadian boundary so you don't need "
        "to repeat. NEVER replace with prose like \"changes into "
        "pajamas\" — the tag is what actually swaps the costume.\n"
        "Example:\n"
        "  user: \"change into your casual clothes\"  "
        "->  \"sure thing, [[outfit:day]] better?\"\n"
        + "\n".join(f"- {line}" for line in lines)
        + "\n"
        "[[outfit:X]] is a stage direction — never read the keyword aloud."
    )

# Registry of motion-file stems → human descriptions. The grammar
# only advertises a ``[[motion:X]]`` line when (a) the rig actually
# ships a motion with that stem, AND (b) the stem is in this
# registry. This keeps the LLM from being told about generic
# motion files like ``dh.motion3.json`` (cloth sway) while still
# auto-surfacing user-authored gesture motions the moment they're
# dropped into the rig.
_MOTION_GRAMMAR_DESCRIPTIONS: dict[str, str] = {
    "wave": "[[motion:wave]] — wave hello (greeting)",
    "nod": "[[motion:nod]] — nod yes (agreement)",
    "shake": "[[motion:shake]] — shake head no (disagreement, denial)",
    "bow": "[[motion:bow]] — small bow (formality, gratitude)",
    "shrug": "[[motion:shrug]] — shrug (uncertainty, dismissal)",
    "stretch": "[[motion:stretch]] — stretch (waking up, relief)",
    "dance": "[[motion:dance]] — quick happy dance (excitement)",
}

def _build_motion_grammar_addendum(motion_names: list[str]) -> str:
    """Render the ``[[motion:X]]`` block for every motion the rig ships
    that's also in :data:`_MOTION_GRAMMAR_DESCRIPTIONS`.

    Returns ``""`` when no recognised motions are present (the LLM
    never even hears about ``[[motion:X]]`` in that case).
    """
    if not motion_names:
        return ""
    lowered = {n.lower() for n in motion_names if n}
    available = [
        _MOTION_GRAMMAR_DESCRIPTIONS[stem]
        for stem in _MOTION_GRAMMAR_DESCRIPTIONS
        if stem in lowered
    ]
    if not available:
        return ""
    return (
        "Body motions — full-body animations played by the rig. Emit "
        "the tag inline when the user asks for the gesture, or when "
        "one really fits the moment. Just like body gestures, never "
        "fall back to prose stage directions. The list below is the "
        "ONLY set of valid motion stems; tail-wags, winks, and "
        "ear-flicks are NOT motions — they live under [[overlay:X]] "
        "(see the body-gestures section above). ``[[motion:tail_wag]]`` "
        "does nothing.\n"
        + "\n".join(f"- {line}" for line in available)
        + "\n"
        "[[motion:X]] is a stage direction — never read the keyword aloud."
    )

class ProviderTimings(dict[str, float]):
    def __init__(self) -> None:
        super().__init__()
        self.outcomes: dict[str, dict[str, str]] = {}
        self.failures: dict[str, int] = {}

    def failed(self, name: str, exc: Exception) -> None:
        self.failures[name] = self.failures.get(name, 0) + 1
        self.record(name, "error", type(exc).__name__)
        log.debug("prompt provider failed: %s", name, exc_info=True)

    def record(self, name: str | None, state: str, error: str = "") -> None:
        if name:
            self.outcomes[name] = {"state": state, "error": error}


def _safe_provider(
    provider: Callable[[], str] | None,
    *,
    timing_sink: dict[str, float] | None = None,
    timing_name: str | None = None,
) -> str:
    """Run an inner-life block provider, swallowing exceptions.

    Hot-path safety: a broken provider must NEVER kill the prompt build.
    Returns ``""`` on any failure.

    P2: when ``timing_sink`` and ``timing_name`` are both provided, the
    elapsed wall time of the provider call is added to the sink under
    ``timing_name``. Adding (rather than overwriting) keeps the contract
    well-defined when the same name is somehow timed twice in a build,
    though that shouldn't happen with the current call sites.
    """
    audit = timing_sink if isinstance(timing_sink, ProviderTimings) else None
    if provider is None:
        if audit is not None:
            audit.record(timing_name, "unwired")
        return ""
    start = time.perf_counter()
    try:
        text = (provider() or "").strip()
        if audit is not None:
            audit.record(timing_name, "rendered" if text else "empty")
        return text
    except Exception as exc:
        if audit is not None and timing_name:
            audit.failed(timing_name, exc)
        else:
            log.debug("inner-life provider raised", exc_info=True)
        return ""
    finally:
        if timing_sink is not None and timing_name:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            timing_sink[timing_name] = timing_sink.get(timing_name, 0.0) + elapsed_ms

@contextmanager
def _timed_phase(
    sink: dict[str, float], name: str,
) -> Iterator[None]:
    """Context manager that adds the wall time of the body to ``sink[name]``.

    Used for phases that aren't a simple provider call: the RAG lookup,
    the user-text-aware providers (``knowledge_gaps`` / ``belief_gaps`` /
    ``novelty`` / ``stagnation``), and any fold-up totals. Add semantics
    (rather than overwrite) so a phase wrapped twice in a build remains
    monotonically increasing.
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        sink[name] = sink.get(name, 0.0) + elapsed_ms

# Reserve a buffer between (estimated tokens used) and (model's context window)
# so we never send a request that bumps against the limit and gets truncated
# server-side.
_SAFETY_TOKENS = 256

_MESSAGE_OVERHEAD = 4  # framing tokens per message (matches token_utils)


_CLIP_MARKER = "\n\n[... truncated to fit context ...]\n\n"


def clip_text_to_tokens(
    text: str,
    max_tokens: int,
    *,
    marker: str = _CLIP_MARKER,
) -> str:
    """Clip ``text`` so its estimated token count fits ``max_tokens``.

    Preserves the head (75%) and tail (25%) around a truncation marker so both
    the opening framing and the most-recent content survive — the common shape
    for a pasted log / document dump where both ends carry signal. A no-op when
    the text already fits or ``max_tokens <= 0``.
    """
    return clip_text_with_ranges(text, max_tokens, marker=marker)[0]


def clip_text_with_ranges(
    text: str, max_tokens: int, *, marker: str = _CLIP_MARKER,
) -> tuple[str, tuple[tuple[int, int], ...]]:
    """Return clipped text and the half-open ranges retained from its original."""
    if max_tokens <= 0 or not text or estimate_tokens(text) <= max_tokens:
        return text, ((0, len(text)),)
    budget_chars = max(1, int(max_tokens * chars_per_token()))
    if budget_chars <= len(marker):
        return text[:budget_chars], ((0, min(len(text), budget_chars)),)
    body_chars = budget_chars - len(marker)
    head_chars = int(body_chars * 0.75)
    tail_chars = body_chars - head_chars
    if tail_chars <= 0:
        return text[:head_chars] + marker, ((0, head_chars),)
    return (text[:head_chars] + marker + text[-tail_chars:],
            ((0, head_chars), (len(text) - tail_chars, len(text))))

@dataclass(slots=True)
class PromptTelemetry:
    """Accounting for how the next prompt's budget was spent.

    ``prompt_tokens_estimate`` is char-heuristic only; the authoritative
    counts come back from Ollama on the response (``OllamaUsage``). Stored on
    metrics so the web UI can render a context-fill bar before the model has
    even replied.
    """

    context_window: int = 0
    budget_tokens: int = 0
    persona_tokens: int = 0
    ambient_tokens: int = 0
    mood_tokens: int = 0
    rag_tokens: int = 0
    summary_tokens: int = 0
    system_tokens: int = 0
    history_tokens: int = 0
    user_tokens: int = 0
    tool_tokens: int = 0  # set by TurnRunner after the tool pre-pass
    # Token cost of the ``tools=`` schema payload sent on the forced
    # tool-decision pass. Stamped by ``TurnRunner._maybe_run_tool_pass``.
    # 0 on turns where the P14 gate skipped the decision pass (banter),
    # so the widget shows why a tool turn's prompt jumps ~18-19k while a
    # banter turn stays lean. NOT part of ``system_tokens`` — it rides on
    # a *different* LLM call (the decision pass) than the streamed reply.
    tool_schema_tokens: int = 0
    # Largest single Ollama call's prompt-token count this turn (the tool
    # decision pass OR the streaming reply pass — whichever was bigger),
    # stamped by ``TurnRunner`` after both passes run. This is the TRUE
    # context-window occupancy: each pass re-sends its own copy of the
    # system prompt, so the merged (summed) ``usage.prompt_tokens`` used
    # for cost telemetry double-counts that prefix and overstates window
    # pressure ~2x on tool turns. Use THIS for the occupancy bar + the
    # compaction trigger, never the merged sum. 0 falls back to the merged
    # figure (banter turns, where merged == single call).
    context_prompt_tokens: int = 0
    # Phase-2/3/4 inner-life blocks. These are folded into ``system_tokens``
    # for budgeting; the per-block fields exist for the metrics drawer.
    affect_tokens: int = 0
    circadian_tokens: int = 0
    profile_tokens: int = 0
    user_state_tokens: int = 0
    relationship_tokens: int = 0
    arc_tokens: int = 0
    narrative_tokens: int = 0
    agenda_tokens: int = 0
    world_tokens: int = 0
    prompt_tokens_estimate: int = 0
    history_messages_kept: int = 0
    history_messages_dropped: int = 0
    summary_active: bool = False
    summary_messages: int = 0
    compaction_triggered: bool = False
    # Listening-window prefetch events (Phase 6 of
    # listening_window_prefetch). Each one is "hit" / "miss" / "skip" so
    # the "turn done:" log line can show at a glance whether the prewarm
    # actually paid off this turn.
    rag_prefetch_event: str = "skip"
    slice_cache_event: str = "skip"
    # P2 (perf backlog): per-phase wall time captured during
    # ``assemble_with_budget`` so a slow turn can be attributed without
    # bisecting each provider by hand. ``provider_ms`` is keyed by the
    # provider name (``"affect"``, ``"novelty"``, ``"stagnation"``, …);
    # entries are only present when a provider was actually wired and
    # ran. ``rag_lookup_ms`` covers the entire relevant-context build;
    # ``assemble_ms`` is the total wall time of ``assemble_with_budget``
    # so consumers can compute "everything else" by subtraction.
    provider_ms: dict[str, float] = field(default_factory=dict)
    provider_outcomes: dict[str, dict[str, str]] = field(default_factory=dict)
    provider_failures: dict[str, int] = field(default_factory=dict)
    surfacing_trace: list[dict[str, Any]] = field(default_factory=list)
    rag_lookup_ms: float = 0.0
    context_stage_ms: dict[str, float] = field(default_factory=dict)
    assemble_ms: float = 0.0
    # P31a: per-block *size* alongside per-block time, keyed by the same
    # names as the ``_PROMPT_BLOCK_TIERS`` ladder. ``provider_ms`` answers
    # "what made this turn slow"; this answers "what makes every turn
    # expensive", which is a different and usually larger question — a
    # block can be free to build and still cost 400 tokens on every
    # single turn. Chars rather than tokens because the char count is
    # exact and the token estimate is a moving EMA; the MCP tool converts.
    # Kept out of ``as_dict()`` (it's ~90 keys of debug data, and the
    # metrics dict rides the WS on every turn) — read it via the MCP
    # ``get_prompt_block_costs`` tool.
    block_chars: dict[str, int] = field(default_factory=dict)
    # P1 (perf backlog): per-turn embed budget. Populated by
    # ``TurnRunner`` from the shared :class:`Embedder`'s thread-local
    # turn counters; covers RAG retrieval, K6/K18 detection, and any
    # other ``embedder.embed`` calls that happened on the turn thread
    # while the turn boundary was active. Async writes from
    # ``MessageIndexer`` run on a different thread and don't pollute
    # these counters.
    embed_calls: int = 0
    embed_ms: float = 0.0
    embed_waits: int = 0
    embed_wait_ms: float = 0.0
    # P14: tool-pass gate observability. Both are stamped by
    # ``TurnRunner`` after assembly. ``tool_gate_event`` is the compact
    # ``run:<reason>`` / ``skip:<reason>`` decision string ("-" when no
    # tools are registered so the gate never ran); ``tool_pass_ms`` is
    # the wall time of the forced ``chat_with_tools`` decision pass
    # (0.0 when gated off or skipped).
    tool_gate_event: str = "-"
    tool_pass_ms: float = 0.0
    # L26: per-turn concept trace. ``concepts_surfaced`` carries the
    # concepts the T3 ``relevant_context`` region put in the prompt this
    # turn (or a ``reason`` when empty), forwarded from the region result;
    # ``coactivation_surfaced`` mirrors the L4 block's chosen mode + quiet
    # cluster, captured from the (possibly slice-cached) block trace. Both
    # reflect what actually went into the prompt rather than a fresh
    # recompute.
    concepts_surfaced: dict[str, Any] = field(default_factory=dict)
    concept_shadow: Any = field(default=None, repr=False)
    decision_reply: str = field(default="", repr=False)
    practical_reply_kind: str = ""
    garden_receipt: bool = False
    opinion_guidance: str = field(default="", repr=False)
    album_sources: tuple[str, ...] = field(default=(), repr=False)
    lookup_sources: tuple[tuple[str, str], ...] | None = field(default=None, repr=False)
    recalled_reference_gap: bool = field(default=False, repr=False)
    repair_question: str = field(default="", repr=False)
    comparison_report: ComparisonReport | None = field(default=None, repr=False)
    comparison_assessed: bool = False
    story_read: bool = False
    coactivation_surfaced: dict[str, Any] = field(default_factory=dict)
    # Unified context budget breakdown (the T3 ``relevant_context`` region):
    # ``reserved`` / ``used_tokens`` (budget vs spend), ``degrade_level``,
    # ``history_trimmed`` (did the reservation squish history), and a
    # per-source ``sources`` map (chosen / tokens / top_relevance /
    # dropped_for_*). Populated by ``assemble_with_budget`` from the
    # selection so the last-prompt / system-prompt browser + MCP debug show
    # exactly what surfaced and why. Empty on the no-provider path.
    context_budget: dict[str, Any] = field(default_factory=dict)
    # The fully assembled system-prompt string that went into ``messages[0]``
    # this turn (empty on the idle frame / when no system block was built).
    # Deliberately kept OUT of ``as_dict()`` — it can be several KB, and the
    # metrics dict is broadcast over WS on every turn. The session copies it
    # into a dedicated on-demand attribute (``get_last_system_prompt``)
    # instead, exposed via ``GET /api/debug/last-prompt`` for the Diagnostics
    # panel + the MCP ``get_last_response_detail`` debug tool.
    system_prompt: str = ""
    # K96: the cache breakpoint offsets attached to ``messages[0]`` this
    # turn, so a post-turn pass reusing ``system_prompt`` can present the
    # request in the same shape and hit the cache rather than re-sending
    # the prefix. Kept out of ``as_dict()`` for the same reason as above.
    cache_breakpoints: tuple[int, ...] = ()
    # P44: where this turn's prompt stopped matching the previous turn's.
    # Prompt caching is prefix caching, so the earliest changed block is
    # the only one that matters — everything after it pays full price.
    # ``prefix_diverged`` is the ladder name of that block ("" when the
    # whole system prompt was byte-identical, which is the ideal), and
    # ``prefix_lost_chars`` is what sat at and after the break.
    # ``history_diverged_at`` is the index of the first history message
    # that changed, with ``-1`` meaning the shared prefix ran clean to
    # the end of the shorter list. ``history_slid`` separates the two
    # ways history can diverge: a positive count is the window shifting
    # (expected, and it still leaves a stable tail), while ``-1`` means
    # retained messages were rewritten in place — the fingerprint of the
    # K-time1 relative-age prefixes re-stamping every message.
    # ``prefix_changed_blocks`` is every block that moved this turn, in
    # ladder order, and ``prefix_changed_by_tier`` is the same thing
    # counted per tier. The break above says what this turn cost; these
    # two say whether the ladder is holding its shape, which the break
    # cannot show on its own -- a churning T0 block hides the behaviour
    # of every tier below it. Names only (a few hundred bytes), so unlike
    # ``block_chars`` they are cheap enough to ride the per-turn metrics.
    prefix_diverged: str = ""
    prefix_tier: str = ""
    prefix_lost_chars: int = 0
    prefix_lost_pct: float = 0.0
    prefix_changed: int = 0
    prefix_changed_blocks: tuple[str, ...] = ()
    prefix_changed_by_tier: dict[str, int] = field(default_factory=dict)
    history_diverged_at: int = -1
    history_slid: int = 0
    graph_stage_ms: dict[str, float] = field(default_factory=dict)
    waiting_gestures: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "context_window": int(self.context_window),
            "budget_tokens": int(self.budget_tokens),
            "persona_tokens": int(self.persona_tokens),
            "ambient_tokens": int(self.ambient_tokens),
            "mood_tokens": int(self.mood_tokens),
            "rag_tokens": int(self.rag_tokens),
            "summary_tokens": int(self.summary_tokens),
            "system_tokens": int(self.system_tokens),
            "history_tokens": int(self.history_tokens),
            "user_tokens": int(self.user_tokens),
            "tool_tokens": int(self.tool_tokens),
            "tool_schema_tokens": int(self.tool_schema_tokens),
            "context_prompt_tokens": int(self.context_prompt_tokens),
            "affect_tokens": int(self.affect_tokens),
            "circadian_tokens": int(self.circadian_tokens),
            "profile_tokens": int(self.profile_tokens),
            "user_state_tokens": int(self.user_state_tokens),
            "relationship_tokens": int(self.relationship_tokens),
            "arc_tokens": int(self.arc_tokens),
            "narrative_tokens": int(self.narrative_tokens),
            "agenda_tokens": int(self.agenda_tokens),
            "world_tokens": int(self.world_tokens),
            "prompt_tokens_estimate": int(self.prompt_tokens_estimate),
            "history_messages_kept": int(self.history_messages_kept),
            "history_messages_dropped": int(self.history_messages_dropped),
            "summary_active": bool(self.summary_active),
            "summary_messages": int(self.summary_messages),
            "compaction_triggered": bool(self.compaction_triggered),
            "rag_prefetch_event": str(self.rag_prefetch_event),
            "slice_cache_event": str(self.slice_cache_event),
            # P2: per-phase wall-time breakdown.
            "provider_ms": {
                str(k): round(float(v), 2) for k, v in self.provider_ms.items()
            },
            "rag_lookup_ms": round(float(self.rag_lookup_ms), 2),
            "context_stage_ms": {name: round(ms, 2) for name, ms in self.context_stage_ms.items()},
            "graph_stage_ms": {name: round(ms, 2) for name, ms in self.graph_stage_ms.items()},
            "assemble_ms": round(float(self.assemble_ms), 2),
            # P1: per-turn embed budget.
            "embed_calls": int(self.embed_calls),
            "embed_ms": round(float(self.embed_ms), 2),
            "embed_waits": int(self.embed_waits),
            "embed_wait_ms": round(float(self.embed_wait_ms), 2),
            # P14: tool-pass gate decision + pass cost.
            "tool_gate_event": str(self.tool_gate_event),
            "tool_pass_ms": round(float(self.tool_pass_ms), 2),
            # L26: per-turn concept trace.
            "concepts_surfaced": dict(self.concepts_surfaced),
            "coactivation_surfaced": dict(self.coactivation_surfaced),
            # Unified context-budget breakdown.
            "context_budget": dict(self.context_budget),
            # P44: prefix-divergence scalars. Small enough to ride the
            # per-turn WS metrics (unlike ``block_chars``), and the
            # Diagnostics panel needs them next to the cache figures.
            "prefix_diverged": str(self.prefix_diverged),
            "prefix_tier": str(self.prefix_tier),
            "prefix_lost_chars": int(self.prefix_lost_chars),
            "prefix_lost_pct": round(float(self.prefix_lost_pct), 1),
            "prefix_changed": int(self.prefix_changed),
            "prefix_changed_blocks": list(self.prefix_changed_blocks),
            "prefix_changed_by_tier": dict(self.prefix_changed_by_tier),
            "history_diverged_at": int(self.history_diverged_at),
            "history_slid": int(self.history_slid),
        }

@dataclass(slots=True)
class _StaticSlices:
    """Pre-built prompt parts that don't depend on ``user_text`` or RAG.

    Produced by :meth:`PromptAssembler.prebuild_static_slices` during the
    listening window and consumed by :meth:`assemble_with_budget` at
    commit. Reuse is gated by ``cache_key`` — when any of (session, history
    watermark, persona mtime, last reaction, recent_window) has
    moved, the cache is treated as invalid and the assembler falls through
    to the standard build path.

    ``ambient_block`` is the only field that can be a few minutes stale
    (time-of-day band) — that drift is acceptable since the band only
    crosses every few hours and the user wouldn't notice the difference
    between "morning" and "midday" in a 4 s phrase.
    """

    cache_key: tuple
    persona: str
    summary_row: SummaryRow | None
    already_summarized: int
    thread_note: str
    history_msgs: list[MessageRow]
    ambient: str
    mood_hint: str
    affect_block: str
    circadian_block: str
    profile_block: str
    user_state_block: str
    relationship_block: str
    arc_block: str
    agenda_block: str
    goals_block: str
    # interest_map_block + concept_block moved to the T3 relevant_context
    # region (turn-relevance scored + unified budget); only coactivation
    # stays cached in the static slices this pass.
    coactivation_block: str
    # L26: per-turn trace captured alongside the block text at build time,
    # so a slice-cache hit still reports exactly which co-activation mode
    # went into the prompt (the renderer doesn't re-run on a hit).
    # ``{"mode": {...}|None, "quiet": {...}|None, "reason": ...}``. The
    # concept trace now rides the relevant_context region telemetry instead.
    coactivation_trace: dict
    built_at: float
    # Bridges a session seam; empty on all but the opening turns of a
    # conversation. Defaulted so the many test fixtures that build slices
    # positionally keep working.

