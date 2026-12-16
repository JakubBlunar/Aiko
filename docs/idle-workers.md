# Idle workers

See [How Aiko spends time while you're away](idle-life-quality-improvements.md)
for the path from an opportunity to a choice, a change in her room and a
possible mention in conversation.

## Idle-life behavioral history

Idle-life diagnostics retain structured events for 14 days in SQLite, separately
from the eight-entry conversational journal and the bounded household retry ring.
World settings has an **Idle life** section with a 72-hour default, filters,
pagination, expandable evidence and export of the visible events. REST
`/api/world/idle-life`, `/summary` and `/decisions/{run_id}` and the MCP tools
`get_idle_life_history`, `get_idle_life_summary`, `get_idle_life_decision` share
one read-only store. Queries never force workers to run. The event filter includes
rejected plans, options offered to the model, fallback decisions, and other kinds
recorded in the selected window. Rejection reasons appear in the collapsed timeline.
Object-specific review flags and resource changes use the room’s current item name
when available. The retained evidence keeps the item ID and drink batch.

Capture includes activity candidates/selection, model fallback, per-step receipts,
run outcomes, resource/state changes, scheduler holds and passive world workers.
Home effects are saved transactionally with their time-retained trace event;
exact retries do not duplicate it. Other before/after world deltas are explicitly
observational and can include concurrent edits. Direct worker/debug and
conversation-owned household effects are distinguished from scheduled activity.
New model-plan failures also record a content-free `plan_rejected` reason, such as
an unknown location, unsupported effect, invalid drawing or failed model call.
Older generic fallback events cannot establish which of those failures occurred.
Drawing choices receive the executor's stroke, coordinate and size constraints.

Unchanged admissions are compressed with minute heartbeats and five-minute
segments; gaps longer than 90 seconds start a new segment. A shared-situation
hold records its generation and inferred source message/time. Recording time and
retention use the real clock, independently of narrative/debug time. The UI shows
capture coverage and failed writes, not an invented account of offline time.
There is no historical backfill or new autobiographical-memory feed. Full
artwork and private reasoning are not copied into diagnostic events.

Restart is required to load the capture hooks. Fourteen days of history become
available as they are collected; a newly installed recorder has no evidence for
earlier days. Ordinary-use behavior still needs observation.

## Optional inspiration from concepts and conversations

Before a free choice, Aiko can see up to six completed steps from the
past 24 hours, oldest first. These include the steps of an idle episode
and confirmed household actions she took through chat. The journal covers
idle actions once. New chat receipts identify the actor and route. An
older receipt without that information, another person's action, a plan
or an interrupted entry contributes nothing. The planner sees short
activity labels, their age and their source. It can repeat, continue,
switch or rest. The weighted draw uses the same history with its existing
soft repetition cost. No extra model call, daily quota or forced switch.

When her available items include an intact draft of her own, craft terms
such as dialogue or scene can also match recent conversation. This uses
the existing sample and source limits. Writing gains no selection weight
and she can leave the draft alone.

For a selected sketch or revision, the idle planner accepts a drawing
in the writing slot if it passes the same strict drawing validator.
If both slots are filled they must independently describe the same
drawing. A household choice can never also save writing.

A revision supplies the full replacement page. The planner sees the
existing strokes and text. Page IDs, hashes and revision numbers stay
with the selected action, including when a drawing can be printed or
offered as a gift. Earlier pages remain inspectable by revision.

A sampled idle plan with room in the context budget and a new sketch on
its actual menu can offer a circle based on a recipient's sip from a
drink prepared for them within the past 24 hours. An untouched offer,
taking the cup and tea mentioned in chat cannot supply this reference.
Choosing `cup_rim` in `inspired_by` adds a 21-point first stroke to a new
sketch. The planner can ignore it. A saved selection consumes that sip
for future drawings. This adds no model call or activity weight. See
[Editable sketchbooks](aiko-room.md#editable-sketchbooks).

Activity and hobby planners can receive a small context bundle from Aiko's own
active concepts, relevant recent chat/memories, current project research and
actual saved writings/sketches. The consumer diets are `idle_activity` and
`idle_hobby`, scoped to Aiko. Concept evidence packets reject unavailable or
invalid support; interpretations remain explicitly tentative.

`memory.idle_life_context_enabled` defaults to true;
`idle_life_context_ratio` defaults to 0.5. Context is sampled independently of the
existing model-choice ratio. On the other half of choices, there is no added
context retrieval or prompt block. Even when offered, the model is explicitly
free to ignore every suggestion, do something unrelated or rest. Deterministic
selection receives at most a 1.25x preference multiplier and never loses unrelated
eligible choices. Optional daily intentions use occasional generic, executable
hints after real room needs; no conversation sentence automatically becomes a task.

The added bundle has a default 900-token ceiling (`idle_life_context_max_tokens`,
200-1400), further limited to 6% of a known worker context window. Transcript and
memory inputs are age-tagged; recent chat prefers 72 hours with a bounded seven-day
fallback. Candidate reads are capped at 160 messages and 64 memories per actual
decision, never per scheduler probe. Current reads avoid stale private excerpt
caches. Current project research can be older, but is labeled as search-excerpt
findings, not verified knowledge or completed creative practice.

The trace stores source IDs/versions, role, sampling mode and token estimates;
it does not copy the private passages. Model-reported `inspired_by` refs are
validated against offered IDs and recorded separately from context availability.
Neither offering nor attribution proves causal influence. Actual drawing/writing
still needs a validated payload and saved revision. Context capture adds no LLM
summarization call; research continues through its existing privacy/budget gates.

When writing is available, the idle planner may revisit one short passage that
disappeared between two of Aiko's saved drafts. She chooses whether it belongs
in a new work. If the same line appears there, inspecting the new piece shows
both wordings and the original, removal and reuse revisions. The comparison
allows a different line ending or capitalization. Paraphrases have no automatic
credit. The link records a textual connection, and leaves her motive open.

A saved exercise to end on an image can also accompany a short story,
poem or scene with a length constraint. A requested ending or explanation
takes priority. The exercise is optional and only comes from verified work.

The draft comparison for curiosity ignores whitespace changes when
finding a changed passage. The worker can cite a distinctive excerpt of the
new wording and recover the earlier passage from the verified pair. A
balanced pair of quotation marks around an exact excerpt or a lowercase
initial at the start of the passage can be resolved to the saved words.
Both citations retain the revision references and original spelling.

For a named writing, an explicit first or last sentence request compares
that sentence across saved revisions, even within a longer paragraph.
This uses simple punctuation boundaries. Asking for a line uses line breaks.

## Reviewing behavior and running isolated experiments

Window summaries stream the retained events to report autonomous steps, project
states/rotations, context offers versus model attribution reports, and resource
changes. Canonical household deltas and observational worker deltas overlap and
must not be added together. Scheduler heartbeat spans expose unconfirmed gaps;
missing or offline periods are never classified as successful inactivity.

Provisional review flags identify three reheats of the same drink without an
intervening sip, six lid changes without drink progress, an observed shared hold
of six hours, and upkeep dominating at least 12 recorded steps. Later progress
can resolve a sequence without erasing its history. These are review candidates,
not diagnoses, and do not change Aiko's choices. Revisions and quiet rest do not
fail a productivity test. World settings can open a flag's event and its linked
decision; MCP `get_idle_life_decision` also accepts an `event_id`.

Lifecycle outcomes preserve open/completed/interrupted beats and sleep stages.
Project IDs include their start timestamp, so returning to the same subject is
not silently treated as the same incarnation. Research counters remain distinct
from saved creative revisions. A journal entry carries its originating trace run;
`surfacing_offer` records the provider offer, not final prompt admission or proof
that Aiko actually mentioned it. Existing final prompt/cue accounting remains the
owner of those later stages.

The away-activity model's `model_options` event records whether its prompt
included optional inspiration, a daily intention or an ongoing interest.
The same event's `recent_steps` lists the last six activity keys at most
and their chat or idle origin, in the order shown. An empty list means no
recent steps were shown. Older events without this field are unknown.
This lets a reviewer check which activities followed a drink or recent
drawing without retaining chat, drawing contents or journal text here.
Drawing instructions distinguish the two axes of the page and separate
writing from drawing. Both payloads together still fail validation unless
they are identical drawings.
These flags contain no excerpt text. The [choice review](../scripts/review_self_choices.py)
combines them with the actual household actions offered to the model, available
activities, attribution and the completed step. Drawing can appear in the model's
options even when it is absent from the weighted candidates. A return counts
only when the recorded choice cleared those checks and an alternative activity
was available. The review can use an explicit reviewer judgment for older
records with missing fields. The existing room and journal context still shape
the choice, and an observed selection gives no independent evidence of motive.
Memory Story and the unfiltered `recall_self_history` timeline use these trace
checks for sketching, reading, writing, tending plants, making tea and stretching.
A completed activity can support a report of what happened. Repeated choices need
at least two independent, completed model selections with another activity family
available. A change needs at least two comparable choices in each half of the
retained 14-day window. Both activities must have been available on each comparable
occasion, with one consistently chosen earlier and the other later. Findings cite
the original run and event IDs. Missing cue records support only a completion report.

For each supported single-step activity, the away worker keeps the selected action,
alternatives, and original choice and completion event IDs in its pursuit note.
A delayed journal write carries the same evidence. Three independent episodes of
the same activity can propose a pursuit through the existing concept lifecycle.
Additional independent choices can reinforce it. Requested activities and choices
cued by an existing pursuit do not count toward that threshold. Older sketch
receipts remain readable. Older activity notes with no record of the choice do
not become evidence of a voluntary pursuit after an upgrade.

When asked what she has been into, Aiko can describe a recent change or a
supported active pursuit. A question about a named activity uses its own
history. For a question about why, Aiko checks the current owner's last 400
messages within 30 days for her own explicit English-language explanation about
that activity. For example, “I enjoy reading because I get to meet unfamiliar
characters” can explain reading. A later retraction withdraws that explanation.
Without one she can say she is still figuring it out.

“Are you still reading?” checks recent choices even when reading is an active
pursuit. If the comparable opportunities show a shift from reading to writing,
Aiko can say she chose writing when both were available. If reading was last
chosen in the earlier half of the 14-day window, she can date that observation.
With only an older pursuit, she remembers the habit and leaves its current
frequency open. A recent requested reading session supports saying she read.
These answers use the existing concept and trace records without changing them.
Direct pursuit questions use the recorded wording in chat. A follow-up that
could refer to either side of a reported shift can give each activity's own
explanation. Other conversation continues through the usual reply path.

To compare two recorded periods, run the review module against a SQLite backup.
Each pair of bounds includes the start and excludes the end, with an explicit
timezone.

```text
python -m scripts.review_self_choices --snapshot snapshot.db --target home_new_sketch --earlier 2026-11-12T00:00:00+01:00 2026-11-15T00:00:00+01:00 --later 2026-11-15T00:00:00+01:00 2026-11-18T00:00:00+01:00
```

The JSON report shows which retained autonomous runs support the pattern.
For runs that start in a window, it counts incomplete traces and runs that
finish at or after the window cutoff separately. A `null` comparison means
the retained windows contain too few eligible choices.

Use `--target sketching` to include new pages and revisions together.
`returns_by_action` shows their separate episode IDs. Count the distinct
`returns` for the total, since an episode can include both. Exact keys
still work. A printed copy, a gift or an idea for a drawing does not count
as drawing. The report measures observed choices and makes no inference
about enjoyment.

The standalone module runs against a **read-only SQLite backup**, in a disposable
child process under `.tmp-idle-life/run-*`, and removes its own scratch afterward:

```powershell
python -m app.core.world.idle_life_simulation --snapshot before.db --days 3 --seed 17
python -m app.core.world.idle_life_simulation --snapshot before.db --days 1 --shared-hold --no-sleep
```

Default simulation makes no model calls. It runs the normal away-activity,
garden, passive growth, home-maintenance and sleep workers with a virtual clock,
minute scheduler cadence and shorter open-beat/bath/parcel deadlines where needed.
It uses worker defaults and copied ongoing-interest/day-color state. It does not
reconstruct the full live conversation situation, topic graph, hobby/research
pipeline or all personality workers; its report states these limits.

Optional fresh model choices require an explicit local Ollama model and bounded
allowances. The model receives the normal optional-context provider against copied
SQL memories/concepts, without a writable memory store, embedding service or
external connectors:

```powershell
python -m app.core.world.idle_life_simulation --snapshot before.db --days 3 --model "your-worker-model" --max-model-calls 12 --max-model-tokens 24000
```

Only loopback Ollama endpoints are accepted. Calls are capped; token preflight
uses estimates and stopping also uses reported usage. Inference takes real time.
A stopped budget is reported as `model_budget`, not a completed simulated day.
`--context-ratio` and `--llm-ratio` support explicit experiments; both default to
0.5. No real model was called by the implementation checks: a local fixture HTTP
server validated the transport, copied context, saved work and budget stop.

For executor replay, first obtain a compatible database snapshot from **before**
the action. Explicitly export `get_idle_life_replay(run_id)` (or the REST decision
`/replay` endpoint), save that JSON, and run:

```powershell
python -m app.core.world.idle_life_simulation --snapshot before.db --replay decision.json
```

Replay requires matching world/source fingerprints and validates normal action
execution against the recorded RNG state/policy. It resolves and hashes the exact
saved writing/drawing revision on export, rather than copying private prompts or
reasoning into the trace. A partial episode exports only its completed steps.
Changed snapshots/code, missing work, tampered revisions and mismatching receipts
are rejected or reported as divergence. Replay establishes executor behavior for
those steps, not fresh model choice quality or full scheduler equivalence.

The parent process never advances its clock or constructs action workers against
the original database. Child entry also refuses paths outside its owned scratch.
Production memory, cues, tasks, artifacts, settings and notifications are untouched
by the experiment. Context and history ship together; disable
`memory.idle_life_context_enabled` temporarily only if a deliberate comparison is
wanted. Sampling/attribution counts alone are not evidence that context caused a
behavioral improvement. Evaluate at least several normal away periods after
restart, using the last 72 hours as the first review window.

## Shared household capabilities

The away-activity worker uses the same live home-action catalogue and executor
as conversation tools. The supported household loops cover reusable
drink vessels, tea/coffee/other recipes, temperature, sipping, washing, lids,
and bounded supply replenishment, plus bathroom routines with staged baths.
See [Household drinks](aiko-room.md#household-drinks-and-shared-actions)
for the object state and provisioning contract.

For a household activity the model selects a short, named choice from its
current menu. The worker binds that choice to the original action token. A
repeated target name is harmless only when it matches the selected item. An
unoffered choice, a second target or a simultaneous writing request rejects
the plan with a distinct reason in the idle trace. The weighted fallback uses
the catalogue's tokens directly. The executor revalidates inside its write transaction,
checks autonomous admission again, and saves mutations and a receipt together.
Only successful effects reach the away journal. Exact retries recover an
existing receipt; they do not repeat effects. These synchronous small steps
are not left open merely to simulate a longer activity window.

The legacy pot-only tea candidate is suppressed when a drink station is present
in the current scene. Existing reading, writing, garden visits, quiet rest,
conversation-owned room leases, and sleep admission retain their own contracts.
Drawing uses the same catalogue. The planner can choose its own subject.
It sees relevant saved revisions and must return bounded actual strokes.
Successful execution saves a page/revision before it can reach the away journal.
Fallback does not claim artwork without a draft. Other unsupported activities
still need implemented executors and worker context before they can be described
as completed experiences. See [Editable sketchbooks](aiko-room.md#editable-sketchbooks).

Virtual computer shopping, unpacking, storage, favorite protection and recoverable
disposal share that same catalogue. Model planning receives a bounded sample
across action families so a shelf of belongings cannot crowd all bathroom/drink
capabilities out of its context. The deterministic fallback also selects across
families. `home_maintenance` owns passive bin expiry, continues during sleep, and
never turns housekeeping into a fabricated personal activity or memory.

## Research grounding

The question writer can nominate a standalone public question for research.
Ideas for conversation, questions for the person and private reflections stay local.
For older untyped notes the worker checks the wording, then applies the same
outbound privacy filter. An existing current answer to the same public question
can resolve it without a search. An interrupted link can reuse its saved finding.

Similarity alone cannot collapse distinct public sources on insertion. The same
claim with matching source evidence can still be deduplicated.
Research reflections and fictional notes keep their original scope. Consolidation
leaves public sources intact, and topic summaries omit research reflections and
catalogue-only receipts. Concept review checks those boundaries again, including
through a concept used by another concept. An independent personal report can
still support a preference. Conversation summaries receive the same distinction
as writing guidance.

### Public catalogue access

**Settings → Memory → Knowledge** includes an optional Wikidata check, off
by default. Existing brain and worker search tools still decide whether to
search, apply privacy checks and respect their existing search budgets.
For a supported standalone question the extra service gets a public subject
and, on a match, one entity ID to resolve. Both lanes share a five-second
spacing limit and a bounded in-memory cache. A miss or temporary failure
falls through to the configured search. Enabling this can add latency and
external requests. Saving conversation searches has its own switch.

The first adapter handles English author, creator, director, composer,
performer, notable work and river mouth questions. It requires the exact
English page title and label, skips qualified or ambiguous credits and can
return one example of a notable work. It uses the
[Wikibase API](https://www.mediawiki.org/wiki/Wikibase/API).
Catalogue sentences are rendered from fields. They carry the statement ID,
property, both entity IDs and revisions, retrieval time and source link.
The retrieval date stays fixed on a cache hit. After 30 days the entry
remains inspectable but stops answering as current knowledge.

The public records live in the existing knowledge and curiosity finding
kinds. They have no automatic feed into personal concepts, broad similarity
recall or greetings. A named question can use an exact credit. A comparison
can use two credits within the existing grounding budget. Only a matching
property and target ID support a common link. The comparison itself is never
stored. The listing gives access to text. Aiko can like a title or imagine
a sound. The credit supplies no evidence of hearing a recording, having a
favorite or how two pieces sound. A research reflection alone cannot establish
a personal concept either.

A short personal question anchored to the current exchange is dropped
if it introduces a new weekday or numeric detail. Clock labels in the
prompt supply no evidence. This check cannot prove the interpretation
of a detail. It leaves independent subjects and older interests alone.

In an existing subject-curiosity turn, a mentioned work can offer one
related subject. The worker sees the catalogue entry before the exchange, so
Aiko can decide what she still wants to know from her own last thought. She
can pass or ask one public question. Once the related subject has been
pursued, repeating both work and credited name in the reply no longer
starts a generic topic draft in its place. A title alone still allows
ordinary conversation. Ordinary conversational notes still
require an explicit `Research:` prefix to become research. Both routes check
for a single direct English question. Fragments, multiple drafts and passes
create no research job. There is no second generation to fill in missing
words. These wording checks cannot establish that the draft kept every nuance.

A question she chooses has three days and
at most one search attempt. The worker checks that the original entry is
still current. A failed search stays unresolved, and the result cannot start
a chain. The question stays out of greeting suggestions. This adds no timer
or background model call. Turning the provider off stops new Wikidata requests.
Previously saved entries retain their normal local lifetime.

### Other search evidence


The fact-check queue records the exact proposition and its source revision. An
edit during a lookup invalidates the verdict. Independent public sentences in
a mixed note can be checked without changing the confidence of the whole note.
A repeated citation from the same host adds no further confidence. The shared
LangSearch account cooldown applies across workers and the fast chat tool.

The session checks both search providers against private reading material.
For exposed items it checks the normalised title, edition and author, plus
longer label words. For short selections it checks three-word sequences.
For whole books a local SQLite FTS5 index checks five-word sequences even
across passage boundaries and longer credit words even while stored away.
Shorter queries are checked as a whole. Common phrases can therefore block
an unrelated query. A match or a failed world-store check pauses the search
before provider dispatch. Provider changes preserve the check. It applies
while the material remains stored. It cannot catch every paraphrase or control
which model provider receives a reading prompt.

Public research admission checks simple author, translator, composer and
other credit relations in their source clauses. A conflicting model number
or a number borrowed from a different model's sentence can also veto a claim.
When a lookup passage lacks the requested credit role, the chat report treats
it as partial. These are limited checks. Similarity and an exact passage still
cannot prove arbitrary assertions.

Both idle research paths save bounded `research_evidence` (title, URL and the
search excerpt actually supplied to the model), retrieval time and supporting
excerpt indices alongside their findings. These are search excerpts, not full
articles. New admissions require an answer to the nominated question and a verbatim
supporting passage. Dated claims carry an effective date. An attributed opinion
retains its speaker. The Knowledge view preserves earlier evidence levels and links.
Older model completions without citations are
explicitly marked `unattributed`; a multi-result search does not automatically
attribute every finding to its first URL.

The standing hobby requests at most one pending public-subject question for its
current incarnation (`hobby_key` plus `hobby_started_at`). Those questions get
priority in the existing curiosity worker, sharing its privacy and search budget.
Hobby time gates pace requests; they no longer award completed lessons. Progress
advances only when a matching, evidence-bearing finding has been saved, and each
result ID is applied once. Unavailable research, failed calls and inconclusive
searches leave progress unchanged. Research progress uses "findings", not invented
chapters or measurements; simulated room activity remains a separate channel.

Project questions retain a bounded local `research_project` purpose (artifact,
description and kind). When the hobby worker next reuses a pending legacy question,
it adds missing purpose metadata without rewriting the question. This context is
supplied to distillation, never appended to the public search query. Project-scoped
distillation first decides usefulness for the original activity, then extracts a
supported answer. A literal `project_relevant=true` is required before saving or
resolving that question; missing, false or malformed verdicts remain inconclusive.
The purpose participates in source-revision checks and follows accepted findings.
Unscoped historical findings retain their earlier contract. Relevance is still a
model judgment: shared topic words and valid excerpt citations do not prove utility.

Successful project research stocks at most two optional `research_result` cues,
using the existing idle-thought prompt block and cue consumption accounting.
There is no forced announcement or return-from-absence requirement. At hobby
milestones, a concrete first-person diary entry links back to the saved research;
it reports what the excerpts suggested, rather than inventing a feeling or
claiming full-page reading. The brain's `read_diary` tool can inspect that entry
and the original research note. Sleep admission still pauses hobby and research.
Old timer-earned project counters are not presented as completed work and are
reset when the first result-backed advance arrives. Project rotation never
replaces a book's supplied contents with a proposed title.

A project with no recorded advance for seven days is put aside even if research
keeps retrying. A matching saved finding waiting to be applied takes precedence
over this stall exit. The standing prompt omits stalled projects before the idle
scheduler rotates them, age-tags saved findings, and treats an already discussed
project as background until there is new progress or the user asks. This is not
a hard limit on model mentions. Rotation also rejects close lexical rewrites of
recent project subjects across kinds (such as another numbered trial or a
different activity with the same subject phrase); arbitrary paraphrases can
still escape that check. Existing history and research are retained.

Aiko does most of her thinking when you are not looking. Roughly fifty
background workers grow the garden, decay memory salience, synthesise
concepts, resummarise threads, and pick what she was doing while you were
away. They all run on one scheduler thread, and the interesting question
is not *what* they do but *when* they are allowed to.

This document describes the scheduler as it works after P36. For the
config values themselves see [`configuration.md`](configuration.md); for
the backlog history see [P36](../backlog/personality/shipped/audit-2026-10-24.md#perf-p36).

- [The problem the old design had](#the-problem-the-old-design-had)
- [The quiet gate](#the-quiet-gate)
- [Sleep admission](#sleep-admission)
- [Anatomy of a tick](#anatomy-of-a-tick)
- [Pressure: what a worker reports](#pressure-what-a-worker-reports)
- [Urgency: how the scheduler ranks](#urgency-how-the-scheduler-ranks)
- [The two lanes](#the-two-lanes)
- [Idle depth](#idle-depth)
- [LLM contention grades](#llm-contention-grades)
- [Fit rules and anti-starvation](#fit-rules-and-anti-starvation)
- [Where pressure comes from](#where-pressure-comes-from)
- [Writing or migrating a worker](#writing-or-migrating-a-worker)
- [Observability](#observability)
- [Configuration](#configuration)
- [Turning it off](#turning-it-off)
- [Known gaps](#known-gaps)

## The problem the old design had

Every worker declared an `interval_seconds` and the scheduler ran it when
that much time had passed. That conflates two different questions: *how
long since this last ran* and *is there anything for it to do*. Plant
growth swept every plant hourly to usually promote none. Concept
synthesis waited out its interval while a hundred dirty clusters piled
up. Neither the worker's actual backlog nor the user's actual absence
entered the decision.

The budget had the same problem. `idle_worker_tick_budget_ms` was 6000
because, at the time it was written, one local Ollama served both the
chat path and the workers: a background generation stole the GPU, so the
budget was really a *contention* limit wearing a *time* limit's clothes.
It applied identically to a worker doing integer arithmetic on SQLite
rows and to one waiting on a 9B model, and it did not change when you
moved the worker route to a second backend and there was nothing left to
contend over.

So the current design asks workers what they need, and sizes the budget
by what it is actually protecting.

## The quiet gate

Before any of the below matters, the scheduler has to be allowed to run
at all. `SessionController._is_user_idle` says no when:

- Live (voice) mode is on. The speaking-window scheduler is already
  using that time.
- A turn is in progress.
- Less than `idle_worker_quiet_threshold_seconds` (default 20s) has
  passed since the last user activity.

The gate is checked at the top of each tick *and* between workers inside
a tick, so if you come back mid-tick the scheduler stops admitting new
work immediately. The worker already running is **not** cancelled — it
finishes, and your message queues behind it. That is a deliberate
trade: killing a half-written concept synthesis costs more than making
you wait a moment, and bounding that wait is what the fit rules below
are for.

## Sleep admission

Sleep is a second, observable admission gate applied per worker. A worker
declares `sleep_policy = "continue" | "pause" | "sleep_only"`; unclassified
workers default to `pause` unless their established maintenance name appears
in the conservative continue allow-list.

- `pause` covers waking-life producers and world movers: diary, away activity,
  circadian settle, hobbies, outings, garden visits, room evolution/notices,
  and proactive cue generation.
- `continue` is for non-experiential upkeep such as vitality, retention, RAG,
  memory/concept lifecycle and concept synthesis, weather observation, plant
  time, and day color. Synthesis still obeys its normal demand and lane budget.
- `sleep_only` currently owns episode-bound dream generation.

`SleepLifecycleWorker` itself is compute-only and continues so it can advance
`winding_down`, expire a nap, or settle `woken` back to sleep. Scheduler status
reports each worker's policy and `sleep_suppressed` result. A message can still
receive a short sleep-talk reply; typed and voice proactive speech remain
suppressed until the durable state leaves `asleep`.

## Anatomy of a tick

The scheduler thread wakes every `idle_worker_wake_seconds` (default
30s). One tick, in order:

1. **Quiet check.** Bail if the user is around.
2. **Classify depth and contention.** How long has the user been gone,
   and does background LLM work fight the chat path? These two set the
   size of the two lane budgets for this tick.
3. **For each registered worker:** apply `is_ready()` as a hard veto,
   then call its `demand()` probe, then run `evaluate_admission` to get
   a verdict — admit or not, at what urgency, in which lane.
4. **Rank the admitted set** lane-major, urgency descending, oldest
   `last_run_at` breaking ties.
5. **Drain** in that order, charging each run's actual wall time against
   its lane, stopping a lane when it runs dry and the whole tick if the
   user returns.

Everything is sequential on the one thread. Multiple workers per tick
comes from fitting them into the budget, not from concurrency — see
[Known gaps](#known-gaps).

## Pressure: what a worker reports

A worker may implement `demand()`, returning a `WorkSignal`:

```python
@dataclass(frozen=True, slots=True)
class WorkSignal:
    pressure: float      # clamped to [0.0, 1.0]
    reason: str = ""     # free text, shown in the status tool
    needs_llm: bool = False
```

`pressure` is "how much work is pending": 0.0 means nothing, and the
worker is not admitted at all. `pressure_from_count(n, saturation=k)` is
the usual way to produce it — zero backlog gives 0.0, and *any* backlog
starts at 0.5 so a single pending item still clears the default
threshold on its own, with `saturation` setting where the worker counts
as fully loaded for ranking purposes.

`needs_llm` is per **run**, not per worker, because that is where the
knowledge lives. `ConceptSynthesisWorker` only calls a model when its
signature diff found dirty clusters. `IdleAwayActivityWorker` rolls
`away_activities_llm_ratio` per beat and is often pure template. A
static per-worker flag would be wrong for both.

The probe must be far cheaper than `run()` — a `COUNT`, a `kv_meta`
read, an in-memory mirror scan. The scheduler keeps an EMA of each
probe's wall time, warns when a single probe passes 50ms, and once the
EMA passes 50ms stops probing that worker entirely and drops it back to
interval scheduling. Probing that is not much cheaper than doing turns a
scheduling win into a per-tick tax.

When a demand probe returns `None`, raises, or exceeds its timing budget
and is skipped, the worker can run on its first tick and then only after
its configured interval. The scheduler records `interval_fallback` and
charges the run to the LLM lane. Workers without a probe keep their own
readiness rules.

## Urgency: how the scheduler ranks

```
urgency = 0.7 * pressure + 0.3 * staleness
staleness = clamp(seconds_since_last_run / interval_seconds, 0, 1)
```

Pressure dominates, because serving real backlog first is the whole
point. Staleness is the minority term that keeps a persistently
low-pressure worker from being starved forever by noisier neighbours.

`interval_seconds` still exists but has been **reinterpreted as a
heartbeat**, not a cadence. It does two jobs now: it is the denominator
of staleness, and it is a liveness backstop — once a worker is a full
heartbeat overdue it is admitted regardless of pressure, so a broken
probe degrades to the old behaviour instead of silencing the worker.

Underneath sits an anti-thrash floor, `min_interval_s = max(wake_seconds,
interval_seconds * min_interval_ratio)`. Below that floor a worker is
refused no matter how much pressure it reports. Deriving it from the
heartbeat is what lets one ratio serve intervals spanning three orders of
magnitude: at the defaults, a 30-second `gap_resolver` floors at one
tick while an 86400-second `topic_graph_rebuild` floors at 2.4 hours.

The admission verdict carries a reason, which is what the status tool
reports: `first_run`, `pressure`, `heartbeat`, `legacy` (admitted), or
`idle`, `floor`, `below_threshold`, `lane_full` (not).

## The two lanes

Each admitted worker is charged to one of two budgets:

| Lane | Budget key | Scaled by |
| --- | --- | --- |
| `compute` — no LLM call | `idle_worker_compute_budget_ms` | idle depth |
| `llm` — will call a model | `idle_worker_tick_budget_ms` | idle depth **and** contention grade |

The split exists because the original 6000ms was protecting a GPU, and a
worker doing arithmetic is not competing for one. Compute drains first
within a tick, so cheap work is never stuck behind a multi-second
generation or pushed to a later tick by one. That ordering costs the LLM
lane almost nothing, since compute work is milliseconds.

This is also the answer to "can we run the non-LLM ones in parallel" —
lane-major ordering gets most of that benefit without any of the
thread-safety problems. See [Known gaps](#known-gaps).

## Idle depth

The longer you have been gone, the less a long tick costs you and the
more there is to catch up on. Both lanes scale by a multiplier keyed on
seconds since your last activity:

| Tier | Up to | Multiplier |
| --- | --- | --- |
| `just_left` | 5 min | 1x |
| `away` | 15 min | 3x |
| `long_away` | 1 h | 6x |
| `overnight` | — | 10x |

`just_left` is deliberately 1x, so shallow idle behaves exactly as it
did before P36 and the risk of the new machinery is confined to windows
where you are demonstrably not there.

Depth is the max of the in-process monotonic elapsed time and the
wall-clock gap since a timestamp persisted to `kv_meta` on every user
activity. The monotonic value is the trustworthy one while the process
lives; the persisted one is what rescues depth after a restart
mid-absence, which would otherwise reset an overnight gap to zero and
throw away exactly the window worth using.

`idle_worker_depth_max_multiplier` caps the whole table; set it to 1.0 to
disable depth scaling without touching anything else.

Depth changes emit an INFO `idle_workers depth:` line even when no workers are
due. It reports the tier transition, effective budgets, contention, and sleep
state. Routine tick summaries remain DEBUG; a quiet INFO log does not mean the
idle clock stopped. Only conversation turns reset this clock, not window focus
or desktop activity frames.

## LLM contention grades

Whether the LLM lane may take its depth multiplier depends on how badly
worker LLM calls actually fight the chat path. The grade is derived per
tick by comparing the `main_chat` and `worker_default` routes, so
editing the route table in the settings drawer widens or narrows the lane
on the next tick rather than the next restart.

| Grade | Topology | Effect |
| --- | --- | --- |
| `none` | Different backends, or either side is not local Ollama | Full depth multiplier |
| `queueing` | Same local Ollama, same model | Full depth multiplier |
| `swapping` | Same local Ollama, **different** model | Pinned to 1x through `just_left` and `away` |

`swapping` is the destructive case: Ollama evicts the chat model to load
the worker model, so one background call can cost your *next* turn a full
model reload even with a 30-minute `keep_alive`. Pinning it at shallow
depth means a returning user never pays that. From `long_away` on the
reload amortises against a long absence and the lane opens up.

`none` and `queueing` currently behave identically. They are kept as
separate grades because they are diagnostically different — the status
tool tells you which one you are in — and inventing a behavioural
difference just to justify the third name would be worse than admitting
there is not one yet.

A missing `worker_default` route reads as `queueing`, because the
controller then serves workers from the chat client itself — literally
the same model on the same endpoint.

Auto-detection normalises loopback aliases (`localhost` and `127.0.0.1`
are the same GPU) and errs toward the stricter grade whenever the
comparison is ambiguous, such as a missing route or an unrecognised
provider. A wrong guess in that direction costs some background
throughput; the opposite mistake costs your first token.
`idle_worker_contention_override` forces a grade for the cases where the
topology lies, such as a "remote" endpoint that is really the same box.

## Fit rules and anti-starvation

A worker starts only if its estimated cost (an EMA of its own past runs,
or 250ms if it has never run) fits what is left of its lane. The
exceptions matter, because the pre-P36 rule exempted the first worker of
every tick from the budget entirely — which meant a worker averaging 45
seconds was admitted on every single tick, and `tick_budget_ms` bounded
only slots two onward. Since a returning message queues behind whatever
is running rather than cancelling it, that unbounded first run was the
real worst-case wait.

So the first-slot exemption now applies only from the `away` tier on,
with two escape valves so the tightened rule does not become a trap:

- **A worker that has never run is always exempt.** It has no measured
  cost, and refusing it on the strength of a guessed estimate would mean
  never measuring it — it could be excluded permanently.
- **Past three heartbeats, admit regardless.** Someone who checks in
  every few minutes pins depth at `just_left` indefinitely, and without
  this a long worker would never see a tick it fits in.

## Where pressure comes from

Every registered worker implements `demand()`. Grouped by the shape of
the signal:

- **Cue producers** (eleven: `curiosity_seed`, `forward_curiosity`,
  `associative_wander`, `curiosity_gradient`, `interest_drift`,
  `knowledge_gap_notice`, `dormant_interest`, `self_callback`,
  `wellbeing_concern`, `shared_ritual`, `concept_hypothesis`) all report
  the same shape — the
  deficit between the pending rows on their shelf and
  `CuePolicy.inventory_target` — and get it from
  [`CueProducer`](../app/core/proactive/cue_producer.py) rather than
  writing it out; see [`cue-pool.md`](cue-pool.md).
- **World and thinking** (nine: `plant_growth`, `garden_visit`,
  `circadian_settle`, `room_evolution`, `away_activity`, `weather`,
  `concept_lifecycle`, `concept_synthesis`, `concept_consolidation`)
  count what is due or dirty.
- **Backlog counters** (six: `memory_decay`, `memory_promotion`,
  `task_cleanup`, `gap_resolver`, `concept_edge_integrity`,
  `topic_graph_rebuild`) count rows waiting on a `SELECT` or an
  in-memory mirror walk.
- **Staleness / deficit probes** (twelve: `day_color`, `vitality`,
  `affection_style_decay`, `humor_style_decay`, `mood_drift`,
  `schedule_learner`, `wants_ledger`, `voice_adoption`,
  `growth_witness`, `aspiration_momentum`, `tension_cue`,
  `promise_followthrough`) read a watermark or dry-run their own
  decision and report the gap.

The last group is where the probes needed the most care, because their
`run()` is a decision rather than a queue drain. Three patterns cover
them: a read-only twin of the mutating path (`vitality`'s
`peek_baseline`, the `_peek_decay` on both style workers), a shared
`_select()` / `_evaluate()` that `run()` also calls so probe and run can
never disagree, and a cheap upstream gate that short-circuits an
expensive scan (`voice_adoption.promotion_blocked`, `schedule_learner`'s
new-message `COUNT(*)`). Measured on a 3.3k-message / 1k-memory install,
the slowest of them is `memory_promotion` at ~0.5 ms — two orders of
magnitude under the 50 ms probe budget.

The nineteen LLM workers came last, and they needed a different kind of
probe from the compute batch. A compute worker's backlog is a number you
can `COUNT`; an LLM worker's is usually "is there anything new worth
spending a generation on", which is not the same question. Four shapes
cover them:

- **Real queues** (`idle_fact_checker`, `idle_curiosity`, `follow_up`,
  `topic_label`, `topic_digest`, `idle_knowledge`,
  `hypothesis_proposer`) genuinely have something to count — pending
  claims, open questions, plans inside their window, unnamed clusters,
  undigested clusters, queued research, and for the last one the
  shortfall of live hypotheses against `hypothesis_max_open`. These are
  the compute pattern with `needs_llm=True`. `hypothesis_proposer` is the
  clearest case for reporting the shortfall rather than being caught by a
  cap afterwards: a full shelf means the LLM call it would have made
  produces nothing but rejections.
- **New-material watermarks** (`belief`, `promise_extraction`,
  `memory_consolidation`, `memory_conflict`, `thread_resummary`) re-mine
  the same window every interval, so their honest signal is how much has
  arrived since they last looked.
  [`ChatDatabase.count_messages_since`](../app/core/infra/chat_database.py)
  is the shared primitive for the transcript miners; the two memory
  sweepers count rows created after their watermark instead, because the
  true backlog (how many near-duplicate *clusters* exist) needs the
  all-pairs cosine pass that is most of `run()`.
- **Binary "a run is owed"** (`diary`, `hobby`, `world_notice`,
  `knowledge_map_reflection`, `goal` on its bootstrap branch) have no
  backlog at all — either the cooldown has expired and there is context
  to write about, or there is not. These report a flat pressure and lean
  on their hard vetoes.
- **Pure heartbeat** (`persona_regression`) reports `0.0` forever and is
  admitted only by the liveness backstop. Replaying golden turns to
  check for drift has no backlog to be behind on, and saying so is more
  honest than inventing a number.

Two things bit this batch that did not bite the compute one. First, the
cooldown-gated workers had accumulated their gates *inside* `run()` as
early returns, so migrating the interval out of `is_ready()` left them
with nothing to veto on and they woke every heartbeat to no-op — the
same failure as (4) below. Each grew a read-only `_blocker()` /
`_next_move()` / `_trigger()` helper that both `is_ready()` and `run()`
call, so the two can never disagree. Second, several of these hold a
force flag (`_forced`, `_force_next`) that `run()` consumes; a probe
must **peek** at it, never clear it. That has a test each.

`needs_llm` earns its keep here: `hobby` only composes a seed when it
starts or rotates, `follow_up` writes its cue from a deterministic
summary when no worker model is wired, `topic_label` and `topic_digest`
re-apply cached labels without a generation. A static per-worker flag
would charge all four to the LLM lane on every run.

For a dated plan, the [follow-up worker](../app/core/proactive/follow_up_worker.py)
checks the original user messages cited by the memory for an explicit request
to let the speaker bring back the news. It skips those drafts and rechecks
queued cues at delivery, including a linked outcome, a removed source or
a new message already discussing that event. A draft can be prepared half
an hour in advance. It waits for the scheduled time. An optional question
creates no obligation to report back, and elapsed time leaves the outcome open.

## Writing or migrating a worker

Implement `demand()`, and split the existing `is_ready()` in two. Hard
vetoes stay: feature flags, cold-start guards, rate limiters, anything
that means "must not run, full stop". The
`default_is_ready(self.interval_seconds, …)` timing check **moves into
the probe**. Leaving it in `is_ready()` vetoes the worker before its
pressure is ever read, silently disabling the mechanism for it — this is
the one mistake that fails quietly.

`PlantGrowthWorker` is the smallest complete example:

```python
# app/core/world/plant_growth_worker.py, abridged
class PlantGrowthWorker:
    """Promote one stage per due plant per sweep."""

    name = "plant_growth"

    def is_ready(self, *, now, last_run_at) -> bool:
        # No hard veto: this worker has no feature flag and no cold-start
        # guard. The interval that used to gate here is now the heartbeat
        # and the demand() probe decides the rest (P36).
        return True

    def demand(self, *, now, last_run_at) -> "WorkSignal | None":
        # ... the same walk run() does, minus the writes ...
        due = sum(1 for item in plants if stage_promotion_due(item, now=now))
        return WorkSignal(
            pressure=pressure_from_count(due, saturation=3),
            reason=f"{due} due",
        )
```

Note `stage_promotion_due`: extracting a read-only predicate from the
mutating `promote_stage` was necessary because `list_items` hands back
live mirror references, so the naive probe would have promoted the
plants it was only supposed to count. **A probe must not mutate.** If
the cheap read does not exist yet, factor it out of `run()` rather than
letting the probe call the mutating path.

That rule is enforced registry-wide:
[`scripts/audit_demand_probes.py`](../scripts/audit_demand_probes.py)
walks every `demand()` in `app/core` for writes, budget spends, and
model calls, and `tests/test_demand_probe_audit.py` runs it in the
suite. A probe-local memo is the one legitimate exception and goes in
that script's `ALLOW` list with a reason.

Other things worth knowing:

- Set `needs_llm` from the same condition `run()` will use to decide
  whether it calls a model. Guessing pessimistically wastes LLM lane;
  guessing optimistically puts a generation in the compute lane.
- Return `None` from a probe that fails. Exceptions are caught and
  treated the same way, but returning is cheaper and clearer.
- Give `reason` something short and specific (`"12 stale"`, `"cooldown
  4m"`). It is displayed verbatim in `probe_idle_worker_demand` and is
  usually the fastest way to see why a worker is or is not running.
- Keep `interval_seconds` meaningful. It is no longer the cadence, but
  it is still the staleness denominator, the heartbeat backstop, and the
  basis of the anti-thrash floor.

**The rule for removing config keys:** a deleted config key must be
replaced by the worker *knowing* something, not by a hardcoded constant.
That is the bar for retiring the remaining `*_interval_seconds` and
`*_per_hour_cap` keys.

### Five ways a probe goes wrong

The first four were found by reading a single 35-minute log after the
P44 compute batch shipped, and none of them failed a test — the worker
behaved correctly, it just ran at the wrong rate. **Check a migration
against a real log**, not only against the suite: tally runs per worker,
divide by wall time, and compare with the configured interval. Anything
running faster than its interval had better be doing work every time.

**1. Pressure that means "nothing is blocking me".** `pressure` answers
*is there work*, not *am I allowed*. `promise_followthrough` reported
`1.0, "slot free"` when its cue slot was empty and its cooldown spent —
both true almost always — and then its scan found nothing to arm. Full
pressure plus any staleness clears the threshold immediately, so the
worker landed on the anti-thrash floor: it ran every 91 s against a
900 s interval and did nothing 21 times out of 21. The two gates are
now vetoes in `is_ready()` and the probe counts promises old enough to
ask about, via a read-only twin of the scan (`_survey`, which counts
where `_scan` also stamps overdue rows as dropped).

**2. Pressure floors on a continuous quantity.** `pressure_from_count`
and `pressure_from_deficit` floor at 0.5 on purpose: one pending item
should clear the threshold on its own, because a *discrete* backlog of
one is real work. Copying that floor onto a continuous signal pins the
worker at 0.5 forever. `VitalityWorker` reported `max(0.5, gap)`
whenever recovery would move the energy at all — but recovery is
asymptotic, so it always moves by more than the epsilon, and a 900 s
worker ran every 91 s. It now reports the size of the *pending
correction*, zero below a move nothing downstream would notice. For a
continuous quantity, scale pressure by the quantity and return **0.0**
below the smallest change anyone can observe.

**3. Staleness returned as pressure.** Urgency is
`0.7 * pressure + 0.3 * staleness`, so a probe that returns its own
staleness collapses that to `urgency = staleness` and the worker is
admitted the moment staleness crosses the threshold — at
`0.35 × interval`, every time, for any interval. `WeatherWorker` did
this and turned a 30-minute cadence into a 10-minute one against a
public API. If the thing you actually care about is age, report pressure
from age *past* the interval, not age scaled by it —
`compute_staleness(elapsed - interval, interval)` rather than
`compute_staleness(elapsed, interval)`, which is what it now does.

**4. A hard veto demoted to zero pressure.** The heartbeat is checked
**before** pressure in `evaluate_admission`, so `pressure=0.0` does not
stop a worker whose interval has elapsed — it only deprioritises it.
That is deliberate (liveness when a probe is broken), and it is why
"there is provably nothing to do" belongs in `is_ready()` and not in the
probe. `IdleGapResolver` moved its empty-store check into `demand()` and
went from never running to waking every 30 s to report `no_open_gaps`,
59 times in 35 minutes. Keep the veto; let `demand()` rank the non-empty
case.

A useful sanity check for the first three, since none of them failed a
test: take the pressure your probe reports in the *typical* state, feed
it and the staleness at the anti-thrash floor into
`compute_urgency`, and confirm the result is below the threshold. If it
is not, the worker will run at its floor rather than its heartbeat.
`tests/test_vitality_worker.py` does exactly this.

**5. A saturation that pins the probe at 1.0.** The second argument to
`pressure_from_count` is *where fully loaded is*, and picking it badly
throws away the ranking the probe exists to provide. Two ways to get it
wrong, both caught while writing tests for the LLM batch:
`pressure_from_count(active, saturation=active)` divides by its own
numerator, so `goal`'s reflection branch reported 1.0 for a shelf of one
and a shelf of five; and saturating at the value that *triggers* the
work — `thread_resummary` used its own `message_interval`, the very
threshold `_should_redraft` fires on — means a worker is at 1.0 the
instant it becomes due. Saturation must be a bound the backlog can sit
*below*: a capacity (`max_active`), a per-run drain (`max_per_run`), or
a multiple of the trigger.

## The answer budget when a worker thinks

A worker that passes `think=True` to `OllamaClient` is asking for two
completions out of one budget: the reasoning trace and the answer. They
share `num_predict`, and the trace comes first, so a `num_predict` sized
for the answer produces **no answer at all** — Ollama returns
`done_reason="length"` with empty content, which most callers cannot tell
apart from "the model had nothing to say". Measured on `qwen3.6:27b`, a
routine extraction thinks for 1.6k–5.1k tokens (median 2.4k) before it
writes anything.

Two mechanisms handle this, both in the client, so a worker only chooses
`think` and its own answer budget:

- **`think_num_predict_headroom`** (default `8192`) is added to
  `num_predict` on any `think=True` call. It is a ceiling, not a spend —
  raising it costs nothing on calls that finish early.
- **The no-think retry.** An empty answer at the length cap with thinking
  on is re-issued once with `think=False`, in `chat`, `chat_json`,
  `chat_with_tools` and `chat_stream`. Same model, same `format`, same
  options.

Both fire with a `WARNING` naming the surface, so `rg "thinking starved"
data/app.log` tells you which workers are relying on the backstop. A
surface that appears there regularly should either get a bigger
`num_predict` or stop thinking: the trace costs ~35 s against ~2.5 s
without, and for extraction work it has been measured reaching the same
verdict either way. **`think=True` is worth it for judgement calls, not
for reformatting.**

Before this was handled at the client, 98 calls across 10 surfaces had
returned empty answers, and the two workers most affected wrote nothing at
all for eight and ten weeks respectively (H27 in
[`health.md`](../backlog/personality/health.md)).

## Thread-note prompt budget

The thread-note worker uses the maintenance route's configured context window and
reserves 320 tokens for its response. It keeps the most recent whole messages in
chronological order and includes older summaries or notes when they fit without
displacing fresher messages. If the route changes while the request is queued,
the worker defers so the next attempt can pack against the new route. When
the route leaves its window unspecified, the shared packer uses 4,096 tokens.

## Observability

Every tick that had due workers logs one line:

```
idle_workers tick: ran=2 due=7 admitted=3 skipped_budget=1 tick_ms=412
  depth=away(1204s) contention=queueing compute_ms=18000 llm_ms=18000
  compute_spent_ms=409 llm_spent_ms=0 skipped_compute=0 skipped_llm=1 skipped_cap=0
  names=plant_growth,concept_lifecycle
```

`due` counts workers that passed `is_ready()`; `admitted` counts those
the demand evaluation actually accepted. A large gap between them is the
mechanism working — workers were asked and said they had nothing to do.
`ran` below `admitted` means a lane filled up, `max_per_tick` was hit,
or the user came back mid-tick (which also appends `stopped_early=1`).
The two `spent_ms` fields sum worker runtime in each lane. They exclude tick
overhead. The three `skipped` fields give the lane budget and global run cap
contributions to `skipped_budget`.

Four MCP debug tools, over the server at `http://localhost:6274/sse`:

- **`get_idle_workers_status`** — the full picture. Header gives
  `idle_seconds`, `idle_depth`, `depth_multiplier`, `contention`, and
  both effective lane budgets after scaling. Per worker: `demand_aware`,
  `last_pressure`, `last_urgency`, `last_admit_reason`, `last_lane`,
  `last_probe_reason`, `avg_probe_ms`, `min_interval_seconds`, plus the
  older run/error/duration fields.
- **`probe_idle_worker_demand`** — ask one worker (or all of them) for a
  signal right now, without running anything. The first thing to reach
  for when a worker is not firing.
- **`force_idle_worker`** — run any registered worker once, bypassing
  every gate. Ignores quiet, readiness, pressure, floors, and lanes.
- **`inspect_idle_workers`** — the older, terser run-state dump.

A few workers also have their own force tool, which is worth preferring
when one exists because it returns that worker's own stats rather than a
generic run record: `force_hypothesis_invention` and
`force_hypothesis_ask` for the two L30 workers (`hypothesis_proposer` and
`concept_hypothesis`), whose output is mostly *rejection* counts and so
says more than "it ran". Both are also driven from Settings → Memory →
Hypotheses; see [`hypotheses.md`](hypotheses.md).

Two useful tricks when testing depth and contention by hand: idle depth
reads a `kv_meta` key (`idle.last_user_activity_at`), so backdating that
row simulates an absence without waiting for one; and the contention
grade is recomputed per tick from the route table, so pointing
`worker_default` at a different model on the same Ollama flips you into
`swapping` on the next tick.

## Configuration

All under `memory.` in `config/default.json`. Full descriptions in
[`configuration.md`](configuration.md).

| Key | Default | What it does |
| --- | --- | --- |
| `idle_worker_wake_seconds` | 30 | Tick period |
| `idle_worker_quiet_threshold_seconds` | 20 | Quiet gate |
| `idle_worker_tick_budget_ms` | 6000 | LLM lane base budget |
| `idle_worker_compute_budget_ms` | 6000 | Compute lane base budget |
| `idle_worker_max_per_tick` | 0 | Hard cap on runs per tick (0 = unlimited) |
| `idle_worker_pressure_enabled` | `true` | Master switch for demand-driven scheduling |
| `idle_worker_urgency_threshold` | 0.35 | Minimum urgency for pressure-based admission |
| `idle_worker_min_interval_ratio` | 0.1 | Anti-thrash floor as a fraction of heartbeat |
| `idle_worker_depth_max_multiplier` | 10.0 | Cap on depth scaling (1.0 disables) |
| `idle_worker_contention_override` | `auto` | Force a contention grade |

## Turning it off

`memory.idle_worker_pressure_enabled: false` restores the pre-P36 tick
exactly: one budget, oldest-first ranking, no probes, slot one exempt
from the fit check at every depth. The legacy path is kept verbatim
rather than emulated, so it is a genuine escape hatch if demand-driven
scheduling misbehaves.

Softer options: set `idle_worker_depth_max_multiplier` to 1.0 to keep
demand ranking but pin budgets at their base sizes, or set
`idle_worker_contention_override` to `swapping` to keep the LLM lane
conservative while letting compute scale.

## Known gaps

- **Nothing has been read back off a log since the last two batches.**
  Every worker reports demand now, and the four mis-rated probes the
  first log turned up are fixed, but both of those statements rest on
  the suite — and a miscalibrated probe is precisely the bug the suite
  does not catch. The next long session's `app.log` wants the same
  runs-per-worker tally: divide each worker's run count by wall time
  and compare against its configured interval.
- **LLM/web spend caps stay.** [P45](../backlog/personality/shipped/perf.md#p45-retire-the-per-hour--per-day-caps-in-favour-of-satisfaction)
  retired the remaining *speaking* daily-count caps (world notice, away
  activities, idle seed, outing, diary) in favour of demand + cooldown.
  The `*_per_hour_cap` / `*_per_day_cap` keys on fact-check, idle
  curiosity searches, consolidation, and the rest bound API spend, not
  how often she talks, and live on `FactCheckRateLimiter`.
- **[P46](../backlog/personality/perf.md#p46-parallel-compute-lane-drain)**
  — the compute lane drains sequentially. True parallelism is blocked on
  shared mutable state, notably the `WorldStore` in-memory mirror and
  SQLite connection affinity; lane-major ordering was the cheap way to
  get most of the win.
