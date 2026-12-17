"""SQLite-backed long-term memory store with cosine search.

One row per durable fact about the user. Embeddings live alongside the row
as a packed float32 BLOB. The store keeps an in-memory mirror of every row
so cosine search runs in pure NumPy without a per-query SQL roundtrip.

Capacity is unbounded by default; setting a per-tier cap makes ``prune()``
evict the least-used / lowest-salience rows of that tier once it is hit.
Cross-session by design: there's exactly one memory store for the assistant.

Phase C also mirrors every write into a :class:`RagStore` (LanceDB-backed)
when one is attached, so that the new RagRetriever has a single read path.
The SQLite store remains the source of truth for now; if the RagStore
disappears (e.g., embedding-dim swap rebuilds the table), the next search
will simply hit the SQLite path until the RagStore catches up via a fresh
migration.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import struct
import threading
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from operator import attrgetter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Iterable

import numpy as np

from app.core.infra import timephrase
from app.core.infra.text_query import compile_query
from app.core.memory.conflict_heuristics import HEURISTIC_NO, classify_pair
from app.core.memory.participant_observation import has_participants, participant_source_current
from app.core.memory.vector_index import VectorIndex

if TYPE_CHECKING:
    from app.core.rag.rag_store import RagStore


log = logging.getLogger("app.memory_store")


# Schema v8 — memory tiers. ``scratchpad`` is the fast-decay
# probationary lane (new auto-extracted observations land here);
# ``long_term`` is the default home for verified anchors; ``archive``
# decays at zero so cold history sticks around without crowding
# retrieval. Pinned rows are always coerced to ``long_term``.
VALID_TIERS = ("scratchpad", "long_term", "archive")
_DEFAULT_TIER = "long_term"


# Schema v10 — temporal type. ``durable`` (default, timeless fact) and
# ``preference`` (taste/identity, also timeless) render with no time
# suffix in retrieval. ``ongoing`` is an active project/state with a
# soft expiry (``relevance_until``). ``past_event`` is a historical
# moment Aiko should reference retrospectively, never as if it just
# happened. ``future_plan`` is something the user mentioned as
# upcoming; ``event_time`` carries the ISO-8601 moment it's supposed
# to take place. The ``MemoryDecayWorker`` retires elapsed planning windows
# without asserting that the intended event occurred; the
# ``FollowUpWorker`` schedules a one-shot nudge near ``event_time``
# so Aiko can ask retrospectively when the moment fits.
VALID_TEMPORAL_TYPES = (
    "durable",
    "preference",
    "ongoing",
    "past_event",
    "future_plan",
)
_DEFAULT_TEMPORAL_TYPE = "durable"


def _coerce_temporal_type(value: str | None) -> str:
    """Normalize and validate a temporal_type string.

    Falls back to ``'durable'`` (the safe baseline) for unknown or
    missing values so legacy callers and bad LLM output don't crash
    inserts. Raises only on completely non-string input.
    """
    if value is None:
        return _DEFAULT_TEMPORAL_TYPE
    if not isinstance(value, str):
        raise TypeError(f"temporal_type must be a string, got {type(value).__name__}")
    cleaned = value.strip().lower()
    if cleaned in VALID_TEMPORAL_TYPES:
        return cleaned
    return _DEFAULT_TEMPORAL_TYPE


# How long retrieval keeps surfacing a row in normal RAG, per temporal
# type. ``None`` means no expiry (the two timeless types).
#
# This lives beside the writer rather than in :class:`MemoryExtractor`
# (where it started) because ``add`` can now *change* a row's temporal
# type, and a type carries an expiry rule -- so whoever changes the one
# has to be able to recompute the other. Leaving the derivation upstream
# is what made the H40 near-miss possible: the store reclassified a row
# and left it holding ``durable``'s ``relevance_until``, which is
# ``None``, and ``list_by_temporal_type`` skips rows with no
# ``relevance_until`` -- so the reclassified row became unretirable.
_RELEVANCE_WINDOW: dict[str, timedelta | None] = {
    "durable": None,
    "preference": None,
    "ongoing": timedelta(days=30),
    "past_event": timedelta(days=7),
    # ``future_plan`` derives from ``event_time`` instead; the entry is
    # its clockless fallback.
    "future_plan": timedelta(days=2),
}


def derive_relevance_until(
    temporal_type: str,
    *,
    event_time: datetime | None,
    created_at: datetime,
) -> str | None:
    """When retrieval should stop surfacing a row of this type.

    ``past_event`` / ``ongoing`` measure from ``created_at`` (when we
    learned of it). ``future_plan`` measures from ``event_time`` + 1 day,
    so there is still a window afterwards in which Aiko can ask how it
    went; a plan with no clock falls back to ``created_at``, which is
    what gives the decay worker something to retire it on.
    ``durable`` / ``preference`` never expire.
    """
    if temporal_type == "future_plan":
        anchor = event_time if event_time is not None else created_at
        return (anchor + timedelta(days=1)).isoformat()
    window = _RELEVANCE_WINDOW.get(temporal_type)
    if window is None:
        return None
    return (created_at + window).isoformat()


# Schema v30 (F16): testimony vs. inference. ``stated`` = the user said it
# outright; ``inferred`` = Aiko concluded it. The default is ``inferred``
# on purpose -- over-claiming testimony ("you told me X" when he didn't) is
# the failure this fixes, so anything unsure lands here, and only the
# deliberate write paths mark ``stated``.
VALID_PROVENANCE = (
    "stated",
    "inferred",
)
_DEFAULT_PROVENANCE = "inferred"


def _coerce_provenance(value: str | None) -> str:
    """Normalize and validate a provenance string.

    Falls back to ``'inferred'`` (the safe baseline) for unknown or missing
    values so legacy callers and bad LLM output never crash an insert.
    Raises only on completely non-string input.
    """
    if value is None:
        return _DEFAULT_PROVENANCE
    if not isinstance(value, str):
        raise TypeError(f"provenance must be a string, got {type(value).__name__}")
    cleaned = value.strip().lower()
    if cleaned in VALID_PROVENANCE:
        return cleaned
    return _DEFAULT_PROVENANCE


VALID_KINDS = {
    "shared_term",
    "strategy",
    "fact",
    "preference",
    "event",
    "relationship",
    "self_tagged",
    "self",
    # Phase 2c — produced by ReflectionWorker (LLM journal during the
    # speaking window). open_question = something Aiko wonders about and
    # might surface later. callback = a thread she'd like to pick back up.
    "open_question",
    "callback",
    "reflection",
    # Phase 3c — explicit promises ("I'll do X", "remind me to Y").
    # Surfaced through RAG and consumed by ProactiveDirector.
    "promise",
    # "Aiko human-like upgrades" Phase 2c — recurring 3-7-word phrases
    # spoken by both Jacob and Aiko, mined offline by
    # :class:`CatchphraseMiner`. Surfaced through a dedicated
    # "Aiko's running jokes with Jacob:" inner-life block in the prompt
    # assembler (cap of 3 entries).
    "catchphrase",
    # Schema v7 — episodic "shared moment" between Jacob and Aiko. Carries
    # structured ``(when, what, vibe, participants, source_message_ids)``
    # in the ``metadata`` JSON column. Surfaced as anniversaries by
    # :func:`SessionController._render_anniversary_block` and shown on the
    # "Together" UI tab. Written by inline ``[[moment:vibe:text]]`` tags,
    # by the speaking-window LLM detector, or by an explicit user click.
    "shared_moment",
    # F2 personality backlog — explicit "I'm not sure / I don't know"
    # journal entry. Written by ``KnowledgeGapStore`` from inline
    # ``[[gap:topic:question]]`` tags Aiko emits in raw output. Carries
    # ``{topic, question, resolved_at, resolved_by_memory_id,
    # source_turn_id}`` in the ``metadata`` JSON column. F1's idle
    # fact-checker can resolve gaps by stamping ``resolved_at`` and
    # writing the answer as a sibling memory. Confidence defaults to
    # ``0.0`` (the row is a question, not a fact).
    "knowledge_gap",
    # G3 personality backlog — answer Aiko discovered on her own by
    # web-searching an existing ``open_question`` memory during idle
    # downtime. Written by
    # :class:`app.core.proactive.idle_curiosity_worker.IdleCuriosityWorker`.
    # Carries ``{source_open_question_id, source_query, discovered_at}``
    # in the ``metadata`` JSON column. The persona file tells Aiko to
    # surface these as "I was reading about X — turns out..." rather
    # than recite them as bare facts.
    "curiosity_finding",
    # (``curiosity_seed`` lived here until schema v29. A seed is a topic
    # Aiko has *not* raised yet, which is the opposite of a memory, and
    # keeping it in this table gave it three behaviours nobody chose:
    # RAG could surface it as a remembered fact, the topic graph
    # clustered it into the graph it was derived from, and the
    # scratchpad TTL applied. It now lives in ``cue_pool`` with the other
    # six cue types -- see
    # :mod:`app.core.proactive.curiosity_seed_worker`.)
    # K1 personality backlog — Aiko's own long-term personal goals
    # (the things she wants to grow into / explore / become better
    # at over time). Distinct from ``agenda`` (short-term follow-ups
    # about the user) and ``self`` (one-shot self-memories). Written
    # by the ``[[goal:summary]]`` self-tag (``GoalStore.add_goal``),
    # the cold-start bootstrap inside :class:`GoalWorker`, manual
    # REST/UI/MCP/tool adds, and seeded onto durable long_term tier.
    # Carries ``{summary, added_at, last_reflected_at,
    # last_reflection_id, last_progress_note, reflection_count,
    # archived_at, source}`` in the ``metadata`` JSON column.
    # Surfaced as an inner-life "Aiko's quiet long-term goals" block
    # in the prompt assembler and rewards goal-aligned RAG hits with
    # a small score bonus. Archived rows (``metadata.archived_at``
    # set, ``tier=archive``) are kept for audit but excluded from
    # the active prompt block.
    "goal",
    # K1 personality backlog — a single reflection moment Aiko had
    # about one of her goals (worker tick or self-tag). Owned by
    # :class:`GoalStore`; carries ``{goal_id, note, noted_at, source}``
    # in the ``metadata`` JSON column. Kept on the ``long_term``
    # tier (capped per-goal via :meth:`GoalStore.prune_progress`)
    # so the history survives across decay sweeps. The most recent
    # entry's text is mirrored into the parent goal's
    # ``metadata.last_progress_note`` so prompt assembly can render
    # one line without scanning the progress tail.
    "goal_progress",
    # K11 personality backlog — a "pre-thought": Aiko's drafted reply to
    # a plausible near-future user question, written ahead of time by
    # :class:`app.core.proactive.pre_thought_worker.PreThoughtWorker`
    # during idle windows. The two-stage worker first asks the local LLM
    # for likely upcoming questions (grounded in the rolling summary +
    # persona), then drafts Aiko's in-persona reply to each via the K10
    # minimal-persona eval prompt. The row's ``content`` carries the
    # combined "If asked X, I'd say Y" text but the EMBEDDING is computed
    # on the hypothetical question alone, so the pre-thought surfaces
    # through normal cosine RAG when the user later asks something
    # similar -- smoothing the first response without any web access.
    # Carries ``{question, thought, generated_at, source}`` in the
    # ``metadata`` JSON column; lands on the ``scratchpad`` tier so it
    # ages out naturally if it never gets used. Rendered with a
    # ``(pre-thought)`` suffix in the RAG block so Aiko reads it as a
    # draft she already mulled, not a fact.
    "pre_thought",
    # F8 personality backlog — a distilled, impersonal, non-time-
    # sensitive fact Aiko learned (band names in a genre, a studio's
    # filmography, how a thing works), distinct from personal
    # ``fact``/``event`` memory about the user. Written by
    # :class:`app.core.proactive.idle_knowledge_worker.IdleKnowledgeWorker`
    # (F9) from the topic graph during idle windows, and by future
    # F1/F7 writers. Carries ``{topic, source_query, source_url,
    # source_urls, learned_at, cluster_key}`` in the ``metadata`` JSON
    # column (F4 — every knowledge row is source-cited). Surfaced
    # through ordinary cosine RAG with a ``(learned)`` suffix tag and a
    # small retrieval boost on informational (K4 dialogue-act
    # ``question``) turns; the K61 ``knowledge_grounding`` inner-life
    # block then nudges Aiko to commit to the specifics instead of
    # survey-hedging. The persona tells her to surface these naturally
    # ("oh -- try Slowdive"), never as a lecture.
    "knowledge",
    # F10g personality backlog — a rolling, worker-LLM one-paragraph
    # digest of a *dense topic cluster* ("what I know about X"). Written
    # and refreshed by
    # :class:`app.core.conversation.topic_digest_worker.TopicDigestWorker`
    # during idle windows, one per cluster, cached by the cluster's
    # representative id and only regenerated on material size drift.
    # Carries ``{cluster_representative_id, member_count, refreshed_at,
    # source_ids}`` in the ``metadata`` JSON column. Lives in the normal
    # pool (decays, pinnable, shows in the Memory tab) but is EXCLUDED
    # from topic-graph clustering (it's a derived artifact, not a raw
    # memory — see ``topic_graph._NON_CLUSTERING_KINDS``) and from the
    # F5/K35 hygiene allow-lists. Surfaces through ordinary cosine RAG as
    # the coarse answer, and the F10c expansion path prefers it over raw
    # sibling enumeration to cap prompt size on big clusters.
    "topic_digest",
    # H9 — an intentional first-person diary entry Aiko chooses to write
    # via an inline ``[[diary:...]]`` tag (as opposed to the reflections /
    # dreams / moments she produces as a side effect). Written by
    # :class:`app.core.session.turn_runner.TurnRunner` straight from the
    # tag body, ``skip_dedupe=True`` so each entry is preserved as its own
    # journal moment, on the durable ``long_term`` tier. Surfaced read-only
    # in the "Diary" UI tab alongside the other journal-flavoured kinds;
    # otherwise a normal pool member (decays slowly, pinnable, retrievable
    # through ordinary cosine RAG).
    "diary",
    # K85b personality backlog — a durable trace of something Aiko did in
    # her own time that she has an angle on: a hobby milestone or wrap-up
    # (:class:`app.core.proactive.hobby_worker.HobbyWorker`) or a
    # substantive away beat -- one that changed her room, ran as a
    # multi-beat episode, or closed the day's intention
    # (:class:`app.core.world.idle_activity_worker.IdleAwayActivityWorker`).
    # Everything her inner life produced before this was written to a
    # ring or a blob that overwrites itself: the away journal keeps 8
    # entries, ``_rotate_hobby`` drops the finished thread and starts the
    # counter at zero. Nothing survived long enough to become a concept,
    # which is why ``taste`` has two rows. This kind is the supply line
    # the ``pursuit`` concept kind mines. Carries ``{source, topic,
    # noted_at}`` in the ``metadata`` JSON column; long_term tier, since
    # the whole point is that it outlives the ring it came from.
    "pursuit_note",
}

# L13 — the first-person kinds whose writes get a ``metadata.affect`` stamp
# (Aiko's self-narrative population; mirrors the concept layer's
# ``AIKO_SELF_KINDS``).
_AFFECT_STAMP_KINDS = ("self", "reflection", "diary")


@dataclass(slots=True)
class Memory:
    id: int
    content: str
    kind: str
    salience: float
    embedding: np.ndarray
    source_session: str | None
    source_message_id: int | None
    created_at: str
    last_used_at: str | None
    use_count: int
    # Pinned rows are user-curated as "always keep". They are skipped by
    # ``decay()`` and never selected as victims by ``prune()``. Pinning a
    # row also nudges ``salience`` to ``1.0`` so an un-pin doesn't snap to a
    # stale low value (see :meth:`MemoryStore.set_pinned`). The flag lives
    # in SQLite only -- the LanceDB mirror is intentionally not aware of
    # it; the retriever applies a small score bonus by joining against the
    # in-memory mirror at query time.
    pinned: bool = False
    # Schema v7 — optional JSON metadata bag. Used today by ``shared_moment``
    # rows to carry ``{when, what, vibe, participants, source_message_ids,
    # last_anniversaried_at}``, but intentionally generic so future
    # structured kinds can ride the same column without a migration.
    metadata: dict[str, Any] = field(default_factory=dict)
    # Schema v8 — tier (``scratchpad`` / ``long_term`` / ``archive``).
    # See :data:`VALID_TIERS`. Pinned rows are always coerced to
    # ``long_term``. New auto-extracted memories default to
    # ``scratchpad`` (see :class:`MemoryExtractor`); explicit anchors
    # ([[remember:]], promises, shared moments, manual UI) default to
    # ``long_term``. The ``MemoryPromotionWorker`` shuffles rows
    # between tiers on age + ``use_count`` + ``revival_score``.
    tier: str = _DEFAULT_TIER
    # Schema v8 — revival_score in [0, 1]. Bumped post-turn when Aiko's
    # reply mentions enough of this memory's keywords (see
    # :func:`SessionController._mark_revived_memories`). The decay()
    # pass applies a small rebate proportional to revival_score so
    # high-revival rows drift toward salience=1.0 and act like soft
    # pins.
    revival_score: float = 0.0
    # Schema v9 — confidence in [0, 1]. Default ``0.7`` matches what
    # :class:`MemoryExtractor` writes from chat. Self-tagged
    # ``[[remember:...]]`` rows clamp to ``0.85``, manual UI creates to
    # ``1.0``, tool-result writes to ``0.95``. Pinning a row also clamps
    # confidence to ``>= 0.9`` (see :meth:`MemoryStore.set_pinned`). F1's
    # background fact-checker pushes confidence up on positive
    # verification and down on contradiction. RAG demotes low-confidence
    # hits during retrieval; the prompt assembler appends ``(uncertain)``
    # to lines with ``confidence < 0.5``. Knowledge-gap rows default to
    # ``0.0`` since they're open questions, not facts.
    confidence: float = 0.7
    # Schema v10 — temporal awareness. ``temporal_type`` classifies how
    # the memory relates to time (see :data:`VALID_TEMPORAL_TYPES`).
    # ``event_time`` is the ISO-8601 moment the *event* refers to as
    # parsed by :class:`MemoryExtractor` from the user's words ("gym
    # tonight at 8" -> 2026-05-28T20:00:00+02:00). ``relevance_until``
    # is when retrieval should stop surfacing the row in normal RAG
    # (the row stays in DB for archive / reflection use). All three
    # default to NULL/'durable' so legacy rows keep their pre-v10
    # behavior — they render with no time suffix, exactly like today.
    event_time: str | None = None
    temporal_type: str = _DEFAULT_TEMPORAL_TYPE
    relevance_until: str | None = None
    # Schema v30 (F16) — testimony vs. inference (see :data:`VALID_PROVENANCE`).
    # ``inferred`` (default) = Aiko concluded it, so retrieval demotes it a
    # hair at equal cosine and the prompt tags it ``(inferred)`` to phrase
    # it as an impression; ``stated`` = the user said it outright (an
    # explicit ``[[remember:]]`` tag, a manual UI add, or a fact confirmed
    # by an F13 correction). Legacy rows default to ``inferred``.
    provenance: str = _DEFAULT_PROVENANCE

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "content": self.content,
            "kind": self.kind,
            "salience": float(self.salience),
            "source_session": self.source_session,
            "source_message_id": self.source_message_id,
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
            "use_count": int(self.use_count),
            "pinned": bool(self.pinned),
            "metadata": dict(self.metadata) if self.metadata else {},
            "tier": str(self.tier),
            "revival_score": float(self.revival_score),
            "confidence": float(self.confidence),
            "event_time": self.event_time,
            "temporal_type": str(self.temporal_type),
            "relevance_until": self.relevance_until,
            "provenance": str(self.provenance),
        }


@dataclass(slots=True)
class SearchHit:
    memory: Memory
    score: float


# Kinds the conversational extractor writes, and the only ones the
# narrow restatement gate applies to. These are the rows that get
# re-derived from the transcript every turn the subject comes up, so
# "the same thing again, worded differently" is their characteristic
# failure -- and nothing downstream depends on ``add`` handing back a
# row for them.
#
# Worker-written kinds stay out on purpose. ``knowledge_gap``,
# ``open_question``, ``callback`` and friends are minted deliberately,
# one per distinct subject, by producers that run their own inventory
# caps and read the returned row to know the write landed. Merging two
# of those would both lose a distinct item and look like a failed write.
_RESTATE_KINDS: frozenset[str] = frozenset({
    "fact", "event", "preference", "self", "relationship",
})


def _now_iso() -> str:
    return timephrase.utcnow().isoformat()


def _encode(vec: np.ndarray) -> bytes:
    arr = np.asarray(vec, dtype=np.float32)
    return struct.pack(f"{len(arr)}f", *arr.tolist())


def _decode(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32).copy()


def _encode_metadata(metadata: dict[str, Any] | None) -> str | None:
    """JSON-encode a metadata dict for storage. Returns None for empty/None."""
    if not metadata:
        return None
    try:
        return json.dumps(metadata, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        log.debug("metadata json encode failed; storing as empty", exc_info=True)
        return None


def _decode_metadata(value: Any) -> dict[str, Any]:
    """Decode whatever SQLite handed us back. Tolerates NULL, bad JSON, dicts."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _normalize_tier(tier: str | None, *, pinned: bool = False) -> str:
    """Return a valid tier name. Pinned rows are always coerced to long_term."""
    if pinned:
        return "long_term"
    if tier is None:
        return _DEFAULT_TIER
    cleaned = str(tier).strip().lower()
    if cleaned not in VALID_TIERS:
        return _DEFAULT_TIER
    return cleaned


