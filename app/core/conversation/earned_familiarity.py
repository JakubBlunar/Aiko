"""K66 — earned familiarity ("well-trodden ground between us") (pure scoring).

F10h reads how a topic *feels* (warm / tender); F10i reads how much Aiko
*knows* about it (thin / familiar, weighted by learned-fact coverage). K66
is the third, orthogonal axis: how **deep the shared history** on a topic
is — how many times the pair has returned to this territory together.

When the live turn lands on a **high-mass** cluster (one with many
accumulated memories), Aiko has earned genuine conversational fluency
there, and a long relationship should sound like it: she can lean on the
shorthand they've built, skip the 101-level scaffolding, and assume the
context they both already share.

The signal is deliberately **pure cluster mass** — the member count, a
proxy for "how many times we've been here". It is *not* knowledge-weighted
(that's F10i's job), so K66 fires on the big-but-unstudied *conversational*
clusters F10i leaves silent (a 16-member cluster of pure chat scores ~0.6
in F10i — below its familiar band — yet is exactly the "we keep coming back
to this" territory K66 owns).

The cue teaches **register, never a stated fact**: counting it out loud
("we've discussed this 14 times") is precisely the failure mode. Pure +
numpy-free: the provider does the embed + cluster match + size read; this
module only bands the resulting count.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


_GREETING = re.compile(
    r"^(?:hey|hello|hi|(?:good )?(?:morning|evening)|(?:i'm|we're|i am|we are) (?:back|home))"
    r"(?=[\s.,!]|$)|\b(?:say (?:good morning|good night|hello|hi)|greet me|welcome me back)\b",
    re.I,
)


_SIMPLE = re.compile(
    r"(?:(?:hi|hello|hey|(?:good )?(?:morning|evening|night))(?:[ ,]+aiko)?[ ,.!]*)?"
    r"(?:(?:i'm|we're|i am|we are) (?:back|home)[ ,.!]*)?"
    r"(?:(?:say (?:good morning|good night|hello|hi)(?: to me)?|greet me|welcome me back)"
    r"(?: by name)?[.!]*)?", re.I,
)


SIMPLE_GREETING = (
    "A greeting can be warm by itself. Reply with ONLY a short greeting, optionally "
    "their name, in one sentence. Nothing else. No question, comment or description."
)


def simple_greeting(text: str) -> bool:
    line = (text or "").strip().replace("’", "'")
    return bool(line and _SIMPLE.fullmatch(line))


def greeting(text: str) -> str:
    """Keep the easy tone of a reunion without supplying a scene for it."""
    if not text or len(text) > 200 or "?" in text:
        return ""
    line = text.strip().replace("’", "'")
    if not _GREETING.search(line):
        return ""
    if simple_greeting(line):
        return SIMPLE_GREETING
    return (
        "A greeting can be warm. Follow the actual news or request that comes with it. "
        "Enjoy the detail as a story you're hearing from them, from a distance. React in "
        "your own voice without inserting yourself into the scene. Keep unknowns open "
        "including gender, earlier occasions and what happens next."
    )


@dataclass(slots=True, frozen=True)
class FamiliarityRead:
    """Scored shared-history depth for one topic cluster.

    ``band`` is ``"deep"`` (well-worn shared ground → shorthand register)
    or ``None`` when the cluster hasn't accumulated enough shared history
    to read as deep.
    """

    size: int
    band: str | None


def score_familiarity(size: int, *, deep_threshold: int = 14) -> FamiliarityRead:
    """Band a cluster's shared-history depth from its member count.

    A single band: ``deep`` when ``size >= deep_threshold``, else silent
    (``None``). There is no "shallow" band — thinness is F10i's territory,
    not K66's.
    """
    sz = max(0, int(size))
    band = "deep" if sz >= max(1, int(deep_threshold)) else None
    return FamiliarityRead(size=sz, band=band)


def render_block(
    read: FamiliarityRead, label: str, user_display_name: str,
) -> str:
    """Render the one-line register nudge, or ``""`` when not deep.

    A private register cue (like the relationship-axes block), never a line
    said aloud. Distinct from F10i's *familiar* band (which is about not
    over-hedging on knowledge): this is about **conversational shorthand** —
    the depth of shared history letting her skip the recap and assume
    context — and it explicitly forbids quantifying the history.
    """
    if read.band != "deep":
        return ""
    name = (user_display_name or "them").strip() or "them"
    topic = (label or "this topic").strip() or "this topic"
    return (
        f'Heads-up: "{topic}" is well-worn ground between you and {name} — '
        "you can pick up the subject easily and skip a basic recap. Never count it out loud. "
        "Use shared shorthand, a past occasion or a routine only when the exchange or a "
        "specific memory supports it. Topic familiarity alone supplies none of those details."
    )


__all__ = ["FamiliarityRead", "score_familiarity", "render_block"]
