"""First-party SQLite chat database for messages, summaries, and memories."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from app.core.infra import timephrase
from app.core.infra.archive_schema import ARCHIVE_SCHEMA, OWNER_SQL
from app.core.touch.gesture_preferences import INDEX_SQL as GESTURE_PREFERENCE_INDEX
from app.core.world.idle_life_schema import IDLE_LIFE_SCHEMA
from app.core.world.apartment_schema import install_apartment_schema
from app.core.infra.message_outcomes import MessageOutcomesMixin, OUTCOME_SCHEMA
from app.core.tasks.result_artifacts import RESULT_SCHEMA
from app.core.persona.speech_guide import SPEECH_GUIDE_SCHEMA
from app.core.tasks.work_reports import WORK_REPORT_SCHEMA
from app.core.tasks.workflow.procedural_learning import METHOD_SCHEMA

log = logging.getLogger("app.chat_database")

_SCHEMA_VERSION = 55

# The single-user id every store defaults to. Only the v29 seed migration
# needs it at this level: it writes ``cue_pool`` rows directly, before any
# CueStore exists to supply its own.
_DEFAULT_USER_ID = "default"

_CREATE_TABLES = """\
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'scheduled',
    revision INTEGER NOT NULL DEFAULT 1,
    source_session TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_calendar_user_start ON calendar_events(user_id, status, starts_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_calendar_active_identity
    ON calendar_events(user_id, lower(title), starts_at) WHERE status='scheduled';

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    text TEXT NOT NULL,
    due_at TEXT NOT NULL,
    fired_at TEXT,
    message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    cancelled_at TEXT,
    source_session TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reminder_waiting (
    reminder_id INTEGER PRIMARY KEY REFERENCES reminders(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_reminders_due
    ON reminders(user_id, due_at) WHERE fired_at IS NULL AND cancelled_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_reminders_pending_identity
    ON reminders(user_id, text, due_at) WHERE fired_at IS NULL AND cancelled_at IS NULL;

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    arc TEXT,
    dialogue_act TEXT,
    -- Schema v15: K31 soft-physicality. JSON array of gesture kinds
    -- Aiko emitted with this message (e.g. ``["hug"]``). NULL on
    -- messages with no gesture. Survives reload so the chat-bubble
    -- footer badge persists across reconnects / new tabs. The
    -- taxonomy lives in ``app/core/touch/touch_gestures.py``.
    gestures TEXT,
    -- Schema v15: K32 user reactions. JSON object mapping reaction
    -- kind -> count (e.g. ``{"heart": 1, "laugh": 1}``). NULL on
    -- messages with no reactions. The taxonomy lives in
    -- ``app/core/relationship/user_reactions.py``.
    reactions TEXT,
    -- Schema v18: D2 Part B in-chat attachments. JSON array of
    -- ``{id, filename, kind, rel_path, bytes}`` for files the user
    -- attached to this message (images / text). NULL on messages with
    -- no attachment. Lets the bubble re-render chips/thumbnails on
    -- reload. The files live under the managed ``data/attachments/``
    -- root (label ``Attachments``).
    attachments TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at);
CREATE TABLE IF NOT EXISTS erased_vectors (
    kind TEXT NOT NULL, session_id TEXT NOT NULL, upper_id INTEGER NOT NULL,
    PRIMARY KEY (kind, session_id, upper_id)
);
CREATE TABLE IF NOT EXISTS chat_send_receipts (
    session_id TEXT NOT NULL,
    send_id TEXT NOT NULL,
    message_id INTEGER NOT NULL UNIQUE REFERENCES messages(id) ON DELETE CASCADE,
    PRIMARY KEY (session_id, send_id)
);
CREATE TABLE IF NOT EXISTS walkthroughs (
    session_id TEXT PRIMARY KEY,
    opening_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    opening_text TEXT NOT NULL,
    steps TEXT NOT NULL,
    position INTEGER NOT NULL,
    version INTEGER NOT NULL,
    active INTEGER NOT NULL,
    last_message INTEGER NOT NULL,
    last_reply TEXT NOT NULL
);
-- The current independent-choice round for this chat. Removing its opening
-- removes its private ballot. Removing the vote makes the same ballot sealed again.
CREATE TABLE IF NOT EXISTS hidden_picks (
    session_id TEXT PRIMARY KEY,
    opening_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    opening_text TEXT NOT NULL,
    options TEXT NOT NULL,
    choice TEXT,
    reason TEXT,
    vote_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    vote_text TEXT,
    user_choice TEXT,
    user_reason TEXT
);
-- P10: the G2/K3 schedule-learner queries ``role='user' AND created_at >= ?``
-- with no session_id, so idx_messages_session (session_id-leading) can't
-- serve it. This covering-ish index turns that recurring full scan into a
-- range scan as multi-year installs accumulate history. Base-column index,
-- so it lives in the schema script (idempotent, picked up on every open).
-- ``role`` / ``created_at`` exist since v1, so this lands on fresh and
-- existing databases alike (executescript re-runs every startup, IF NOT
-- EXISTS makes it idempotent -- no schema-version bump required).
CREATE INDEX IF NOT EXISTS idx_messages_role_created ON messages(role, created_at);
-- P41: ``messages_in_range`` filters on ``created_at`` *alone* (no
-- session_id, no role) for the day/week digest and reflection readers.
-- Neither index above is usable -- both are left-prefixed by another
-- column -- so those queries full-scanned ``messages``, which is the
-- fastest-growing table in the database. ``id`` rides along so the
-- ``ORDER BY created_at, id`` tiebreak is satisfied from the index.
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at, id);
-- P41: ``list_sessions`` runs a correlated subquery per session that
-- picks the first user message by ``id`` order. Under
-- ``(session_id, created_at)`` SQLite had to sort each group; with
-- ``id`` as the trailing column the MIN/LIMIT 1 is an index seek.
CREATE INDEX IF NOT EXISTS idx_messages_session_role_id ON messages(session_id, role, id);

CREATE TABLE IF NOT EXISTS session_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    summary_tokens INTEGER NOT NULL DEFAULT 0,
    messages_summarized INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_summaries_session ON session_summaries(session_id, updated_at);

-- K21 fresh-eyes thread re-summary. One latest row per session (upsert
-- on session_id). ``title`` is a short <=6-word label for the sidebar;
-- ``note`` is a 3-sentence "where this thread is now" read for Aiko's
-- prompt; ``messages_at`` is the message-count watermark when generated.
CREATE TABLE IF NOT EXISTS thread_notes (
    session_id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    messages_at INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,
    kind TEXT NOT NULL,
    salience REAL NOT NULL DEFAULT 0.5,
    embedding BLOB NOT NULL,
    source_session TEXT,
    source_message_id INTEGER,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    use_count INTEGER NOT NULL DEFAULT 0,
    -- Schema v5: pinned rows are never decayed or pruned. User-curated
    -- "always keep this" flag wired through MemoryStore.set_pinned(). Old
    -- databases get this column added via the v4->v5 ALTER in
    -- ``_init_schema`` below; new databases get it from this CREATE.
    pinned INTEGER NOT NULL DEFAULT 0,
    -- Schema v7: optional JSON metadata blob. Used today by the
    -- ``shared_moment`` kind to carry ``{when, what, vibe,
    -- participants, source_message_ids, last_anniversaried_at}``, but
    -- intentionally generic so future structured kinds can ride the
    -- same column. NULL on existing kinds. v6 databases get the column
    -- added via ALTER in ``_init_schema``.
    metadata TEXT,
    -- Schema v8: memory tiers. ``scratchpad`` rows decay fast and get
    -- pruned/promoted by ``MemoryPromotionWorker``; ``long_term`` is the
    -- default home for verified anchors; ``archive`` decays at zero so
    -- cold history sticks around without crowding retrieval. Pinned
    -- rows are always forced to ``long_term``. v7 databases get the
    -- column added via ALTER in ``_init_schema``.
    tier TEXT NOT NULL DEFAULT 'long_term',
    -- Schema v8: revival_score in [0, 1] tracks how often a retrieval
    -- was followed by Aiko actually citing the memory (keyword overlap
    -- >= memory_revival_min_word_overlap). The decay pass applies a
    -- small rebate proportional to revival_score so high-revival rows
    -- drift toward salience=1.0 and act like soft pins.
    revival_score REAL NOT NULL DEFAULT 0.0,
    -- Schema v9: confidence in [0, 1]. Default 0.7 = "MemoryExtractor
    -- wrote this from chat". Self-tags clamp to 0.85, tool-result
    -- writes 0.95, pinned rows clamp to >= 0.9. The F1 background
    -- fact-checker mutates this column up on positive verification and
    -- down on contradiction. RAG demotes low-confidence hits during
    -- retrieval; the prompt assembler tags them "(uncertain)".
    confidence REAL NOT NULL DEFAULT 0.7,
    -- Schema v10: temporal awareness. ``temporal_type`` classifies how
    -- the memory relates to time: ``durable`` (default, timeless fact),
    -- ``preference`` (taste/identity, also timeless), ``ongoing`` (an
    -- active project/state with a soft expiry), ``past_event`` (already
    -- happened — Aiko should ask retrospectively, never as if it's
    -- live), ``future_plan`` (mentioned by the user as upcoming —
    -- ``event_time`` is when it's supposed to happen). ``event_time``
    -- is the ISO-8601 timestamp the *event* refers to (parsed by
    -- MemoryExtractor from the user's words, not the row insert
    -- moment). ``relevance_until`` is when retrieval should stop
    -- surfacing the row in normal RAG (the row stays in DB for archive
    -- / reflection use). All three default to NULL/'durable' so legacy
    -- rows keep their pre-v10 behavior — they render with no time
    -- suffix, exactly like today.
    event_time TEXT,
    temporal_type TEXT NOT NULL DEFAULT 'durable',
    relevance_until TEXT,
    -- Schema v30 (F16): testimony vs. inference. ``stated`` = the user
    -- said it outright (an explicit ``[[remember:]]`` tag, a manual UI
    -- add, or a fact confirmed by an F13 correction); ``inferred`` = Aiko
    -- concluded it (the default — the MemoryExtractor distils it from a
    -- transcript, and over-claiming testimony is the failure being fixed,
    -- so anything unsure defaults here). RAG demotes inferred hits a hair
    -- at equal cosine and the prompt tags them ``(inferred)`` so Aiko
    -- phrases them as an impression rather than asserting he told her. v29
    -- databases get the column added via ALTER in ``_init_schema``.
    provenance TEXT NOT NULL DEFAULT 'inferred'
);
CREATE INDEX IF NOT EXISTS idx_memories_kind ON memories(kind);
CREATE INDEX IF NOT EXISTS idx_memories_salience ON memories(salience);
-- Note: idx_memories_tier is created in ``_init_schema`` after the
-- v7→v8 ALTER guarantees the ``tier`` column exists. Including it
-- here would crash the executescript on legacy v6/v7 databases
-- where ``tier`` hasn't been added yet. The same applies to the v10
-- ``idx_memories_event_time`` and ``idx_memories_temporal_type``
-- indices, which depend on the v9->v10 ALTERs.

-- Phase 2b: persistent emotional state per user.
CREATE TABLE IF NOT EXISTS affect_state (
    user_id TEXT PRIMARY KEY,
    valence REAL NOT NULL DEFAULT 0.0,
    arousal REAL NOT NULL DEFAULT 0.4,
    baseline_valence REAL NOT NULL DEFAULT 0.0,
    baseline_arousal REAL NOT NULL DEFAULT 0.4,
    mood_label TEXT NOT NULL DEFAULT 'content',
    mood_intensity REAL NOT NULL DEFAULT 0.5,
    valence_trend_24h REAL NOT NULL DEFAULT 0.0,
    arousal_trend_24h REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

-- Phase 3a: structured user profile (one row per (user_id, field)).
CREATE TABLE IF NOT EXISTS user_profile (
    user_id TEXT NOT NULL,
    field TEXT NOT NULL,
    value TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.5,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, field)
);

-- Phase 3a: per-turn user state (single row per user, overwritten each turn).
CREATE TABLE IF NOT EXISTS user_state_now (
    user_id TEXT PRIMARY KEY,
    perceived_mood TEXT NOT NULL DEFAULT 'unknown',
    perceived_energy TEXT NOT NULL DEFAULT 'unknown',
    perceived_focus TEXT NOT NULL DEFAULT 'unknown',
    last_topic TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

-- Phase 3b: relationship phase tracking (one row per user).
CREATE TABLE IF NOT EXISTS user_relationship (
    user_id TEXT PRIMARY KEY,
    first_seen_at TEXT NOT NULL,
    total_turns INTEGER NOT NULL DEFAULT 0,
    total_sessions INTEGER NOT NULL DEFAULT 0,
    last_milestone_at TEXT,
    milestone_label TEXT,
    -- v25: JSON list of milestone labels already surfaced (fire-once).
    -- NULL means "never initialised" (a pre-v25 row) and triggers a
    -- one-time backfill in RelationshipTracker.record_turn that seeds it
    -- with every already-crossed milestone so stale ones never re-fire.
    milestones_surfaced TEXT
);

-- Schema v7: relationship "axes" — four floats in [-1, 1] tracking
-- closeness, humor, trust, comfort. Drift per-turn from reactions,
-- moments, milestones (see ``app.core.relationship.relationship_axes``). Slowly
-- decay toward 0 over a ~30-day half-life when there's no signal.
CREATE TABLE IF NOT EXISTS relationship_axes (
    user_id TEXT PRIMARY KEY,
    closeness REAL NOT NULL DEFAULT 0.0,
    humor REAL NOT NULL DEFAULT 0.0,
    trust REAL NOT NULL DEFAULT 0.0,
    comfort REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS relationship_axis_movements (
    user_id TEXT NOT NULL, axis TEXT NOT NULL, moved_at TEXT NOT NULL,
    PRIMARY KEY (user_id, axis)
);

-- Phase 4a: agenda items extracted from [[agenda:...]] tags or auto-promoted.
CREATE TABLE IF NOT EXISTS agenda (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    goal TEXT NOT NULL,
    source_session TEXT,
    created_at TEXT NOT NULL,
    due_at TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    importance REAL NOT NULL DEFAULT 0.5,
    last_groomed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agenda_user_status ON agenda(user_id, status);

-- Phase 4c: rolling conversation arc label (single row per user).
CREATE TABLE IF NOT EXISTS conversation_arc (
    user_id TEXT PRIMARY KEY,
    arc TEXT NOT NULL DEFAULT 'casual_check_in',
    since_turn INTEGER NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0.5,
    updated_at TEXT NOT NULL
);

-- Schema v42: open-ended present situation inferred from each chat thread.
-- The row is deliberately bounded to one per session and stores semantic
-- interpretation only; current world/runtime truth is joined at read time.
CREATE TABLE IF NOT EXISTS conversation_situation (
    session_id TEXT PRIMARY KEY,
    generation INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ended',
    state_json TEXT NOT NULL DEFAULT '{}',
    evidence_message_ids TEXT NOT NULL DEFAULT '[]',
    source_message_id INTEGER NOT NULL DEFAULT 0,
    miss_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

-- Schema v43: Aiko's identity-wide sleep lifecycle. ``sleep_state`` is a
-- generation-checked singleton; ``sleep_episodes`` is its bounded narrative
-- history and owns interruption/dream/diary deduplication.
CREATE TABLE IF NOT EXISTS sleep_episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'overnight',
    reason_code TEXT NOT NULL DEFAULT '',
    reason_text TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    ended_at TEXT,
    outcome TEXT NOT NULL DEFAULT '',
    previous_world_json TEXT NOT NULL DEFAULT '{}',
    interruptions_json TEXT NOT NULL DEFAULT '[]',
    source_session TEXT,
    source_message_id INTEGER,
    dream_memory_id INTEGER,
    diary_memory_id INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sleep_episodes_started
    ON sleep_episodes(started_at DESC);

CREATE TABLE IF NOT EXISTS sleep_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    status TEXT NOT NULL DEFAULT 'awake',
    generation INTEGER NOT NULL DEFAULT 0,
    entered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    current_episode_id INTEGER REFERENCES sleep_episodes(id) ON DELETE SET NULL,
    sleep_kind TEXT,
    reason_code TEXT NOT NULL DEFAULT '',
    reason_text TEXT NOT NULL DEFAULT '',
    last_woken_at TEXT,
    previous_world_json TEXT NOT NULL DEFAULT '{}'
);

-- Schema v44: bounded Live experience journal. Privacy-classified,
-- TTL'd presence notes; not long-term memory.
CREATE TABLE IF NOT EXISTS live_experience_journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    privacy TEXT NOT NULL DEFAULT 'local_state',
    kind TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_journal_session_time
    ON live_experience_journal(session_id, occurred_at DESC);

-- Phase 4c: prepared nudges (single row per user; ProactiveDirector consumes).
CREATE TABLE IF NOT EXISTS prepared_nudge (
    user_id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'mixed',
    source_id TEXT,
    prepared_at TEXT NOT NULL,
    ttl_seconds REAL NOT NULL DEFAULT 600.0
);

-- Phase 4b: consolidator resume state (one row per user).
CREATE TABLE IF NOT EXISTS consolidator_state (
    user_id TEXT PRIMARY KEY,
    last_cluster_index INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT
);

CREATE TABLE IF NOT EXISTS relationship_pulse_state (
    user_id TEXT PRIMARY KEY,
    last_turn_count INTEGER NOT NULL,
    last_run_at TEXT
);

-- Schema v6: Aiko's virtual room. Three small tables managed by
-- :class:`app.core.world.world_store.WorldStore`. The world is a single shared
-- model (no per-user partitioning) since there's one Aiko per assistant.
-- ``world_state`` is a singleton row (id == 1) holding her current
-- location/posture/activity. ``world_items`` rows with ``location_id IS
-- NULL`` represent items Aiko is carrying.
-- Schema v39: ``world_scenes`` (H5). Locations belong to a scene so the
-- user can author extra places (his room) without editing her apartment.
-- ``UNIQUE(scene_id, slug)`` lets two scenes both have a "desk".
CREATE TABLE IF NOT EXISTS world_scenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'custom',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS world_locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id INTEGER NOT NULL DEFAULT 1,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0,
    UNIQUE(scene_id, slug)
);
-- ``idx_world_locations_scene`` lives in ``_DEPENDENT_LEDGER_INDICES``,
-- not here: on upgrade the pre-v39 table has no ``scene_id`` yet, and
-- this script runs *before* ``_migrate_world_scenes_v39`` adds it.

CREATE TABLE IF NOT EXISTS world_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'other',
    consumable INTEGER NOT NULL DEFAULT 0,
    quantity INTEGER NOT NULL DEFAULT 1,
    location_id INTEGER REFERENCES world_locations(id) ON DELETE SET NULL,
    home_location_id INTEGER REFERENCES world_locations(id) ON DELETE SET NULL,
    state_json TEXT NOT NULL DEFAULT '{}',
    given_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_world_items_location ON world_items(location_id);
CREATE INDEX IF NOT EXISTS idx_world_items_slug ON world_items(slug);

-- The shared box refurnishes with the room. Its notes survive a room reset.
CREATE TABLE IF NOT EXISTS world_keepsake_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author TEXT NOT NULL CHECK (author IN ('user', 'aiko')),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    request_key TEXT,
    UNIQUE (author, request_key)
);

CREATE TABLE IF NOT EXISTS world_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    scene_id INTEGER,
    location_id INTEGER REFERENCES world_locations(id) ON DELETE SET NULL,
    posture TEXT NOT NULL DEFAULT 'sitting',
    activity TEXT NOT NULL DEFAULT 'idle',
    mood_note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

-- Schema v8: tiny key/value store for cross-process bookkeeping that
-- doesn't deserve its own table. Used by ``MemoryStore.decay()`` to
-- persist ``last_decay_run_at`` (so wall-clock catch-up works across
-- restarts) and by the ``IdleWorkerScheduler`` to remember each
-- worker's last_run_at + last_error.
CREATE TABLE IF NOT EXISTS kv_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS concept_selection_shadow (
    assistant_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    user_message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    receipt TEXT NOT NULL
);

-- Schema v20: persisted K9 topic graph. The graph used to be a fully
-- in-memory, recomputed-on-read cosine clustering over every memory
-- (O(n^2) every rebuild, nothing surviving a restart). It is now
-- persisted + incrementally maintained: ``topic_clusters`` holds one
-- row per cluster (centroid stored as raw float32 bytes so a new memory
-- can be assigned to the nearest cluster cheaply, plus an LLM/heuristic
-- ``label`` and a running ``size``); ``memory_topic_assignments`` maps
-- each clustered memory to its cluster (one row per memory; absence =
-- unclustered/pending). Both are managed by
-- :class:`app.core.conversation.topic_cluster_store.TopicClusterStore`,
-- which (like ``memory_conflicts``) does cascade cleanup in Python
-- rather than via SQL foreign keys because ``memories`` rows are owned
-- by ``MemoryStore``'s in-memory mirror.
CREATE TABLE IF NOT EXISTS topic_clusters (
    cluster_id INTEGER PRIMARY KEY,
    label TEXT,
    centroid BLOB,
    dim INTEGER NOT NULL DEFAULT 0,
    size INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_topic_assignments (
    memory_id INTEGER PRIMARY KEY,
    cluster_id INTEGER NOT NULL,
    assigned_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_topic_assign_cluster
    ON memory_topic_assignments(cluster_id);

-- Schema v21: L1 higher-order concept layer -- a cross-cluster
-- abstraction that sits *above* topic clusters (see
-- ``backlog/personality/concepts.md``). A concept is a
-- first-class, long-lived entity with a lifecycle, evidence, and
-- confidence -- not an atomic fact -- so it gets its own tables rather
-- than living in ``memories``. Two kind-agnostic tables back it:
--
-- ``concepts`` -- one row per concept. Deliberately kind-parameterized
-- from day one (``kind`` is an open enum, ``identity`` for v1) so
-- adding value / narrative / tension / self concepts later is a
-- registry entry, not a migration. ``subject`` (user / aiko /
-- relationship) is orthogonal to ``kind``. ``evidence_model`` is the
-- *structure* of the evidence (``set`` / ``sequence`` / ``recurring`` /
-- ``meta``), NOT a node type -- the node type of each piece of evidence
-- (memory / cluster / concept) lives per-edge on
-- ``concept_edges.src_type`` and is freely mixable, so a ``set`` concept
-- may draw on both clusters and memories at once. ``embedding`` is the
-- label embedding (raw float32 bytes + ``dim``, same encoding as
-- ``topic_clusters.centroid``); it is the source of truth for the
-- in-process cosine mirror the store keeps (no LanceDB -- concept
-- cardinality stays small by design, so nearest-concept is a tiny
-- in-memory matmul like nearest-centroid, not an ANN search).
-- ``plasticity`` is the per-concept learning rate; only the L3
-- lifecycle engine ever mutates ``confidence`` / ``plasticity`` /
-- ``status``.
--
-- ``concept_edges`` -- ONE typed, directed, signed influence graph
-- (not a per-feature link table). Nodes are ``concept`` / ``cluster`` /
-- ``memory``; an edge always points from the supporting node toward the
-- node that depends on it, so evidence (memory|cluster -> concept),
-- meta-reference (concept -> concept), belief-revision contradiction,
-- and cross-concept influence are all just ``relation`` values on this
-- one table. ``cluster`` refs key off the cluster's stable
-- representative-member id (not the churny ``cluster_id``), resolved to
-- a live cluster at read time. Like ``memory_conflicts`` /
-- ``topic_clusters``, cascade cleanup is done in Python by
-- ``ConceptStore`` rather than via SQL foreign keys, because
-- ``memories`` / ``concepts`` rows are owned by in-process mirrors that
-- would drift if SQL deleted rows behind their back.
CREATE TABLE IF NOT EXISTS concepts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'identity',
    subject TEXT NOT NULL DEFAULT 'user',
    user_id TEXT,
    evidence_model TEXT NOT NULL DEFAULT 'set',
    status TEXT NOT NULL DEFAULT 'candidate',
    confidence REAL NOT NULL DEFAULT 0.5,
    plasticity REAL NOT NULL DEFAULT 0.5,
    evidence_count INTEGER NOT NULL DEFAULT 0,
    distinct_source_count INTEGER NOT NULL DEFAULT 0,
    rationale TEXT,
    embedding BLOB,
    dim INTEGER NOT NULL DEFAULT 0,
    origin_session TEXT,
    first_evidence_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_reinforced_at TEXT,
    promoted_at TEXT,
    -- Schema v23 (L3): per-concept engagement anchor owned by the
    -- lifecycle worker. ``last_lifecycle_at`` is the wall-clock of the
    -- last lifecycle evaluation (NULL => never evaluated, sorted first
    -- for the rolling round-robin); ``last_lifecycle_engagement`` is the
    -- engagement-clock ``total()`` at that moment, so decay is measured
    -- per-concept from its own anchor (batch-order independent).
    last_lifecycle_at TEXT,
    last_lifecycle_engagement REAL,
    -- Schema v24 (L3): engagement-clock ``total()`` captured at the
    -- concept's first evidence, so promotion / candidate-TTL *age* is
    -- measured in engaged (active-conversation) time -- symmetric with
    -- the engagement-driven decay -- rather than wall-clock days. NULL
    -- => not yet anchored (brand-new concept before its first lifecycle
    -- eval); ``_age_days`` falls back to wall-clock in that case.
    first_evidence_engagement REAL
);
CREATE INDEX IF NOT EXISTS idx_concepts_status ON concepts(status);
CREATE INDEX IF NOT EXISTS idx_concepts_subject_kind ON concepts(subject, kind);
CREATE INDEX IF NOT EXISTS idx_concepts_user ON concepts(user_id);

CREATE TABLE IF NOT EXISTS concept_edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    src_type TEXT NOT NULL,
    src_id TEXT NOT NULL,
    dst_type TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    polarity INTEGER NOT NULL DEFAULT 1,
    strength REAL NOT NULL DEFAULT 1.0,
    ordinal INTEGER,
    created_at TEXT NOT NULL,
    UNIQUE(src_type, src_id, dst_type, dst_id, relation)
);
CREATE INDEX IF NOT EXISTS idx_concept_edges_src ON concept_edges(src_type, src_id);
CREATE INDEX IF NOT EXISTS idx_concept_edges_dst ON concept_edges(dst_type, dst_id);

-- Schema v33 (L30, Phase B): things Aiko has *guessed*, which is not the
-- same as things she believes. A ``concepts`` row is inferred from
-- evidence that already exists; a ``hypotheses`` row may rest on nothing
-- at all -- the ``free`` origin is deliberate speculation, the point of
-- the layer. Keeping them in separate tables is the whole safety story:
-- an invention must not reach the concept graph, the T0 profile block, or
-- anything that reads ``status="active"`` until it has earned its way in
-- through graduation.
--
-- ``credence`` is NOT ``concepts.confidence`` under another name, which
-- is why it cannot share the column. Confidence answers "how well
-- evidenced is this", and the L3 lifecycle engine owns it. Credence
-- answers "how likely do I think this is", it starts as the proposer's
-- own subjective bet on something with no evidence whatsoever, and it
-- moves only when an answer comes back. There is no decay and no
-- lifecycle worker: an untested row expires on TTL rather than fading,
-- because a guess nobody asked about has not become less plausible, it
-- has just gone stale.
--
-- ``subject`` takes the three concept subjects plus ``world`` -- a guess
-- about how something *works* is a legitimate thing to wonder and has no
-- concept kind to graduate into, so it exits as a durable memory instead.
-- ``origin`` records where the guess came from (``extrapolation`` /
-- ``memory`` / ``concept`` / ``free``) with ``origin_refs`` holding the
-- ids it leaned on, empty for free speculation.
--
-- ``answer_memory_ids`` (v34) is the JSON list of memories the user's own
-- answers were stored as -- the only evidence an invented belief ever
-- accumulates. It has to be remembered rather than re-derived, because
-- graduation happens on the *second* confirmation and the first answer's
-- memory is what makes the new concept more than a bare assertion. The
-- merged exit does not need it (linking attached those edges as they
-- arrived); the graduated exit cannot work without it.
--
-- ``linked_concept_id`` is the answer to a race rather than a nicety.
-- A confirmed hypothesis stores its answer as an ordinary memory; that
-- memory gets clustered and L2 proposes a concept from it knowing nothing
-- about the hypothesis. L2 usually wins, because it needs one
-- confirmation where graduation needs two -- so the *normal* ending is
-- "this turned out to be something I already believe". The link is
-- stamped at the first confirmation so the lane can stop surfacing the
-- guess and the concept both.
--
-- ``status``: ``open`` -> ``supported`` / ``refuted``, then ``graduated``
-- (minted a new candidate concept), ``merged`` (folded into a concept
-- that already existed), or ``expired`` (TTL). ``merged`` is deliberately
-- distinct from ``graduated``: "my guess was already true" and "my guess
-- became a new belief" are different stories, and L17f / L19 should be
-- able to narrate them differently.
CREATE TABLE IF NOT EXISTS hypotheses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    statement TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'identity',
    subject TEXT NOT NULL DEFAULT 'user',
    user_id TEXT,
    rationale TEXT,
    origin TEXT NOT NULL DEFAULT 'free',
    origin_refs TEXT NOT NULL DEFAULT '[]',
    credence REAL NOT NULL DEFAULT 0.5,
    support_count INTEGER NOT NULL DEFAULT 0,
    refute_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    embedding BLOB,
    dim INTEGER NOT NULL DEFAULT 0,
    asked_count INTEGER NOT NULL DEFAULT 0,
    answer_memory_ids TEXT NOT NULL DEFAULT '[]',
    quality TEXT NOT NULL DEFAULT '{}',
    origin_session TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_tested_at TEXT,
    closed_at TEXT,
    linked_concept_id INTEGER,
    graduated_concept_id INTEGER,
    graduated_memory_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_hypotheses_status ON hypotheses(status);
CREATE INDEX IF NOT EXISTS idx_hypotheses_subject_kind ON hypotheses(subject, kind);
CREATE INDEX IF NOT EXISTS idx_hypotheses_linked ON hypotheses(linked_concept_id);

-- Schema v22: concept discovery timeline. An APPEND-ONLY log of the
-- moments Aiko forms, reinforces, promotes, or retires a higher-order
-- concept -- her "aha!" moments, scrollable years later to watch her
-- understanding of herself and the user evolve. Deliberately
-- DECOUPLED from the concept lifecycle: ``concept_id`` is a soft
-- reference, never cascade-deleted, and ``label`` snapshots the concept
-- text at event time, so deleting or relabelling a concept still leaves
-- its history standing. ``novelty`` is ``1 - cosine`` to the nearest
-- existing concept of the same subject/kind at synthesis time (1.0 for a
-- first-of-its-kind); ``source_kinds`` records what the concept rests on
-- (``cluster`` / ``memory``); ``reason`` is a generated, factual
-- one-liner. ``event_type`` is an open enum (``discovered`` / ``promoted``
-- / ``dormant`` / ``retired`` / ``revived`` / ``contradicted`` /
-- ``plasticity_shift`` / ``reinforced`` / ``merged`` / and the L17 pair
-- ``relabel_proposed`` + ``relabeled`` today) so a new event kind is a
-- value, not a migration. Because ``label`` snapshots the wording at
-- event time, this table doubles as the record of every phrasing a
-- belief has held -- which is what L17's relabel pipeline reads to
-- refuse a wording the concept has already worn.
CREATE TABLE IF NOT EXISTS concept_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id INTEGER,
    event_type TEXT NOT NULL DEFAULT 'discovered',
    kind TEXT NOT NULL DEFAULT 'identity',
    subject TEXT NOT NULL DEFAULT 'user',
    label TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.0,
    novelty REAL NOT NULL DEFAULT 0.0,
    evidence_count INTEGER NOT NULL DEFAULT 0,
    distinct_source_count INTEGER NOT NULL DEFAULT 0,
    source_kinds TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_concept_events_created ON concept_events(created_at);
CREATE INDEX IF NOT EXISTS idx_concept_events_relabel_id ON concept_events(id)
    WHERE event_type = 'relabel_proposed';
CREATE INDEX IF NOT EXISTS idx_concept_events_concept ON concept_events(concept_id);
CREATE INDEX IF NOT EXISTS idx_concept_events_concept_created
    ON concept_events(concept_id, created_at);

-- Schema v26 (L37): surfacing outcome ledger. An APPEND-ONLY record of
-- which remembered items actually reached the system prompt and what
-- happened next, so surfacing stops being write-only: today a concept
-- shown 200 times to no effect is indistinguishable from one that opens
-- up a good conversation every time.
--
-- One row per surfaced item per turn, keyed by the ``assistant_message_id``
-- of the reply that item helped produce. ``item_id`` is a SOFT reference
-- into ``concepts`` / ``memories`` / ``topic_clusters`` depending on
-- ``item_kind`` -- never cascade-deleted, mirroring ``concept_events``, so
-- a pruned memory still leaves its surfacing history standing.
--
-- The outcome columns fill in on two different clocks, which is the whole
-- subtlety of the feature:
--   ``echoed``            same-turn -- did Aiko's own reply reference it.
--   ``engagement_label``  NEXT turn -- the user's reaction (K14 derives
--                         latency from the gap between Aiko's last reply
--                         and the current user message, so the engagement
--                         computed at post-turn N describes reply N-1).
--
-- Schema v27 (F12) adds ``echo_kind`` / ``echo_score``, which record HOW
-- the echo was decided (``lexical`` = quoted or closely restated,
-- ``semantic`` = close in embedding space only, ``none``) and how
-- strongly (overlapping word count for lexical, cosine for semantic --
-- two different scales, so read them with the kind). This exists to
-- settle a deferred decision: a semantic hit currently earns less
-- retention credit than a quote because surfaced items were selected for
-- topical similarity to begin with, so cosine here partly measures "was
-- on topic" rather than "she used it". ``echo_score`` is recorded even on
-- a miss, since a floor cannot be calibrated from verdicts that throw
-- their near misses away.
-- Both are NULL until computed. A row that is never settled is CORRECT
-- rather than broken: silence after a goodbye is not disengagement, so
-- ``settled_at IS NULL`` doubles as the health metric.
--
-- Cue rows use item_key for the family and item_id for a confirmed pool
-- row. Historical and family-only exposures have item_id = 0. Other
-- kinds keep their integer id and leave item_key NULL.
--
-- Note what does NOT live here: a cue that was armed and then declined.
-- Every aggregate over this table means "of the times this reached the
-- prompt", so admitting rows that never reached it would quietly inflate
-- the denominator of the ledger's whole purpose. Those go to
-- ``cue_decisions`` below.
CREATE TABLE IF NOT EXISTS surfacing_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assistant_message_id INTEGER NOT NULL,
    item_kind TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    item_key TEXT,
    lane TEXT NOT NULL DEFAULT '',
    surface_reason TEXT NOT NULL DEFAULT '',
    score REAL NOT NULL DEFAULT 0.0,
    rank INTEGER NOT NULL DEFAULT 0,
    echoed INTEGER,
    echo_kind TEXT,
    echo_score REAL,
    engagement_label TEXT,
    created_at TEXT NOT NULL,
    settled_at TEXT
);
-- Covering index for the per-item windowed aggregate (the hot-path read):
-- item lookup and the created_at bound are served by one index rather than
-- a key seek followed by a date filter on every candidate.
CREATE INDEX IF NOT EXISTS idx_surfacing_outcomes_item
    ON surfacing_outcomes(item_kind, item_id, created_at);
CREATE INDEX IF NOT EXISTS idx_surfacing_outcomes_message
    ON surfacing_outcomes(assistant_message_id);
CREATE INDEX IF NOT EXISTS idx_surfacing_outcomes_created
    ON surfacing_outcomes(created_at);
-- Pending outcomes are sparse and queried by both lifetime and recent reports.
CREATE INDEX IF NOT EXISTS idx_surfacing_outcomes_unsettled
    ON surfacing_outcomes(created_at) WHERE settled_at IS NULL;
-- The matching index for the name-keyed kinds lives in
-- ``_DEPENDENT_LEDGER_INDICES``, not here: ``item_key`` arrives by ALTER on
-- upgraded databases and this script runs *before* the migrations.

-- Schema v28 (G4): why a worker cue did NOT reach the prompt.
--
-- There are 50-odd workers on the IdleWorkerScheduler, many making LLM
-- calls, and no way to answer the only question that matters about any of
-- them: did the cue it produced ever reach Aiko? Today we can see that a
-- worker RAN (duration EMA, error counts) but not that it MATTERED. A
-- worker writes a finding to a kv_meta journal; a T6 provider decides
-- whether to render it, often behind a topic gate that returns "" when
-- the conversation has moved on; the four gap cues run a priority mutex
-- where only one may fire; ``_question_balance_suppressed`` vetoes
-- several more. Every one of those is a legitimate design decision and
-- every one of them discards work WITHOUT LEAVING A TRACE, so a worker
-- whose gate never matches looks exactly like one quietly doing its job.
--
-- Rows are written only when the cue was ARMED -- i.e. it had material
-- waiting. "Not armed" is the overwhelmingly common case, carries no
-- information, and would multiply this table by the number of registered
-- cues per turn for nothing.
--
-- ``outcome`` is ``surfaced`` or ``declined``. Surfaced rows are recorded
-- here *as well as* in ``surfacing_outcomes`` -- the two answer different
-- questions (this one is "of the times it was ready, how often did it get
-- through", that one is "when it got through, did it land") and keeping
-- the armed denominator out of the outcome ledger is deliberate, see
-- above.
CREATE TABLE IF NOT EXISTS cue_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assistant_message_id INTEGER NOT NULL,
    cue TEXT NOT NULL,
    outcome TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cue_decisions_cue
    ON cue_decisions(cue, created_at);
CREATE INDEX IF NOT EXISTS idx_cue_decisions_created
    ON cue_decisions(created_at);

-- Schema v29: the cue pool. Live inventory of things Aiko has not said
-- yet, replacing the ad-hoc kv_meta journal rings the cue workers used to
-- keep.
--
-- The rings could not answer two questions the workers needed. First,
-- "how much stock do I have?" -- a ring plus an external watermark says
-- what is newest, not what is unspent, so a worker had no way to stay
-- dormant while cues were already waiting and leaned on hand-picked daily
-- caps instead. Second, "was this one actually used?" -- the watermark
-- advanced the moment a provider rendered the block, so a cue Aiko
-- ignored was retired exactly like one she acted on.
--
-- ``subject`` is the topic / pair / edge the cue is about, and it does
-- three jobs: it is the supersession key (a newer cue about the same
-- subject retires the older), it is what consumption matches against
-- (matching the whole cue *sentence* would drown the subject in framing
-- words that never appear in a reply), and it is what the UI groups by.
--
-- Two counters because there are two distinct failure modes and merging
-- them would hide both. ``surfaced_count`` counts turns where the cue sat
-- in the prompt and Aiko did not raise it -- the model ignoring the cue.
-- ``ask_count`` counts times she did raise it and got no answer -- the
-- user not biting. Only the second is meaningful for cues whose
-- fulfilment is ``answered``; see ``CuePolicy`` in
-- app/core/proactive/cue_accounting.py.
--
-- ``embedding`` is nullable and only populated for types whose matching
-- or novelty check is semantic (curiosity seeds). Stored as the same
-- float32 blob ``memories`` uses. Deliberately NOT mirrored to LanceDB:
-- a pending cue is not something Aiko remembers, and letting these into
-- RAG is one of the accidents that moving them out of ``memories`` fixes.
CREATE TABLE IF NOT EXISTS cue_pool (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    cue_type TEXT NOT NULL,
    subject TEXT NOT NULL,
    text TEXT NOT NULL,
    payload TEXT,
    state TEXT NOT NULL DEFAULT 'pending',
    surfaced_count INTEGER NOT NULL DEFAULT 0,
    ask_count INTEGER NOT NULL DEFAULT 0,
    last_surfaced_at TEXT,
    last_asked_at TEXT,
    not_before TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    used_at TEXT,
    used_evidence TEXT,
    embedding BLOB
);
-- The hot read is "what is pending for this type", run by every migrated
-- worker's demand() probe on every scheduler tick, so it gets a covering
-- index rather than a scan plus filter.
CREATE INDEX IF NOT EXISTS idx_cue_pool_type_state
    ON cue_pool(user_id, cue_type, state);
CREATE INDEX IF NOT EXISTS idx_cue_pool_subject
    ON cue_pool(user_id, subject);
CREATE INDEX IF NOT EXISTS idx_cue_pool_state
    ON cue_pool(user_id, state, created_at);

-- Schema v11: F5 conflicting-memory detector. Each row pins ONE
-- pair of conflicting memories (memory_a_id < memory_b_id, enforced
-- by the worker on insert). ``status`` walks ``open`` ->
-- ``user_resolved`` / ``auto_resolved`` / ``dismissed``. The
-- ``flagged_by`` column distinguishes worker-found pairs (``auto``)
-- from Aiko-flagged ones (``aiko``, via the ``[[conflict:reason]]``
-- self-tag) so the UI can label the surface accordingly. ``winner_id``
-- / ``loser_id`` / ``resolution_action`` are NULL until resolved.
-- The CASCADE-on-delete behavior is implemented in
-- :class:`MemoryConflictStore.delete_for_memory` rather than via SQL
-- foreign keys because ``memories`` rows are managed through
-- ``MemoryStore`` (which keeps an in-memory mirror that would drift
-- if SQL deleted rows behind its back).
CREATE TABLE IF NOT EXISTS memory_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_a_id INTEGER NOT NULL,
    memory_b_id INTEGER NOT NULL,
    similarity REAL NOT NULL,
    confidence_delta REAL NOT NULL,
    heuristic_label TEXT NOT NULL,
    heuristic_signals TEXT,
    llm_verdict TEXT,
    llm_reason TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    winner_id INTEGER,
    loser_id INTEGER,
    resolution_action TEXT,
    flagged_by TEXT NOT NULL DEFAULT 'auto',
    detected_at TEXT NOT NULL,
    resolved_at TEXT,
    UNIQUE(memory_a_id, memory_b_id)
);
CREATE INDEX IF NOT EXISTS idx_memory_conflicts_status ON memory_conflicts(status);

-- Schema v12: K2 theory-of-mind / belief tracking. Each row is one
-- belief Aiko holds *about* the user: either a mood prediction
-- ("Jacob is excited about the tokyo trip") or a topical opinion
-- ("Jacob thinks Rust is overhyped"). The ``UNIQUE(user_id, kind,
-- topic)`` constraint dedupes naturally; the :class:`BeliefStore`
-- upsert path also collapses near-duplicate topics by embedding
-- cosine. ``status`` walks ``active`` -> ``confirmed`` /
-- ``contradicted`` / ``stale``. ``valence`` and ``arousal`` are
-- ``NULL`` for opinions; mood beliefs fill them so the gap detector
-- can compare directly against :class:`AffectState`. ``source``
-- distinguishes self-tag, worker, and manual creates. ``metadata``
-- is a generic JSON blob for future fields (e.g. polarity tags).
CREATE TABLE IF NOT EXISTS beliefs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    topic TEXT NOT NULL,
    topic_embedding BLOB,
    predicted_state TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.6,
    valence REAL,
    arousal REAL,
    source TEXT NOT NULL DEFAULT 'self_tag',
    source_message_id INTEGER,
    observed_at TEXT NOT NULL,
    last_checked_at TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    gap_seen_at TEXT,
    metadata TEXT,
    UNIQUE(user_id, kind, topic)
);
CREATE INDEX IF NOT EXISTS idx_beliefs_status ON beliefs(status);
CREATE INDEX IF NOT EXISTS idx_beliefs_topic ON beliefs(topic);
CREATE INDEX IF NOT EXISTS idx_beliefs_user_kind ON beliefs(user_id, kind);

