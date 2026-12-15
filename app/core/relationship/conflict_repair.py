"""J6 — conflict-repair memory helpers (pure).

K8 identifies a mood dip. A later recovery and explicit confirmation
from the person are both required for a durable shared repair.

These helpers are pure (no I/O, no controller) so the recovery predicate
and the summary phrasing are unit-testable in isolation. The watch state
itself lives in-memory on the SessionController.

Tone guard (see ``backlog/personality/moments.md`` § J6): the record
captures "we're good at sorting things out", never a grievance ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(slots=True)
class RepairWatch:
    """In-flight tracking of a rupture waiting to be resolved."""

    recovery_target: float  # valence to climb back toward (pre-rupture)
    dip_floor: float        # valence at the dip (rupture current_valence)
    topic: str              # short hint of what the friction was about
    turns_left: int         # remaining post-turns to watch for recovery
    message_id: int | None = None


def clean_topic(user_text: str | None, *, max_len: int = 60) -> str:
    """Collapse whitespace and clip the user's message to a short hint."""
    text = " ".join((user_text or "").split())
    if len(text) > max_len:
        text = text[:max_len].rstrip() + "\u2026"
    return text


def has_recovered(
    current_valence: float,
    watch: RepairWatch,
    *,
    epsilon: float = 0.05,
    min_rise: float = 0.10,
    baseline: float | None = None,
) -> bool:
    """True when valence has climbed back from the dip.

    Two ways to qualify: it returned to (near) the pre-rupture level, OR
    it rose meaningfully above the dip floor (handles cases where the
    pre-rupture baseline was itself low).

    A small improvement deep below baseline can still be a bad afternoon.
    This checks mood only. Resolution needs separate evidence.
    """
    if baseline is not None and current_valence < (baseline - epsilon):
        return False
    back_to_baseline = current_valence >= (watch.recovery_target - epsilon)
    rose_from_floor = (current_valence - watch.dip_floor) >= min_rise
    return bool(back_to_baseline or rose_from_floor)


_CONFIRMATION = re.compile(
    r"(?:(?:thanks?|thank you|ok(?:ay)?|yes|yeah)[ ,.!]+)?"
    r"(?:(?:you (?:understand|heard|got|listened|asked)|"
    r"(?:thanks?|thank you) for (?:asking|listening|checking|waiting))"
    r"\b[\w ',-]{0,90}[.!]+ )?"
    r"(?:(?:we're|we are) (?:ok(?:ay)?|good|fine|all right|alright|even)|"
    r"(?:things are|it's) (?:ok(?:ay)?|fine|good) between us|"
    r"we (?:worked (?:it|that) out|sorted (?:it|that) out|made up)|"
    r"(?:that|you) (?:fixed|settled|resolved) (?:it|things) between us)"
    r"(?: now| again)?[.!]*", re.I)


def confirms_repair(text: str | None) -> bool:
    """A complete personal confirmation, never a phrase found in a story."""
    line = " ".join((text or "").split()).replace("’", "'")
    if len(line) > 200 or re.search(
        r"\b(?:not|but|unless|if|still|maybe|suppose|except|never|said|told|they|he|she)\b"
        r"|n't\b", line, re.I,
    ):
        return False
    return bool(_CONFIRMATION.fullmatch(line))


def build_repair_summary(user_display_name: str, topic: str) -> str:
    """Attribute only the confirmed outcome. The messages retain the details."""
    name = (user_display_name or "").strip() or "they"
    hint = f' after saying "{topic}"' if topic else ""
    return f'{name} indicated that things were okay between you{hint}.'
