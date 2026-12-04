# Performance and observability

Reviewed 4 December 2026 against checkout `8d1cbd00`. The
[turn timings, worker records and storage census](../reviews/performance-2026-12-04.md)
prioritize P56 for chat latency and P11 for worker output. The P49 retention trial
supports keeping the current history. P52 awaits ordinary conversations. The [October audit](shipped/audit-2026-10-24.md)
preserves the earlier dispositions.

## P7. Typed-mode prefetch parity with voice

**Status: Open implementation.**

**Implemented / available:** Voice RAG prefetch and composing-presence frames exist.
The context builder skips memory retrieval for the turn when its shared query embedding
fails and RAG uses that same embedder. When RAG uses a different embedder, its fallback
still runs. The next turn can try the shared embedder again.

**21 Nov 2026 baseline:** The live prefetcher reported 50 lookup misses and zero submissions.
Across 50 recent completed turns, median context-region time (`rag_lookup_ms`) was 953 ms
and median time to first token was 1,846 ms. The context-region timer includes embedding,
retrieval and context selection. `context_stage_ms` now reports the cost of archive lookup,
prefetch, the shared query embedding, memory candidates, graph candidates, selection, and
rendering in the turn log and last-turn diagnostics. Compare ordinary turns before estimating
how much typed prefetch could save.

The 30 November review closes the embedding-share measurement. On 65 ordinary
turns, query embedding took a median 113 ms and graph candidate gathering
took 623 ms. The typed client sends composing presence without draft text.
[Timings and scope](../reviews/ordinary-use-checkpoints-2026-11-30.md#p7-and-p16-where-time-went-on-ordinary-turns)

**Remaining:** Add bounded cancellable typed-draft prewarm with explicit privacy/opt-out behavior.
Composing status alone is not draft prefetch.

**Source check:** [rag_prefetcher.py](../../app/core/rag/rag_prefetcher.py),
[session_controller.py](../../app/core/session/session_controller.py),
[ChatView.tsx](../../web/src/features/chat/ChatView.tsx).

<a id="p11-reclaim-background-worker-num_predict-from-reasoning-leakage"></a>

## P11. Measure worker reasoning-token overhead on the actual route

**Status: Partial.**

**Implemented / available:** Worker routes and provider reasoning controls/telemetry exist; visible
thinking is filtered. Debug-level JSON completion logs now identify the worker surface and report
completion and reasoning tokens on OpenAI-compatible routes. Ollama estimates the thinking tokens
when separate trace text is available. Missing accounting is reported as unknown.

The retained logs had two Ollama cap records with no thinking-token breakdown. The 50 recent
prompt-cache records describe chat completions, so they do not measure the worker route.

**December decision.** Keep native reasoning off and the 8,192 cap for concept synthesis.
Across six paired user-boundary trials per mode, median generation rose from 1.30 s to
34.96 s with thinking on. It did not improve stored source attribution. Both settings
assigned another person's request to the user. [Cases and acceptance criteria](../reviews/performance-2026-12-04.md#p11-paired-concept-worker-replay).

**Remaining:** Attribute a fresh ordinary-use truncation using the per-attempt surface,
budget, finish, answer and thinking character counts. All twelve small replay calls
finished normally. The ten historical caps could have a different cause.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p11).

**Source check:** [relationship_pulse.py](../../app/core/relationship/relationship_pulse.py),
[curiosity_worker.py](../../app/core/proactive/curiosity_worker.py),
[promise_extractor.py](../../app/core/memory/promise_extractor.py),
[dream_worker.py](../../app/core/proactive/dream_worker.py),
[conversation_arc.py](../../app/core/conversation/conversation_arc.py),
[agenda.py](../../app/core/goals/agenda.py).

## P16. Post-turn inner-life blocks the brain loop

**Status: Partial.**

**Implemented / available:** `post_turn_ms` measures the inline cascade separately from reply
time. It now reports embedding provider calls, provider time and shared-request wait time.
Cue settlement requests a combined turn embedding only when a whole-turn cue has a vector to
compare. Multiple cues share that vector, and the gap resolver can supply it from its cache.

