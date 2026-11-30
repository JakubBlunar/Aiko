"""Memory consolidation worker (K35 personality backlog).

Auto-extracted scratchpad memories accumulate near-duplicates over
weeks: the insert-time dedupe in :meth:`MemoryStore.add` only fires at
cosine ``>= 0.92`` against the mirror *at that instant*, so two
phrasings of the same fact written days apart, or anything that lands
just below the bar, both survive and quietly inflate RAG noise.

K35 is the periodic cleanup pass. One tick = one :meth:`run`:

1. **Corpus** — scratchpad-tier rows inside a recency window
   (``consolidation_lookback_days``), dropped if pinned / blank / missing
   an embedding, capped at ``consolidation_max_corpus`` (newest first).
2. **Cluster** — all-pairs NumPy cosine (same vectorised trick as F5
   :class:`app.core.memory.memory_conflict_worker.MemoryConflictWorker`).
   For each unprocessed anchor, gather rows at/above
   ``consolidation_similarity_threshold`` that share the anchor's
   ``kind`` AND are NOT flagged as contradicting by
   :func:`app.core.memory.conflict_heuristics.classify_pair` (those are
   F5's job). That star-cluster (size ``>= consolidation_min_cluster_size``)
   is one merge unit; members are marked processed so clusters don't
   chain.
3. **Merge** — pick the primary (highest ``confidence`` -> ``salience``
   -> newest), fuse the cluster's contents into ONE clean sentence via a
   rate-limited worker-LLM call, with the primary's own content as the
   deterministic fallback on any failure.
4. **Commit** — update the primary in place (merged content, re-embedded
   only if the text actually changed, salience lifted to the cluster max,
   synthesized confidence bounded by the weakest input, ``tier='long_term'``,
   ``metadata.source_ids`` provenance), then **archive** the absorbed duplicates
   (``tier='archive'``, ``metadata.consolidated_into=primary_id``).
   Archiving is reversible and mirrors how F5 demotes a conflict loser.

Distinct from F5: F5 finds *contradicting* pairs in the ``[0.80, 0.92)``
band and demotes the loser; K35 finds tight *near-duplicates* and fuses
them. The contradiction heuristic is reused only as a guard so the two
workers never fight over the same pair.

Every failure path is swallowed and logged — the worst outcome is a
skipped merge, never a corrupt row.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import numpy as np

from app.core.memory.cluster_scope import partition_by_cluster
from app.core.memory.conflict_heuristics import HEURISTIC_NO, classify_pair
from app.core.proactive.idle_worker import WorkSignal, pressure_from_count
from app.core.infra import timephrase
from app.core.memory.memory_integrity import compatible_memories, participant_survivor_current
from app.core.memory.merge_details import details_allow_merge
from app.core.memory.participant_observation import (
    has_participants, participant_source_current, participants_allow_merge,
)
from app.core.memory.memory_origin import origin_annotation

if TYPE_CHECKING:
    from app.core.infra.settings import AgentSettings, MemorySettings
    from app.core.memory.fact_check_rate_limiter import FactCheckRateLimiter
    from app.core.memory.memory_store import Memory, MemoryStore
    from app.llm.chat_client import ChatClient
    from app.llm.embedder import Embedder


log = logging.getLogger("app.memory_consolidation_worker")


_LOG_PREVIEW_CHARS = 160
_MERGE_MAX_TOKENS = 120

_JSON_OBJECT_RE = re.compile(r"\{.*\}", flags=re.DOTALL)

_SYSTEM_PROMPT = (
    "You merge several near-duplicate notes about the same thing into "
    "ONE clean sentence that keeps every distinct detail and drops the "
    "repetition. Answer with ONE JSON object on a single line and "
    'nothing else. Schema: {"merged": "<one merged sentence>"}. '
    "Keep it factual and concise; do not invent anything not present in "
    "the notes. Each note is tagged with how long ago it was recorded; "
    "when two notes disagree, prefer the more recent one."
)


def _utcnow() -> datetime:
    return timephrase.utcnow()


def _now_iso() -> str:
    return _utcnow().isoformat()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def _preview(text: str | None) -> str:
    if text is None:
        return ""
    s = str(text)
    if len(s) <= _LOG_PREVIEW_CHARS:
        return s
    return s[: _LOG_PREVIEW_CHARS - 1] + "\u2026"


@dataclass(slots=True)
class _Cluster:
    primary: "Memory"
    others: list["Memory"]

    @property
    def members(self) -> list["Memory"]:
        return [self.primary, *self.others]


class MemoryConsolidationWorker:
    """IdleWorker that fuses near-duplicate scratchpad memories."""

    name = "memory_consolidation"

    def __init__(
        self,
        *,
        memory_store: "MemoryStore",
        embedder: "Embedder",
        ollama: "ChatClient | None",
        chat_model: str | None,
        rate_limiter: "FactCheckRateLimiter",
        cancel_event: threading.Event,
        agent_settings: "AgentSettings",
        memory_settings: "MemorySettings",
        notify_memory_updated: Any | None = None,
        topic_graph_provider: Any | None = None,
        cue_store_provider: Any | None = None,
        clock: Any | None = None,
    ) -> None:
        self._memory_store = memory_store
        self._embedder = embedder
        self._ollama = ollama
        self._chat_model = chat_model
        self._rate_limiter = rate_limiter
        self._cancel_event = cancel_event
        self._agent_settings = agent_settings
        self._memory_settings = memory_settings
        self._notify_memory_updated = notify_memory_updated
        # F10j: late-bound accessor for the K9 topic graph so the
        # near-duplicate sweep can be scoped to within-cluster groups.
        self._topic_graph_provider = topic_graph_provider
        # Pooled cues drafted from a row this worker archives have to go
        # with it, or the merge leaves the duplicate question behind.
        self._cue_store_provider = cue_store_provider
        self._clock = clock or _utcnow

    # ── IdleWorker protocol ──────────────────────────────────────────

    @property
    def interval_seconds(self) -> float:
        return float(
            getattr(
                self._memory_settings,
                "consolidation_interval_seconds",
                21600,
            )
        )

    def is_ready(
        self,
        *,
        now: datetime,
        last_run_at: datetime | None,
    ) -> bool:
        return self._enabled()

    def demand(
        self,
        *,
        now: datetime,
        last_run_at: datetime | None,
    ) -> "WorkSignal | None":
        """Pressure from scratchpad rows written since the last sweep.

        The true backlog — how many near-duplicate *clusters* are
        waiting to be merged — cannot be known without doing the
        all-pairs cosine pass, which is most of ``run``. So this
        reports the cheap upstream proxy instead: a merge candidate has
        to be a scratchpad row, and a row that was already in the
        corpus last sweep was already considered. No new rows means
        nothing new to merge, and the six-hour heartbeat still comes
        round in case a threshold or a cluster boundary moved.
        """
        if not self._enabled():
            return WorkSignal(pressure=0.0, reason="disabled")
        min_cluster = max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "consolidation_min_cluster_size",
                    2,
                )
            ),
        )
        try:
            fresh = self._count_new_scratchpad(last_run_at)
        except Exception:
            log.debug(
                "memory-consolidation demand probe failed", exc_info=True,
            )
            return None
        if fresh < min_cluster:
            return WorkSignal(
                pressure=0.0, reason=f"{fresh} new rows",
            )
        return WorkSignal(
            pressure=pressure_from_count(
                fresh, saturation=max(min_cluster, 20),
            ),
            reason=f"{fresh} new rows",
            needs_llm=True,
        )

    def _count_new_scratchpad(self, since: datetime | None) -> int:
        """Scratchpad rows created after ``since`` — a mirror walk.

        Counts against the same predicate ``_snapshot_candidates``
        uses to build the corpus (unpinned, embedded, non-empty) so
        the probe cannot promise work the sweep would filter out.
        """
        rows = self._memory_store.iter_by_tier("scratchpad")
        if since is None:
            return sum(1 for m in rows if self._mergeable(m))
        count = 0
        for mem in rows:
            if not self._mergeable(mem):
                continue
            created = _parse_iso(mem.created_at)
            if created is None or created >= since:
                count += 1
        return count

    @staticmethod
    def _mergeable(mem: "Memory") -> bool:
        return (
            not getattr(mem, "pinned", False)
            and getattr(mem, "embedding", None) is not None
            and bool((mem.content or "").strip())
        )

    def run(self) -> dict[str, Any]:
        if not self._enabled():
            return {"skipped": True, "reason": "disabled"}
        if self._cancel_event.is_set():
            return {"skipped": True, "reason": "cancelled_before_start"}

        now = self._clock()
        threshold = float(
            getattr(
                self._memory_settings,
                "consolidation_similarity_threshold",
                0.90,
            )
        )
        min_cluster = max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "consolidation_min_cluster_size",
                    2,
                )
            ),
        )
        max_corpus = int(
            getattr(self._memory_settings, "consolidation_max_corpus", 1000)
        )
        max_clusters = int(
            getattr(
                self._memory_settings,
                "consolidation_max_clusters_per_run",
                20,
            )
        )

        candidates = self._snapshot_candidates(now=now, max_corpus=max_corpus)
        log.info(
            "memory-consolidation start: corpus_size=%d threshold=%.2f "
            "min_cluster=%d max_clusters=%d",
            len(candidates),
            threshold,
            min_cluster,
            max_clusters,
        )
        if len(candidates) < min_cluster:
            return {
                "skipped": True,
                "reason": "corpus_too_small",
                "corpus_size": len(candidates),
            }

        # F10j: scope the near-duplicate sweep to within topic-cluster
        # groups. When the switch is off / the graph is absent or unwarmed,
        # this is a single group == the full candidate list (legacy).
        cluster_scoped = bool(
            getattr(
                self._agent_settings,
                "cluster_scoped_memory_hygiene_enabled",
                True,
            )
        )
        graph = None
        if cluster_scoped and self._topic_graph_provider is not None:
            try:
                graph = self._topic_graph_provider()
            except Exception:
                log.debug(
                    "memory-consolidation: topic_graph_provider raised",
                    exc_info=True,
                )
                graph = None
        groups = partition_by_cluster(
            candidates, graph, enabled=cluster_scoped, min_group=min_cluster,
        )

        clusters: list[_Cluster] = []
        for group in groups:
            if len(clusters) >= max_clusters:
                break
            if len(group) < min_cluster:
                continue
            emb_matrix = np.asarray(
                [m.embedding for m in group], dtype=np.float32,
            )
            if emb_matrix.ndim != 2 or emb_matrix.shape[0] != len(group):
                log.warning(
                    "memory-consolidation: bad embedding matrix shape=%s; "
                    "skipping group",
                    emb_matrix.shape,
                )
                continue
            clusters.extend(
                self._build_clusters(
                    group,
                    emb_matrix,
                    threshold,
                    min_cluster,
                    max_clusters - len(clusters),
                )
            )
        log.info(
            "memory-consolidation: %d cluster(s) found across %d group(s) "
            "(cluster_scoped=%s)",
            len(clusters),
            len(groups),
            bool(cluster_scoped and graph is not None),
        )

        merged = 0
        absorbed_total = 0
        llm_used = 0
        for cluster in clusters:
            if self._cancel_event.is_set():
                log.info("memory-consolidation cancelled mid-merge")
                break
            ok, used_llm = self._merge_cluster(cluster, now)
            if ok:
                merged += 1
                absorbed_total += len(cluster.others)
                if used_llm:
                    llm_used += 1

        result = {
            "corpus_size": len(candidates),
            "groups": len(groups),
            "cluster_scoped": bool(cluster_scoped and graph is not None),
            "clusters": len(clusters),
            "merged": merged,
            "absorbed": absorbed_total,
            "llm_used": llm_used,
        }
        log.info("memory-consolidation done: %s", result)
        return result

    # ── corpus + clustering ──────────────────────────────────────────

    def _snapshot_candidates(
        self, *, now: datetime, max_corpus: int,
    ) -> list["Memory"]:
        """Scratchpad rows in the recency window, newest first."""
        lookback_days = int(
            getattr(self._memory_settings, "consolidation_lookback_days", 30)
        )
        cutoff = now - timedelta(days=max(0, lookback_days))
        try:
            rows = self._memory_store.iter_by_tier("scratchpad")
        except Exception:
            log.debug("memory-consolidation: iter_by_tier raised", exc_info=True)
            return []
        usable: list["Memory"] = []
        for mem in rows:
            if getattr(mem, "pinned", False):
                continue
            if getattr(mem, "embedding", None) is None:
                continue
            if not (mem.content or "").strip():
                continue
            created = _parse_iso(mem.created_at)
            if created is not None and created < cutoff:
                continue
            usable.append(mem)
        usable.sort(key=lambda m: m.created_at or "", reverse=True)
        return usable[: max(1, int(max_corpus))]

    def _build_clusters(
        self,
        candidates: list["Memory"],
        emb_matrix: np.ndarray,
        threshold: float,
        min_cluster: int,
        max_clusters: int,
    ) -> list[_Cluster]:
        processed: set[int] = set()
        clusters: list[_Cluster] = []
        for i, anchor in enumerate(candidates):
            if i in processed:
                continue
            if len(clusters) >= max_clusters:
                break
            sims = emb_matrix[i + 1:] @ emb_matrix[i]
            band_idx = np.nonzero(sims >= threshold)[0]
            member_idx: list[int] = []
            for offset_j in band_idx.tolist():
                j = i + 1 + int(offset_j)
                if j in processed:
                    continue
                cand = candidates[j]
                if cand.kind != anchor.kind:
                    continue
                if any(not compatible_memories(candidates[k], cand, consolidation=True)
                       or classify_pair(candidates[k].content, cand.content).label != HEURISTIC_NO
                       for k in (i, *member_idx)):
                    continue
                member_idx.append(j)
            if len(member_idx) + 1 < min_cluster:
                continue
            processed.add(i)
            for j in member_idx:
                processed.add(j)
            group = [anchor, *(candidates[j] for j in member_idx)]
            primary = self._pick_primary(group)
            others = [m for m in group if m.id != primary.id]
            clusters.append(_Cluster(primary=primary, others=others))
        return clusters

    @staticmethod
    def _pick_primary(group: list["Memory"]) -> "Memory":
        def key(m: "Memory") -> tuple[float, float, str]:
            return (
                float(getattr(m, "confidence", 0.7)),
                float(getattr(m, "salience", 0.5)),
                m.created_at or "",
            )

        return max(group, key=key)

    # ── merge ────────────────────────────────────────────────────────

    def _merge_cluster(
        self, cluster: _Cluster, now: datetime,
    ) -> tuple[bool, bool]:
        """Fuse one cluster into its primary. Returns (committed, used_llm)."""
        primary = cluster.primary
        group = cluster.members
        if any(not participants_allow_merge(primary, m, keep_first=True) for m in cluster.others):
            return (False, False)
        when_iso = now.isoformat() if isinstance(now, datetime) else _now_iso()

        from app.core.memory.memory_integrity import merge_source_key
        from app.core.concepts.concept_evidence_lineage import consolidation_lineage

        revisions = {m.id: merge_source_key(m) for m in group}
        history = consolidation_lineage(group)

        merged_text, used_llm = self._compose_merge(group, primary, now)
        merged_text = (merged_text or "").strip() or primary.content
        if any(not details_allow_merge(m.content, merged_text) for m in group):
            return (False, used_llm)
        text_changed = merged_text != primary.content

        source_ids = sorted({int(m.id) for m in group})
        salience_max = max(float(getattr(m, "salience", 0.5)) for m in group)
        confidence_min = min(float(getattr(m, "confidence", 0.7)) for m in group)

        new_embedding = None
        if text_changed:
            try:
                new_embedding = self._embedder.embed(merged_text)
            except Exception:
                log.debug(
                    "memory-consolidation: re-embed failed, keeping primary "
                    "vector + content",
                    exc_info=True,
                )
                # Without a fresh vector the merged text would have a
                # stale embedding; fall back to the primary's own text.
                merged_text = primary.content
                text_changed = False

        from app.core.concepts.concept_support import memory_revision

        # A correction arriving during composition must not be overwritten by
        # text or provenance derived from an earlier version of that source.
        for memory in group:
            current = self._memory_store.get(memory.id)
            if (current is None or merge_source_key(current) != revisions[memory.id]
                    or not participant_source_current(current, self._memory_store)):
                log.info("memory-consolidation deferred: source changed id=%s", memory.id)
                return (False, used_llm)

        try:
            committed = self._memory_store.update(
                primary.id,
                content=merged_text if text_changed else None,
                embedding=new_embedding,
                salience=salience_max,
                confidence=confidence_min if text_changed else primary.confidence,
                tier="long_term",
                metadata={
                    "source_ids": source_ids,
                    "source_revisions": {str(m.id): memory_revision(m) for m in group},
                    "consolidated_at": when_iso,
                    "consolidation_lineage": history,
                },
                metadata_merge=True,
            )
            if committed is None:
                return (False, used_llm)
        except Exception:
            log.warning(
                "memory-consolidation: primary update failed id=%s",
                primary.id,
                exc_info=True,
            )
            return (False, used_llm)

        committed_key = merge_source_key(committed) if has_participants(committed) else None
        self._notify(primary.id)

        absorbed: list[int] = []
        for mem in cluster.others:
            current = self._memory_store.get(mem.id)
            if (current is None or merge_source_key(current) != revisions[mem.id]
                    or not participant_source_current(current, self._memory_store)
                    or not participant_survivor_current(self._memory_store, primary.id,
                                                        committed_key)):
                log.info("memory-consolidation kept changed source id=%s", mem.id)
                continue
            try:
                self._memory_store.update(
                    mem.id,
                    tier="archive",
                    metadata={
                        "consolidated_into": int(primary.id),
                        "consolidated_at": when_iso,
                    },
                    metadata_merge=True,
                )
            except Exception:
                log.debug(
                    "memory-consolidation: archive failed id=%s",
                    mem.id,
                    exc_info=True,
                )
                continue
            absorbed.append(int(mem.id))
            self._notify(mem.id)

        self._retire_cues_for(absorbed)

        log.info(
            "memory-consolidation merged: primary=%s absorbed=%s llm=%s "
            "text_changed=%s content=%r",
            primary.id,
            absorbed,
            used_llm,
            text_changed,
            _preview(merged_text),
        )
        return (True, used_llm)

    def _compose_merge(
        self, group: list["Memory"], primary: "Memory", now: datetime,
    ) -> tuple[str, bool]:
        """Return (merged_text, used_llm). Falls back to primary content."""
        fallback = primary.content
        if any(map(has_participants, group)) or self._ollama is None or not self._chat_model:
            return (fallback, False)
        if not self._rate_limiter.allow(now):
            log.info(
                "memory-consolidation: LLM merge skipped (rate-limited) "
                "primary=%s",
                primary.id,
            )
            return (fallback, False)
        # K-time9: age-tag each note so the merge LLM can prefer the
        # freshest detail when two notes disagree (the system prompt tells
        # it to). format_memory_block appends "(N days ago)" / temporal tags.
        notes = "\n".join(timephrase.format_memory_line(m, now) + " " + origin_annotation(m)
                          for m in group)
        user_content = f"Notes to merge:\n{notes}"
        try:
            content, _usage = self._ollama.chat_json(
                [
                    {"role": "system", "content": timephrase.today_anchor(now) + "\n"
                     + _SYSTEM_PROMPT + " Preserve each subject and source role.\n"
                     + timephrase.STORED_TEXT_TIME_RULE},
                    {"role": "user", "content": user_content},
                ],
                model=self._chat_model,
                options={"temperature": 0.2, "num_predict": _MERGE_MAX_TOKENS},
                format_json=True,
                # Merging near-duplicate notes is a judgement call (which
                # facts survive, how to phrase the union); reasoning helps.
                # num_predict stays the answer budget — the client adds
                # think headroom for the trace.
                think=True,
                surface="memory_consolidation",
            )
        except Exception:
            log.debug("memory-consolidation: LLM merge raised", exc_info=True)
            return (fallback, False)
        merged = self._parse_merged(content)
        if not merged or timephrase.has_relative_deictic(merged):
            return (fallback, False)
        return (merged, True)

    @staticmethod
    def _parse_merged(raw: str | None) -> str:
        match = _JSON_OBJECT_RE.search(raw or "")
        if match is None:
            return ""
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return ""
        if not isinstance(parsed, dict):
            return ""
        value = parsed.get("merged")
        if not isinstance(value, str) or value.strip().lower() in {"null", "none"}:
            return ""
        return value.strip()

    # ── helpers ──────────────────────────────────────────────────────

    def _enabled(self) -> bool:
        return bool(
            getattr(self._agent_settings, "memory_consolidation_enabled", True)
        )

    def _retire_cues_for(self, absorbed: list[int]) -> None:
        """Take the absorbed rows' pooled cues down with them."""
        if not absorbed or self._cue_store_provider is None:
            return
        try:
            store = self._cue_store_provider()
        except Exception:
            log.debug("memory-consolidation: cue store unavailable", exc_info=True)
            return
        if store is None:
            return
        try:
            store.retire_for_sources(absorbed)
        except Exception:
            log.debug("memory-consolidation: cue retire failed", exc_info=True)

    def _notify(self, memory_id: int) -> None:
        if self._notify_memory_updated is None:
            return
        try:
            self._notify_memory_updated({"memory_id": int(memory_id)})
        except Exception:
            log.debug(
                "memory-consolidation: notify_memory_updated raised",
                exc_info=True,
            )


__all__ = ["MemoryConsolidationWorker"]
