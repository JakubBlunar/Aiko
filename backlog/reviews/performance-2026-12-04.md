# Performance backlog review, 4 December 2026

The largest measured delay before an ordinary reply is building graph candidates.
The retention trials below support keeping the three diagnostic ledgers in full
at their current size. Both findings are independent of the concept-selection shadow trial.

## What the recent turns measured

The window is 2 December 00:00 through 4 December 08:26, Europe/Bratislava,
end exclusive. Across the six retained app logs there were 49 distinct completed
turns with context timings and `aborted=0`. All 49 joined to a prompt-cache
record by turn ID on `deepseek-v4-1-flash-1017-uncensored`.

| Measurement | Median | Scope |
| --- | ---: | --- |
| Time to first token | 1,902 ms | 49 completed turns |
| Prompt assembly | 1,061 ms | Includes context lookup |
| Context lookup | 875 ms | Includes the stages below |
| Graph candidates | 619.9 ms | Largest named context stage on all 49 turns |
| Query embedding | 117.5 ms | Existing turn embedding |
| Memory candidates / budget selection | 18.6 / 0.1 ms | Separately timed stages |
| Render and account | 90.0 ms | After selection |
| Post-turn total / unattributed remainder | 470.8 / 331.0 ms | Ten typed turns that reached the 400 ms reporting threshold |

