# Memory and topic correctness review — 5 November 2026

This pass follows [memory-quality-second-pass.md](../rollouts/memory-quality-second-pass.md).
The aim remains grounded concepts over memories: preserve what happened, who it
concerned, when it applied and what the sources actually establish. More generated
notes are not automatically more knowledge.

## Read-only findings

Runtime diagnostics reported 127 topic clusters and 3,731 assignments. The SQLite
review found 5,475 memories, 105 retained consolidated records outside topic
digests, and 112 absorbed aliases. In 21 consolidated records, retained original
sources had recorded observation roots absent from the surviving note's lineage.
That is lost accessible provenance, not proof that those notes were false.

The sampled 72-hour cohort had 247 rows, including 36 user observations, 50 Aiko
reflections, 56 Aiko intentions and 30 user intentions. There were 62 admission
receipts and 21 explicit event times. These are different roles, not a common
denominator for a quality score. Durable preferences need not have an event date;
intentions and diary prose cannot substitute for observed actions. The recent
cohort spans several implementation versions and is not a controlled evaluation.

Three owning-source findings matter:

- The topic update listener removed and re-added a memory on every update,
  including metadata/salience changes. The last member of a small topic could
  lose its cluster identity even though its embedding had not changed.
- Incremental addition used a normalized centroid multiplied by member count as
  if it were the original vector sum. Replayed add notifications could also
  reweight an already-present point. Both can drift topic geometry.
- Both consolidation paths retained memory IDs/revisions but did not preserve
  all observation roots from absorbed inputs. They also lacked a final source
  recheck against corrections or deletion during model generation.

## Implemented

### Stable geometric membership

The graph caches small, content-free vector fingerprints for assigned and newly
pending points. Metadata-only updates clear derived coactivation caches but keep
membership and topic identity. Eligibility changes still remove superseded,
absorbed or otherwise excluded rows. A changed vector still goes through genuine
reassignment. Replayed add notifications neither reweight an existing member nor
inflate pending-refit demand.

Warm-start and full rebuild seed the fingerprints. A genuinely new assigned point
gets an exact centroid recomputation from current members, rather than accumulating
renormalization error. This reads one affected cluster's vectors; metadata-only
notifications avoid those reads. It does not change clustering thresholds or
reorganize the live database during development.

### Historical observation continuity

Both consolidators freeze a bounded `consolidation_lineage` receipt from the actual
input records before modifying them. It carries existing message/URL roots, source
categories, completeness and visible truncation. Repeated compaction carries prior
receipts forward. Unknown legacy origins remain unknown; original records remain
available as archived sources. No source ID is invented for missing testimony.

The receipt is explicitly `scope=historical_inputs`. It is separate from the
`support_observations` used for genuinely arriving duplicate observations and is
excluded from `memory_revision`. Merely packaging existing roots must not refresh
a concept's observation clock. There is no global revision-hash migration, new
confidence vote, promotion change or historical support-manifest backfill.
Existing frozen concept manifests retain their historical scope; future captures
can include the survivor's preserved history. Source separation still does not
prove independence or that every root entails every clause of a merged note.

Consolidators now recheck source content, role/time/provenance, tier, pin status
and relevant lineage metadata after generation/re-embedding. A changed or deleted
source defers the merge. A failed primary write cannot archive the other inputs.
A victim changed after the primary commit is retained instead of being absorbed.
This narrows generation races; it is not a database-wide transaction across a
long-running model call.

No existing live memory or topic assignment was rewritten during this review.
The fixes load after restart and apply through normal update/consolidation paths.

## Highest-value next data

1. **Per-topic evidence profiles.** Expose known observation groups separately
   from note counts, with actor/source-role mix, actual event-time span, recording
   span, unresolved questions and unknown provenance. Use these in focus packets
   for concept synthesis. A cluster title or a digest is an organizing summary,
   not another observation. Counts should describe their limitations instead of
   feeding a new confidence formula immediately.
2. **Situation and outcome receipts.** Preserve an explicitly supported context,
   action, reported outcome and relevant exception alongside a source quote.
   For example, a request for shorter replies while tired and a preference for
   detail while debugging can coexist. Unknown fields remain empty; the worker
   must not invent a trigger, motive, outcome or event date to complete a schema.
3. **Follow-through over time.** Link a later reported action/completion or changed
   plan to the original intention. Keep planned, reported-completed, cancelled and
   unknown distinct. This supplies actual development to aspiration/narrative
   concepts instead of mistaking repeated promises or elapsed time for progress.
4. **Counterexamples and changed applicability.** Retain a later correction or a
   different situational preference as useful evidence, rather than forcing one
   universal trait or treating every difference as a contradiction. A lone episode
   should remain a lone episode until additional observations justify a pattern.
