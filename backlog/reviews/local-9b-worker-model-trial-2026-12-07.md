# Local 9B worker and workflow model trial

**Decision.** Keep `worker_default` and `workflow` on
`baytout3/qwen3.5-uncensored:9b` so they can share one model on the GPU.
The workflow route was restored after the trial. Both saved routes use local
Ollama, a 65,536-token context and the default temperature setting. Vision
inherits the same worker model. The settings loader confirmed the restored
routes while the backend was offline.

## What ran

Seed 71, fictional inputs, fresh SQLite databases, the installed
`qwen3-embedding:0.6b`, and sequential model trials on an RTX 5090. The Ollama
model IDs were `c16b17fe1d89` (current), `0596e334b4be` (Q4_K_M), and
`693944761b27` (Q6_K). Both distills declare tools, thinking and vision. Their
installed defaults specify 32,768 context, 4,096 output tokens, temperature 0.6,
top-p 0.95, top-k 20 and repeat penalty 1.05. Aiko can override these on each
request. The publisher's format and efficiency numbers concern a multiple-choice
benchmark. [Ollama model card](https://ollama.com/tranhuythang9999/deepseek-v4-pro-9b-heretic)

| Fictional checks passed | Qwen baseline | Q4_K_M | Q6_K |
| --- | ---: | ---: | ---: |
| Memory extraction, existing compact replay, thinking off | 5/6 | 2/6 | 6/6 |
| Memory extraction, configured thinking and budgets | 3/6 | 1/6 | 2/6 |
| Concept synthesis, stored meaning and evidence checks | 10/10 | 8/10 | 9/10 |
| Held-out source choices, publisher sampling, thinking off | 3/3 | 3/3 | 3/3 |
| Same choices, publisher sampling, thinking on | 1/3 | 3/3 | 3/3 |
| Complete ambiguous lookup and verified report, existing replay settings | 1/1 | 0/1 | 0/1 |
| Identify square color across a pair of swapped images | 2/2 | 2/2 | 2/2 |
| Native tool name, exact arguments and grounded final answer | 1/1 | 1/1 | 1/1 |

### Workers

The six extraction cases cover accepted and declined names, a decline alongside
an independent booking, an indirectly accepted name, a successful strategy
with a supply constraint, and a plan whose outcome is unknown. The replay
checks the extractor watermark and scores the admitted records. An empty store
counts as abstention only after a completed extraction. Both arms use the same
six histories. The compact arm uses 8,192 context and 1,024 answer tokens. The
configured arm uses 65,536 context, 4,096 answer tokens, 8,192 tokens of thinking
headroom, temperature 0.2 and the worker's 120-second timeout. The short
fixtures lower the normal minimum batch length so the worker runs immediately.
Differences between arms cannot be attributed solely to thinking.

- Current missed one compact case by storing a general preference for using
  existing supplies alongside a successful strategy. In the configured arm
  it timed out on the declined name and admitted extra records in two cases.
- Compact Q4_K_M missed two accepted names. It turned declining one nickname
  into a general preference to leave new terms unnamed. Its configured arm
  timed out on the planned action.
- Compact Q6_K captured the agreed names and the successful strategy. In the
  configured arm it recorded one accepted name as a generic fact, lost the
  strategy record, and stored a plan as a fact. The booking also generated
  extra records. All six Q6_K calls stopped cleanly, including the four misses.
- The streaming concept worker tests who owns a boundary, its scope, and which
  memories support it. Q6_K missed the correction that Aiko should ask before
  revealing crossword answers. Q4_K_M also missed a second attribution case.
  The three models generated 1,411, 1,677 and 1,365 tokens respectively on
  these ten cases. The synthetic concepts are seeded from fictional evidence.
- With the publisher's sampling and the same thinking-enabled budget, Q6_K
  passed **4/6**. It recovered the agreed name and strategy but stored a lasting
  preference to leave things unnamed and omitted the booking date from the
  stored sentence. The plan also produced extra records. This is the reason
  to defer the general worker migration.
- Turning thinking off at the configured 65,536 context and 4,096 answer
  tokens gave Q6_K **5/6** on the original histories. It classified a planned
  experiment as a past event. At seed 97 on four fresh costume and carving
  histories, Q6_K passed **2/4**. It stored “skip the nickname for this one”
  as a durable preference to skip nicknames for backdrops and classified an
  untested plan as an ongoing preference. The current model with its
  configured thinking passed **2/4** on the same histories. Its failed
  cases admitted extra records. Neither configuration cleared this check.

### Follow-up on Q6_K thinking budget and sampling

The earlier 4/6 result used the original six histories. The follow-up compared
four configurations on the same four costume and tile histories at seed 97.
The context stayed at 65,536, the extractor packed the same prompts with its
normal 4,096-token answer reservation, and top-p/top-k/repeat penalty stayed
at 0.95/20/1.05. Only the on-wire total output cap and temperature varied.
Ollama counts thinking and final JSON against the same cap. Tests used local
Ollama and fresh databases. Saved routes continued to use Qwen.

| Total output cap | Temperature | Stored outcomes passed | Retries with thinking off | Incomplete extractions |
| ---: | ---: | ---: | ---: | ---: |
| 12,288 | 0.60 | 1/4 | 0 | 0 |
| 12,288 | 0.35 | 0/4 | 0 | 0 |
| 2,048 | 0.60 | 1/4 | 3 | 1 |
| 2,048 | 0.35 | 2/4 | 3 | 0 |

Both passes at 2,048 and 0.35 came on automatic retries with thinking disabled.
They preserved the dated booking and the constrained successful strategy. The
other two histories produced a duplicate record of an agreed term and an
untested plan classified as ongoing. The long-cap publisher profile
finished every case using 1,617 to 3,595 tokens. Its three misses therefore
already had room to finish.

Four fresh histories about ferry tickets, postcards and ribbons tested the
best-scoring setting against the publisher profile at seed 113. Both scored
**0/4**. At 2,048 and 0.35 the extractor completed all four batches, three
after a no-thinking retry. It missed an agreed name and generalized one
task's supply constraint into a user preference. It retained the booking
date but classified the booking as an ongoing fact. It correctly labeled an
intended experiment as future while also saving an extra fact. At 12,288 and
0.60 one booking call timed out after 120 seconds and three completed
extractions missed their contracts.

Starting directly with thinking off at 2,048 and 0.35 also scored **2/4**
and **0/4**, with different errors. In both sets it classified the untested
experiment as a preference. It took 938 and 796 generated tokens across
the four cases respectively. Tuning affected cost and individual extractions,
but none of these settings reliably preserved the scope of stored memories.

To reproduce the matrix, run the command below for both caps and temperatures.
For confirmation use `--confirmation-extraction --seed 113` in place of
`--heldout-extraction --seed 97`. Add `--no-extractor-thinking` for the
direct control.

```powershell
python -m scripts.worker_model_trial --model tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k --sections extraction --heldout-extraction --seed 97 --distill-sampling --extraction-token-cap 2048 --temperature 0.35
```

### Planning, tools and vision

Under matched publisher sampling, the thinking-enabled planner had 512 answer
tokens plus 1,024 thinking tokens. Across the same three held-out cases the
current model generated 3,331 tokens and hit the ceiling twice. Q4_K_M used
1,283 and Q6_K used 813 with three correct decisions each. With thinking off
the totals were 92, 73 and 78. Counts include all generated tokens returned
by Ollama. These figures measure this one planner decision.

The end-to-end job starts an actual workflow, reads a fictional note, must ask
which of two registers to use, resumes with a scripted answer, looks up the
correct identifier, verifies evidence and delivers a report. At the replay's
temperature zero, the current model delivered Pearl Rotunda and attributed the
choice of register to the user. Q4_K_M asked “which of the named choices?”
without identifying either option. Q6_K made both correct lookups but review
timed out and the user received a partial-result message. Timeouts lack final
Ollama token counts, so the two failures cannot establish job-level savings.

At the publisher's sampling, Q6_K **passed both end-to-end jobs**. It completed
the same clarification job with 6 returned model calls and 6,957 generated
tokens. It also compared two fictional workshop listings, reported EUR 25
and EUR 40 with the correct cities, and returned both sources in a follow-up.
That job took 7 calls and 6,285 generated tokens. Only Q6_K ran this additional
workshop check. In ordinary use, prompts, seeds and GPU contention will vary.

The local workflow client now uses the route temperature as its structured-call
default. The installed Q6_K tag supplies top-p, top-k and repeat penalty. A
fresh fictional source choice using the production route builder at seed 97
confirmed temperature 0.6 and 65,536 context on the wire, and selected the
assigned ledger in 307 generated tokens. This ran independently of the companion.

Lint and 103 focused transport and task-context tests passed. The affected
selection finished with 9,899 passed, 15 skipped and eight failures. All eight
also failed on the original revision `ceb08f05` in an isolated checkout of
the test sources. They concern a temporal extraction fixture, six exchange
recall fixtures, and the prompt-block suppression audit. The seven affected
timing checks skipped under parallel execution passed separately in serial.

The separate native tool probe supplies a single fictional parcel lookup and
checks the final answer against the returned bin. The vision probe passes PNG
bytes through `describe_image_bytes`, swaps red and blue between a square and a
circle, and requires the square's exact color each time. Natural photos, OCR,
small details, and the Live policy are outside this trial.

## Reproduce

Run the following from the project environment for each installed tag.

```powershell
$tag = "tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k"
python -m scripts.companion_pattern_replay --model $tag --section extraction --seed 71
python -m scripts.worker_model_trial --model $tag --seed 71
python -m scripts.concept_worker_reasoning_replay --model $tag --grounding --seeds 71
python -m scripts.workflow_choice_budget_replay --model $tag --holdout --headroom off 1024 --distill-sampling
python -m scripts.workflow_switch_replay --model $tag --case ambiguous-claimcheck
python -m scripts.workflow_switch_replay --model $tag --case ambiguous-claimcheck --distill-sampling
python -m scripts.workshop_workflow_replay --model $tag --distill-sampling
python -m scripts.worker_model_trial --model $tag --sections extraction --distill-sampling
python -m scripts.worker_model_trial --model $tag --sections extraction --no-extractor-thinking
python -m scripts.worker_model_trial --model $tag --sections extraction --no-extractor-thinking --heldout-extraction --seed 97
```
