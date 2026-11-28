# Worker and ordinary-turn checks through 28 November 2026

The review used a read-only SQLite connection and the six retained app logs
from 02:44 on 27 November up to 23:54 on 28 November (Europe/Bratislava).
The logs contain 37 completed chat turns. Worker runs, generated questions,
and completed chat turns have separate counts. The review did not modify
the installation or restart it.

| Item | Decision | Evidence and next acceptance check |
| --- | --- | --- |
| [P54 embedding joins](../personality/shipped/perf.md#p54-share-an-embedding-request-between-simultaneous-cache-misses) | Close | All 37 completed turns carried both counters. Three joined an in-flight call. Their median wait was 422 ms. |
| [G8 activity summaries](../personality/workers.md#g8-refresh-activity-summaries-when-an-existing-session-grows) | Fix duplicate writes; keep growth validation open | From 12:54 to 23:52 on 28 November, 592 aggregation results carried duration and 592 distinct computation timestamps. All had the same session ID and zero seconds. The 402 interpretation runs in that period returned no result. The newest collected activity ended on 19 November. A positive ordinary-use check needs an extending session and a subsequent interpretation threshold crossing. |
| [G9 hypothesis proposals](../personality/workers.md#g9-let-a-worker-remember-a-well-founded-abstention) | Keep open; quality issue observed | Of 23 logged proposer completions, 15 reported a full shelf and eight reported evaluation counts. The database contains 11 proposals created on 27–28 November. All 11 have quotes in their offered source snapshots. Nine also match the canonical memory text; the other two cite topic summaries. All 11 have an ask count of zero. One proposal turned Aiko bringing a picture frame into her room into a question presuming the speaker's plans for it. A full shelf or a rejected proposal cannot demonstrate deliberate abstention or a successful conversation. |
| [H44 hypothesis graduation](../personality/health.md#h44-validate-graduation-evidence-after-the-loop-repairs) | Keep open | Across 173 retained hypotheses, the only graduated row still dates to 12 October. There are no merged rows. The fresh cohort adds no post-guard exit to check for two independent confirmations. |
| [H14 matching negative affect](../personality/health.md#h14-verify-negative-affect-concepts-reach-matching-context) | Keep open | No user affective concept was created after 21 November. Looking back to 24 October, two user labels explicitly described downbeat affect. One had no recorded inclusion. The other entered the flex lane on a turn about different software work. This does not demonstrate source-supported negative affect surfacing on the matching topic. |
| [P53 startup](../personality/perf.md#p53-reconcile-the-memory-search-index-without-rewriting-it-on-every-boot) | Keep open | The logs contain one model warmup completion. Full startup still needs comparable cold and warm measurements; a model warmup is only part of startup. |
| [K111](../personality/patterns.md#k111-let-a-small-disappointment-catch-up-after-the-rush) and [K112](../personality/patterns.md#k112-miss-a-small-ritual-inside-a-welcome-change) | Await a later conversation | The latest retained assistant turn was at 11:47 local time on 28 November, before the evening changes to these routines. |
| [L87 quiet curiosity](../personality/concepts.md#l87-wonder-about-the-exception-in-a-familiar-pattern) | Await fresh cue generation and delivery | The latest stored curiosity seed was generated at 16:48 local time, before the revised prompt was committed at 23:48. A stored seed followed by an eligible conversational opening is the next useful observation. |

The isolated G9 replay ran six fictional cases on the local Qwen 9B at seed
71. The explained choice and routine errand stored no hypotheses; identical
retries reused both abstentions. The four other cases stored questions about
the observed choices. The ordinary proposals above show why replay alone
cannot close G9. [Replay](../../scripts/hypothesis_proposal_replay.py)

To repeat the operational checks, take completed `app.turn_runner` lines
containing `turn done:`, and count `embed_waits` and `embed_wait_ms` on the
same line. For G8, compare `last_session_id`, `last_session_seconds` and
`computed_at` from the aggregation worker's result. For G9, compare the
stored `quality.inspiration` quote to its source and read the check question
before inspecting the ask count. Source agreement and question quality
answer different questions.
