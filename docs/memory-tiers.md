# Memory tiers, revival drift, and the IdleWorker framework

*Schema v8 (May 2026). Ships E1 + E2 + G1 from the personality backlog
in a single migration.*

The long-term memory store was a flat pool: a half-baked observation
from yesterday sat next to a year-old relationship anchor, and
`decay()` / `prune()` treated them with the same coarse
`salience + use_count` heuristic. Schema v8 splits writes into three
tiers, makes decay proportional to elapsed wall-clock time, and
rewards memories Aiko actually cites with persistent salience drift.

This document covers the runtime model, the configuration knobs, and
the producer rules every new worker should follow.

The [5 November producer audit](../backlog/reviews/memory-producer-audit-2026-11-05.md) reviews the
current source/time/subject contracts and remaining gaps across writers and
rewriters. A tier describes retention and retrieval; long-term storage alone
does not establish that a memory is verified or suitable evidence for a personal
concept. The original rollout description below must be read with that distinction.

## TL;DR

- Every memory row has a `tier` in
  `{scratchpad, long_term, archive}` and a `revival_score` in `[0, 1]`.
- New auto-extracted observations land in **scratchpad**. They decay
  fast and either get **promoted** to `long_term` (use_count + age,
  or revival_score) or **deleted** after `scratchpad_ttl_days`.
- Promises, catchphrases, shared moments, manual edits, relationship
  pulses and milestones go straight to **long_term**. Aiko can also
  choose up to two private notes in an ordinary reply. The writer checks
  quoted evidence against the speaker. Admitted self notes and literal
  user testimony can enter **long_term**. Other user notes start in
  **scratchpad**, including paraphrases with an exact supporting quote.
- Stale `long_term` rows demote to **archive** after
  `archive_demote_idle_days` of silence (and `revival_score < 0.05`).
  Archive decays at 0 — the past is allowed to be cold.
- Decay is **wall-clock-driven**: `MemoryStore.decay` reads the
  persisted anchor `memory.last_decay_run_at` from `kv_meta`,
  computes elapsed days (clamped by `decay_max_catchup_days`), and
  applies proportional decay + a revival rebate. Running once an
  hour applies 1/24 of a day's worth.
- Decay + promotion run through a shared **`IdleWorkerScheduler`**
  that fires during quiet windows (no Live mode, no recent user
  activity). Future workers (F1 fact-checker, G2 schedule learner,
  G3 curiosity) plug into the same scheduler.

## What the two conversation writers keep

When a regular chat reply consists entirely of one or two private
notebook tags, Aiko can try once to put her reply into words. The retry
gets no notebook text and repeats no tools. Only a successfully delivered
reply lets the original notes undergo the normal speaker and source checks.
A second silent attempt writes nothing.

A legacy user tag without a quotation may acquire a verified source when
a collector duplicate supplies the exact first-person preference from
its original input window. The note keeps its identity, confidence and
inferred status. A narrower or conflicting source stays separate. This
doesn't delete or verify the older unquoted note.

When a full prompt with at least eight new messages has room, the collector makes
a final selection within its existing call. It looks for changes and
milestones across the window. Several actions in the same scene alone
don't establish a pattern. Compact prompts keep their smaller budget.
Both writers check for a claimed motive or preference supported only by
simple descriptions of past actions. A first achievement alone doesn't
establish how someone felt about it. If a proposed account drops an
explicit first or its "since" qualification, the original statement
can be rechecked as an event. If the collector mislabels a standalone
explicit correction as "stated" or "explicit correction", only the
complete user statement can be rechecked as a report. The proposed
paraphrase, facets and supersession are discarded.
When a proposed explanation adds a cause to a short, fully cited
recurring observation, the collector can keep the observation in the
speaker's words without the explanation.

A short report of how a particular interaction felt can be recorded
as an episode with the speaker and Aiko named explicitly. The original
quote remains the evidence. This doesn't prescribe another gesture.