CREATE TABLE IF NOT EXISTS belief_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    belief_id INTEGER NOT NULL REFERENCES beliefs(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('confirmed', 'contradicted')),
    method TEXT NOT NULL,
    resolved_at TEXT NOT NULL,
    prior_status TEXT NOT NULL,
    claim_json TEXT NOT NULL,
    evidence_message_id INTEGER,
    evidence_json TEXT NOT NULL,
    dedupe_key TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_belief_outcomes_user_id
    ON belief_outcomes(user_id, id);

-- K13 stylometric mirror: a single JSON blob per user holding the
-- rolling-window style features (terseness, formality, emoji density,
-- slang density, question rate). Persisted so the analyzer survives
-- restart with the window already populated; the alternative is to
-- always re-warm from past user messages each boot. Schema is
-- intentionally generic so we can extend the JSON shape without a
-- column migration.
CREATE TABLE IF NOT EXISTS user_style_signal (
    user_id TEXT PRIMARY KEY,
    signal_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- K20 metacognitive calibration: per-user JSON blob holding the
-- global calibration scalar plus a bounded ring of topic slots
-- (centroid + score + last_signal_at + signal_count). Persisted so
-- the decay clock advances across restarts. Schema is intentionally
-- generic so the payload shape can extend without a column
-- migration. See app/core/affect/calibration_store.py for the blob shape.
CREATE TABLE IF NOT EXISTS user_calibration_state (
    user_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Schema v16: brain-orchestration tasks. One row per long-running
-- background task initiated by Aiko (or a background system process).
-- The handler owns ``state`` (an opaque JSON blob it reads/writes via
-- the orchestrator on every named transition). The orchestrator owns
-- every other column. Status walks:
--     running -> awaiting_input -> running -> done|failed|cancelled
--     running -> done|failed|cancelled
--     <any non-terminal at app exit> -> interrupted (on next boot, via
--                                       TaskStore.recover_interrupted_on_boot)
-- Visibility flags:
--   ``notify_aiko``      1 = park a cue on Aiko's next turn when the task ends
--                        0 = silent background work (e.g. internal maintenance)
--   ``visible_to_user``  1 = surface in /api/tasks + TaskStrip
--                        0 = orchestrator-only (e.g. system-spawned probes)
-- ``initiated_by`` ('aiko' | 'background' | 'system') distinguishes Aiko's
-- LLM-tool spawns from internal worker spawns and admin/MCP spawns.
-- ``metadata`` is a handler-extensibility JSON blob with a STRICT role:
-- handler-specific config, debugging flags, non-critical hints ONLY.
-- It MUST NOT carry conversational / lifecycle state -- that belongs
-- in ``state`` (hot blob) or ``task_events`` (append-only audit).
-- Schema v17: three new columns + two new sibling tables.
--   ``phase``           free-text per-handler phase label (e.g.
--                       "browsing_results"). Promoted to a column so
--                       every WS / prompt / cue site can read it
--                       without parsing the ``state`` JSON.
--   ``parent_task_id``  optional parent in a task tree. Single column
--                       (not a join table) because real agent
--                       dependencies are tree-shaped -- if multi-parent
--                       ever lands, add a ``task_dependencies`` table.
--                       No SQL FK so cascade-cancel can be explicit
--                       and log-friendly. ``ON DELETE`` semantics live
--                       in the cleanup worker.
--   ``heartbeat_at``    ISO timestamp bumped by the orchestrator on
--                       every emit. The heartbeat sweep flags rows
--                       whose ``heartbeat_at`` is stale (handler alive
--                       in-process but stuck on a syscall / network).
-- Full design lives in ``docs/brain-orchestration.md``.
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    handler_name TEXT NOT NULL,
    args TEXT NOT NULL,
    state TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    title TEXT NOT NULL,
    progress REAL,
    last_message TEXT,
    input_request TEXT,
    result TEXT,
    error TEXT,
    notify_aiko INTEGER NOT NULL DEFAULT 1,
    visible_to_user INTEGER NOT NULL DEFAULT 1,
    initiated_by TEXT NOT NULL DEFAULT 'aiko',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    metadata TEXT,
    phase TEXT,
    parent_task_id INTEGER,
    heartbeat_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_parent ON tasks(parent_task_id);
CREATE INDEX IF NOT EXISTS idx_tasks_heartbeat ON tasks(status, heartbeat_at);

-- Schema v17: append-only per-task event log. One row per emit (and
-- per orchestrator-internal lifecycle moment). The handler treats
-- ``state`` as the hot decision blob (a few hundred bytes); long-form
-- audit ("I visited URL X then URL Y then ...") goes here so it can
-- be paginated + replayed without bloating ``tasks.state``. The
-- orchestrator appends on every emit; handlers can also append custom
-- entries via ``TaskEvent`` outcome. ``type`` is a free-text label
-- (see ``app/core/tasks/task_events.py`` for the stable constants);
-- ``data`` is an opaque JSON blob owned by the producer.
CREATE TABLE IF NOT EXISTS task_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    data TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_events_task ON task_events(task_id, id);

-- Schema v17: dedicated input/answer history. One row per question
-- the handler asked. The legacy ``tasks.input_request`` column stays
-- as a denormalised view of the latest pending row for backward
-- compat; the new table is the source of truth. Status walks:
--     pending -> answered      (user supplied an answer)
--     pending -> superseded    (another question was asked first,
--                               or the task was cancelled)
--     pending -> cancelled     (handler-initiated cancel of the
--                               question)
-- ``kind`` is a hint for the UI ("choice" / "free_text" / "confirm"),
-- ``options`` is a jsonable list when ``kind="choice"``. Both are
-- nullable. ``response`` carries the raw user text (or the resolved
-- option label). Indexed on ``(task_id, status)`` so
-- ``latest_pending`` is an index-only lookup.
CREATE TABLE IF NOT EXISTS task_inputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    prompt TEXT NOT NULL,
    kind TEXT,
    options TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    response TEXT,
    created_at TEXT NOT NULL,
    answered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_task_inputs_task_status ON task_inputs(task_id, status);

-- Schema v31 (L17c): the learning-event spine -- "what changed about a
-- belief, and why". Distinct from ``concept_events`` on purpose.
-- ``concept_events`` is a per-concept *lifecycle* log (every promotion,
-- decay sample, merge) written by whichever worker made the move; this
-- is the much rarer *causal* record written only when the L17b
-- classifier judges a change to be real evolution, and it is the layer
-- L19's autobiography traverses.
--
-- APPEND-ONLY and NEVER PRUNED. A retired self-concept is part of the
-- story ("I used to think..."), not garbage, so nothing in the codebase
-- may delete from this table.
--
-- ``concept_id`` / ``prior_concept_id`` are SOFT references, mirroring
-- ``concept_events``: the concept they name may later be deleted or
-- merged away. ``old_label`` / ``new_label`` and ``evidence_labels``
-- snapshot the text at DETECTION time precisely so the entry stays
-- readable when the rows behind it are gone -- history must not become
-- retroactively mute because a memory was pruned.
--
-- ``fingerprint`` is the classifier's deterministic identity for the
-- change (keyed on the decisive lifecycle event, not on detection time),
-- UNIQUE so a re-run over the same history is absorbed rather than
-- duplicated. ``salience`` is the L17b score, ``shape`` one of
-- succession / emergence / loss / revival / relabel.
CREATE TABLE IF NOT EXISTS concept_learning_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    shape TEXT NOT NULL,
    concept_id INTEGER,
    prior_concept_id INTEGER,
    kind TEXT NOT NULL DEFAULT 'identity',
    subject TEXT NOT NULL DEFAULT 'user',
    old_label TEXT NOT NULL DEFAULT '',
    new_label TEXT NOT NULL DEFAULT '',
    because TEXT NOT NULL DEFAULT '',
    resolution TEXT NOT NULL DEFAULT '',
    salience REAL NOT NULL DEFAULT 0.0,
    plasticity REAL NOT NULL DEFAULT 0.0,
    confidence_delta REAL NOT NULL DEFAULT 0.0,
    cosine REAL,
    decisive_event_id INTEGER NOT NULL DEFAULT 0,
    trigger_event_ids TEXT NOT NULL DEFAULT '',
    evidence_refs TEXT NOT NULL DEFAULT '',
    evidence_labels TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_learning_events_created
    ON concept_learning_events(created_at);
CREATE INDEX IF NOT EXISTS idx_learning_events_concept
    ON concept_learning_events(concept_id);
CREATE INDEX IF NOT EXISTS idx_learning_events_subject
    ON concept_learning_events(subject, created_at);

-- Schema v31 (L17c): concept identity continuity across consolidation.
-- ``ConceptStore.merge_into`` re-points every edge onto the canonical row
-- and then DELETES the absorbed one. Without this table the absorbed id
-- becomes a dead end: its ``concept_events`` survive (soft refs) but
-- nothing connects them to the belief that carried on, so any trajectory
-- ending in a merge is unreachable -- fatal for a history meant to be
-- read years later.
--
-- One row per absorption, written inside the merge before the delete.
-- Chains are expected (A absorbed into B, later B into C) and are
-- followed transitively at read time. ``absorbed_label`` snapshots the
-- wording that disappeared, since the row it named no longer exists.
CREATE TABLE IF NOT EXISTS concept_aliases (
    absorbed_id INTEGER PRIMARY KEY,
    canonical_id INTEGER NOT NULL,
    absorbed_label TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    merged_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_concept_aliases_canonical
    ON concept_aliases(canonical_id);

-- Schema v32 (L17f): the evolution diary -- Aiko's own periodic account of
-- how her understanding has changed, in her words.
--
-- Distinct from the H9 diary (``memories`` rows of ``kind='diary'``),
-- which is subjective inner-life journalling written mid-turn. This is a
-- *grounded change log*: every entry is composed only from the ``because``
-- clauses of the L17c learning events it cites, and carries those ids so
-- each line stays click-through-inspectable in the L17e drill-down.
--
-- Append-only and never pruned, for the same reason as
-- ``concept_learning_events``: the diary is the human-legible face of that
-- history, and thinning it would make old eras mute.
--
-- ``event_watermark`` is the highest learning-event id the entry accounts
-- for, so the next composition resumes from exactly where this one stopped
-- and no change is either narrated twice or skipped. A period with nothing
-- above the salience floor writes NO row at all -- the diary must never
-- pad itself with filler, so gaps in the timeline are meaningful.
CREATE TABLE IF NOT EXISTS evolution_diary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry TEXT NOT NULL,
    period_start TEXT NOT NULL DEFAULT '',
    period_end TEXT NOT NULL DEFAULT '',
    event_watermark INTEGER NOT NULL DEFAULT 0,
    learning_event_ids TEXT NOT NULL DEFAULT '',
    concept_ids TEXT NOT NULL DEFAULT '',
    shape_counts TEXT NOT NULL DEFAULT '',
    salience_max REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evolution_diary_created
    ON evolution_diary(created_at);

-- Schema v35: which prompt blocks actually fired on a turn (K90).
--
-- The assembler has computed a full per-block character table on every
-- turn since P31a, and it has always been thrown away once the turn
-- ended. G4's ``cue_decisions`` persists a slice of it -- the ~15
-- registered cues, and only when armed -- which answers "did this cue
-- reach the prompt" but cannot answer "how often does this block fire
-- at all", because a block that never arms writes nothing and a block
-- outside the cue registry writes nothing ever.
--
-- That question is the second half of K90. The lead/follow text metrics
-- say whether her replies changed; this says which of the ~120 blocks
-- were in front of her when they did. Without it, a steer that never
-- renders and a steer that renders and gets ignored look identical from
-- the transcript, which is exactly how K52-K56 shipped five mechanisms
-- that all "work" while the behaviour persisted.
--
-- Rows exist only for blocks that RENDERED (``chars > 0``). The zero
-- rows carry no information and would multiply the table by ~120 per
-- turn; the denominator for any rate is
-- ``COUNT(DISTINCT assistant_message_id)`` over the same window, which
-- is exact because every recorded turn writes at least the persona.
CREATE TABLE IF NOT EXISTS turn_prompt_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assistant_message_id INTEGER NOT NULL,
    block TEXT NOT NULL,
    chars INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_turn_prompt_blocks_block
    ON turn_prompt_blocks(block, created_at);
CREATE INDEX IF NOT EXISTS idx_turn_prompt_blocks_created
    ON turn_prompt_blocks(created_at);
CREATE INDEX IF NOT EXISTS idx_turn_prompt_blocks_message
    ON turn_prompt_blocks(assistant_message_id);

-- K92 phase 1: the single conversational stance each turn's blocks add
-- up to, recorded and not rendered.
--
-- One row per turn, where the table above holds tens -- and unique on
-- the message, because unlike K90 this one IS backfillable: the arbiter
-- is a pure function over ``turn_prompt_blocks`` and ``messages``, so
-- re-running it after a rule change is the intended workflow and must
-- not double-count.
--
-- ``desire`` is what the providers offered before the interruption
-- ceiling clamped it, ``ceiling`` is the most floor-taking stance the
-- user's turn permitted, and ``stance`` is the lesser of the two. Their
-- disagreement is the measurement this table exists for.
-- ``brevity`` (v37) is the second, orthogonal output: whether the turn
-- also asked her to be short. Its own column rather than a stance value
-- because a turn can be both SHARE and brief, and folding it into
-- ``stance`` would lose whichever of the two was asked second.
CREATE TABLE IF NOT EXISTS turn_stance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assistant_message_id INTEGER NOT NULL UNIQUE,
    stance TEXT NOT NULL,
    reason TEXT NOT NULL,
    desire TEXT NOT NULL,
    ceiling TEXT NOT NULL,
    shortlist TEXT NOT NULL DEFAULT '',
    brevity INTEGER NOT NULL DEFAULT 0,
    brevity_reason TEXT NOT NULL DEFAULT '',
    sequencing INTEGER NOT NULL DEFAULT 0,
    sequencing_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_turn_stance_stance
    ON turn_stance(stance, created_at);
CREATE INDEX IF NOT EXISTS idx_turn_stance_created
    ON turn_stance(created_at);

-- Schema v40: C6 activity collection. Append-only events plus a
-- sessionizer table (focus-flicker collapse). Retention is
-- ActivityStore.prune / ActivityPruneWorker — an unbounded event
-- table is H33 shape 14.
CREATE TABLE IF NOT EXISTS activity_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    source TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'cheap',
    signal_kind TEXT NOT NULL,
    app TEXT,
    title TEXT,
    surface_id TEXT,
    payload_json TEXT NOT NULL DEFAULT '{}',
    envelope_v INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_activity_events_at
    ON activity_events(at);
CREATE INDEX IF NOT EXISTS idx_activity_events_source_at
    ON activity_events(source, at);
CREATE INDEX IF NOT EXISTS idx_activity_events_app_at
    ON activity_events(app, at);

CREATE TABLE IF NOT EXISTS activity_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    app TEXT,
    title TEXT,
    surface_id TEXT,
    signal_kind TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    duration_seconds REAL NOT NULL DEFAULT 0,
    event_count INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_activity_sessions_ended
    ON activity_sessions(ended_at);
CREATE INDEX IF NOT EXISTS idx_activity_sessions_source_ended
    ON activity_sessions(source, ended_at);
"""

# Tables that existed in earlier schemas but are no longer used.
_OBSOLETE_TABLES = ("personality_notes", "recent_topics", "message_embeddings")

# Indices over ``memories`` columns that were added by post-v3
# migrations. They cannot live in ``_CREATE_TABLES`` because the
# corresponding columns may not exist yet on legacy databases (the
# executescript runs CREATE INDEX before the v?->vN ALTERs do their
# work). ``_init_schema`` runs each statement in a try/except so the
# fresh-DB / already-current / upgraded-DB paths can all share the
# same definition list.
_DEPENDENT_MEMORY_INDICES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_memories_tier ON memories(tier)",
    "CREATE INDEX IF NOT EXISTS idx_memories_event_time ON memories(event_time)",
    "CREATE INDEX IF NOT EXISTS idx_memories_temporal_type ON memories(temporal_type)",
    "CREATE INDEX IF NOT EXISTS idx_memories_plan_report "
    "ON memories(json_extract(metadata, '$.follow_through.prior_memory_id')) "
    "WHERE json_valid(metadata)",
    "CREATE INDEX IF NOT EXISTS idx_memories_contextual_relation "
    "ON memories(json_extract(metadata, '$.contextual_relation.prior_memory_id')) "
    "WHERE json_valid(metadata)",
    "CREATE INDEX IF NOT EXISTS idx_memories_plan_report_message "
    "ON memories(json_extract(metadata, '$.follow_through.report.message_id')) "
    "WHERE json_valid(metadata)",
    "CREATE INDEX IF NOT EXISTS idx_memories_relation_report_message "
    "ON memories(json_extract(metadata, '$.contextual_relation.report.message_id')) "
    "WHERE json_valid(metadata)",
)

# Same problem, different tables, and it needs its own list rather than a
# place in the tuple above: that one is applied partway through the
# migration chain (at the v10 step), which is *before* the v28 ALTER that
# adds ``surfacing_outcomes.item_key`` and the v39 world-scene columns.
# These run at the END of the chain, and on the fresh / already-current
# paths alongside the memory indices.
_DEPENDENT_LEDGER_INDICES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_surfacing_outcomes_key "
    "ON surfacing_outcomes(item_kind, item_key, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_world_locations_scene "
    "ON world_locations(scene_id)",
)


@dataclass(slots=True)
class MessageRow:
    id: int
    session_id: str
    role: str
    content: str
    token_count: int
    created_at: str
    arc: str | None = None
    dialogue_act: str | None = None
    # Schema v15: K31 + K32 soft-physicality.
    # ``gestures`` is a JSON array of touch kinds Aiko emitted on
    # this message (e.g. ``["hug"]``). ``reactions`` is a JSON
    # object of user-reaction counts (e.g. ``{"heart": 1}``).
    # Both NULL when nothing applies. See
    # :func:`app.core.touch.touch_gestures.TouchService.try_dispatch`
    # and :func:`app.core.relationship.user_reactions.apply_daily_cap`
    # for the producer paths.
    gestures: str | None = None
    reactions: str | None = None
    # Schema v18: D2 Part B in-chat attachments. JSON array of
    # ``{id, filename, kind, rel_path, bytes}`` for files the user
    # attached to this message. NULL when nothing's attached.
    attachments: str | None = None
    client_send_id: str | None = None


@dataclass(slots=True)
class SummaryRow:
    session_id: str
    summary: str
    summary_tokens: int
    messages_summarized: int
    updated_at: str


@dataclass(slots=True)
class ThreadNoteRow:
    """K21 fresh-eyes thread note (one latest row per session)."""

    session_id: str
    title: str
    note: str
    messages_at: int
    updated_at: str


def _now_iso() -> str:
    return timephrase.utcnow().isoformat()


def _snippet(text: str | None, *, max_chars: int = 80) -> str:
    """Collapse whitespace and truncate to a single-line label."""
    if not text:
        return ""
    flat = " ".join(str(text).split())
    if len(flat) <= max_chars:
        return flat
    return flat[: max_chars - 1].rstrip() + "\u2026"


class ChatDatabase(MessageOutcomesMixin):
    """Thread-safe SQLite store for chat messages, embeddings, and summaries."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._init_schema(self._get_conn())
        install_apartment_schema(self._get_conn())
        self._migrate_langchain_history()
        self._backfill_legacy_meta_tags()
        # Listeners notified after each successful add_message. Used by
        # :class:`app.core.rag.message_indexer.MessageIndexer` to embed and write
        # to the RAG store asynchronously.
        self._add_listeners: list[Any] = []

    def add_message_listener(self, callback: Any) -> None:
        """Register a ``callback(MessageRow)`` invoked after add_message.

        Listeners run synchronously on the caller thread; they should
        offload any heavy work themselves.
        """
        if callback is not None and callback not in self._add_listeners:
            self._add_listeners.append(callback)

    def remove_message_listener(self, callback: Any) -> None:
        try:
            self._add_listeners.remove(callback)
        except ValueError:
            pass

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._local.conn = conn
        return conn

    # ── small generic helpers for inner-life modules (Phase 3+) ──────────
    # These let lightweight stores (UserProfileStore, UserStateStore, ...)
    # avoid duplicating connection bookkeeping. Heavy paths still go
    # through dedicated methods on ChatDatabase.

    def execute_fetchall(
        self, sql: str, params: tuple[Any, ...] = (),
    ) -> list[tuple[Any, ...]]:
        conn = self._get_conn()
        rows = conn.execute(sql, params).fetchall()
        return [tuple(r) for r in rows]

    def execute_fetchone(
        self, sql: str, params: tuple[Any, ...] = (),
    ) -> tuple[Any, ...] | None:
        conn = self._get_conn()
        row = conn.execute(sql, params).fetchone()
        return tuple(row) if row is not None else None

    def execute_commit(
        self, sql: str, params: tuple[Any, ...] = (),
    ) -> int:
        conn = self._get_conn()
        cursor = conn.execute(sql, params)
        conn.commit()
        return int(cursor.lastrowid or 0)

    # ── kv_meta helpers (schema v8) ─────────────────────────────────────
    # Tiny string-value store for cross-process bookkeeping. Reserved
    # key namespaces:
    #   ``memory.last_decay_run_at`` -- wall-clock anchor for
    #       :meth:`MemoryStore.decay`.
    #   ``idle_worker.<name>.last_run_at`` / ``.last_error`` /
    #       ``.run_count`` -- :class:`IdleWorkerScheduler` records.
    # Values are always strings (callers JSON-encode when needed).

    def kv_get(self, key: str) -> str | None:
        row = self.execute_fetchone(
            "SELECT value FROM kv_meta WHERE key = ?", (str(key),),
        )
        return str(row[0]) if row is not None else None

    def kv_set(self, key: str, value: str, *, connection: sqlite3.Connection | None = None) -> None:
        """Join a caller-owned transaction when its state must commit with this value."""
        execute = connection.execute if connection is not None else self.execute_commit
        execute(
            "INSERT INTO kv_meta (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (str(key), str(value), _now_iso()),
        )

    def kv_delete(self, key: str) -> None:
        self.execute_commit("DELETE FROM kv_meta WHERE key = ?", (str(key),))

    def _init_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(_CREATE_TABLES)
        conn.executescript(OUTCOME_SCHEMA)
        conn.executescript(ARCHIVE_SCHEMA)
        conn.execute(GESTURE_PREFERENCE_INDEX)
        conn.executescript(RESULT_SCHEMA)
        conn.executescript(SPEECH_GUIDE_SCHEMA)
        conn.executescript(WORK_REPORT_SCHEMA)
        conn.executescript(METHOD_SCHEMA)
        conn.executescript(IDLE_LIFE_SCHEMA)
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        if row is None:
            # Fresh database: CREATE TABLE memories above already
            # includes the ``tier`` and v10 ``event_time`` /
            # ``temporal_type`` columns, so all dependent indices can
            # be created here.
            for stmt in _DEPENDENT_MEMORY_INDICES + _DEPENDENT_LEDGER_INDICES:
                try:
                    conn.execute(stmt)
                except sqlite3.OperationalError:
                    pass
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (_SCHEMA_VERSION,))
            conn.commit()
            return
        if row[0] >= _SCHEMA_VERSION:
            # Already on current schema -- make sure the dependent
            # indices exist in case a prior partial migration skipped
            # any of them.
            for stmt in _DEPENDENT_MEMORY_INDICES + _DEPENDENT_LEDGER_INDICES:
                try:
                    conn.execute(stmt)
                except sqlite3.OperationalError:
                    pass
            conn.commit()
            return
        if row[0] < 52:
            self._upgrade_to_v52(conn)
        # v53: the pulse historically stored a relationship turn count in the
        # consolidator's cluster-index column, under a reserved key prefix.
        if row[0] < 53:
            prefix = "_relationship_pulse_state:"
            conn.execute(
                "INSERT OR IGNORE INTO relationship_pulse_state "
                "(user_id, last_turn_count, last_run_at) "
                "SELECT substr(user_id, ?), last_cluster_index, last_run_at "
                "FROM consolidator_state WHERE user_id GLOB ?",
                (len(prefix) + 1, prefix + "?*"),
            )
        if row[0] < 54:
            from app.core.relationship.message_pin import migrate_message_pin_captions

            migrate_message_pin_captions(conn)
        if "message_id" not in {r[1] for r in conn.execute("PRAGMA table_info(reminders)")}:
            conn.execute(
                "ALTER TABLE reminders ADD COLUMN message_id INTEGER "
                "REFERENCES messages(id) ON DELETE SET NULL"
            )
        conn.execute("UPDATE schema_version SET version = ?", (_SCHEMA_VERSION,))
        conn.commit()

    def _upgrade_to_v52(self, conn: sqlite3.Connection) -> None:
        # On upgrade: drop tables that are no longer used so they stop wasting
        # space and confusing later readers. ``messages`` and
        # ``session_summaries`` are kept intact. The new Phase-2/3/4 tables
        # are created above by ``executescript`` (CREATE IF NOT EXISTS), so
        # an existing v3 database picks them up automatically here.
        for table in _OBSOLETE_TABLES:
            try:
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            except Exception:
                pass
        # v4 -> v5: add ``memories.pinned`` column to existing databases.
        # New tables created above by ``CREATE TABLE IF NOT EXISTS`` already
        # include the column, so this only touches upgraded databases. SQLite
        # raises ``OperationalError`` when the column already exists -- we
        # swallow that so re-running the migration is a no-op.
        try:
            conn.execute("ALTER TABLE memories ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        # v5 -> v6: world tables (``world_locations``, ``world_items``,
        # ``world_state``). The ``CREATE TABLE IF NOT EXISTS`` block above
        # already creates them on upgrade — there's nothing to ALTER, but
        # we log the bump explicitly for the migration trail.
        # v6 -> v7: add ``memories.metadata`` JSON column (used by the
        # ``shared_moment`` kind, but generic) and the new
        # ``relationship_axes`` table. The table CREATE above is idempotent;
        # only the ALTER needs guarding so re-runs are a no-op.
        try:
            conn.execute("ALTER TABLE memories ADD COLUMN metadata TEXT")
        except sqlite3.OperationalError:
            pass
        # v7 -> v8: memory tiers + revival score. Existing rows default
        # to ``tier='long_term'`` (the safe baseline -- doesn't change
        # decay behavior vs v7) and ``revival_score=0.0``. The
        # ``kv_meta`` table CREATE above is idempotent. The tier index
        # is added explicitly here since ``CREATE INDEX IF NOT EXISTS``
        # in ``executescript`` runs before the column exists on
        # upgraded databases.
        try:
            conn.execute(
                "ALTER TABLE memories ADD COLUMN tier TEXT NOT NULL DEFAULT 'long_term'"
            )
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute(
                "ALTER TABLE memories ADD COLUMN revival_score REAL NOT NULL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_tier ON memories(tier)"
            )
        except sqlite3.OperationalError:
            pass
        # v8 -> v9: ``memories.confidence`` column for the F3 confidence
        # tier work. Existing rows default to ``0.7`` (the
        # MemoryExtractor baseline). Pinned rows backfill to ``0.9`` so
        # the user-curated anchor never sits below the pin clamp.
        try:
            conn.execute(
                "ALTER TABLE memories ADD COLUMN confidence REAL NOT NULL DEFAULT 0.7"
            )
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute(
                "UPDATE memories SET confidence = 0.9 "
                "WHERE pinned = 1 AND confidence < 0.9"
            )
        except sqlite3.OperationalError:
            pass
        # v9 -> v10: temporal awareness columns. ``temporal_type``
        # backfills to ``'durable'`` so legacy rows render with no time
        # suffix in retrieval -- exactly the pre-v10 behavior. The
        # ``event_time`` and ``relevance_until`` columns stay NULL for
        # legacy rows; only memories the new MemoryExtractor flow
        # writes will populate them. The dependent indices are created
        # via ``_DEPENDENT_MEMORY_INDICES`` below.
        try:
            conn.execute("ALTER TABLE memories ADD COLUMN event_time TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute(
                "ALTER TABLE memories ADD COLUMN temporal_type TEXT NOT NULL DEFAULT 'durable'"
            )
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("ALTER TABLE memories ADD COLUMN relevance_until TEXT")
        except sqlite3.OperationalError:
            pass
        for stmt in _DEPENDENT_MEMORY_INDICES:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v10 -> v11: F5 conflicting-memory detector. The
        # ``memory_conflicts`` table CREATE above is idempotent, so on
        # upgrade there's nothing to ALTER -- the executescript already
        # added it. We do create the status index defensively here in
        # case ``CREATE INDEX IF NOT EXISTS`` ran before the table
        # existed (it can't on this codepath, but the pattern
        # matches the v7->v8 tier-index handling).
        try:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memory_conflicts_status "
                "ON memory_conflicts(status)"
            )
        except sqlite3.OperationalError:
            pass
        # v11 -> v12: K2 belief tracking. The ``beliefs`` table CREATE
        # above is idempotent. Defensive index creates mirror the v11
        # pattern so legacy databases that pre-date the CREATE INDEX
        # statements pick them up on upgrade.
        for stmt in (
            "CREATE INDEX IF NOT EXISTS idx_beliefs_status ON beliefs(status)",
            "CREATE INDEX IF NOT EXISTS idx_beliefs_topic ON beliefs(topic)",
            "CREATE INDEX IF NOT EXISTS idx_beliefs_user_kind ON beliefs(user_id, kind)",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v12 -> v13: H1 + K4 conversational signals. ``messages.arc`` stores
        # Aiko's read of the conversation phase (one of six values from
        # ``conversation_arc.VALID_ARCS``); ``messages.dialogue_act`` stores
        # the user's per-turn intent (question / story / vent / banter /
        # planning / chitchat). Both columns default NULL so historical rows
        # stay clean -- only turns tagged after rollout populate them. No
        # index: filter-by-equality on a small per-session table; the
        # existing ``idx_messages_session`` already narrows the scan.
        for stmt in (
            "ALTER TABLE messages ADD COLUMN arc TEXT",
            "ALTER TABLE messages ADD COLUMN dialogue_act TEXT",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v13 -> v14: K20 metacognitive calibration.
        # ``user_calibration_state`` holds a per-user JSON blob with the
        # global calibration scalar and a bounded ring of topic slots
        # (centroid + score + last_signal_at + signal_count). The
        # ``CREATE TABLE IF NOT EXISTS`` block above already creates the
        # table on upgrade -- there's nothing to ALTER. The migration
        # entry exists for the audit trail.
        # v14 -> v15: K31 + K32 soft physicality.
        # ``messages.gestures`` stores a JSON array of touch kinds Aiko
        # emitted on this message (e.g. ``["hug"]``); ``messages.reactions``
        # stores a JSON object of user-reaction counts (e.g. ``{"heart":
        # 1}``). Both default NULL so historical rows stay clean -- only
        # turns tagged after rollout populate them. The taxonomies live in
        # ``app/core/touch/touch_gestures.py`` and
        # ``app/core/relationship/user_reactions.py``. No index: both
        # columns are accessed by message_id PK only.
        for stmt in (
            "ALTER TABLE messages ADD COLUMN gestures TEXT",
            "ALTER TABLE messages ADD COLUMN reactions TEXT",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v15 -> v16: brain-orchestration ``tasks`` table. The CREATE
        # TABLE above is idempotent, so on upgrade there's nothing to
        # ALTER -- the executescript already added the table + indices.
        # The migration entry exists for the audit trail. New
        # ``status`` values surface immediately because the column is
        # plain TEXT (validation lives in Python, not SQLite CHECK).
        # Defensive index creates mirror the v11 pattern so legacy
        # databases that pre-date the CREATE INDEX statements pick
        # them up on upgrade.
        for stmt in (
            "CREATE INDEX IF NOT EXISTS idx_tasks_user_status "
            "ON tasks(user_id, status)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v16 -> v17: brain-orchestration phase 2. Three new ``tasks``
        # columns + two new sibling tables (``task_events``,
        # ``task_inputs``) + two new indices on ``tasks``. The CREATE
        # TABLE / CREATE INDEX statements above are idempotent so on a
        # fresh DB they land in one pass; on upgrade the ALTERs below
        # add the columns to the existing ``tasks`` table. Each ALTER
        # is wrapped in try/except OperationalError so a legacy DB
        # that's already been partially upgraded (e.g. one column
        # added by a hand-edit) doesn't trip the boot path.
        for stmt in (
            "ALTER TABLE tasks ADD COLUMN phase TEXT",
            "ALTER TABLE tasks ADD COLUMN parent_task_id INTEGER",
            "ALTER TABLE tasks ADD COLUMN heartbeat_at TEXT",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        for stmt in (
            "CREATE INDEX IF NOT EXISTS idx_tasks_parent "
            "ON tasks(parent_task_id)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_heartbeat "
            "ON tasks(status, heartbeat_at)",
            "CREATE INDEX IF NOT EXISTS idx_task_events_task "
            "ON task_events(task_id, id)",
            "CREATE INDEX IF NOT EXISTS idx_task_inputs_task_status "
            "ON task_inputs(task_id, status)",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v17 -> v18: D2 Part B in-chat attachments. ``messages.attachments``
        # stores a JSON array of ``{id, filename, kind, rel_path, bytes}``
        # for files the user attached to a message. Defaults NULL so
        # historical rows stay clean. Accessed by message_id PK only (no
        # index). Wrapped in try/except so a partially-upgraded DB
        # doesn't trip the boot path.
        for stmt in (
            "ALTER TABLE messages ADD COLUMN attachments TEXT",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v18 -> v19: K21 fresh-eyes thread re-summary. ``thread_notes``
        # holds one latest "where this thread is now" note + short title
        # per session (upsert on session_id). Idempotent CREATE so a
        # partially-upgraded DB just no-ops.
        for stmt in (
            "CREATE TABLE IF NOT EXISTS thread_notes ("
            "session_id TEXT PRIMARY KEY, "
            "title TEXT NOT NULL DEFAULT '', "
            "note TEXT NOT NULL DEFAULT '', "
            "messages_at INTEGER NOT NULL DEFAULT 0, "
            "updated_at TEXT NOT NULL)",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v20 -> v21: L1 higher-order concept layer (``concepts`` +
        # ``concept_edges``). Both are brand-new tables whose every column
        # and index lives in the ``_CREATE_TABLES`` block above, so the
        # idempotent ``executescript`` at the top of ``_init_schema``
        # already created them on upgrade -- there is nothing to ALTER,
        # only the version bump below records the migration.
        #
        # v21 -> v22: concept discovery timeline (``concept_events``). The
        # table itself is created by the idempotent script above; here we
        # backfill one ``discovered`` row per already-existing concept so
        # the timeline is populated on first upgrade instead of starting
        # empty. Guarded on an empty ``concept_events`` so re-running the
        # migration (or booting an already-backfilled db) is a no-op and
        # never double-counts. ``novelty`` is unknown for historical rows
        # (recorded as 0.0), and ``created_at`` uses the concept's own
        # first-evidence / creation time so the backfilled events land on
        # the right day.
        try:
            already = conn.execute(
                "SELECT 1 FROM concept_events LIMIT 1"
            ).fetchone()
            if already is None:
                conn.execute(
                    "INSERT INTO concept_events "
                    "(concept_id, event_type, kind, subject, label, "
                    " confidence, novelty, evidence_count, "
                    " distinct_source_count, source_kinds, reason, "
                    " created_at) "
                    "SELECT id, 'discovered', kind, subject, label, "
                    " confidence, 0.0, evidence_count, "
                    " distinct_source_count, '', "
                    " 'backfilled from existing concept', "
                    " COALESCE(first_evidence_at, created_at) "
                    "FROM concepts"
                )
        except sqlite3.OperationalError:
            pass
        # v22 -> v23: L3 concept lifecycle engine per-concept engagement
        # anchor. Two nullable columns on ``concepts`` (fresh DBs get them
        # from the CREATE above; existing DBs need the ALTERs). NULL means
        # "never evaluated by L3", which sorts first in the rolling
        # round-robin so new/backlogged concepts are picked up promptly.
        for stmt in (
            "ALTER TABLE concepts ADD COLUMN last_lifecycle_at TEXT",
            "ALTER TABLE concepts ADD COLUMN last_lifecycle_engagement REAL",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v23 -> v24: engagement-driven concept *age*. Promotion + the
        # candidate TTL now measure age in engaged (active-conversation)
        # time -- symmetric with the engagement-driven confidence decay --
        # via ``first_evidence_engagement`` (the engagement-clock ``total()``
        # at first evidence). Fresh DBs get the column from the CREATE above;
        # existing DBs need the ALTER. Pre-existing concepts are backfilled
        # to 0.0 (= "anchored at clock start"), which credits them the full
        # engaged time accrued so far so an already-well-evidenced candidate
        # promotes on the next tick instead of being reset to age 0 and made
        # to wait all over again. Age only *gates* promotion (never drives
        # decay), and the source-count + confidence gates still apply, so
        # this can only let genuinely evidence-ready candidates through.
        try:
            conn.execute(
                "ALTER TABLE concepts ADD COLUMN first_evidence_engagement REAL"
            )
        except sqlite3.OperationalError:
            pass
        else:
            try:
                conn.execute(
                    "UPDATE concepts SET first_evidence_engagement = 0.0 "
                    "WHERE first_evidence_engagement IS NULL"
                )
            except sqlite3.OperationalError:
                pass
        # v24 -> v25: fire-once relationship milestones. A single
        # ``milestone_label`` column can only remember the *last* milestone,
        # so for any established relationship the old ``_next_milestone``
        # logic ping-ponged between all crossed milestones (e.g. re-announcing
        # "first hundred turns" and "first week together" on alternating turns
        # forever). ``milestones_surfaced`` is a JSON set of labels already
        # surfaced. Existing rows stay NULL so record_turn backfills them with
        # everything already crossed on the next turn (announcing nothing),
        # which stops the stale re-fires without retroactively spamming.
        try:
            conn.execute(
                "ALTER TABLE user_relationship ADD COLUMN milestones_surfaced TEXT"
            )
        except sqlite3.OperationalError:
            pass
        # v25 -> v26: the L37 ``surfacing_outcomes`` ledger. Table + indexes
        # are created by the idempotent script above and there is nothing to
        # backfill -- the ledger only means anything for turns observed while
        # it was recording, and inventing history would poison the very rates
        # it exists to measure. Recorded here purely so the version ladder
        # stays a complete account of what each bump did.
        # v26 -> v27: F12's ``echo_kind`` / ``echo_score`` on the ledger.
        # Rows written under v26 keep NULL on both, which reads correctly as
        # "recorded before the distinction existed" -- those turns were
        # judged by the lexical test alone, and back-filling ``lexical``
        # would claim a semantic comparison had been made and lost.
        # v27 -> v28: G4's ``item_key`` on the ledger, plus the
        # ``cue_decisions`` table (created by the idempotent script above).
        # Existing rows keep NULL, which is already correct for them --
        # concepts, memories and clusters are identified by integer id and
        # only name-keyed kinds populate it.
        for column, decl in (
            ("echo_kind", "TEXT"),
            ("echo_score", "REAL"),
            ("item_key", "TEXT"),
        ):
            try:
                conn.execute(
                    f"ALTER TABLE surfacing_outcomes ADD COLUMN {column} {decl}"
                )
            except sqlite3.OperationalError:
                pass
        # v28 -> v29: the ``cue_pool`` table (created by the idempotent
        # script above). The kv_meta journal rings it replaces are left in
        # place rather than deleted: the unmigrated cue types still read
        # them, and for the migrated ones a stale ring is inert once the
        # provider stops looking at it. Nothing is backfilled from the
        # rings -- a ring entry carries no record of whether it was ever
        # used, which is the entire deficiency the pool exists to fix, so
        # importing them would fabricate exactly the state we cannot know.
        # Existing curiosity_seed *memories* are a different case and are
        # migrated properly by ``_migrate_curiosity_seeds_to_cue_pool``
        # below, because those rows do carry consumption state.
        self._migrate_curiosity_seeds_to_cue_pool(conn)
        # v29 -> v30: F16 testimony-vs-inference provenance. Backfills to
        # ``'inferred'`` so every legacy row is treated as something Aiko
        # concluded rather than something the user stated outright -- the
        # safe default, since over-claiming testimony is the failure this
        # fixes and no pre-v30 row recorded how it was learned. New writes
        # set ``'stated'`` explicitly on the deliberate paths (explicit
        # ``[[remember:]]`` tags, manual UI adds, F13-confirmed corrections).
        try:
            conn.execute(
                "ALTER TABLE memories ADD COLUMN provenance TEXT NOT NULL "
                "DEFAULT 'inferred'"
            )
        except sqlite3.OperationalError:
            pass
        # v30 -> v31: L17c's ``concept_learning_events`` +
        # ``concept_aliases``. Both are brand-new tables whose every
        # column and index lives in the ``_CREATE_TABLES`` block above,
        # so the idempotent ``executescript`` at the top of
        # ``_init_schema`` already created them on upgrade -- there is
        # nothing to ALTER. Deliberately NOT backfilled: unlike the v22
        # concept-timeline backfill (which could honestly reconstruct one
        # ``discovered`` row per existing concept from its own stored
        # creation time), a learning event asserts *what changed and
        # why*, and no pre-v31 database recorded that. Inventing it would
        # put fabricated history into the one table Aiko is meant to
        # narrate her past from. Existing merges are likewise
        # unrecoverable -- the absorbed rows are already gone -- so the
        # alias map starts empty and earns its entries going forward.
        # v31 -> v32: L17f's ``evolution_diary``. Another brand-new table
        # fully declared in ``_CREATE_TABLES``, so the executescript has
        # already created it. Not backfilled, and for a stronger reason
        # than v31: an entry is Aiko's own prose about a period, and no
        # amount of stored data licenses writing words she never wrote.
        # The diary starts empty and fills one period at a time.
        # v32 -> v33: L30 Phase B's ``hypotheses``. A brand-new table
        # declared in ``_CREATE_TABLES``, so the executescript has it.
        # v33 -> v34: ``hypotheses.answer_memory_ids``. The ALTER only
        # matters for a database created at exactly v33, before
        # graduation needed to know which memories carried the answers.
        # v34 -> v35: K90's ``turn_prompt_blocks``. Brand-new table in
        # ``_CREATE_TABLES``, so the executescript has it. Deliberately
        # NOT backfilled and not backfillable: the per-block character
        # table lives only in the telemetry object for the length of a
        # turn, so no historical assembly can be reconstructed. Block
        # firing rates therefore start empty and only mean anything
        # after the upgraded build has run for a while -- which the
        # report and the diagnostics panel both say out loud, because a
        # rate of zero on a block that has simply never been recorded
        # would otherwise read as a dead block.
        # v35 -> v36: K92 phase 1's ``turn_stance``. Brand-new table in
        # ``_CREATE_TABLES``, so the executescript has it. Unlike v35
        # this one IS backfillable -- the arbiter reads only
        # ``turn_prompt_blocks`` and ``messages``, both durable -- but
        # the migration deliberately does not do it: recomputing a few
        # hundred turns is a script that can be re-run and re-read after
        # a rule change, and burying it in a one-shot migration would
        # mean the first version of the rules was the only one anybody
        # ever measured. See ``scripts/backfill_turn_stance.py``.
        try:
            conn.execute(
                "ALTER TABLE hypotheses ADD COLUMN answer_memory_ids TEXT "
                "NOT NULL DEFAULT '[]'"
            )
        except sqlite3.OperationalError:
            pass
        # v36 -> v37: K92 phase 2's brevity axis on ``turn_stance``.
        # Existing rows default to 0, which is honest rather than a
        # convenience: the axis did not exist when they were written, and
        # phase 1's ``HOLD`` -- the rung it replaces -- was chosen zero
        # times, so there is nothing to carry forward. Re-run
        # ``scripts/backfill_turn_stance.py`` to fill the column properly
        # for history; that is the intended path, since the same replay
        # is how the arc-freshness change gets re-measured.
        # v37 -> v38: K94's sequencing axis, on the same terms. Existing
        # rows default to 0 for the same reason -- the axis did not exist
        # when they were written -- and the same replay fills them in.
        # v38 -> v39: H5 world scenes. Existing locations land in the
        # builtin apartment; see ``_migrate_world_scenes_v39``.
        self._migrate_world_scenes_v39(conn)
        # v39 -> v40: activity_events / activity_sessions. CREATE TABLE
        # IF NOT EXISTS above is enough; no ALTER. Retention ships with
        # the tables (ActivityPruneWorker).
        # v40 -> v41: pocketable carrying. ``home_location_id`` is the
        # spot an item returns to after an idle beat or a put_item; the
        # WorldStore backfills it from the current location / seed map.
        try:
            conn.execute(
                "ALTER TABLE world_items ADD COLUMN home_location_id "
                "INTEGER REFERENCES world_locations(id) ON DELETE SET NULL"
            )
        except sqlite3.OperationalError:
            pass
        # v41 -> v42: ``conversation_situation`` is a bounded semantic
        # interpretation row per chat session. The idempotent CREATE TABLE
        # block above handles fresh and upgraded databases; there is no
        # historical backfill because present-tense context cannot be
        # reconstructed honestly from an old transcript.
        # v42 -> v43: identity-wide sleep state and episode history. Existing
        # installs deliberately receive no inferred episode: SleepStore lazily
        # creates the singleton in ``awake`` on its first read.
        # v43 -> v44: ``live_experience_journal`` is a bounded Live
        # presence ring. CREATE TABLE IF NOT EXISTS above is enough;
        # there is no historical backfill.
        for stmt in (
            "ALTER TABLE turn_stance ADD COLUMN brevity INTEGER NOT NULL "
            "DEFAULT 0",
            "ALTER TABLE turn_stance ADD COLUMN brevity_reason TEXT NOT "
            "NULL DEFAULT ''",
            "ALTER TABLE turn_stance ADD COLUMN sequencing INTEGER NOT "
            "NULL DEFAULT 0",
            "ALTER TABLE turn_stance ADD COLUMN sequencing_reason TEXT "
            "NOT NULL DEFAULT ''",
        ):
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # Only now can anything be indexed on the columns just added.
        for stmt in _DEPENDENT_LEDGER_INDICES:
            try:
                conn.execute(stmt)
            except sqlite3.OperationalError:
                pass
        # v48: motivation for speculation, never support evidence. No backfill:
        # old invented details cannot be retroactively certified as useful.
        if "quality" not in {r[1] for r in conn.execute("PRAGMA table_info(hypotheses)")}:
            conn.execute("ALTER TABLE hypotheses ADD COLUMN quality TEXT NOT NULL DEFAULT '{}'")

    def _migrate_world_scenes_v39(self, conn: sqlite3.Connection) -> None:
        """v38 -> v39: scenes, plus ``scene_id`` / ``locked`` on locations.

        Fresh databases already have the v39 ``CREATE TABLE`` shape.
        Existing ones still have a globally-unique ``world_locations.slug``
        and no scene table, so this rebuilds the location table (keeping
        ids so item FKs survive) and attaches every current row to the
        builtin apartment.
        """
        from app.core.world.scene import (
            APARTMENT_DESCRIPTION,
            APARTMENT_NAME,
            APARTMENT_SLUG,
            BUILTIN_LOCATION_SLUGS,
            ORIGIN_BUILTIN,
        )

        now = timephrase.utcnow().isoformat()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS world_scenes ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "slug TEXT NOT NULL UNIQUE, "
            "name TEXT NOT NULL, "
            "description TEXT NOT NULL DEFAULT '', "
            "origin TEXT NOT NULL DEFAULT 'custom', "
            "created_at TEXT NOT NULL, "
            "updated_at TEXT NOT NULL)"
        )
        row = conn.execute(
            "SELECT id FROM world_scenes WHERE slug = ?", (APARTMENT_SLUG,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO world_scenes "
                "(slug, name, description, origin, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    APARTMENT_SLUG, APARTMENT_NAME, APARTMENT_DESCRIPTION,
                    ORIGIN_BUILTIN, now, now,
                ),
            )
            apartment_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        else:
            apartment_id = int(row[0])

        loc_cols = {
            r[1] for r in conn.execute("PRAGMA table_info(world_locations)")
        }
        if not loc_cols:
            return
        if "scene_id" not in loc_cols:
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute(
                "CREATE TABLE world_locations_v39 ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "scene_id INTEGER NOT NULL DEFAULT 1, "
                "slug TEXT NOT NULL, "
                "name TEXT NOT NULL, "
                "description TEXT NOT NULL DEFAULT '', "
                "position INTEGER NOT NULL DEFAULT 0, "
                "locked INTEGER NOT NULL DEFAULT 0, "
                "UNIQUE(scene_id, slug))"
            )
            conn.execute(
                "INSERT INTO world_locations_v39 "
                "(id, scene_id, slug, name, description, position, locked) "
                "SELECT id, ?, slug, name, description, position, "
                "CASE WHEN slug IN ({placeholders}) THEN 1 ELSE 0 END "
                "FROM world_locations".format(
                    placeholders=",".join("?" * len(BUILTIN_LOCATION_SLUGS))
                ),
                (apartment_id, *sorted(BUILTIN_LOCATION_SLUGS)),
            )
            conn.execute("DROP TABLE world_locations")
            conn.execute(
                "ALTER TABLE world_locations_v39 RENAME TO world_locations"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_world_locations_scene "
                "ON world_locations(scene_id)"
            )
            conn.execute("PRAGMA foreign_keys=ON")
        else:
            if "locked" not in loc_cols:
                try:
                    conn.execute(
                        "ALTER TABLE world_locations ADD COLUMN "
                        "locked INTEGER NOT NULL DEFAULT 0"
                    )
                except sqlite3.OperationalError:
                    pass
            conn.execute(
                "UPDATE world_locations SET scene_id = ? "
                "WHERE scene_id IS NULL OR scene_id = 0",
                (apartment_id,),
            )
            conn.execute(
                "UPDATE world_locations SET locked = 1 WHERE slug IN ({})".format(
                    ",".join("?" * len(BUILTIN_LOCATION_SLUGS))
                ),
                tuple(sorted(BUILTIN_LOCATION_SLUGS)),
            )
            try:
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_world_locations_scene "
                    "ON world_locations(scene_id)"
                )
            except sqlite3.OperationalError:
                pass

        state_cols = {
            r[1] for r in conn.execute("PRAGMA table_info(world_state)")
        }
        if "scene_id" not in state_cols:
            try:
                conn.execute("ALTER TABLE world_state ADD COLUMN scene_id INTEGER")
            except sqlite3.OperationalError:
                pass
        conn.execute(
            "UPDATE world_state SET scene_id = COALESCE("
            "(SELECT scene_id FROM world_locations "
            " WHERE world_locations.id = world_state.location_id), ?"
            ") WHERE scene_id IS NULL",
            (apartment_id,),
        )

    def _migrate_curiosity_seeds_to_cue_pool(
        self, conn: sqlite3.Connection,
    ) -> None:
        """v28 -> v29: move K9 seeds from ``memories`` into ``cue_pool``.

        The one journal-to-pool move worth doing, because a seed memory
        already records everything the pool wants to know: ``consumed_at``
        says whether the conversation reached it, the embedding is the
        subject vector consumption matching needs, and ``use_count``
        counts the times it was in the prompt without being taken. That is
        a real history, so importing it is preserving evidence rather than
        inventing it -- the opposite of what backfilling the rings would
        have been.

        The rows are deleted afterwards. Leaving them would mean a topic
        Aiko has not raised yet stayed retrievable as a plain memory, and
        RAG surfacing a seed as a fact she remembers is precisely the
        confusion that motivated the move.
        """
        try:
            rows = conn.execute(
                "SELECT id, content, salience, embedding, created_at, "
                "use_count, metadata FROM memories WHERE kind = ?",
                ("curiosity_seed",),
            ).fetchall()
        except sqlite3.OperationalError:
            return
        if not rows:
            return
        moved = 0
        for row in rows:
            try:
                metadata = json.loads(row[6]) if row[6] else {}
            except Exception:
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            subject = str(metadata.get("topic") or row[1] or "").strip()
            if not subject:
                continue
            consumed_at = metadata.get("consumed_at")
            state = "used" if consumed_at else "pending"
            payload = {
                "prompt_text": str(metadata.get("prompt_text") or ""),
                "why": str(metadata.get("why") or ""),
                "source": str(metadata.get("source") or "llm"),
                "generated_at": str(metadata.get("generated_at") or row[4]),
                "candidate_score": float(
                    metadata.get("candidate_score") or 0.0
                ),
                "migrated_from_memory_id": int(row[0]),
            }
            try:
                conn.execute(
                    "INSERT INTO cue_pool (user_id, cue_type, subject, text, "
                    "payload, state, surfaced_count, created_at, used_at, "
                    "used_evidence, embedding) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        _DEFAULT_USER_ID,
                        "curiosity_seed",
                        subject,
                        subject,
                        json.dumps(payload, ensure_ascii=False),
                        state,
                        int(row[5] or 0),
                        str(row[4] or _now_iso()),
                        str(consumed_at) if consumed_at else None,
                        "migrated/k9" if consumed_at else None,
                        row[3],
                    ),
                )
            except sqlite3.Error:
                continue
            moved += 1
        try:
            conn.execute(
                "DELETE FROM memories WHERE kind = ?", ("curiosity_seed",),
            )
        except sqlite3.Error:
            return
        log.info("migrated %d curiosity_seed memories into cue_pool", moved)

    # ── Phase-2/3/4 helper hooks (used by AffectStore et al.) ────────

    def _ensure_affect_state_schema(self) -> None:
        """No-op: the table is already created in ``_init_schema``.

        Exists so :class:`app.core.affect.affect_state.AffectStore` can call it
        defensively (the symbol is reserved for future field migrations
        without breaking the AffectStore API).
        """
        return None

    def _migrate_langchain_history(self) -> None:
        """One-time migration: import rows from LangChain's message_store table if it exists."""
        conn = self._get_conn()
        try:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
        except Exception:
            return
        if "message_store" not in tables:
            return
        already = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        if already > 0:
            return
        try:
            from app.llm.token_utils import estimate_tokens
            rows = conn.execute(
                "SELECT id, session_id, message FROM message_store ORDER BY id"
            ).fetchall()
            for _row_id, session_id, message_json in rows:
                try:
                    msg = json.loads(message_json) if isinstance(message_json, str) else {}
                except Exception:
                    continue
                msg_type = msg.get("type", "")
                content = ""
                data = msg.get("data", {})
                if isinstance(data, dict):
                    content = data.get("content", "")
                if not content:
                    continue
                role = "user" if msg_type == "human" else "assistant" if msg_type == "ai" else ""
                if not role:
                    continue
                token_count = estimate_tokens(content)
                conn.execute(
                    "INSERT INTO messages (session_id, role, content, token_count, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (session_id, role, content, token_count, _now_iso()),
                )
            conn.commit()
        except Exception:
            pass

    def _backfill_legacy_meta_tags(self) -> None:
        """One-shot pass: re-strip already-stored assistant messages.

        Older rows were saved with raw ``[[spoken]]``/``[[detail]]``/
        ``[[reaction:X]]``/``[[remember:...]]`` markers because the streaming
        strip had a partial-tag leak bug. Run the current stripper over them
        so they display clean on the next reload. Idempotent: rows that
        already strip to themselves are skipped.
        """
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT id, content FROM messages "
                "WHERE role = 'assistant' AND ("
                "  content LIKE '%[[spoken]]%'"
                "  OR content LIKE '%[[/spoken]]%'"
                "  OR content LIKE '%[[detail]]%'"
                "  OR content LIKE '%[[/detail]]%'"
                "  OR content LIKE '%[[reaction:%'"
                "  OR content LIKE '%[[remember:%'"
                ")"
            ).fetchall()
        except Exception:
            return
        if not rows:
            return
        try:
            from app.core.services.response_text_service import strip_all_meta_tags
            from app.core.session.session_text_utils import sanitize_assistant_text
            from app.llm.token_utils import estimate_tokens
        except Exception:
            return
        updated = 0
        for row_id, content in rows:
            stripped = strip_all_meta_tags(str(content or ""))
            cleaned = sanitize_assistant_text(stripped)
            if cleaned == content:
                continue
            try:
                conn.execute(
                    "UPDATE messages SET content = ?, token_count = ? WHERE id = ?",
                    (cleaned, estimate_tokens(cleaned), row_id),
                )
                updated += 1
            except Exception:
                continue
        if updated:
            conn.commit()

    # ── Messages ──

    def _notify_added_message(self, row: MessageRow) -> None:
        for listener in list(self._add_listeners):
            try:
                listener(row)
            except Exception:
                pass

    def deliver_due_reminder(
        self, user_id: str, session_id: str, now_iso: str, *, quiet: bool = False,
    ) -> MessageRow | None:
        """Persist one due notification and its fired state as a single transaction."""
        conn = self._get_conn()
        due_sql = (
            "SELECT id, text, source_session FROM reminders WHERE user_id=? AND due_at<=? "
            "AND fired_at IS NULL AND cancelled_at IS NULL ORDER BY due_at, id LIMIT 1"
        )
        params = (user_id, now_iso)
        # An idle poll can read the due index while another worker is writing.
        # A positive result is only a hint: cancellation or delivery can race us.
        if conn.execute(due_sql, params).fetchone() is None:
            return None
        conn.execute("BEGIN IMMEDIATE")
        try:
            due = conn.execute(due_sql, params).fetchone()
            if due is None:
                conn.commit()
                return None
            reminder_id, text, origin = due
            content = f"Reminder: {text}"
            if origin and origin != session_id:
                if origin.startswith(f"{user_id}:") and conn.execute(
                    "SELECT 1 FROM messages WHERE session_id=? LIMIT 1", (origin,),
                ).fetchone():
                    session_id = origin
                else:
                    content += " (Original chat unavailable.)"
            role = "system" if quiet else "assistant"
            cursor = conn.execute(
                "INSERT INTO messages (session_id, role, content, token_count, created_at, "
                "dialogue_act) VALUES (?, ?, ?, 0, ?, 'reminder')",
                (session_id, role, content, now_iso),
            )
            conn.execute(
                "UPDATE reminders SET fired_at=?, message_id=? WHERE id=? AND user_id=?",
                (now_iso, cursor.lastrowid, reminder_id, user_id),
            )
            if quiet:
                conn.execute("INSERT INTO reminder_waiting VALUES (?)", (reminder_id,))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        row = MessageRow(
            id=int(cursor.lastrowid), session_id=session_id, role=role,
            content=content, token_count=0, created_at=now_iso, dialogue_act="reminder",
        )
        self._notify_added_message(row)
        return row

    def update_message_gestures(
        self, message_id: int, gestures_json: str | None,
    ) -> bool:
        """Set the K31 ``gestures`` JSON column for a message row.

        ``gestures_json`` may be ``None`` to clear the column.
        Returns True if a row was updated, False if the id is missing
        or non-positive.
        """
        if message_id <= 0:
            return False
        conn = self._get_conn()
        cursor = conn.execute(
            "UPDATE messages SET gestures = ?, "
            "reactions = CASE WHEN gestures IS ? THEN reactions END WHERE id = ?",
            (gestures_json, gestures_json, int(message_id)),
        )
        conn.commit()
        return bool(cursor.rowcount)

    def update_message_reactions(
        self, message_id: int, reactions_json: str | None, *, expected: MessageRow | None = None,
    ) -> bool:
        """Set the K32 ``reactions`` JSON column for a message row.

        ``reactions_json`` may be ``None`` to clear the column.
        Returns True if a row was updated, False otherwise.
        """
        if message_id <= 0:
            return False
        conn = self._get_conn()
        sql = "UPDATE messages SET reactions = ? WHERE id = ?"
        args = [reactions_json, int(message_id)]
        if expected is not None:
            sql += " AND session_id = ? AND role = ? AND content = ? AND gestures IS ?"
            sql += " AND reactions IS ?"
            args.extend((expected.session_id, expected.role, expected.content,
                         expected.gestures, expected.reactions))
        cursor = conn.execute(sql, args)
        conn.commit()
        return bool(cursor.rowcount)

    def reacted_replies(self, session_id: str, *, limit: int = 32) -> list[MessageRow]:
        """Latest reacted replies in message order. Click times are unknown."""
        rows = self.execute_fetchall(
            "SELECT id, session_id, role, content, token_count, created_at, arc, "
            "dialogue_act, gestures, reactions FROM messages "
            "WHERE session_id = ? AND role = 'assistant' AND reactions IS NOT NULL "
            "ORDER BY id DESC LIMIT ?", (session_id, limit),
        )
        return [MessageRow(*row) for row in rows]

    def get_message_row(self, message_id: int) -> MessageRow | None:
        """Return one full :class:`MessageRow` by id, or ``None``."""
        if message_id <= 0:
            return None
        conn = self._get_conn()
        row = conn.execute(
            "SELECT id, session_id, role, content, token_count, "
            "       created_at, arc, dialogue_act, gestures, reactions, attachments "
            "FROM messages WHERE id = ?",
            (int(message_id),),
        ).fetchone()
        if row is None:
            return None
        return MessageRow(*row)

    def get_latest_user_message_id(self, session_id: str) -> int | None:
        row = self._get_conn().execute(
            "SELECT id FROM messages WHERE session_id = ? AND role = 'user' "
            "ORDER BY id DESC LIMIT 1", (session_id,),
        ).fetchone()
        return int(row[0]) if row else None

    def get_message_ids_after(self, session_id: str, after_id: int) -> list[int]:
        return [int(row[0]) for row in self._get_conn().execute(
            "SELECT id FROM messages WHERE session_id = ? AND id > ? ORDER BY id",
            (session_id, after_id),
        ).fetchall()]

    def get_existing_message_ids(self, message_ids: Iterable[int]) -> set[int]:
        ids = list(dict.fromkeys(int(mid) for mid in message_ids))
        if not ids:
            return set()
        placeholders = ",".join("?" for _ in ids)
        return {int(row[0]) for row in self._get_conn().execute(
            f"SELECT id FROM messages WHERE id IN ({placeholders})", ids,
        ).fetchall()}

    def delete_message_rows(
        self, session_id: str, message_ids: Iterable[int], *,
        edit: tuple[MessageRow, str] | None = None,
    ) -> list[int]:
        """Delete selected rows and invalidate summaries that may quote them."""
        conn = self._get_conn()
        deleted: list[int] = []
        with conn:
            if edit is not None:
                from app.llm.token_utils import estimate_tokens

                original, content = edit
                cursor = conn.execute(
                    "UPDATE messages SET content = ?, token_count = ? "
                    "WHERE session_id = ? AND id = ? AND content = ? AND role = 'user' "
                    "AND id = (SELECT MAX(id) FROM messages "
                    "WHERE session_id = ? AND role = 'user')",
                    (content, estimate_tokens(content), session_id, original.id,
                     original.content, session_id),
                )
                if not cursor.rowcount:
                    raise ValueError("The user message changed before the edit could be saved.")
            for mid in dict.fromkeys(int(mid) for mid in message_ids):
                cursor = conn.execute(
                    "DELETE FROM messages WHERE session_id = ? AND id = ?", (session_id, mid),
                )
                if cursor.rowcount:
                    deleted.append(mid)
            if deleted or edit is not None:
                self._bump_history_edit_revision(session_id)
                conn.execute("DELETE FROM session_summaries WHERE session_id = ?", (session_id,))
                conn.execute("DELETE FROM thread_notes WHERE session_id = ?", (session_id,))
        return deleted

    def get_history_edit_revision(self, session_id: str) -> int:
        return int(self.kv_get(f"history.edit_revision:{session_id}") or "0")

    def _bump_history_edit_revision(self, session_id: str) -> None:
        self._get_conn().execute(
            "INSERT INTO kv_meta (key, value, updated_at) VALUES (?, '1', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = CAST(kv_meta.value AS INTEGER) + 1, "
            "updated_at = excluded.updated_at",
            (f"history.edit_revision:{session_id}", _now_iso()),
        )

    def update_message_content(
        self,
        message_id: int,
        content: str,
        *,
        token_count: int | None = None,
    ) -> bool:
        """Replace the ``content`` (and optionally ``token_count``) of an
        existing message row.

        Used by the voice-merge flow in ``SessionController``: when phrase B
        is detected as a continuation of phrase A while the in-flight LLM
        turn hasn't reached TTS yet, we merge the texts into the existing
        ``role="user"`` row instead of inserting a second one. Persisting
        the row update before the merged turn re-runs keeps the chat
        history a single coherent user message.

        Returns True if a row was updated, False if no row matched the id.
        """
        if message_id <= 0:
            return False
        from app.llm.token_utils import estimate_tokens

        cleaned = str(content or "")
        conn = self._get_conn()
        tokens = estimate_tokens(cleaned) if token_count is None else int(token_count)
        cursor = conn.execute(
            "UPDATE messages SET content = ?, token_count = ?, "
            "reactions = CASE WHEN content = ? THEN reactions END WHERE id = ?",
            (cleaned, tokens, cleaned, int(message_id)),
        )
        conn.commit()
        return bool(cursor.rowcount)

    def update_message_arc(self, message_id: int, arc: str | None) -> bool:
        """Set the conversation-arc tag for a message row.

        Used by the H1 self-tag pipeline (Aiko's ``[[arc:X]]`` emission)
        and the opportunistic per-turn arc stamping. ``arc`` may be
        ``None`` to clear the column.
        """
        if message_id <= 0:
            return False
        conn = self._get_conn()
        cursor = conn.execute(
            "UPDATE messages SET arc = ? WHERE id = ?",
            (arc if arc is None else str(arc), int(message_id)),
        )
        conn.commit()
        return bool(cursor.rowcount)

    def get_message_signals(
        self, message_ids: Iterable[int]
    ) -> dict[int, tuple[str | None, str | None]]:
        """Return ``{id: (arc, dialogue_act)}`` for the given message ids.

        Used by the RAG retriever to apply the H1 + K4 alignment boost
        (cap ``+0.05``) without an extra row-by-row SQL roundtrip. Ids
        that don't resolve are simply absent from the returned dict;
        callers fall back to ``(None, None)`` per missing key.
        """
        ids = [int(mid) for mid in message_ids if mid is not None and int(mid) > 0]
        if not ids:
            return {}
        unique_ids = list(dict.fromkeys(ids))
        placeholders = ",".join("?" for _ in unique_ids)
        conn = self._get_conn()
        try:
            rows = conn.execute(
                f"SELECT id, arc, dialogue_act FROM messages WHERE id IN ({placeholders})",
                unique_ids,
            ).fetchall()
        except sqlite3.OperationalError:
            return {}
        return {int(r[0]): (r[1], r[2]) for r in rows}

    def has_assistant_message_between(
        self, session_id: str, after_id: int, before_id: int,
    ) -> bool:
        """Is there an assistant reply strictly between two message ids?

        Used by the L37 ledger to check that a carried
        ``assistant_message_id`` really is the reply the current
        engagement label describes. K14 measures latency from the last
        assistant message before the current user message, so a *later*
        reply sitting in the gap means a turn's post-turn pass was skipped
        and the carry is a turn stale. Returning ``True`` there makes the
        ledger decline to settle rather than attribute the reaction to the
        wrong reply.
        """
        after, before = int(after_id), int(before_id)
        if after <= 0 or before <= after:
            return False
        conn = self._get_conn()
        try:
            row = conn.execute(
                "SELECT 1 FROM messages "
                "WHERE session_id = ? AND role = 'assistant' "
                "  AND id > ? AND id < ? LIMIT 1",
                (str(session_id), after, before),
            ).fetchone()
        except sqlite3.OperationalError:
            return False
        return row is not None

    def messages_in_range(
        self,
        start_iso: str,
        end_iso: str,
        *,
        limit: int = 8,
        exclude_session_id: str | None = None,
        user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return messages whose ``created_at`` falls in ``[start_iso, end_iso]``.

        K-time2 direct time-window recall: when a query names a clearly
        retrospective window ("what did we say yesterday?") the semantic
        top-N can miss the actual lines. This is the verbatim fallback —
        a bounded backwards range scan over ``idx_messages_created``
        (``created_at, id``, added by P41; the older role- and
        session-leading indexes can't serve a bare ``created_at`` filter,
        so this used to full-scan) returning the most recent ``limit``
        rows in the window, newest first. ``exclude_session_id`` drops the
        live session (already in the recent-window context).
        ``user_id`` limits the scan to that user's original dialogue.

        Bounds are inclusive ISO-8601 strings; comparison is lexicographic,
        which is monotonic for the ``+00:00``-suffixed UTC timestamps
        :func:`_now_iso` writes. Callers may pass widened bounds and
        re-filter precisely (the retriever does, via ``TimeWindow.contains``)
        so a stray tz-format difference can't drop a correct row.

        Returns plain dicts shaped for :meth:`MessageRecord.from_row`.
        """
        if limit <= 0 or not start_iso or not end_iso:
            return []
        conn = self._get_conn()
        sql = (
            "SELECT id, session_id, role, content, created_at "
            "FROM messages WHERE created_at >= ? AND created_at <= ?"
        )
        params: list[Any] = [start_iso, end_iso]
        if user_id is not None:
            sql += " AND substr(session_id, 1, instr(session_id, ':') - 1) = ?"
            sql += " AND role IN ('user', 'assistant')"
            params.append(user_id)
        if exclude_session_id:
            sql += " AND session_id != ?"
            params.append(exclude_session_id)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(int(limit))
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            return []
        return [
            {
                "id": f"{r[1]}:{r[0]}",
                "session_id": r[1],
                "message_id": int(r[0]),
                "role": r[2],
                "content": r[3],
                "created_at": r[4],
            }
            for r in rows
        ]

    def update_message_dialogue_act(
        self, message_id: int, dialogue_act: str | None
    ) -> bool:
        """Set the user-side dialogue-act tag for a message row.

        Used by the K4 ``DialogueActTagger`` -- regex hot path writes the
        column inline; the LLM cold-path upgrade calls this again to
        replace the value if it disagrees with the regex.
        """
        if message_id <= 0:
            return False
        conn = self._get_conn()
        cursor = conn.execute(
            "UPDATE messages SET dialogue_act = ? WHERE id = ?",
            (dialogue_act if dialogue_act is None else str(dialogue_act), int(message_id)),
        )
        conn.commit()
        return bool(cursor.rowcount)

    def get_messages(
        self,
        session_id: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[MessageRow]:
        """Return messages for a session, ordered by id (oldest first).

        *limit* — return at most this many rows (taken from the end, i.e. most recent).
        *offset* — skip the first *offset* rows (oldest), then return the rest (or *limit* of them).
        When both are given, *offset* rows are skipped first, then *limit* rows are taken
        from the beginning of the remaining set.
        """
        conn = self._get_conn()
        select = (
            "SELECT id, session_id, role, content, token_count, created_at, "
            "       arc, dialogue_act, gestures, reactions, attachments, "
            "(SELECT send_id FROM chat_send_receipts WHERE message_id=messages.id) "
            "FROM messages WHERE session_id = ?"
        )
        if offset is not None and limit:
            rows = conn.execute(
                f"{select} ORDER BY id LIMIT ? OFFSET ?",
                (session_id, limit, offset),
            ).fetchall()
        elif offset:
            rows = conn.execute(
                f"{select} ORDER BY id LIMIT -1 OFFSET ?",
                (session_id, offset),
            ).fetchall()
        elif limit:
            rows = conn.execute(
                f"{select} ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
            rows.reverse()
        else:
            rows = conn.execute(
                f"{select} ORDER BY id",
                (session_id,),
            ).fetchall()
        return [MessageRow(*r) for r in rows]

    def get_messages_before(
        self,
        session_id: str,
        *,
        before_id: int,
        limit: int,
    ) -> list[MessageRow]:
        """Return up to *limit* messages immediately older than *before_id*.

        Keyset ("load older") pagination for the chat UI: rows with
        ``id < before_id`` are taken from the newest end of that range and
        returned oldest-first, so the caller can prepend them to the
        transcript. Overlap-free and stable under concurrent inserts
        (unlike OFFSET), since it anchors on a real row id rather than a
        positional offset.
        """
        if limit <= 0:
            return []
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT id, session_id, role, content, token_count, created_at, "
            "       arc, dialogue_act, gestures, reactions, attachments, "
            "(SELECT send_id FROM chat_send_receipts WHERE message_id=messages.id) "
            "FROM messages WHERE session_id = ? AND id < ? "
            "ORDER BY id DESC LIMIT ?",
            (session_id, int(before_id), int(limit)),
        ).fetchall()
        rows.reverse()
        return [MessageRow(*r) for r in rows]

    def get_messages_after(
        self,
        session_id: str,
        *,
        after_id: int,
        limit: int,
    ) -> list[MessageRow]:
        """Return up to *limit* messages newer than *after_id*, oldest first.

        The mirror of :meth:`get_messages_before`, and the reader a worker
        holding a watermark wants. Note which end of the range the limit
        cuts: this takes the *oldest* rows after the watermark, not the
        newest. That is deliberate, and it is the difference between a
        backlog that drains and a backlog that is skipped. A worker that
        fell behind -- disabled for a week, or repeatedly failing -- has
        more unmined rows than it can chew in one pass, and taking the
        newest ``limit`` of them would advance the watermark past the
        middle, silently abandoning everything it stepped over. Taking the
        oldest means each pass consumes its front and the watermark walks
        forward without gaps.
        """
        if limit <= 0:
            return []
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT id, session_id, role, content, token_count, created_at, "
            "       arc, dialogue_act, gestures, reactions, attachments, "
            "(SELECT send_id FROM chat_send_receipts WHERE message_id=messages.id) "
            "FROM messages WHERE session_id = ? AND id > ? "
            "ORDER BY id LIMIT ?",
            (session_id, int(after_id), int(limit)),
        ).fetchall()
        return [MessageRow(*r) for r in rows]

    def get_message_count(self, session_id: str) -> int:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id = ?", (session_id,)
        ).fetchone()
        return row[0] if row else 0

    def iter_message_backfill_pages(self, *, page_size: int) -> Iterator[list[MessageRow]]:
        """Read startup index candidates in id order, with no read held between pages."""
        page_size = max(1, page_size)
        conn = self._get_conn()
        end_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM messages").fetchone()[0]
        after_id = 0
        while after_id < end_id:
            rows = conn.execute(
                "SELECT id, session_id, role, content, token_count, created_at, "
                "       arc, dialogue_act, gestures, reactions, attachments "
                "FROM messages WHERE id > ? AND id <= ? ORDER BY id LIMIT ?",
                (after_id, end_id, page_size),
            ).fetchall()
            if not rows:
                break
            after_id = rows[-1][0]
            yield [MessageRow(*r) for r in rows]

    def count_messages_since(
        self, session_id: str, since: datetime | None,
    ) -> int:
        """How many messages landed in ``session_id`` after ``since``.

        The demand-probe primitive for the workers that re-mine the
        recent transcript every interval (belief, promise,
        memory-consolidation): "has anything new arrived to mine" is a
        counting question, and answering it in SQLite is far cheaper
        than pulling the rows out to count them in Python. ``since is
        None`` means the worker has never run, so everything counts.
        """
        conn = self._get_conn()
        if since is None:
            return self.get_message_count(session_id)
        row = conn.execute(
            "SELECT COUNT(*) FROM messages "
            "WHERE session_id = ? AND created_at >= ?",
            (session_id, since.astimezone(timezone.utc).isoformat()),
        ).fetchone()
        return row[0] if row else 0

    def clear_messages(self, session_id: str, *, full_reset: bool = False) -> int:
        """Delete all messages and summaries for a session. Returns deleted count.

        ``full_reset`` is accepted for backward-compat but no longer has a
        distinct effect now that personality_notes / recent_topics tables are
        gone. Long-term memories are cross-session and untouched here.
        """
        from app.core.infra.conversation_erasure import delete_transcript

        count, _ = delete_transcript(self, session_id)
        return count

    # ── Summaries ──

    def get_latest_summary(self, session_id: str) -> SummaryRow | None:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT session_id, summary, summary_tokens, messages_summarized, updated_at "
            "FROM session_summaries WHERE session_id = ? ORDER BY updated_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        return SummaryRow(*row) if row else None

    def get_history_head(self, session_id: str) -> tuple[int, int, str]:
        """Cheap invalidation signature for the prompt slice cache (P3).

        Returns ``(max_message_id, message_count, summary_signature)`` using
        two scalar aggregate queries instead of materialising the recent
        message window + the full summary row. The slice cache compares this
        tuple on every turn; only when it moves does ``assemble_with_budget``
        fall back to the full ``get_messages`` + ``get_latest_summary``
        validation.

        ``summary_signature`` is ``"<updated_at>:<messages_summarized>"`` for
        the latest *non-empty* summary (mirroring the guard in
        ``assemble_with_budget``), or ``""`` when no summary filters history.
        Conservative by construction: any new/deleted message moves
        ``max_id``/``count`` and any summary rewrite moves ``updated_at``, so
        a match can never serve stale slices.
        """
        conn = self._get_conn()
        row = conn.execute(
            "SELECT COALESCE(MAX(id), 0), COUNT(*) FROM messages WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        max_id = int(row[0]) if row else 0
        count = int(row[1]) if row else 0
        srow = conn.execute(
            "SELECT updated_at, messages_summarized, LENGTH(TRIM(summary)) "
            "FROM session_summaries WHERE session_id = ? "
            "ORDER BY updated_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        summary_sig = ""
        if srow and srow[2] and int(srow[2]) > 0:
            summary_sig = f"{srow[0]}:{int(srow[1])}"
        return max_id, count, summary_sig

    def save_summary(
        self,
        session_id: str,
        summary: str,
        summary_tokens: int,
        messages_summarized: int,
        *,
        keep_latest: int = 3,
        expected_history_revision: int | None = None,
    ) -> bool:
        conn = self._get_conn()
        cursor = conn.execute(
            "INSERT INTO session_summaries (session_id, summary, "
            "summary_tokens, messages_summarized, updated_at) "
            "SELECT ?, ?, ?, ?, ? WHERE ? IS NULL OR COALESCE("
            "(SELECT CAST(value AS INTEGER) FROM kv_meta WHERE key = ?), 0) = ?",
            (
                session_id, summary, summary_tokens, messages_summarized, _now_iso(),
                expected_history_revision, f"history.edit_revision:{session_id}",
                expected_history_revision,
            ),
        )
        if not cursor.rowcount:
            conn.commit()
            return False
        if keep_latest and keep_latest > 0:
            conn.execute(
                "DELETE FROM session_summaries WHERE session_id = ? AND id NOT IN "
                "(SELECT id FROM session_summaries WHERE session_id = ? "
                "ORDER BY updated_at DESC LIMIT ?)",
                (session_id, session_id, keep_latest),
            )
        conn.commit()
        return True

    # ── K21 fresh-eyes thread notes ──

    def get_thread_note(self, session_id: str) -> ThreadNoteRow | None:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT session_id, title, note, messages_at, updated_at "
            "FROM thread_notes WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return ThreadNoteRow(*row) if row else None

    def latest_other_session(
        self, session_id: str, *, user_id: str,
    ) -> tuple[str, str] | None:
        """Return the active owner's latest eligible previous conversation."""
        owner, _, key = session_id.partition(":")
        if not user_id or owner != user_id or not key or session_id.endswith(":noremember"):
            return None
        conn = self._get_conn()
        row = conn.execute(
            "SELECT session_id, MAX(created_at) AS last_at FROM messages "
            f"WHERE {OWNER_SQL} AND session_id != ? AND session_id != ? "
            "AND substr(session_id, -11) != ':noremember' AND role IN ('user', 'assistant') "
            "GROUP BY session_id ORDER BY last_at DESC, session_id LIMIT 1",
            (user_id, session_id, f"{user_id}:"),
        ).fetchone()
        if not row or not row[0] or not row[1]:
            return None
        return str(row[0]), str(row[1])

    def save_thread_note(
        self,
        session_id: str,
        title: str,
        note: str,
        messages_at: int,
        *,
        expected_history_revision: int | None = None,
    ) -> bool:
        """Upsert the latest fresh-eyes note for a session."""
        conn = self._get_conn()
        cursor = conn.execute(
            "INSERT INTO thread_notes (session_id, title, note, messages_at, updated_at) "
            "SELECT ?, ?, ?, ?, ? WHERE ? IS NULL OR COALESCE("
            "(SELECT CAST(value AS INTEGER) FROM kv_meta WHERE key = ?), 0) = ? "
            "ON CONFLICT(session_id) DO UPDATE SET "
            "title = excluded.title, note = excluded.note, "
            "messages_at = excluded.messages_at, updated_at = excluded.updated_at",
            (
                session_id, title, note, int(messages_at), _now_iso(),
                expected_history_revision, f"history.edit_revision:{session_id}",
                expected_history_revision,
            ),
        )
        conn.commit()
        return bool(cursor.rowcount)

    # ── Session management ──

    def list_sessions(self) -> list[dict[str, Any]]:
        """Return all distinct sessions with message count, last activity,
        and a human-readable ``title``.

        ``title`` (K21) prefers the fresh-eyes thread-note title; when no
        note exists yet (new / short threads) it falls back to a snippet
        of the first user message. Empty string when neither is
        available so the frontend can fall back to the short id.
        """
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT m.session_id, COUNT(*) AS msg_count, MAX(m.created_at) AS last_at, "
            "tn.title AS thread_title, "
            "(SELECT content FROM messages WHERE session_id = m.session_id "
            "AND role = 'user' ORDER BY id LIMIT 1) AS first_user "
            "FROM messages m "
            "LEFT JOIN thread_notes tn ON tn.session_id = m.session_id "
            "GROUP BY m.session_id ORDER BY last_at DESC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            thread_title = (r[3] or "").strip()
            title = thread_title or _snippet(r[4], max_chars=80)
            out.append({
                "session_id": r[0],
                "message_count": r[1],
                "last_activity": r[2],
                "title": title,
            })
        return out

    def delete_session(self, session_id: str) -> None:
        """Remove all messages and summaries for a session."""
        self.clear_messages(session_id, full_reset=True)

    def export_session(self, session_id: str) -> list[dict[str, str]]:
        """Export a session's messages as a list of dicts."""
        msgs = self.get_messages(session_id)
        return [
            {"role": m.role, "content": m.content, "created_at": m.created_at}
            for m in msgs
        ]
