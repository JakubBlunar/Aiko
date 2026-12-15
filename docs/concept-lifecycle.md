# Concept lifecycle (L3) — the state machine and its single writer

This is the **canonical reference** for how a higher-order concept moves
through its life: who may change its `confidence` / `plasticity` /
`status`, when each transition fires, and how the engagement-driven
confidence model works. It is the base that L5 (surfacing), L6 (manual
confirm/reject), **L9 (contradiction — built, see below)**, L15 (further
disproof), and L16 (plasticity drift) build against — so it deliberately
makes the machinery unambiguous.

Implementation: [`app/core/concepts/concept_lifecycle_worker.py`](../app/core/concepts/concept_lifecycle_worker.py)
(orchestration) + [`app/core/concepts/concept_lifecycle.py`](../app/core/concepts/concept_lifecycle.py)
(pure confidence/gate math). Storage: [`concept_store.py`](../app/core/concepts/concept_store.py).
Timeline: [`concept_event_store.py`](../app/core/concepts/concept_event_store.py).

## Evidence routing and bounded reconsideration

New concept labels and rationales use the configured display name when referring
to the person chatting with Aiko. The `subject` field still records whose concept
it is. A speaker can describe someone else's preference, and quoted evidence keeps
the speaker's original words.

Synthesis keeps the existing admission floor and **24-source reinforcement
ceiling**. A ceiling refusal is not a reason to mint a replacement concept.
New or substantively revised supporting evidence still refreshes
`last_reinforced_at` without adding an edge. Unchanged historical re-citations,
off-topic evidence and explicitly `related` or `uncertain` matches do not
refresh the old claim.

Individual-memory passes (self-model, affect, boundaries, communication style,
and pursuit) now select oldest unseen or content-changed rows first, with up to
a quarter of the batch reserved for familiar anchors (at least one when the
batch permits). Affect also fingerprints its affect metadata. Only offered
rows receive fingerprints; overflow remains dirty and raises worker demand.
Older signatures without fingerprints drain through catch-up batches; arrivals
beyond the legacy watermark take priority over that historical backlog. Cluster
and ordered-arc selection retain their existing evidence and grouping gates.

The worker prompt evaluates **support and discovery independently**: one source
may support an existing claim and a different new claim. Reinforcement declares
`evidence_relation` as `same`, `related`, or `uncertain`. Existing labels remain
visible even when full, annotated with source count and remaining capacity.
Near-neighbour new claims in the existing consolidation band (`0.78` up to the
`0.86` dedupe bar) must name `compared_to` and provide a concrete `distinction`
from the nearest claim. The dedupe bar is not bypassed. Missing relation fields
retain the old topical-admission behavior for compatibility and are counted;
ambiguous capped matches are reconsidered rather than silently discarded.

[`concept_synthesis_routing.py`](../app/core/concepts/concept_synthesis_routing.py)
persists reconsiderations in `kv_meta` under `concept_synth.reconsideration`.
Inputs are source references plus bounded structural context, not copied memory
text or old prompts. Sources are reloaded and prompts are age-tagged on retry.
Unclaimed inputs, off-topic refusals, explicitly uncertain/related matches,
and missing distinctions are eligible. Exact capped repetition is not.

The queue keeps **128 entries / 256 KiB**, permits **two reconsideration calls
per synthesis run**, waits **six hours** between attempts, stops after **three
attempts**, and expires entries after **seven days**. Repeated arrivals do not
reset cooldown, attempts, or expiry. Settled outcomes remain as bounded receipts
until expiry. Admission enforces both limits before retaining a receipt and
evicts settled entries first. **New work cannot evict accepted pending work**:
if it cannot fit, it is counted as `capacity_declined`, not silently substituted
for an older retry. A manifest refresh that cannot fit leaves the old reference
manifest intact (`manifest_refresh_deferred`); its source text still reloads on
retry. Due work runs oldest scheduled attempt first, with original arrival time
as the tie-break, so another attempt returns behind already-due first attempts.
An oversized legacy queue is trimmed settled-first, then newest-pending-first.
Each retry uses the original
proposer and parser, preserving source-count, deliberate-anchor, closed-arc,
directional, recurrence and meta-depth/cycle gates. It may settle as `same_claim`,
`new_claim`, or `no_claim`, or remain pending until exhausted. Failed responses
remain pending; cancellation does not spend the attempt. No historical evidence
edges, labels, confidence, or lifecycle status are rewritten by this change.

**Unusable-answer handling (9 Oct 2026).** An initial pass with no usable model
answer logs an INFO `concept proposer deferred` line with `reason=llm_unusable`,
not a generic proposer-failure traceback. Its input signatures remain
uncheckpointed and its source references remain eligible for bounded retry.
Complete objects salvaged from a truncated response are still accepted; valid
empty answers still checkpoint normally. Transport failures retain their original
LLM warning and traceback, while unexpected proposer exceptions retain the
generic WARNING traceback. This classification does not change generation caps,
retry budgets or evidence gates, nor guarantee that model output will be valid.

**Retry dispatch (9 Oct 2026).** New manifests record the originating proposer's
stable `sig_key`, also included in queue identity: two producers of the same
kind cannot overwrite each other's inputs. Subject and kind alone are not a
dispatch key; Aiko's ordinary communication-style and self-correction proposers
share them but accept different inputs. Legacy receipts without a proposer ID
are dispatched only when exactly one matching proposer accepts their saved
arguments. Missing, incompatible or ambiguous matches settle as `unavailable`
with `assessment_state=not_assessed` and increment `proposer_unavailable`, without
a model call or spent attempt. The selected producer's feature flag still gates
execution. No live queue rewrite or budget increase is required.

`get_concepts_state` includes a content-free `synthesis` object from the public
`concept_synthesis_diagnostics()` facade: latest routing counts, cumulative
attempt/outcome counts, queue states and limits. `unique_*` counts are unique
source references **within one run**, not independent observations or lifetime
unique sources; cumulative counters intentionally omit them. `queue_repeats`
and `repeat_source_attempts` separate repeated queue identities from repeated
edge attempts. `capacity_declined` counts inputs **not retained** for a delayed
retry, not waiting work or assessed-without-support. They may appear in a later
normal source batch, but a later retry is not guaranteed. `due` is the current
eligible pending backlog, excluded from cumulative counts like `pending`.
These bounds deliberately trade new admission for a real retry opportunity for
accepted work; they do not claim exhaustive source coverage.
Per-concept ceiling messages are DEBUG; the aggregate admission
summary stays INFO. All counters describe pipeline behavior, not proof that a
new claim is correct or that no useful distinction was missed by the model.

## Archived concept access

Inactive does not mean irrelevant, and not retrieved does not mean unsupported.
Synthesis still compares at most **40 existing claims** per proposer, but reserves
up to **eight slots** for `dormant`, `retired`, or `contradicted` targets whose
best fit to the offered evidence clears the existing admission floor. Remaining
slots use the best eligible matches. Scoring stacks each eligible vector dimension
once, not once per query. Without usable embeddings, separate persisted cursors
rotate the archive and working pools rather than repeatedly showing the first page.
There is no unconditional archive-wide LLM sweep and no additional selection call.