For short requests, [source review](../app/core/memory/request_wording.py)
can keep the request in the speaker's words if a proposed note turned
it into a commitment. Attributed quotes alone cannot establish the
messenger's own preference in the supported reporting forms.

A shared trial alone doesn't establish either person's taste. A cited
self preference can preserve Aiko's own stated choice instead, with
its scope and without turning that choice into a general preference.

For a single short scoped request, either writer can keep the same
attributed wording even when the paraphrase starts with the activity.
Existing duplicate handling can then keep independent
observations without losing a changed "unless" or "except" clause.
If the collector mixes speakers while recording a request and suggested
response, it can recover the full cited request and an explicitly cited
answer in the same person's words. Aiko's suggestion alone can't
establish an agreement or supply the other person's evidence.

For short, direct attachment reports, the source spans distinguish who
acted, the item, what it was attached to and the owner of each. Recall
resolves the two possessives independently from the speaker's perspective.
Missing owners stay unknown. A changed target or owner blocks a merge.

A fully cited first-person plan for tomorrow can use the source's local
calendar day, with day precision. "Later" supplies no date. Recall keeps
the intended day separate from the conversation date and leaves completion
open. A standalone general preference can survive alongside a dated action
when the collector cites the preference itself.
When a short weekday plan includes what someone is looking forward to,
the collector can retain the complete account with that date. This keeps
the anticipated part distinct from a standing taste or an actual outcome.

A short, fully cited conditional group plan can retain the speaker's
words, while a tentative suggestion is a record of the idea. The promise
ledger excludes unresolved conditions even in the sentence surrounding
a shorter quote. Forward curiosity can ask whether a prerequisite was
met. A reminder still requires its own tool call.

When a standalone explicit deadline or venue correction matches an
existing source-backed claim shown to the collector, the replacement
takes priority in its normal batch. Only a successful write can retire
the matching earlier note. Pinned memories and other owners stay outside
this path. Ordinary retrieval checks cited claims and notebook entries
against their current messages, so an edited quote cannot resurface by
similarity alone.

## Tiers in detail

| Tier | Decay/day (default) | RAG offset | Cap (default) | Notes |
|------|---------------------|------------|---------------|-------|
| `scratchpad` | `0.05` | `-0.02` | none | Probationary lane. Speculative LLM observations land here. |
| `long_term` | `0.02` | `0.0` | none (`memory.max_memories`) | Verified anchors live here. Pinned rows are coerced here. |
| `archive` | `0.0` | `-0.03` | none | Cold history. Surfaces only on strong cosine matches. |

