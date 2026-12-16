"""Lightweight topic graph over the existing memory embeddings (K9).

Two consumers want a "where do these memories cluster, and how close
is *this* candidate to anything we've already discussed?" view:

- :class:`app.core.proactive.curiosity_seed_worker.CuriositySeedWorker` uses
  :meth:`is_close_to_any_cluster` as the "we've already covered that"
  filter when an LLM proposes new topics. Without this filter the
  worker would happily re-mine ground we've been on for weeks.
- The Memory tab UI panel surfaces a flat-list cluster view so the
  user can see what Aiko sees (and so a human can spot when a topic
  family has drifted into a single dense knot).

The graph is **not** persisted. It rebuilds in milliseconds from
:attr:`MemoryStore._mirror` (every :class:`Memory` already carries a
unit-norm ``embedding: np.ndarray``); persistence would only add
cache-coherence complexity without saving real wall time.

Clustering is a two-stage pipeline. First an **adaptive mutual-k-NN**
graph is built (see :func:`_cluster_memories_adaptive`): an undirected,
similarity-weighted edge between two memories only forms when each is in
the *other's* top-``k`` nearest neighbours, so a promiscuous "bridge"
memory (whose own top-``k`` slots are consumed by whichever family it is
closest to) cannot stitch two dense families together. ``k`` scales with
the corpus size (``~log2(n)+1``) so there is no global similarity
threshold to hand-tune; a conservative absolute ``floor`` only guards
against spurious links in sparse corners.

Second, that graph is partitioned by **Louvain community detection**
(see :func:`_partition_graph`) rather than plain connected components.
This matters because mutual-k-NN only stops *bridge chaining* -- it does
nothing when the entire corpus is densely + uniformly similar (e.g. a
single-person memory store where everything is loosely related to the
same life). In that regime there is always a chain of mutual edges
through the dense core, so connected components collapses the whole thing
into one giant blob. Modularity-based community detection finds
densely-internal sub-communities *within* a connected graph -- i.e. the
actual topics -- which connectivity alone cannot. The Louvain
``resolution`` (granularity) is auto-calibrated, never hand-tuned: a
corpus-size base is escalated while any single community still dominates
the graph, so the "one huge cluster" symptom self-corrects regardless of
how tightly the user's embeddings happen to pack. Connected components
remains the fallback when networkx is unavailable. This whole pipeline is
intentionally separate from the consolidator's merge clustering so the
two thresholds can evolve independently.

Cache invalidation is keyed on ``(mirror_size, last_modified_token)``
where the token is just the maximum ``id`` currently in the mirror
plus the highest ``last_used_at`` seen. New writes flip the size,
deletes flip the size, and updates flip ``last_used_at``. That misses
in-place embedding edits without an ``last_used_at`` bump, but the
graph is purely advisory -- a stale read is at most one tick wrong
and the next memory write fixes it.
"""
from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

import numpy as np
from app.core.conversation.topic_memory_policy import NON_CLUSTERING_KINDS, topic_member_eligible
from app.core.conversation.topic_evidence import topic_evidence_profile
from app.core.conversation.topic_graph_updates import TopicGraphUpdatesMixin
from app.core.infra import timephrase

try:  # networkx ships louvain_communities since 3.0; stay defensive anyway.
    import networkx as _nx
    from networkx.algorithms.community import (
        louvain_communities as _louvain_communities,
    )

    _HAS_NX = True
except Exception:  # pragma: no cover - networkx is a declared dep
    _nx = None  # type: ignore[assignment]
    _louvain_communities = None  # type: ignore[assignment]
    _HAS_NX = False

if TYPE_CHECKING:
    from app.core.conversation.topic_cluster_store import TopicClusterStore
    from app.core.memory.memory_store import Memory, MemoryStore


log = logging.getLogger("app.topic_graph")


# Defaults so the class is constructible without a settings stub
# (used by tests + by the in-process default boot path before
# settings are read). ``_DEFAULT_SIMILARITY`` is now the *edge floor*
# for the adaptive mutual-k-NN clusterer, not a single-link threshold:
# the floor only suppresses spurious links in sparse corners; the
# top-``k`` mutual-neighbour requirement does the real structural work.
_DEFAULT_SIMILARITY: float = 0.55
_DEFAULT_MIN_CLUSTER_SIZE: int = 3
_DEFAULT_FILTER_THRESHOLD: float = 0.65

# F10i: memory kinds that count as *learned facts* about a topic (as
# opposed to incidental conversational rows). ``knowledge`` rows come
# from F9 enrichment, ``curiosity_finding`` from the G3 curiosity worker;
# both represent something Aiko has actually studied. Used by
# ``cluster_knowledge_stats`` to score per-topic confidence.
_LEARNED_KINDS: frozenset[str] = frozenset({"knowledge", "curiosity_finding"})

# F10g: memory kinds that are *derived artifacts* of the graph itself and
# must never feed back into clustering. A ``topic_digest`` is a worker-LLM
# summary of a cluster's members; if it were clustered it would inflate
# the cluster, could become its own representative, and the digest worker
# would end up summarising its own prior output (a feedback loop). The
# mirror-read chokepoints (``_snapshot_mirror`` / ``_ensure_cached``) and
# the incremental ``on_memory_added`` path all skip these kinds.
_NON_CLUSTERING_KINDS = NON_CLUSTERING_KINDS


def _days_since(iso_ts: str, now: datetime) -> float | None:
    """Days from ``now`` back to ``iso_ts`` (UTC ISO-8601), or ``None``.

    Returns ``None`` for empty / unparseable input. Negative deltas (clock
    skew / a future-dated touch) clamp to ``0.0``. Used by
    :meth:`TopicGraph.cluster_activity` to express per-cluster recency.
    """
    if not iso_ts:
        return None
    text = iso_ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = (now - dt).total_seconds() / 86400.0
    return max(0.0, delta)

# Upper bound on the per-node neighbour fan-out. Keeps the mutual-k-NN
# graph sparse on large corpora even though ``k`` grows with ``log2(n)``.
_K_MAX: int = 12
# Soft cap on the number of nodes fed into the O(n^2) similarity matrix.
# Above this we cluster only the most salient / most-used memories (the
# rest still feed the flat ``all_vectors`` path used by ``best_match`` /
# ``is_close_to_any_cluster``, which is a cheap per-query mat-vec).
_MAX_CLUSTER_NODES: int = 3000

# At or above this corpus size the batch rebuild routes through LanceDB
# ANN (``_cluster_memories_ann``) instead of the dense in-memory matrix,
# so the O(n^2) allocation never happens on a large / uncapped corpus.
_ANN_REBUILD_THRESHOLD: int = 2000


def _adaptive_k(n: int) -> int:
    """Neighbour fan-out for an ``n``-node corpus.

    Grows logarithmically (``round(log2(n)) + 1``) and is clamped to
    ``[2, _K_MAX]`` so a 100-memory corpus uses ~8 neighbours and a
    10k-memory corpus is capped at ``_K_MAX``. Tiny corpora (``n <= 3``)
    fall back to "everyone is a neighbour" so the floor + min-size gates
    are the only filter.
    """
    if n <= 3:
        return max(1, n - 1)
    return max(2, min(_K_MAX, int(round(math.log2(n))) + 1))


# ── Louvain community detection ────────────────────────────────────────
# Connected components on the mutual-k-NN graph still collapses a densely
# + uniformly similar corpus into one giant component (there is always a
# chain of mutual edges through the dense core). Louvain partitions that
# blob by modularity -- dense-inside / sparse-between -- into the actual
# topics. The resolution is auto-calibrated, never hand-tuned: a
# corpus-size base (``_adaptive_resolution``) is escalated while any
# single community still dominates the graph, so the "one huge cluster"
# symptom self-corrects regardless of how tightly the embeddings pack.
_LOUVAIN_SEED: int = 42
# Keep escalating resolution while the largest community holds more than
# this fraction of the graph's nodes (and more than the absolute floor).
_LOUVAIN_DOMINANCE: float = 0.35
_LOUVAIN_MIN_SPLIT_NODES: int = 15
_LOUVAIN_RESOLUTION_STEP: float = 1.5
_LOUVAIN_RESOLUTION_CAP: float = 8.0
_LOUVAIN_MAX_ESCALATIONS: int = 6


def _adaptive_resolution(n: int) -> float:
    """Base Louvain resolution for an ``n``-node corpus (pre-escalation).

    Grows gently with ``log10(n)`` so a larger corpus starts a touch more
    fragmented; the dominance-escalation loop in :func:`_partition_graph`
    does the real adaptive work, so this only needs to be a sane floor.
    """
    if n <= 10:
        return 1.0
    return float(min(2.5, 0.7 + 0.3 * math.log10(n)))


def _connected_components(
    n: int, edges: "list[tuple[int, int, float]]",
) -> list[list[int]]:
    """Union-find connected components -- the networkx-less fallback."""
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j, _w in edges:
        ra, rb = find(i), find(j)
        if ra != rb:
            parent[ra] = rb
    groups: dict[int, list[int]] = {}
    for idx in range(n):
        groups.setdefault(find(idx), []).append(idx)
    return list(groups.values())


def _partition_graph(
    n: int,
    edges: "list[tuple[int, int, float]]",
    *,
    meta: dict | None = None,
) -> list[list[int]]:
    """Partition a weighted mutual-k-NN graph into communities.

    Prefers Louvain modularity (dense-inside / sparse-between) over plain
    connected components so a single densely-connected blob is split into
    its constituent topics. The resolution is auto-escalated while the
    largest community still dominates the graph (more than
    ``_LOUVAIN_DOMINANCE`` of the nodes), which is the self-calibrating
    "no manual threshold" behaviour. Falls back to connected components
    when networkx is missing or Louvain raises. Returns node-index
    communities, unfiltered by size. ``meta`` (when supplied) is populated
    with the ``algorithm`` used and the final ``resolution``.
    """
    if n <= 0:
        return []
    if not edges or not _HAS_NX:
        if meta is not None:
            meta["algorithm"] = "mutual_knn"
            meta["resolution"] = 0.0
        return _connected_components(n, edges) if edges else [[i] for i in range(n)]

    graph = _nx.Graph()
    graph.add_nodes_from(range(n))
    for i, j, w in edges:
        # Modularity wants positive weights; clamp tiny / negative noise.
        graph.add_edge(i, j, weight=max(1e-6, float(w)))

    resolution = _adaptive_resolution(n)
    dominance_cap = max(_LOUVAIN_MIN_SPLIT_NODES, int(_LOUVAIN_DOMINANCE * n))
    best: list = []
    used_resolution = resolution
    for _ in range(_LOUVAIN_MAX_ESCALATIONS):
        try:
            communities = _louvain_communities(
                graph,
                weight="weight",
                resolution=resolution,
                seed=_LOUVAIN_SEED,
            )
        except Exception:
            log.debug("louvain failed; using connected components", exc_info=True)
            if meta is not None:
                meta["algorithm"] = "mutual_knn"
                meta["resolution"] = 0.0
            return _connected_components(n, edges)
        best = communities
        used_resolution = resolution
        largest = max((len(c) for c in communities), default=0)
        if largest <= dominance_cap or resolution >= _LOUVAIN_RESOLUTION_CAP:
            break
        resolution = min(_LOUVAIN_RESOLUTION_CAP, resolution * _LOUVAIN_RESOLUTION_STEP)
    if meta is not None:
        meta["algorithm"] = "mutual_knn_louvain"
        meta["resolution"] = float(used_resolution)
    log.debug(
        "louvain partition: n=%d edges=%d communities=%d resolution=%.2f",
        n, len(edges), len(best), used_resolution,
    )
    return [list(c) for c in best]