Reconsideration pins its explicit targets before refreshed matches and old context
are truncated to 40. Original reinforcement exclusions still apply. Generalization
comparison filters to the requested meta depth **before** the cap and uses the
offered bases' vectors. Other source-count, sequence, anchor, recurrence, cycle and
depth gates remain unchanged, as do the 24-source cap and cosine thresholds.

`comparison_eligible`, `comparison_offered`, `comparison_not_assessed`, and
`archive_offered` are **comparison opportunities summed across calls**, not unique
concepts, verdicts, or coverage of the entire archive. A shown label alone also
does not prove the model assessed it. Live coverage and retrieval quality still
need evaluation; these counters must not become an automatic negative belief gate.

## Observation freshness and honest outcomes

[`concept_support.py`](../app/core/concepts/concept_support.py) keeps cold SQLite
KV receipts: a latest revision hash per concept/source, six latest fresh source
references per concept, one latest assessment, and one latest disproof review.
They contain IDs, hashes, timestamps and machine reasons, **not copied private
text**, and are not loaded into the concept/vector mirror. Storage grows with
observed source pairs; it is not an additional capped evidence-edge collection.

Memory revisions cover content, kind, source/event dates and selected provenance
or supersession metadata, not maintenance salience/confidence/updated timestamps.
Cluster revisions include the representative, membership, size and member revision
hashes. Concept bases use their actual reinforcement stamp and source count, not
confidence decay. Immutable or unavailable revision shapes use an ID-only baseline.
Source snapshots are captured before generation and reused within the synthesis
run, avoiding repeated member reads and credit for edits the model did not see.

An already-held source without a receipt is **baselined**, not credited as fresh
on upgrade. Newly assessed source references, including valid sources refused
only by the ceiling, and later substantive revisions can advance the observation
clock. Replaying them unchanged cannot. Historical ceiling refusals had no such
receipts; their first post-upgrade assessment cannot reconstruct whether an older
worker previously saw them. No historical evidence or lifecycle clocks are
backfilled. A merge preserves the latest existing support stamp instead of
manufacturing a new observation simply because consolidation ran.

The diagnostic `revival.states` groups the latest recorded assessment per concept:

| Outcome | Meaning |
| --- | --- |
| `not_assessed` | Uncertain relation, unavailable sources/provider, deferred budget, or unusable review. Retrieval omission and an empty discovery response are unknown, not disproof. |
| `assessed_no_support` | This evidence explicitly belongs to a related claim, fails the admission fit, or a review says the recorded disproof still applies. This is scoped to that assessment, not a universal claim that no support exists. |
| `supported_pending` | Accepted same-claim support, but lifecycle confidence, age, sources, base dependencies, freshness, or disproof resolution still block activation. |
| `revived` | L3 actually returned a previously inactive, non-candidate concept to `active`. Ordinary candidate promotion is recorded separately as `active`. |

These are **latest assessment records**, not a replacement for lifecycle status
or an independent-observation count. `fresh_support` and `historical_recitations`
describe source receipts; `reinforced` still counts accepted proposer matches.
Retry `same_claim`/`new_claim`/`no_claim` describes the batch disposition; the
separate `assessment_states` cannot interpret `no_claim` as explicit rejection
of every target. No receipt means no recorded assessment, not a negative verdict.
A sticky belief may remain supported below the activation bar: one fresh signal
buys one normal confidence step, not repeated accrual until it passes.

### Dependency re-evaluation

Prompt-time boolean checks use `DependencyLedger.is_viable()`: they stop after
one **complete** valid support set, not after one member of a conjunction.
Full `assess()` reports still inspect the alternatives for diagnostics and
the strongest confidence bound. Both paths retain the 256-node / eight-level
traversal limits and read current sources on every call; there is no cached
verdict to outlive a deletion, revision, disproof or applicability change.
Dependency-edge membership uses an exact indexed existence query, never a
materialized list of all edges leaving a shared source. A memory's fingerprint
and validity checks use the same fetched row. These bounds keep validation
independent of unrelated source fan-out without pruning the memory/context pool.

A base's status change marks its dependents due in separate, content-free
`concept.lifecycle_due:<id>` KV rows. It **does not clear** `last_lifecycle_at`,
`last_lifecycle_engagement`, or the evidence-age anchor. Rechecking a dependency
therefore cannot turn an already-consumed old citation into fresh support,
restart plasticity initialization, or skip elapsed confidence decay.

The store loads these markers with the concept mirror at startup and reserves
up to half each lifecycle batch for due dependencies (one slot for a one-row
batch). The remaining slots continue the normal oldest-evaluation sweep; both
lanes use oldest evaluation time and ID for stable ordering. Due markers also
count as demand even if the preceding evaluation was recent. A marker clears
only after a matching lifecycle timestamp is persisted, or the concept is
deleted. No recursive cascade or larger lifecycle batch is introduced.

Rollout prevents future anchor erasure; it does not reconstruct timestamps
already cleared by older versions or rewrite historical revival events. The
timeline's `revived` event can also describe `retired` returning to `dormant` or
`candidate`; the assessment state `revived` denotes an actual return to `active`.

### Re-adjudicating disproof

An active concept can lose confidence once per counter-evidence memory ID.
Before adjudicating nearby memories, the lifecycle worker reads its persisted
contradiction edges and retained disproof IDs. It skips those memories before
spending model budget and continues through the other retrieved candidates.
Another report can change confidence again. Editing the same memory can
affect the separate revival review of its current contents. This check covers
repeated visits to one memory ID. Separate IDs can still derive from one
original conversation.

[`concept_revival.py`](../app/core/concepts/concept_revival.py) guards every
inactive-to-active transition with recorded disproof, including a formerly
contradicted belief that later retired. Ordinary numerical activation bars are
unchanged. Current `contradicted` status, negative edges, retained disproof IDs,
or a historical contradiction event prevent retirement/deletion from bypassing
the guard. Missing disproof is unresolved, not evidence of its resolution.

The existing contradiction detector's direct LLM client must explicitly resolve
**every** recorded negative memory against current same-belief support. Compatible
positive evidence, time passing, or absence of another contradiction is insufficient.
The response must name all resolved negative IDs; `STILL_VALID`, `UNCERTAIN`,
malformed output, cancellation or failure cannot activate the belief. Negative
history remains intact after success. This review reads evidence only; L3 remains
the sole lifecycle-state writer.

At most **two reviews per lifecycle tick**, within the existing contradiction
batch and shared rate limiter, consider at most **six negative and six positive
rows**. More negatives, deleted references, or unavailable evidence defer rather
than silently truncate disproof. Positive context favors recent fresh sources,
with bounded current cluster members and concept-base context. Two opportunities
are reserved inside the shared batch when a pending revival is present, so active
probes cannot consume the entire budget first. Uncertain/failed reviews have a
persisted six-hour cooldown; definitive outcomes are cached until belief/support/
negative revisions change **or another disproof is confirmed**, even for the
same negative ID and unchanged text. Every confirmation advances the disproof
version and blocks eligibility from the support stamp present at confirmation;
only a different, genuinely observed support stamp can reopen consideration.
Negative edges and append-only history remain intact.

