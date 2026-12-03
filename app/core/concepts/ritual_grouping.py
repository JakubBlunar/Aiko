"""L7 - recurring shared-moment grouping (pure single-link clustering).

Relationship *ritual* concepts (the durable "this is a thing you two do"
pattern -- Friday debugging evenings, the pre-release nerves-and-tea, the
end-of-day check-in) are mined from ``shared_moment`` memories. Those rows
already carry a ``vibe`` and a ``when`` in their metadata and an embedding
on the row; what's missing is the *grouping* -- which moments are really the
same recurring ritual rather than a one-off.

This module is the light, pure core of that grouping: single-link
agglomerative clustering over the moment embeddings (two moments join when
their cosine clears a threshold; components are the transitive closure), then
each surviving component (``>= min_size`` members) is annotated with a
dominant ``vibe`` and an optional weekday hint parsed from ``when``. The
worker's ``_run_ritual_pass`` turns each :class:`RitualGroup` into a proposer
input; the proposer names the ritual.

**Vectors are mean-centered before anything is compared** -- see
:func:`center_vectors` for the measurements. Without it this pass returned one
group containing the entire corpus, which is why L7 had minted exactly one
ritual concept from 145 shared moments. Thresholds here are on the centered
scale and are not comparable to any raw-cosine threshold elsewhere.

Pure + dependency-light (numpy only, for the cosine): no store / settings /
LLM imports, so it unit-tests in isolation. The worker does the memory I/O
and hands in :class:`MomentInput` rows (built via :func:`moment_from_memory`).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Sequence

import numpy as np


# Default single-link cosine threshold, on the **mean-centered** scale (see
# :func:`center_vectors`) -- not comparable to the pre-centering 0.6, which on
# real data linked 95% of all pairs and returned the corpus as one group.
_DEFAULT_SIMILARITY = 0.45
_DEFAULT_MIN_SIZE = 3
# Skip centering only when the corpus is within float error of one direction:
# there is no topical variance to recover and the residual would be noise.
_DEGENERATE_MEAN = 0.9999

_WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

# How much moment text to keep on a member line for the proposer prompt.
_MAX_TEXT_CHARS = 160


@dataclass(slots=True)
class MomentInput:
    """One ``shared_moment`` row, normalised for grouping. ``embedding`` is a
    vector (any sequence / ndarray); ``vibe`` / ``when`` come from the memory
    metadata. Kept separate from :class:`Memory` so the grouping can be
    unit-tested without the store."""

    id: int
    embedding: Any
    text: str
    vibe: str = "general"
    when: str = ""
    salience: float = 0.0


@dataclass(slots=True, frozen=True)
class MomentLite:
    """A group member, trimmed for the proposer prompt."""

    id: int
    text: str
    vibe: str
    weekday: str | None
    feedback_day: str = ""
    summary: str = ""
    source_revision: str = ""


@dataclass(slots=True, frozen=True)
class RitualGroup:
    """A recurring cluster of shared moments -- a candidate ritual."""

    member_ids: tuple[int, ...]
    dominant_vibe: str
    weekday_hint: str | None
    members: tuple[MomentLite, ...]
    invitations: bool = False

    @property
    def size(self) -> int:
        return len(self.member_ids)


def feedback_member(row: Any) -> MomentLite | None:
    """Only dated, cited user feedback can support a recurring invitation."""
    meta = row.metadata or {}
    if not meta.get("interaction_feedback_id") or meta.get("when_basis") != "cited_exchange_time":
        return None
    from app.core.infra import timephrase
    from app.core.concepts.concept_support import memory_revision

    receipt = next((s for s in (meta.get("moment_evidence") or {}).get("sources", [])
                    if s.get("message_id") == meta["interaction_feedback_id"]
                    and s.get("role") == "user"), None)
    if not receipt:
        return None
    stamp = timephrase.parse_iso(receipt.get("source_at"))
    if stamp is None:
        return None
    line = timephrase.format_memory_line(row) + f' | speaker=user: "{receipt["quote"]}"'
    return MomentLite(row.id, line, meta.get("vibe", "general"), None,
                      stamp.astimezone().date().isoformat(), meta["what"], memory_revision(row))


def feedback_group(rows, min_days: int) -> RitualGroup | None:
    # A small comparison set, not evidence that every wish is the same. The
    # proposer has to select specific matching occurrences from what it sees.
    members = sorted((m for row in rows if (m := feedback_member(row))),
                     key=lambda m: (m.feedback_day, m.id), reverse=True)
    chosen = []
    seen_days = set()
    for member in members:
        if member.feedback_day not in seen_days:
            chosen.append(member)
            seen_days.add(member.feedback_day)
        if len(chosen) == 8:
            break
    if len(chosen) < max(3, min_days):
        return None
    chosen.extend([m for m in members if m not in chosen][:8 - len(chosen)])
    return RitualGroup(tuple(m.id for m in chosen), "general", None, tuple(chosen), True)


def moment_from_memory(mem: Any) -> MomentInput | None:
    """Build a :class:`MomentInput` from a ``shared_moment`` memory row, or
    ``None`` when the row has no usable embedding. Reads ``vibe`` / ``when`` /
    ``what`` from the metadata bag, falling back to the row content /
    ``created_at`` when a field is absent."""
    try:
        mid = int(mem.id)
    except (TypeError, ValueError, AttributeError):
        return None
    emb = getattr(mem, "embedding", None)
    if emb is None:
        return None
    vec = np.asarray(emb, dtype=np.float32)
    if vec.size == 0:
        return None
    meta = getattr(mem, "metadata", None) or {}
    text = str(meta.get("what") or getattr(mem, "content", "") or "").strip()
    if not text:
        return None
    return MomentInput(
        id=mid,
        embedding=vec,
        text=text,
        vibe=str(meta.get("vibe") or "general").strip().lower() or "general",
        when=str(meta.get("when") or getattr(mem, "created_at", "") or ""),
        salience=float(getattr(mem, "salience", 0.0) or 0.0),
    )


def _normalise(vec: np.ndarray) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(v))
    if norm <= 0.0:
        return v
    return v / norm


def _weekday_of(when: str) -> str | None:
    text = (when or "").strip()
    if not text:
        return None
    try:
        ts = datetime.fromisoformat(text)
    except ValueError:
        # Tolerate a trailing "Z" and other minor ISO slips.
        try:
            ts = datetime.fromisoformat(re.sub(r"Z$", "+00:00", text))
        except ValueError:
            return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return _WEEKDAYS[ts.weekday()]


def _dominant_vibe(vibes: Sequence[str]) -> str:
    """Most common non-``general`` vibe, falling back to ``general`` when a
    group has no meaningful vibe signal."""
    counts = Counter(v for v in vibes if v and v != "general")
    if counts:
        return counts.most_common(1)[0][0]
    return "general"


def _weekday_hint(whens: Sequence[str]) -> str | None:
    """A weekday hint only when a *majority* of the parseable members land on
    the same weekday (and there are at least two such members) -- otherwise a
    ritual isn't really day-anchored."""
    days = [d for d in (_weekday_of(w) for w in whens) if d]
    if len(days) < 2:
        return None
    day, n = Counter(days).most_common(1)[0]
    return day if n * 2 >= len(days) else None


