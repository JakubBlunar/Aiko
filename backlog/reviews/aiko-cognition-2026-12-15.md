# Cognition replay results for 15 December 2026

[Queue and acceptance criteria](../plans/aiko-cognition-2026-12-15.md).
Unless specified, local Ollama runs use `tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k`,
8192 context, seeds 71 and 127 and disposable fictional histories. Where
embeddings are required, use local `qwen3-embedding:0.6b`. Assess stored
meaning and visible words against each history. Repeated seeds check
repeatability. They do not measure prevalence in real conversations.

## CN73 · Opportunity audit, baseline gaps

Run [memory opportunity replay](../../scripts/memory_opportunity_replay.py)
with `--model` and `--seed` for each seed. The minimal persona and real
notebook provider fed the ordinary reply, followed by extraction with a
two-message minimum. All 20 turns completed, all batches stopped normally
and all stores matched after reopen. The worker inserted 13 rows.

- Both first achievements were captured on both seeds. One performance
  also acquired unsupported pride as a durable preference.
- One of two relocations survived as a new record beside the old venue.
  The other proposal used an invalid basis. Both visits left the venue
  alone. Both repeated facts were already covered, one acquired a duplicate.
- Both implicit and both explicit requests retained some instruction.
  Only two preserved it as the speaker's request. Both explicit cases
  recast it as something Aiko will do. Neither one-off request persisted.
- Neither casual drink was saved. Both trivial stand adjustments were.
  Across ten consequential turns, nine retained the essential update in
  some form, seven also preserved the requested actor or speech act.
  A saved update does not establish that later recall prefers it.

## CN79 · Notebook path traced in replay

In the same 20 freely streamed replies four markers appeared. All four
used the self form with a user quote, all failed the speaker check and
none reached admission. This differs from the earlier installed-model
sample. Aiko also claimed a shared rehearsal or updated notes without
support in the two relocation replies. Keep the speaker check intact.

[Eight scripted transport and storage tests](../../tests/test_memory_opportunity_replay.py)
separate a voluntary pass from a checked answer, gesture, cancellation
and unavailable store. Additional controls cover invalid JSON, wrong
speaker, refused evidence, both subjects and a repeated note without a
second insert. The counters live only in replay. No production text
logging was added. Focused 92 and affected 8 passed, along with lint.