5. **Who did what to whose item.** Pilot optional participant fields on the
   existing observation receipt. For a repair, distinguish the person who did
   it, the item, and its owner. Tie each populated field to words in the cited
   message and its revision. Leave ambiguous pronouns unresolved. First run in
   observation mode on paired active/passive accounts, reversed roles, ambiguous
   owners, and true paraphrases. Compare mistaken merges, redundant memories
   retained, and the ownership Aiko actually reports when asked later. Use the
   results to decide whether the fields should influence admission or recall.

The first step is mostly a read model over existing records, so it can improve
what the model sees without another generative worker. The second and third add
meaningful longitudinal data when the conversation actually supplies it. They
should be evaluated with paired examples before changing concept promotion gates.

### Participant pilot results, 30 November 2026

Source-linked participant capture now runs in observation mode for supported
direct reports. It also records the action and an explicitly stated transfer
recipient. The local replay uses fresh fictional SQLite stores, the production
memory extractor, `baytout3/qwen3.5-uncensored:9b` (seed 71), and
`qwen3-embedding:0.6b`. A later question was asked five narrative days after
each report with the same saved notes available in each arm. This exercises
attribution after retrieval. It does not measure spontaneous recall.

- **Capture.** All eight final extraction calls produced a saved note. Seven
  carried the expected roles and the possible future repair carried none.
  “She repaired her violin case” retained the action and item with both
  identities unresolved. On an earlier run one passive report was lost before
  the observer ran because the extractor proposed an unsupported claim basis.
- **Write decisions.** With direct testimony and default deduplication, both
  true paraphrases merged and a changed transfer recipient survived. One
  reversed actor/owner pair with first-person wording collapsed. Merely storing
  the roles produced identical decisions. An experimental check on the four
  isolated pairs kept both distinct facts and merged both true paraphrases.
- **Answer wording.** On the ambiguous repair, ordinary notes and the
  quote-only arm both yielded Aiko as the actor. Role labels alone left the
  actor open but assigned the item to Robin. Only the combined arm left the
  identity open. Adding the original report recovered “might” where the saved
  note said “intends.” Several quote-assisted replies dated the action to when
  the report was written, though the speaker gave no event time.

The initial pilot left the role reader and merge veto experimental pending
independent examples with aliases, two similar items, and incomplete reports.
For recall, evaluate presenting the literal clause with its speaker and a
separate unknown event time; score invented ownership, recipients, and event
dates as well as correct answers. The production observer and its scope are
described in [Memory data quality and time](../../docs/memory-time-quality.md#source-linked-participants-in-memory-merges).

### Everyday merge follow-up

The production write replay used `qwen3-embedding:0.6b` on 25 labelled
fictional pairs, including six held out from the first comparison. Both arms
used the same source-backed fact text, vectors and ordinary merge thresholds.
The control omitted participant observations. This isolates merge eligibility
on durable rows; the extractor and ordinary conversation were outside this run.

| Outcome | Control | Source check |
| --- | ---: | ---: |
| Distinct or unresolved pairs kept separate | 2/16 | 16/16 |
| Genuine paraphrases merged | 8/9 | 8/9 |

The control collapsed two different people both called Bee, a house key and
a shed key, and a named owner with an unidentified owner. The source check
preserved these distinctions and allowed a directly stated nickname for the
same recipient. Both arms retained the active/passive pair about Kit packing
a backpack. With an identical vector, the production check allowed that pair
to merge. Its extra row in the local replay was attributable to the existing
merge gates.

Enabled the check for new writes and both periodic consolidation paths.
Regression tests also exercise edits, identical generated wording from different
reports, and a nickname arriving before two conflicting full names.

### Everyday recall follow-up

Twelve fictional conversations compared ordinary saved-note formatting with
source-grounded recall on local `baytout3/qwen3.5-uncensored:9b`, at temperature
zero. The same memory went through the normal retrieval path in each pair.
Each chat used a short lead-in and a question five days after the report. The
note had been written two days after the report. Fixing the candidate isolates
what Aiko says once a memory is found.

The control claimed an unidentified thermos as Aiko's, guessed a clock time
for copying a key, and agreed that Friday's mailing happened on the day of
Monday's conversation. With the source words, Aiko left the thermos owner
unidentified, recognized the key as hers, and separated Friday's mailing from
Monday's report. She retained Noor as an explicit owner, used a later
clarification about Bea's mirror, and preserved a stated 18:15. The thermos
reply still suggested “either of ours,” and the violin reply speculated about
possible actors. Ordinary conversation frequency and memory selection remain
unmeasured.

## Validation

Focused contrasts cover singleton identity, warm-start, duplicate notifications,
exact centroids, pending demand, preserved roots, repeated compaction, reflections,
unknown/truncated history, stale merge inputs and failed primary writes. The
representative affected selection covers topic organization, consolidation,
concept synthesis, grounding, source lineage, dependencies and applicability.
Lint remains required. These checks verify contracts and lifecycle, not the
semantic quality of future model output or the independence of real-world events.