def _cluster_memories_adaptive(
    memories: "list[Memory]",
    *,
    min_size: int,
    floor: float,
    meta: dict | None = None,
) -> list[list["Memory"]]:
    """Adaptive **mutual-k-NN** graph + **Louvain** community detection.

    An undirected, similarity-weighted edge ``i--j`` is added only when
    *all three* hold:

    1. ``j`` is among ``i``'s top-``k`` most-similar memories,
    2. ``i`` is among ``j``'s top-``k`` (the *mutual* requirement), and
    3. ``cos(i, j) >= floor`` (sparse-corner safety net).

    The resulting graph is then partitioned by :func:`_partition_graph`
    (Louvain modularity, connected-components fallback) into communities
    with at least ``min_size`` members. Mutual-k-NN stops a promiscuous
    bridge memory from fusing two dense families; Louvain additionally
    splits a single densely-connected blob into its constituent topics,
    which connectivity alone cannot. ``k`` is derived from the corpus
    size and the Louvain resolution is auto-calibrated, so there is no
    global threshold to tune.

    Returns each group sorted by ``(salience, use_count)`` descending so
    ``group[0]`` is the natural representative -- identical shape to the
    consolidator's ``_cluster_memories`` so the rest of the graph code is
    unchanged. ``meta`` (when supplied) is populated by the partitioner.
    """
    items = list(memories)
    n = len(items)
    if n < min_size:
        return []
    # Bound the O(n^2) structure build on very large corpora.
    if n > _MAX_CLUSTER_NODES:
        items = sorted(
            items,
            key=lambda m: (float(m.salience), int(m.use_count)),
            reverse=True,
        )[:_MAX_CLUSTER_NODES]
        n = len(items)

    vecs = [_normalise(m.embedding) for m in items]
    # Guard against a ragged set of dims (mixed embedding models): drop
    # to the modal dimension so the stack/matmul is well-formed.
    dim = vecs[0].shape[0] if vecs and vecs[0].size else 0
    if dim == 0 or any(v.shape[0] != dim for v in vecs):
        usable = [(m, v) for m, v in zip(items, vecs, strict=False) if v.shape[0] == dim and dim]
        if len(usable) < min_size:
            return []
        items = [m for m, _ in usable]
        vecs = [v for _, v in usable]
        n = len(items)

    matrix = np.stack(vecs, axis=0)  # (n, dim), unit-norm rows
    sims = matrix @ matrix.T  # (n, n) cosine
    np.fill_diagonal(sims, -1.0)

    k = _adaptive_k(n)
    if k >= n - 1:
        topk = np.argsort(-sims, axis=1)[:, : max(1, n - 1)]
    else:
        topk = np.argpartition(-sims, k, axis=1)[:, :k]
    neighbours = [set(int(j) for j in topk[i]) for i in range(n)]

    edges: list[tuple[int, int, float]] = []
    for i in range(n):
        for j in neighbours[i]:
            if j <= i:
                continue
            sim_ij = float(sims[i, j])
            if i in neighbours[j] and sim_ij >= floor:
                edges.append((i, j, sim_ij))

    communities = _partition_graph(n, edges, meta=meta)
    out: list[list["Memory"]] = []
    for comp in communities:
        if len(comp) < min_size:
            continue
        group = [items[idx] for idx in comp]
        out.append(
            sorted(
                group,
                key=lambda m: (float(m.salience), int(m.use_count)),
                reverse=True,
            )
        )
    return out


def _cluster_memories_ann(
    memories: "list[Memory]",
    rag_store: "Any",
    *,
    min_size: int,
    floor: float,
    meta: dict | None = None,
) -> list[list["Memory"]]:
    """Same mutual-k-NN + Louvain clustering as
    :func:`_cluster_memories_adaptive` but sourcing each node's neighbours
    from LanceDB ANN instead of an in-memory ``n x n`` matrix.

    This is the **scale** path: graph build memory is ``O(n*k)`` (sparse
    adjacency), not ``O(n^2)``, so it survives a large / uncapped corpus.
    Each node costs one ANN query (sub-linear once
    :meth:`RagStore.ensure_vector_index` has built an index); the same
    :func:`_partition_graph` (Louvain) step then carves it into topics.
    Falls back to returning ``[]`` on any ANN failure so the caller can
    retry the dense path.
    """
    items = list(memories)
    n = len(items)
    if n < min_size:
        return []
    id_to_idx = {int(m.id): i for i, m in enumerate(items)}
    k = _adaptive_k(n)
    neighbours: list[set[int]] = [set() for _ in range(n)]
    sims: dict[tuple[int, int], float] = {}
    try:
        for i, mem in enumerate(items):
            if mem.embedding is None or mem.embedding.size == 0:
                continue
            hits = rag_store.knn_memories(
                mem.embedding, top_k=k, min_score=floor, exclude_id=str(int(mem.id)),
            )
            for mid, sim in hits:
                j = id_to_idx.get(int(mid))
                if j is None or j == i:
                    continue
                neighbours[i].add(j)
                sims[(min(i, j), max(i, j))] = float(sim)
    except Exception:
        log.debug("ann cluster build failed; caller should fall back", exc_info=True)
        return []

    edges: list[tuple[int, int, float]] = []
    for i in range(n):
        for j in neighbours[i]:
            if j <= i:
                continue
            sim_ij = sims.get((i, j), 0.0)
            if i in neighbours[j] and sim_ij >= floor:
                edges.append((i, j, float(sim_ij)))

    communities = _partition_graph(n, edges, meta=meta)
    out: list[list["Memory"]] = []
    for comp in communities:
        if len(comp) < min_size:
            continue
        group = [items[idx] for idx in comp]
        out.append(
            sorted(
                group,
                key=lambda m: (float(m.salience), int(m.use_count)),
                reverse=True,
            )
        )
    return out


@dataclass(slots=True, frozen=True)
class TopicCluster:
    """One cluster in the topic graph.

    ``representative_id`` is the highest-salience member; ``summary``
    is the first sentence of that member's content trimmed to ~120
    chars so the UI panel has a label without re-doing any NLP. The
    full member list is exposed for callers that want to count
    density (number of memories in the cluster) or pull a richer
    view; the graph itself never stores embeddings beyond what the
    mirror already holds.
    """

    cluster_id: int
    representative_id: int
    summary: str
    member_ids: tuple[int, ...]
    member_kinds: tuple[str, ...]
    centroid: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float32))

    @property
    def size(self) -> int:
        return len(self.member_ids)


@dataclass(slots=True, frozen=True)
class InterestEntry:
    """One row of the F10e "interest map": a labelled topic cluster and
    its member count. Deliberately tiny -- it carries only what the
    interest-map prompt block needs (label + size), so the producer can
    build it from the live cluster map without joining the memory mirror.
    """

    label: str
    size: int


@dataclass(slots=True, frozen=True)
class InterestActivity:
    """K-time9 follow-up: an interest-map row enriched with *recency*.

    Same ``label`` + ``size`` as :class:`InterestEntry`, plus the cluster's
    most-recent member activity (``last_active`` ISO, max of each member's
    ``last_used_at`` / ``created_at``) and ``days_since`` (days from now to
    that touch, ``None`` when no member timestamp resolved). Lets the
    knowledge-map reflection say "this territory is recently hot vs. went
    quiet months ago" instead of just "big vs. small".

    ``representative_id`` is the cluster's stable handle -- the same
    highest-salience member :class:`TopicCluster` reports, which is what
    the concept layer keys its ``cluster -> concept`` evidence edges on.
    Carrying it here is what lets a consumer ask
    ``ConceptView.for_cluster(rep_id)`` "and what does he *believe* about
    this territory?" (L28). Costs nothing extra: the same bulk mirror
    snapshot that resolves recency already has the salience to pick it.
    ``0`` when no member resolved in the mirror.
    """

    label: str
    size: int
    last_active: str
    days_since: float | None
    representative_id: int = 0


@dataclass(slots=True, frozen=True)
class CoactivationMode:
    """L4: a group of topic clusters that keep "lighting up together".

    A *mode* is a connected component of clusters that co-occur in the
    same bucket (a conversation session, by default) more than chance:
    each surviving cluster-pair shared enough buckets to clear the
    support + Jaccard floors, and the transitive union of those pairs is
    one mode. ``reps`` are the clusters' ``representative_id``s (stable)
    handles the consumers already speak), ``labels`` their display names
    in the same order, ``strength`` the mean surviving pair-Jaccard
    (0..1), and ``bucket_by`` records which axis produced it so a
    consumer can phrase the line correctly ("in the same conversations"
    vs "at the same time of day") without guessing. ``partition`` is
    the subgraph key for partitioned axes (``night``, ``monday``, …)
    and stays empty when the axis is a single graph.
    """

    reps: tuple[int, ...]
    labels: tuple[str, ...]
    strength: float
    bucket_by: str
    partition: str = ""


@dataclass(slots=True, frozen=True)
class _CoactMember:
    """L4 per-memory snapshot a bucket strategy reads to derive its key.

    Deliberately the *only* surface a strategy sees, so new axes stay
    additive: a strategy that needs more context gets a **new field with
    a default** here (non-breaking for existing strategies) rather than a
    signature change, and the mirror->snapshot build stays in one place.
    ``rep`` is the cluster representative the memory belongs to; the rest
    mirror the fields a strategy might bucket on (``source_session`` ships
    today; ``created_at`` / ``source_message_id`` / ``metadata`` are here
    for the roadmap axes -- ``day``/``circadian``/``arc``/``mood`` -- so
    they land without touching this dataclass).
    """

    rep: int
    created_at: str = ""
    source_session: str | None = None
    source_message_id: int | None = None
    metadata: dict = field(default_factory=dict)