def _trim(text: str) -> str:
    text = " ".join((text or "").split())
    if len(text) > _MAX_TEXT_CHARS:
        return text[: _MAX_TEXT_CHARS - 1].rstrip() + "\u2026"
    return text


def center_vectors(vectors: Sequence[np.ndarray]) -> list[np.ndarray]:
    """Project the corpus mean out of each unit vector and re-normalise.

    Every shared moment is about the same two people being affectionate, so
    the raw embeddings share an enormous common direction and an absolute
    cosine floor over them asks "is this about the relationship" rather than
    "is this the same thing happening again". Measured on a real 145-moment
    corpus: raw pairs run mean 0.608 / p90 0.729, **95% of all pairs cleared
    0.6**, and single-link therefore returned the entire corpus as one group.
    Centered, the same corpus runs mean -0.006 / p90 0.165 and separates into
    distinct recurring patterns. Thresholds are on this centered scale.

    Returned unchanged when the mean is degenerate (a corpus already pointing
    one way, or one that cancels to nothing). A vector that collapses to zero
    was exactly the corpus average -- maximally uninformative about topic --
    so it stays at zero and quietly fails every positive comparison instead of
    being handed a spurious direction.
    """
    if len(vectors) < 3:
        return list(vectors)
    mean = np.mean(np.vstack(vectors), axis=0)
    strength = float(np.linalg.norm(mean))
    if strength >= _DEGENERATE_MEAN or strength <= 1e-6:
        return list(vectors)
    mean = mean / strength
    out: list[np.ndarray] = []
    for vec in vectors:
        residual = vec - float(np.dot(vec, mean)) * mean
        norm = float(np.linalg.norm(residual))
        out.append(residual / norm if norm > 1e-9 else residual)
    return out