For P16, subtract the sum of the named post-turn stages from each turn's
total before taking the median. Embedding-provider time overlaps those
stages. This does not estimate the median of all post-turns. The earlier
65-turn cohort also put graph gathering first on every turn, at 623 ms.
Start with a breakdown inside the existing graph timer. It includes core
selection, cluster work, relevance and activation, evidence and scoring.
It cannot attribute 620 ms to any one graph query. [Previous cohort](ordinary-use-checkpoints-2026-11-30.md#p7-and-p16-where-time-went-on-ordinary-turns)

For **P31**, the median was 87,660 system characters and 21,438 actual prompt
tokens. T0 accounted for a median 55,528 characters and T3 for 19,751.
T1 and T3 were each the earliest changed tier on 17 turns. Twenty records
reported positive cached tokens and 29 recorded zero. The client can resolve
an absent cached-token field to zero. The recorded median of 0% alone cannot
establish a provider cache regression. Close the current-route baseline.
Before moving text across tiers, distinguish missing cache detail from a
reported zero and attribute duplicate text to its block. [Provider usage parsing](../../app/llm/openai_compatible_client.py)

**P31 follow-up.** The updated prefix report read 716 comparable historical
records, including 507 with a positive recorded count. All predate cache coverage
tracking. Their zero entries cannot establish a miss, and a positive count could
cover only part of a multi-pass turn. The report keeps these records outside
the new cache averages. Future turns record an explicit zero when every provider
pass supplies a count and their sum is zero.

### P31 recurring grammar and conditional notes

The latest 200 distinct assistant message IDs in the prompt-block ledger all included
the five stable grammar blocks. Median characters per turn were 953 for speech,
1,978 for overlays, 789 for outfits, 641 for motions and 1,105 for touch. Together
they occupied 5,466 characters, a median 9.85% of the recorded T0 block characters.
Conditional handling appeared on all 200 turns, ranging from 592 to 5,027 characters
including the lead-in and separators (median 4,026.5).

A separate sample of the latest 200 comparable records with block-change telemetry in
`prompt-cache.jsonl` recorded zero changes for each of the five grammar blocks and
185 changes for conditional handling. These are local text-change counts across the
two recorded DeepSeek Flash routes. They cannot establish provider cache hits.
Keep the grammar in T0 and the combined notes in T6.

The hobby block appeared on all 200 ledger turns and conversation situation on 136.
They are candidates for reviewing repeated guidance. The older ledger only stores the
combined note size. New assembly receipts attribute the characters that survived the
handling budget to individual blocks so a frequent trigger can be checked against its
actual contribution before editing any guidance.

## Worker time and startup

- **P11.** On the actual Ollama route, `baytout3/qwen3.5-uncensored:9b`,
  ten truncated concept-synthesis answers reached 8,192 completion tokens.
  One belief-worker answer also truncated. None of the eleven cap warnings
  carried a thinking-token split. This identifies the worker to test but
  does not establish reasoning leakage, failure rate, or the right cap.
  The paired replay below tests this setting on the user-boundary proposer.
- **P46.** Close the lane-attribution question and keep parallel compute deferred.
  The 258 retained lane-specific tick summaries reported 667 LLM deferrals,
  56 compute deferrals and zero run-cap deferrals. All 56 compute deferrals
  ended below their compute time budget. Admission checks a worker's estimated
  duration against remaining time. Parallelism has no measured user-facing
  benefit here. Revisit if an identified delayed compute worker delays a turn
  or misses its required freshness. INFO favors deferrals and interrupted ticks.
  These counts describe the logged ticks, not overall scheduler utilization.
  [Admission and logging](../../app/core/proactive/idle_worker_scheduler.py)
- **P53.** Four ordinary restarts yielded 5.78, 8.28, 10.47 and 12.30 seconds
  from the backend's boot log to the end of model warmup. That interval includes
  unrelated initialization and excludes time before the boot log. Cache state,
  first usable turn and isolated index reconciliation were unmeasured. Keep the
  cold/warm startup validation open.

### P11 paired concept-worker replay

The [replay](../../scripts/concept_worker_reasoning_replay.py) runs the user-boundary
proposer through worker routing, source checks and SQLite admission. Each arm starts with
fresh fictional messages and linked self-tagged memories. Six pairs cover three scenarios
at two seeds (71 and 97), reversing arm order on the second seed. Primary wire requests
matched within each pair apart from native Ollama `think`. The chat model was
`baytout3/qwen3.5-uncensored:9b`, context 65,536, effective output cap 8,192 in both arms.
All twelve calls finished with `stop` and parseable JSON. None retried.

| Median across six calls per mode | Thinking off | Thinking on |
| --- | ---: | ---: |
| Completion tokens | 156 | 4,001.5 |
| Provider generation time | 1.30 s | 34.96 s |
| Provider total request time | 1.95 s | 35.85 s |
| Visible answer characters | 682 | 703.5 |

Ollama emitted 10,933–17,082 separate thinking characters with thinking on. The field
was absent with thinking off. These streams provide total completion tokens. An exact
reasoning-token split is unavailable. Two off-mode requests took 27–31 s overall even
though generation took under 1.4 s, hence the separate generation and total measurements.

| Fictional history | What reached storage |
| --- | --- |
| Mira twice asks to keep puzzle solutions hidden until she asks. | Both modes stored the requested condition at both seeds and linked both memories. Some rationales added a motive or an imprecise date. |
| Mira narrows that request to crosswords and explicitly allows riddle answers. | Off stored a crossword qualifier twice, linking only the original broad request both times. One rationale retained the exception. On produced proposals both times, all refused with `unknown_subject`. |
| Mira reports a visitor asking the host to hide an answer. | All four trials stored an unsupported preference for Mira. The quote identified the visitor. A self-tagged memory about Mira did not establish that she adopted the request. |

Keep the current reasoning-off setting and cap. The small packets did not reproduce the
historical truncations. New stream diagnostics can identify where the budget goes when
one recurs. For the next grounding change, use the stored rows above as controls. A quoted
request should stay with its speaker, an explicitly adopted request should survive, and
a narrowed rule should cite the correction that makes its scope true. Repeat with a
new domain and ordinary memory kinds before changing admission broadly.

### Boundary attribution follow-up

With the same 9B model, native reasoning off and seeds 71 and 97, all fourteen
worker runs completed with parseable JSON. The assertions on stored rows and
source IDs passed. The two report-only cases (the visitor at puzzle club and
two bandmates asking for private feedback) yielded zero personal boundaries
in four trials. The four adoption trials each stored the personal preference
and cited Mira's own request. The ordinary feedback memories went through
extractor admission. Both repeated-request controls retained the two notes.

The original first-person correction fixture lacks an admission subject. Both
runs proposed citing the correction and the writer declined the ambiguous
source. Passing the same words through inline memory admission identified the
speaker. Both resulting concepts cited the original and the correction, limited
the rule to crosswords and allowed immediate riddle answers.

**Wording issue observed in this run.** Both corrected labels still said to ask Mira before
revealing the solution. Mira asked to initiate that exchange herself. One
rationale also treated respecting the drummer's request as support for Mira's
own preference, although Mira's two personal notes independently supported the
guide. Check action direction and the role of context in the rationale on a
fresh domain before treating source links as a measure of wording fidelity.

### Who initiates a clarified request

Before the change both seeds saved “Ask Mira” for the crossword request that
said “let me ask”. Reversing just that clause to “ask me” produced the same
direction in the stored label. In an intermediate replay, asking the model to
write the first actor before the label improved one case and reversed a pottery
signal in another.

The final reasoning-off worker replay used ten fictional histories at seeds 71
and 97 on the same local 9B model. All 20 completed and passed their storage and
evidence checks. In eight direction trials, the stored label retained both
original clauses. Mira could initiate the question or ask Aiko to check first.
In the pottery cases either participant could give the start signal for tall
vases, with a different permission for bowls. One case included a scope question
between the request and its correction. The four report-only trials still
stored no personal boundary, and the four adoption trials stored one.

Close the reproduced action-direction case for short, verified request and
clarification pairs. Long exchanges and indirect summaries still depend on the
proposer. Ordinary-use prevalence and motives added to unrelated rationales
remain separate questions.

## Corpus growth and retention

These are read-only SQLite counts. The middle column counts surviving rows
created from 27 November 00:00 UTC through 4 December 00:00 UTC, end
exclusive. It measures additions still present at review time rather than
net growth from two snapshots.

| Table | Rows from the seven-day window | Total at review |
| --- | ---: | ---: |
| Surfacing outcomes | 14,180 | 271,454 |
| Turn prompt blocks | 8,469 | 131,442 |
| Cue decisions | 2,607 | 41,550 |
| Concept events | 7,910 | 252,214 |
| Concepts | 252 | 13,656 |
| Messages | 455 | 11,827 |
| Memories | 287 | 6,172 |

**P32/P34.** Of the 7,910 new concept events, 3,906 were confidence samples.
Close the current growth census. Keep historical reconstruction, scheduler
impact and thinning semantics open. **P30** has 6,172 current memories,
close to its existing 6,200-row mirror benchmark. Revisit resident memory
or LRU changes when a larger corpus or measured memory pressure warrants it.

### P49 telemetry retention trial

The [retention trial](../../scripts/telemetry_retention_trial.py) took one read-only SQLite
backup and compared two independent copies against an unpruned control. All used a fixed
4 December 00:00 UTC clock and retained rows dated on or after 5 September 00:00 UTC.
The clock fixes the lower bound. The backup includes rows written after midnight.

| Result | Unpruned control | Expire by age | Keep pending outcomes |
|---|---:|---:|---:|
| Surfacing outcomes removed | 0 | 104,521 | 98,836 |
| Cue decisions removed | 0 | 13,870 | 13,870 |
| Prompt block records removed | 0 | 41,503 | 41,503 |
| Unsettled outcomes retained | 11,035 | 5,350 | 11,035 |
| Turns with prompt block records | 4,067 | 2,701 | 2,701 |
| Free pages before compaction | 159 | 10,393 | 9,847 |
| Pages after compaction | 179,588 | 170,041 | 170,430 |
| Space saved against compacted control | — | 37.29 MiB | 35.77 MiB |

Both policies preserved all seven report sections at seven and 90 days. The default
standing calculation also reproduced the same weights for 675 concepts and the same
landing baseline (0.1794). All seven lifetime sections changed: lane outcomes, echo
outcomes, semantic floor estimates, cue reach, decline reasons, prompt block firing
rates and distinct turns. For 1,366 older turns, neither policy retained the prompt
block detail needed to reconstruct what Aiko was shown.

Deleting rows alone left all three files at 188,153 pages. The savings above compare
files after the same compaction at 4,096 bytes per page. Keeping all pending outcomes
cost 1.52 MiB versus expiring them.

A second backup tested a longer window with `--keep-days 180` and the same clock.
The cutoff fell on 7 June. The oldest surfacing outcome and cue decision were recorded
on 1 August, and the oldest prompt block on 9 August. All 444,446 ledger rows fit.
Both policies saved zero bytes and reproduced every report and concept standing value.
This measures current coverage. Once records cross 180 days, expiry could change lifetime
reports again. Keep the full history for now. Revisit retention if disk growth matters;
before enabling expiry, repeat the comparison and decide which lifetime and per-turn
questions need to remain answerable.

## Surfacing and voice

- **P43/P50.** Close the duplicate P50 tracker. The hoist cap and single-read
  rendering shipped. RS4 now owns the remaining per-family handling work.
  Research and reflection have exact-fit and one-character-short checks.
  RS5 covers accepted-only accounting for complete memory and concept entries.
  P43 still owns eager provider cost, protection of owed replies and coverage
  beyond those pilots. P31 owns the cost decision for moving frequent notes.
  [RS4 handling](../personality/reasoning-surfacing.md#rs4-admit-optional-cues-jointly-with-their-handling)
  and [RS5 accounting](../personality/reasoning-surfacing.md#rs5-commit-t3-accounting-from-complete-final-evidence-bundles).
- **P52.** The same-budget selection and follow-up comparison is now collecting
  in shadow mode once the updated backend is running. Keep ordinary quality,
  alternative caps and provider cache effects open. [Pilot and review method](../../docs/concept-integration.md#reviewing-the-t3-concept-selection-pilot)
- **P24a/d/h.** The existing two-phrase WebSocket fixture already exercises
  transcription, a following turn and interruption, including an opt-in real
  speech variant. Close that fixture task. Phrase identity, concurrent interim
  cancellation, physical-device behavior and measured recovery remain open.
  P24c already counts voiced frames for progress. The stopping window still
  derives its minimum from 100 ms chunks. P24b remains the first voice
  measurement to do before tuning onset, buffering or model choice.
  [Earlier real-engine runs](voice-and-worker-architecture-2026-11-25.md#replay-scope)
  and [capture implementation](../../app/audio/client_mic_source.py).
- **P26.** Playback-amplitude ownership still depends on mobile viewport size
  in both the analyser listener and the broadcast handler. Desktop/Tauri
  owner support and measured lag remain open. [Socket handling](../../web/src/hooks/useAssistantSocket.ts)

The focused rerun covered context budgeting, optional-story prompt admission
and scripted voice round trips including interruption and waiting. It passed
124 tests and 45 subtests on disposable data. The two real-speech variants
were excluded from this run. Their earlier offline results are linked above.

## P56 paired graph measurement

The instrumented prompt assembler ran on a disposable SQLite database with
13,656 fictional concepts, including 1,280 active rows and 482 candidates.
Those two groups had seeded 1,024-dimensional vectors and a dependency on
a fictional memory. The fixture used scripted retrieval and embedding and a
small topic graph. It exercised the normal concept store, live support checks,
prompt budgeting and rendering. Its simplified evidence and cluster distribution
limit what it can say about ordinary latency.

The initial profile identified seven core reads per build. They validated
support for rows below the requesting kind's confidence floor. The revised
read checks that existing floor first. A follow-up profile counted 557 support
checks across the build, down from 887. Support is reevaluated on each read.

| Warm stage, milliseconds | Previous median | Revised median | Previous p95 | Revised p95 |
| --- | ---: | ---: | ---: | ---: |
| Core selection | 31.80 | 19.12 | 41.50 | 26.52 |
| All graph candidates | 37.15 | 24.38 | 51.00 | 33.76 |

The two read orders alternated on identical state for 31 timed assemblies each
after warm-up. P95 uses the nearest rank. Full messages, the concept surfacing
trace and the single embedding call matched across both arms and a reference
assembly using the previous region builder. Neither arm called a chat model.
Ordinary-turn results will be available from the new log field after restart.