The 25 slow typed turns logged at INFO on 19–20 Nov 2026 had a median post-turn time of
456 ms. This sample includes only cascades at or above the logging threshold. Isolated tests
confirmed zero combined embedding requests for empty, reply-only and lexical-only cue pools,
and one shared request for two embedded whole-turn cues.

The post-turn record now times reply embedding, knowledge-gap resolution, awaiting and current
cue settlement, deferred opinion checks, and cue/prompt ledger writes individually. These times
are contained in the total and can include provider time.

Eight additional timers cover concept selection in shadow mode, media exchanges,
self-correction, memory revival, the two hypothesis passes, stance recording and
surfacing outcomes. The completion log and last-turn metrics now include the time
outside named stages. A controlled turn attributed 125 ms to a failing media hook
and 31.25 ms to work outside the timers.

**Remaining:** Compare the new stages and residual on fresh slow turns. The historical
median residual was 305 ms in ten slow November turns and 331 ms in ten slow December turns.
Preserve next-turn repair and answer state when evaluating
off-thread work. [Timing breakdown and sampling threshold](../reviews/ordinary-use-checkpoints-2026-11-30.md#p7-and-p16-where-time-went-on-ordinary-turns)

[Implemented slice](shipped/audit-2026-10-24.md#perf-p16).

**Source check:** [session_controller.py](../../app/core/session/session_controller.py),
[post_turn_mixin.py](../../app/core/session/post_turn_mixin.py),
[loop.py](../../app/core/brain/loop.py).

<a id="p24-voice-latency-batch-reaction-tag-tts-gate-double-stt-pass-first-chunk-threshold"></a>

## P24. Remaining speech latency contracts and benchmarks

**Consolidated 4 December 2026.** The nine child items own the outstanding work and
its acceptance checks. Use them directly when picking or closing voice work.

- Capture and transcription: [P24a](#p24a-repair-the-stt-partial-read-and-recorder-lifetime-contracts)
  owns phrase identity and recorder lifetime, [P24c](#p24c-make-endpointing-responsive-without-cutting-off-thinking-pauses)
  owns pause detection, and [P24d](#p24d-finalize-the-already-fed-audio-once-keep-speculation-reversible)
  owns final transcription and speculative retrieval.
- Speech output: [P24e](#p24e-release-a-useful-first-speech-chunk-before-the-whole-answer)
  owns the first speakable chunk, [P24f](#p24f-stream-synthesis-not-merely-a-completed-waveform)
  owns incremental synthesis, [P24g](#p24g-tune-client-buffering-only-with-underrun-evidence)
  owns device buffering, and [P24h](#p24h-reduce-recovery-time-after-interruption-not-just-reply-onset)
  owns interruption and recovery.
- Measurement: [P24b](#p24b-measure-end-of-user-speech-to-useful-audio-not-just-ttft)
  owns speech-end to useful-audio timing, and [P24i](#p24i-benchmark-modelprompt-cost-after-exposing-the-actual-waits)
  owns model and prompt comparisons.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p24).

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[test_stt_lazy_load.py](../../tests/test_stt_lazy_load.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts),
[client_mic_source.py](../../app/audio/client_mic_source.py).

## P26. Lip-sync rides the server clock, not the playback clock

**Status: Partial.**

**Implemented / available:** Desktop, Tauri and mobile share the playback owner's analyser.
Muted clients, other windows and clients without a meter follow the broadcast amplitude.
Scripted playback covers owner handoff and mute while samples are arriving.

**Remaining:** Measure audible-to-visible lag on devices before retuning smoothing.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p26).

**Source check:** [pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts),
[LipsyncChannel.ts](../../web/src/live2d/channels/LipsyncChannel.ts).

<a id="p30-raise--disable-the-memorymax_memories-cap"></a>

## P30. Memory mirror reload and growth costs

**Closed 4 December 2026 for the current corpus.** Keep the resident mirror and the
uncapped tiers. Reopen if process memory comes under pressure or growth makes
mirror loading a material part of startup.

**Implemented / available:** Tier caps default to zero/no eviction, VectorIndex speeds search/dedupe
and ANN maintenance exists. SQLite rows stream into the mirror. Decay commits its
scores and time anchor together, then refreshes salience and revival scores in place
without rebuilding embeddings, indexes, or memory objects.

On a disposable corpus of 6,200 memories with 1,024-dimensional vectors, median
warm mirror load fell from 242 to 96 ms and traced peak load allocation from
130 to 104 MiB. Median decay time fell from 534 to 316 ms across nine timed
sweeps per build. These timings cover the SQLite mirror and decay, separately
from Lance reconciliation and application startup.

A read-only count at closure found 6,182 memories. In separate processes, a
normal `MemoryStore` loaded disposable databases with 1,024-dimensional float32
vectors and short fictional notes. At 6,200 rows the mirror and indexes retained
78.16 MiB of traced allocations after collection, with a 103.97 MiB load peak.
At 12,400 rows those figures were 156.34 and 207.12 MiB. These figures cover
the store in isolation. Process RSS and metadata sizes on the live install can differ.
An LRU for row objects would still need a searchable representation of the whole
corpus for cosine search and deduplication. No LRU was deployed or benchmarked.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p30).

**Source check:** [vector_index.py](../../app/core/memory/vector_index.py),
[memory_store.py](../../app/core/memory/memory_store.py),
[memory_settings.py](../../app/core/infra/memory_settings.py),
[rag_store.py](../../app/core/rag/rag_store.py).

## P31. Audit + trim the baseline system prompt (~25-30k resting floor)

**Status: Partial.**

**Implemented / available:** Per-block tier-weighted cost telemetry and earlier persona trim exist;
the historical claim that persona dominates cost was corrected. Budget sizing and cache
breakpoint offsets now use character counts before the system prompt is joined. On an isolated
82k-character prompt, peak allocation for sizing and offsets fell from 196 KiB to under 1 KiB.
Token estimates, text and offsets were identical.

The latest 50 retained ordinary turns on `deepseek-v4-1-flash-uncensored` had a median system
prompt of 82,877 characters, 21,199 actual prompt tokens and 52.2% cached tokens. Median T0
was 53,609 characters and T3 was 17,933 characters. T3 was the most frequent first changed
tier (20 turns). This sample does not attribute T0's size to persona alone.

**4 December:** Closed the current-route baseline. Across 49 matched turns, median
system size was 87,660 characters and 29 cache records reported zero tokens.
Cache telemetry now separates missing provider detail from explicit zero across
chat, tool and streamed reply passes. The prefix report groups earlier records
as legacy and computes cache averages only from reported counts and rates.
The [200-turn cost review](../reviews/performance-2026-12-04.md#p31-recurring-grammar-and-conditional-notes)
supports keeping the stable grammar in T0 and the variable handling in T6.
Review the new per-block note costs on ordinary turns before trimming individual notes.
P43/P52 own volatile-tail/context work.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p31).

**Source check:** [prompt_assembler.py](../../app/core/session/prompt_assembler.py),
[inner_life_providers_mixin.py](../../app/core/session/inner_life_providers_mixin.py),
[prompt_support.py](../../app/core/session/prompt_support.py).

<a id="p32-concept-layer--worker-budget--unbounded-graph-growth"></a>

## P32. Concept maintenance and history growth

**Status: Partial.**

**Implemented / available:** Lifecycle work is bounded/batched and synthesis participates in demand
scheduling. Confidence sampling seeks the latest inserted event for each concept in a batch.
Trajectory and drift reads use the concept/time index to stop at their requested limits.

On 240,000 synthetic events, 240 confidence lookups took 3.55 → 0.28 ms and 60 drift
windows took 20.9 → 12.6 ms. Results matched the previous queries. The additional
index occupied 8.5 MiB on that corpus and took 270 ms to build once.

Incremental dirty-set reads seek by event ID when the watermark is within 1,024 IDs of the tip.
The full sweep keeps the concept index for ordered paging. On 240,000 synthetic events with 50
new rows, the dirty-set query took 3.4 → 0.02 ms and returned the same distinct IDs.

The relabel demand probe and adjudication scan now filter by insertion ID before taking
the newest proposals. On 120,000 synthetic events with 200 historical proposals and no
pending proposal, the median demand query took 2.66 → 0.011 ms over nine warm reads.
A partial index covers only relabel proposals. A backdated proposal inserted after the
worker watermark now reaches adjudication even with a one-row scan limit.

**Remaining:** The December census found 7,910 surviving new events over seven days,
including 3,906 confidence samples. Measure worker-specific contention; define snapshot/event thinning
and any remaining dirty-work refinements without discarding durable history. P34/P49 own retention
decisions.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p32).

**Source check:** [idle_worker_scheduler.py](../../app/core/proactive/idle_worker_scheduler.py),
[concept_lifecycle_worker.py](../../app/core/concepts/concept_lifecycle_worker.py),
[concept_event_store.py](../../app/core/concepts/concept_event_store.py).

## P33. Inner-life providers walk the whole memory mirror every turn

Closed 30 November. [Kind-index and knowledge-scan measurements](shipped/perf.md#p33-kind-filtered-memory-reads-and-knowledge-lookup).

## P34. Unbounded tables: `messages`, Lance mirror, `concept_events`

**Status: Partial.**

**Implemented / available:** Transcript/session deletion and task/activity cleanup exist;
message/concept history remains durable. The message indexer reads startup history in 256-row
pages in global insertion order up to a starting watermark. The live listener handles new
messages. A 24,000-message database reduced the history-read peak from 40.9 to 1.7 MiB
and median read time from 171 to 62 ms. Embedding and Lance writes were outside the measurement.

**Remaining:** Decide retention separately for authoritative messages, the Lance mirror and
concept-event noise. Add reconciled index filtering/thinning only with explicit
preservation/deletion semantics.

**Source check:** [chat_database.py](../../app/core/infra/chat_database.py),
[message_indexer.py](../../app/core/rag/message_indexer.py),
[concept_event_store.py](../../app/core/concepts/concept_event_store.py),
[task_cleanup_worker.py](../../app/core/tasks/task_cleanup_worker.py).

## P43. 105 blocks, no arbitration -- replace the aggressive denylist

**Status: Partial.**

**Implemented / available:** Staged pooled admission, essential handling pilot and bounded persisted
content-free assembly/final-claim traces exist, plus offline hypothesis reporting.
The pilot removes or moves the selected cue by its prompt slot so identical wording in another
block remains in place. Handling-budget omissions stay visible in the trace.
When the persona is empty, the assembler now skips both avatar lookups and records zero
characters for overlay, outfit and motion grammar. A paired test checks provider calls,
the outgoing system message and per-block costs with and without a persona.

**Remaining:** Cover eager providers, protect owed/authoritative blocks and extend joint
admission beyond the tested cue families. Complete-entry packing and accepted-only memory
and concept accounting are covered. RS4/RS5 record the family-specific regressions and
remaining expression and delivery gaps. RS1 and G6 retain the wider measurement scope.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p43).

**Source check:** [surfacing_trace_store.py](../../app/core/memory/surfacing_trace_store.py),
[hypothesis_surface_report.py](../../scripts/hypothesis_surface_report.py),
[prompt_assembler.py](../../app/core/session/prompt_assembler.py),
[prompt_support.py](../../app/core/session/prompt_support.py),
[context_budget_selector.py](../../app/core/session/context_budget_selector.py).

## P46. Parallel compute-lane drain

**Closed 4 December 2026 for the observed workload.** Keep compute workers serial.

**Implemented / available:** Compute workers drain before LLM work but serially.

The current log contains 14 ticks that deferred work against the shared reporting counters,
all with contention reported as `none`. Those older lines do not say which lane was full.
New tick records report worker time and budget deferrals by lane, plus deferrals from the
global run cap. This will distinguish compute pressure from the other causes of a deferred tick.

The [initial 258-tick sample](../reviews/performance-2026-12-04.md#worker-time-and-startup)
was followed by a check across all six retained logs. From 30 November to 4 December,
770 lane-specific tick records contained 109 compute deferrals, 2,237 LLM deferrals
and zero run-cap deferrals. Of the 109 compute deferrals, 108 occurred on ticks that
finished below the compute budget. Admission uses estimated worker cost, so a deferral
can occur while some time remains. INFO logging favors deferred and interrupted ticks.
Reopen if an identified compute worker misses a required freshness window or delays a
turn and overlapping compute work would address that delay.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p46).

**Source check:** [idle_worker_scheduler.py](../../app/core/proactive/idle_worker_scheduler.py),
[world_store.py](../../app/core/world/world_store.py),
[concept_store.py](../../app/core/concepts/concept_store.py).

## P49. The telemetry ledgers are the fastest-growing tables

**Status: Partial.**

**Implemented / available:** Telemetry stores expose pruning APIs and bounded diagnostic receipts.
Semantic-floor replay evaluates all six default thresholds in one ledger query. On a disposable
120,000-row ledger, seven-day replay took 265 → 46 ms and lifetime replay took 88 → 28 ms
over nine warm trials per build. Both replay results matched the old query.

Cue reports share one grouped window read across reach and decline reasons. On 180,000
synthetic decisions, the seven-day report's grouped reads took 125 → 66 ms and lifetime
reads took 1,017 → 516 ms. Counts and rates matched the previous reports.

Pending surfacing outcomes now use a partial time index. On 240,000 synthetic rows with
957 pending, the pending count took 26.9 → 0.03 ms lifetime and 70.1 → 0.02 ms
for seven days, with identical counts. This measures the report header query.

The [90-day retention trial](../reviews/performance-2026-12-04.md#p49-telemetry-retention-trial)
preserved rolling reports and standing for 675 concepts. Keeping all 11,035 pending outcomes
saved 35.77 MiB after compaction. Expiring 5,685 old pending outcomes saved only another
1.52 MiB. Both policies changed all seven lifetime report sections.

A 180-day trial retained all 444,446 records. The oldest rows date to 1 August 2026.
Keep the full history at the current size. Revisit expiry if storage pressure warrants it,
then verify lifetime reports and per-turn investigations on a copy with older records.
P34 owns transcript/concept history decisions. Remaining non-selective aggregates still
need individual measurements.

**Source check:** [surfacing_outcome_store.py](../../app/core/memory/surfacing_outcome_store.py),
[cue_decision_store.py](../../app/core/memory/cue_decision_store.py),
[turn_prompt_block_store.py](../../app/core/memory/turn_prompt_block_store.py),
[rag_maintenance_worker.py](../../app/core/rag/rag_maintenance_worker.py).

<a id="p50-the-persona-hoist-has-no-cap-and-it-is-the-second-largest-block"></a>

## P50. Finish joint handling and content admission

**Status: Closed as a duplicate tracker, 4 December.** RS4 owns joint admission
for additional cue families, P43 owns broader provider arbitration and P31 owns
the placement decision for frequent handling notes.

**Implemented / available:** Conditional handling has a size budget and frequent emotion notes moved
into cached T0; essential handling is bundled for the staged pilot.
The hoist reads one persona snapshot per render and tracks its budget using note lengths
without repeatedly joining the candidate notes. On a ten-note fixture, it checked file
timestamps once instead of ten times and took 0.71 → 0.10 ms, with identical rendered text.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p50).

**Source check:**
[prompt_assembler_helpers_mixin.py](../../app/core/session/prompt_assembler_helpers_mixin.py),
[prompt_support.py](../../app/core/session/prompt_support.py),
[cue_accounting.py](../../app/core/proactive/cue_accounting.py),
[stance.py](../../app/core/conversation/stance.py).

<a id="p52-t3-spends-85k-charsturn-on-30-concept-lines-it-never-repeats"></a>

## P52. Concept volume and topic-aware continuity

**Status: Partial.**

**Implemented / available:** concept_core_overfetch controls carry-over; the turnover fix is implemented.
The [shadow comparison](../../docs/concept-integration.md#reviewing-the-t3-concept-selection-pilot)
now records same-budget alternatives once the updated backend is running.

**Remaining:** Evaluate smaller concept caps and topic-aware carry-over with quality/token/cache
controls. Historical 29.6-line/8.5k-char figures are snapshots, not current measurements; RS3/RS7
own follow-up experiments.

[Implemented slice](shipped/audit-2026-10-24.md#perf-p52).

**Source check:** [inner_life_part1.py](../../app/core/session/inner_life_part1.py),
[concept_surfacing.py](../../app/core/concepts/concept_surfacing.py),
[context_budget_selector.py](../../app/core/session/context_budget_selector.py).

## P53. Reconcile the memory search index without rewriting it on every boot

**Status: Validation.** Startup compares the LanceDB memory projection against
SQLite in batches and writes only missing or changed rows. An unchanged index
keeps its version and files. An empty authoritative store clears orphaned
index entries, while an unreadable mirror skips reconciliation. Ordinary
recall withholds IDs missing from a successful canonical join and uses current
SQLite wording for changed notes. Isolated Lance fixtures cover a reopened
index with unchanged, edited, missing, and orphaned rows at the same row count.
[Storage contract](../../docs/memory-tiers.md#in-memory-the-mirror-and-the-matrix-beside-it).

Exact comparison now reads unchanged vectors as float32 arrays directly from Arrow.
On a reopened disposable index with 6,200 memories and 1,024-dimensional vectors,
warm reconciliation took **1,318 → 59 ms** across seven timed runs per build.
Both versions wrote zero rows and added zero bytes across the unchanged runs.
Both also converged after an edit and an orphan removal.

**Remaining:** Measure complete startup under ordinary cold and warm conditions.
P30 owns the separate SQLite mirror load cost.
The [28 November review](../reviews/worker-and-turn-evidence-2026-11-28.md)
found one model warmup completion and no paired full-startup measurement.
The December review found four boot-to-warmup intervals of 5.78–12.30 seconds.
The logs do not establish cold versus warm state or first usable turn.

## P54. Share an embedding request between simultaneous cache misses

Closed 28 November. [Ordinary-turn measurements and concurrency regressions](shipped/perf.md#p54-share-an-embedding-request-between-simultaneous-cache-misses).

## P55. Delay full topic record formatting until the page is selected

Closed 22 November. [Implementation and paging measurements](shipped/perf.md#p55-topic-paging-on-ordinary-use-clusters).

## P56. Locate the expensive work inside graph candidate gathering

**Status: Implemented, awaiting ordinary turns.** The stage was the largest
on all 65 turns in November and all 49 in the December review, at roughly
620 ms median in both cohorts. `graph_stage_ms` now breaks down the same parent
interval. Core selection applies its confidence threshold before checking source
dependencies, while every qualifying row still passes the live support gate.

On the [paired fictional benchmark](../reviews/performance-2026-12-04.md#p56-paired-graph-measurement),
median graph time went from 37.2 to 24.4 ms with the same rendered messages,
selection trace and embedding-call count. After restart, check the largest child
stage and median and tail of the parent across ordinary turns. The effect on
the historical 620 ms is open. P7 owns typed-draft prewarming.

## P24a. Repair the STT partial-read and recorder-lifetime contracts

**Status: partial.**

**Implemented / available:** Callback-fed nonblocking partial_text and per-service shutdown/phrase
reuse exist.
Shutdown now retires a service during prewarm and releases its in-flight recorder once.
A threaded fixture covers shutdown during construction, repeated cleanup and a late audio feed.

**Remaining:** Add phrase/generation/revision/audio-coverage identity, bound/cancel
finalization and check microphone behavior. The two-phrase real-recorder fixture and
its earlier offline runs are documented in the December review.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24b. Measure end of user speech to useful audio, not just TTFT

**Status: open.**

**Implemented / available:** Server stage timings and client clipStart/firstPcm diagnostics exist.

**Remaining:** Join input end, endpoint, final transcript, brain/tool/prompt, first speakable chunk,
synthesis/PCM and scheduled onset by IDs. Respect clock mapping, count failures/underruns and
compare p50/p95 useful-answer onset rather than filler.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24c. Make endpointing responsive without cutting off thinking pauses

**Status: partial.**

**Implemented / available:** Tiered endpointing exists; capture still uses a 1.5-second
minimum-start window and 100 ms blocks.

A persistent hesitation now grants one extension per continuous pause. With default thresholds,
the scripted microphone capture closed after 1 second to detect the hesitation plus 3 seconds
to continue. Resumed speech earned a fresh extension on the next pause. A revised complete
partial still closed at the fast threshold. Physical microphone behavior remains unmeasured.

Silence, the start grace and the minimum capture window now use the duration of the audio
blocks actually read. A 350 ms silence threshold closes on the fourth 100 ms block or
the seventh 50 ms block. The old loop closed on the third block in both cases.

**Remaining:** Progress reporting already counts voiced frames. Evaluate using voiced evidence
in the stopping decision with short answers, negations, hesitations and noise. Measure premature
cuts and endpoint time before changing the minimum-start policy.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24d. Finalize the already-fed audio once; keep speculation reversible

**Status: partial.**

**Implemented / available:** WAV finalization calls perform_final_transcription on supplied samples
without a second VAD feed; partials drive existing speculative retrieval.

**Remaining:** The two-phrase real-recorder fixture exists. Validate PTT/concurrent-interim
cancellation and cache freshness. In-memory finalization and speculative drafting remain experiments; provisional audio
must not execute tools, consume cues, write memory or speak.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24e. Release a useful first speech chunk before the whole answer

**Status: partial.**

**Implemented / available:** Sentence streaming, late/no-reaction completion fallback and an
explicit pause-beat short-sentence boundary exist.

**Remaining:** The normal streaming branch still requires a parsed mood; add safe provisional
readiness and a bounded complete-first-chunk policy without leaking tags or truncating
numbers/filenames/negation. Preserve shared offsets and cancellation.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24f. Stream synthesis, not merely a completed waveform

**Status: open.**

**Implemented / available:** ClipCache/SynthesisGate prefetch and paced PCM playback exist; both
engines still synthesize completed clips before playback.

**Remaining:** Implement incremental synthesis with first-PCM/error/cancel semantics while
preserving cache/gate, gain/brightness/tempo and pacing parity; emitted chunks of a finished
waveform are not incremental generation.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24g. Tune client buffering only with underrun evidence

**Status: validation.**

**Implemented / available:** AudioOutputManager schedules clips with a 0.15-second first-idle margin
and analyser/ownership support.

The Web Audio fixture now covers two clips arriving in one burst with different sample rates.
Previously the second header could overtake the first clip's samples: 3,200 samples at 16 kHz
were scheduled as 133 ms at 24 kHz. The first clip now lasts 200 ms and the second starts at
its scheduled end. The fixture also covers a failed header and cancellation during device resume.

UI debug logs now measure header-to-scheduled onset for idle and chained clips and
record mid-clip underruns. In the Web Audio fixture a scheduler 150 ms late rebuilt
120 ms of lead, producing a 270 ms gap. A rejected source start consumes no buffer time.

**Remaining:** Measure onset, underruns and device jitter for idle and chained clips before
reducing or adapting buffering.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24h. Reduce recovery time after interruption, not just reply onset

**Status: partial.**

**Implemented / available:** Energy barge-in, overlap capture, playback draining and client audio
flush exist.

**Remaining:** Measure cancellation through mic/STT/model/TTS/sidecar/client and new-turn recovery;
exercise false interrupts and overlap. Full duplex/AEC remains immersion H7c.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## P24i. Benchmark model/prompt cost after exposing the actual waits

**Status: validation.**

**Implemented / available:** Tool-pass gating, route metrics and per-block/cache telemetry exist.

**Remaining:** Benchmark warm/cold, tool/no-tool, short/long reply and cache conditions after stage
tracing. Keep answer quality and interruption outcomes alongside latency; no automatic faster-model
claim.

**Source check:** [realtime_stt_service.py](../../app/stt/realtime_stt_service.py),
[voice_capture_mixin.py](../../app/core/session/voice_capture_mixin.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[session_text_utils.py](../../app/core/session/session_text_utils.py),
[pocket_tts_service.py](../../app/tts/pocket_tts_service.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

## Moved out of the active queue

- **P35** — shipped: [record](shipped/audit-2026-10-24.md#perf-p35).
- **P36** — shipped: [record](shipped/audit-2026-10-24.md#perf-p36).
- **P37** — shipped: [record](shipped/audit-2026-10-24.md#perf-p37).
- **P38** — shipped: [record](shipped/audit-2026-10-24.md#perf-p38).
- <a id="p39-concept-snapshot--quality-report-n1-the-evidence-edges"></a>**P39** — shipped:
  [record](shipped/perf.md#p39-batched-concept-evidence).
- **P42** — retired: [record](shipped/audit-2026-10-24.md#perf-p42).
- **P45** — shipped: [record](shipped/audit-2026-10-24.md#perf-p45).
- **P51** — retired: [record](shipped/audit-2026-10-24.md#perf-p51).