All three caps default to `0`, which means the tier is never
evicted from. `prune()` deletes rows rather than demoting them, so
a cap forgets rather than tidies; set one only if you want that.
The cost of an unbounded corpus is the in-memory mirror's size and
load time, not query time — see
[P30](../backlog/personality/perf.md#p30-raise--disable-the-memorymax_memories-cap)
for the measured curve.

The RAG offset is a small additive nudge applied in
[`rag_retriever.py`](../app/core/rag/rag_retriever.py) (`_MEMORY_TIER_OFFSET`)
so verified anchors win ties against speculative scratchpad siblings,
and archive rows need a stronger match to break out.

In Settings → Memory, the kind filter uses everyday labels. Expand Memory details for the stored kind, when it was written and when it was last used. Open source message reads the cited chat row. Archive lowers recall priority and keeps the entry. Forget asks for confirmation and offers eight seconds to undo before deletion. Leaving the Memory panel during that interval cancels the pending deletion.

### Returning to an earlier activity

An archived personal observation can also become a long-arc callback when a
conversation returns to an activity. The callback search compares the strongest
active personal memory for the turn with the archived note's closest active
neighbor among the same search hits. If they agree and both similarities clear
the callback threshold, the archived note can qualify at the ordinary recall
threshold. It still has to meet the long-arc age floor. This uses the existing
query embedding and stored memory vectors.

Aiko can use the note as past experience or follow the present story without
mentioning it. Offering it uses the usual callback cooldown and session cap.
A released archive cue must qualify again for the new turn and its saved source
revision must still be current. The archive tier itself does not change.

### Asking about an uncertain detail

When a conversation returns to a practical project, the long-arc callback can
offer Aiko one question about a detail that would help with it. For example, if
someone wants to match an old binding, Aiko can ask which thread they used.
The candidate must be a personal, unpinned memory with confidence below 0.5
and salience of at least 0.65. The initial scope covers a single choice or
action on a named project. Sensitive contexts and details already answered in
the original message are excluded. The usual callback age, cooldown and
session limits apply. Aiko decides whether to ask or follow the conversation.

An asked question is linked to the exact memory revision and assistant message.
A clear answer on the next turn can confirm or replace the detail in that
record. A short answer such as “yes” needs evidence that the question reached
the person. A complete answer can identify the action and project itself.
Both “waxed cotton, not linen” and “not linen, it was waxed cotton” replace the
named part of the detail. “Not linen, it was something else” leaves the
replacement open. The rejected material must
match the one Aiko asked about. If the person later names the unresolved project,
recall keeps a neighboring project's material with its own project. Comparing
the projects or asking for ideas still makes both records available.
If the person corrects themselves mid-answer, two clear descriptions of the
same kind of item can identify the final choice. The complete answer stays
with the record. A tentative replacement or a switch to another project
leaves the detail open. On the very next reply to Aiko's question, a phrase
like “I meant maybe blue paper” can guide her acknowledgment. Aiko can name
blue paper as a possibility in her own words. A definite correction gets
the ordinary reply. This guidance uses the adjacent messages already in
context and adds no recall or model call.
The updated record retains the question, answer and prior wording. If the
person is unsure, describes a similar project, or moves on, the detail stays
open. The callback remembers that Aiko already asked, including across sessions.

### Promotion / demotion rules

Run by `MemoryPromotionWorker`
(`app/core/memory/memory_promotion_worker.py`), default cadence is hourly
(configurable via `memory.promotion_worker_interval_seconds`).

- **Promote scratchpad → long_term** when either
  - `age_days ≥ memory.scratchpad_promote_min_age_days (default 7)`
    AND `use_count ≥ memory.scratchpad_promote_min_use_count (3)`, OR
  - `revival_score ≥ memory.scratchpad_promote_min_revival (0.3)`.
- **Delete scratchpad** when
  `age_days ≥ memory.scratchpad_ttl_days (14)` AND `use_count == 0` AND
  `revival_score < memory.scratchpad_ttl_min_revival (0.10)`.
  This was an exact `revival_score == 0` test until F12 gave revival a
  semantic fallback; see [Revival drift](#revival-drift-e2) for why a
  threshold became load-bearing.
- **Demote long_term → archive** when the row is **not pinned**,
  `revival_score < 0.05`, AND
  `idle_days ≥ memory.archive_demote_idle_days (180)`. Idle is measured
  from `last_used_at` (falling back to `created_at`).
- **Coerce pinned rows back to `long_term`.** Defense in depth — the
  store also does this on `set_pinned`, `add`, `update`. Pinning is the
  user's "always keep this" signal; pinned rows must never sit in
  scratchpad or archive.

After each sweep the worker calls `MemoryStore.prune()` so any tier
that grew past its cap during promotion is trimmed back.

## Revival drift (E2)

`revival_score` is a tiny per-row counter that tracks how often Aiko
actually cited the memory in her reply.

- After every turn, `SessionController._mark_revived_memories` reads
  the surfaced-IDs snapshot off the `RagRetriever` and asks
  [`app/core/memory/echo_detector.py`](../app/core/memory/echo_detector.py)
  whether the reply used each surfaced memory. Two verdicts, two bumps,
  both clamped to `[0, 1]`:
  - **lexical** — the reply shares at least
    `memory.revival_min_word_overlap (3)` content words (4-char minimum,
    stopwords dropped) with the memory. Aiko quoted or closely restated
    it; earns the full `memory.revival_per_hit (0.15)`.
  - **semantic** (F12) — no shared words, but cosine between the reply
    and the stored memory clears
    `memory.semantic_revival_min_cosine (0.62)`. Earns the smaller
    `memory.semantic_revival_per_hit (0.05)`.

  The discount is not timidity. A surfaced memory is one of the top-k
  *nearest* to the turn and the reply is about that same turn, so a high
  cosine is close to guaranteed and partly measures "was on topic"
  rather than "she used it". Full credit would have made almost every
  scratchpad row clear the old `revival_score == 0` TTL test and become
  effectively immortal — which is why that test is now a threshold. The
  same detector decides the L37 ledger's `echoed` column, so the memory
  layer and the ledger cannot disagree about what an echo is, and the
  ledger records the cosine of every comparison (misses included) so the
  floor can be re-derived from real data rather than left at a guess.
- On every decay tick (per-tier), `MemoryStore.decay` applies a
  rebate before the decay step:
  `salience += revival_coefficient * elapsed_days * revival_score`.
  Then `salience -= rate * elapsed_days`. The clamp is `[0, 1]`.
- `revival_score` itself decays at `revival_decay_per_day (0.02)` so
  a one-time spike fades without permanently locking in the rebate.

Net effect: memories that Aiko keeps citing drift toward
`salience = 1.0` and behave like soft pins; memories with zero revival
across a long window decay faster than the baseline. The promotion
worker also reads `revival_score ≥ 0.3` as an early-promotion signal,
so a freshly-cited scratchpad row escapes the probationary lane on the
next sweep.

## Wall-clock-driven decay

A periodic decay was correct only when the app ran continuously. A
desktop assistant that's offline for two days and then opens for
fifteen minutes shouldn't lose all its memory state. Schema v8 makes
decay **proportional to elapsed wall-clock time**.

- `MemoryStore` keeps an anchor in the new `kv_meta` table under the
  key `memory.last_decay_run_at`.
- On each `decay()` call (or the first call after boot), it reads
  the anchor, computes `elapsed_days = (now - anchor) / 86400`,
  clamps to `memory.decay_max_catchup_days (default 30)` so a 6-month
  absence doesn't zero everything, and applies decay scaled by
  `elapsed_days`.
- On first-ever run (anchor missing), `decay()` just writes the
  anchor and returns — no retroactive penalty.
- The `MemoryDecayWorker` (`app/core/memory/memory_decay_worker.py`)
  ticks hourly by default (`memory.decay_worker_interval_seconds`).
  Idempotent: calling it more often is safe, just wastes a little CPU.

## The IdleWorker framework (G1)

Both new workers run through a single
[`IdleWorkerScheduler`](../app/core/proactive/idle_worker_scheduler.py) instead of
each owning its own daemon thread. The scheduler:

1. Wakes every `memory.idle_worker_wake_seconds (60s)` (configurable
   down to 0.5s for testing).
2. Asks an `is_quiet_callback` whether it's safe to run. In production
   this is `SessionController._is_user_idle`:
   `not live_mode AND not turn_in_progress AND
   seconds_since_last_activity ≥ idle_worker_quiet_threshold_seconds`.
3. Asks each registered worker `is_ready(now, last_run_at)`.
4. Runs **one** ready worker per tick (cap so heavy workers don't
   stack). Ties broken by oldest `last_run_at` so no worker starves.
5. Persists `last_run_at` to `kv_meta` so a restart doesn't refire a
   worker that just completed.

Registering a new worker is two lines:

```python
sched.register(MyWorker(deps...))
```

The protocol lives in `app/core/proactive/idle_worker.py`. Workers expose `name`,
`interval_seconds`, `is_ready`, and `run() -> dict | None`. Errors
are caught, recorded on the per-worker `IdleWorkerRecord`, and surface
through the optional MCP debug tool (force_run / inspect endpoints —
see below).

### When future workers should land here

F1 (fact-checker), F2 (knowledge-gap journal), G2 (schedule learner),
G3 (curiosity worker), G4 (anything else that wants "run me when nobody
is talking") — all should plug into this scheduler. The protocol is
intentionally tiny so any cron-ish background job can fit.

## Configuration knobs

All under `memory.*` in `config/default.json` (or `config/user.json`
overrides).

```jsonc
"memory": {
  "max_memories": 0,                   // long_term cap; 0 = never evict
  "tiers_enabled": true,               // master kill switch
  "decay_rate_scratchpad": 0.05,       // per day, scaled by elapsed
  "decay_rate_long_term": 0.02,
  "decay_rate_archive": 0.0,
  "revival_coefficient": 0.05,         // rebate per day, per revival_score
  "revival_per_hit": 0.15,             // bump per overlap detection
  "revival_decay_per_day": 0.02,
  "revival_min_word_overlap": 3,
  "semantic_revival_enabled": true,    // F12 -- cosine fallback for paraphrase
  "semantic_revival_min_cosine": 0.62, // high on purpose; see Revival drift
  "semantic_revival_per_hit": 0.05,    // weaker evidence, smaller bump
  "scratchpad_ttl_days": 14,           // delete-if-untouched threshold
  "scratchpad_ttl_min_revival": 0.1,   // a quote survives TTL, on-topic doesn't
  "scratchpad_promote_min_age_days": 7,
  "scratchpad_promote_min_use_count": 3,
  "scratchpad_promote_min_revival": 0.3,
  "archive_demote_idle_days": 180,
  "scratchpad_cap": 0,                 // per-tier cap (long_term reuses max_memories)
  "archive_cap": 0,
  "decay_max_catchup_days": 30.0,      // wall-clock catch-up clamp
  "promotion_worker_interval_seconds": 3600,   // hourly by default
  "decay_worker_interval_seconds": 3600,
  "idle_worker_wake_seconds": 60.0,
  "idle_worker_quiet_threshold_seconds": 30
}
```

Drop the worker intervals down to ~60 for active testing — both
workers are idempotent, so running them more often is harmless.

## Producer rules

When adding a new producer that calls `MemoryStore.add(...)`, pick a
tier explicitly based on the trust level of the signal:

- **`scratchpad`** — speculative LLM journal output. Today:
  `MemoryExtractor` (LLM-distilled facts), `ReflectionWorker`
  (observations and open questions), `DreamWorker` and provisional inline
  notes about the user.
- **`long_term`** — user-confirmed or self-confirmed anchors. Today:
  `PromiseExtractor`, `CatchphraseMiner`, `RelationshipPulse` (Aiko's
  own stance self-tags), `SharedMoments`, the manual REST/UI add
  path, admitted self notes and stated user testimony via
  [inline capture](../app/core/memory/inline_memory.py), and milestone
  memories via `SessionController._record_milestone_memory`.
- **`archive`** — leave to the `MemoryPromotionWorker` and pinning
  rules. No producer writes directly to archive in v8.

Default is `long_term` if you forget — safer than leaving an
unverified observation eligible for promotion via the wrong lane.

## Storage shape

Schema v8 adds three things to the on-disk database:

```sql
ALTER TABLE memories ADD COLUMN tier TEXT NOT NULL DEFAULT 'long_term';
ALTER TABLE memories ADD COLUMN revival_score REAL NOT NULL DEFAULT 0.0;
CREATE INDEX idx_memories_tier ON memories(tier);

CREATE TABLE kv_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

Reserved `kv_meta` key namespaces:

- `memory.last_decay_run_at` — wall-clock anchor for decay.
- `idle_worker.<name>.last_run_at` — per-worker last-run timestamp.

Existing rows default to `tier='long_term'` and `revival_score=0.0`,
which preserves pre-v8 behavior (uniform decay rate on a single pool).

### In memory: the mirror, and the matrix beside it

`MemoryStore` streams SQLite rows into its in-memory mirror. Kind-filtered
reads use a second map of references to the same memory objects and preserve
memory ID order after an edit. Tier-only filtering still walks the mirror.

Decay commits salience, revival scores, and the next decay anchor together.
It refreshes those two scores in the existing rows after commit. Embeddings
and the vector and kind indexes are reused across the sweep.

At startup, the LanceDB memory index is reconciled against the loaded SQLite
mirror. A batched scan compares metadata and the float32 vector values used by
search. The comparison reads Arrow vector buffers as NumPy arrays. Startup
writes only missing or changed rows and removes orphaned IDs.
An unchanged index keeps its existing Lance version and files. An unreadable
SQLite mirror skips reconciliation. Ordinary recall with a resolved mirror
join withholds missing IDs and uses the canonical wording of rows still present.
If a write stops between deleting and replacing an index row, the next startup
sees a missing row and can insert it again.

LanceDB ranks recall results by vector similarity and returns the fields used
by the result records, plus the distance score. Topic clustering's neighbor
lookup returns only IDs and distances. Both paths avoid converting the result
vectors to Python lists.

The same rows' embeddings are *also* held as one contiguous
`(rows, dim)` float32 matrix in
[`VectorIndex`](../app/core/memory/vector_index.py). That is not a
cache — it is the same vectors in a layout that suits the two paths
which compare a query against all of them, `search()` and `add()`'s
dedupe pass. As a dict of Python objects those were interpreter
loops with a call per row (54 ms per write at 20k rows); as a
matrix they are one BLAS call (2.8 ms at 50k). The bytes are
identical either way.

Two consequences worth knowing when changing this code:

- **The mirror and its indexes share a lock.** Reload, add, update, delete,
  and prune publish SQLite changes and matching index changes together.
  `tests/test_vector_index.py` and `tests/test_memory_tiers.py` check the
  results through the store's read APIs.
- **Deletion is a tombstone.** Squeezing a row out of a contiguous
  matrix copies everything after it, which would make `prune()`
  quadratic. Dead rows are masked from results and reclaimed in one
  pass once they exceed a quarter of the matrix.

Rows with no usable vector (a null or empty embedding BLOB) are
absent from the matrix rather than stored as zeros — they scored
0.0 against everything under the old loop, and this reproduces
that exactly.

## REST surface

```
GET /api/memories?tier=scratchpad&order=top&limit=50
GET /api/memories/counts
   -> {"scratchpad": 4, "long_term": 12, "archive": 3, "total": 19}
PATCH /api/memories/{id}  body: {"tier": "scratchpad"}
POST  /api/memories       body: {"content": "...", "tier": "long_term"}
```

Each memory row in the JSON now includes `tier` and `revival_score`.

## Frontend

The Memory tab grew:

- A **tier pill** on each row (color-coded: amber for scratchpad,
  emerald for long_term, slate for archive). Hover gives a tooltip
  explaining the tier's behavior.
- A **tier filter** dropdown next to the existing kind filter.
- A **counts header** showing per-tier totals from
  `/api/memories/counts`. Filtering by tier doesn't change the
  counts.
- A **revival % readout** that appears when `revival_score > 0.05`.
- Rows with saved web evidence show **Research links** and **Fact-check
  citations** separately. Expand either to see the recorded links and available
  excerpts. The fact-check section uses the sources selected by the checker.

State lives in `useAssistantStore.memoryView`
(`web/src/store.ts`); the new fields are `tierFilter` and `counts`,
the new setters are `setMemoryTierFilter` and `setMemoryCounts`.

## Debugging from MCP

If the embedded MCP server is running, you can poke the new machinery
from Cursor without restarting the app:

- `force_promotion_sweep` — runs the promotion worker once and
  returns the result dict (`promoted`, `deleted_scratchpad`,
  `demoted_archive`, `coerced_pinned`, `pruned`).
- `force_decay_sweep` — runs the decay worker once.
- `inspect_idle_workers` — returns the per-worker
  `IdleWorkerRecord.to_dict()` snapshots (`last_run_at`,
  `last_error`, `run_count`, `last_result`).

Add new MCP debug tools in `app/mcp/server.py` whenever the runtime
state isn't directly exposed; the server has full access to
`SessionController` internals (`session._idle_scheduler`,
`session._memory_store`, etc.).
