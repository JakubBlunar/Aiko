# Topic grouping and memory quality

Follow-up to [grouping coherence](../rollouts/memory-quality-second-pass.md#topic-workers-and-grouping-coherence)
and [digest recall](../personality/awareness.md#f4-follow-up-validate-and-select-topic-digest-claims-at-recall).
These checks use fictional records in isolated stores.

## Rebuild demand

The [graph integrity tests](../../tests/test_topic_source_integrity.py)
seed two stable clusters and two unmatched memories through the real store
listeners. Editing one unmatched vector raised the waiting count from two
to three. Deleting, merging or assigning one left it at two. All four failed
before the change. The graph now derives the count from the difference
between tracked and assigned IDs under the same lock. All four passed,
including reset on a full build. This measures the pressure input to the
worker. It does not measure scheduler frequency or GPU usage.
85 focused and 153 representative affected tests passed, plus lint.

## Topic titles

Before the change an edited, deleted or absorbed title source still
appeared in the interest map. Both drafts in a simulated worker race
overwrote a changed topic or a concurrent rename. Four regressions now
pass. The same SQLite store was reopened in a second graph, including
the case where someone deliberately chose the placeholder as a name.
Existing persisted nonempty names have no origin flag. They are left
alone until relabeling or a normal rebuild. The worker rechecks the
displayed name and members when applying a draft. No added model call.
106 focused and 158 representative affected tests passed, plus lint.

## Source variety and corrections

[Group replay](../../scripts/topic_group_replay.py) uses the local
`tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k` worker. It fixes geometry
to isolate selection in a single topic and checks label inputs, digest
generation, reuse and recall from a reopened store 14 simulated days later.
Two fictional venue corrections crossed with copies from one message or
separate messages make four cases. Previously neither budget admitted the
correction in any case. Improving selection alone yielded four null
connections. Checking for an explicit correction before settling on the
focus alone brought the revised detail and its citation through in all
four cases at seeds 71 and 127. Same-message copies shared one slot,
independent reports could backfill, and all 17 members remained in storage.
This tests the worker and recall projection, not embedding quality, generated
titles or the final chat reply. No additional inference on the second pass.

113 focused tests also passed via the affected selector, plus lint.

## Shared decisions in topic digests

In eight initial model cases about rehearsal warmups and postcard swaps,
the drafts preserved the distinction in words. Five were rejected because
a report of a proposal or agreement was classified as an active intention.
Separately, seven deliberately unsupported drafts and one previously stored
digest exposed a validation gap. The worker could carry an unrelated
agreement across activities or lose the limits of an actual agreement.

The worker now gives shared decisions specific scope guidance. It can retain
a verbatim report as history when the source is an observation or declaration.
An actual intention keeps its scope. Common decision phrases need the terms
of a cited account. For unsupported historical links, independently supported
observations can survive. An old unsupported clause is withheld on read
and its digest can refresh in the ordinary queue. This is a conservative
wording check for common constructions, not a general entailment model.

Two held-out cases included walking only if the path was dry and enjoying
a harmony alongside a separate agreement about keeping rehearsal notes.
All 14 cases including the four correction controls passed at seeds 71
and 127. All 28 generations stopped normally, were reused on the second
pass and retained the expected meaning two simulated weeks later.
151 focused tests and 247 representative affected tests passed, plus lint.