def _bucket_by_session(member: _CoactMember) -> str | None:
    """Session bucket strategy: members sharing a ``source_session`` fired
    in the same conversation. Returns ``None`` (unbucketable, skipped) when
    the memory carries no session id, so ad-hoc / imported rows without a
    conversation anchor never fabricate a co-firing."""
    sid = (member.source_session or "").strip()
    return sid or None


def _member_local_dt(member: _CoactMember) -> datetime | None:
    """``created_at`` in the user's local zone, or ``None`` if missing /
    unparseable. Day / circadian / weekday keys must follow local midnights
    and local hours, not UTC, or a late-night session splits across the
    UTC date line."""
    dt = timephrase.parse_iso(member.created_at)
    if dt is None:
        return None
    try:
        tz = timephrase.now().tzinfo
    except Exception:
        tz = None
    if tz is not None:
        try:
            dt = dt.astimezone(tz)
        except Exception:
            return dt
    return dt


_WEEKDAYS = (
    "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday",
)


def _bucket_by_day(member: _CoactMember) -> str | None:
    """Calendar-day truncation in local time. Same-day pairings across
    sessions (coding in the morning, a walk that evening)."""
    dt = _member_local_dt(member)
    if dt is None:
        return None
    return dt.date().isoformat()


def _bucket_by_circadian(member: _CoactMember) -> str | None:
    """``{period}|{YYYY-MM-DD}``. Partitioned by period so morning and
    night pairings never merge through a shared cluster."""
    dt = _member_local_dt(member)
    if dt is None:
        return None
    from app.core.affect.circadian import coarse_coactivation_period

    period = coarse_coactivation_period(int(dt.hour))
    return f"{period}|{dt.date().isoformat()}"


def _bucket_by_weekday(member: _CoactMember) -> str | None:
    """``{weekday}|{ISO week}``. Partitioned by weekday so Monday and
    Friday pairings stay distinct graphs. English weekday names, not
    locale ``%A``, so a German Windows host does not emit ``montag``."""
    dt = _member_local_dt(member)
    if dt is None:
        return None
    weekday = _WEEKDAYS[int(dt.weekday())]
    iso_week = dt.strftime("%G-W%V")
    return f"{weekday}|{iso_week}"


def _partition_prefix(key: str) -> str:
    """Left of the first ``|``; empty key -> empty partition."""
    head, _sep, _rest = str(key).partition("|")
    return head


# L4 bucket-strategy registry. Each axis is ``(key_fn, partition_fn)``.
# ``key_fn`` is a pure ``_CoactMember -> str | None``; ``partition_fn``
# (optional) splits the bucket map into independent pair-graphs so
# circadian/weekday do not collapse into the day graph. The accumulator
# is strategy-agnostic -- it consumes ``(rep, bucket_key)`` pairs.
# Remaining axes (window / gap_session, then join-gated mood / arc /
# world_context) live on the L4 remaining list in concepts.md.
_KeyFn = Callable[[_CoactMember], str | None]
_PartFn = Callable[[str], str]
_BUCKET_STRATEGIES: dict[str, tuple[_KeyFn, _PartFn | None]] = {
    "session": (_bucket_by_session, None),
    "day": (_bucket_by_day, None),
    "circadian": (_bucket_by_circadian, _partition_prefix),
    "weekday": (_bucket_by_weekday, _partition_prefix),
}

COACTIVATION_AXES: tuple[str, ...] = ("session", "day", "circadian", "weekday")
_COACT_CACHE_MAX = 16
_TEMPORAL_PRIME_CAP = 4

_AXIS_PHRASES = {
    "session": "same conversations",
    "day": "same days",
}
_CIRCADIAN_PHRASES = {
    "morning": "in the mornings",
    "afternoon": "in the afternoons",
    "evening": "in the evenings",
    "night": "at night",
}


def coactivation_axis_phrase(mode: CoactivationMode) -> str:
    """Short grouping tag for L2 TOPIC MODES lines (not the T1 block)."""
    bucket = str(getattr(mode, "bucket_by", "") or "session")
    part = str(getattr(mode, "partition", "") or "").strip().lower()
    if bucket == "circadian":
        return _CIRCADIAN_PHRASES.get(part, "at the same time of day")
    if bucket == "weekday":
        if part in _WEEKDAYS:
            return f"on {part.capitalize()}s"
        return "on the same weekday"
    return _AXIS_PHRASES.get(bucket, bucket)


def format_coactivation_hint_lines(
    coactivation: Sequence[Any],
    valid_reps: set[int],
) -> list[str]:
    """L2 TOPIC MODES lines: ``- [rep, rep] (at night)``. Drops modes
    whose reps are no longer on the live map."""
    lines: list[str] = []
    for mode in coactivation:
        reps = [
            int(r) for r in getattr(mode, "reps", ()) if int(r) in valid_reps
        ]
        if len(reps) < 2:
            continue
        tag = coactivation_axis_phrase(mode)
        lines.append("- [" + ", ".join(str(r) for r in reps) + f"] ({tag})")
    return lines


def temporal_prime_reps(
    modes: Sequence[Any],
    *,
    period: str,
    weekday: str,
    cap: int = _TEMPORAL_PRIME_CAP,
) -> list[int]:
    """T3 clock-matching circadian/weekday reps, strongest first.

    The T1 coactivation block must not call this -- a period change
    would bust the prompt-cache prefix. ``activated()`` is allowed to
    move per turn.
    """
    if int(cap) <= 0:
        return []
    period_key = (period or "").strip().lower()
    weekday_key = (weekday or "").strip().lower()
    ranked: list[tuple[float, tuple[int, ...]]] = []
    for mode in modes:
        bucket = str(getattr(mode, "bucket_by", "") or "")
        part = str(getattr(mode, "partition", "") or "").strip().lower()
        reps = tuple(int(r) for r in getattr(mode, "reps", ()) if int(r))
        if len(reps) < 2:
            continue
        if bucket == "circadian" and period_key and part == period_key:
            ranked.append((float(getattr(mode, "strength", 0.0)), reps))
        elif bucket == "weekday" and weekday_key and part == weekday_key:
            ranked.append((float(getattr(mode, "strength", 0.0)), reps))
    ranked.sort(key=lambda t: t[0], reverse=True)
    out: list[int] = []
    seen: set[int] = set()
    for _strength, reps in ranked:
        for rep in reps:
            if rep in seen:
                continue
            out.append(rep)
            seen.add(rep)
            if len(out) >= int(cap):
                return out
    return out


def _modes_from_bucket_map(
    bucket_to_reps: dict[str, set[int]],
    *,
    bucket_by: str,
    partition: str,
    min_pair_support: int,
    min_strength: float,
    max_reps_per_mode: int,
    rep_label: dict[int, str],
    rep_size: dict[int, int],
) -> list[CoactivationMode]:
    """Pair-count + Jaccard + union-find over one bucket map.

    No ``max_modes`` cap here -- the caller sorts and slices after
    merging partitioned subgraphs so a strong night mode is not
    crowded out by four weaker morning ones that happened to be
    computed first.
    """
    rep_bucket_count: dict[int, int] = {}
    pair_count: dict[tuple[int, int], int] = {}
    for reps_in_bucket in bucket_to_reps.values():
        ordered_reps = sorted(reps_in_bucket)
        for r in ordered_reps:
            rep_bucket_count[r] = rep_bucket_count.get(r, 0) + 1
        for i in range(len(ordered_reps)):
            for j in range(i + 1, len(ordered_reps)):
                pair = (ordered_reps[i], ordered_reps[j])
                pair_count[pair] = pair_count.get(pair, 0) + 1

    support = max(1, int(min_pair_support))
    floor = float(min_strength)
    edges: list[tuple[int, int, float]] = []
    for (a, b), inter in pair_count.items():
        if inter < support:
            continue
        union = rep_bucket_count[a] + rep_bucket_count[b] - inter
        if union <= 0:
            continue
        strength = inter / union
        if strength >= floor:
            edges.append((a, b, strength))
    if not edges:
        return []

    parent: dict[int, int] = {}

    def _find(x: int) -> int:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _s in edges:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[ra] = rb
    comp_reps: dict[int, set[int]] = {}
    comp_strengths: dict[int, list[float]] = {}
    for a, b, s in edges:
        root = _find(a)
        comp_reps.setdefault(root, set()).update((a, b))
        comp_strengths.setdefault(root, []).append(s)

    cap_reps = max(2, int(max_reps_per_mode))
    modes: list[CoactivationMode] = []
    for root, reps in comp_reps.items():
        strengths = comp_strengths.get(root, [])
        mean_strength = sum(strengths) / len(strengths) if strengths else 0.0
        ordered = sorted(
            reps, key=lambda r: rep_size.get(r, 0), reverse=True
        )[:cap_reps]
        if len(ordered) < 2:
            continue
        labels = tuple(rep_label.get(r, "") for r in ordered)
        modes.append(
            CoactivationMode(
                reps=tuple(ordered),
                labels=labels,
                strength=round(float(mean_strength), 3),
                bucket_by=str(bucket_by),
                partition=str(partition),
            )
        )
    return modes


def _modes_for_strategy(
    members: list[_CoactMember],
    *,
    key_fn: _KeyFn,
    partition_fn: _PartFn | None,
    bucket_by: str,
    min_pair_support: int,
    min_strength: float,
    max_modes: int,
    max_reps_per_mode: int,
    rep_label: dict[int, str],
    rep_size: dict[int, int],
) -> list[CoactivationMode]:
    """Bucket members, optionally split by partition, then accumulate."""
    bucket_to_reps: dict[str, set[int]] = {}
    for mem in members:
        key = key_fn(mem)
        if key is None:
            continue
        bucket_to_reps.setdefault(key, set()).add(mem.rep)
    if not bucket_to_reps:
        return []
    acc_kw = dict(
        bucket_by=bucket_by,
        min_pair_support=min_pair_support,
        min_strength=min_strength,
        max_reps_per_mode=max_reps_per_mode,
        rep_label=rep_label,
        rep_size=rep_size,
    )
    if partition_fn is None:
        modes = _modes_from_bucket_map(
            bucket_to_reps, partition="", **acc_kw,
        )
    else:
        by_part: dict[str, dict[str, set[int]]] = {}
        for key, reps in bucket_to_reps.items():
            part = partition_fn(key) or ""
            by_part.setdefault(part, {})[key] = reps
        modes = []
        for part, buckets in by_part.items():
            modes.extend(
                _modes_from_bucket_map(buckets, partition=part, **acc_kw)
            )
    modes.sort(key=lambda mo: (mo.strength, len(mo.reps)), reverse=True)
    return modes[: max(1, int(max_modes))]


