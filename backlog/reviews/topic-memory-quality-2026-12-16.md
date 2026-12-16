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