Unfinished reviews carry an explicit pending ticket tied to their support
stamp. That ticket survives subsequent lifecycle passes without awarding
another confidence step. A definitive no-support outcome ends the ticket;
successful activation consumes it and records `consumed_at`. A completed
`resolved` receipt is an audit/cache result, **not permanent revival permission**.
Legacy resolved/no-support receipts without a pending flag are treated as
completed; legacy uncertain or budget-deferred receipts can still resume.
The idle demand marks this work as
LLM-bearing. This is model-dependent adjudication, not proof of factual truth.

## Status vocabulary

| Status | Meaning | Revivable? |
| --- | --- | --- |
| `candidate` | Proposed by L2 — **or graduated from a confirmed hypothesis (L30)** — and not yet earned a place in Aiko's worldview. | — (it's the entry state) |
| `active` | Promoted: enough distinct evidence, stable long enough, confident enough. The **only** status L5 surfaces. | — |
| `dormant` | Was active; confidence decayed below the dormant floor without fresh evidence. Quiet, not gone. | Yes — climbs back to `active` when reinforced. |
| `contradicted` | **L9.** Was active; **counter-evidence** disproved it and drove confidence below the *contradicted* floor. "Actively disproven", distinct from a faded `dormant`. | Yes, only with supported confidence and explicit resolution of recorded disproof. |
| `retired` | Long-quiet (fell below the retire floor) **or** a candidate that never earned promotion. **Asleep, not dead.** | Yes — fresh evidence revives it (see below). |
| `suppressed` | **Reserved, not built.** L6 user rejection → truly terminal; excluded from L2 re-proposal and never revived. | No (by design). |