@dataclass(slots=True, frozen=True)
class KnowledgeGapCluster:
    """One F10f knowledge-gap candidate: a dense topic cluster that is
    *thin* on ``kind="knowledge"`` coverage.

    Carries the label + size + how many members are learned-knowledge
    rows so the consumers (the F9 research picker already scores on this
    signal; the F10f ``KnowledgeGapNoticeWorker`` drafts a self-aware
    "I don't really know much about X" beat) can rank "Aiko keeps
    circling this topic but has never actually dug into it" candidates.
    """

    cluster_id: int
    label: str
    size: int
    knowledge_count: int
    knowledge_fraction: float


@dataclass(slots=True)
class _LiveCluster:
    """Mutable in-process cluster used by the persistent/incremental
    mode. ``centroid`` is a running unit-norm mean; ``member_ids`` is the
    live membership set. Representative / summary / kinds are derived on
    demand from the memory mirror (not stored here)."""

    cluster_id: int
    centroid: np.ndarray
    member_ids: set[int]
    label: str = ""
    # A placeholder copied from a memory should track that memory, whereas
    # an explicitly assigned topic name has its own lifetime.
    label_source_id: int | None = None

    def use_member_title(self, members):
        source = max(members, key=lambda m: (m.salience, m.use_count, -int(m.id)))
        self.label_source_id = int(source.id)
        self.label = _trim_summary(source.content or "")


@dataclass(slots=True)
class _CachedGraph:
    """Internal snapshot keyed on the mirror identity tuple."""

    cache_key: tuple[int, int, str]
    clusters: tuple[TopicCluster, ...]
    # Flat list of every memory's normalised embedding the cluster
    # build saw. Used by :meth:`is_close_to_any_cluster` as a
    # cheap "any memory" lookup without rebuilding the cluster map.
    all_vectors: np.ndarray  # shape (N, D); empty when N == 0


def _trim_summary(text: str, *, max_chars: int = 120) -> str:
    """First sentence of ``text``, capped at ``max_chars``.

    Conservative: splits on the first ``. ``/``? ``/``! `` only;
    falls back to a hard char cap so a very long bullet point still
    becomes a usable label.
    """
    if not text:
        return ""
    flat = " ".join(str(text).split())
    for sep in (". ", "? ", "! "):
        idx = flat.find(sep)
        if 0 < idx < max_chars:
            return flat[: idx + 1].strip()
    if len(flat) > max_chars:
        return flat[: max_chars - 1].rstrip(",;: ") + "…"
    return flat


def _normalise(vec: np.ndarray) -> np.ndarray:
    """Return ``vec`` re-projected to unit norm (no-op when already
    normalised). The mirror already stores unit-norm vectors but the
    candidate vectors a worker passes in may not be."""
    arr = np.asarray(vec, dtype=np.float32)
    if arr.size == 0:
        return arr
    norm = float(np.linalg.norm(arr))
    if norm <= 0.0:
        return arr
    return arr / norm