def group_moments(
    moments: Sequence[MomentInput],
    *,
    min_size: int = _DEFAULT_MIN_SIZE,
    similarity: float = _DEFAULT_SIMILARITY,
) -> list[RitualGroup]:
    """Single-link cosine grouping of shared moments into ritual candidates.

    Vectors are :func:`center_vectors`-ed first, so ``similarity`` is on the
    centered scale. Two moments are linked when their centered cosine is
    ``>= similarity``; a group is a connected component of that link graph.
    Only components with ``>= min_size`` members survive, each annotated with
    a dominant vibe + optional weekday hint and its member
    :class:`MomentLite`s (salience desc). Groups are returned largest-first
    for deterministic downstream capping.

    Centering matters more here than anywhere else in the codebase, because
    single-link only needs *one* chain of edges to merge two groups: at the
    pre-centering threshold the link graph was dense enough to collapse a
    whole corpus into a single component.
    """
    rows = [m for m in moments if m is not None]
    n = len(rows)
    min_size = max(2, int(min_size))
    if n < min_size:
        return []
    thr = max(-1.0, min(1.0, float(similarity)))

    mat = np.vstack(
        center_vectors([_normalise(m.embedding) for m in rows])
    ).astype(np.float32)
    # Cosine matrix (rows are unit vectors); single-link => connect any pair
    # whose similarity clears the threshold, then take connected components.
    sims = mat @ mat.T

    parent = list(range(n))

    def _find(x: int) -> int:
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            if float(sims[i, j]) >= thr:
                _union(i, j)

    comps: dict[int, list[int]] = {}
    for idx in range(n):
        comps.setdefault(_find(idx), []).append(idx)

    groups: list[RitualGroup] = []
    for members in comps.values():
        if len(members) < min_size:
            continue
        members_sorted = sorted(
            members, key=lambda k: rows[k].salience, reverse=True
        )
        mrows = [rows[k] for k in members_sorted]
        vibe = _dominant_vibe([m.vibe for m in mrows])
        hint = _weekday_hint([m.when for m in mrows])
        lites = tuple(
            MomentLite(
                id=m.id,
                text=_trim(m.text),
                vibe=m.vibe,
                weekday=_weekday_of(m.when),
            )
            for m in mrows
        )
        groups.append(
            RitualGroup(
                member_ids=tuple(m.id for m in mrows),
                dominant_vibe=vibe,
                weekday_hint=hint,
                members=lites,
            )
        )

    groups.sort(key=lambda g: g.size, reverse=True)
    return groups


__all__ = [
    "MomentInput",
    "MomentLite",
    "RitualGroup",
    "center_vectors",
    "group_moments",
    "moment_from_memory",
]
