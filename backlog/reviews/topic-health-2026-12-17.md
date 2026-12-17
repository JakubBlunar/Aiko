# Topic health and linked recall, 17 December

Each section records fictional replay evidence. Model runs use numeric
loopback Ollama with baytout3/qwen3.5-uncensored:9b, seed 71 unless noted.
The deterministic replays inject the specific bad draft, clock or failure
at the worker boundary. No installed memories, messages or indexes are fixtures.
See the [overlapping group plan](../plans/typed-memory-groups.md).

## 1. Expiry before focus selection

`python -m scripts.topic_health_replay --seed 71` kept a 35-day-old
observation about a painted moth in the saved and recalled summary. The
expired representative was absent from the model input. With only two
usable sources left, generation was skipped. The managed tests also
check the earlier clock, fingerprint change, archival membership and demand.


## 2. Validation at publication

The lantern pair also passed at seed 127. A controlled worker replay
rejected a partly unsupported draft before embedding and declined a
previously valid draft when the clock crossed its deadline during
embedding. 138 tests and 22 subtests passed.


## 3. Bounded repair

At seed 71 an expired cached receipt was regenerated under its existing ID
and reused on the next run. The two-topic restart replay repaired one row
per pass with one slot, preserving the waiting row. 139 tests and 22 subtests passed.


## 4. Retry diagnosis

Replayed empty output, incomplete JSON and a rejected claim set separately.
Across five restarts an identical failed input waited 1, 2, 4, 8 and 8
intervals. A source change restored eligibility. 141 tests and 22 subtests
passed. Old counters lacked causes, so individual historical refusals
cannot be classified retrospectively.


## 5. Placement quality

`python -m scripts.topic_placement_replay --seed 71` used qwen3-embedding:0.6b
on nine fictional observations. Four of five neighbors favored music for
a cello update. The report flagged a deliberate placement in gardening
and left the music placement alone. Excluding the update, music scored
0.941 and gardening 0.619. No database changes from scoring. 33 tests passed.


## 6. Review weak titles

50 checks passed. In a seeded local label-worker replay a stray mug note
among cello memories had supplied the title. The worker replaced the
automatic title with "cello practice session" and left the identical pinned
title untouched without requesting a label.


## 7. Collector link diagnostics

Managed extractor, watermark, group and report checks passed. In
`scripts.topic_link_replay` the local collector linked a reported brass
sign completion. A brass lamp completion beside the same intention
produced a separate note and a no-unique-match count. Both windows had
offered the plan. The counters matched the persisted edges.


## 8. Indirect reports

129 checks passed. Five ordinary local collector cases in
`scripts.topic_link_replay` yielded three matching links and two distinct
objects kept separate. These include getting a cabinet finished and managing
to submit an application after a contracted commitment. The model proposed
an unrelated shelf as progress in a top-level field outside the accepted
schema. The stored shelf note correctly left the table unsettled.


## 9. Shared experience

In `scripts.experience_group_replay` the first real collector pass omitted
both bookmark notes. A second draft blended the color of one object into
the reaction to another and inferred delivery. With separate speaker
guidance and literal handling of fully cited proposals, the model path and
the controlled receipts both joined copper with copper and kept silver
apart. 83 checks passed, plus a focused literal-receipt regression. The
cross-session fixture returned a wish, the addressed change and a response
from the action, with no sibling inference in reverse. The shadow prompt
test now checks for the actual rescheduling rather than failing on Thursdays.


## 10. Personal significance

`scripts.significance_replay` gave the real local collector an existing
action and reaction, then a later explanation. The action belonged to
both groups. Wanting a shady seat was a reason, a sister's design was
the stated personal meaning, and an explanation of a different object
left only the shared group. Tests also cover Aiko's own reason,
hypotheticals, wrong speakers, and withdrawal of the later message.


## 11. Ordinary and grouped recall

54 checks passed. In `scripts.experience_shadow_replay` the local embedder
ranked the reason first for "why" and Aiko's response first for "did you
like", with both alternatives present. A controlled direct hit and one
spare sibling slot would add 85 or 75 estimated tokens respectively.
Neither alternative fit at zero spare tokens. The assembly test confirmed
identical prompts and no extra usage. This measures selection, not reply
quality or the frequency of useful alternatives in ordinary conversations.


## 12. Ongoing health snapshot

The local digest worker replay and independent read-only SQLite checks
reported one fully usable digest, one unusable mapping after expiry, and
full coverage again after in-place repair. A paired thin topic skipped
generation. The CLI fixture also distinguishes partial coverage, missing
rows, stale retries, manually pinned labels, and old shadow receipts from
v2 comparisons. These are aggregate measurements. They cannot reconstruct
old collector decisions or establish live conversational quality.

## Combined checks

The shared dependencies reached 687 test files. The representative
selection covered graph persistence, sources, workers, typed groups,
collector admission, retrieval, selection and the topic web endpoints.
959 tests and 22 subtests passed on that run. One old test expected an
unconditional promise from a conditional update. A related bus test had
the same expectation. Both failed identically on the starting revision
`1e198f01` in disposable checkouts of the relevant tracked files. The
test-only follow-up retains both conditional examples and adds
unconditional controls. The promise worker is unchanged. The focused
rerun passed 123 checks, including the health CLI. The affected selection
for the final three test files passed all 71 cases.