`retired` is **not** a graveyard. Because L2 surfaces retired concepts to
the proposer (its `_existing_for` / `_find_duplicate` use no status
filter), a resurfacing interest re-attaches evidence to the *existing*
retired concept — preserving its identity and history (the "I vaguely
remember you mentioning macro photography two years ago" callback) — and
L3 climbs it back out on the next pass. Only an explicit user rejection
(future L6 `suppressed`) is permanent.

## State machine

```mermaid
stateDiagram-v2
    [*] --> candidate: L2 proposes
    [*] --> candidate: L30 hypothesis graduates (confirmed twice)
    candidate --> active: distinct_sources >= min AND age >= min_age AND confidence >= min_conf
    candidate --> retired: old and quiet, with insufficient sources or very low confidence
    active --> candidate: demoted — evidence reconciled away to zero sources
    active --> dormant: confidence < dormant_floor
    active --> contradicted: counter-evidence AND confidence < contradicted_floor (L9)
    contradicted --> active: revived — support, kind gate, explicit disproof resolution
    contradicted --> retired: confidence < retire_floor
    dormant --> active: revived — fresh support AND kind promotion gate
    dormant --> retired: confidence < retire_floor
    retired --> active: revived — L2 reattached evidence, clears the gate
    retired --> dormant: revived, clears the confidence floor but not the gate (was active before)
    retired --> candidate: revived stale candidate (never promoted) re-enters the funnel
```

### Transition triggers (and the setting that governs each)

`python scripts/concept_candidate_retirement_report.py` reports current candidate
expiry eligibility using the production predicate, opening SQLite read-only.
It does not apply transitions or certify semantic support. Later reinforcement,
confidence accrual or source validation may change the decision before a worker
evaluates it. Retirement retains the interpretation, evidence links and source
memories; it neither marks the claim false nor changes memory confidence.

All settings live on `MemorySettings`
([`memory_settings.py`](../app/core/infra/memory_settings.py)); the L3
worker is also gated by `agent.concepts_enabled`.

| Transition | Condition | Setting(s) |
| --- | --- | --- |
| `[*] → candidate` (L2) | a synthesis proposal cleared the dedupe bar | `concept_dedupe.DEDUPE_COS` |
| `[*] → candidate` (L30) | a hypothesis Aiko *invented* was confirmed twice and matched no existing concept, so [`hypothesis_graduation`](../app/core/concepts/hypothesis_graduation.py) minted it with the answer memories as `evidence` edges. It enters at the **default** confidence with no head start: having been guessed right is not evidence beyond those answers, which L3 counts like any others. A match instead folds into the existing concept and closes the guess as `merged`. See [`hypotheses.md`](hypotheses.md) | `hypothesis_graduate_min_support`, `hypothesis_graduate_min_credence` |
| `candidate → active` | `distinct_source_count >= min_sources` **and** `age_days >= min_age_days` **and** `confidence >= min_confidence` — evaluated by the kind's own `promotion_gate`, which floors each of the three at its `_X_MIN_*` constant via `max`. `set_evidence_gate` is the fallback for a kind that declares none, but every shipped kind declares its own. | `concept_promote_min_sources`, `concept_promote_min_age_days`, `concept_promote_min_confidence` (raise the floor for *all* kinds; per-kind constants live in `concept_lifecycle.py`) |
| `candidate → retired` | Age past candidate TTL **and** no reinforcement for at least that many calendar days, **and** either insufficient sources or confidence below the retirement floor. Age uses engaged time when enabled. A newly inferred concept gets the quiet grace period even when its source memories are old. TTL at zero disables this route. | `concept_candidate_ttl_days`, `concept_promote_min_sources`, `concept_retire_confidence_floor` |
| `active → candidate` | `distinct_source_count == 0` — every supporting edge was deleted or repointed away (L25), so the belief rests on nothing. Checked **before** the confidence floors, because confidence decays far too slowly to notice on its own. It keeps its confidence and re-promotes normally once evidence returns. | (none — structural) |
| `active → dormant` | `confidence < dormant_floor` (and **not** contradicted this tick) | `concept_dormant_confidence_floor` |
| `active → contradicted` | **L9** — the detector confirmed counter-evidence this tick **and** the plasticity-damped penalty drove `confidence < contradicted_floor`. Above the floor it stays `active` but weakened. | `concept_contradiction_*` (detector), `concept_contradiction_penalty`, `concept_contradicted_confidence_floor` |
| `contradicted → active` | Accepted fresh support (or its pending review), the same kind-specific promotion gate, and explicit resolution of all recorded disproof. Passing a confidence floor alone cannot resolve a contradiction. | Kind's promotion gate, global promotion floors, existing contradiction batch/rate budgets |
| `contradicted → retired` | keeps decaying below `retire_floor` | `concept_retire_confidence_floor` |
| `dormant → active` | Fresh supporting evidence **and** the same kind-specific source, age, confidence and dependency gate used for initial promotion. Pending support survives evaluation/restart while these gates delay activation; rejected or invalidated support is not reopened. | Kind's promotion gate and global promotion floors |
| `dormant → retired` | `confidence < retire_floor`, **or** (L46) nothing has reinforced it for `dormant_ttl_days` — see below | `concept_retire_confidence_floor`, `concept_dormant_ttl_days` |
| `retired → active / dormant / candidate` | fresh evidence (or its pending disproof review) lifts confidence; routed to `active` if it clears the gate and any disproof review, else `dormant` (if it had been promoted) or `candidate` (if it never had) | (gate + floors above) |

**The dormancy TTL (L46).** Confidence was the only route out of `dormant`, and
it is a slow one. The L22 sweep demotes never-reinforced actives while their
confidence is still high, and from there decay needs ~19 engaged days — five or
six calendar weeks — to reach `0.15`. Measured live: **251 dormant rows averaging
0.45 confidence with 222 of them unreinforced for over a month**, while eight
concepts total had ever retired. The floor was weeks behind a conclusion the
evidence already supported, so `_is_stale_dormant` retires on the evidence
directly: `concept_dormant_ttl_days` (default `30`, `0` disables) since
`last_reinforced_at`.

Two details are deliberate. It is measured in **wall-clock** days, breaking the
engaged-time convention the promotion floor and the candidate TTL use — that
convention stops a concept idling its way to *maturity* on the calendar, where
age is a bar to clear and offline time would be unearned credit; retirement asks
the opposite question, and a month in which a belief never came up is itself the
observation whether or not the app was running. And the anchor is
`last_reinforced_at` rather than a moment-of-fading stamp, so one re-observation
restarts the window — the same read the `dormant → active` row above makes.
Revival is checked first, so a belief that returns on the tick it would have aged
out returns instead. `retired` is revivable and dormant rows never surface, so
arriving early is cheap and reversible. The setting is registered as an
**observe-only** L45 gate on a `dormant_quiet_days` population, measured but never
auto-applied.

Because the anchor is `last_reinforced_at`, anything that can *stop* that stamp
moving becomes a retirement path. There is one: L31's evidence ceiling
(`concept_evidence_max_sources`) refuses new sources on a concept that already
holds its limit. So a new or revised observation refused for that reason still
bumps the stamp, but an unchanged replay does not. Otherwise a
capped concept would drift `active → dormant → retired` while the evidence for it
kept arriving, retiring the best-supported rows in the graph *because* they had
the most evidence. Anything else added at the inflow needs the same check.

The contradicted floor sits **above** the dormant floor (default `0.4` vs
`0.35`) so "actively disproven" is a stronger signal than "faded": a
contradiction is what *routes* to `contradicted`, and it takes priority
over the dormant check when both would trigger the same tick. A
`contradicted` concept is never surfaced by L5 (the block filters
`status="active"`), and the detector only ever runs on `active` concepts,
so a disproven belief stays quiet until support and explicit disproof resolution
jointly justify revival. The separate bounded revival review can examine inactive
beliefs without enabling the ordinary active-only contradiction search for them.

Age (`age_days`) gates the promotion stability check and the candidate TTL,
and feeds the L16 plasticity drift. It never *causes* a status change: the
two gates only ever *delay* an action — being offline makes promotion and
retirement wait, never fire early — so intermittent uptime is harmless.

**The *global* promotion age floor defaults to off**
(`concept_promote_min_age_days = 0.0`), but that is no longer the effective
floor for any kind: each kind's own `<kind>_evidence_gate` declares an
`_X_MIN_AGE_DAYS` and takes the `max` of it and the global setting. So the
knob is a way to raise every kind's delay at once, not the delay itself —
read the per-kind constants in
[`concept_lifecycle.py`](../app/core/concepts/concept_lifecycle.py) to know
what a given kind actually waits.

The original reasoning for a zero global floor was that distinct sources and
confidence are the meaningful signals, so a well-evidenced concept shouldn't
have to wait. That held until it was measured: with no delay, **167 of 240**
never-reinforced `identity` concepts had promoted within an hour of first
evidence, at a median of 3.6 minutes. A stability delay turned out to be
doing real work, and `identity` was the one kind with no delay of its own.

### The per-kind floors

What each kind actually waits for, from the `_X_MIN_*` constants in
[`concept_lifecycle.py`](../app/core/concepts/concept_lifecycle.py). The
effective bar is `max(global setting, kind constant)` per leg, so raising
a `concept_promote_*` setting can only tighten a row, never loosen it.

| Kind | Sources | Age (engaged days) | Confidence |
| --- | --- | --- | --- |
| `identity` | 3 | 1.0 | 0.60 |
| `value` | 3 | 1.0 | 0.72 |
| `ritual` | 3 | 1.0 | 0.65 |
| `narrative` | 3 | 1.0 | 0.60 |
| `aspiration` | 3 | 3.0 | 0.60 |
| `affective` | 2 | 0.5 | 0.60 |
| `taste` | 2 | 0.5 | 0.60 |
| `conduct` | 2 | 1.0 | 0.65 |
| `tension` | 2 (fixed) | 1.0 | 0.60 |
| `generalization` | 2 (fixed) | 3.0 | 0.72 |
| `boundary` | 1 (fixed) | 0.5 | 0.65 |
| `communication_style` | 1 (fixed) | 0.5 | 0.65 |

"Fixed" means the kind ignores the global sources setting rather than
taking the `max`: a boundary stated once is a boundary, and a `tension` /
`generalization` row's source count is its base-concept arity, not
evidence breadth.

Two consumers read these rather than the global settings, and both would
be wrong against `concept_promote_*` for every kind at once:
`ConceptView.testable` (L30b — is age the *only* thing blocking this
belief?) and the `/api/concepts/quality` scoreboard.

For Aiko's tastes, the synthesis pass screens out isolated guesses, verification
reports and plain mentions before recording support for a proposal. Mixed
topics and digests still go to the model. When two fresh topics are the only
sources and one describes an association, the proposer checks whether both
show the same specific pleasure. It can abstain. A correction to an explanation
outside those supporting sources leaves the taste intact. The ordinary source
minimum and dependency checks still apply.

The same taste worker separately compares up to 24 recent, source-checked
self preferences, even without engagement statistics. Each statement must
still match Aiko's own message. The extractor preserves separate days of
evidence through deduplication. At least two distinct notes spanning 24 hours
of **message time** can prompt one comparison when the evidence changes.
The model may decline. A literal feature must be present in each statement.
When Aiko uses different words, one additional comparison per changed
batch can check whether every cited source independently supports the
earliest statement. The writer copies that original preference and rejects
conflicting conditions or an incomplete verdict.
The writer keeps matching conditions and excludes one-off reactions.
A preference for a feature and enthusiasm for discussing it carry separate
evidence. Both follow the normal candidate and promotion rules above.

A clear withdrawal or opposing preference for the same feature and scope
withdraws earlier support. The earlier memories, evidence edges and a link
to the contradicting statement remain available for history. Current use and
dependent concepts respect the support check immediately. The lifecycle
worker handles status changes. Losing interest alone supplies no new taste.
A gradual shift can also emerge from repeated opposing preferences in
different settings. One exception is allowed to stand. Two matching later
examples at least a day apart can lead to reconsideration after the last
contrary observation. The new proposal must have stored support for the
same feature before the older evidence is withdrawn.

Aiko can also compare independent taste concepts in her existing
generalization review. When she has given clear reasons in different
settings, the reviewer can compare those reasons without seeing the
proposed label. The original tastes remain attached to the candidate.
Enjoying an activity alone doesn't say what she likes about it. Opposite
reactions and separate attractions don't establish a common liking.
If the supporting tastes lose their grounding, the broader reading
needs sufficient remaining support before she can use it again.

A return to an earlier taste also needs fresh evidence. When the activation
threshold is met, the ordinary revival review compares the recorded disproof
with up to six examples from still-valid support sets. Withdrawn examples
cannot vote for a return. If the review cannot resolve the conflict, the
preference stays out of current guidance.

A new pattern needs its own support. This comparison uses conservative
English wording and can miss paraphrases or indirect changes of mind.

The paged Concepts view batches supporting edges for the visible page. The
quality report batches evidence for the full graph and reuses those edges for
its confidence, topic-span, and importance metrics. Evidence chains keep their
ordinal order, with ties following edge ID order.

Confidence sampling reads each concept's last inserted event in a batch of
indexed seeks. Trajectories and drift windows use event time, with event ID
breaking ties. The concept/time index lets the history reads stop at their
requested limits. The drift worker's incremental dirty-set read seeks the
short event-ID tail when its watermark is close to the latest event. Full
history sweeps page in concept-ID order.

**Age is engaged time, not wall-clock** (schema v24). Both the promotion
floor and the `concept_candidate_ttl_days` cleanup are measured in *engaged*
(active-conversation) days via a per-concept anchor
`first_evidence_engagement` (the `EngagementClock.total()` captured on the
concept's first lifecycle evaluation): `age_days =
engaged_days_since(first_evidence_engagement)`, **unclamped** (age must
accumulate without bound; only decay's per-tick catch-up is clamped). So a
maturation delay is spent on real interaction — at the default
`engagement_seconds_per_day=3600`, `1.0` ≈ an hour of active conversation —
rather than idling to maturity on the calendar.

The anchor is stamped in **step 0** of `_process`, before the transition
reads it, so a brand-new candidate's first evaluation reports age `0.0`.
That ordering is load-bearing: stamped afterwards, the first evaluation fell
through to the wall-clock branch, and a candidate minted just before a long
shutdown would clear a stability delay on its calendar age alone — idle
downtime maturing it, which is what engaged time exists to prevent.

The wall-clock fallback from `first_evidence_at` remains for clock-disabled
deployments, and for an *already-evaluated* row that is still un-anchored
(pre-v24, missed by the backfill) — such a row is deliberately **not**
re-anchored, since that would reset its accrued age to zero. Existing
concepts were backfilled to anchor `0.0` on the v24 upgrade so an
already-evidenced candidate promotes on the next tick instead of restarting
its age clock.

## Ownership / responsibility table

The one rule that keeps a second writer from ever creeping in:

| Actor | Writes | Never writes |
| --- | --- | --- |
| **L1 `ConceptStore`** | mechanism only — CRUD + edges + cosine mirror | enforces no policy; schedules no mutation |
| **L2 synthesis worker** | creates `candidate` rows + `evidence` edges; reinforces existing concepts of *any* status (`evidence_count`, `distinct_source_count`, `last_reinforced_at`) | `confidence` / `plasticity` / `status` / `promoted_at` / `last_lifecycle_*` / `first_evidence_engagement` |
| **L3 lifecycle worker** | **single writer** of `confidence` / `plasticity` / `status` / `promoted_at` + the `last_lifecycle_at` / `last_lifecycle_engagement` / `first_evidence_engagement` anchors; emits lifecycle events | edges / evidence counts / memories |
| **L9 `ConceptContradictionDetector`** | nothing — **read-only** input. Reads the concept + nearby memories and returns a verdict; L3 applies the penalty / transition. | `confidence` / `status` / anything (it is not a writer) |
| **L25 `ConceptEdgeReconciler`** | drops / repoints edges when their target memory is deleted or merged, and recomputes the affected concepts' *edge-derived* `evidence_count` / `distinct_source_count` (same recompute L2 does). It never re-gates `status` itself — it makes the counts truthful and L3's rolling sweep reads them and demotes. | `confidence` / `plasticity` / `status` / memories |
| **L25 `ConceptEdgeIntegrityWorker`** | idle sweep — asks the reconciler to GC orphaned memory edges left by listener-bypassing `prune()` | anything directly (delegates to the reconciler) |
| **L17 `ConceptDriftWorker`** | **single writer** of `label` / `rationale`; appends `relabeled` events, `concept_learning_events`, and the bounded pending-reflection snapshot | `confidence` / `plasticity` / `status` / edges / memories |
| **L6 (future)** | manual confirm (hard-promote) / reject (→ terminal `suppressed`), *through* L3's rules — the only other actor allowed to drive a status change | — |
| **L5** | nothing — read-only consumer that surfaces `active` concepts (with L9 supporting-grounding) | any mutation |

## Confidence model — engagement-driven

Confidence is **stateful and incremental**, persisted in the `confidence`
column and nudged each time a concept is processed — not recomputed from
an absolute idle span. Per concept, per pass
([`concept_lifecycle.py`](../app/core/concepts/concept_lifecycle.py)):

```
engaged_days = min((clock.total() - concept.last_lifecycle_engagement) / engagement_seconds_per_day,
                   concept_decay_max_catchup_days)          # this concept's ACTIVE time, bounded
target       = logistic(distinct_source_count)              # saturates, cap 0.97
halflife     = concept_confidence_halflife_days * (2 - plasticity)   # low plasticity => stickier
confidence  *= 0.5 ** (engaged_days / halflife)             # decay only over ENGAGED time
if last_reinforced_at > concept.last_lifecycle_at:          # L2 attached new evidence since we last looked
    alpha = 0.5 + 0.5 * plasticity                          # L16: plasticity-damped accrual step
    confidence = max(confidence, confidence + (target - confidence) * alpha)  # approach the target (never lowers)
confidence   = clamp(confidence, 0, 0.97)
# then stamp concept.last_lifecycle_engagement = clock.total(); concept.last_lifecycle_at = now
```

Three things make this robust and anti-bias:

- **Engagement clock, not wall-clock.** Elapsed time is
  *active-conversation time* from the shared
  [`EngagementClock`](../app/core/infra/engagement_clock.py) (a monotonic
  counter in `kv_meta`, credited a bounded amount per turn). Being away
  or quiet for days costs ~nothing, so downtime never craters
  confidence. If the clock is disabled, `engaged_days` falls back to the
  wall-clock delta since the last pass, clamped by
  `concept_decay_max_catchup_days`.
- **Per-concept anchor.** Each concept carries its own
  `last_lifecycle_engagement` + `last_lifecycle_at`, so batched /
  round-robin processing stays exactly correct — a concept swept twice as
  often never decays twice as fast.
- **Saturating target + distinct-source gating.** `target` is a logistic
  of the *distinct* source count (diversity, not raw repetition) capped at
  0.97, so repeating the same evidence can't run confidence away, and
  anything without fresh distinct evidence erodes.

**Status keys off confidence, not idle-days** — because confidence is now
the engagement-robust signal, the dormant/retire transitions read it
directly.

**Sizing the half-life.** `concept_confidence_halflife_days` is **7.5**
engaged days, which the plasticity damping turns into an effective 11–15 and
which takes an unreinforced belief from 0.8 to the 0.35 dormant floor in
**13–16 engaged days**. Read that against the rate the clock actually
accumulates — roughly 3.4 engaged days per week of real use — so it is four
to six weeks of conversation, not of calendar. It was 45.0 until the L22
decay pass, i.e. 80–97 engaged days, i.e. about eighteen months of talking to
clear one concept: decay was nominally on and in practice inert, and 71% of
the graph had never been reinforced. If you raise it, check what
`GET /api/concepts/quality` reports for `median_engaged_days_to_dormant`
rather than reasoning from the raw setting, since the damping is per kind.

### Plasticity — the movement governor (L16)

`plasticity` (`[0, 1]`, per concept) is the single **learning rate** the
engine damps *every* confidence move by, so movement is symmetric in both
directions — a sticky core trait resists change whether it is being built,
faded, disproven, or having its evidence re-examined:

| Move | Damping | Effect of low plasticity |
| --- | --- | --- |
| **Decay** | `halflife *= (2 - p)` | slower fade (stickier) |
| **Accrual** | `alpha = 0.5 + 0.5*p` (`accrual_alpha`) | partial step toward target — needs more reinforced evals to promote |
| **L9 disproof** | `apply_contradiction_penalty` (× `0.5 + 0.5*p`) | resists a contradiction, drops less |
| **L15 revision** | supporting-memory cut × concept `0.5 + 0.5*p` | a sticky belief revises its own evidence gently |

`p=1` reproduces the pre-L16 behaviour exactly (full snap-to-target on
accrual, full penalty on disproof), so only sub-1 kinds slow down.
Plasticity is stamped **once, on a concept's first lifecycle eval**, from
the per-kind default: the `ConceptKind.plasticity_default` band (identity
= low, tuned by `concept_identity_plasticity = 0.3`), falling back to
`concept_default_plasticity` (`0.5`) for kinds with no registered band.
Plasticity does not itself drift, and relationship modulation (trust /
duration loosening a boundary) is deferred (see the L16 backlog entry).

### Batched + incremental

The worker runs often (`concept_lifecycle_interval_seconds`, default
300s) over a small **rolling round-robin** batch
(`concept_lifecycle_batch_size`, default 100): each tick fetches the
stalest concepts (`ConceptStore.list_stalest`, ordered by
`last_lifecycle_at` ascending, NULLs first) and processes only those, so
a growing concept set never blocks the shared idle scheduler. A full
sweep takes `ceil(total / batch_size)` ticks; correctness across ticks is
guaranteed by the per-concept anchor above (no global cursor).

## Contradiction — living beliefs (L9)

Confidence normally only *decays* (absence of evidence) or *accrues*
(fresh evidence). L9 adds active **disproof**: an identity belief can be
knocked down by a memory that contradicts it, and — if knocked far
enough — flipped to the `contradicted` status.

The probe is a read-only
[`ConceptContradictionDetector`](../app/core/concepts/concept_contradiction.py)
that reuses the F5 conflict machinery, concept-vs-memory:

1. **Cosine band.** Pull the concept's nearest memories
   (`MemoryStore.search`) and keep only those in
   `[concept_contradiction_similarity_min, _max)` (default `0.6`–`0.95`).
   The band is *wider* than F5's memory↔memory band because the concept
   side is an abstract label — it is only a candidate filter.
2. **Heuristic** (`classify_pair` over `memory.content` vs
   `"{label}. {rationale}"`): `definite` (a preference-verb antonym /
   negation flip — exactly the vocabulary of identity beliefs) confirms
   without an LLM call; `no` is dropped (a near memory with no opposition
   signal is *supporting*, not counter-evidence); `borderline` escalates.
3. **LLM** for borderlines only, gated by a `FactCheckRateLimiter`
   (`state_key='concept_contradiction.rate_state'`, its own hour/day
   budget); only a `YES` confirms.

On a confirmed contradiction, L3 applies
[`apply_contradiction_penalty`](../app/core/concepts/concept_lifecycle.py)
— a **plasticity-damped** downward step (plasticity `[0,1]` → a
`[0.5x .. 1x]` multiplier on `concept_contradiction_penalty`), so a
sticky identity belief resists disproof, just slower. Then the
`active → contradicted` transition fires iff confidence fell below
`concept_contradicted_confidence_floor`.

**Batched like L2/L3.** The detector rides L3's existing
`list_stalest` round-robin: each tick checks at most
`concept_contradiction_batch_size` (default 20) *active* concepts, and
because L3 stamps `last_lifecycle_at` on every processed concept the
checked sub-batch rotates across ticks — the memory search + LLM cost
never sweeps the whole active set in one tick. LLM spend is bounded
separately by the rate-limiter's hour/day caps (the cheap heuristic +
search still run when the LLM budget is spent; borderline pairs just
defer). L3 stays the single writer throughout; the detector only reads.

> Identity plasticity is applied on a concept's **first** lifecycle
> evaluation (`concept_identity_plasticity`, default `0.3`), so identity
> beliefs are sticky for both decay *and* L9 disproof from the moment L3
> first touches them.

## Belief revision — doubt flows back down (L15)

L9 lowers the *concept*. L15 closes the loop: when a belief tips into
`contradicted`, the doubt flows **back down** to the memories that
supported it. Two pieces:

1. **The disproof edge.** Every confirmed contradiction upserts a
   `concept --contradicts--> memory` edge (polarity `-1`,
   `strength = similarity`) into `concept_edges`, so the disproof
   relation is a first-class part of the graph (idempotent on repeat
   hits).
2. **The reviser.** On the tick that flips a concept `-> contradicted`,
   L3 hands it to the read-mostly
   [`ConceptBeliefReviser`](../app/core/concepts/concept_belief_reviser.py),
   which walks the concept's `evidence` memories and arbitrates, **per
   memory**, one of three resolutions:

| Resolution | Meaning | Write |
| --- | --- | --- |
| **(a) inaccurate** | the memory was wrong (misremembered / bad extraction) | lower its `confidence` by `concept_belief_revision_confidence_penalty`, floored at `concept_belief_revision_confidence_floor` |
| **(b) superseded** | true when recorded, stale now (the person changed) | `reclassify` to `past_event` with `relevance_until = now + concept_belief_revision_superseded_relevance_days`; **confidence untouched** — the fact still happened |
| **(c) keep** | the memory is fine; the belief was an over-reach | no memory write (the concept was already penalised by L9) |

**Why arbitration, not a direct back-edge.** A concept's confidence must
never directly overwrite a memory's: memory confidence *feeds* concept
confidence (L3), so a raw back-edge is an undamped loop that oscillates
or collapses; and an inference silently rewriting an observation is
backwards. So the propagation is a **trigger, not a write** — each memory
is judged on its own against the counter-evidence.

**The cheap gate + the LLM.** For each supporting memory the reviser runs
`classify_pair(memory, counter_evidence)` first: a `no` verdict (the
memory is compatible with the disproof) leaves it alone, so only genuine
conflicts reach the 3-way LLM arbiter. That arbiter is gated by its own
[`FactCheckRateLimiter`](../app/core/memory/fact_check_rate_limiter.py)
(`state_key='concept_belief_revision.rate_state'`, hour/day caps on
`AgentSettings`), and a conflict is *deferred* (no write) when the budget
is spent.

**Guardrails.** Pinned memories are never touched (user-curated
observations outrank inferences); the (a) cut is damped + floored; the
pass is one-directional (only ever lowers / marks stale, never raises).

**Batched like the rest.** L3 caps the pass at
`concept_belief_revision_batch_size` concepts per tick, each up to
`concept_belief_revision_max_evidence` memories — so a big active set
never blocks the scheduler in one chunk. L3 stays the single writer of
*concept* state; the reviser only writes *memory* state (confidence /
temporal fields), exactly like F1 / F5.

## Event mapping — the discovery timeline

Every transition appends one `ConceptEvent`
([`concept_event_store.py`](../app/core/concepts/concept_event_store.py),
append-only, decoupled from concept deletion) with a generated `reason`.
`novelty` is not meaningful for lifecycle events (recorded as `0.0`).

| `event_type` | Emitted by | When |
| --- | --- | --- |
| `discovered` | L2 | concept first synthesised |
| `promoted` | L3 | `candidate → active` |
| `demoted` | L3 | `active → candidate` — all supporting evidence was removed |
| `dormant` | L3 | `active → dormant` |
| `retired` | L3 | `→ retired` (decayed or stale candidate) |
| `revived` | L3 | leaving `dormant`/`retired`/`contradicted` back up on fresh evidence |
| `contradicted` | L3 (L9) | counter-evidence confirmed — emitted **every** confirmed disproof, even when the belief only weakened (status unchanged), so the timeline records the moment. `reason` quotes the disproving memory snippet. |
| `reinforced` | L3 | fresh distinct evidence landed on an already-`active` belief without shifting its status |
| `plasticity_shift` | L3 (L16) | relationship modulation moved effective plasticity across a `concept_plasticity_shift_event_delta` band |
| `confidence_sample` | L3 (L17a) | a **quiet** concept drifted a full `concept_confidence_sample_band` from the confidence at its last recorded event — see below |
| `relabel_proposed` | L2 (L17) | a dedupe hit arrived carrying a *materially* different wording of the same belief — staged, not applied; see [Relabelling](#relabelling-l17) |
| `relabeled` | L17 drift worker | a staged proposal survived the gates and adjudication; `label` holds the **new** wording, `reason` says what it replaced and why |

The frontend
[`ConceptTimelinePanel.tsx`](../web/src/features/settings/memory/ConceptTimelinePanel.tsx)
renders any `event_type` with a per-type tone, so these surface
automatically.

### Reading one concept's trajectory (L17a)

The table above is a *transition* log, which leaves one blind spot: a
belief can decay for months, never cross a status floor, and so leave no
trace of the slide. `confidence_sample` closes it. The sweep loads each
batched concept's last recorded confidence in one grouped read
(`ConceptEventStore.latest_confidence`) and, **only** when nothing else
emitted for that concept this tick, drops a sample once the confidence
has moved a full band away in either direction. Banded rather than
per-tick, so the timeline stays a story worth reading; the baseline then
advances to the sample, so a long fade logs once per band. Off via
`concept_confidence_sample_enabled`.

Reading it back:

- `ConceptEventStore.trajectory(concept_id)` — that concept's events
  **oldest-first**, the inverse of `list()`'s newest-first feed, because
  a trajectory is read forwards. `limit` keeps the *oldest* rows so the
  start of the story survives.
- `GET /api/concepts/timeline?concept_id=…` — the same slice from the
  browser, still newest-first like the rest of the feed.

Both ride `idx_concept_events_concept`, so a per-concept read is cheap.

Drift detection needs a *third* read, because the two above are the
wrong shape for it: `trajectory()`'s oldest-first `LIMIT` protects a
concept's origin, but on a long-lived belief `confidence_sample` rows
can fill the whole window and hide every recent move.
`ConceptEventStore.drift_window(concept_id, anchor=…, recent=…)` returns
**both ends** — the oldest rows plus the newest — de-duplicated and
sorted forwards, so a classifier sees where a belief started and where
it is now without paging through the middle.

## Concept evolution (L17)

L3 tells you what a belief is worth right now. L17 answers the different
question of **how it got there and why** — durably, so it is still
answerable months later, after the concepts involved have been reworded,
merged, or retired.

Everything lives off-turn in the
[`ConceptDriftWorker`](../app/core/concepts/concept_drift_worker.py), an
idle `DemandAwareWorker`. Its `demand()` compares a KV watermark against
`MAX(id)` of `concept_events` and does nothing else — no NumPy, no store
scan, no graph walk. That restraint is load-bearing: the repeated
per-call matrix restacking in `_filtered_matrix` is what caused the
access violation fixed in `ConceptConsolidationWorker.demand()`, so all
scanning happens in `run()`, once, over one `matrix_snapshot()` matrix
with a single matmul.

### Relabelling (L17)

Before L17, a concept's wording was frozen at synthesis: `_reinforce()`
attached evidence and left `label` alone, and nothing else ever passed a
new label to `ConceptStore.update()`. A belief whose phrasing had been
overtaken by better observations just stayed stale. Now the row stays
current **and** the history stays immutable, via a two-stage split:

1. **L2 stages.** When a proposal dedupes onto an existing concept and
   its wording differs *materially* (case, punctuation, filler and
   simple plural inflections normalised away, plus a minimum token-level
   delta), `_reinforce()` appends a `relabel_proposed` event carrying the
   proposed wording, the cosine, and the proposal's rationale. No schema
   change: `event_type` is an open enum, so a new event kind is a value,
   not a migration.
2. **The worker decides.** It selects proposals inserted after its last
   processed event ID, then takes the newest by event time up to its scan limit.
   This also admits a new proposal whose event time was backdated.
   Cheap gates first, all before any LLM call:
   materiality again, a cosine floor at the dedupe bar against the
   *current* label (a genuinely different belief must stay a separate
   concept), a per-concept cooldown, a per-run cap, and the shared rate
   limiter. Survivors go to a narrow adjudication — *is B a better
   wording of the same belief* — with the usual negative cache on
   rejection. Accepted, the worker re-embeds, writes `label` +
   `rationale`, and appends a `relabeled` event plus a learning event.

The cheapest thrash guard is history itself: **any label the concept has
previously held is refused**, read straight from the `label` snapshots
already in `concept_events`. A ping-pong between two phrasings dies after
one round trip, for free.

### Learning events and identity continuity

`concept_learning_events` (v31, append-only, never pruned) is the causal
record: old and new endpoints, shape, salience, the trigger event ids,
mediating concepts, evidence ids **and their labels captured at
detection time**, a natural-language *because*, and a deterministic
fingerprint for idempotency. The snapshotting is the point — a learning
event stays readable after the evidence it cites is deleted.

The shapes come from the pure classifier in
[`concept_drift.py`](../app/core/concepts/concept_drift.py), which takes
plain data and owns no scans. Its **primary** shape is *succession*:
because relabelling only just became possible, most real evolution to
date shows up as a new concept forming below the `_DEDUPE_COS = 0.86`
dedupe bar while the old one fades. Pairing uses label cosine in the band
*below* that bar, evidence overlap, and temporal anti-correlation.
Secondary shapes are emergence, loss, contradiction into revival, and
confirmed relabel; confidence-only movement is classified as noise and
dropped. Salience is weighted by kind plasticity, so movement in a sticky
belief outranks the same movement in a `taste` or L42 `conduct` row.

`concept_aliases` closes the other hole. `merge_into` re-points edges and
then *deletes* the absorbed row, so before L17 any history ending in a
merge was unreachable — only free text in the `merged` event's reason
connected the two. The store now records absorbed id → canonical id, with
merge time and the absorbed label, in the last moment before the delete,
and a chain-following resolver walks it, so a trajectory that names a
merged-away concept still reaches the live one.

### Reading it back

- `GET /api/concepts/learning` — the filtered learning feed.
- `GET /api/concepts/{id}/provenance` — the history-of-thought
  drill-down: alias chain, prior wordings, learning events and lifecycle
  events for one belief.
- `GET /api/concepts/drift`, `POST /api/concepts/drift/run` — worker
  state and a forced pass.
- Settings → Memory → **Evolution** renders all of it; the MCP mirrors
  are `get_concept_learning`, `get_concept_provenance`,
  `get_concept_drift_state`, `force_concept_drift`.

Keep L26's question ("why did this enter the current prompt") distinct
from L17e's ("how did this belief evolve"). They are different tools.

### The one place it reaches the conversation

The worker publishes a small bounded snapshot of pending changes to KV.
The T6 `concept_learning_block` reads **only** that snapshot on the turn
path — no scan, no embedding, no LLM call — and is gated hard: feature
flag, minimum salience, relationship trust and warmth, a lull *or* live
lexical relevance, once per conversation, a per-change watermark, and a
long persisted global cooldown. It drops under aggressive assembly and
can be forced with the `concept_learning_force_next` debug override.

The model is handed old, new, and *because* as composition input, and
nothing else — no scores, ids, shapes, or event types — with an explicit
instruction to state the shift as a fallible first-person change rather
than ask whether it is right (which would spend K47's question budget on
reassurance-seeking). Persona guidance under "Changing your mind" says
the same thing in Aiko's voice.

## Edge referential integrity (L25)

Concepts point at memories through `concept_edges` (`evidence`:
`memory → concept`; `contradicts`: `concept → memory`), but memories are
not permanent — they're deleted, pruned, merged, archived, and
reclassified. L25 keeps the edge graph honest so a concept never silently
keeps dangling support or loses the evidence it was promoted on. The policy
is decided **per lifecycle event** and enforced by the
[`ConceptEdgeReconciler`](../app/core/concepts/concept_edge_reconciler.py):

| Memory event | Edge policy | How |
| --- | --- | --- |
| **hard delete** (`MemoryStore.delete`) | drop every edge touching the memory, recompute affected concepts' counts | `reconciler.on_memory_deleted` registered as a `MemoryStore` **delete listener** |
| **prune** (`MemoryStore.prune`, cap enforcement) | GC the orphaned edges it leaves | `prune()` **bypasses** delete listeners, so the idle [`ConceptEdgeIntegrityWorker`](../app/core/concepts/concept_edge_integrity_worker.py) sweep catches them (`orphaned_memory_edges` → drop → recount) |
| **destructive merge** (legacy Phase 4b consolidator hard-deletes the victim) | **repoint** the victim's edges onto the survivor, then delete | `MemoryConsolidator` calls the injected `repoint_memory_edges` hook (`reconciler.repoint`) *before* deleting each victim (rule b) |
| **K35 consolidation / archive / reclassify** (row stays alive) | **keep** the edge — archived memories are still historical evidence (rule c) | no action; the row (and its id) survives |

Two robustness properties: edge reads already **tolerate a missing target**
(consumers skip a vanished memory rather than crash), and counts are
treated as **edge-derived** — `evidence_count` / `distinct_source_count`
are recomputed from the live edge table by whichever path mutated the edges
(L2's reinforce does the same recompute), so a dropped edge can naturally
weaken/demote a concept via L3 on its next tick. The reconciler **never**
writes `confidence` / `plasticity` / `status`; that stays L3's alone.

## Invariants

- **Single writer.** Only L3 mutates `confidence` / `plasticity` /
  `status` / `promoted_at` / `last_lifecycle_*`. L2 only creates +
  reinforces evidence; L5 only reads. `evidence_count` /
  `distinct_source_count` are **edge-derived** and recomputed by any
  edge-mutating path (L2 reinforce, the L25 reconciler) — never a second
  writer of *confidence* state.
- **Single writer, second axis (L17).** Only the `ConceptDriftWorker`
  mutates `label` / `rationale`, and it never touches L3's fields. The
  two rules are deliberately symmetric: *what a belief is worth* and
  *how a belief is worded* each have exactly one owner. L2 stages a
  wording change as an event and stops; anything else that wants to
  rename a concept must go through the worker.
- **History is append-only and never pruned.** `concept_events` and
  `concept_learning_events` have no delete path anywhere in the app.
  Both snapshot their inputs (labels, evidence labels) at write time, so
  the record stays readable after the rows it describes are gone.
- **`retired` is revivable; `suppressed` (future) is terminal.**
- **Meta-confidence bounded by `min(bases)`.** A meta concept's
  confidence is clamped to the minimum of its base concepts', and a base
  status change marks its dependents due without resetting consumed-support
  or decay anchors, so a bounded later tick re-evaluates them. This is a
  batch-safe cascade for meta kinds such as tensions and generalizations.
- **Pure arithmetic over concept state.** The confidence / status math is
  arithmetic over a bounded row set; L3 is the only writer of *concept*
  state. The LLM / write touchpoints are all **inputs / side-channels**
  that never mutate concept state themselves: the **L9 contradiction
  detector** (read-only, rate-limited, per-tick-bounded), the **L15
  belief reviser** (writes only *memory* state — confidence / temporal
  fields — bounded + rate-limited), the `contradicts` disproof edge
  written alongside a confirmed contradiction, and the **L25 edge
  reconciler** (drops / repoints memory edges and recomputes edge-derived
  counts — never concept confidence / status).

## Shared engagement clock

The [`EngagementClock`](../app/core/infra/engagement_clock.py) is a
general primitive, not L3-specific. The **memory decay worker** uses it
too (behind `memory_decay_use_engagement_clock`, default on): a wall-clock
week of no turns applies ~0 decay; a week of heavy conversation applies
more, fairly, on shared experienced time. Calibration is one knob,
`engagement_seconds_per_day` (default "~1 active hour = 1 decay-day"),
recalibratable as usage settles.