class TopicGraph(TopicGraphUpdatesMixin):
    """Memory-graph wrapper exposing cluster + "is this fresh?" checks.

    Construction is cheap; the actual clustering is deferred to the
    first call of :meth:`topic_clusters` (or the first call of
    :meth:`is_close_to_any_cluster` when there's no cached snapshot
    yet). Subsequent calls reuse the snapshot until the mirror
    changes.

    Thread-safe: all reads + writes go through a single internal
    lock. The clustering call itself is allowed to release the lock
    so an idle worker doesn't block per-turn reads on it.
    """

    def __init__(
        self,
        memory_store: "MemoryStore",
        *,
        similarity: float = _DEFAULT_SIMILARITY,
        min_cluster_size: int = _DEFAULT_MIN_CLUSTER_SIZE,
        filter_threshold: float = _DEFAULT_FILTER_THRESHOLD,
        cluster_store: "TopicClusterStore | None" = None,
        rag_store: Any = None,
        assign_threshold: float | None = None,
    ) -> None:
        self._memory_store = memory_store
        self._similarity = float(similarity)
        self._min_cluster_size = max(2, int(min_cluster_size))
        self._filter_threshold = float(filter_threshold)
        self._lock = threading.Lock()
        self._cached: _CachedGraph | None = None
        # Neighbour fan-out + Louvain resolution + algorithm used on the
        # last build (advisory; surfaced in the snapshot so the UI can show
        # how the graph was carved).
        self._last_k: int = 0
        self._last_resolution: float = 0.0
        self._last_algorithm: str = "mutual_knn_louvain"

        # ── persistent / incremental mode ─────────────────────────────
        # Active only when a ``cluster_store`` is injected. Without it the
        # class behaves exactly as before: a lazy in-memory rebuild keyed
        # on the mirror identity (the path tests + the no-DB boot use).
        self._cluster_store = cluster_store
        self._rag_store = rag_store
        # Threshold for "close enough to join an existing cluster" on the
        # incremental path; reuses the edge floor by default.
        self._assign_threshold = (
            float(assign_threshold)
            if assign_threshold is not None
            else float(similarity)
        )
        self._live: dict[int, _LiveCluster] = {}
        self._assignment: dict[int, int] = {}
        # Content-free vector fingerprints: metadata-only notifications and
        # repeated add deliveries must not change geometric membership.
        self._member_vectors: dict[int, bytes] = {}
        self._warm = False
        # L4 co-activation cache: keyed on (bucket_by, mirror-size, coarse
        # TTL bucket, thresholds). Multi-entry (capped) so T1's session
        # read and L2/T3's other axes do not evict each other.
        self._coact_cache: dict[tuple, tuple[CoactivationMode, ...]] = {}

    @property
    def persistent(self) -> bool:
        """True when running in the persisted/incremental mode."""
        return self._cluster_store is not None

    # ── public API ────────────────────────────────────────────────────

    def update_runtime(
        self,
        *,
        similarity: float | None = None,
        min_cluster_size: int | None = None,
        filter_threshold: float | None = None,
    ) -> None:
        """Live-tune the thresholds without rebuilding right away.

        The next read invalidates the cache because ``_cache_key``
        folds the threshold in -- the stored snapshot was clustered
        against the previous threshold and would mislead callers
        otherwise.
        """
        with self._lock:
            if similarity is not None:
                self._similarity = float(similarity)
            if min_cluster_size is not None:
                self._min_cluster_size = max(2, int(min_cluster_size))
            if filter_threshold is not None:
                self._filter_threshold = float(filter_threshold)
            self._cached = None

    def topic_clusters(self) -> list[TopicCluster]:
        """Return the current cluster list.

        Persistent mode: returns the live (persisted + incrementally
        maintained) state, warm-starting from SQLite on first call and
        only doing a full rebuild when there is no persisted state.
        Default mode: lazy in-memory rebuild keyed on the mirror identity.
        """
        if not self.persistent:
            snapshot = self._ensure_cached()
            return list(snapshot.clusters)
        self._ensure_warm()
        with self._lock:
            return self._live_to_topic_clusters_locked()

    def dense_cluster_ids(self, min_size: int) -> set[int]:
        """Candidate clusters for idle demand, using just membership counts."""
        if not self.persistent:
            return {c.cluster_id for c in self.topic_clusters() if c.size >= min_size}
        self._ensure_warm()
        floor = max(min_size, self._min_cluster_size)
        with self._lock:
            return {cid for cid, c in self._live.items() if len(c.member_ids) >= floor}

    def topic_clusters_for_labels(self, labels: set[str]) -> list[TopicCluster]:
        """Bounded source checks for queued directions on the turn path.

        Match live labels before joining member roles. Calling topic_clusters
        here would read every memory in the graph for each cue considered.
        Unlabelled representative snippets wait for a real topic label.
        """
        wanted = {str(label).strip().casefold() for label in labels if label}
        if not wanted:
            return []
        if not self.persistent:
            return [c for c in self.topic_clusters() if c.summary.strip().casefold() in wanted]
        self._ensure_warm()
        with self._lock:
            ids = {cid for cid, cluster in self._live.items()
                   if cluster.label and cluster.label.strip().casefold() in wanted}
            return self._live_to_topic_clusters_locked(ids)

    def topic_graph_maturity(self) -> tuple[int, int]:
        """L21 cold-start signal: ``(cluster_count, total_members)``.

        A cheap structural read of how much the graph has to reason over
        yet. Consumers (the concept synthesis + lifecycle gates) treat a
        graph below a cluster floor as "too sparse to abstract from" and
        hold off proposing / relax nothing / promote against a stricter
        bar. Counts every cluster regardless of subject; the proposer
        does its own user-vs-aiko split downstream.
        """
        try:
            clusters = self.topic_clusters()
        except Exception:
            log.debug("topic_graph_maturity: topic_clusters failed", exc_info=True)
            return 0, 0
        total_members = sum(int(c.size) for c in clusters)
        return len(clusters), total_members

    def mature(self, *, min_clusters: int, min_members: int = 0) -> bool:
        """True when the graph clears the L21 maturity floor.

        ``min_clusters`` is the primary signal (distinct themes to draw a
        cross-cluster abstraction from); ``min_members`` is an optional
        secondary floor on total clustered volume. A ``min_clusters`` of
        0 disables the gate (always mature).
        """
        if int(min_clusters) <= 0:
            return True
        cluster_count, total_members = self.topic_graph_maturity()
        return cluster_count >= int(min_clusters) and total_members >= int(
            min_members
        )

    def interest_map(
        self, *, top_n: int = 5, min_size: int | None = None,
    ) -> list[InterestEntry]:
        """Top-N interest clusters for the F10e prompt block.

        Returns the largest clusters as ``(label, size)`` rows, sorted by
        size descending and capped at ``top_n``. Reads **only** the live
        cluster map (label + member count) -- no joins back to the memory
        mirror -- so it is cheap enough to call on the per-turn prompt hot
        path, unlike :meth:`topic_clusters`. Each row carries the cluster's
        current ``label``: the F10a clean topic name once the
        :class:`~app.core.conversation.topic_label_worker.ClusterLabelWorker`
        has named it, otherwise the heuristic representative summary the
        batch rebuild stamps on every cluster. Because the label worker
        names the densest clusters first and the interest map shows the
        densest clusters, the top-N rows converge on clean F10a labels
        within a couple of worker ticks. Clusters below ``min_size``
        (defaults to the configured ``min_cluster_size``) and any with a
        blank label are skipped. Always empty in the non-persistent /
        in-memory mode, where there is no stable cluster identity to carry
        a label.
        """
        if not self.persistent:
            return []
        floor = (
            self._min_cluster_size
            if min_size is None
            else max(self._min_cluster_size, int(min_size))
        )
        n = max(1, int(top_n))
        self._ensure_warm()
        entries: list[InterestEntry] = []
        with self._lock:
            for cluster in self._live.values():
                size = len(cluster.member_ids)
                if size < floor:
                    continue
                label = (cluster.label or "").strip()
                if not label:
                    continue
                entries.append(InterestEntry(label=label, size=size))
        entries.sort(key=lambda e: e.size, reverse=True)
        return entries[:n]

    def cluster_activity(
        self, *, top_n: int = 5, min_size: int | None = None,
    ) -> list[InterestActivity]:
        """Like :meth:`interest_map` but enriched with per-cluster recency.

        K-time9 follow-up. For each of the largest labelled clusters, joins
        every member's most-recent touch (``last_used_at`` / ``created_at``)
        from the memory mirror to find when that territory was last active,
        and reports ``days_since``. Unlike :meth:`interest_map` this does a
        single bulk mirror snapshot, so it is **not** hot-path cheap -- it's
        meant for the low-frequency ``KnowledgeMapReflectionWorker`` (daily),
        not the per-turn prompt. Always empty in the non-persistent mode.
        """
        if not self.persistent:
            return []
        floor = (
            self._min_cluster_size
            if min_size is None
            else max(self._min_cluster_size, int(min_size))
        )
        n = max(1, int(top_n))
        self._ensure_warm()
        # One bulk snapshot of member touch timestamps under the store's
        # own lock (the documented in-process mirror touch). Sequential
        # with ``self._lock`` below, never nested, so no lock-order risk.
        # The same pass grabs the ranking key behind ``representative_id``
        # -- one extra tuple element, no second walk.
        touch_by_id: dict[int, str] = {}
        rank_by_id: dict[int, tuple[float, int]] = {}
        ms = self._memory_store
        try:
            with ms._lock:  # type: ignore[attr-defined]
                for m in ms._mirror.values():  # type: ignore[attr-defined]
                    mid = int(m.id)
                    touch_by_id[mid] = m.last_used_at or m.created_at or ""
                    rank_by_id[mid] = (
                        float(getattr(m, "salience", 0.0) or 0.0),
                        int(getattr(m, "use_count", 0) or 0),
                    )
        except Exception:
            log.debug("cluster_activity mirror snapshot failed", exc_info=True)
            touch_by_id = {}
            rank_by_id = {}
        now = timephrase.utcnow()
        out: list[InterestActivity] = []
        with self._lock:
            for cluster in self._live.values():
                size = len(cluster.member_ids)
                if size < floor:
                    continue
                label = (cluster.label or "").strip()
                if not label:
                    continue
                last = ""
                rep = 0
                best_rank = (-1.0, -1)
                for mid in cluster.member_ids:
                    mid = int(mid)
                    touch = touch_by_id.get(mid, "")
                    if touch and touch > last:
                        last = touch
                    # Same ordering as ``_live_to_topic_clusters_locked``
                    # (salience, then use_count), so this resolves to the
                    # *same* id the concept edges were built against.
                    rank = rank_by_id.get(mid)
                    if rank is not None and rank > best_rank:
                        best_rank, rep = rank, mid
                out.append(
                    InterestActivity(
                        label=label,
                        size=size,
                        last_active=last,
                        days_since=_days_since(last, now),
                        representative_id=rep,
                    )
                )
        out.sort(key=lambda e: e.size, reverse=True)
        return out[:n]

    def cluster_coactivation(
        self,
        *,
        bucket_by: str = "session",
        min_pair_support: int = 2,
        min_strength: float = 0.25,
        max_modes: int = 4,
        max_reps_per_mode: int = 4,
        ttl_seconds: float = 300.0,
    ) -> list[CoactivationMode]:
        """L4: topic clusters that keep "lighting up together".

        Detects **co-activation modes** -- groups of clusters that co-occur
        in the same bucket more than chance. Downstream of the bucket key
        the accumulator is strategy-agnostic; an optional partitioner
        (circadian / weekday) runs pair-count + union-find per subgraph
        so morning does not merge with night through a shared cluster.

        Empty in the non-persistent mode or for an unregistered
        ``bucket_by``. Memoised per axis so T1 (session) and L2/T3
        (the other axes) share one snapshot via
        :meth:`cluster_coactivations`.
        """
        if not self.persistent:
            return []
        spec = _BUCKET_STRATEGIES.get(bucket_by)
        if spec is None:
            log.debug("cluster_coactivation: unknown bucket_by %r", bucket_by)
            return []
        cache_key = self._coact_cache_key(
            bucket_by,
            min_pair_support=min_pair_support,
            min_strength=min_strength,
            max_modes=max_modes,
            max_reps_per_mode=max_reps_per_mode,
            ttl_seconds=ttl_seconds,
        )
        with self._lock:
            cached = self._coact_cache.get(cache_key)
        if cached is not None:
            return list(cached)
        snap = self._coact_snapshot()
        if snap is None:
            return self._cache_coactivation(cache_key, [])
        members, rep_label, rep_size = snap
        key_fn, part_fn = spec
        modes = _modes_for_strategy(
            members,
            key_fn=key_fn,
            partition_fn=part_fn,
            bucket_by=str(bucket_by),
            min_pair_support=min_pair_support,
            min_strength=min_strength,
            max_modes=max_modes,
            max_reps_per_mode=max_reps_per_mode,
            rep_label=rep_label,
            rep_size=rep_size,
        )
        return self._cache_coactivation(cache_key, modes)

    def cluster_coactivations(
        self,
        axes: Sequence[str] | None = None,
        *,
        min_pair_support: int = 2,
        min_strength: float = 0.25,
        max_modes: int = 4,
        max_reps_per_mode: int = 4,
        ttl_seconds: float = 300.0,
    ) -> dict[str, list[CoactivationMode]]:
        """One mirror snapshot, then every requested axis.

        L2 synthesis and T3 temporal priming would otherwise walk
        ``_mirror`` once per axis on a cold cache. T1 keeps calling
        :meth:`cluster_coactivation` with ``bucket_by="session"`` so its
        bytes never depend on the other axes.
        """
        names = tuple(axes) if axes is not None else COACTIVATION_AXES
        empty = {str(name): [] for name in names}
        if not self.persistent:
            return empty
        kw = dict(
            min_pair_support=min_pair_support,
            min_strength=min_strength,
            max_modes=max_modes,
            max_reps_per_mode=max_reps_per_mode,
            ttl_seconds=ttl_seconds,
        )
        out: dict[str, list[CoactivationMode]] = {}
        missing: list[str] = []
        keys: dict[str, tuple] = {}
        for name in names:
            name = str(name)
            if name not in _BUCKET_STRATEGIES:
                out[name] = []
                continue
            cache_key = self._coact_cache_key(name, **kw)
            keys[name] = cache_key
            with self._lock:
                cached = self._coact_cache.get(cache_key)
            if cached is not None:
                out[name] = list(cached)
            else:
                missing.append(name)
        if not missing:
            return out
        snap = self._coact_snapshot()
        if snap is None:
            for name in missing:
                out[name] = self._cache_coactivation(keys[name], [])
            return out
        members, rep_label, rep_size = snap
        for name in missing:
            key_fn, part_fn = _BUCKET_STRATEGIES[name]
            modes = _modes_for_strategy(
                members,
                key_fn=key_fn,
                partition_fn=part_fn,
                bucket_by=name,
                min_pair_support=min_pair_support,
                min_strength=min_strength,
                max_modes=max_modes,
                max_reps_per_mode=max_reps_per_mode,
                rep_label=rep_label,
                rep_size=rep_size,
            )
            out[name] = self._cache_coactivation(keys[name], modes)
        return out

    def _coact_cache_key(
        self,
        bucket_by: str,
        *,
        min_pair_support: int,
        min_strength: float,
        max_modes: int,
        max_reps_per_mode: int,
        ttl_seconds: float,
    ) -> tuple:
        ms = self._memory_store
        try:
            with ms._lock:  # type: ignore[attr-defined]
                mirror_size = len(ms._mirror)  # type: ignore[attr-defined]
        except Exception:
            mirror_size = 0
        ttl = max(1.0, float(ttl_seconds))
        now_ts = timephrase.utcnow().timestamp()
        return (
            str(bucket_by),
            int(mirror_size),
            int(now_ts // ttl),
            int(max(1, int(min_pair_support))),
            round(float(min_strength), 3),
            int(max(1, int(max_modes))),
            int(max(2, int(max_reps_per_mode))),
        )

    def _coact_snapshot(
        self,
    ) -> tuple[list[_CoactMember], dict[int, str], dict[int, int]] | None:
        """Cluster maps + one bulk ``_CoactMember`` list, or ``None``
        when there are fewer than two labelled clusters / the mirror
        walk fails."""
        self._ensure_warm()
        member_rep: dict[int, int] = {}
        rep_label: dict[int, str] = {}
        rep_size: dict[int, int] = {}
        for cluster in self.topic_clusters():
            label = (cluster.summary or "").strip()
            if not label:
                continue
            rep = int(cluster.representative_id)
            rep_label[rep] = label
            rep_size[rep] = int(cluster.size)
            for mid in cluster.member_ids:
                member_rep[int(mid)] = rep
        if len(rep_label) < 2:
            return None
        members: list[_CoactMember] = []
        ms = self._memory_store
        try:
            with ms._lock:  # type: ignore[attr-defined]
                for m in ms._mirror.values():  # type: ignore[attr-defined]
                    rep = member_rep.get(int(m.id))
                    if rep is None:
                        continue
                    members.append(
                        _CoactMember(
                            rep=rep,
                            created_at=m.created_at or "",
                            source_session=m.source_session,
                            source_message_id=m.source_message_id,
                            metadata=dict(m.metadata) if m.metadata else {},
                        )
                    )
        except Exception:
            log.debug("cluster_coactivation snapshot failed", exc_info=True)
            return None
        return members, rep_label, rep_size

    def _cache_coactivation(
        self,
        cache_key: tuple,
        modes: list[CoactivationMode],
    ) -> list[CoactivationMode]:
        """Memoise one axis result. Bounded so four axes + threshold
        variants cannot grow without limit."""
        stored = tuple(modes)
        with self._lock:
            cache = dict(self._coact_cache)
            cache[cache_key] = stored
            while len(cache) > _COACT_CACHE_MAX:
                cache.pop(next(iter(cache)))
            self._coact_cache = cache
        return list(stored)

    def knowledge_gap_clusters(
        self,
        *,
        min_size: int = 5,
        max_knowledge_fraction: float = 0.15,
        top_n: int = 3,
    ) -> list[KnowledgeGapCluster]:
        """F10f: dense topic clusters that are thin on learned knowledge.

        A "knowledge gap" is a cluster Aiko keeps coming back to (member
        count >= ``min_size``) yet has barely researched -- the fraction of
        its members that are ``kind="knowledge"`` rows is at or below
        ``max_knowledge_fraction``. Candidates are ranked by a gap score
        (``size * (1 - knowledge_fraction)``) so the densest, least-explored
        topics come first, and the top ``top_n`` are returned. Built from
        :meth:`topic_clusters` (which joins member kinds back to the
        mirror), so it carries the same F10a-label-or-heuristic ``summary``
        as the interest map. Clusters with a blank label are skipped (the
        consumers want a nameable topic). Always empty in the
        non-persistent / in-memory mode.

        Consumed by the F10f ``KnowledgeGapNoticeWorker`` (drafts the
        "I keep circling X but never dug in" self-aware cue); the F9
        ``IdleKnowledgeWorker`` independently scores the same signal to
        pick what to *research*, so the two stay in lockstep -- F9 quietly
        fills the gap while F10f lets Aiko own it out loud.
        """
        from app.core.proactive.topic_exploration import explorable_topic

        if not self.persistent:
            return []
        floor = max(self._min_cluster_size, int(min_size))
        max_frac = float(max_knowledge_fraction)
        n = max(1, int(top_n))
        out: list[KnowledgeGapCluster] = []
        for cluster in self.topic_clusters():
            if not explorable_topic(cluster):
                continue
            size = cluster.size
            if size < floor:
                continue
            label = (cluster.summary or "").strip()
            if not label:
                continue
            knowledge_count = sum(
                1 for k in cluster.member_kinds if k == "knowledge"
            )
            frac = (knowledge_count / size) if size else 0.0
            if frac > max_frac:
                continue
            out.append(
                KnowledgeGapCluster(
                    cluster_id=cluster.cluster_id,
                    label=label,
                    size=size,
                    knowledge_count=knowledge_count,
                    knowledge_fraction=frac,
                )
            )
        out.sort(
            key=lambda g: g.size * (1.0 - g.knowledge_fraction), reverse=True
        )
        return out[:n]

    def cluster_member_ids(self, cluster_id: int) -> list[int]:
        """Sorted member ids of a live cluster, or ``[]``.

        Cheap O(members) read of the live cluster map -- used by the F10c
        topic multi-hop expansion (pull siblings of the cluster the query
        landed in) and the F10d cluster-scoped recall drill-in. Does not
        force a warm-start: an un-warmed graph returns ``[]`` so the
        per-turn expansion path stays cheap (the graph is warmed in the
        background by the rebuild / label workers). Always ``[]`` in the
        non-persistent / in-memory mode.
        """
        if not self.persistent:
            return []
        try:
            cid = int(cluster_id)
        except (TypeError, ValueError):
            return []
        with self._lock:
            cluster = self._live.get(cid)
            if cluster is None:
                return []
            return sorted(int(m) for m in cluster.member_ids)

    def cluster_knowledge_stats(
        self, cluster_id: int
    ) -> tuple[int, int] | None:
        """F10i: ``(size, learned_count)`` for a live cluster, or ``None``.

        ``learned_count`` is how many of the cluster's members are
        *learned-fact* rows -- ``kind`` in ``_LEARNED_KINDS`` (``knowledge``
        from F9 enrichment, ``curiosity_finding`` from G3) -- i.e. things
        Aiko has actually studied about the topic, as opposed to incidental
        conversational memories. Feeds the per-topic confidence self-model
        (a thin cluster -> hedge, a rich + well-learned one -> earned
        familiarity).

        Cheap ``O(members)`` join to the mirror, mirroring
        :meth:`_live_to_topic_clusters_locked`: member ids are read under
        ``self._lock`` then the lock is released before the per-member
        ``memory_store.get`` calls (TG->MS order, never the inverse, so no
        deadlock and no holding the graph lock across the store lock).
        Does **not** force a warm-start (the caller has typically just
        warmed the graph via :meth:`best_clusters_for`); an un-warmed or
        unknown cluster returns ``None``. Always ``None`` in the
        non-persistent / in-memory mode.
        """
        if not self.persistent:
            return None
        try:
            cid = int(cluster_id)
        except (TypeError, ValueError):
            return None
        with self._lock:
            cluster = self._live.get(cid)
            if cluster is None:
                return None
            member_ids = list(cluster.member_ids)
        get = self._memory_store.get
        size = 0
        learned = 0
        for mid in member_ids:
            mem = get(mid)
            if mem is None:
                continue
            size += 1
            if str(mem.kind) in _LEARNED_KINDS:
                learned += 1
        if size == 0:
            return None
        return (size, learned)

    def best_clusters_for(
        self,
        query_vec: np.ndarray,
        *,
        top_n: int = 1,
        min_sim: float = 0.0,
        min_size: int | None = None,
    ) -> list[tuple[int, str, float]]:
        """Coarse cluster match: rank clusters by centroid cosine to a query.

        This is the F10d "retrieve at the cluster level first" tier. Reads
        only the live centroids + labels (no member join, no embed), so it
        is a handful of dot products against the cluster centroids. Returns
        ``(cluster_id, label, similarity)`` rows sorted by similarity
        descending, filtered to clusters of at least ``min_size`` members
        (defaults to the configured ``min_cluster_size``) whose centroid
        cosine clears ``min_sim``, capped at ``top_n``. The label may be
        empty (a cluster the F10a worker hasn't named yet still matches and
        is still a valid drill-in target). Always empty in the
        non-persistent / in-memory mode.
        """
        if not self.persistent:
            return []
        floor = (
            self._min_cluster_size
            if min_size is None
            else max(self._min_cluster_size, int(min_size))
        )
        q = np.asarray(query_vec, dtype=np.float32).ravel()
        q_norm = float(np.linalg.norm(q))
        if q_norm == 0.0:
            return []
        q = q / q_norm
        self._ensure_warm()
        scored: list[tuple[float, int, str]] = []
        with self._lock:
            for cid, cluster in self._live.items():
                if len(cluster.member_ids) < floor:
                    continue
                centroid = cluster.centroid
                if centroid is None or centroid.size != q.size:
                    continue
                c_norm = float(np.linalg.norm(centroid))
                if c_norm == 0.0:
                    continue
                sim = float(np.dot(q, centroid)) / c_norm
                if sim < float(min_sim):
                    continue
                scored.append((sim, int(cid), (cluster.label or "").strip()))
        scored.sort(key=lambda t: t[0], reverse=True)
        n = max(1, int(top_n))
        return [(cid, label, sim) for sim, cid, label in scored[:n]]

    def is_close_to_any_cluster(
        self,
        vec: np.ndarray,
        *,
        threshold: float | None = None,
    ) -> bool:
        """``True`` if ``vec`` is cosine-close to any existing memory.

        ``threshold`` defaults to ``self._filter_threshold``; pass an
        explicit value to override per-call (the seed worker uses
        this to relax / tighten depending on candidate source).

        Uses the flat ``all_vectors`` matrix (not just cluster
        centroids) so a topic that's close to a *singleton* memory
        still counts as "we discussed that". Empty mirror -> ``False``
        so a fresh DB doesn't filter every candidate to nothing.
        """
        thr = float(threshold) if threshold is not None else self._filter_threshold
        # Persistent mode with ANN: a single nearest-neighbour query is
        # cheaper than holding the full ``all_vectors`` matrix in memory
        # and scales to an uncapped corpus.
        if self.persistent and self._rag_store is not None:
            sim, _ = self._best_match_ann(vec)
            return sim >= thr
        snapshot = self._ensure_cached()
        if snapshot.all_vectors.size == 0:
            return False
        candidate = _normalise(vec)
        if candidate.size == 0:
            return False
        if candidate.shape[0] != snapshot.all_vectors.shape[1]:
            log.debug(
                "topic_graph dimension mismatch (cand=%d store=%d)",
                int(candidate.shape[0]),
                int(snapshot.all_vectors.shape[1]),
            )
            return False
        sims = snapshot.all_vectors @ candidate
        return bool(np.any(sims >= thr))

    def best_match(
        self, vec: np.ndarray,
    ) -> tuple[float, int | None]:
        """Return ``(max_cosine, memory_id_or_None)`` for ``vec``.

        Useful for tests and for the worker's logging path so we can
        attribute *why* a candidate was rejected. ``memory_id`` is
        ``None`` when the mirror is empty.
        """
        if self.persistent and self._rag_store is not None:
            return self._best_match_ann(vec)
        snapshot = self._ensure_cached()
        if snapshot.all_vectors.size == 0:
            return 0.0, None
        candidate = _normalise(vec)
        if candidate.size == 0 or candidate.shape[0] != snapshot.all_vectors.shape[1]:
            return 0.0, None
        sims = snapshot.all_vectors @ candidate
        idx = int(np.argmax(sims))
        # ``all_member_ids`` lives in the same order as ``all_vectors``
        # because we built them in lockstep.
        return float(sims[idx]), self._all_member_ids[idx]

    def invalidate(self) -> None:
        """Drop the cached snapshot so the next read rebuilds.

        In persistent mode this also clears the warm flag so the next
        read warm-starts from SQLite again (used by the MCP
        ``force_topic_graph_rebuild`` tool, which then calls
        :meth:`rebuild`).
        """
        with self._lock:
            self._cached = None
            self._warm = False

    # ── internals ─────────────────────────────────────────────────────

    def _cache_key(self, mems: list["Memory"]) -> tuple[int, int, str]:
        """Identity tuple folding mirror size + max id + last touch.

        Cheap to compute (linear over the snapshot we already need
        for the cluster build), and tightly coupled to the mirror so
        an add / delete / touch flips at least one component.
        """
        size = len(mems)
        max_id = 0
        max_touch = ""
        for mem in mems:
            if mem.id > max_id:
                max_id = int(mem.id)
            touch = mem.last_used_at or mem.created_at or ""
            if touch and touch > max_touch:
                max_touch = touch
        # Fold thresholds so a runtime update invalidates the cache.
        thr_token = f"{self._similarity:.4f}|{self._min_cluster_size}|{self._filter_threshold:.4f}"
        return size, max_id, f"{max_touch}|{thr_token}"

    def _ensure_cached(self) -> _CachedGraph:
        """Return a cached snapshot, rebuilding when the mirror moved."""
        # Snapshot the mirror under the store's own lock by going
        # through ``iter_by_kind`` for every kind we care about would
        # be expensive; the consolidator-style read of a flat list is
        # enough. We intentionally include every kind because the
        # graph's purpose is "what topic territory have we covered" --
        # excluding e.g. ``self_tagged`` would let the seed worker
        # propose seeds Aiko has explicitly anchored as her own.
        memory_store = self._memory_store
        # Use the public mirror snapshot via locks. ``MemoryStore``
        # exposes ``iter_by_*`` helpers but not "all"; reach into
        # ``_mirror`` under its own lock explicitly. This is a
        # documented in-process touch (the same pattern
        # :class:`MemoryConsolidator` uses).
        with memory_store._lock:  # type: ignore[attr-defined]
            mems = [
                m for m in memory_store._mirror.values()  # type: ignore[attr-defined]
                if m.embedding is not None and m.embedding.size > 0
                and topic_member_eligible(m)
            ]

        key = self._cache_key(mems)
        with self._lock:
            cached = self._cached
            if cached is not None and cached.cache_key == key:
                return cached

        meta: dict = {}
        clusters_raw = _cluster_memories_adaptive(
            mems,
            min_size=self._min_cluster_size,
            floor=self._similarity,
            meta=meta,
        )
        self._last_k = _adaptive_k(len(mems)) if mems else 0
        self._last_resolution = float(meta.get("resolution", 0.0))
        self._last_algorithm = str(meta.get("algorithm", "mutual_knn_louvain"))
        clusters: list[TopicCluster] = []
        for idx, group in enumerate(clusters_raw):
            head = group[0]
            member_ids = tuple(int(m.id) for m in group)
            kinds = tuple(str(m.kind) for m in group)
            centroid = self._compute_centroid(group)
            clusters.append(
                TopicCluster(
                    cluster_id=idx,
                    representative_id=int(head.id),
                    summary=_trim_summary(head.content or ""),
                    member_ids=member_ids,
                    member_kinds=kinds,
                    centroid=centroid,
                )
            )

        if mems:
            all_vectors = np.stack(
                [_normalise(m.embedding) for m in mems], axis=0,
            )
            self._all_member_ids: list[int] = [int(m.id) for m in mems]
        else:
            all_vectors = np.zeros((0, 0), dtype=np.float32)
            self._all_member_ids = []

        snapshot = _CachedGraph(
            cache_key=key,
            clusters=tuple(clusters),
            all_vectors=all_vectors,
        )
        with self._lock:
            self._cached = snapshot
        log.debug(
            "topic_graph rebuilt: %d memories -> %d clusters "
            "(k=%d floor=%.2f algo=%s res=%.2f)",
            len(mems),
            len(clusters),
            self._last_k,
            self._similarity,
            self._last_algorithm,
            self._last_resolution,
        )
        return snapshot

    @staticmethod
    def _compute_centroid(group: list["Memory"]) -> np.ndarray:
        """Mean of the cluster's unit vectors, re-normalised. Empty
        clusters return an empty array."""
        if not group:
            return np.zeros(0, dtype=np.float32)
        vecs = [_normalise(m.embedding) for m in group if m.embedding is not None]
        if not vecs:
            return np.zeros(0, dtype=np.float32)
        stacked = np.stack(vecs, axis=0)
        mean = stacked.mean(axis=0)
        return _normalise(mean)

    # ── persistent / incremental mode ──────────────────────────────────

    def _snapshot_mirror(self) -> list["Memory"]:
        """Embedded-memory snapshot taken under the *store* lock only
        (never while holding the topic-graph lock), so the two locks are
        always acquired in a single, consistent order."""
        ms = self._memory_store
        with ms._lock:  # type: ignore[attr-defined]
            return [
                m
                for m in ms._mirror.values()  # type: ignore[attr-defined]
                if m.embedding is not None and m.embedding.size > 0
                and topic_member_eligible(m)
            ]

    def _best_match_ann(self, vec: np.ndarray) -> tuple[float, int | None]:
        try:
            hits = self._rag_store.knn_memories(_normalise(vec), top_k=16)
        except Exception:
            log.debug("best_match_ann failed", exc_info=True)
            return 0.0, None
        if not hits:
            return 0.0, None
        for mid, sim in hits:
            if topic_member_eligible(self._memory_store.get(int(mid))):
                return float(sim), int(mid)
        return 0.0, None

    def _ensure_warm(self) -> None:
        """Warm the live state without doing heavy work under the lock.

        Tries a cheap SQLite warm-start first; only falls back to a full
        :meth:`rebuild` (heavy, lock released) when there is no persisted
        state at all (fresh install / first run after the upgrade).
        """
        with self._lock:
            if self._warm:
                return
        clusters: list = []
        assignments: dict[int, int] = {}
        try:
            clusters, assignments = self._cluster_store.load_all()  # type: ignore[union-attr]
        except Exception:
            log.warning("topic_graph warm-start load failed", exc_info=True)
        if clusters:
            eligible = {m.id: m for m in self._snapshot_mirror()}
            live: dict[int, _LiveCluster] = {}
            for row in clusters:
                centroid = (
                    _normalise(row.centroid)
                    if getattr(row.centroid, "size", 0)
                    else np.zeros(0, dtype=np.float32)
                )
                live[row.cluster_id] = _LiveCluster(
                    cluster_id=row.cluster_id,
                    centroid=centroid,
                    member_ids=set(),
                    label=row.label,
                )
            assign: dict[int, int] = {}
            for mid, cid in assignments.items():
                cluster = live.get(cid)
                if cluster is not None and int(mid) in eligible:
                    cluster.member_ids.add(int(mid))
                    assign[int(mid)] = cid
            live = {cid: c for cid, c in live.items() if c.member_ids}
            for cluster in live.values():
                members = [eligible[mid] for mid in cluster.member_ids]
                cluster.centroid = self._compute_centroid(members)
                if not cluster.label:
                    cluster.use_member_title(members)
            if assign != assignments:
                try:
                    self._cluster_store.replace_all(
                        [_LiveClusterToRow(c) for c in live.values()], assign)
                except Exception:
                    log.debug("warm-start source cleanup persist failed", exc_info=True)
            with self._lock:
                if not self._warm:
                    self._live = live
                    self._assignment = assign
                    self._member_vectors = {
                        mid: self._vector_key(eligible[mid]) for mid in assign
                    }
                    self._warm = True
            log.debug("topic_graph warm-start: %d clusters from store", len(live))
            return
        # No persisted graph yet -> full build (also persists).
        self.rebuild()

    def rebuild(self) -> int:
        """Full batch re-cluster from the memory mirror (the heavy path).

        Routes through LanceDB ANN above ``_ANN_REBUILD_THRESHOLD`` rows
        (sparse, ``O(n*k)``) and the dense in-memory matrix below it.
        Recomputes centroids + memberships, persists the whole graph via
        :meth:`TopicClusterStore.replace_all`, and swaps the live state in
        under the lock. Returns the number of clusters. No-op (returns
        current cluster count) when not in persistent mode.
        """
        if not self.persistent:
            return len(self.topic_clusters())
        mems = self._snapshot_mirror()
        n = len(mems)
        clusters_raw: list[list["Memory"]] = []
        used_ann = False
        meta: dict = {}
        if self._rag_store is not None and n >= _ANN_REBUILD_THRESHOLD:
            try:
                self._rag_store.ensure_vector_index()
            except Exception:
                log.debug("ensure_vector_index during rebuild failed", exc_info=True)
            clusters_raw = _cluster_memories_ann(
                mems, self._rag_store,
                min_size=self._min_cluster_size, floor=self._similarity,
                meta=meta,
            )
            used_ann = bool(clusters_raw) or n == 0
        if not used_ann:
            meta = {}
            clusters_raw = _cluster_memories_adaptive(
                mems, min_size=self._min_cluster_size, floor=self._similarity,
                meta=meta,
            )
        self._last_k = _adaptive_k(n) if n else 0
        self._last_resolution = float(meta.get("resolution", 0.0))
        self._last_algorithm = str(meta.get("algorithm", "mutual_knn_louvain"))

        live: dict[int, _LiveCluster] = {}
        assignment: dict[int, int] = {}
        rows: list = []
        for idx, group in enumerate(clusters_raw, start=1):
            member_ids = {int(m.id) for m in group}
            centroid = self._compute_centroid(group)
            live[idx] = _LiveCluster(
                cluster_id=idx, centroid=centroid,
                member_ids=member_ids,
            )
            live[idx].use_member_title(group)
            for mid in member_ids:
                assignment[mid] = idx
            rows.append(_LiveClusterToRow(live[idx]))
        try:
            self._cluster_store.replace_all(rows, assignment)  # type: ignore[union-attr]
        except Exception:
            log.warning("topic_graph rebuild persist failed", exc_info=True)
        with self._lock:
            self._live = live
            self._assignment = assignment
            self._member_vectors = {
                int(m.id): self._vector_key(m) for m in mems if int(m.id) in assignment
            }
            self._warm = True
        log.info(
            "topic_graph batch rebuild: %d memories -> %d clusters "
            "(k=%d floor=%.2f algo=%s res=%.2f ann=%s)",
            n, len(live), self._last_k, self._similarity,
            self._last_algorithm, self._last_resolution, used_ann,
        )
        return len(live)

    def on_memory_added(self, memory: "Memory") -> None:
        """Incrementally place a freshly-added memory (no full rebuild).

        Assigns to the nearest cluster centroid when the cosine clears
        ``assign_threshold``; otherwise leaves the memory unclustered
        (the next batch refit folds it in). Updates the centroid as a
        running unit-norm mean and persists just the touched rows.
        """
        if not self.persistent:
            return
        # F10g: derived artifacts (topic digests) never join clusters.
        if not topic_member_eligible(memory):
            return
        emb = getattr(memory, "embedding", None)
        if emb is None or getattr(emb, "size", 0) == 0:
            return
        self._ensure_warm()
        vec = _normalise(emb)
        mid = int(memory.id)
        key = self._vector_key(memory)
        with self._lock:
            known = mid in self._member_vectors
            unchanged = known and self._member_vectors[mid] == key
        if unchanged:
            return
        if known:
            self.on_memory_updated(memory)
            return
        with self._lock:
            best_cid: int | None = None
            best_sim = -1.0
            for cid, cluster in self._live.items():
                if cluster.centroid.size != vec.size:
                    continue
                sim = float(np.dot(cluster.centroid, vec))
                if sim > best_sim:
                    best_sim, best_cid = sim, cid
            if best_cid is not None and best_sim >= self._assign_threshold:
                cluster = self._live[best_cid]
                size = len(cluster.member_ids)
                cluster.member_ids.add(mid)
                # Running mean: keeps the centroid representative without
                # re-reading every member vector.
                if cluster.centroid.size == vec.size and size > 0:
                    cluster.centroid = _normalise(
                        (cluster.centroid * size + vec) / (size + 1)
                    )
                else:
                    cluster.centroid = vec
                self._assignment[mid] = best_cid
                row = _LiveClusterToRow(cluster)
                store = self._cluster_store
            else:
                store = None
                row = None
            self._member_vectors[mid] = key
        if store is not None and row is not None:
            try:
                store.upsert_cluster(row)
                store.set_assignment(mid, row.cluster_id)
            except Exception:
                log.debug("on_memory_added persist failed", exc_info=True)
            # A normalized centroid times member count is not a vector sum.
            # Recompute the exact mean after a genuinely new point, avoiding
            # drift from incremental renormalization and duplicate callbacks.
            self._refresh_centroid(row.cluster_id)

    def on_memory_deleted(self, memory_id: int) -> None:
        """Drop a deleted memory from the live graph + persisted store.

        Removes the member from its cluster (dropping an empty cluster)
        and recomputes the remaining centroid from current source vectors.
        """
        if not self.persistent:
            return
        mid = int(memory_id)
        drop_cluster: int | None = None
        touched: _LiveCluster | None = None
        with self._lock:
            self._member_vectors.pop(mid, None)
            cid = self._assignment.pop(mid, None)
            if cid is not None:
                cluster = self._live.get(cid)
                if cluster is not None:
                    cluster.member_ids.discard(mid)
                    if not cluster.member_ids:
                        drop_cluster = cid
                        self._live.pop(cid, None)
                    else:
                        touched = cluster
        store = self._cluster_store
        try:
            store.delete_assignment(mid)  # type: ignore[union-attr]
            if drop_cluster is not None:
                store.delete_cluster(drop_cluster)  # type: ignore[union-attr]
            elif touched is not None:
                store.upsert_cluster(_LiveClusterToRow(touched))  # type: ignore[union-attr]
        except Exception:
            log.debug("on_memory_deleted persist failed", exc_info=True)
        if touched is not None:
            self._refresh_centroid(touched.cluster_id)

    @property
    def _pending_unclustered(self) -> int:
        """Compatibility for the graph snapshot and MCP diagnostics."""
        return self.pending_count()

    def pending_count(self) -> int:
        """Number of memories added since the last batch refit that did
        not fit any existing cluster (drives the worker's refit trigger)."""
        with self._lock:
            # A refit seeds fingerprints only for assigned members. Incremental
            # arrivals also get a fingerprint while waiting for a home. Removing
            # or moving one retires its pressure without a second mutable count.
            return len(self._member_vectors) - len(self._assignment)

    def cluster_id_for(self, memory_id: int) -> int | None:
        """Return the cluster a memory currently belongs to, or ``None``.

        Used by the F10b cluster-aware RAG diversity re-rank
        (:class:`app.core.rag.rag_retriever.RagRetriever`) to look up the
        topic of each surfaced memory so no single dense cluster can
        monopolise the top-k. Read-only and O(1) against the warm
        ``_assignment`` map -- it deliberately does **not** trigger a
        warm-start / rebuild so the retrieval hot path stays cheap; if the
        graph hasn't been warmed yet (or the row is unclustered) it simply
        returns ``None`` and the caller treats that hit as un-capped that
        turn. Always ``None`` in the non-persistent/in-memory mode, where
        there is no stable cluster identity to map onto.
        """
        if not self.persistent:
            return None
        try:
            mid = int(memory_id)
        except (TypeError, ValueError):
            return None
        with self._lock:
            cid = self._assignment.get(mid)
        return int(cid) if cid is not None else None

    def set_cluster_label(self, cluster_id: int, label: str, *,
                          expected: TopicCluster | None = None) -> bool:
        """Set an (LLM-generated) label on a live cluster and persist it.

        Used by the F10a :class:`ClusterLabelWorker` to replace the
        heuristic first-sentence label with a concise topic name. Returns
        ``True`` when a live cluster matched ``cluster_id``. No-op (returns
        ``False``) in the non-persistent/in-memory mode -- there the label
        is derived per-build from the representative's content and there is
        no stable cluster identity to attach an override to.
        """
        if not self.persistent:
            return False
        clean = (label or "").strip()
        if not clean:
            return False
        row = None
        with self._lock:
            cluster = self._live.get(int(cluster_id))
            if cluster is None:
                return False
            if expected is not None and (cluster.member_ids != set(expected.member_ids)
                                         or cluster.label != expected.summary):
                return False
            if cluster.label == clean and cluster.label_source_id is None:
                return True
            cluster.label = clean
            cluster.label_source_id = None
            row = _LiveClusterToRow(cluster)
        store = self._cluster_store
        if store is not None and row is not None:
            try:
                store.upsert_cluster(row)
            except Exception:
                log.debug("set_cluster_label persist failed", exc_info=True)
        return True

    def _live_to_topic_clusters_locked(
        self, cluster_ids: set[int] | None = None,
    ) -> list[TopicCluster]:
        """Build the public ``TopicCluster`` list from live state.

        Joins member ids back to the mirror for representative / summary /
        kinds (cheap, ``O(members)``). Called with ``self._lock`` held;
        ``memory_store.get`` acquires the store lock (TG->MS order, never
        the inverse), so this is deadlock-safe."""
        get = self._memory_store.get
        out: list[TopicCluster] = []
        for cid, cluster in self._live.items():
            if cluster_ids is not None and cid not in cluster_ids:
                continue
            if len(cluster.member_ids) < self._min_cluster_size:
                continue
            members = [m for m in (get(mid) for mid in cluster.member_ids)
                       if topic_member_eligible(m)]
            if len(members) < self._min_cluster_size:
                continue
            members.sort(
                key=lambda m: (float(m.salience), int(m.use_count)), reverse=True
            )
            head = members[0]
            out.append(
                TopicCluster(
                    cluster_id=cid,
                    representative_id=int(head.id),
                    summary=cluster.label or _trim_summary(head.content or ""),
                    member_ids=tuple(int(m.id) for m in members),
                    member_kinds=tuple(str(m.kind) for m in members),
                    centroid=cluster.centroid,
                )
            )
        out.sort(key=lambda c: len(c.member_ids), reverse=True)
        return out


def _LiveClusterToRow(cluster: "_LiveCluster"):
    from app.core.conversation.topic_cluster_store import ClusterRow

    return ClusterRow(
        cluster_id=cluster.cluster_id,
        label=cluster.label if cluster.label_source_id is None else "",
        centroid=cluster.centroid,
        size=len(cluster.member_ids),
    )


def _trim_member(text: str, *, max_chars: int) -> str:
    """Collapse whitespace and hard-cap a member's content for the UI."""
    flat = " ".join(str(text or "").split())
    if len(flat) > max_chars:
        return flat[: max_chars - 1].rstrip(",;: ") + "\u2026"
    return flat


def build_topic_graph_snapshot(
    topic_graph: "TopicGraph | None",
    memory_store: "MemoryStore | None",
    *,
    max_member_chars: int = 160,
) -> dict:
    """Serialise the K9 topic graph into a JSON-friendly dict.

    This is the single source of truth behind the ``GET /api/topic-graph``
    REST endpoint and the ``get_topic_graph`` MCP tool. It is pure (no
    I/O beyond reading the in-process mirror), so it is unit-testable
    without a full :class:`SessionController`.

    When ``topic_graph`` or ``memory_store`` is ``None`` (feature
    disabled, init failed, or memory subsystem absent) it returns an
    empty-but-valid shape with ``enabled=False`` so callers never have
    to special-case the disabled path.

    Each cluster joins its ``member_ids`` back to the live
    :class:`Memory` rows for content / kind / salience / tier; missing
    rows (deleted between cluster build and snapshot) are skipped.
    Clusters are sorted by size descending so the densest topic
    knots -- the ones most worth eyeballing -- sit at the top.
    """
    if topic_graph is None or memory_store is None:
        return {
            "enabled": False,
            "total_memories": 0,
            "total_clusters": 0,
            "clustered_memories": 0,
            "similarity": 0.0,
            "min_cluster_size": 0,
            "filter_threshold": 0.0,
            "clusters": [],
        }

    clusters_out: list[dict] = []
    clustered_memories = 0
    for cluster in topic_graph.topic_clusters():
        members: list[dict] = []
        kind_counts: dict[str, int] = {}
        for mid in cluster.member_ids:
            mem = memory_store.get(int(mid))
            if mem is None:
                continue
            kind = str(mem.kind)
            kind_counts[kind] = kind_counts.get(kind, 0) + 1
            members.append({
                "id": int(mem.id),
                "content": _trim_member(mem.content, max_chars=max_member_chars),
                "kind": kind,
                "salience": float(mem.salience),
                "tier": str(mem.tier),
            })
        if not members:
            continue
        clustered_memories += len(members)
        clusters_out.append({
            "cluster_id": int(cluster.cluster_id),
            "summary": cluster.summary,
            "size": len(members),
            "representative_id": int(cluster.representative_id),
            "kind_counts": kind_counts,
            "members": members,
            "evidence_profile": topic_evidence_profile(cluster, memory_store),
        })

    clusters_out.sort(key=lambda c: c["size"], reverse=True)

    # Total memories with a usable embedding -- the denominator for the
    # "what fraction of memory has clustered" readout in the UI header.
    total_memories = 0
    try:
        with memory_store._lock:  # type: ignore[attr-defined]
            total_memories = sum(
                1
                for m in memory_store._mirror.values()  # type: ignore[attr-defined]
                if m.embedding is not None and m.embedding.size > 0
            )
    except Exception:
        total_memories = clustered_memories

    return {
        "enabled": True,
        "total_memories": total_memories,
        "total_clusters": len(clusters_out),
        "clustered_memories": clustered_memories,
        "algorithm": str(getattr(topic_graph, "_last_algorithm", "mutual_knn_louvain")),
        "neighbors_k": int(getattr(topic_graph, "_last_k", 0)),
        "resolution": float(getattr(topic_graph, "_last_resolution", 0.0)),
        "similarity": float(getattr(topic_graph, "_similarity", 0.0)),
        "min_cluster_size": int(getattr(topic_graph, "_min_cluster_size", 0)),
        "filter_threshold": float(getattr(topic_graph, "_filter_threshold", 0.0)),
        # Persistence / incremental telemetry (v20). ``persistent`` flips
        # true once a TopicClusterStore is wired; ``pending_unclustered``
        # is how many incrementally-added memories are waiting for the
        # next batch refit to place them.
        "persistent": bool(getattr(topic_graph, "persistent", False)),
        "pending_unclustered": int(getattr(topic_graph, "_pending_unclustered", 0)),
        "clusters": clusters_out,
    }


__all__ = [
    "TopicCluster",
    "InterestEntry",
    "InterestActivity",
    "KnowledgeGapCluster",
    "TopicGraph",
    "build_topic_graph_snapshot",
]