def _normalize_cap(value: int | None) -> int | None:
    """Return the effective tier cap: ``None`` means no cap at all.

    ``0`` (or anything below it) switches eviction off for that tier;
    every other value keeps the old floor of 50, so a mistyped ``5``
    still can't empty the store on the next prune.

    Uncapped is the shipped default. The relational store is nowhere
    near being the limit -- an aggregate over 50k rows is ~2.5 ms --
    but the in-process mirror is linear in row count, so growing the
    corpus buys startup time and RSS rather than query time. See P30
    for the measured curve and the three fixes that flatten it.
    """
    if value is None:
        return None
    n = int(value)
    return None if n <= 0 else max(50, n)


def _apply_text_query(mems: list["Memory"], q: str | None) -> list["Memory"]:
    """Narrow ``mems`` to rows whose content matches ``q``.

    Searches ``content`` only. Not ``kind`` or ``tier``: those have their
    own filters, and folding them into the text match would make
    ``preference`` match every row of that kind and quietly swamp the
    result the user was actually looking for.

    Returns the input list unchanged for a blank query, so the common
    case costs one ``None`` check rather than a full walk.
    """
    query = compile_query(q)
    if query is None:
        return mems
    return [m for m in mems if query.matches(m.content)]


class MemoryStore:
    """Thread-safe long-term memory backed by the ``memories`` SQLite table.

    The ``memories`` table is created by :class:`ChatDatabase` (schema v3).
    This class is a focused lens on that one table -- no foreign-key joins.
    """

    def __init__(
        self,
        db_path: Path,
        *,
        max_memories: int = 0,
        scratchpad_cap: int = 0,
        archive_cap: int = 0,
        dedupe_threshold: float = 0.92,
        restate_threshold: float = 0.85,
        restate_window_hours: float = 6.0,
    ) -> None:
        self._db_path = db_path
        self._max = _normalize_cap(max_memories)
        # Per-tier caps (schema v8). The long_term cap reuses ``_max``
        # for backward compat with the existing ``max_memories``
        # setting. ``prune()`` enforces these independently per tier so
        # scratchpad churn never crowds verified long-term anchors.
        # ``None`` for a tier means it is never evicted from.
        self._tier_caps: dict[str, int | None] = {
            "scratchpad": _normalize_cap(scratchpad_cap),
            "long_term": self._max,
            "archive": _normalize_cap(archive_cap),
        }
        self._dedupe_threshold = float(dedupe_threshold)
        # The narrow second gate for a fact restated minutes later. See
        # ``_is_restatement`` for why it needs a window as well as a
        # floor, and set the window to 0 to switch it off entirely.
        self._restate_threshold = float(restate_threshold)
        self._restate_window_hours = max(0.0, float(restate_window_hours))
        self._local = threading.local()
        self._lock = threading.Lock()
        # In-memory mirror so cosine search is a single NumPy pass.
        self._mirror: dict[int, Memory] = {}
        self._by_kind: dict[str, dict[int, Memory]] = {}
        # The same rows' embeddings as one contiguous matrix. Kept beside
        # the mirror rather than derived from it on demand, because the
        # two callers that need it (``search`` and ``add``'s dedupe) run
        # often enough that rebuilding per call would cost more than the
        # loop it replaces. Both indexes share the mirror lock.
        self._vectors = VectorIndex()
        self._rag: "RagStore | None" = None
        # Listeners notified after each successful ``delete``. Used by
        # the F5 :class:`app.core.memory.memory_conflict_store.MemoryConflictStore`
        # to cascade-clean any conflict pair that referenced the
        # deleted row. Listeners run synchronously on the caller
        # thread and any exception is swallowed so a buggy listener
        # cannot break a legit delete.
        self._delete_listeners: list[Any] = []
        # Symmetric add listeners: ``callback(memory: Memory)`` fired
        # AFTER a genuinely new row is inserted (not on a dedupe-bump).
        # Used by the topic graph for incremental cluster assignment so
        # a new memory never triggers a full re-cluster. Fired outside
        # the store lock (same discipline as delete listeners).
        self._added_listeners: list[Any] = []
        self._updated_listeners: list[Any] = []
        # K76 flashbulb encoding — optional affect hook. ``_flashbulb_
        # provider`` returns the live ``(arousal, episode_intensity)`` at
        # write time; when enabled, ``add`` boosts a new row's salience by
        # the emotional charge. Off by default; wired by SessionController
        # via ``set_flashbulb``. Reading affect is the caller's concern, so
        # MemoryStore stays decoupled from AffectState / K57.
        self._flashbulb_provider: Any = None
        self._flashbulb_enabled = False
        self._flashbulb_max_boost = 0.35
        self._flashbulb_arousal_weight = 0.6
        self._flashbulb_episode_weight = 0.7
        self._flashbulb_arousal_neutral = 0.4
        self._flashbulb_min_charge = 0.05
        # L13 affect stamping — optional ``() -> (valence, arousal)`` hook.
        # When enabled, ``self`` / ``reflection`` / ``diary`` writes stamp
        # ``metadata.affect`` with the tone of the moment (the self-narrative
        # signal the aiko affective pass reads). Off by default; wired by
        # SessionController via ``set_affect_provider``.
        self._affect_provider: Any = None
        self._affect_provider_enabled = False
        self._reload_mirror()

    def add_delete_listener(self, callback: Any) -> None:
        """Register ``callback(memory_id: int)`` invoked after delete."""
        if callback is not None and callback not in self._delete_listeners:
            self._delete_listeners.append(callback)

    def remove_delete_listener(self, callback: Any) -> None:
        try:
            self._delete_listeners.remove(callback)
        except ValueError:
            pass

    def set_flashbulb(
        self,
        provider: Any,
        *,
        enabled: bool = True,
        max_boost: float = 0.35,
        arousal_weight: float = 0.6,
        episode_weight: float = 0.7,
        arousal_neutral: float = 0.4,
        min_charge: float = 0.05,
    ) -> None:
        """Wire K76 flashbulb encoding.

        ``provider()`` must return ``(arousal, episode_intensity)`` floats
        (the live affect at write time). When ``enabled``, every non-pinned
        ``add`` boosts the new row's salience by the emotional charge and
        stamps ``metadata.affect_at_encoding``. Pass ``enabled=False`` to
        disable without dropping the provider.
        """
        self._flashbulb_provider = provider
        self._flashbulb_enabled = bool(enabled)
        self._flashbulb_max_boost = float(max_boost)
        self._flashbulb_arousal_weight = float(arousal_weight)
        self._flashbulb_episode_weight = float(episode_weight)
        self._flashbulb_arousal_neutral = float(arousal_neutral)
        self._flashbulb_min_charge = float(min_charge)

    def set_affect_provider(self, provider: Any, *, enabled: bool = True) -> None:
        """Wire L13 self-memory affect stamping.

        ``provider()`` must return ``(valence, arousal)`` floats (Aiko's live
        affect at write time). When ``enabled``, every ``self`` /
        ``reflection`` / ``diary`` ``add`` stamps ``metadata.affect`` so the
        aiko affective pass can aggregate a self-theme's typical tone. Pass
        ``enabled=False`` to disable without dropping the provider.
        """
        self._affect_provider = provider
        self._affect_provider_enabled = bool(enabled)

    def add_memory_listener(self, callback: Any) -> None:
        """Register ``callback(memory: Memory)`` invoked after a new insert."""
        if callback is not None and callback not in self._added_listeners:
            self._added_listeners.append(callback)

    def remove_memory_listener(self, callback: Any) -> None:
        try:
            self._added_listeners.remove(callback)
        except ValueError:
            pass

    def add_update_listener(self, callback: Any) -> None:
        """Observe committed updates after SQLite, mirror and vector sync; outside the lock."""
        if callback is not None and callback not in self._updated_listeners:
            self._updated_listeners.append(callback)

    def remove_update_listener(self, callback: Any) -> None:
        if callback in self._updated_listeners:
            self._updated_listeners.remove(callback)

    def set_tier_caps(
        self,
        *,
        scratchpad: int | None = None,
        long_term: int | None = None,
        archive: int | None = None,
    ) -> None:
        """Update tier caps at runtime (e.g. when settings change).

        ``0`` lifts the cap on that tier; ``None`` leaves it as it is.
        """
        if scratchpad is not None:
            self._tier_caps["scratchpad"] = _normalize_cap(scratchpad)
        if long_term is not None:
            self._tier_caps["long_term"] = _normalize_cap(long_term)
            self._max = self._tier_caps["long_term"]
        if archive is not None:
            self._tier_caps["archive"] = _normalize_cap(archive)

    def attach_rag_store(self, rag_store: "RagStore | None") -> None:
        """Hook a :class:`RagStore` so subsequent writes mirror into LanceDB.

        Idempotent. Pass ``None`` to detach.
        """
        self._rag = rag_store

    def migrate_to_rag(self, rag_store: "RagStore | None") -> int:
        """Reconcile the search index at startup. Return inserted or replaced rows."""
        if rag_store is None:
            return 0
        with self._lock:
            if not self._mirror_loaded:
                log.warning("RAG memory reconciliation skipped: SQLite memory mirror unavailable")
                return 0
            records = [
                {
                    "record_id": str(mem.id),
                    "content": mem.content,
                    "kind": mem.kind,
                    "embedding": mem.embedding,
                    "salience": mem.salience,
                    "source_session": mem.source_session,
                    "source_message_id": mem.source_message_id,
                    "created_at": mem.created_at,
                }
                for mem in self._mirror.values()
                if mem.embedding is not None and (mem.content or "").strip()
            ]
            try:
                # An empty authoritative store must still remove old index rows.
                written = rag_store.reconcile_memories(records)
            except Exception:
                log.warning("RAG memory reconciliation failed", exc_info=True)
                return 0
        if written:
            log.info("RAG: mirrored %d existing memories into LanceDB", written)
        return written

    # ── lifecycle ─────────────────────────────────────────────────────────

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return conn

    # The oldest readable layout ends at pinned. Incomplete schema groups
    # fall back together, keeping defaults consistent with the old loader.
    _MIRROR_COLUMNS = (
        "id", "content", "kind", "salience", "embedding", "source_session",
        "source_message_id", "created_at", "last_used_at", "use_count", "pinned",
        "metadata", "tier", "revival_score", "confidence",
        "event_time", "temporal_type", "relevance_until", "provenance",
    )
    _MIRROR_DEFAULTS = (
        None, _DEFAULT_TIER, 0.0, 0.7, None, _DEFAULT_TEMPORAL_TYPE, None, _DEFAULT_PROVENANCE,
    )

    def _reload_mirror(self) -> None:
        conn = self._get_conn()
        with self._lock:
            mirror: dict[int, Memory] = {}
            by_kind: dict[str, dict[int, Memory]] = {}
            loaded = False
            for columns in (19, 18, 15, 14, 12, 11):
                projection = ", ".join(self._MIRROR_COLUMNS[:columns])
                try:
                    cursor = conn.execute(f"SELECT {projection} FROM memories ORDER BY id")
                except sqlite3.OperationalError:
                    continue
                defaults = self._MIRROR_DEFAULTS[columns - 11:]
                with closing(cursor):
                    for row in cursor:
                        r = (*row, *defaults) if defaults else row
                        memory = Memory(
                            id=r[0],
                            content=r[1],
                            kind=r[2],
                            salience=float(r[3]),
                            embedding=_decode(r[4]),
                            source_session=r[5],
                            source_message_id=r[6],
                            created_at=r[7],
                            last_used_at=r[8],
                            use_count=int(r[9]),
                            pinned=bool(r[10]),
                            metadata=_decode_metadata(r[11]),
                            tier=_normalize_tier(r[12], pinned=bool(r[10])),
                            revival_score=max(0.0, min(1.0, float(r[13] or 0.0))),
                            confidence=max(0.0, min(1.0, float(0.7 if r[14] is None else r[14]))),
                            event_time=r[15] or None,
                            temporal_type=_coerce_temporal_type(r[16]),
                            relevance_until=r[17] or None,
                            provenance=_coerce_provenance(r[18]),
                        )
                        mirror[memory.id] = memory
                        by_kind.setdefault(memory.kind, {})[memory.id] = memory
                loaded = True
                break
            self._vectors.rebuild((m.id, m.embedding) for m in mirror.values())
            self._mirror = mirror
            self._by_kind = by_kind
            self._mirror_loaded = loaded
        if loaded:
            log.info("memory store loaded with %d memories", len(mirror))

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.conn = None

    # ── writes ────────────────────────────────────────────────────────────

    def add(
        self,
        content: str,
        kind: str,
        embedding: np.ndarray,
        *,
        salience: float = 0.5,
        source_session: str | None = None,
        source_message_id: int | None = None,
        metadata: dict[str, Any] | None = None,
        pinned: bool = False,
        skip_dedupe: bool = False,
        tier: str | None = None,
        confidence: float | None = None,
        event_time: str | None = None,
        temporal_type: str | None = None,
        relevance_until: str | None = None,
        provenance: str | None = None,
    ) -> Memory | None:
        """Insert a memory, deduplicating against near-identical existing rows.

        Returns the newly inserted ``Memory`` or ``None`` if the candidate
        was a near-duplicate of an existing memory (whose salience is bumped
        and ``last_used_at`` refreshed instead).

        ``metadata`` is a JSON-encodable dict written to the v7 ``metadata``
        column. Used today by ``shared_moment`` rows.

        ``pinned=True`` short-circuits the dedupe pass (kept rows shouldn't
        merge with similar non-pinned ones) and stores the row pinned from
        the start. ``skip_dedupe=True`` also bypasses dedupe — used when
        intentionally writing near-duplicate moments from different sources.

        ``tier`` selects ``scratchpad`` / ``long_term`` / ``archive``.
        Defaults to ``long_term`` (safety default for callers that forget).
        Pinned rows are always coerced to ``long_term``.

        ``confidence`` in [0, 1] is the F3 confidence-tier value. ``None``
        means "use the kind-aware default" (``0.85`` for ``self_tagged``,
        ``0.7`` for everything else; ``0.0`` for ``knowledge_gap`` which is
        a question, not a fact). Pinned rows clamp confidence to ``>= 0.9``.

        ``temporal_type`` / ``event_time`` / ``relevance_until`` are the v10
        temporal-awareness fields. ``temporal_type`` defaults to
        ``'durable'`` (the safe baseline — renders with no time suffix in
        retrieval, exactly like pre-v10 memories). ``event_time`` is the
        ISO-8601 moment the *event* refers to ("gym tonight at 8" stored
        on 2026-05-28T18:30 has ``event_time=2026-05-28T20:00``).
        ``relevance_until`` is when normal RAG retrieval should stop
        surfacing the row; the row stays in DB for archive use.

        ``provenance`` is the v30 F16 testimony-vs-inference label (see
        :data:`VALID_PROVENANCE`). ``None`` (and anything unknown) coerces
        to ``'inferred'`` — the safe default, since over-claiming testimony
        is the failure this fixes. The deliberate write paths (explicit
        ``[[remember:]]`` tags, manual UI adds, F13-confirmed corrections)
        pass ``'stated'`` explicitly.
        """
        cleaned = (content or "").strip()
        if not cleaned or len(cleaned) < 4:
            return None
        from app.core.memory.turn_evidence import check_turn_evidence
        allowed, metadata = check_turn_evidence(
            self._get_conn(), metadata, source_message_id, source_session,
        )
        if not allowed:
            return None
        admission_key = (metadata or {}).get("admission_key")
        if admission_key and self._get_conn().execute(
            "SELECT id FROM memories WHERE json_extract(metadata, '$.admission_key') = ? LIMIT 1",
            (admission_key,),
        ).fetchone() is not None:
            return None
        kind = kind.strip().lower() or "fact"
        if kind not in VALID_KINDS:
            kind = "fact"
        salience_clipped = max(0.0, min(1.0, float(salience)))
        # K76 flashbulb encoding: boost salience by the live emotional
        # charge at write time. Best-effort — a broken provider must never
        # break a memory write. Pinned rows are skipped (already special).
        if (
            self._flashbulb_enabled
            and self._flashbulb_provider is not None
            and not pinned
        ):
            try:
                from app.core.memory import flashbulb as _fb

                arousal, episode_intensity = self._flashbulb_provider()
                result = _fb.apply_flashbulb(
                    salience_clipped,
                    arousal=float(arousal),
                    episode_intensity=float(episode_intensity),
                    max_boost=self._flashbulb_max_boost,
                    arousal_weight=self._flashbulb_arousal_weight,
                    episode_weight=self._flashbulb_episode_weight,
                    arousal_neutral=self._flashbulb_arousal_neutral,
                )
                salience_clipped = result.salience
                if result.charge >= self._flashbulb_min_charge:
                    metadata = {
                        **(metadata or {}),
                        "affect_at_encoding": {
                            "arousal": round(float(arousal), 3),
                            "episode_intensity": round(
                                float(episode_intensity), 3
                            ),
                            "charge": round(result.charge, 3),
                            "boost": round(result.boost, 3),
                        },
                    }
            except Exception:
                log.debug("flashbulb salience hook failed", exc_info=True)
        # L13 self-memory affect stamping — record Aiko's live (valence,
        # arousal) on her first-person memories so the aiko affective pass
        # can aggregate a self-theme's typical tone. Best-effort.
        if (
            self._affect_provider_enabled
            and self._affect_provider is not None
            and kind in _AFFECT_STAMP_KINDS
        ):
            try:
                valence, arousal = self._affect_provider()
                metadata = {
                    **(metadata or {}),
                    "affect": {
                        "valence": round(float(valence), 3),
                        "arousal": round(float(arousal), 3),
                    },
                }
            except Exception:
                log.debug("affect stamp hook failed", exc_info=True)
        emb = np.asarray(embedding, dtype=np.float32)
        if emb.size == 0:
            return None
        # Normalize for cosine.
        norm = float(np.linalg.norm(emb))
        if norm > 0.0:
            emb = emb / norm
        tier_normalized = _normalize_tier(tier, pinned=pinned)
        if confidence is None:
            if kind == "knowledge_gap":
                confidence_value = 0.0
            elif kind in ("self_tagged", "self"):
                confidence_value = 0.85
            else:
                confidence_value = 0.7
        else:
            confidence_value = float(confidence)
        confidence_value = max(0.0, min(1.0, confidence_value))
        if pinned and confidence_value < 0.9:
            confidence_value = 0.9

        temporal_type_normalized = _coerce_temporal_type(temporal_type)
        provenance_normalized = _coerce_provenance(provenance)
        event_time_clean = (
            event_time.strip()
            if isinstance(event_time, str) and event_time.strip()
            else None
        )
        relevance_until_clean = (
            relevance_until.strip()
            if isinstance(relevance_until, str) and relevance_until.strip()
            else None
        )

        from app.core.memory.memory_integrity import compatible_memories, normalize_memory_time
        from app.core.memory.memory_origin import stamp_origin

        now = _now_iso()
        original_time = (temporal_type_normalized, event_time_clean)
        temporal_type_normalized, event_time_clean = normalize_memory_time(
            cleaned, temporal_type_normalized, event_time_clean, now,
        )
        if original_time != (temporal_type_normalized, event_time_clean):
            relevance_until_clean = derive_relevance_until(
                temporal_type_normalized, event_time=timephrase.parse_iso(event_time_clean),
                created_at=timephrase.parse_iso(now),
            )
        metadata = stamp_origin(kind, cleaned, metadata, temporal_type_normalized)
        candidate = SimpleNamespace(
            content=cleaned, kind=kind, metadata=metadata,
            provenance=provenance_normalized, temporal_type=temporal_type_normalized,
            event_time=event_time_clean,
            created_at=now, source_session=source_session, source_message_id=source_message_id,
        )

        # Dedupe pass against in-memory mirror. Pinned writes bypass dedupe
        # so user-curated moments are never silently merged into a fuzzy
        # nearby row (matters most for shared_moment).
        dup_id: int | None = None
        if not pinned and not skip_dedupe:
            written_at = timephrase.parse_iso(now)
            # Neither gate can fire below the lower of the two thresholds
            # (``_is_restatement`` returns early under ``_restate_threshold``),
            # so one matmul plus a walk of whatever cleared that floor
            # replaces a cosine call per row. Usually nothing clears it.
            floor = min(self._dedupe_threshold, self._restate_threshold)
            with self._lock:
                # Descending score rather than insertion order: where the
                # old loop merged into the first row it happened to visit,
                # this merges into the closest one.
                for mid, score in self._vectors.above(emb, floor):
                    mem = self._mirror.get(mid)
                    if mem is None:
                        continue
                    if mem.tier == "archive" and (
                        has_participants(mem) or has_participants(candidate)
                    ):
                        continue
                    if (metadata or {}).get("supporting_quote") and kind in {
                        "knowledge", "curiosity_finding",
                    }:
                        from app.core.memory.public_knowledge import KINDS, status

                        if mem.kind not in KINDS or status(mem) != "current":
                            continue
                        if any((metadata or {}).get(key) != (mem.metadata or {}).get(key)
                               for key in ("version", "region", "as_of")):
                            continue
                    opposition = classify_pair(cleaned, mem.content)
                    if opposition is not None and opposition.label != HEURISTIC_NO:
                        intended = (metadata or {}).get("admission", {}).get("supersedes_memory_id")
                        if (
                            provenance_normalized == "stated" and intended == mem.id
                            and opposition.label == "definite"
                            and (kind == "self") == (mem.kind == "self")
                        ):
                            metadata = {
                                **(metadata or {}),
                                "supersedes_memory_ids": sorted({
                                    *((metadata or {}).get("supersedes_memory_ids") or []), mem.id,
                                }),
                            }
                        continue
                    if not compatible_memories(mem, candidate):
                        continue
                    if score >= self._dedupe_threshold or self._is_restatement(
                        mem,
                        score,
                        content=cleaned,
                        kind=kind,
                        temporal_type=temporal_type_normalized,
                        written_at=written_at,
                    ):
                        if not all(participant_source_current(m, self) for m in (mem, candidate)):
                            continue
                        dup_id = mem.id
                        break
        if (dup_id is None and not pinned and not skip_dedupe
                and candidate.metadata.get("claim_fidelity")):
            from app.core.memory.notebook_evidence import quoted_notebook_id

            note_id = quoted_notebook_id(candidate, self)
            if note_id is not None and self.update(note_id, _notebook_evidence=candidate):
                return None
        if dup_id is not None and candidate.metadata.get("claim_fidelity"):
            from app.core.memory.notebook_evidence import uncited_note

            existing = self.get(dup_id)
            if existing is not None and uncited_note(existing):
                # Similarity may find a provisional note but cannot establish support.
                if self.update(dup_id, _notebook_evidence=candidate) is not None:
                    return None
                dup_id = None  # Keep the qualified observation independently.
        if dup_id is not None:
            from app.core.concepts.concept_evidence_lineage import duplicate_observation_metadata

            existing = self.get(dup_id)
            if existing is not None:
                observation_metadata = duplicate_observation_metadata(
                    existing, metadata=metadata, kind=kind,
                    provenance=provenance_normalized, source_message_id=source_message_id,
                )
                if any(existing.metadata.get(key) != value
                       for key, value in observation_metadata.items()):
                    self.update(dup_id, metadata=observation_metadata, metadata_merge=True)
            if not admission_key:
                self._touch_existing(dup_id, salience_clipped)
            return None

        # Real insert. Time/origin have already been normalized before dedupe.
        conn = self._get_conn()
        meta_json = _encode_metadata(metadata)
        pinned_int = 1 if pinned else 0
        with self._lock:
            if admission_key and conn.execute(
                "SELECT id FROM memories WHERE json_extract(metadata, '$.admission_key') = ? "
                "LIMIT 1",
                (admission_key,),
            ).fetchone():
                return None
            with conn:
                cursor = conn.execute(
                    "INSERT INTO memories ("
                    "  content, kind, salience, embedding, source_session, "
                    "  source_message_id, created_at, last_used_at, use_count, pinned, "
                    "  metadata, tier, revival_score, confidence, "
                    "  event_time, temporal_type, relevance_until, provenance"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, 0.0, ?, ?, ?, ?, ?)",
                    (
                        cleaned,
                        kind,
                        salience_clipped,
                        _encode(emb),
                        source_session,
                        source_message_id,
                        now,
                        None,
                        pinned_int,
                        meta_json,
                        tier_normalized,
                        confidence_value,
                        event_time_clean,
                        temporal_type_normalized,
                        relevance_until_clean,
                        provenance_normalized,
                    ),
                )
            new_id = int(cursor.lastrowid or 0)
            memory = Memory(
                id=new_id,
                content=cleaned,
                kind=kind,
                salience=salience_clipped,
                embedding=emb,
                source_session=source_session,
                source_message_id=source_message_id,
                created_at=now,
                last_used_at=None,
                use_count=0,
                pinned=bool(pinned),
                metadata=dict(metadata) if metadata else {},
                tier=tier_normalized,
                revival_score=0.0,
                confidence=confidence_value,
                event_time=event_time_clean,
                temporal_type=temporal_type_normalized,
                relevance_until=relevance_until_clean,
                provenance=provenance_normalized,
            )
            self._mirror[new_id] = memory
            self._by_kind.setdefault(kind, {})[new_id] = memory
            self._vectors.add(new_id, emb)
        if self._rag is not None:
            try:
                self._rag.add_memory(
                    record_id=str(new_id),
                    content=cleaned,
                    kind=kind,
                    embedding=emb,
                    salience=salience_clipped,
                    source_session=source_session,
                    source_message_id=source_message_id,
                    created_at=now,
                )
            except Exception:
                log.debug("rag add_memory failed", exc_info=True)
        # Notify add listeners (topic-graph incremental assignment). Fired
        # before the opportunistic prune so the new row is settled in both
        # the mirror and the LanceDB ANN table when the listener runs.
        if self._added_listeners:
            for listener in list(self._added_listeners):
                try:
                    listener(memory)
                except Exception:
                    log.debug(
                        "memory add listener raised for id=%s",
                        new_id,
                        exc_info=True,
                    )
        # Per-tier opportunistic prune. Cheaper to check the just-grown
        # tier than to walk every row -- and when the tier is uncapped,
        # cheaper still to skip the count: this runs on every single
        # write, so an O(n) scan here is the one place where a larger
        # corpus would slow down the turn itself.
        cap = self._tier_caps.get(tier_normalized, self._max)
        if cap is not None:
            with self._lock:
                tier_count = sum(
                    1 for m in self._mirror.values() if m.tier == tier_normalized
                )
            if tier_count > cap:
                self.prune()
        return memory

    def _is_restatement(
        self,
        mem: "Memory",
        score: float,
        *,
        content: str,
        kind: str,
        temporal_type: str,
        written_at: datetime,
    ) -> bool:
        """Is this the same thing said again a few minutes later?

        The global :attr:`_dedupe_threshold` has to stay high because it
        compares across every kind and every age, where a false merge
        silently destroys a distinct memory. That leaves a gap the
        extractor drives a truck through: the same fact restated with
        slightly different wording minutes apart lands at 0.85-0.90 and
        gets its own row, so one plan became six ("Jacob's cookies will
        arrive in a few days" / "Jacob expects his cookie order to
        arrive in a few days"). Downstream that is not merely bloat --
        every consumer keyed on memory id treats them as separate
        subjects, which is how a single plan produced three identical
        forward-curiosity questions an hour apart.

        Four conditions narrow the lower threshold to where a merge is
        safe. The kind is one the extractor writes (see
        ``_RESTATE_KINDS``). Same ``kind`` and same ``temporal_type``,
        because a plan and the past event it became are genuinely
        different rows even when they are worded almost identically. And
        written inside ``_restate_window_hours``, which is the condition
        that does the real work: measured over the live store, same-kind
        pairs inside a few hours are overwhelmingly restatements, while
        the similarly-scoring pairs a day or more apart are distinct
        facts that happen to share a frame ("allergies make breathing
        hard outdoors" and "allergies improve after rain" sit at 0.82).

        The fifth condition is a **contradiction guard**, and it is the
        one that makes the other four safe to lower a threshold behind.
        F5's conflict detector reads the ``[0.80, 0.92)`` band precisely
        because that is where a contradiction lives -- a negation flip
        barely moves an embedding, so "Jacob loves spicy food" and
        "Jacob does not like spicy food" sit *above* this gate's floor.
        Merging those keeps the older row and silently discards the
        correction, which is the worst outcome available here and the
        exact opposite of what the newer statement means. So the same
        pure-Python heuristic F5 uses adjudicates the pair, and anything
        it does not label ``no`` is left as two rows for F5 to resolve
        properly. It runs last because it is the only string-level check
        in the chain, and by this point at most a handful of rows per
        write have got past the vector, kind and window gates.
        """
        if score < self._restate_threshold or self._restate_window_hours <= 0.0:
            return False
        if kind not in _RESTATE_KINDS:
            return False
        if mem.kind != kind or mem.temporal_type != temporal_type:
            return False
        created = timephrase.parse_iso(mem.created_at)
        if created is None:
            return False
        gap_hours = abs((written_at - created).total_seconds()) / 3600.0
        if gap_hours > self._restate_window_hours:
            return False
        return classify_pair(content, mem.content).label == HEURISTIC_NO

    def _touch_existing(self, memory_id: int, candidate_salience: float) -> None:
        """Bump salience and refresh last_used_at on a deduped match."""
        conn = self._get_conn()
        now = _now_iso()
        with self._lock:
            mem = self._mirror.get(memory_id)
            if mem is None:
                return
            new_salience = max(mem.salience, candidate_salience, mem.salience + 0.05)
            new_salience = min(1.0, new_salience)
            with conn:
                conn.execute(
                    "UPDATE memories SET salience = ?, last_used_at = ? WHERE id = ?",
                    (new_salience, now, memory_id),
                )
            mem.salience = new_salience
            mem.last_used_at = now

    def mark_used(self, ids: Iterable[int]) -> None:
        ids_list = list(dict.fromkeys(int(i) for i in ids if i))
        if not ids_list:
            return
        conn = self._get_conn()
        now = _now_iso()
        placeholders = ",".join("?" * len(ids_list))
        with self._lock:
            with conn:
                conn.execute(
                    f"UPDATE memories SET last_used_at = ?, use_count = use_count + 1 "
                    f"WHERE id IN ({placeholders})",
                    (now, *ids_list),
                )
            for mid in ids_list:
                mem = self._mirror.get(mid)
                if mem is not None:
                    mem.last_used_at = now
                    mem.use_count += 1

    def mark_revived(self, ids: Iterable[int], *, delta: float) -> None:
        """Bump ``revival_score`` for memories Aiko actually cited in her reply.

        Called from ``SessionController._post_turn_inner_life`` after a
        keyword-overlap scan over the assistant's reply text vs each
        surfaced memory's content. ``delta`` is small (default 0.15) and
        the result is clamped to ``[0, 1]``. Persistent revival drives
        the decay rebate (see :meth:`decay`) and counts toward
        :class:`MemoryPromotionWorker` promotion gates.
        """
        ids_list = list(dict.fromkeys(int(i) for i in ids if i))
        if not ids_list or delta == 0:
            return
        d = float(delta)
        conn = self._get_conn()
        placeholders = ",".join("?" * len(ids_list))
        with self._lock:
            with conn:
                conn.execute(
                    f"UPDATE memories SET revival_score = "
                    f"MAX(0.0, MIN(1.0, revival_score + ?)) "
                    f"WHERE id IN ({placeholders})",
                    (d, *ids_list),
                )
            for mid in ids_list:
                mem = self._mirror.get(mid)
                if mem is not None:
                    mem.revival_score = max(0.0, min(1.0, mem.revival_score + d))

    def delete(self, memory_id: int) -> bool:
        conn = self._get_conn()
        with self._lock:
            with conn:
                cursor = conn.execute("DELETE FROM memories WHERE id = ?", (int(memory_id),))
            self._remove_from_mirror(int(memory_id))
        if self._rag is not None:
            try:
                self._rag.delete_memory(str(int(memory_id)))
            except Exception:
                log.debug("rag delete_memory failed", exc_info=True)
        deleted = cursor.rowcount > 0
        if deleted:
            self._notify_deleted(memory_id)
        return deleted

    def forget_committed(self, memory_ids: list[int]) -> None:
        """Evict the memory mirror after a committed conversation erasure."""
        with self._lock:
            for mid in memory_ids:
                self._remove_from_mirror(mid)
        for mid in memory_ids:
            self._notify_deleted(mid)

    def _notify_deleted(self, memory_id: int) -> None:
        if self._delete_listeners:
            for listener in list(self._delete_listeners):
                try:
                    listener(int(memory_id))
                except Exception:
                    log.debug(
                        "memory delete listener raised for id=%s",
                        memory_id,
                        exc_info=True,
                    )

    def _remove_kind_entry(self, memory: Memory) -> None:
        bucket = self._by_kind[memory.kind]
        del bucket[memory.id]
        if not bucket:
            del self._by_kind[memory.kind]

    def _remove_from_mirror(self, memory_id: int) -> None:
        memory = self._mirror.pop(memory_id, None)
        if memory is not None:
            self._remove_kind_entry(memory)
        self._vectors.remove(memory_id)

    _UNSET: object = object()

    def update(
        self,
        memory_id: int,
        *,
        expected_claim_revision: str = "",
        expected_question_revision: str = "",
        content: str | None = None,
        kind: str | None = None,
        salience: float | None = None,
        embedding: np.ndarray | None = None,
        metadata: dict[str, Any] | None = None,
        metadata_merge: bool = False,
        tier: str | None = None,
        revival_score: float | None = None,
        confidence: float | None = None,
        provenance: str | None = None,
        event_time: object | None = _UNSET,
        temporal_type: str | None = None,
        relevance_until: object | None = _UNSET,
        _notebook_evidence: Any = None,
    ) -> Memory | None:
        """Patch one or more fields on an existing memory.

        Pass ``embedding`` alongside ``content`` to refresh the vector index;
        callers that change content without supplying an embedding silently
        keep the stale vector (used by tests). The LanceDB mirror is upserted
        whenever any field changes so retrieval stays in sync.

        ``metadata`` replaces the whole JSON bag by default. Pass
        ``metadata_merge=True`` to shallow-merge instead — used by the
        anniversary path to stamp ``last_anniversaried_at`` without losing
        the original ``vibe`` / ``when`` / ``what`` fields.

        ``tier`` may be ``"scratchpad"`` / ``"long_term"`` / ``"archive"``.
        Pinned rows are coerced back to ``"long_term"`` regardless of the
        requested tier. ``revival_score`` is clamped to ``[0, 1]``.

        ``temporal_type`` / ``event_time`` / ``relevance_until`` are the v10
        temporal-awareness fields (see :data:`VALID_TEMPORAL_TYPES`).
        ``event_time`` and ``relevance_until`` use a sentinel default
        (``_UNSET``) so callers can explicitly clear them with ``None``
        without conflating "leave as-is" and "set to NULL".

        Returns the updated :class:`Memory` snapshot, or ``None`` if the row
        doesn't exist.
        """
        with self._lock:
            mem = self._mirror.get(int(memory_id))
            if mem is None:
                return None

            source_id = mem.source_message_id
            if _notebook_evidence is not None:
                from app.core.memory.notebook_evidence import recovered_evidence

                metadata = recovered_evidence(mem, _notebook_evidence, self._get_conn())
                if metadata is None:
                    return None
                source_id = _notebook_evidence.source_message_id
                metadata_merge = True
            if expected_question_revision:
                from app.core.memory.research_evidence import question_revision

                if question_revision(mem) != expected_question_revision:
                    return None
            if expected_claim_revision:
                from app.core.memory.fact_check_queue import claim_revision

                if claim_revision(mem) != expected_claim_revision:
                    return None
                if metadata and "memory_repair" in metadata:
                    from app.core.memory.observation_receipts import receipt_sources_current

                    if not receipt_sources_current(metadata["memory_repair"], self):
                        return None
            new_content = mem.content
            if content is not None:
                cleaned = str(content).strip()
                if len(cleaned) < 4:
                    return None
                new_content = cleaned

            new_kind = mem.kind
            if kind is not None:
                requested = str(kind).strip().lower() or "fact"
                new_kind = requested if requested in VALID_KINDS else "fact"

            new_salience = mem.salience
            if salience is not None:
                new_salience = max(0.0, min(1.0, float(salience)))

            new_embedding = mem.embedding
            if embedding is not None:
                emb = np.asarray(embedding, dtype=np.float32)
                if emb.size > 0:
                    norm = float(np.linalg.norm(emb))
                    if norm > 0.0:
                        emb = emb / norm
                    new_embedding = emb

            new_metadata = dict(mem.metadata) if mem.metadata else {}
            metadata_changed = False
            if metadata is not None:
                if metadata_merge:
                    new_metadata = {**new_metadata, **dict(metadata)}
                else:
                    new_metadata = dict(metadata)
                metadata_changed = True

            new_tier = mem.tier
            if tier is not None:
                new_tier = _normalize_tier(tier, pinned=mem.pinned)
            elif mem.pinned and new_tier != "long_term":
                # Defensive: a pinned row should never be sitting in a
                # non-long_term tier. Coerce on any update touching the row.
                new_tier = "long_term"

            new_revival = mem.revival_score
            if revival_score is not None:
                new_revival = max(0.0, min(1.0, float(revival_score)))

            new_confidence = mem.confidence
            if confidence is not None:
                new_confidence = max(0.0, min(1.0, float(confidence)))
                if mem.pinned and new_confidence < 0.9:
                    new_confidence = 0.9

            new_event_time = mem.event_time
            if event_time is not self._UNSET:
                if event_time is None:
                    new_event_time = None
                elif isinstance(event_time, str) and event_time.strip():
                    new_event_time = event_time.strip()
                else:
                    new_event_time = None

            new_temporal_type = mem.temporal_type
            if temporal_type is not None:
                new_temporal_type = _coerce_temporal_type(temporal_type)

            new_relevance_until = mem.relevance_until
            if relevance_until is not self._UNSET:
                if relevance_until is None:
                    new_relevance_until = None
                elif isinstance(relevance_until, str) and relevance_until.strip():
                    new_relevance_until = relevance_until.strip()
                else:
                    new_relevance_until = None

            from app.core.memory.memory_integrity import normalize_memory_time, rewrite_metadata

            content_changed = new_content != mem.content
            new_provenance = ("inferred" if content_changed else mem.provenance)
            if provenance is not None:
                new_provenance = _coerce_provenance(provenance)
            if content_changed:
                new_metadata = rewrite_metadata(mem, new_metadata, at=_now_iso(),
                                                curated=provenance == "stated")
                metadata_changed = True
            if content_changed or temporal_type is not None or event_time is not self._UNSET:
                previous_time = (new_temporal_type, new_event_time)
                new_temporal_type, new_event_time = normalize_memory_time(
                    new_content, new_temporal_type, new_event_time, _now_iso(),
                )
                time_changed = ((new_temporal_type, new_event_time)
                                != (mem.temporal_type, mem.event_time))
                if (previous_time != (new_temporal_type, new_event_time)
                        or (relevance_until is self._UNSET and time_changed)):
                    new_relevance_until = derive_relevance_until(
                        new_temporal_type, event_time=timephrase.parse_iso(new_event_time),
                        created_at=timephrase.utcnow(),
                    )

            conn = self._get_conn()
            with conn:
                conn.execute(
                    "UPDATE memories SET content = ?, kind = ?, salience = ?, embedding = ?, "
                    "metadata = ?, tier = ?, revival_score = ?, confidence = ?, "
                    "event_time = ?, temporal_type = ?, relevance_until = ?, provenance = ?, "
                    "source_message_id = ? "
                    "WHERE id = ?",
                    (
                        new_content,
                        new_kind,
                        float(new_salience),
                        _encode(new_embedding),
                        _encode_metadata(new_metadata),
                        new_tier,
                        float(new_revival),
                        float(new_confidence),
                        new_event_time,
                        new_temporal_type,
                        new_relevance_until,
                        new_provenance,
                        source_id,
                        int(memory_id),
                    ),
                )

            mem.source_message_id = source_id
            mem.content = new_content
            if mem.kind != new_kind:
                self._remove_kind_entry(mem)
                bucket = self._by_kind.setdefault(new_kind, {})
                bucket[mem.id] = mem
                # Keep ascending memory order when an older row changes kind.
                self._by_kind[new_kind] = dict(sorted(bucket.items()))
                mem.kind = new_kind
            mem.salience = new_salience
            mem.embedding = new_embedding
            # Unconditional: overwriting one row costs a dim-length copy,
            # which is cheaper than working out whether it changed.
            self._vectors.add(int(memory_id), new_embedding)
            if metadata_changed:
                mem.metadata = new_metadata
            mem.tier = new_tier
            mem.revival_score = new_revival
            mem.confidence = new_confidence
            mem.provenance = new_provenance
            mem.event_time = new_event_time
            mem.temporal_type = new_temporal_type
            mem.relevance_until = new_relevance_until
            updated = mem

        if self._rag is not None:
            try:
                # ``add_memory`` upserts on id; safe to call for plain
                # field changes too.
                self._rag.add_memory(
                    record_id=str(int(memory_id)),
                    content=updated.content,
                    kind=updated.kind,
                    embedding=updated.embedding,
                    salience=updated.salience,
                    source_session=updated.source_session,
                    source_message_id=updated.source_message_id,
                    created_at=updated.created_at,
                )
            except Exception:
                log.debug("rag update mirror failed", exc_info=True)
        for listener in list(self._updated_listeners):
            try:
                listener(updated)
            except Exception:
                log.debug("memory update listener raised for id=%s", memory_id, exc_info=True)
        return updated

    def reclassify(
        self,
        memory_id: int,
        *,
        temporal_type: str,
        event_time: object | None = _UNSET,
        relevance_until: object | None = _UNSET,
    ) -> Memory | None:
        """Flip the v10 temporal classification of a memory in-place.

        Use only when source meaning supports the new classification.
        Elapsed time alone never authorizes converting an intention to an event.

        Pass ``event_time=None`` / ``relevance_until=None`` explicitly to
        clear those columns; omit the arg (sentinel) to leave them as-is.
        Returns the updated :class:`Memory` snapshot, or ``None`` if the
        row doesn't exist.
        """
        return self.update(
            memory_id,
            temporal_type=temporal_type,
            event_time=event_time,
            relevance_until=relevance_until,
        )

    def set_pinned(self, memory_id: int, pinned: bool) -> Memory | None:
        """Pin or unpin a memory.

        Pinning nudges ``salience`` up to ``1.0`` so a future un-pin does not
        snap back to a stale low value. It also coerces the row's ``tier``
        to ``long_term`` so the row can never sit in ``scratchpad`` or
        ``archive`` while pinned. Un-pinning leaves the existing salience
        and tier intact -- decay + the promotion worker will manage them
        from there.
        """
        with self._lock:
            mem = self._mirror.get(int(memory_id))
            if mem is None:
                return None
            new_pinned = 1 if pinned else 0
            new_salience = mem.salience
            new_tier = mem.tier
            new_confidence = mem.confidence
            if pinned:
                new_salience = max(new_salience, 1.0)
                new_tier = "long_term"
                new_confidence = max(new_confidence, 0.9)
            conn = self._get_conn()
            with conn:
                conn.execute(
                    "UPDATE memories SET pinned = ?, salience = ?, tier = ?, confidence = ? "
                    "WHERE id = ?",
                    (
                        new_pinned,
                        float(new_salience),
                        new_tier,
                        float(new_confidence),
                        int(memory_id),
                    ),
                )
            mem.pinned = bool(pinned)
            mem.salience = new_salience
            mem.tier = new_tier
            mem.confidence = new_confidence
            updated = mem
        if self._rag is not None and pinned:
            # Mirror the salience bump so retrieval scoring matches what
            # the SQLite store believes.
            try:
                self._rag.add_memory(
                    record_id=str(int(memory_id)),
                    content=updated.content,
                    kind=updated.kind,
                    embedding=updated.embedding,
                    salience=updated.salience,
                    source_session=updated.source_session,
                    source_message_id=updated.source_message_id,
                    created_at=updated.created_at,
                )
            except Exception:
                log.debug("rag pin mirror failed", exc_info=True)
        return updated

    def get(self, memory_id: int) -> Memory | None:
        with self._lock:
            return self._mirror.get(int(memory_id))

    def get_many(self, memory_ids: Iterable[int]) -> dict[int, Memory]:
        """Batch variant of :meth:`get`: one lock acquisition, ``{id: Memory}``.

        The RAG hot loop (:meth:`RagRetriever.retrieve`) calls this once per
        turn instead of one locked ``get`` per Lance hit (P4). Ids that don't
        resolve (missing / non-integer) are simply absent from the result.
        """
        out: dict[int, Memory] = {}
        with self._lock:
            for raw in memory_ids:
                try:
                    mid = int(raw)
                except (TypeError, ValueError):
                    continue
                mem = self._mirror.get(mid)
                if mem is not None:
                    out[mid] = mem
        return out

    # ── Schema v10 temporal-awareness helpers ────────────────────────

    def list_by_temporal_type(
        self,
        temporal_type: str,
        *,
        event_time_before: str | None = None,
        relevance_until_before: str | None = None,
        limit: int | None = None,
    ) -> list[Memory]:
        """Filtered scan over the in-memory mirror by v10 temporal columns.

        Used by :class:`MemoryDecayWorker` for the reclassification
        passes (future_plan -> past_event when ``event_time`` slips
        into the past; past_event -> archive when ``relevance_until``
        passes) and by :class:`FollowUpWorker` to find due plans.

        ``event_time_before`` / ``relevance_until_before`` are ISO-8601
        strings; rows whose corresponding column is missing or sorts
        AFTER the threshold are skipped. Lexical comparison on ISO-8601
        is correct as long as the strings are properly formatted (which
        the writer paths guarantee).
        """
        normalized = _coerce_temporal_type(temporal_type)
        with self._lock:
            mirror_snapshot = list(self._mirror.values())
        out: list[Memory] = []
        for mem in mirror_snapshot:
            if mem.temporal_type != normalized:
                continue
            if event_time_before is not None:
                et = mem.event_time
                if not et or et >= event_time_before:
                    continue
            if relevance_until_before is not None:
                ru = mem.relevance_until
                if not ru or ru >= relevance_until_before:
                    continue
            out.append(mem)
            if limit is not None and len(out) >= int(limit):
                break
        return out

    def decay(
        self,
        by: float | None = None,
        *,
        now: datetime | None = None,
        elapsed_days: float | None = None,
        decay_rates: dict[str, float] | None = None,
        revival_coefficient: float = 0.05,
        revival_decay_per_day: float = 0.02,
        max_catchup_days: float = 30.0,
    ) -> dict[str, float]:
        """Apply wall-clock-driven decay, tier-aware with a revival rebate.

        Default per-tier rates (per day): ``scratchpad=0.05``,
        ``long_term=0.02``, ``archive=0.0``. Pass ``decay_rates`` to
        override individual tiers from settings.

        The actual decay magnitude is ``rate * elapsed_days``. By default
        ``elapsed_days`` is computed from the persisted
        ``memory.last_decay_run_at`` anchor in :class:`ChatDatabase`'s
        ``kv_meta`` table, so running once an hour applies 1/24 of a
        day; coming back online after 3 days produces 3 days' worth
        (clamped to ``max_catchup_days`` so a long absence doesn't zero
        everything). Pass ``elapsed_days`` explicitly for tests.

        Each row gets a small *revival rebate* before decay applies:
        ``salience' = clamp(salience + revival_coefficient * elapsed_days *
        revival_score - rate * elapsed_days, 0, 1)``. ``revival_score``
        itself decays at ``revival_decay_per_day`` so old revivals fade.

        Pinned rows are skipped (their salience stays at 1.0).

        Legacy positional ``by``: when set, applies that flat rate to
        every tier (preserves the old daily-loop semantics for callers
        that still pass ``decay(by=0.02)``). When ``by`` is provided,
        ``elapsed_days`` defaults to 1.0 (one day) to match the old
        contract.
        """
        now_dt = now or timephrase.utcnow()

        # Resolve effective per-tier rates first so the legacy ``by`` arg
        # can map onto them cleanly.
        rates = {"scratchpad": 0.05, "long_term": 0.02, "archive": 0.0}
        if decay_rates:
            for tier, rate in decay_rates.items():
                tier_norm = str(tier).strip().lower()
                if tier_norm in rates:
                    rates[tier_norm] = max(0.0, float(rate))
        legacy_by = by is not None
        if legacy_by:
            flat = max(0.0, float(by))
            rates = {t: flat for t in rates}
            # Legacy callers expect one tick = one day's worth.
            if elapsed_days is None:
                elapsed_days = 1.0

        conn = self._get_conn()
        with self._lock:
            if elapsed_days is None:
                last_dt = self._read_last_decay_run_at(conn)
                elapsed_days = 0.0 if last_dt is None else min(
                    float(max_catchup_days),
                    max(0.0, (now_dt - last_dt).total_seconds()) / 86_400.0,
                )
            elapsed = float(elapsed_days)
            with conn:
                if elapsed <= 0:
                    self._write_last_decay_run_at(conn, now_dt)
                    return {"elapsed_days": elapsed, "applied": False}

                # The rebate uses the old revival score. Fade it only after
                # updating salience for every tier.
                rebate = float(revival_coefficient) * elapsed
                for tier, rate in rates.items():
                    decay_amount = rate * elapsed
                    if decay_amount <= 0.0 and rebate <= 0.0:
                        continue
                    conn.execute(
                        "UPDATE memories SET salience = "
                        "MAX(0.0, MIN(1.0, salience + ? * revival_score - ?)) "
                        "WHERE tier = ? AND pinned = 0",
                        (rebate, decay_amount, tier),
                    )
                revival_delta = float(revival_decay_per_day) * elapsed
                if revival_delta > 0:
                    conn.execute(
                        "UPDATE memories SET revival_score = "
                        "MAX(0.0, revival_score - ?) WHERE pinned = 0",
                        (revival_delta,),
                    )
                updated = conn.execute(
                    "SELECT id, salience, revival_score FROM memories WHERE pinned = 0"
                ).fetchall()
                self._write_last_decay_run_at(conn, now_dt)

            # Publish only committed scalar changes. Keep the same memory
            # objects, embeddings and indexes as before the sweep.
            for mid, salience, revival in updated:
                mem = self._mirror.get(mid)
                if mem is not None:
                    mem.salience = float(salience)
                    mem.revival_score = max(0.0, min(1.0, float(revival or 0.0)))
        return {"elapsed_days": elapsed, "applied": True}

    _KV_LAST_DECAY = "memory.last_decay_run_at"

    def _read_last_decay_run_at(self, conn: sqlite3.Connection) -> datetime | None:
        try:
            row = conn.execute(
                "SELECT value FROM kv_meta WHERE key = ?",
                (self._KV_LAST_DECAY,),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
        if row is None:
            return None
        try:
            return datetime.fromisoformat(str(row[0]))
        except (TypeError, ValueError):
            return None

    def _write_last_decay_run_at(self, conn: sqlite3.Connection, when: datetime) -> None:
        try:
            conn.execute(
                "INSERT INTO kv_meta (key, value, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (self._KV_LAST_DECAY, when.isoformat(), when.isoformat()),
            )
        except sqlite3.OperationalError as exc:
            if "no such table: kv_meta" not in str(exc):
                raise
            # kv_meta missing means a pre-v8 schema; fail silently --
            # the next ChatDatabase init will create the table.
            log.debug("kv_meta unavailable; skipped decay anchor", exc_info=True)

    def prune(self) -> int:
        """Delete the lowest-priority memories per-tier until each tier fits.

        Each tier has its own cap (see :meth:`set_tier_caps`). Within a
        tier, victims are ranked by ``salience + 0.05 * min(use_count, 20)
        + 0.1 * revival_score`` -- lowest scores die first. Pinned rows
        are never selected (and pinned rows always live in ``long_term``
        anyway). Returns total victims across all tiers.

        A tier whose cap is ``None`` is never pruned, and when every
        tier is uncapped this returns 0 without touching the mirror.
        """
        if all(self._tier_caps.get(t, self._max) is None for t in VALID_TIERS):
            return 0
        total_victims = 0
        for tier in VALID_TIERS:
            cap = self._tier_caps.get(tier, self._max)
            if cap is None:
                continue
            with self._lock:
                tier_rows = [m for m in self._mirror.values() if m.tier == tier and not m.pinned]
                if len(tier_rows) <= cap:
                    continue
                tier_rows.sort(
                    key=lambda m: (
                        m.salience
                        + 0.05 * min(m.use_count, 20)
                        + 0.1 * m.revival_score
                    ),
                )
                excess = len(tier_rows) - cap
                victims = [m.id for m in tier_rows[:excess]]
                conn = self._get_conn()
                placeholders = ",".join("?" * len(victims))
                with conn:
                    conn.execute(f"DELETE FROM memories WHERE id IN ({placeholders})", victims)
                for mid in victims:
                    self._remove_from_mirror(mid)
            if self._rag is not None:
                for mid in victims:
                    try:
                        self._rag.delete_memory(str(mid))
                    except Exception:
                        log.debug("rag delete during prune failed", exc_info=True)
            total_victims += len(victims)
            log.info(
                "pruned %d low-priority memories in tier=%s", len(victims), tier,
            )
        return total_victims

    # ── reads ─────────────────────────────────────────────────────────────

    def search(
        self,
        query_embedding: np.ndarray,
        *,
        top_k: int = 6,
        min_score: float = 0.4,
    ) -> list[SearchHit]:
        """Return the top-k memories by cosine similarity. Empty if store is empty."""
        with self._lock:
            ids, raw = self._vectors.scores(query_embedding)
            if ids.size == 0:
                return []
            # Threshold on the raw cosine, exactly as the per-row loop
            # this replaces did, so the salience boost can reorder the
            # survivors but never admit a row that did not qualify.
            keep = np.flatnonzero(raw >= float(min_score))
            if keep.size == 0:
                return []
            scored: list[SearchHit] = []
            for i in keep:
                mem = self._mirror.get(int(ids[i]))
                if mem is None:
                    continue
                # Light salience boost so two similar memories prefer the
                # more salient one.
                scored.append(
                    SearchHit(
                        memory=mem,
                        score=float(raw[i]) + 0.05 * (mem.salience - 0.5),
                    )
                )
        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[: max(1, int(top_k))]

    def list_recent(
        self,
        limit: int = 50,
        *,
        offset: int = 0,
        kind: str | None = None,
        tier: str | None = None,
        q: str | None = None,
        pinned_first: bool = True,
    ) -> list[Memory]:
        mems = self._kind_snapshot(kind)
        # Tier filter must run BEFORE the offset/limit slice so pagination
        # matches ``count_memories(tier=...)`` — otherwise a tier filter
        # applied to an already-paginated page only catches the rows of
        # that tier that happen to fall in the current window (archive
        # rows sort to the bottom, so the first page showed ~none).
        if tier:
            tier_norm = tier.strip().lower()
            mems = [m for m in mems if m.tier == tier_norm]
        mems = _apply_text_query(mems, q)
        if pinned_first:
            # The editor shows curated rows first regardless of creation date.
            mems.sort(key=lambda m: m.created_at, reverse=True)
            mems.sort(key=lambda m: (0 if m.pinned else 1))
        else:
            # Preserve insertion order on ties in newest-first extraction windows.
            mems.sort(key=lambda m: (m.created_at, m.id), reverse=True)
        start = max(0, int(offset))
        stop = start + max(1, int(limit))
        return mems[start:stop]

    def list_top(
        self,
        limit: int = 50,
        *,
        offset: int = 0,
        kind: str | None = None,
        tier: str | None = None,
        q: str | None = None,
    ) -> list[Memory]:
        mems = self._kind_snapshot(kind)
        # See ``list_recent``: filter tier before the slice so pagination
        # is consistent with ``count_memories``.
        if tier:
            tier_norm = tier.strip().lower()
            mems = [m for m in mems if m.tier == tier_norm]
        mems = _apply_text_query(mems, q)
        mems.sort(
            key=lambda m: (
                0 if m.pinned else 1,
                -m.salience,
                -m.use_count,
            ),
        )
        start = max(0, int(offset))
        stop = start + max(1, int(limit))
        return mems[start:stop]

    def _kind_snapshot(self, kind: str | None) -> list[Memory]:
        kind_norm = (kind or "").strip().lower()
        with self._lock:
            rows = self._by_kind.get(kind_norm, {}) if kind_norm else self._mirror
            return list(rows.values())

    def iter_by_kind(self, kind: str) -> list[Memory]:
        """Snapshot of memories of one kind, in memory ID order."""
        kind_norm = (kind or "").strip().lower()
        return self._kind_snapshot(kind_norm) if kind_norm else []

    def iter_by_kinds(self, kinds: Iterable[str]) -> list[Memory]:
        """Snapshot of the requested kinds, in memory ID order."""
        kind_set = {k.strip().lower() for k in kinds if k and k.strip()}
        if len(kind_set) == 1:
            return self._kind_snapshot(kind_set.pop())
        with self._lock:
            mems = [mem for kind in kind_set for mem in self._by_kind.get(kind, {}).values()]
        mems.sort(key=attrgetter("id"))
        return mems

    def iter_by_tier(self, tier: str) -> list[Memory]:
        """Snapshot of all memories in a given tier. Cheap (mirror walk).

        Used by :class:`MemoryPromotionWorker` to scan each tier on its
        own schedule (promote/delete scratchpad, demote long_term, etc.).
        """
        tier_norm = (tier or "").strip().lower()
        if tier_norm not in VALID_TIERS:
            return []
        with self._lock:
            return [m for m in self._mirror.values() if m.tier == tier_norm]

    def count_memories(
        self,
        kind: str | None = None,
        *,
        tier: str | None = None,
        q: str | None = None,
    ) -> int:
        """Rows matching the filters. Must accept every filter the list
        methods do, or the pager lies: ``total`` drives the page count, so
        a filter the count ignores produces pages that render empty.
        """
        with self._lock:
            rows = self._by_kind.get(kind.strip().lower(), {}) if kind else self._mirror
            if not tier and not q:
                return len(rows)
            mems = list(rows.values())
        if tier:
            tier_norm = tier.strip().lower()
            mems = [m for m in mems if m.tier == tier_norm]
        mems = _apply_text_query(mems, q)
        return len(mems)

    def count_by_tier(self) -> dict[str, int]:
        """Return ``{tier: count}`` covering every tier (zeros included).

        Feeds the "scratchpad N | long_term M | archive K" header on the
        Memory tab and the ``/api/memories/counts`` endpoint.
        """
        counts: dict[str, int] = {t: 0 for t in VALID_TIERS}
        with self._lock:
            for mem in self._mirror.values():
                if mem.tier in counts:
                    counts[mem.tier] += 1
                else:
                    counts.setdefault("long_term", 0)
                    counts["long_term"] += 1
        counts["total"] = sum(counts[t] for t in VALID_TIERS)
        return counts

    def count(self) -> int:
        with self._lock:
            return len(self._mirror)

    def earliest_created_at(self) -> str | None:
        """ISO timestamp of the oldest memory (``None`` when empty).

        A cheap "how much history exists" signal for cold-start gates
        (L21). Scans the in-process mirror, so it costs O(n) but only
        gets called on slow idle paths, never the per-turn hot path.
        """
        with self._lock:
            if not self._mirror:
                return None
            return min(
                (m.created_at for m in self._mirror.values() if m.created_at),
                default=None,
            )
