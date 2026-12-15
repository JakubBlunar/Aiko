"""L2 concept synthesis worker (the incremental proposer).

An :class:`~app.core.proactive.idle_worker.IdleWorker` that mines
candidate identity concepts for two subjects -- the user (from topic
clusters) and Aiko herself (from her ``self`` / ``reflection`` /
``diary`` memories) -- and writes them as ``status="candidate"`` concepts
(promotion to ``active`` is L3's job; this worker never promotes).

**Incremental by design.** Aiko runs intermittently (off overnight), so
a weekly single pass would fire unpredictably and, when it did, process
the whole corpus in one long run. Instead this worker runs regularly
(default 30 min) and does a small bounded batch each time, using
``kv_meta`` signatures to only (re)process material that actually
changed:

- ``concept_synth.cluster_sigs`` -> ``{rep_id: {"size", "label"}}`` keyed
  by the stable representative-member id (survives topic-graph refits).
- ``concept_synth.aiko_sig`` -> ``{"count", "max_id"}`` over the aiko-self
  population.

Each run pulls full content only for up to ``max_clusters_per_run`` dirty
clusters (the rest of the map rides along as cheap labels for
cross-cluster reasoning) and caps the aiko batch at ``max_aiko_memories``.
Once caught up, ``run()`` is a fast no-op with zero LLM calls. Selection
is dispatched by ``ProposerSpec.population`` so the worker body stays
kind/subject-agnostic.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

import numpy as np

from app.core.concepts.proposers.grounding import source_check_declined
from app.core.concepts.proposers import (
    AIKO_SELF_KINDS,
    CONCEPT_PROPOSERS,
    CandidateProposal,
    ExistingConcept,
    FocusCluster,
    NarrativeCandidate,
    ProposerContext,
    ProposerSpec,
    TensionBase,
)
from app.core.concepts.concept_dedupe import DEDUPE_COS, find_duplicate, vector_cosine
from app.core.world.pursuit_activities import LABEL_ACTIVITIES
from app.core.concepts.concept_drift import is_material_relabel
from app.core.concepts.concept_evidence_admission import (
    ADMISSION_COS,
    MAX_SOURCES,
    Admission,
    admit,
    load_fit_sample,
    save_fit_sample,
)
from app.core.concepts.concept_event_store import ConceptEvent
from app.core.concepts.generalization_reviews import GeneralizationReviewMixin
from app.core.concepts.concept_source_policy import ConceptSourcePolicyMixin
from app.core.concepts.concept_kinds import core_lane_kinds
from app.core.concepts.concept_meta_depth import (
    MAX_GENERALIZATION_DEPTH,
    descendant_ids,
    generalization_support_depth,
    meta_depth,
    would_cycle,
)
from app.core.concepts.concept_surfacing import engagement_baseline
from app.core.concepts.concept_store import Concept, ConceptEdge
from app.core.concepts.concept_synthesis_inputs import select_memory_batch
from app.core.concepts.concept_synthesis_routing import (
    DISTINCTION_COS, ROUTING_RULE, SynthesisCallFailed, SynthesisRoutingMixin,
)
from app.core.concepts.surfacing_conduct import (
    CONDUCT_LAST_RUN_KEY,
    detect_conduct,
    map_user_topic_counts,
    save_conduct_snapshot,
)
from app.core.infra import timephrase
from app.core.proactive.idle_worker import SLEEP_CONTINUE, WorkSignal, pressure_from_count

if TYPE_CHECKING:
    from app.core.concepts.concept_event_store import ConceptEventStore
    from app.core.concepts.concept_store import ConceptStore
    from app.core.conversation.topic_graph import TopicGraph
    from app.core.infra.agent_settings import AgentSettings
    from app.core.memory.memory_store import MemoryStore

log = logging.getLogger("app.concept_synthesis_worker")

_JSON_OBJECT_RE = re.compile(r"\{.*\}", flags=re.DOTALL)

# Cosine threshold above which a fresh proposal is treated as the same
# candidate as an existing concept (dedupe -> reinforce instead of add).
#
# Was 0.9, which turned out to be a dead threshold: over a month of real
# use, *no* pair of same-(kind, subject) concepts ever reached it, so the
# guard never once fired and every paraphrase twin landed as its own row.
# See ``concept_dedupe`` for the measurement behind 0.86 and for why the
# number now lives there: L30's graduation path is a second caller, and
# two independently-tuned dedupe bars would drift apart quietly.
# Re-exported under the old name because it is cited across the docs and
# read by the L22 quality report.
_DEDUPE_COS = DEDUPE_COS
# Answer-token budget per proposer LLM call. Sized generously because a
# reasoning-capable maintenance model (e.g. qwen3.x) can spend a large,
# variable preamble on visible chain-of-thought *before* the ``{"concepts":
# [...]}`` array, and several proposers emit multiple concepts with full
# rationales in one object -- a tight cap truncates the array mid-object and
# the batch fails to parse (the salvage pass recovers complete leading objects,
# but a roomy budget avoids losing the tail in the first place). This is an
# idle worker, so the extra tokens cost latency we don't feel.
_MAX_TOKENS = 4096
_TEMPERATURE = 0.6

# How many existing concepts a proposer prompt may list. See
# ``_existing_for``: this block is what lets the model reinforce an
# existing concept by id rather than minting a near-duplicate, so it has
# to be long enough to contain the right one and short enough that the
# model reads it as a list to check against rather than a corpus to
# imitate. Selection is by relevance, so the cap only has to cover the
# concepts plausibly about the material in front of it.
_MAX_EXISTING = 40

_KV_CLUSTER_SIGS = "concept_synth.cluster_sigs"
_KV_AIKO_SIG = "concept_synth.aiko_sig"
_TOPIC_DIGEST_PREFIX = "aiko.topic_digest."


def _now_iso() -> str:
    return timephrase.utcnow().isoformat()


def _parse_iso(value: str | None) -> datetime | None:
    """Best-effort ISO-8601 -> aware ``datetime`` (``None`` on junk). Used by
    the L14 span computation to measure how much time an aspiration covers."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _salvage_concepts(text: str) -> list[dict[str, Any]]:
    """Recover complete concept objects from a truncated JSON response.

    When the proposer hits its ``num_predict`` cap the ``"concepts": [...]``
    array is cut off inside the last object, so :func:`json.loads` on the
    whole blob fails. This walks the characters after the array's opening
    ``[``, tracks brace depth (string-/escape-aware), and parses each
    fully-closed ``{...}`` object on its own. The trailing incomplete
    object is dropped; everything before it is preserved.
    """
    if not text:
        return []
    key_pos = text.find('"concepts"')
    bracket = text.find("[", key_pos if key_pos >= 0 else 0)
    if bracket < 0:
        return []
    # The source verdict precedes the array. Retain it even when the last
    # candidate is cut off and we can only recover the earlier objects.
    first = text.find("{")
    if 0 <= first < key_pos:
        try:
            header = json.loads(text[first:bracket] + "[]}")
        except ValueError:
            header = None
        if source_check_declined(header):
            return []
    out: list[dict[str, Any]] = []
    depth = 0
    start = -1
    in_str = False
    escape = False
    for i in range(bracket + 1, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                fragment = text[start : i + 1]
                try:
                    obj = json.loads(fragment)
                    if isinstance(obj, dict):
                        out.append(obj)
                except Exception:
                    pass
                start = -1
        elif ch == "]" and depth == 0:
            break
    return out


class ConceptSynthesisWorker(
    GeneralizationReviewMixin, ConceptSourcePolicyMixin, SynthesisRoutingMixin,
):
    """Idle worker that proposes candidate identity concepts."""

    name = "concept_synthesis"
    # Consolidation can continue during sleep; it does not invent waking activity.
    sleep_policy = SLEEP_CONTINUE

    def __init__(
        self,
        *,
        concept_store: "ConceptStore",
        topic_graph: "TopicGraph",
        memory_store: "MemoryStore",
        embedder: Any,
        ollama: Any,
        chat_model: str,
        cancel_event: threading.Event,
        agent_settings: "AgentSettings",
        memory_settings: Any,
        kv_get: Callable[[str], str | None],
        kv_set: Callable[[str, str], None],
        clock: Callable[[], datetime] | None = None,
        notify_concept_added: Callable[[dict[str, Any]], None] | None = None,
        user_display_name_provider: Callable[[], str] | None = None,
        assistant_display_name_provider: Callable[[], str] | None = None,
        concept_event_store: "ConceptEventStore | None" = None,
        user_profile_store: Any = None,
        style_signal_store: Any = None,
        user_id_provider: Callable[[], str] | None = None,
        surfacing_outcome_store_provider: Callable[[], Any] | None = None,
        user_vector_rows_provider: (
            Callable[[int, int], list[tuple[str, Any]]] | None
        ) = None,
        learning_store: Any = None,
    ) -> None:
        self._concept_store = concept_store
        self._concept_event_store = concept_event_store
        self._topic_graph = topic_graph
        self._memory_store = memory_store
        self._embedder = embedder
        self._ollama = ollama
        self._chat_model = chat_model
        self._cancel_event = cancel_event
        self._agent_settings = agent_settings
        self._memory_settings = memory_settings
        self._kv_get = kv_get
        self._kv_set = kv_set
        self._clock = clock or timephrase.utcnow
        self._notify_concept_added = notify_concept_added
        self._user_name_provider = user_display_name_provider
        self._assistant_name_provider = assistant_display_name_provider
        # L23: optional style-signal sources for the communication-style pass.
        # All optional -> when absent the digest is empty and the pass still
        # runs on anchors + clusters (keeps tests / cold installs working).
        self._user_profile_store = user_profile_store
        self._style_signal_store = style_signal_store
        self._user_id_provider = user_id_provider
        # K81: resolved lazily -- the L37 ledger store is built after this
        # worker (idle-workers init runs after speaking-workers init), so a
        # provider avoids a construction-order coupling. ``None`` (or a
        # provider that returns ``None``) simply skips the taste pass.
        self._surfacing_outcome_store_provider = surfacing_outcome_store_provider
        self._user_vector_rows_provider = user_vector_rows_provider
        # L17d: the learning-event spine. ``None`` (no concept layer, or an
        # install predating L17c) simply skips the self-correction pass -- it
        # is the one pass whose raw material is her own recorded history.
        self._learning_store = learning_store
        self._llm_calls = 0
        # P36: the previous pass's stats double as this worker's demand
        # signal. See :meth:`demand`.
        self._last_stats: dict[str, Any] | None = None
        self._run_lock = threading.Lock()

    @staticmethod
    def _resolve_name(
        provider: Callable[[], str] | None, fallback: str
    ) -> str:
        """Best-effort display-name lookup; keeps synthesis running with a
        generic fallback if the provider errors or returns blank."""
        if provider is None:
            return fallback
        try:
            name = (provider() or "").strip()
        except Exception:
            return fallback
        return name or fallback

    def _proposer_context(self) -> ProposerContext:
        user_name = self._resolve_name(self._user_name_provider, "")
        assistant_name = self._resolve_name(self._assistant_name_provider, "Aiko")
        naming = (
            f"In the label and rationale, use {user_name} when referring to the person chatting "
            f"with {assistant_name}. For example, 'the user said' becomes '{user_name} said'."
            if user_name else
            "No display name is configured. Use 'the user' when a personal reference is needed."
        )

        def call(system: str, user: str) -> list[dict[str, Any]]:
            return self._call_llm(
                system + "\n\n" + naming + " Preserve literal quotes, technical uses such as "
                "'user interface', and the assigned subject and point of view.",
                user + "\n\nBefore writing concept prose, identify who the evidence describes. "
                "If all the evidence is about a third party, leave the participant's concepts "
                "empty. In particular, hearing someone's story does not establish that the "
                "speaker witnessed it or shares the trait.",
            )

        from app.core.concepts.dialogue_evidence import boundary_clarifications

        return ProposerContext(
            call_llm=call, user_name=user_name or "the user", assistant_name=assistant_name,
            boundary_clarifications=lambda notes: boundary_clarifications(
                self._memory_store, notes, user_name or "The speaker"),
        )

    # ── idle worker protocol ──────────────────────────────────────────

    @property
    def interval_seconds(self) -> float:
        return float(
            getattr(
                self._memory_settings,
                "concept_synthesis_interval_seconds",
                1800,
            )
        )

    def is_ready(
        self, *, now: datetime, last_run_at: datetime | None
    ) -> bool:
        if not bool(getattr(self._agent_settings, "concepts_enabled", False)):
            return False
        if not bool(
            getattr(self._agent_settings, "concept_synthesis_enabled", True)
        ):
            return False
        if not bool(getattr(self._topic_graph, "persistent", False)):
            return False
        # L21 cold-start guard: don't propose abstractions from a graph
        # too sparse / too young to support them. A manual ``force`` run
        # (button / MCP) still bypasses this by calling ``run`` directly.
        if not self._graph_mature(now=now):
            return False
        # The interval that used to close this method became the
        # heartbeat; demand() decides the rest (P36).
        return True

    def demand(
        self, *, now: datetime, last_run_at: datetime | None
    ) -> "WorkSignal | None":
        """Pressure from the *previous* pass's leftovers. Costs nothing.

        Computing dirtiness properly means a cluster query plus a
        signature diff per proposer family -- far too expensive to pay on
        every tick just to usually learn there is nothing to do, which is
        the trap this whole mechanism exists to avoid.

        The last pass already did that work and recorded the answer. When
        it drained only part of the backlog
        (``user_dirty_remaining > 0``) we know more is waiting and can
        come back immediately instead of sitting out another 30 minutes.
        Newly-arrived dirt is still found by the heartbeat.
        """
        stats = self._last_stats
        needs_llm = True
        if self._conduct_due(now):
            return WorkSignal(
                pressure=0.2,
                reason="weekly conduct pass due",
                needs_llm=needs_llm,
            )
        if not stats:
            # Never run this process: let the heartbeat decide, but claim
            # the LLM lane so a cold start does not misfile a generation.
            return WorkSignal(
                pressure=0.0, reason="no history", needs_llm=needs_llm,
            )
        remaining = int(stats.get("user_dirty_remaining", 0) or 0)
        remaining += int(stats.get("memory_dirty_remaining", 0) or 0)
        remaining += int(stats.get("generalization_dirty_remaining", 0))
        if remaining > 0:
            return WorkSignal(
                pressure=pressure_from_count(
                    remaining, saturation=max(1, self._max_clusters_per_run),
                ),
                reason=f"{remaining} evidence inputs queued",
                needs_llm=needs_llm,
            )
        return WorkSignal(pressure=0.0, reason="drained", needs_llm=needs_llm)

    def _conduct_due(self, now: datetime) -> bool:
        if not bool(
            getattr(self._agent_settings, "surfacing_conduct_enabled", True)
        ):
            return False
        cadence = max(
            86400,
            int(
                getattr(
                    self._memory_settings,
                    "conduct_cadence_seconds",
                    604800,
                )
            ),
        )
        try:
            raw = self._kv_get(CONDUCT_LAST_RUN_KEY)
            last = (
                datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if raw else None
            )
        except Exception:
            last = None
        if last is None:
            return True
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        return (now - last).total_seconds() >= cadence

    def _graph_mature(self, *, now: datetime | None = None) -> bool:
        """L21 maturity predicate: enough distinct clusters AND enough
        calendar history before any concept is proposed. A
        ``concept_min_clusters`` of 0 disables the cluster floor; a
        ``concept_min_history_days`` of 0 disables the history floor.
        Computed straight off ``topic_clusters()`` so it works uniformly
        against the real graph and lean stubs."""
        min_clusters = int(
            getattr(self._memory_settings, "concept_min_clusters", 6)
        )
        if min_clusters > 0:
            try:
                cluster_count = len(self._topic_graph.topic_clusters())
            except Exception:
                log.debug("graph maturity check failed", exc_info=True)
                return False
            if cluster_count < min_clusters:
                return False
        min_history_days = float(
            getattr(self._memory_settings, "concept_min_history_days", 3.0)
        )
        if min_history_days <= 0.0:
            return True
        return self._history_days() >= min_history_days

    def _history_days(self) -> float:
        """Calendar days since the oldest memory (0.0 when unknown)."""
        try:
            earliest = self._memory_store.earliest_created_at()
        except Exception:
            return 0.0
        if not earliest:
            return 0.0
        try:
            first = datetime.fromisoformat(earliest)
        except (TypeError, ValueError):
            return 0.0
        if first.tzinfo is None:
            first = first.replace(tzinfo=timezone.utc)
        now = self._clock()
        return max(0.0, (now - first).total_seconds() / 86_400.0)

    # ── config knobs ──────────────────────────────────────────────────

    @property
    def _max_clusters_per_run(self) -> int:
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_clusters_per_run",
                    5,
                )
            ),
        )

    @property
    def _max_aiko_memories(self) -> int:
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_aiko_memories",
                    40,
                )
            ),
        )

    @property
    def _affect_min_samples(self) -> int:
        """L13: minimum affect-bearing turns a cluster (or self-theme) must
        accrue before it is offered to the affective proposers -- a couple of
        readings, so a one-off mood never becomes a durable topic->affect."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_affect_min_samples",
                    3,
                )
            ),
        )

    @property
    def _affect_singleton_abs_valence(self) -> float:
        """H14: |valence| a 1-cluster affective must clear to mint."""
        return max(
            0.0,
            min(
                1.0,
                float(
                    getattr(
                        self._memory_settings,
                        "concept_synthesis_affect_singleton_abs_valence",
                        0.35,
                    )
                ),
            ),
        )

    @property
    def _taste_affinity_window_days(self) -> int:
        """K81: how far back the per-cluster engaged rate is measured. A
        window (not lifetime) keeps taste adapting to how the relationship
        works *now* rather than anchoring on its earliest weeks -- the same
        argument the L37 ledger makes for its own read API."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings, "taste_affinity_window_days", 90
                )
            ),
        )

    @property
    def _taste_min_settled(self) -> int:
        """K81: the warmup floor -- a topic cluster must have at least this
        many *settled* surfacings before its engaged rate is trusted, so a
        cold ledger yields no taste rather than confident noise off one turn."""
        return max(
            1,
            int(getattr(self._memory_settings, "taste_min_settled", 4)),
        )

    @property
    def _pursuit_min_notes(self) -> int:
        """K85c: how many ``pursuit_note`` rows must exist before the pass
        runs at all. Below the promotion gate's three-source floor there is
        nothing that could clear it, so a cold pool is a pure no-op."""
        return max(
            1,
            int(getattr(self._memory_settings, "pursuit_min_notes", 4)),
        )

    @property
    def _max_pursuit_memories(self) -> int:
        """K85c: cap on notes offered to the pursuit proposer per run."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_pursuit_memories",
                    40,
                )
            ),
        )

    @property
    def _taste_min_affinity(self) -> float:
        """K81: the absolute floor under the engaged-rate bar.

        Not the bar itself -- see :meth:`_taste_affinity_bar`. Its only job
        is to stop a relationship where *nothing* lands from minting taste
        out of noise, since a baseline-relative bar scales down with the
        baseline.
        """
        raw = float(getattr(self._memory_settings, "taste_min_affinity", 0.15))
        return max(0.0, min(1.0, raw))

    @property
    def _taste_affinity_baseline_multiple(self) -> float:
        """K81: how far above her own baseline a cluster must land."""
        raw = float(
            getattr(
                self._memory_settings,
                "taste_affinity_baseline_multiple",
                1.4,
            )
        )
        return max(1.0, raw)

    def _taste_affinity_bar(
        self, affinity: dict[int, Any],
    ) -> tuple[float, float]:
        """The engaged-rate bar for this snapshot, and the baseline it came
        from.

        It is a *rate*, so a rarely-raised topic that always lands clears it
        while a constantly-raised flat one does not -- the asymmetry that
        separates taste from mere frequency. What it is a rate *against* is
        the part L28m had to correct: engagement labels are not balanced
        classes (the pooled cluster rate measured ~0.2), so an absolute bar
        set at a plausible-sounding 0.5 was unreachable by every cluster in
        the graph. Calibrating against the pooled rate makes the bar mean
        "she enjoys this more than she enjoys things generally", which is
        what taste is, and keeps it meaningful as the relationship's overall
        engagement moves.
        """
        baseline = engagement_baseline(affinity)
        bar = max(
            self._taste_min_affinity,
            baseline * self._taste_affinity_baseline_multiple,
        )
        return min(1.0, bar), baseline

    @property
    def _max_taste_clusters(self) -> int:
        """K81: cap on high-affinity clusters offered to the taste proposer
        per run -- bounds the prompt / LLM cost, like the other passes."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_taste_clusters",
                    6,
                )
            ),
        )

    @property
    def _ritual_min_moments(self) -> int:
        """L7: minimum ``shared_moment`` rows before the ritual pass even runs
        -- below this there aren't enough moments for a recurring pattern to
        exist, so grouping is skipped entirely."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_ritual_min_moments",
                    6,
                )
            ),
        )

    @property
    def _ritual_group_min_size(self) -> int:
        """L7: minimum members a moment cluster needs to be a ritual candidate
        (a couple of moments isn't a recurring pattern)."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings, "concept_synthesis_ritual_group_min_size", 3
                )
            ),
        )

    @property
    def _ritual_group_similarity(self) -> float:
        """L7: single-link cosine threshold for joining two shared moments
        into the same ritual group, on the *mean-centered* scale the grouper
        compares on. Raw shared-moment cosines average 0.608, so a raw-scale
        threshold here links nearly every pair and single-link collapses the
        corpus into one group."""
        raw = float(
            getattr(
                self._memory_settings,
                "concept_synthesis_ritual_group_similarity",
                0.45,
            )
        )
        return max(0.0, min(1.0, raw))

    @property
    def _max_ritual_groups(self) -> int:
        """L7: cap on ritual groups offered to the proposer per run (bounds
        the prompt / LLM cost)."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings, "concept_synthesis_max_ritual_groups", 3
                )
            ),
        )

    @property
    def _narrative_min_chain(self) -> int:
        """L8: minimum ordered steps a candidate cluster must resolve to before
        it is offered as an arc (a story needs a beginning, a middle, and an
        end -- two beats is an anecdote). Also the proposer's new-arc floor."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_narrative_min_chain",
                    3,
                )
            ),
        )

    @property
    def _max_narrative_clusters_per_run(self) -> int:
        """L8: cap on candidate arcs offered to the narrative proposer per run
        (per subject) -- bounds the prompt / LLM cost."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_narrative_clusters_per_run",
                    3,
                )
            ),
        )

    @property
    def _max_narrative_memories(self) -> int:
        """L8: cap on member memories loaded per candidate arc -- long-running
        themes stay bounded (the proposer further elides the middle)."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_narrative_memories",
                    40,
                )
            ),
        )

    @property
    def _shared_arc_min_chain(self) -> int:
        """L29a: minimum moments an episode needs to be offered as a shared
        arc. Mirrors ``_narrative_min_chain`` -- three beats is a story."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_shared_arc_min_chain",
                    3,
                )
            ),
        )

    @property
    def _shared_arc_similarity(self) -> float:
        """L29a: cosine floor for a moment joining an episode's running
        centroid, on the *mean-centered* scale the grouper compares on. Not
        comparable to the ritual threshold -- raw shared moments nearly all
        clear that, which is why the grouper projects the corpus mean out
        first."""
        raw = float(
            getattr(
                self._memory_settings,
                "concept_synthesis_shared_arc_similarity",
                0.45,
            )
        )
        return max(0.0, min(1.0, raw))

    @property
    def _shared_arc_gap_days(self) -> float:
        """L29a: how long a thread may go quiet and still be the same episode.
        Past this the arc has ended, and a resumption starts a fresh one."""
        raw = float(
            getattr(
                self._memory_settings,
                "concept_synthesis_shared_arc_gap_days",
                10.0,
            )
        )
        return max(0.5, raw)

    @property
    def _shared_arc_quiet_days(self) -> float:
        """L29a: how long an episode must have been finished before it can be
        proposed. A project still in motion is not a closed arc, and the
        proposer's ``closed`` gate should never have to adjudicate a story
        that is still happening."""
        raw = float(
            getattr(
                self._memory_settings,
                "concept_synthesis_shared_arc_quiet_days",
                3.0,
            )
        )
        return max(0.0, raw)

    @property
    def _max_shared_arc_episodes(self) -> int:
        """L29a: cap on episodes offered to the proposer per run (bounds the
        prompt / LLM cost)."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_shared_arc_episodes",
                    3,
                )
            ),
        )

    @property
    def _aspiration_min_chain(self) -> int:
        """L14: minimum ordered steps a candidate cluster must resolve to before
        it is offered as a trajectory. Also the proposer's new-aspiration floor."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_aspiration_min_chain",
                    3,
                )
            ),
        )

    @property
    def _aspiration_min_span_days(self) -> float:
        """L14: minimum number of days the ordered evidence must span before a
        cluster is offered as a trajectory -- a *direction* has to persist over
        time, not just accumulate in a single sitting."""
        return max(
            0.0,
            float(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_aspiration_min_span_days",
                    14.0,
                )
            ),
        )

    @property
    def _max_aspiration_clusters_per_run(self) -> int:
        """L14: cap on candidate trajectories offered to the aspiration proposer
        per run (per subject) -- bounds the prompt / LLM cost."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_aspiration_clusters_per_run",
                    3,
                )
            ),
        )

    @property
    def _max_aspiration_memories(self) -> int:
        """L14: cap on member memories loaded per candidate trajectory."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_aspiration_memories",
                    40,
                )
            ),
        )

    @property
    def _max_boundary_memories(self) -> int:
        """L18: cap on explicit-anchor memories offered to the boundary
        proposer per run (per subject) -- bounds the prompt / LLM cost."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_boundary_memories",
                    24,
                )
            ),
        )

    @property
    def _max_comm_style_memories(self) -> int:
        """L23: cap on explicit-anchor memories offered to the
        communication-style proposer per run (per subject) -- bounds prompt /
        LLM cost."""
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_comm_style_memories",
                    24,
                )
            ),
        )

    @property
    def _max_tension_concepts(self) -> int:
        """L12: cap on active base concepts offered to the tension proposer per
        run (per subject) -- bounds the prompt / LLM cost. Concept cardinality
        is small by design (tens), so this rarely bites; for the relationship
        lens each side gets roughly half."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_tension_concepts",
                    24,
                )
            ),
        )

    @property
    def _max_generalization_concepts(self) -> int:
        """L20: cap on active base concepts offered to the generalization
        proposer per run (per subject) -- bounds the prompt / LLM cost, mirrors
        the tension cap."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_generalization_concepts",
                    24,
                )
            ),
        )

    @property
    def _max_l2_concepts(self) -> int:
        """L46: cap on depth-1 generalizations offered to the stacking pass."""
        return max(
            2,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_l2_concepts",
                    24,
                )
            ),
        )

    def _generalization_max_depth(self) -> int:
        """L46: hard cap on meta-graph depth (default 2)."""
        configured = int(getattr(
            self._memory_settings, "concept_generalization_max_depth", MAX_GENERALIZATION_DEPTH,
        ))
        return max(1, min(configured, MAX_GENERALIZATION_DEPTH))

    @property
    def _dirty_size_delta(self) -> int:
        return max(
            1,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_dirty_size_delta",
                    3,
                )
            ),
        )

    @property
    def _max_tokens(self) -> int:
        return max(
            256,
            int(
                getattr(
                    self._memory_settings,
                    "concept_synthesis_max_tokens",
                    _MAX_TOKENS,
                )
            ),
        )

    # ── run ────────────────────────────────────────────────────────────

    def run(self, *, force: bool = False) -> dict[str, Any]:
        """Run one synthesis pass.

        ``force=True`` (manual "Run synthesis" button / MCP tool) ignores
        the incremental dirty-tracking so a pass is guaranteed even when
        nothing changed -- e.g. after concepts were manually deleted, the
        source-memory signatures are unchanged, so an incremental run
        would otherwise short-circuit and propose nothing. Scheduled idle
        runs leave ``force=False`` and stay incremental.
        """
        if not self._run_lock.acquire(blocking=False):
            return {"skipped": True, "reason": "already_running"}
        try:
            return self._run(force=force)
        finally:
            self._run_lock.release()

    def _run(self, *, force: bool) -> dict[str, Any]:
        if not bool(getattr(self._agent_settings, "concepts_enabled", False)):
            return {"skipped": True, "reason": "disabled"}
        if self._cancel_event.is_set():
            return {"skipped": True, "reason": "cancelled_before_start"}
        # L21 cold-start guard. Scheduled runs are already gated by
        # ``is_ready``; this belt-and-braces check keeps an immature graph
        # from proposing even if ``run`` is called directly. ``force``
        # (manual button / MCP) always bypasses.
        if not force and not self._graph_mature():
            return {"skipped": True, "reason": "immature_graph"}

        self._llm_calls = 0
        started = time.monotonic()
        ctx = self._proposer_context()

        stats: dict[str, Any] = {
            "added": 0,
            "reinforced": 0,
            "by_subject": {},
            "user_dirty_total": 0,
            "user_processed": 0,
            "user_dirty_remaining": 0,
            "aiko_dirty": False,
            "affect_dirty": False,
            "taste_dirty": False,
            "pursuit_dirty": False,
            "conduct_dirty": False,
            "conduct_findings": 0,
            "ritual_dirty": False,
            "narrative_dirty": False,
            "shared_arc_dirty": False,
            "aspiration_dirty": False,
            "boundary_dirty": False,
            "comm_style_dirty": False,
            "tension_dirty": False,
            "generalization_dirty": False,
            "generalization_l2_dirty": False,
            "self_correction_dirty": False,
            "self_correction_clusters": 0,
        }

        self._routing_begin(stats)
        for original_spec in CONCEPT_PROPOSERS:
            spec = self._capture_proposer(original_spec)
            if self._cancel_event.is_set():
                break
            try:
                if spec.population == "clusters":
                    proposals = self._run_cluster_pass(ctx, spec, stats, force)
                elif spec.population == "aiko_memories":
                    proposals = self._run_aiko_pass(ctx, spec, stats, force)
                elif spec.population == "affect":
                    proposals = self._run_affect_pass(ctx, spec, stats, force)
                elif spec.population == "taste":
                    if getattr(self._agent_settings, "taste_synthesis_enabled", True):
                        from app.core.concepts.declared_tastes import review

                        review(self, ctx, spec, stats, force)
                    proposals = self._run_taste_pass(ctx, spec, stats, force)
                elif spec.population == "pursuit":
                    proposals = self._run_pursuit_pass(ctx, spec, stats, force)
                elif spec.population == "conduct":
                    proposals = self._run_conduct_pass(ctx, spec, stats, force)
                elif spec.population == "shared_moments":
                    proposals = self._run_ritual_pass(ctx, spec, stats, force)
                elif spec.population == "narrative":
                    proposals = self._run_narrative_pass(ctx, spec, stats, force)
                elif spec.population == "shared_arc":
                    proposals = self._run_shared_arc_pass(ctx, spec, stats, force)
                elif spec.population == "aspiration":
                    proposals = self._run_aspiration_pass(ctx, spec, stats, force)
                elif spec.population == "boundary":
                    proposals = self._run_boundary_pass(ctx, spec, stats, force)
                elif spec.population == "comm_style":
                    proposals = self._run_comm_style_pass(ctx, spec, stats, force)
                elif spec.population == "tension":
                    proposals = self._run_tension_pass(ctx, spec, stats, force)
                elif spec.population == "generalization":
                    self._run_generalization_levels(ctx, spec, stats, force)
                    continue
                elif spec.population == "self_correction":
                    proposals = self._run_self_correction_pass(
                        ctx, spec, stats, force
                    )
                else:
                    proposals = []
            except SynthesisCallFailed:
                log.info(
                    "concept proposer deferred (kind=%s subject=%s reason=llm_unusable)",
                    spec.kind, spec.subject,
                )
                continue
            except Exception:
                log.warning(
                    "concept proposer failed (kind=%s subject=%s)",
                    spec.kind, spec.subject, exc_info=True,
                )
                continue
            for proposal in proposals:
                self._persist(proposal, stats)

        self._run_reconsiderations(ctx, CONCEPT_PROPOSERS, stats)
        self._routing_finish(stats)
        self._flush_admission(stats)
        stats["llm_calls"] = self._llm_calls
        stats["llm_ms"] = int((time.monotonic() - started) * 1000)
        self._last_stats = stats
        return stats

    # ── cluster (user) pass ────────────────────────────────────────────

    def _run_cluster_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        clusters = self._dominant_clusters("user")
        sources = {int(c.representative_id): c for c in self._topic_graph.topic_clusters()}
        from app.core.conversation.topic_evidence import topic_source_fingerprint

        fingerprints = {rep: topic_source_fingerprint(cluster, self._memory_store)
                        for rep, cluster in sources.items()}
        clusters = [c for c in clusters if self._cluster_source_refusal(
            sources[c[0]], subject=spec.subject, kind=spec.kind,
        ) is None]
        if not clusters:
            return []
        cluster_index = [
            (rep, label, size) for rep, label, size, _kinds in clusters
        ]
        # Per-proposer signature key so multiple proposers over the cluster
        # population (identity, value, ...) each track their own dirty state.
        sig_key = spec.sig_key or _KV_CLUSTER_SIGS
        sigs = self._load_sigs(sig_key)
        delta = self._dirty_size_delta

        dirty: list[tuple[int, str, int, int, bool]] = []  # rep,label,size,drift,is_new
        for rep, label, size, _kinds in clusters:
            prev = sigs.get(str(rep))
            if prev is None:
                dirty.append((rep, label, size, size, True))
                continue
            prev_size = int(prev.get("size", 0))
            prev_label = str(prev.get("label", ""))
            drift = abs(size - prev_size)
            if (force or prev_label != label or drift >= delta
                    or prev.get("evidence_fingerprint") != fingerprints[rep]):
                dirty.append((rep, label, size, drift, False))

        stats["user_dirty_total"] = len(dirty)
        if not dirty:
            stats["user_dirty_remaining"] = 0
            return []

        # Never-processed first, then largest drift.
        dirty.sort(key=lambda d: (0 if d[4] else 1, -d[3]))
        focus_rows = dirty[: self._max_clusters_per_run]
        stats["user_processed"] = len(focus_rows)
        stats["user_dirty_remaining"] = max(0, len(dirty) - len(focus_rows))

        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=label,
                size=size,
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, label, size, _drift, _new in focus_rows
        ]

        proposals = spec.propose(
            ctx,
            focus_clusters=focus_clusters,
            cluster_index=cluster_index,
            existing=self._existing_for(spec, focus=focus_clusters),
            coactivation=self._coactivation_modes(),
        )

        # Persist signatures: keep entries for current reps only (bounds
        # growth across refits) and mark processed focus reps as fresh.
        processed = {rep for rep, _l, _s, _d, _n in focus_rows}
        current = {rep: (label, size) for rep, label, size, _k in clusters}
        new_sigs: dict[str, dict[str, Any]] = {}
        for rep, (label, size) in current.items():
            if rep in processed:
                new_sigs[str(rep)] = {"size": size, "label": label,
                                      "evidence_fingerprint": fingerprints[rep]}
            elif str(rep) in sigs:
                new_sigs[str(rep)] = sigs[str(rep)]
        self._save_sigs(sig_key, new_sigs)
        return proposals

    def _coactivation_modes(self) -> list[Any]:
        """L4 grouping hint for the user-identity / value proposers: the
        co-activation modes across session / day / circadian / weekday,
        computed once per run off the topic graph. Empty (and cheap) when
        the graph doesn't expose the signal or raises -- the proposer
        treats an empty hint as "no bias", so this never blocks synthesis.
        Prefers ``cluster_coactivations`` (one snapshot); falls back to a
        single session ``cluster_coactivation`` for test stubs."""
        graph = self._topic_graph
        ms = self._memory_settings
        kw = dict(
            min_pair_support=int(
                getattr(ms, "coactivation_min_pair_support", 2)
            ),
            min_strength=float(
                getattr(ms, "coactivation_min_strength", 0.25)
            ),
            max_modes=int(getattr(ms, "coactivation_max_modes", 4)),
            max_reps_per_mode=int(
                getattr(ms, "coactivation_max_reps_per_mode", 4)
            ),
        )
        multi = getattr(graph, "cluster_coactivations", None)
        if callable(multi):
            try:
                by_axis = multi(
                    axes=("session", "day", "circadian", "weekday"),
                    **kw,
                )
                out: list[Any] = []
                for axis in ("session", "day", "circadian", "weekday"):
                    out.extend(by_axis.get(axis) or [])
                return out
            except Exception:
                log.debug("coactivation modes unavailable", exc_info=True)
                return []
        fn = getattr(graph, "cluster_coactivation", None)
        if not callable(fn):
            return []
        try:
            return list(fn(bucket_by="session", **kw))
        except Exception:
            log.debug("coactivation modes unavailable", exc_info=True)
            return []

    # ── aiko pass ──────────────────────────────────────────────────────

    def _run_aiko_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L11 combined self-model pass: mine BOTH her aiko-dominant
        self-themes (clusters the graph already produces) AND her salient
        individual self-memories, so a self-concept can be grounded by a
        recurring theme, a specific memory, or a mix. Degrades cleanly to
        memories-only when she has no self-themes yet (cold start)."""
        pop = self._memory_store.iter_by_kinds(AIKO_SELF_KINDS)
        mem_count = len(pop)
        aiko_clusters = self._dominant_clusters("aiko")
        sources = {int(c.representative_id): c for c in self._topic_graph.topic_clusters()}
        aiko_clusters = [c for c in aiko_clusters if self._cluster_source_refusal(
            sources[c[0]], subject=spec.subject, kind=spec.kind,
        ) is None]
        if mem_count == 0 and not aiko_clusters:
            stats["aiko_dirty"] = False
            return []
        mem_max_id = max((int(m.id) for m in pop), default=0)

        # Per-proposer signature key (identity vs value over the aiko pop).
        sig_key = spec.sig_key or _KV_AIKO_SIG
        prev = self._load_sigs(sig_key)
        delta = self._dirty_size_delta

        # Memory watermark drift (fall back to the legacy "count"/"max_id"
        # shape so an in-flight upgrade re-proposes once, then settles).
        cluster_reps = {int(rep) for rep, _l, _s, _k in aiko_clusters}
        memory_batch = select_memory_batch(
            pop, prev, excluded_ids=cluster_reps,
            limit=self._max_aiko_memories, force=force,
        )
        stats["memory_dirty_remaining"] = (
            int(stats.get("memory_dirty_remaining", 0)) + memory_batch.remaining
        )
        mem_dirty = force or (not prev) or bool(memory_batch.pending)

        # Cluster drift: new / relabelled / size-drifted aiko clusters.
        prev_clusters = prev.get("clusters", {}) if prev else {}
        dirty_clusters: list[tuple[int, str, int, int, bool]] = []
        for rep, label, size, _kinds in aiko_clusters:
            p = prev_clusters.get(str(rep))
            if p is None:
                dirty_clusters.append((rep, label, size, size, True))
                continue
            prev_size = int(p.get("size", 0))
            prev_label = str(p.get("label", ""))
            drift = abs(size - prev_size)
            if force or prev_label != label or drift >= delta:
                dirty_clusters.append((rep, label, size, drift, False))

        is_dirty = force or mem_dirty or bool(dirty_clusters)
        stats["aiko_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        # Themes: full index (context) + a bounded focus set (detail).
        cluster_index = [
            (rep, label, size) for rep, label, size, _kinds in aiko_clusters
        ]
        dirty_clusters.sort(key=lambda d: (0 if d[4] else 1, -d[3]))
        focus_rows = dirty_clusters[: self._max_clusters_per_run]
        focus_reps = {rep for rep, _l, _s, _d, _n in focus_rows}
        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=label,
                size=size,
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, label, size, _drift, _new in focus_rows
        ]

        batch = memory_batch.rows

        proposals = spec.propose(
            ctx,
            focus_clusters=focus_clusters,
            cluster_index=cluster_index,
            memories=batch,
            existing=self._existing_for(
                spec, focus=focus_clusters, memories=batch
            ),
        )

        # Persist combined signature. Mark processed focus reps fresh; keep
        # unprocessed dirty clusters on their old signature so they stay
        # dirty and drain next run (mirrors the user pass).
        current = {rep: (label, size) for rep, label, size, _k in aiko_clusters}
        new_clusters: dict[str, dict[str, Any]] = {}
        for rep, (label, size) in current.items():
            if rep in focus_reps:
                new_clusters[str(rep)] = {"size": size, "label": label}
            elif str(rep) in prev_clusters:
                new_clusters[str(rep)] = prev_clusters[str(rep)]
        self._save_sigs(
            sig_key,
            {
                "mem_count": mem_count,
                "mem_max_id": mem_max_id,
                "mem_fingerprints": memory_batch.fingerprints,
                "mem_origin_max_id": memory_batch.origin_max_id,
                "clusters": new_clusters,
            },
        )
        return proposals

    # ── affect pass (L13) ───────────────────────────────────────────────

    def _run_affect_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L13 affect pass: annotate topic clusters with the subject's typical
        affect (from the per-cluster affect map) and, for ``subject=aiko``,
        also her self-themes + affect-stamped self-memories, so the affective
        proposers can name durable topic->emotion patterns. Evidence is the
        cluster reps / memory ids; the affect *direction* is carried in the
        concept text (no edge-schema change)."""
        from app.core.concepts import cluster_affect as _ca

        subject = spec.subject
        try:
            clusters = self._topic_graph.topic_clusters()
        except Exception:
            log.debug("topic_clusters failed (affect pass)", exc_info=True)
            clusters = []
        by_cid = {int(c.cluster_id): c for c in clusters}
        min_samples = self._affect_min_samples

        # rep -> (label, size, phrase, bucket, samples, valence)
        annotated: dict[int, tuple[str, int, str, str, int, float]] = {}

        # (a) conversation-topic affect from the subject's per-cluster map.
        # Both counts have to clear the floor. The whole annotation is a
        # claim about how a topic *feels*, so a cluster that reached the
        # sample count on arousal reads alone has not earned one -- and
        # arousal is readable on nearly every turn while valence needs a
        # mood word, so that is the common case rather than an edge one.
        affect_map = _ca.load_map(self._kv_get, _ca.kv_key_for(subject))
        for cid_str, st in affect_map.items():
            if int(st.samples) < min_samples:
                continue
            if int(st.valence_samples) < min_samples:
                continue
            try:
                cid = int(cid_str)
            except (TypeError, ValueError):
                continue
            c = by_cid.get(cid)
            if c is None:
                continue
            label = (c.summary or "").strip()
            if not label:
                continue
            annotated[int(c.representative_id)] = (
                label,
                int(c.size),
                _ca.affect_phrase(st.valence, st.arousal),
                "%s/%s" % _ca.affect_bucket(st.valence, st.arousal),
                int(st.samples),
                float(st.valence),
            )

        # (b) aiko-only: self-themes (aggregated self-memory affect) +
        # affect-stamped self-memory specifics.
        memories_batch: list[Any] = []
        memory_affect: dict[int, str] = {}
        memory_batch = None
        sig_key = spec.sig_key or ("concept_synth.affect_sig." + subject)
        prev = self._load_sigs(sig_key)
        if subject == "aiko":
            aiko_kinds = set(AIKO_SELF_KINDS)
            self_mems = self._memory_store.iter_by_kinds(AIKO_SELF_KINDS)
            mem_aff: dict[int, tuple[float, float]] = {}
            for m in self_mems:
                aff = (getattr(m, "metadata", None) or {}).get("affect")
                if not isinstance(aff, dict):
                    continue
                try:
                    mem_aff[int(m.id)] = (
                        float(aff["valence"]), float(aff["arousal"])
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            # Aggregate per self-theme (aiko-dominant cluster).
            for c in clusters:
                kinds = tuple(c.member_kinds or ())
                if not kinds:
                    continue
                if sum(1 for k in kinds if k in aiko_kinds) / len(kinds) <= 0.5:
                    continue
                label = (c.summary or "").strip()
                if not label:
                    continue
                vals = [
                    mem_aff[int(mid)]
                    for mid in c.member_ids
                    if int(mid) in mem_aff
                ]
                if len(vals) < min_samples:
                    continue
                v = sum(x[0] for x in vals) / len(vals)
                a = sum(x[1] for x in vals) / len(vals)
                annotated.setdefault(
                    int(c.representative_id),
                    (
                        label,
                        int(c.size),
                        _ca.affect_phrase(v, a),
                        "%s/%s" % _ca.affect_bucket(v, a),
                        len(vals),
                        float(v),
                    ),
                )
            reps = set(annotated.keys())
            memory_batch = select_memory_batch(
                [memory for memory in self_mems if int(memory.id) in mem_aff],
                prev, excluded_ids=reps, limit=self._max_aiko_memories,
                force=force, metadata_keys=("affect",),
            )
            memories_batch = memory_batch.rows
            stats["memory_dirty_remaining"] = (
                int(stats.get("memory_dirty_remaining", 0)) + memory_batch.remaining
            )
            for m in memories_batch:
                v, a = mem_aff[int(m.id)]
                memory_affect[int(m.id)] = _ca.affect_phrase(v, a)

        if not annotated and not memory_affect:
            stats["affect_dirty"] = False
            return []

        # Combined dirty-tracking under the subject's affect sig.
        prev_ann = prev.get("annotated", {}) if prev else {}
        delta = self._dirty_size_delta
        dirty: list[tuple[int, int, bool]] = []  # rep, samples, is_new
        for rep, (_label, _size, _phrase, bucket, samples, _v) in annotated.items():
            p = prev_ann.get(str(rep))
            if p is None:
                dirty.append((rep, samples, True))
                continue
            if (
                force
                or str(p.get("bucket", "")) != bucket
                or abs(samples - int(p.get("samples", 0))) >= delta
            ):
                dirty.append((rep, samples, False))
        mem_dirty = False
        if subject == "aiko":
            mem_dirty = force or (not prev) or bool(memory_batch.pending)

        is_dirty = force or bool(dirty) or mem_dirty
        stats["affect_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        cluster_index = [
            (rep, ann[0], ann[1]) for rep, ann in annotated.items()
        ]
        affect_by_rep = {rep: ann[2] for rep, ann in annotated.items()}
        valence_by_rep = {rep: ann[5] for rep, ann in annotated.items()}
        focus_rows = _ca.select_polarity_balanced_focus(
            dirty,
            valence_band_of=lambda r: _ca.valence_band(annotated[r][3]),
            cap=self._max_clusters_per_run,
        )
        focus_reps = {rep for rep, _s, _n in focus_rows}
        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=annotated[rep][0],
                size=annotated[rep][1],
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, _s, _n in focus_rows
        ]
        existing = self._mark_affect_succession(
            self._existing_for(
                spec,
                focus=focus_clusters,
                memories=memories_batch if subject == "aiko" else (),
            ),
            focus_reps=focus_reps,
            annotated=annotated,
        )

        if subject == "aiko":
            proposals = spec.propose(
                ctx,
                focus_clusters=focus_clusters,
                cluster_index=cluster_index,
                affect_by_rep=affect_by_rep,
                memories=memories_batch,
                memory_affect=memory_affect,
                existing=existing,
            )
        else:
            proposals = spec.propose(
                ctx,
                focus_clusters=focus_clusters,
                cluster_index=cluster_index,
                affect_by_rep=affect_by_rep,
                valence_by_rep=valence_by_rep,
                singleton_abs_valence=self._affect_singleton_abs_valence,
                existing=existing,
            )

        # Persist sig: processed focus reps fresh; unprocessed dirty reps keep
        # their old signature so they stay dirty and drain next run.
        new_ann: dict[str, dict[str, Any]] = {}
        for rep, (_label, _size, _phrase, bucket, samples, _v) in annotated.items():
            if rep in focus_reps:
                new_ann[str(rep)] = {"bucket": bucket, "samples": samples}
            elif str(rep) in prev_ann:
                new_ann[str(rep)] = prev_ann[str(rep)]
        sig: dict[str, Any] = {"annotated": new_ann}
        if subject == "aiko":
            sig["mem_affect_count"] = len(memory_affect)
            sig["mem_fingerprints"] = memory_batch.fingerprints
            sig["mem_origin_max_id"] = memory_batch.origin_max_id
        self._save_sigs(sig_key, sig)
        return proposals

    # ── taste pass (K81) ────────────────────────────────────────────────

    def _run_taste_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """K81 taste pass: read the L37 surfacing ledger's per-cluster engaged
        rate, keep the topics that reliably *land* between the two of them, and
        offer them to the aiko taste proposer as first-person enjoyments.

        The affinity is a *rate* (engaged / settled), so a rarely-raised topic
        that always lands outranks a constantly-raised flat one -- taste is not
        the same as what the user brings up most. The bar it must clear is
        relative to her own pooled rate (:meth:`_taste_affinity_bar`), not an
        absolute share. Each candidate cluster is handed in already annotated
        with its affinity *and* that baseline, so the prompt only names the
        enjoyment, never computes it. Dirty-tracked on a fingerprint of the
        affinity snapshot (reps + rounded rate + settled) so a settled ledger
        is a fast no-op, but a topic that starts landing re-fires the pass.
        Gated by ``agent.taste_synthesis_enabled``."""
        if not bool(
            getattr(self._agent_settings, "taste_synthesis_enabled", True)
        ):
            return []
        store = None
        if self._surfacing_outcome_store_provider is not None:
            try:
                store = self._surfacing_outcome_store_provider()
            except Exception:
                log.debug("taste: ledger provider failed", exc_info=True)
                store = None
        if store is None:
            return []

        try:
            affinity = store.engaged_rate_by_cluster(
                window_days=self._taste_affinity_window_days,
                min_settled=self._taste_min_settled,
            )
        except Exception:
            log.debug("taste: engaged_rate_by_cluster failed", exc_info=True)
            return []
        if not affinity:
            stats["taste_dirty"] = False
            return []

        try:
            clusters = self._topic_graph.topic_clusters()
        except Exception:
            log.debug("topic_clusters failed (taste pass)", exc_info=True)
            return []
        by_cid = {int(c.cluster_id): c for c in clusters}
        min_affinity, baseline = self._taste_affinity_bar(affinity)

        # Keep clusters that clear the affinity bar AND still resolve to a
        # live cluster with a label -- a rate against a cluster that has since
        # been dissolved names nothing the proposer can ground on.
        kept: list[tuple[int, float, Any]] = []  # rep, rate, ClusterTaste
        for cid, ct in affinity.items():
            rate = ct.engaged_rate
            if rate is None or rate < min_affinity:
                continue
            cluster = by_cid.get(int(cid))
            if cluster is None:
                continue
            label = (getattr(cluster, "summary", "") or "").strip()
            if not label:
                continue
            rep = int(getattr(cluster, "representative_id", 0) or 0)
            if rep <= 0:
                continue
            kept.append((rep, float(rate), ct))
        if not kept:
            # Logged rather than silent: an empty keep with a legible bar is
            # the difference between "nothing lands well" and the L28m
            # failure, where the bar itself was out of reach.
            log.debug(
                "taste: no cluster cleared %.3f (baseline %.3f, %d warmed)",
                min_affinity, baseline, len(affinity),
            )
            stats["taste_dirty"] = False
            return []

        # Highest-affinity first; ties broken by more settled evidence.
        kept.sort(key=lambda k: (-k[1], -int(k[2].settled)))
        focus_rows = kept[: self._max_taste_clusters]

        # Dirty-track on the affinity snapshot of the offered set.
        sig_key = spec.sig_key or "concept_synth.taste_sig.aiko"
        prev = self._load_sigs(sig_key)
        fingerprint = self._taste_fingerprint(focus_rows)
        prev_fp = str(prev.get("fingerprint", "")) if prev else ""
        is_dirty = force or fingerprint != prev_fp
        stats["taste_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        label_by_rep = {
            int(c.representative_id): (getattr(c, "summary", "") or "").strip()
            for c in clusters
        }
        size_by_rep = {
            int(c.representative_id): int(getattr(c, "size", 0) or 0)
            for c in clusters
        }

        cluster_index = [
            (rep, label_by_rep.get(rep, ""), size_by_rep.get(rep, 0))
            for rep, _rate, _ct in focus_rows
        ]
        affinity_by_rep = {
            rep: self._affinity_phrase(ct, baseline)
            for rep, _rate, ct in focus_rows
        }
        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=label_by_rep.get(rep, ""),
                size=size_by_rep.get(rep, 0),
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, _rate, _ct in focus_rows
        ]

        # Filter before routing captures the longitudinal sources and retry
        # manifest, or a discarded guess can still appear as supporting detail.
        from app.core.concepts.proposers.taste_aiko import incidental_topic

        excluded = {fc.rep for fc in focus_clusters if incidental_topic(fc, ctx)}
        if excluded:
            focus_clusters = [fc for fc in focus_clusters if fc.rep not in excluded]
            cluster_index = [entry for entry in cluster_index if entry[0] not in excluded]
            affinity_by_rep = {k: v for k, v in affinity_by_rep.items() if k not in excluded}
        proposals = spec.propose(
            ctx,
            focus_clusters=focus_clusters,
            cluster_index=cluster_index,
            affinity_by_rep=affinity_by_rep,
            existing=self._existing_for(spec, focus=focus_clusters),
        )
        self._save_sigs(
            sig_key, {"fingerprint": fingerprint, "count": len(focus_rows)}
        )
        return proposals

    # ── pursuit pass (K85c) ─────────────────────────────────────────────

    def _run_pursuit_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """K85c pursuit pass: mine her ``pursuit_note`` memories for the
        threads she keeps returning to on her own.

        Memories-only, and deliberately *oldest-inclusive* rather than
        salience-sorted like :meth:`_run_aiko_pass`. Recurrence is the
        signal here: the model is being asked whether the same thing shows
        up across several occasions, and handing it only the most salient
        notes would systematically hide the boring repetition that is the
        actual evidence. So the batch is the most recent N in chronological
        order, which is what a run of Tuesdays looks like.

        A cold pool is a no-op -- the notes have to accumulate before
        there is anything to see, which for a fresh install is a couple of
        weeks. Gated by ``agent.pursuit_synthesis_enabled``.
        """
        if not bool(
            getattr(self._agent_settings, "pursuit_synthesis_enabled", True)
        ):
            return []
        pop = self._memory_store.iter_by_kinds(("pursuit_note",))
        mem_count = len(pop)
        if mem_count < self._pursuit_min_notes:
            stats["pursuit_dirty"] = False
            return []

        sig_key = spec.sig_key or "concept_synth.pursuit_sig.aiko"
        prev = self._load_sigs(sig_key)
        memory_batch = select_memory_batch(
            pop, prev, excluded_ids=set(), limit=self._max_pursuit_memories, force=force,
            metadata_keys=("activity_choice", "sketch_choice", "keys", "source", "topic"),
        )
        stats["memory_dirty_remaining"] = (
            int(stats.get("memory_dirty_remaining", 0)) + memory_batch.remaining
        )
        is_dirty = force or (not prev) or bool(memory_batch.pending)
        stats["pursuit_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        batch = sorted(
            memory_batch.rows, key=lambda memory: str(getattr(memory, "created_at", "") or ""),
        )

        from app.core.concepts.pursuit_choices import independent_run, note_activity

        runs = {}
        for note in batch:
            if run := independent_run(note):
                runs.setdefault(note_activity(note), set()).add(run)
        required = max(3, getattr(ctx, "min_sources", 3))
        sparse = {activity: ids for activity, ids in runs.items() if len(ids) < required}
        if sparse:
            for note in reversed(pop):
                activity = note_activity(note)
                if activity not in sparse:
                    continue
                run = independent_run(note)
                if run and run not in sparse[activity]:
                    sparse[activity].add(run)
                    batch.append(note)
                    if len(sparse[activity]) >= required:
                        del sparse[activity]
                        if not sparse:
                            break

        proposals = spec.propose(
            ctx,
            memories=batch,
            existing=self._existing_for(spec, memories=batch),
        )
        self._save_sigs(
            sig_key,
            {
                "mem_count": mem_count,
                "mem_max_id": max((int(m.id) for m in pop), default=0),
                "mem_fingerprints": memory_batch.fingerprints,
                "mem_origin_max_id": memory_batch.origin_max_id,
            },
        )
        return proposals

    # ── L42 weekly surfacing-conduct pass ─────────────────────────────

    def _run_conduct_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        if not bool(
            getattr(self._agent_settings, "surfacing_conduct_enabled", True)
        ):
            return []
        now = self._clock()
        if not force and not self._conduct_due(now):
            return []
        provider = self._surfacing_outcome_store_provider
        if provider is None:
            return []
        try:
            ledger = provider()
        except Exception:
            log.debug("conduct: ledger provider failed", exc_info=True)
            return []
        if ledger is None:
            return []

        window_days = max(
            21, int(getattr(self._memory_settings, "conduct_window_days", 90))
        )
        active = self._concept_store.list_by(status="active")
        ids = [
            int(concept.concept_id)
            for concept in active
            if int(getattr(concept, "concept_id", 0) or 0) > 0
        ]
        try:
            cluster_stats = ledger.engaged_rate_by_cluster(
                window_days=window_days, min_settled=1,
            )
            concept_stats = ledger.stats_for(
                "concept", ids, window_days=window_days,
            )
            flex_stats = ledger.stats_for(
                "concept",
                ids,
                window_days=window_days,
                lanes=("flex", "activation"),
            )
        except Exception:
            log.debug("conduct: ledger aggregation failed", exc_info=True)
            return []

        try:
            clusters = self._topic_graph.topic_clusters()
        except Exception:
            clusters = []
        cluster_reps = {
            int(cluster.cluster_id): (
                int(getattr(cluster, "representative_id", 0) or 0),
                str(
                    getattr(cluster, "summary", "")
                    or getattr(cluster, "label", "")
                    or ""
                ).strip(),
            )
            for cluster in clusters
            if int(getattr(cluster, "cluster_id", 0) or 0) > 0
            and int(getattr(cluster, "representative_id", 0) or 0) > 0
        }

        vector_rows: list[tuple[str, Any]] = []
        vector_provider = self._user_vector_rows_provider
        if vector_provider is not None:
            try:
                vector_rows = vector_provider(
                    window_days,
                    max(
                        20,
                        int(
                            getattr(
                                self._memory_settings,
                                "conduct_max_user_vectors",
                                1000,
                            )
                        ),
                    ),
                )
            except Exception:
                log.debug("conduct: user-vector provider failed", exc_info=True)
        user_topics, _mapped = map_user_topic_counts(
            vector_rows,
            self._topic_graph,
            min_similarity=float(
                getattr(
                    self._memory_settings,
                    "conduct_user_topic_min_similarity",
                    0.45,
                )
            ),
        )
        baseline = engagement_baseline(concept_stats)
        core_kinds = frozenset(kind.name for kind in core_lane_kinds())
        readings: dict[str, dict[str, Any]] = {}
        findings = detect_conduct(
            cluster_stats=cluster_stats,
            user_topic_counts=user_topics,
            cluster_reps=cluster_reps,
            concepts=active,
            concept_stats=concept_stats,
            flex_stats=flex_stats,
            engaged_baseline=baseline,
            core_kinds=core_kinds,
            now=now,
            settings=self._memory_settings,
            readings=readings,
        )
        for shape, reading in sorted(readings.items()):
            if reading.get("outcome") == "fired":
                continue
            log.info(
                "conduct.gate shape=%s declined_on=%s reading=%s",
                shape,
                reading.get("declined_on", "unknown"),
                json.dumps(
                    {
                        key: value
                        for key, value in sorted(reading.items())
                        if key not in {"outcome", "declined_on"}
                    },
                    default=str,
                ),
            )
        # Neglect/fixation are primarily grounded in affected concepts. When
        # those concepts have cluster evidence, carry a couple of those
        # representatives too so the observation rests on mixed, inspectable
        # sources rather than concept ids alone.
        enriched = []
        for finding in findings:
            support: list[tuple[str, int]] = []
            if finding.shape in {"neglect", "fixation"}:
                for kind, item_id in finding.evidence:
                    if kind != "concept":
                        continue
                    try:
                        edges = self._concept_store.edges_into(
                            "concept", item_id,
                        )
                    except Exception:
                        continue
                    for edge in edges:
                        if str(edge.src_type) != "cluster":
                            continue
                        try:
                            source_id = int(edge.src_id)
                        except (TypeError, ValueError):
                            continue
                        if source_id > 0:
                            support.append(("cluster", source_id))
                    if len(support) >= 2:
                        break
            enriched.append(finding.with_evidence(support))
        findings = enriched
        stats["conduct_findings"] = len(findings)
        save_conduct_snapshot(
            self._kv_set,
            findings,
            cap=max(
                1,
                int(getattr(self._memory_settings, "conduct_snapshot_cap", 6)),
            ),
        )
        try:
            self._kv_set(CONDUCT_LAST_RUN_KEY, now.isoformat())
        except Exception:
            pass

        fingerprint = hashlib.sha256(
            repr([finding.fingerprint() for finding in findings]).encode("utf-8")
        ).hexdigest()[:20]
        sig_key = spec.sig_key or "concept_synth.conduct_sig.aiko"
        previous = self._load_sigs(sig_key)
        dirty = force or fingerprint != str(previous.get("fingerprint", ""))
        stats["conduct_dirty"] = bool(dirty)
        if not dirty or not findings:
            self._save_sigs(
                sig_key, {"fingerprint": fingerprint, "count": len(findings)}
            )
            return []
        proposals = spec.propose(
            ctx,
            findings=findings,
            existing=self._existing_for(spec),
        )
        if not proposals:
            # The fingerprint is the "already handled these findings" latch,
            # so writing it after a proposal pass that produced nothing
            # retires the findings permanently on the strength of one empty
            # return. That is how conduct reached zero rows ever while its
            # detector was working: a single silent LLM failure in August
            # closed the latch on a valid neglect finding forever. Leave it
            # open; the findings are recomputed cheaply next run.
            stats["conduct_latch_held_open"] = True
            return []
        self._save_sigs(
            sig_key, {"fingerprint": fingerprint, "count": len(findings)}
        )
        return proposals

    @staticmethod
    def _affinity_phrase(ct: Any, baseline: float = 0.0) -> str:
        """Render one cluster's engagement as a short, prompt-legible phrase
        (``32% engaged over 174 turns, vs 20% typical``). The denominator
        rides along so the model can weigh a confident rate against a thin
        one, and the baseline rides along because the *rate* alone reads as
        low: engagement labels are not balanced classes, so a topic at 32%
        against a 20% norm is a genuine standout and a prompt that shows
        only the 32% invites the model to dismiss it."""
        rate = ct.engaged_rate
        if rate is None:
            return "no settled evidence yet"
        phrase = (
            f"{round(float(rate) * 100)}% engaged over {int(ct.settled)} turns"
        )
        if baseline > 0.0:
            phrase += f", vs {round(float(baseline) * 100)}% typical"
        return phrase

    @staticmethod
    def _taste_fingerprint(rows: list[tuple[int, float, Any]]) -> str:
        """Stable hash of the offered affinity snapshot (rep + rounded rate +
        settled count). A topic that starts landing -- or accrues materially
        more settled evidence -- shifts the hash and re-fires an otherwise
        settled pass; small rate wobble does not."""
        key = "|".join(
            f"{rep}:{round(float(rate), 2)}:{int(ct.settled)}"
            for rep, rate, ct in sorted(rows, key=lambda r: int(r[0]))
        )
        return hashlib.sha1(key.encode("utf-8", "ignore")).hexdigest()[:16]

    # ── shared-moment passes (L7 ritual, H12 shared value) ──────────────

    #: ``kind`` -> (agent enable flag, stats key, default sig key). Two
    #: proposers read the same ``shared_moment`` groups and ask different
    #: questions of them: L7 names what the pair repeatedly *does*, H12 the
    #: commitment that doing reveals.
    _SHARED_MOMENT_PASSES: dict[str, tuple[str, str, str]] = {
        "ritual": (
            "ritual_synthesis_enabled",
            "ritual_dirty",
            "concept_synth.ritual_sig",
        ),
        "value": (
            "shared_value_synthesis_enabled",
            "shared_value_dirty",
            "concept_synth.shared_value_sig",
        ),
    }

    def _run_ritual_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """Group recurring ``shared_moment`` memories and offer the groups.

        Evidence is the constituent moments; the recurrence itself lives in
        the grouping (single-link cosine), not in an edge-schema change.
        Count + max-id watermark dirty-tracking so a settled corpus is a
        fast no-op. Each proposer on this population carries its own flag,
        stats key and watermark, so one being disabled or settled never
        speaks for the other.
        """
        flag, dirty_key, default_sig = self._SHARED_MOMENT_PASSES.get(
            spec.kind,
            ("ritual_synthesis_enabled", "ritual_dirty",
             "concept_synth.ritual_sig"),
        )
        if not bool(getattr(self._agent_settings, flag, True)):
            stats[dirty_key] = False
            return []

        from app.core.concepts import ritual_grouping as _rg

        rows = self._memory_store.iter_by_kind("shared_moment")
        count = len(rows)
        feedback_rows = ([m for m in rows if (m.metadata or {}).get("interaction_feedback_id")]
                         if spec.kind == "ritual" else [])
        if count < self._ritual_min_moments and len(feedback_rows) < self._ritual_group_min_size:
            stats[dirty_key] = False
            return []
        max_id = max((int(m.id) for m in rows), default=0)

        sig_key = spec.sig_key or default_sig
        prev = self._load_sigs(sig_key)
        delta = self._dirty_size_delta
        prev_count = int(prev.get("count", 0)) if prev else 0
        prev_max = int(prev.get("max_id", 0)) if prev else 0
        is_dirty = (
            force
            or (not prev)
            or abs(count - prev_count) >= delta
            or max_id != prev_max
        )
        stats[dirty_key] = bool(is_dirty)
        if not is_dirty:
            return []

        feedback = None
        feedback_max = max((m.id for m in feedback_rows), default=0)
        if feedback_rows:
            from app.core.memory.observation_receipts import receipt_sources_current
            from app.core.memory.recall_records import owned

            owner = self._user_id_provider() if self._user_id_provider else ""
            rows = [m for m in rows if not (m.metadata or {}).get("interaction_feedback_id")]
            if force or feedback_max != (prev or {}).get("feedback_max"):
                recent = sorted((m for m in feedback_rows if owned(m.source_session, owner)),
                                key=lambda m: m.id, reverse=True)[:64]
                current = [m for m in recent if m.metadata.get("moment_evidence")
                           and receipt_sources_current(m.metadata["moment_evidence"],
                                                       self._memory_store)]
                feedback = _rg.feedback_group(current, self._ritual_group_min_size)
        moments = [
            mi
            for mi in (_rg.moment_from_memory(m) for m in rows)
            if mi is not None
        ]
        groups = _rg.group_moments(
            moments,
            min_size=self._ritual_group_min_size,
            similarity=self._ritual_group_similarity,
        )[: self._max_ritual_groups]
        if feedback is not None:
            groups = [feedback, *groups][:self._max_ritual_groups]

        # Always advance the watermark, even when nothing grouped: otherwise an
        # unchanged, ungroupable corpus would re-run (and re-call the LLM)
        # every idle tick.
        proposals = spec.propose(
            ctx,
            groups=groups,
            existing=self._existing_for(spec),
        ) if groups else []
        self._save_sigs(sig_key, {"count": count, "max_id": max_id, "feedback_max": feedback_max})
        return proposals

    # ── shared-arc pass (L29a) ──────────────────────────────────────────

    def _run_shared_arc_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L29a shared-arc pass: cut episodes out of the ``shared_moment``
        stream and offer each as a candidate *closed joint arc*.

        Deliberately does NOT go through ``_ordered_candidates``. That builder
        sources from subject-dominant topic clusters, and ``_dominant_clusters``
        is a user/aiko binary with no third branch -- ``subject="relationship"``
        would fall through to the user filter and get the wrong population.
        Cluster membership also has no time axis, so two separate pushes at the
        same topic months apart would arrive as one incoherent arc. Episodes
        need both axes, which is what
        :func:`shared_arc_grouping.group_episodes` provides.

        Count + max-id watermark dirty-tracking (same shape as the ritual pass,
        since it reads the same population) so a settled corpus is a fast
        no-op."""
        if not bool(
            getattr(self._agent_settings, "shared_arc_synthesis_enabled", True)
        ):
            stats["shared_arc_dirty"] = False
            return []

        from app.core.concepts import ritual_grouping as _rg
        from app.core.concepts import shared_arc_grouping as _sag

        rows = self._memory_store.iter_by_kind("shared_moment")
        count = len(rows)
        min_chain = self._shared_arc_min_chain
        if count < min_chain:
            stats["shared_arc_dirty"] = False
            return []
        max_id = max((int(m.id) for m in rows), default=0)

        sig_key = spec.sig_key or "concept_synth.narrative_sig.relationship"
        prev = self._load_sigs(sig_key)
        delta = self._dirty_size_delta
        prev_count = int(prev.get("count", 0)) if prev else 0
        prev_max = int(prev.get("max_id", 0)) if prev else 0
        is_dirty = (
            force
            or (not prev)
            or abs(count - prev_count) >= delta
            or max_id != prev_max
        )
        stats["shared_arc_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        moments = [
            mi
            for mi in (_rg.moment_from_memory(m) for m in rows)
            if mi is not None
        ]
        episodes = _sag.group_episodes(
            moments,
            min_chain=min_chain,
            similarity=self._shared_arc_similarity,
            gap_days=self._shared_arc_gap_days,
            quiet_days=self._shared_arc_quiet_days,
            # The worker clock, so the debug-clock tools can fast-forward an
            # episode past its quiet period instead of waiting out real days.
            now=self._clock(),
        )[: self._max_shared_arc_episodes]

        # Advance the watermark even when nothing grouped, so an unchanged,
        # unsegmentable corpus doesn't re-run every idle tick.
        self._save_sigs(sig_key, {"count": count, "max_id": max_id})
        if not episodes:
            return []

        by_id = {int(m.id): m for m in rows}
        candidates: list[NarrativeCandidate] = []
        for episode in episodes:
            members = [
                by_id[mid] for mid in episode.member_ids if mid in by_id
            ]
            if len(members) < min_chain:
                continue
            candidates.append(
                NarrativeCandidate(
                    # An episode has no cluster representative, so the first
                    # member's id stands in -- stable for as long as the
                    # episode starts where it starts.
                    rep=int(episode.member_ids[0]),
                    label=self._shared_arc_label(episode),
                    subject=spec.subject,
                    memories=members,
                )
            )
        if not candidates:
            return []

        return spec.propose(
            ctx,
            candidates=candidates,
            min_chain=min_chain,
            existing=self._existing_for(spec),
        )

    @staticmethod
    def _shared_arc_label(episode: Any) -> str:
        """Prompt-side theme label for an episode. The proposer names the arc
        itself; this is only orientation, so it leads with where the story
        starts and how long it ran."""
        opener = episode.members[0].text if episode.members else ""
        opener = opener if len(opener) <= 80 else opener[:77].rstrip() + "\u2026"
        span = episode.span_days
        if span >= 1.0:
            return f"{opener} (over {span:.0f} day(s), {episode.size} moments)"
        return f"{opener} ({episode.size} moments)"

    # ── ordered-sequence passes (L8 narrative + L14 aspiration) ─────────

    def _ordered_candidates(
        self,
        spec: ProposerSpec,
        stats: dict[str, Any],
        *,
        dirty_stat_key: str,
        force: bool,
        min_chain: int,
        max_clusters: int,
        max_memories: int,
        min_span_days: float = 0.0,
    ) -> list[NarrativeCandidate]:
        """Shared candidate-builder for the ``sequence`` passes.

        Offers each subject-dominant topic cluster's member memories in
        temporal order as a :class:`NarrativeCandidate`, with per-subject
        size/label dirty-tracking so a settled corpus is a fast no-op. L8
        narrative calls it with ``min_span_days=0`` (closure, not span, is its
        bar); L14 aspiration passes a span floor (a trajectory must cover
        time). ``dirty_stat_key`` is OR-in'd True (never reset) because the two
        subject passes share one stat, so an empty aiko pass must not clobber a
        dirty user pass."""
        subject = spec.subject
        subject_clusters = self._dominant_clusters(subject)
        if not subject_clusters:
            return []
        try:
            clusters = self._topic_graph.topic_clusters()
        except Exception:
            log.debug("topic_clusters failed (sequence pass)", exc_info=True)
            clusters = []
        by_rep = {int(c.representative_id): c for c in clusters}

        sig_key = spec.sig_key or (
            "concept_synth." + spec.kind + "_sig." + subject
        )
        sigs = self._load_sigs(sig_key)
        delta = self._dirty_size_delta
        dirty: list[tuple[int, str, int, int, bool]] = []  # rep,label,size,drift,new
        for rep, label, size, _kinds in subject_clusters:
            prev = sigs.get(str(rep))
            if prev is None:
                dirty.append((rep, label, size, size, True))
                continue
            prev_size = int(prev.get("size", 0))
            prev_label = str(prev.get("label", ""))
            drift = abs(size - prev_size)
            if force or prev_label != label or drift >= delta:
                dirty.append((rep, label, size, drift, False))

        if not dirty:
            return []
        stats[dirty_stat_key] = True

        # Never-processed first, then largest drift.
        dirty.sort(key=lambda d: (0 if d[4] else 1, -d[3]))
        focus_rows = dirty[:max_clusters]

        candidates: list[NarrativeCandidate] = []
        for rep, label, _size, _drift, _new in focus_rows:
            cluster = by_rep.get(int(rep))
            if cluster is None:
                continue
            from app.core.memory.memory_origin import claim_source_refusal

            mems = [m for m in self._ordered_memories(cluster.member_ids)
                    if claim_source_refusal(m, subject=subject, kind=spec.kind) is None]
            if len(mems) < min_chain:
                # Too short to be a chain yet -- still marked processed below so
                # it doesn't re-run until it actually grows.
                continue
            if min_span_days > 0 and self._span_days(mems) < min_span_days:
                # Not enough time covered for a *sustained* direction (L14).
                continue
            candidates.append(
                NarrativeCandidate(
                    rep=int(rep),
                    label=label,
                    subject=subject,
                    memories=mems[:max_memories],
                )
            )

        # Persist sigs: processed focus reps fresh (even the skipped ones, so
        # they only re-run once they grow); unprocessed dirty reps keep their
        # old signature so they drain next run (mirrors the cluster pass).
        processed = {rep for rep, _l, _s, _d, _n in focus_rows}
        current = {rep: (label, size) for rep, label, size, _k in subject_clusters}
        new_sigs: dict[str, dict[str, Any]] = {}
        for rep, (label, size) in current.items():
            if rep in processed:
                new_sigs[str(rep)] = {"size": size, "label": label}
            elif str(rep) in sigs:
                new_sigs[str(rep)] = sigs[str(rep)]
        self._save_sigs(sig_key, new_sigs)
        return candidates

    def _run_narrative_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L8 narrative pass: offer each subject-dominant topic cluster's member
        memories, in temporal order, as a candidate *closed* causal arc. The
        chain order is written to ``concept_edges.ordinal`` (the first
        ``sequence`` kind). Subject-parameterized (``spec.subject`` = user /
        aiko). Per-subject size/label dirty-tracking via the shared builder."""
        if not bool(
            getattr(self._agent_settings, "narrative_synthesis_enabled", True)
        ):
            return []
        min_chain = self._narrative_min_chain
        candidates = self._ordered_candidates(
            spec,
            stats,
            dirty_stat_key="narrative_dirty",
            force=force,
            min_chain=min_chain,
            max_clusters=self._max_narrative_clusters_per_run,
            max_memories=self._max_narrative_memories,
        )
        if not candidates:
            return []
        return spec.propose(
            ctx,
            candidates=candidates,
            min_chain=min_chain,
            existing=self._existing_for(spec, focus=candidates),
        )

    def _run_aspiration_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L14 aspiration pass: the open-ended sibling of narrative. Offers the
        same temporally-ordered candidates, but with a minimum evidence *span*
        (a trajectory must cover time) and lets the proposer name a *direction*
        rather than a closed arc. Gated by ``agent.aspiration_synthesis_enabled``."""
        if not bool(
            getattr(self._agent_settings, "aspiration_synthesis_enabled", True)
        ):
            return []
        min_chain = self._aspiration_min_chain
        candidates = self._ordered_candidates(
            spec,
            stats,
            dirty_stat_key="aspiration_dirty",
            force=force,
            min_chain=min_chain,
            max_clusters=self._max_aspiration_clusters_per_run,
            max_memories=self._max_aspiration_memories,
            min_span_days=self._aspiration_min_span_days,
        )
        if not candidates:
            return []
        return spec.propose(
            ctx,
            candidates=candidates,
            min_chain=min_chain,
            existing=self._existing_for(spec, focus=candidates),
        )

    # ── boundary pass (L18) ─────────────────────────────────────────────

    def _run_boundary_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L18 boundary pass: mine behaviour-gating lines for ``spec.subject``
        from a *hybrid* of topic clusters AND Aiko's explicit remembered
        anchors -- ``self_tagged`` notes about the user for ``subject="user"``,
        ``self`` / ``reflection`` / ``diary`` notes about herself for
        ``subject="aiko"``. L18e also folds ``preference`` memories into the
        user pool when ``agent.boundary_evidence_broadening_enabled`` (stated
        tastes/limits that never became a deliberate anchor). The proposer's
        composition rule lets a single *deliberate* anchor seed a boundary and
        requires two sources for anything else, so widening the pool here
        widens what can be *noticed* without lowering what it takes to mint
        a standing line (L46).
        Combined cluster + memory dirty-tracking (mirrors :meth:`_run_aiko_pass`)
        so a settled corpus is a fast no-op. Gated by
        ``agent.boundary_synthesis_enabled``."""
        if not bool(
            getattr(self._agent_settings, "boundary_synthesis_enabled", True)
        ):
            return []
        subject = spec.subject
        if subject == "aiko":
            anchor_kinds: tuple[str, ...] = AIKO_SELF_KINDS
        else:
            # L18e: broaden past deliberate anchors to stated preferences/limits
            # (the proposer rejects non-boundary tastes), unless disabled.
            broaden = bool(
                getattr(
                    self._agent_settings,
                    "boundary_evidence_broadening_enabled",
                    True,
                )
            )
            anchor_kinds = (
                ("self_tagged", "preference") if broaden else ("self_tagged",)
            )
        pop = self._memory_store.iter_by_kinds(anchor_kinds)
        mem_count = len(pop)
        clusters = self._dominant_clusters(subject)
        if mem_count == 0 and not clusters:
            return []
        mem_max_id = max((int(m.id) for m in pop), default=0)

        sig_key = spec.sig_key or ("concept_synth.boundary_sig." + subject)
        prev = self._load_sigs(sig_key)
        delta = self._dirty_size_delta

        cluster_reps = {int(rep) for rep, _l, _s, _k in clusters}
        memory_batch = select_memory_batch(
            pop, prev, excluded_ids=cluster_reps,
            limit=self._max_boundary_memories, force=force,
        )
        stats["memory_dirty_remaining"] = (
            int(stats.get("memory_dirty_remaining", 0)) + memory_batch.remaining
        )
        mem_dirty = force or (not prev) or bool(memory_batch.pending)

        prev_clusters = prev.get("clusters", {}) if prev else {}
        dirty_clusters: list[tuple[int, str, int, int, bool]] = []
        for rep, label, size, _kinds in clusters:
            p = prev_clusters.get(str(rep))
            if p is None:
                dirty_clusters.append((rep, label, size, size, True))
                continue
            prev_size = int(p.get("size", 0))
            prev_label = str(p.get("label", ""))
            drift = abs(size - prev_size)
            if force or prev_label != label or drift >= delta:
                dirty_clusters.append((rep, label, size, drift, False))

        is_dirty = force or mem_dirty or bool(dirty_clusters)
        stats["boundary_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        cluster_index = [
            (rep, label, size) for rep, label, size, _k in clusters
        ]
        dirty_clusters.sort(key=lambda d: (0 if d[4] else 1, -d[3]))
        focus_rows = dirty_clusters[: self._max_clusters_per_run]
        focus_reps = {rep for rep, _l, _s, _d, _n in focus_rows}
        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=label,
                size=size,
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, label, size, _drift, _new in focus_rows
        ]

        batch = memory_batch.rows

        proposals = spec.propose(
            ctx,
            focus_clusters=focus_clusters,
            cluster_index=cluster_index,
            memories=batch,
            existing=self._existing_for(
                spec, focus=focus_clusters, memories=batch
            ),
        )

        # Persist combined signature. Processed focus reps go fresh; unprocessed
        # dirty clusters keep their old signature so they stay dirty and drain
        # next run (mirrors the aiko pass).
        current = {rep: (label, size) for rep, label, size, _k in clusters}
        new_clusters: dict[str, dict[str, Any]] = {}
        for rep, (label, size) in current.items():
            if rep in focus_reps:
                new_clusters[str(rep)] = {"size": size, "label": label}
            elif str(rep) in prev_clusters:
                new_clusters[str(rep)] = prev_clusters[str(rep)]
        self._save_sigs(
            sig_key,
            {
                "mem_count": mem_count,
                "mem_max_id": mem_max_id,
                "mem_fingerprints": memory_batch.fingerprints,
                "mem_origin_max_id": memory_batch.origin_max_id,
                "clusters": new_clusters,
            },
        )
        return proposals

    def _run_comm_style_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L23 communication-style pass: mine self-authored delivery-style lines
        for ``spec.subject`` from topic clusters and remembered anchors.
        User anchors include ``self_tagged`` and source-checked preferences.
        Aiko anchors include ``self``, ``reflection`` and ``diary``. A persisted
        style-signal digest (K13 labels + the profile ``communication_style``
        field) steers labeling only -- it is never evidence -- so a
        concept still needs real cluster/memory grounding (the proposer's
        composition rule lets a single anchor seed a line). Combined cluster +
        memory dirty-tracking, with a digest hash folded in so a material shift
        in the observed style re-fires the pass. Gated by
        ``agent.communication_style_synthesis_enabled``."""
        if not bool(
            getattr(
                self._agent_settings,
                "communication_style_synthesis_enabled",
                True,
            )
        ):
            return []
        subject = spec.subject
        explicit_ids: set[int] = set()
        if subject == "aiko":
            pop = self._memory_store.iter_by_kinds(AIKO_SELF_KINDS)
        else:
            from app.core.concepts.concept_applicability import reported_preference_current

            user_id = (self._user_id_provider() if self._user_id_provider else "") or ""
            pop = []
            for row in self._memory_store.iter_by_kinds(("self_tagged", "preference")):
                if row.kind == "preference":
                    if not reported_preference_current(
                        row, self._memory_store, self._concept_store._db, user_id,
                    ):
                        continue
                    explicit_ids.add(int(row.id))
                pop.append(row)
        mem_count = len(pop)
        clusters = self._dominant_clusters(subject)
        if mem_count == 0 and not clusters:
            return []
        mem_max_id = max((int(m.id) for m in pop), default=0)

        # Style digest guides labeling (not evidence). Its hash is part of the
        # dirty key so a material style shift re-fires an otherwise-settled pass.
        digest = self._build_style_digest(subject)
        digest_hash = hashlib.sha1(
            digest.encode("utf-8", "ignore")
        ).hexdigest()[:12]

        sig_key = spec.sig_key or ("concept_synth.comm_style_sig." + subject)
        prev = self._load_sigs(sig_key)
        delta = self._dirty_size_delta

        cluster_reps = {int(rep) for rep, _l, _s, _k in clusters}
        memory_batch = select_memory_batch(
            pop, prev, excluded_ids=cluster_reps - explicit_ids,
            limit=self._max_comm_style_memories, force=force,
        )
        stats["memory_dirty_remaining"] = (
            int(stats.get("memory_dirty_remaining", 0)) + memory_batch.remaining
        )
        prev_digest = str(prev.get("digest_hash", "")) if prev else ""
        mem_dirty = force or (not prev) or bool(memory_batch.pending)
        digest_dirty = bool(digest_hash) and digest_hash != prev_digest

        prev_clusters = prev.get("clusters", {}) if prev else {}
        dirty_clusters: list[tuple[int, str, int, int, bool]] = []
        for rep, label, size, _kinds in clusters:
            p = prev_clusters.get(str(rep))
            if p is None:
                dirty_clusters.append((rep, label, size, size, True))
                continue
            prev_size = int(p.get("size", 0))
            prev_label = str(p.get("label", ""))
            drift = abs(size - prev_size)
            if force or prev_label != label or drift >= delta:
                dirty_clusters.append((rep, label, size, drift, False))

        is_dirty = force or mem_dirty or digest_dirty or bool(dirty_clusters)
        stats["comm_style_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        cluster_index = [
            (rep, label, size) for rep, label, size, _k in clusters
        ]
        dirty_clusters.sort(key=lambda d: (0 if d[4] else 1, -d[3]))
        focus_rows = dirty_clusters[: self._max_clusters_per_run]
        focus_reps = {rep for rep, _l, _s, _d, _n in focus_rows}
        focus_clusters = [
            FocusCluster(
                rep=rep,
                label=label,
                size=size,
                representative=self._memory_content(rep),
                digest=self._digest_for_rep(rep),
            )
            for rep, label, size, _drift, _new in focus_rows
        ]

        batch = memory_batch.rows

        proposals = spec.propose(
            ctx,
            focus_clusters=focus_clusters,
            cluster_index=cluster_index,
            memories=batch,
            existing=self._existing_for(
                spec, focus=focus_clusters, memories=batch
            ),
            style_digest=digest,
        )

        current = {rep: (label, size) for rep, label, size, _k in clusters}
        new_clusters: dict[str, dict[str, Any]] = {}
        for rep, (label, size) in current.items():
            if rep in focus_reps:
                new_clusters[str(rep)] = {"size": size, "label": label}
            elif str(rep) in prev_clusters:
                new_clusters[str(rep)] = prev_clusters[str(rep)]
        self._save_sigs(
            sig_key,
            {
                "mem_count": mem_count,
                "mem_max_id": mem_max_id,
                "mem_fingerprints": memory_batch.fingerprints,
                "mem_origin_max_id": memory_batch.origin_max_id,
                "digest_hash": digest_hash,
                "clusters": new_clusters,
            },
        )
        return proposals

    def _run_tension_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L12 tension pass -- the first *meta* proposer. Unlike every other
        pass the raw material is not clusters/memories but the small set of
        active BASE (non-meta) concepts for ``spec.subject``: the ``user`` /
        ``aiko`` lenses read that subject's own actives, while ``relationship``
        pairs across both subjects for a cross-subject value clash. The proposer
        names two of those concepts held in friction and cites them as
        ``("concept", id)`` evidence.

        Offering only non-meta actives is what keeps the meta depth cap (no
        meta-of-meta) true by construction, and reading ``status="active"`` is
        the dependency-ordering guarantee (a tension can only be built on
        promoted bases). Dirty-tracked on a fingerprint of the offered pool (ids
        + rounded confidence + live/quiet hint) so a settled graph is a fast
        no-op, but a base going quiet or shifting confidence re-fires the pass.
        Gated by ``agent.tension_synthesis_enabled``."""
        if not bool(
            getattr(self._agent_settings, "tension_synthesis_enabled", True)
        ):
            return []
        subject = spec.subject
        cap = self._max_tension_concepts
        if subject == "relationship":
            half = max(2, cap // 2)
            pool = (
                self._active_tension_bases("user", half)
                + self._active_tension_bases("aiko", half)
            )
        else:
            pool = self._active_tension_bases(subject, cap)

        # A tension needs at least two concepts to hold in friction; for the
        # relationship lens it needs at least one of each subject. Leave the
        # shared ``tension_dirty`` flag untouched on an early-out (the three
        # tension specs share it, so it accumulates via OR below).
        if len(pool) < 2:
            return []
        if subject == "relationship" and not (
            any(b.subject == "user" for b in pool)
            and any(b.subject == "aiko" for b in pool)
        ):
            return []

        sig_key = spec.sig_key or ("concept_synth.tension_sig." + subject)
        prev = self._load_sigs(sig_key)
        fingerprint = self._tension_fingerprint(pool)
        prev_fp = str(prev.get("fingerprint", "")) if prev else ""
        is_dirty = force or fingerprint != prev_fp
        # OR-accumulate: user / relationship / aiko all share the flag, so a
        # later empty lens must not clear an earlier dirty one.
        stats["tension_dirty"] = bool(stats.get("tension_dirty")) or bool(
            is_dirty
        )
        if not is_dirty:
            return []

        proposals = spec.propose(
            ctx,
            concepts=pool,
            existing=self._existing_for(spec),
        )
        self._save_sigs(
            sig_key, {"fingerprint": fingerprint, "count": len(pool)}
        )
        return proposals

    # ── L17d self-correction pass ──────────────────────────────────────

    def _run_self_correction_pass(
        self,
        ctx: ProposerContext,
        spec: ProposerSpec,
        stats: dict[str, Any],
        force: bool = False,
    ) -> list[CandidateProposal]:
        """L17d: propose a rule about her own conduct from her corrections.

        The only pass whose raw material is Aiko's own recorded history. It
        reads salient ``subject="aiko"`` learning events, embeds each
        ``because`` clause, and groups them; a group that covers enough
        *distinct* beliefs over enough time is offered to the proposer as a
        candidate habit.

        Three gates, because the failure mode here is worse than a missed
        insight -- a wrong rule about herself changes how she behaves:

        - The evidence floor counts distinct beliefs, not events (enforced in
          :func:`cluster_corrections`), so one belief she keeps flip-flopping
          on cannot become a claim about her character.
        - A ``kv_meta`` cooldown means she cannot rewrite her working strategy
          weekly, however much history accumulates.
        - Dirty-tracking on the newest learning-event id, so a settled record
          is a fast no-op with zero LLM calls.
        """
        if not bool(
            getattr(
                self._agent_settings, "concept_self_correction_enabled", True
            )
        ):
            return []
        store = self._learning_store
        if store is None:
            return []
        now = self._clock()
        cooldown_days = max(
            0.0,
            self._f_setting("concept_self_correction_cooldown_days", 14.0),
        )
        sig_key = spec.sig_key or "concept_synth.self_correction_sig.aiko"
        prev = self._load_sigs(sig_key)
        if not force and cooldown_days > 0.0:
            last = _parse_iso(str(prev.get("last_run_at", "")) or None)
            if last is not None and (
                (now - last).total_seconds() < cooldown_days * 86400.0
            ):
                return []

        min_salience = self._f_setting(
            "concept_self_correction_min_salience", 0.5
        )
        max_events = max(
            10,
            int(self._i_setting("concept_self_correction_max_events", 200)),
        )
        try:
            events = store.list(
                limit=max_events,
                subject="aiko",
                min_salience=min_salience,
            )
        except Exception:
            log.debug("self-correction: learning read failed", exc_info=True)
            return []
        # A correction is a belief being *superseded* or rewritten; an
        # emergence has no prior belief and so says nothing about a habit.
        rows = [
            event
            for event in events
            if int(getattr(event, "prior_concept_id", 0) or 0) > 0
            and str(getattr(event, "because", "") or "").strip()
        ]
        if len(rows) < 2:
            stats["self_correction_dirty"] = False
            return []

        newest = max(int(event.event_id) for event in rows)
        prev_newest = int(prev.get("max_event_id", 0)) if prev else 0
        is_dirty = force or newest != prev_newest
        stats["self_correction_dirty"] = bool(is_dirty)
        if not is_dirty:
            return []

        clusters = self._correction_clusters(rows)
        stats["self_correction_clusters"] = len(clusters)
        # Advance the watermark either way: an unchanged record that groups
        # into nothing must not re-embed and re-run every tick.
        self._save_sigs(
            sig_key,
            {
                "max_event_id": newest,
                "clusters": len(clusters),
                "last_run_at": now.isoformat(),
            },
        )
        if not clusters:
            return []
        return spec.propose(
            ctx,
            clusters=clusters,
            existing=self._existing_for(spec),
        )

    def _correction_clusters(self, rows: "Sequence[Any]") -> list[Any]:
        """Embed each correction's ``because`` clause and group them.

        The ``because`` is what carries the pattern -- it is the causal
        sentence the L17b classifier wrote about *why* the belief moved -- so
        it is what gets embedded, not the labels. Embedding failures drop the
        row rather than the batch.

        Prior-belief ids are resolved through the alias map, for two reasons:
        the evidence edge has to point at a row that still exists, and two
        corrections to beliefs that have since been merged are corrections to
        one belief, which is what the distinct-belief floor is counting.
        """
        from app.core.concepts.self_correction import (
            CorrectionInput,
            cluster_corrections,
        )

        inputs: list[CorrectionInput] = []
        for event in rows:
            because = str(getattr(event, "because", "") or "").strip()
            try:
                vec = self._embedder.embed(because)
            except Exception:
                log.debug("self-correction: embed failed", exc_info=True)
                continue
            if vec is None:
                continue
            inputs.append(
                CorrectionInput(
                    event_id=int(getattr(event, "event_id", 0) or 0),
                    embedding=vec,
                    because=because,
                    prior_concept_id=self._resolve_prior(
                        int(getattr(event, "prior_concept_id", 0) or 0)
                    ),
                    kind=str(getattr(event, "kind", "") or ""),
                    shape=str(getattr(event, "shape", "") or ""),
                    old_label=str(getattr(event, "old_label", "") or ""),
                    new_label=str(getattr(event, "new_label", "") or ""),
                    at=str(getattr(event, "created_at", "") or ""),
                    salience=float(getattr(event, "salience", 0.0) or 0.0),
                )
            )
        if not inputs:
            return []
        try:
            return cluster_corrections(
                inputs,
                min_beliefs=max(
                    2,
                    int(
                        self._i_setting(
                            "concept_self_correction_evidence_floor", 3
                        )
                    ),
                ),
                min_span_days=self._f_setting(
                    "concept_self_correction_min_span_days", 7.0
                ),
                similarity=self._f_setting(
                    "concept_self_correction_similarity", 0.55
                ),
                max_clusters=max(
                    1,
                    int(
                        self._i_setting(
                            "concept_self_correction_max_rules", 2
                        )
                    ),
                ),
            )
        except Exception:
            log.debug("self-correction: clustering failed", exc_info=True)
            return []

    def _resolve_prior(self, concept_id: int) -> int:
        """The id a superseded belief lives under now (itself, usually)."""
        store = self._learning_store
        if store is None or concept_id <= 0:
            return concept_id
        try:
            return int(store.resolve_alias(concept_id))
        except Exception:
            return concept_id

    def _f_setting(self, name: str, default: float) -> float:
        try:
            return float(getattr(self._memory_settings, name, default))
        except (TypeError, ValueError):
            return default

    def _i_setting(self, name: str, default: int) -> int:
        try:
            return int(getattr(self._memory_settings, name, default))
        except (TypeError, ValueError):
            return default

    def _active_tension_bases(
        self, subject: str, limit: int
    ) -> list[TensionBase]:
        """The active, non-meta concepts for ``subject``, highest-confidence
        first and capped at ``limit``, rendered as :class:`TensionBase` rows for
        the tension proposer. Excluding ``evidence_model=="meta"`` is the meta
        depth cap (a tension can never reference another tension)."""
        try:
            rows = [
                c
                for c in self._concept_store.list_by(
                    status="active", subject=subject
                )
                if c.evidence_model != "meta"
            ]
        except Exception:
            log.debug("tension base list failed (%s)", subject, exc_info=True)
            return []
        rows.sort(key=lambda c: float(c.confidence), reverse=True)
        rows = rows[: max(2, int(limit))]
        now = _parse_iso(_now_iso())
        return [
            TensionBase(
                id=int(c.concept_id),
                subject=str(c.subject),
                kind=str(c.kind),
                label=str(c.label),
                rationale=str(c.rationale or ""),
                confidence=float(c.confidence),
                hint=self._activity_hint(c, now),
            )
            for c in rows
        ]

    def _as_tension_base(
        self, concept: Concept, now: "datetime | None"
    ) -> TensionBase:
        return TensionBase(
            id=int(concept.concept_id),
            subject=str(concept.subject),
            kind=str(concept.kind),
            label=str(concept.label),
            rationale=str(concept.rationale or ""),
            confidence=float(concept.confidence),
            hint=self._activity_hint(concept, now),
        )

    def _pick_diverse_concepts(
        self, rows: list[Concept], limit: int
    ) -> list[Concept]:
        """Greedy take of ``limit`` rows, skipping a candidate whose label
        embedding is at or above :data:`DEDUPE_COS` against an already-
        picked one. Missing embeddings cannot be judged and always pass.
        Highest-confidence (the incoming sort) is kept as the family
        representative."""
        cap = max(2, int(limit))
        picked: list[Concept] = []
        for row in rows:
            if len(picked) >= cap:
                break
            if self._too_similar_to_picked(row, picked):
                continue
            picked.append(row)
        return picked

    @staticmethod
    def _too_similar_to_picked(
        row: Concept, picked: list[Concept]
    ) -> bool:
        if not picked:
            return False
        for other in picked:
            score = vector_cosine(row.embedding, other.embedding)
            if score is not None and score >= DEDUPE_COS:
                return True
        return False

    def _existing_generalizations(
        self, spec: ProposerSpec, *, depth: int, concepts: Sequence[Any] = ()
    ) -> list[ExistingConcept]:
        """Existing generalizations at exactly ``depth``, so L1 cannot
        reinforce an L2 with bases and L2 cannot reinforce an L1."""
        memo: dict[int, int] = {}
        eligible = [
            concept for concept in self._concept_store.list_by(
                subject=spec.subject, kind=spec.kind
            )
            if meta_depth(self._concept_store, concept.concept_id, memo=memo) == int(depth)
        ]
        return self._existing_for(
            spec, concepts=concepts, eligible=eligible, scope=f":depth{depth}"
        )

    @staticmethod
    def _activity_hint(concept: Concept, now: "datetime | None") -> str:
        """A coarse 'live vs quiet' hint from ``last_reinforced_at`` -- the L4
        'one pattern hot while a normally-paired one has gone dormant' signal in
        cheap form. Empty when it can't be dated or sits in the middle band."""
        ts = _parse_iso(getattr(concept, "last_reinforced_at", None) or "")
        if ts is None or now is None:
            return ""
        days = (now - ts).total_seconds() / 86400.0
        if days <= 7.0:
            return "live lately"
        if days >= 30.0:
            return "gone quiet lately"
        return ""

    @staticmethod
    def _tension_fingerprint(pool: list[TensionBase]) -> str:
        """Stable hash of the offered base pool (ids + rounded confidence +
        live/quiet hint). Folding the hint in means a concept going quiet -- a
        new tension signal -- re-fires an otherwise-settled pass."""
        key = "|".join(
            f"{b.id}:{round(float(b.confidence), 1)}:{b.hint}"
            for b in sorted(pool, key=lambda b: int(b.id))
        )
        return hashlib.sha1(key.encode("utf-8", "ignore")).hexdigest()[:16]

    def _build_style_digest(self, subject: str) -> str:
        """Compact, persisted read of how the user communicates -- the K13
        style-signal labels + the distilled profile ``communication_style``
        field -- rendered as one short line for the proposer prompt.

        This is *guidance only* (never evidence). For ``subject="user"`` it reads
        as "how {user} writes lately"; for ``subject="aiko"`` the same user read
        is framed as "what he responds to", so Aiko's self-authored style adapts
        to him. Returns ``""`` when the sources are absent (cold install / tests)
        or too thin to have warmed up -- the pass then runs on anchors + clusters
        alone."""
        uid = ""
        try:
            uid = (self._user_id_provider() if self._user_id_provider else "") or ""
        except Exception:
            uid = ""
        if not uid:
            return ""

        parts: list[str] = []

        # K13 style-signal labels from the persisted window (no live analyzer).
        if self._style_signal_store is not None:
            try:
                blob = self._style_signal_store.load(uid)
            except Exception:
                blob = None
            if isinstance(blob, dict):
                try:
                    from app.core.persona.style_signal import StyleSignalAnalyzer

                    analyzer = StyleSignalAnalyzer(
                        agent_settings=self._agent_settings
                    )
                    analyzer.from_dict(blob)
                    sig = analyzer.current_signal()
                    labels = (
                        analyzer.labels_for_signal(sig) if sig else []
                    )
                except Exception:
                    labels = []
                if labels:
                    parts.append("writes: " + ", ".join(labels))

        # Distilled profile communication_style field.
        if self._user_profile_store is not None:
            try:
                entry = self._user_profile_store.fields(uid).get(
                    "communication_style"
                )
            except Exception:
                entry = None
            value = str(getattr(entry, "value", "") or "").strip()
            if value:
                parts.append("noted style: " + value)

        if not parts:
            return ""

        who = (
            "How he writes / what he responds to"
            if subject == "aiko"
            else "How the user writes lately"
        )
        return who + " -- " + "; ".join(parts)

    @staticmethod
    def _span_days(mems: list[Any]) -> float:
        """Days between the earliest and latest member's effective timestamp
        (``event_time`` when set, else ``created_at``). ``0`` when it can't be
        parsed. ``mems`` is assumed already in temporal order."""
        def _eff(m: Any) -> str:
            et = getattr(m, "event_time", None)
            if isinstance(et, str) and et.strip():
                return et
            return str(getattr(m, "created_at", "") or "")

        if len(mems) < 2:
            return 0.0
        first = _parse_iso(_eff(mems[0]))
        last = _parse_iso(_eff(mems[-1]))
        if first is None or last is None:
            return 0.0
        return abs((last - first).total_seconds()) / 86400.0

    def _ordered_memories(self, member_ids: "tuple[int, ...] | list[int]") -> list[Any]:
        """Resolve ``member_ids`` to Memory rows in **temporal order** -- by
        ``event_time`` when set, else ``created_at`` (both ISO-8601, so string
        order is chronological). Unresolvable ids are dropped."""
        rows = self._memory_store.get_many([int(m) for m in member_ids])
        mems = list(rows.values())

        def _key(m: Any) -> str:
            et = getattr(m, "event_time", None)
            if isinstance(et, str) and et.strip():
                return et
            return str(getattr(m, "created_at", "") or "")

        mems.sort(key=_key)
        return mems

    def _existing_for(
        self,
        spec: ProposerSpec,
        *,
        focus: "Sequence[Any]" = (),
        memories: "Sequence[Any]" = (),
        concepts: "Sequence[Any]" = (),
        eligible: "Sequence[Concept] | None" = None,
        scope: str = "",
    ) -> list[ExistingConcept]:
        """Bounded claim comparisons, with archive access and rotating fallback."""
        query_vecs = self._focus_vectors(focus, memories)
        for base in concepts:
            concept = self._concept_store.get(int(base.id))
            if concept is not None and concept.embedding.size:
                query_vecs.append(concept.embedding)
        rows = list(eligible) if eligible is not None else self._concept_store.list_by(
            subject=spec.subject, kind=spec.kind
        )
        return [self._existing_row(concept) for concept in self._select_existing(
            rows, query_vecs, scope=spec.subject + ":" + spec.kind + scope, limit=_MAX_EXISTING
        )]

    def _existing_row(self, concept: Concept) -> ExistingConcept:
        ceiling = self._max_sources()
        sources = int(concept.distinct_source_count)
        capacity = "unlimited" if ceiling <= 0 else str(max(0, ceiling - sources))
        scope = (
            self._concept_store.applicability.get(concept.concept_id)
            if concept.kind == "communication_style" else None
        )
        scope_note = ""
        if scope:
            validity_window = {key: scope.get("validity", {}).get(key) for key in ("from", "until")}
            scope_note = (
                f"; applicability={[item['name'] for item in scope['contexts']]}; "
                f"exceptions={[item['name'] for item in scope['exceptions']]}; "
                f"validity={validity_window}; "
                f"superseded_by={scope.get('superseded_by')}"
            )
        return ExistingConcept(
            id=concept.concept_id,
            label=concept.label,
              note=f"status={concept.status}; {sources} sources; evidence room={capacity}; "
                 "capacity is not a reason to invent another claim" + scope_note,
            reinforce=not bool(scope and scope.get("superseded_by")),
            applicability=scope,
        )

    def _mark_affect_succession(
        self,
        existing: list[ExistingConcept],
        *,
        focus_reps: set[int],
        annotated: dict[int, tuple[str, int, str, str, int, float]],
    ) -> list[ExistingConcept]:
        """Flag existing affective rows whose polarity no longer matches.

        A warm "X energizes him" that cites a focus cluster now sitting in
        the ``neg`` band must not be offered as a reinforce target -- the
        proposer would otherwise keep the stale wording (H14). Listed in
        the prompt as superseded so the model can mint the opposite
        instead of imitating the old label.
        """
        from app.core.concepts.cluster_affect import polarity_conflicts

        if not existing or not focus_reps:
            return existing
        out: list[ExistingConcept] = []
        for row in existing:
            try:
                edges = self._concept_store.evidence_of(int(row.id))
            except Exception:
                log.debug("affect succession: evidence_of failed", exc_info=True)
                out.append(row)
                continue
            cited = {
                int(e.src_id)
                for e in edges
                if str(getattr(e, "src_type", "")) == "cluster"
                and str(getattr(e, "relation", "evidence")) == "evidence"
            } & focus_reps
            flipped: list[int] = []
            for rep in cited:
                ann = annotated.get(rep)
                if ann is None:
                    continue
                if polarity_conflicts(row.label, ann[3]):
                    flipped.append(rep)
            if not flipped:
                out.append(row)
                continue
            out.append(
                ExistingConcept(
                    id=row.id,
                    label=row.label,
                    note="superseded by a polarity flip -- do not reinforce",
                    reinforce=False,
                )
            )
        return out

    def _focus_vectors(
        self,
        focus: "Sequence[Any]",
        memories: "Sequence[Any]",
    ) -> list["np.ndarray"]:
        """Embedding vectors describing what this pass is looking at.

        Reuses the embeddings already stored on the memory rows (cluster
        representatives and the offered specifics), so relevance selection
        costs no embedder call.
        """
        vecs: list[np.ndarray] = []
        seen: set[int] = set()

        def _take(mem: Any) -> None:
            embedding = getattr(mem, "embedding", None)
            if embedding is None:
                return
            arr = np.asarray(embedding, dtype=np.float32).ravel()
            if arr.size:
                vecs.append(arr)

        for item in focus:
            try:
                rep = int(getattr(item, "rep", 0))
            except (TypeError, ValueError):
                continue
            if not rep or rep in seen:
                continue
            seen.add(rep)
            try:
                _take(self._memory_store.get(rep))
            except Exception:
                log.debug("focus vector lookup failed", exc_info=True)

        for mem in memories:
            try:
                mid = int(getattr(mem, "id", 0))
            except (TypeError, ValueError):
                continue
            if mid in seen:
                continue
            seen.add(mid)
            _take(mem)

        return vecs

    # ── persistence (shared) ───────────────────────────────────────────

    def _persist(
        self, proposal: CandidateProposal, stats: dict[str, Any]
    ) -> None:
        if not hasattr(self, "_routing_stats"):
            self._routing_begin(stats)
        if not proposal.evidence:
            return
        source_refusal = self._claim_source_refusal(proposal)
        if source_refusal:
            reasons = stats.setdefault("source_policy_refusals", {})
            reasons[source_refusal] = reasons.get(source_refusal, 0) + 1
            return
        if any(
            node in proposal.evidence
            and self._concept_store.dependencies.fingerprint(node) != revision
            for node, revision in (proposal.dependency_revisions or {}).items()
        ):
            stats["dependency_source_changed"] = stats.get("dependency_source_changed", 0) + 1
            return
        if proposal.clarified_wording:
            from app.core.concepts.dialogue_evidence import boundary_clarifications

            pairs = boundary_clarifications(
                self._memory_store, [self._memory_store.get(int(i)) for _, i in proposal.evidence],
                self._resolve_name(self._user_name_provider, "The speaker"))
            if proposal.clarified_wording not in pairs.values():
                stats["dependency_source_changed"] = stats.get("dependency_source_changed", 0) + 1
                return
            proposal.label, proposal.rationale = proposal.clarified_wording
        if proposal.kind == "communication_style" and proposal.supersedes_id is not None:
            from app.core.concepts.concept_applicability import context_names, scope_key

            old = self._concept_store.get(proposal.supersedes_id)
            old_scope = self._concept_store.applicability.get(proposal.supersedes_id)
            if (
                old is None or old.kind != proposal.kind or old.subject != proposal.subject
                or not scope_key(proposal.applicability) or not scope_key(old_scope)
                or scope_key(proposal.applicability)[:2] != scope_key(old_scope)[:2]
                or old_scope.get("superseded_by")
                or not proposal.applicability.get("correction")
                or context_names(proposal.applicability["correction"].get("quote", ""),
                                 names=scope_key(proposal.applicability)[0])
                != set(scope_key(proposal.applicability)[0])
            ):
                return

        # A generalization needs its whole premise bundle at one level.
        # Other meta kinds retain the original non-meta evidence filter.
        generalization_depth = None
        if proposal.kind == "generalization":
            generalization_depth = self._generalization_proposal_depth(proposal)
            if generalization_depth is None:
                refusal = (
                    "generalization_reinforcement_refused" if proposal.reinforces_id is not None
                    else "generalization_premise_refused"
                )
                stats[refusal] = stats.get(refusal, 0) + 1
                return
        elif proposal.evidence_model == "meta":
            proposal.evidence = self._filter_meta_evidence(proposal.evidence)
            if len({(t, i) for t, i in proposal.evidence}) < 2:
                return

        # LLM-directed reinforcement: attach the new evidence to the named
        # existing concept (the proposer already validated the id against
        # the list it was given; get() guards the store-race).
        if proposal.reinforces_id is not None:
            self._routing_stats["explicit_id"] += 1
            if proposal.evidence_relation in {"related", "uncertain"}:
                self._concept_store.support.set_state(
                    proposal.reinforces_id,
                    "assessed_no_support" if proposal.evidence_relation == "related"
                    else "not_assessed",
                    "related_claim" if proposal.evidence_relation == "related"
                    else "uncertain_match",
                )
                self._defer_proposal(proposal, "uncertain_match")
                return
            concept = self._concept_store.get(proposal.reinforces_id)
            if concept is not None:
                self._reinforce(concept, proposal, stats)
            return

        try:
            vec = self._embedder.embed(proposal.label)
        except Exception as exc:
            log.warning(
                "concept label embed failed: %s", proposal.label,
                exc_info=True,
            )
            if proposal.kind == "generalization":
                raise SynthesisCallFailed("generalization embedding unavailable") from exc
            return

        # L46: a stacked label that restates a cited child is a rename,
        # not a parent. Drop rather than reinforcing the child.
        if (
            proposal.kind == "generalization"
            and self._is_child_rename(vec, proposal.evidence)
        ):
            return

        # Embedding safety net: catches paraphrase dupes the LLM missed
        # despite seeing the existing list. ``top_sim`` is the cosine to
        # the nearest existing concept of this (subject, kind) -- reused
        # below as ``novelty = 1 - top_sim`` for the discovery event.
        match, top_sim = self._find_duplicate(proposal, vec)
        if match is not None:
            self._routing_stats["cosine_dedupe"] += 1
            self._reinforce(match, proposal, stats, cosine=top_sim)
            return

        comparison = (
            self._concept_store.get(proposal.compared_to)
            if proposal.compared_to is not None else None
        )
        comparison_cosine = vector_cosine(vec, comparison.embedding) if comparison else None
        # The executed activity already distinguishes these canonical claims.
        recorded_pursuit = proposal.kind == "pursuit" and proposal.label in LABEL_ACTIVITIES
        if not recorded_pursuit and top_sim >= DISTINCTION_COS and (
            len(proposal.distinction) < 12
            or comparison is None
            or comparison.subject != proposal.subject
            or comparison.kind != proposal.kind
            or comparison_cosine is None
            or comparison_cosine < top_sim - 0.01
        ):
            self._defer_proposal(proposal, "missing_distinction")
            return

        if generalization_depth is not None and (
            self._generalization_proposal_depth(proposal) != generalization_depth
        ):
            return

        now = _now_iso()
        distinct = len({(t, i) for t, i in proposal.evidence})
        concept = Concept(
            label=proposal.label,
            kind=proposal.kind,
            subject=proposal.subject,
            evidence_model=proposal.evidence_model,
            status="candidate",
            confidence=proposal.confidence,
            evidence_count=distinct,
            distinct_source_count=distinct,
            rationale=proposal.rationale,
            embedding=vec,
            first_evidence_at=now,
            last_reinforced_at=now,
        )
        cid = self._concept_store.add(concept)
        self._add_evidence_edges(
            cid, proposal.evidence, evidence_model=proposal.evidence_model
        )
        self._observe_support(concept, proposal.evidence, set())
        self._record_dependencies(concept, proposal.evidence, proposal.dependency_revisions)
        if proposal.applicability:
            self._concept_store.applicability.record(cid, proposal.applicability)
            if proposal.supersedes_id is not None:
                self._concept_store.applicability.supersede(
                    proposal.supersedes_id, cid, proposal.applicability["correction"],
                )
        stats["added"] += 1
        if generalization_depth and generalization_depth > 1:
            key = f"generalization_l{generalization_depth}_added"
            stats[key] = stats.get(key, 0) + 1
        self._bump_subject(stats, proposal.subject, "added")
        self._record_discovery(concept, proposal, top_sim, now)
        if self._notify_concept_added is not None:
            try:
                self._notify_concept_added(
                    {
                        "id": cid,
                        "label": proposal.label,
                        "subject": proposal.subject,
                        "kind": proposal.kind,
                    }
                )
            except Exception:
                log.debug("notify_concept_added failed", exc_info=True)

    def _generalization_proposal_depth(self, proposal: CandidateProposal) -> int | None:
        if proposal.evidence_model != "meta":
            return None
        depth = generalization_support_depth(
            self._concept_store, proposal.subject, proposal.evidence,
        )
        if depth is None or depth > self._generalization_max_depth() or not all(
            self._concept_store.is_assertable(int(ident)) for _, ident in proposal.evidence
        ):
            return None
        if proposal.reinforces_id is not None:
            target = self._concept_store.get(proposal.reinforces_id)
            if (target is None or target.kind != "generalization"
                    or target.subject != proposal.subject
                    or meta_depth(self._concept_store, target.concept_id) != depth):
                return None
            if any(would_cycle(self._concept_store, target.concept_id, int(ident))
                   for _, ident in proposal.evidence):
                return None
        return depth

    def _find_duplicate(
        self, proposal: CandidateProposal, vec: Any
    ) -> tuple[Concept | None, float]:
        """Return ``(duplicate_or_none, top_cosine)``.

        Thin wrapper over the shared
        :func:`~app.core.concepts.concept_dedupe.find_duplicate`. This
        path passes the proposal's ``kind`` because it was chosen from
        the evidence itself; the L30 graduation path deliberately does
        not (see that module).
        """
        exclude: set[int] = set()
        if proposal.kind == "taste":
            from app.core.concepts.declared_tastes import exclude_tastes

            exclude.update(exclude_tastes(self._concept_store, proposal, vec))
        if proposal.kind == "pursuit":
            # Exact choice evidence establishes recurrence. Cosine similarity
            # cannot establish the motive in a more specific, older belief.
            activity = LABEL_ACTIVITIES.get(proposal.label)
            exclude.update(c.concept_id for c in self._concept_store.list_by(
                subject=proposal.subject, kind=proposal.kind,
            ) if LABEL_ACTIVITIES.get(c.label) != activity)
        if proposal.kind == "communication_style" or proposal.applicability:
            from app.core.concepts.concept_applicability import scope_key

            wanted = scope_key(proposal.applicability)
            for concept in self._concept_store.list_by(
                subject=proposal.subject, kind=proposal.kind,
            ):
                scope = self._concept_store.applicability.get(concept.concept_id)
                if (
                    scope_key(scope) != wanted or scope and scope.get("superseded_by")
                    or concept.concept_id == proposal.supersedes_id
                ):
                    exclude.add(concept.concept_id)
        if proposal.kind == "generalization":
            for node_type, node_id in proposal.evidence:
                if node_type != "concept":
                    continue
                try:
                    cid = int(node_id)
                except (TypeError, ValueError):
                    continue
                exclude.add(cid)
                exclude |= descendant_ids(self._concept_store, cid)
        match, top_sim = find_duplicate(
            self._concept_store,
            vec,
            subject=proposal.subject,
            kind=proposal.kind,
            exclude_ids=exclude,
        )
        if match is None and proposal.applicability:
            from app.core.concepts.concept_applicability import scope_hint, scope_key

            nearest = self._concept_store.nearest(
                vec, subject=proposal.subject, kind=proposal.kind, status=None, k=1,
            )
            if nearest:
                target = nearest[0][0]
                previous = self._concept_store.applicability.get(target.concept_id)
                if (
                    scope_key(previous) != scope_key(proposal.applicability)
                    or proposal.supersedes_id is not None
                ):
                    proposal.compared_to = target.concept_id
                    proposal.distinction = (
                        "Source-cited applicability: " + scope_hint(proposal.applicability)
                        + "; compared claim: " + scope_hint(previous)
                                + (f"; explicit change supersedes #{proposal.supersedes_id}"
                                    if proposal.supersedes_id else "")
                    )
        return match, top_sim

    def _is_child_rename(
        self, vec: Any, evidence: list[tuple[str, str]]
    ) -> bool:
        """True when ``vec`` is at or above the dedupe bar against a cited
        concept child -- the proposed parent is a restatement of a child."""
        for node_type, node_id in evidence:
            if node_type != "concept":
                continue
            try:
                target = self._concept_store.get(int(node_id))
            except (TypeError, ValueError):
                continue
            if target is None:
                continue
            score = vector_cosine(vec, target.embedding)
            if score is not None and score >= DEDUPE_COS:
                return True
        return False

    def _record_discovery(
        self,
        concept: Concept,
        proposal: CandidateProposal,
        top_sim: float,
        created_at: str,
    ) -> None:
        """Append a ``discovered`` event to the timeline (best-effort).

        Never fatal: a logging failure must not lose the concept that was
        just persisted. ``novelty`` is ``1 - top_sim`` (1.0 for the first
        concept of its subject/kind, where the nearest lookup was empty).
        """
        store = self._concept_event_store
        if store is None:
            return
        source_kinds = sorted({t for t, _ in proposal.evidence})
        distinct = int(concept.distinct_source_count)
        novelty = round(max(0.0, min(1.0, 1.0 - top_sim)), 4)
        try:
            store.add(
                ConceptEvent(
                    concept_id=concept.concept_id or None,
                    event_type="discovered",
                    kind=concept.kind,
                    subject=concept.subject,
                    label=concept.label,
                    confidence=float(concept.confidence),
                    novelty=novelty,
                    evidence_count=int(concept.evidence_count),
                    distinct_source_count=distinct,
                    source_kinds=",".join(source_kinds),
                    reason=self._discovery_reason(
                        concept.subject, source_kinds, distinct, novelty
                    ),
                    created_at=created_at,
                )
            )
        except Exception:
            log.debug("record discovery event failed", exc_info=True)

    @staticmethod
    def _discovery_reason(
        subject: str,
        source_kinds: list[str],
        distinct: int,
        novelty: float,
    ) -> str:
        """Generated, factual one-liner describing the discovery."""
        first = "First " if novelty >= 0.6 else ""
        if source_kinds == ["cluster"]:
            noun = "topic cluster" if distinct == 1 else "topic clusters"
            verb = "abstraction connecting" if first else "connects"
            lead = f"{first}{verb}" if first else "Connects"
            return f"{lead} {distinct} {noun}."
        if source_kinds == ["memory"]:
            noun = "memory" if distinct == 1 else "memories"
            src = (
                "reflection/diary memories"
                if subject == "aiko" and distinct != 1
                else noun
            )
            if first:
                kind_word = (
                    "self-concept" if subject == "aiko" else "concept"
                )
                return f"First {kind_word} linking {distinct} {src}."
            return f"Links {distinct} {src}."
        # Mixed / other source kinds: stay generic but still factual.
        joined = " + ".join(source_kinds) if source_kinds else "sources"
        lead = "First abstraction over" if first else "Draws on"
        return f"{lead} {distinct} sources ({joined})."

    def _reinforce(
        self,
        concept: Concept,
        proposal: CandidateProposal,
        stats: dict[str, Any],
        *,
        cosine: float | None = None,
    ) -> None:
        """Attach a proposal's evidence to an existing concept (L31 gated).

        The single choke point for both reinforcement paths -- the LLM
        naming an id it was shown, and a fresh proposal landing at or above
        the dedupe cosine -- so the admission gate only has to live here.
        Counts its own ``stats``, because whether this was *a
        reinforcement* is now the gate's verdict rather than a foregone
        conclusion.
        """
        if not hasattr(self, "_routing_stats"):
            self._routing_begin(stats)
        if proposal.kind == "taste":
            from app.core.concepts.declared_tastes import comparable

            if not comparable(self._concept_store, concept, proposal):
                return
        # An explicit target or a cosine match can carry a stronger sequence
        # than the fresh label. Recheck that claim before admitting any support.
        refusal = self._identity_order_refusal(proposal, concept)
        if refusal:
            reasons = stats.setdefault("source_policy_refusals", {})
            reasons[refusal] = reasons.get(refusal, 0) + 1
            return
        if self._concept_store.dependencies.withdrawn_premises(concept.concept_id).intersection(
            proposal.evidence
        ):
            # A reviewed premise can still exist in history. Repeating it must
            # neither update the belief nor supply wording for a relabel.
            return
        if (proposal.kind == "boundary" and proposal.draft_wording
                and concept.label != proposal.label):
            self._defer_proposal(proposal, "uncertain_match")
            return
        if proposal.clarified_wording and concept.label != proposal.label:
            self._defer_proposal(proposal, "uncertain_match")
            return
        if proposal.kind == "generalization":
            if proposal.draft_wording:
                from app.core.concepts.proposers.self_patterns import same_method

                if not same_method(concept.label, proposal.label):
                    self._defer_proposal(proposal, "uncertain_match")
                    return
            depth = self._generalization_proposal_depth(proposal)
            if (depth is None or concept.subject != proposal.subject
                    or concept.kind != "generalization"
                    or meta_depth(self._concept_store, concept.concept_id) != depth
                    or any(would_cycle(self._concept_store, concept.concept_id, int(ident))
                           for _, ident in proposal.evidence)):
                stats["generalization_reinforcement_refused"] = (
                    stats.get("generalization_reinforcement_refused", 0) + 1
                )
                return
        if (concept.kind == "communication_style" or proposal.applicability
                or self._concept_store.applicability.get(concept.concept_id)):
            from app.core.concepts.concept_applicability import scope_key

            scope = self._concept_store.applicability.get(concept.concept_id)
            if (
                scope and scope.get("superseded_by")
                or scope_key(scope) != scope_key(proposal.applicability)
            ):
                return
        existing = self._concept_store.evidence_of(concept.concept_id)
        try:
            self._concept_store.dependencies.capture_legacy(concept)
        except ValueError:
            log.debug("legacy dependency capture unavailable (id=%s)", concept.concept_id)
        vectors = self._evidence_vectors(proposal.evidence)
        verdict = admit(
            proposal.evidence,
            label_vector=concept.embedding,
            vectors=vectors,
            existing_sources={
                (e.src_type, str(e.src_id)) for e in existing
            },
            floor=self._admission_cosine(),
            ceiling=self._max_sources(),
        )
        self._record_admission(stats, concept, verdict)
        self._track_sources("offtopic", (item.node for item in verdict.offtopic))
        self._track_sources("ceiling", (item.node for item in verdict.full))
        held = {(edge.src_type, str(edge.src_id)) for edge in existing}
        self._track_sources("admitted", (node for node in verdict.kept if node not in held))
        self._track_sources("attempted", proposal.evidence)
        self._routing_stats["evidence_attempts"] += len(set(proposal.evidence))
        self._routing_stats["uncertain_fit"] += sum(fit is None for fit in verdict.fits.values())
        residual = [item.node for item in verdict.offtopic]
        if proposal.evidence_relation != "same":
            residual.extend(item.node for item in verdict.full)
        self._queue_reconsideration(
            proposal.subject, proposal.kind, proposal.input_manifest, residual,
            reason="offtopic" if verdict.offtopic else "ceiling_uncertain",
            targets=[concept.concept_id],
        )

        if verdict.kept:
            self._add_evidence_edges(
                concept.concept_id,
                verdict.kept,
                evidence_model=concept.evidence_model,
            )
            ev = self._concept_store.evidence_of(concept.concept_id)
            concept.evidence_count = len(ev)
            concept.distinct_source_count = len(
                {(e.src_type, e.src_id) for e in ev}
            )
        observed = [*verdict.kept, *(item.node for item in verdict.full)]
        # A partially admitted conjunction must never become a sufficient set.
        from app.core.concepts.concept_dependencies import independent_sources

        if independent_sources(concept) or not verdict.offtopic and not verdict.full:
            self._record_dependencies(concept, verdict.kept, proposal.dependency_revisions)
        fresh_support = self._observe_support(concept, observed, held) if observed else False
        if fresh_support:
            concept.last_reinforced_at = _now_iso()
        elif not verdict.reinforced:
            self._concept_store.support.set_state(
                concept.concept_id, "assessed_no_support", "evidence_fit_below_floor",
            )
        # confidence / plasticity / status intentionally left to L3;
        # label / rationale intentionally left to the L17 drift worker.
        self._concept_store.update(concept)

        if not verdict.reinforced:
            # Nothing here was about this belief, so this proposal gets no
            # say in how it is worded either.
            return
        stats["reinforced"] += 1
        if proposal.kind == "generalization" and depth > 1:
            key = f"generalization_l{depth}_reinforced"
            stats[key] = stats.get(key, 0) + 1
        self._bump_subject(stats, proposal.subject, "reinforced")
        if proposal.kind == "communication_style" and proposal.supersedes_id is not None:
            self._concept_store.applicability.supersede(
                proposal.supersedes_id, concept.concept_id, proposal.applicability["correction"],
            )
        self._stage_relabel(concept, proposal, cosine)

    # ── L31 evidence admission ─────────────────────────────────────────

    def _record_dependencies(self, concept, nodes, revisions=None) -> None:
        try:
            self._concept_store.dependencies.admit(concept, nodes, revisions=revisions)
        except ValueError:
            self._concept_store.dependencies.defer_untracked(concept.concept_id)
            log.debug("dependency admission refused (id=%s)", concept.concept_id)

    def _admission_cosine(self) -> float:
        """The bar a cited source must clear to be about the concept.

        ``0.0`` disables the check. See
        :mod:`~app.core.concepts.concept_evidence_admission` for where the
        default came from.
        """
        return float(
            getattr(
                self._memory_settings,
                "concept_evidence_admission_cosine",
                ADMISSION_COS,
            )
        )

    def _max_sources(self) -> int:
        """The most distinct sources one concept may hold. ``0`` disables."""
        return int(
            getattr(
                self._memory_settings,
                "concept_evidence_max_sources",
                MAX_SOURCES,
            )
        )

    def _evidence_vectors(
        self, evidence: list[tuple[str, str]]
    ) -> dict[tuple[str, str], Any]:
        """An embedding per cited source, for the admission cosine.

        Costs no embedder call: memory rows already carry their vector, and
        a ``("cluster", rep)`` node is keyed by the cluster's representative
        *memory* id, so it resolves through the same lookup. A
        ``("concept", id)`` node -- L12 tension and L20 generalization bases
        -- compares label to label.

        Missing rows are simply absent from the map; ``admit`` reads that as
        "cannot judge" and lets the source through.
        """
        out: dict[tuple[str, str], Any] = {}
        memory_nodes: dict[int, list[tuple[str, str]]] = {}
        for node in evidence:
            node_type, node_id = node
            if node in out:
                continue
            try:
                ident = int(node_id)
            except (TypeError, ValueError):
                continue
            if node_type in ("memory", "cluster"):
                memory_nodes.setdefault(ident, []).append(node)
            elif node_type == "concept":
                try:
                    target = self._concept_store.get(ident)
                except Exception:
                    log.debug("evidence concept lookup failed", exc_info=True)
                    continue
                if target is not None:
                    out[node] = target.embedding

        if memory_nodes:
            try:
                rows = self._memory_store.get_many(memory_nodes.keys())
            except Exception:
                log.debug("evidence memory lookup failed", exc_info=True)
                rows = {}
            for ident, nodes in memory_nodes.items():
                mem = rows.get(ident)
                embedding = getattr(mem, "embedding", None) if mem else None
                if embedding is None:
                    continue
                for node in nodes:
                    out[node] = embedding
        return out

    def _record_admission(
        self,
        stats: dict[str, Any],
        concept: Concept,
        verdict: Admission,
    ) -> None:
        """Count and log what the gate did, and sample the cosines it saw."""
        offtopic = verdict.offtopic
        full = verdict.full
        if verdict.admitted:
            stats["evidence_admitted"] = (
                int(stats.get("evidence_admitted", 0)) + verdict.admitted
            )
        if offtopic:
            stats["evidence_refused_offtopic"] = (
                int(stats.get("evidence_refused_offtopic", 0)) + len(offtopic)
            )
        if full:
            stats["evidence_refused_full"] = (
                int(stats.get("evidence_refused_full", 0)) + len(full)
            )
        if verdict.cosines:
            stats.setdefault("evidence_fit", []).extend(verdict.cosines)

        for refusal in offtopic:
            log.debug(
                "evidence refused as off-topic: cos=%.3f source=%s:%s "
                "concept=#%s %r",
                refusal.cosine if refusal.cosine is not None else -1.0,
                refusal.node[0], refusal.node[1],
                concept.concept_id, concept.label[:60],
            )
        if full:
            log.debug(
                "concept at its evidence ceiling (%d sources): refused %d "
                "new source(s) for #%s %r",
                concept.distinct_source_count, len(full),
                concept.concept_id, concept.label[:60],
            )

    def _flush_admission(self, stats: dict[str, Any]) -> None:
        """Summarise the pass's admissions and roll the observed sample.

        The raw cosines leave ``stats`` -- it is returned to the debug UI and
        the MCP tools, where a few hundred floats would be noise -- and go
        into the bounded ``kv_meta`` sample the L45 tuner reads instead.
        Sampling the *inflow* rather than the stored stock is deliberate:
        the bar acts on arriving evidence, so that is the distribution it
        should be calibrated against.
        """
        measured = [float(c) for c in stats.pop("evidence_fit", [])]
        offtopic = int(stats.get("evidence_refused_offtopic", 0))
        full = int(stats.get("evidence_refused_full", 0))
        admitted = int(stats.get("evidence_admitted", 0))
        if measured:
            stats["evidence_fit_measured"] = len(measured)
            save_fit_sample(
                self._kv_set, load_fit_sample(self._kv_get) + measured,
            )
        if offtopic or full:
            log.info(
                "evidence admission: admitted=%d refused_offtopic=%d "
                "refused_ceiling=%d floor=%.2f ceiling=%d",
                admitted, offtopic, full,
                self._admission_cosine(), self._max_sources(),
            )

    def _stage_relabel(
        self,
        concept: Concept,
        proposal: CandidateProposal,
        cosine: float | None,
    ) -> None:
        """Record that a better wording for this belief was proposed (L17).

        Deliberately *stages* rather than mutates. A proposal only reaches
        here because it landed at or above the dedupe cosine, so it is the
        same belief said differently -- worth capturing, but the rewrite
        itself belongs to the drift worker, which is the single writer of
        ``label`` / ``rationale`` and the only place the anti-churn gates
        and the adjudication budget live.

        The timeline's ``event_type`` is an open enum by design, so this
        needs no schema change: the proposed wording rides in ``label``,
        the dedupe cosine in ``novelty``, and the proposal's own reasoning
        in ``reason``.
        """
        store = self._concept_event_store
        if store is None or not self._relabel_enabled():
            return
        if not is_material_relabel(
            concept.label,
            proposal.label,
            min_token_delta=int(
                getattr(
                    self._memory_settings,
                    "concept_drift_relabel_min_tokens",
                    1,
                )
            ),
        ):
            return
        try:
            store.add(
                ConceptEvent(
                    event_type="relabel_proposed",
                    kind=concept.kind,
                    subject=concept.subject,
                    label=str(proposal.label),
                    confidence=float(concept.confidence),
                    novelty=float(cosine or 0.0),
                    evidence_count=int(concept.evidence_count),
                    distinct_source_count=int(concept.distinct_source_count),
                    reason=str(proposal.rationale or ""),
                    concept_id=int(concept.concept_id),
                )
            )
        except Exception:
            log.debug("relabel proposal record failed", exc_info=True)

    def _relabel_enabled(self) -> bool:
        return bool(
            getattr(self._memory_settings, "concept_relabel_enabled", True)
        )

    def _filter_meta_evidence(
        self,
        evidence: list[tuple[str, str]],
    ) -> list[tuple[str, str]]:
        """Apply the original L12 premise filter for non-generalization meta kinds."""
        kept: list[tuple[str, str]] = []
        for node_type, node_id in evidence:
            if node_type != "concept":
                kept.append((node_type, node_id))
                continue
            try:
                cid = int(node_id)
            except (TypeError, ValueError):
                continue
            try:
                target = self._concept_store.get(cid)
            except Exception:
                target = None
            if target is not None and target.evidence_model != "meta":
                kept.append((node_type, node_id))
        return kept

    def _add_evidence_edges(
        self,
        concept_id: int,
        evidence: list[tuple[str, str]],
        *,
        evidence_model: str = "set",
    ) -> None:
        # For a ``sequence`` concept (L8 narrative) the ``evidence`` list is the
        # arc in chain order, so we stamp each edge's ``ordinal`` by position
        # (``evidence_of`` returns edges ordered by ordinal). ``set`` kinds are
        # unordered, so ordinal stays ``None``.
        ordered = evidence_model == "sequence"
        for i, (node_type, node_id) in enumerate(evidence):
            self._concept_store.add_edge(
                ConceptEdge(
                    src_type=node_type,
                    src_id=str(node_id),
                    dst_type="concept",
                    dst_id=str(concept_id),
                    relation="evidence",
                    polarity=1,
                    strength=1.0,
                    ordinal=(i if ordered else None),
                )
            )

    @staticmethod
    def _bump_subject(
        stats: dict[str, Any], subject: str, action: str
    ) -> None:
        by = stats["by_subject"].setdefault(
            subject, {"added": 0, "reinforced": 0}
        )
        by[action] += 1

    # ── topic-graph helpers ────────────────────────────────────────────

    def _dominant_clusters(
        self, subject: str
    ) -> list[tuple[int, str, int, tuple[str, ...]]]:
        """Return ``(rep, label, size, member_kinds)`` for the clusters that
        belong to ``subject``.

        Subject follows the resolved personal source roles, not a short list
        of self-memory kind names. World-only and unresolved clusters have no
        personal subject. Evidence admission separately checks every cited row;
        majority membership cannot authorize an incompatible source."""
        try:
            clusters = self._topic_graph.topic_clusters()
        except Exception:
            log.warning("topic_clusters failed", exc_info=True)
            return []
        from app.core.memory.memory_origin import memory_origin

        want_aiko = subject == "aiko"
        out: list[tuple[int, str, int, tuple[str, ...]]] = []
        for c in clusters:
            kinds = tuple(c.member_kinds or ())
            rows = self._memory_store.get_many(c.member_ids)
            actors = [memory_origin(m).subject for m in rows.values()]
            aiko_count = actors.count("aiko")
            user_count = actors.count("user") + actors.count("relationship")
            if not aiko_count and not user_count:
                continue
            is_aiko = aiko_count > user_count
            if is_aiko != want_aiko:
                continue
            label = (c.summary or "").strip()
            if not label:
                continue
            out.append((int(c.representative_id), label, int(c.size), kinds))
        return out

    def _memory_content(self, memory_id: int) -> str:
        try:
            mem = self._memory_store.get(int(memory_id))
        except Exception:
            return ""
        return (getattr(mem, "content", "") or "") if mem else ""

    def _digest_for_rep(self, rep: int) -> str:
        raw = self._kv_get(_TOPIC_DIGEST_PREFIX + str(rep))
        if not raw:
            return ""
        try:
            parsed = json.loads(raw)
            mem_id = int(parsed.get("memory_id"))
        except (json.JSONDecodeError, TypeError, ValueError):
            return ""
        return self._memory_content(mem_id)

    # ── kv signature helpers ───────────────────────────────────────────

    def _load_sigs(self, key: str) -> dict[str, Any]:
        raw = self._kv_get(key)
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _save_sigs(self, key: str, value: dict[str, Any]) -> None:
        try:
            self._kv_set(key, json.dumps(value))
        except Exception:
            log.debug("save sigs failed (%s)", key, exc_info=True)

    # ── llm ─────────────────────────────────────────────────────────────

    def _call_llm(self, system: str, user: str) -> list[dict[str, Any]]:
        # K-time10: every proposer funnels through here, so the anchor is
        # added once rather than in each of the dozen prompt builders.
        # A concept label is quoted verbatim into cues and the self-model
        # for months, so it must not carry a "currently" from the note
        # that suggested it.
        messages = [
            {
                "role": "system",
                "content": (
                    f"{timephrase.today_anchor()}\n\n{system}\n\n"
                    f"{timephrase.STORED_TEXT_TIME_RULE}\n\n{ROUTING_RULE}"
                ),
            },
            {"role": "user", "content": user},
        ]
        chunks: list[str] = []
        self._llm_calls += 1
        try:
            stream = self._ollama.chat_stream(
                messages,
                options={
                    "num_predict": self._max_tokens,
                    "temperature": _TEMPERATURE,
                },
                model=self._chat_model,
                stop_event=self._cancel_event,
                format_json=True,
                surface="concept_synthesis_worker",
            )
            for chunk in stream:
                chunks.append(chunk)
        except Exception:
            self._synthesis_call_failed = True
            log.warning("concept synthesis LLM call failed", exc_info=True)
            return []
        text = "".join(chunks)
        parsed = self._parse(text)
        if not parsed:
            try:
                answer = json.loads(text)
                usable = isinstance(answer, dict) and (
                    answer == {} or answer.get("concepts") == [] or source_check_declined(answer)
                )
            except (TypeError, ValueError):
                usable = False
            if not usable:
                self._synthesis_call_failed = True
                self._routing_stats["llm_unusable"] += 1
        return parsed

    @staticmethod
    def _parse(raw: str) -> list[dict[str, Any]]:
        match = _JSON_OBJECT_RE.search(raw or "")
        if match is not None:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict):
                    if source_check_declined(parsed):
                        return []
                    concepts = parsed.get("concepts")
                    if isinstance(concepts, list):
                        return concepts
            except json.JSONDecodeError:
                pass
        # Truncated response: the aiko-identity pass emits several
        # concepts with full rationales in one object, so hitting the
        # token cap cuts the "concepts": [...] array mid-object and the
        # whole blob fails to parse. Recover the complete leading objects
        # instead of dropping the entire batch.
        salvaged = _salvage_concepts(raw or "")
        if salvaged:
            log.info(
                "concept synthesis: salvaged %d complete concept(s) from a "
                "truncated/invalid response",
                len(salvaged),
            )
        return salvaged


__all__ = ["ConceptSynthesisWorker"]
