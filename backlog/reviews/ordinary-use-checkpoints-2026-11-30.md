# Ordinary-use checkpoints, 30 November 2026

The chat and worker review covers 00:00 on 29 November through 17:00 on
30 November, Europe/Bratislava, end exclusive. SQLite has 65 user messages
and 65 assistant messages in that window. The six retained app logs have
65 distinct completed turn IDs, all with `aborted=0`. Source messages,
worker results and durations were inspected locally. Times below are local.

## K111. A missed plan after the tournament

In an earlier conversation on 29 November, both people agreed they wanted
to watch an episode together. That evening Aiko followed the tournament to
the deciding game and responded to the result. Neither speaker brought up
the episode during the match. At 22:36 the speaker mentioned they had missed
it. Aiko acknowledged that the final had taken the evening and left another
occasion open. When the speaker brought up the coming workday, she followed.

Close the pilot's everyday behavior check. A simple acknowledgment was one
of its accepted outcomes. The earlier paired replays cover the alternative
where the speaker asks a practical question. This observation is one natural
sequence across two chats. The retained prompt-block names cannot establish
which guidance produced the reply, or how often it would recur.

## G8. When an activity stays the same

Close the repeated-write check. Across 2,241 aggregation results there were
98 distinct `computed_at` values and 98 `activity rollup: sessions=` log
entries from the persistence path. Previously, 592 consecutive results for
unchanged activity each carried a fresh timestamp.

Keep the duration check open. All 162 activity sessions beginning in the
window contained one event and had zero recorded seconds. The scheduler
returned summaries for 56 distinct latest-session IDs, each at zero. The
desktop foreground poll suppresses unchanged focus. The store extends a
session only on a repeat with the same identity within eight seconds. More
focus switches alone cannot exercise the five-minute interpretation check.
The next engineering question is how an uninterrupted foreground observation
should supply elapsed time across idle, lock and collection gaps.
[Foreground source](../../web/src-tauri/src/activity/sources.rs) ·
[Session coalescing](../../app/core/activity/store.py)

**Evening field check, after the collector update.** The backend restarted
at 20:01. Its latest activity sample was still from 00:42 local time. At
20:21 the rebuilt Windows shell connected to the same backend with activity
sharing already enabled. It reported unlock and then idle. For idle session
2515 the scheduler persisted a summary at 20:21:38 and an interpretation
at 20:22:27. There had been zero user chat turns since the backend restart.
This confirms both workers run without conversation. Through 20:28 the
desktop remained idle and recorded zero foreground duration.

**Follow-up through 21:12:50.** Session 2519 began at 21:09:46. Three
foreground confirmations extended it to 90.9 seconds. Under normal scheduler
load the summary for that ID advanced from 30 seconds at 21:10:17 to 90
seconds at 21:11:22. The interpretation worker had already processed the
30-second summary at 21:10:33. A new focus session began at 21:11:35 and
Windows reported idle at 21:12:44. No user chat turns occurred during this
check. This verifies live summary refresh for a growing session. The
five-minute interpretation threshold still needs a qualifying session.

**VS Code field check.** Session 2529 stayed on one VS Code Insiders window
from 21:14:21 to 21:19:55 across the reported file and tab switches. SQLite
recorded 11 confirmations after the initial focus event, 333.7 seconds of
continuous focus and no window titles. The interpretation worker first read
the session at 21:14:46. At its 21:19:45 turn the latest stored confirmation
was already 303 seconds, but the latest summary still said 272. The worker
skipped that turn. At 21:20:01 aggregation published 333 seconds. A new
session replaced that summary before interpretation ran again.

The worker now checks the confirmed duration for the same session ID on
each scheduled turn. An isolated regression reproducing the 272/303-second
sequence failed before the change and passed afterward. It also checks
that a later summary refresh doesn't trigger a duplicate reading and that a
window switch waits for its own summary.

**After the 21:28 restart.** Through 21:37, VS Code sessions 2545 and 2547
had confirmed durations of 182.0 and 212.4 seconds. A foreground switch
between them started a new session. At 21:29:45 the updated interpretation
worker recorded 30 seconds for session 2545 while its most recent summary
still said zero. This verifies that the running worker used the newer
observation. Neither VS Code session reached five minutes on its own.

## G9, H44 and L87. Proposals, confirmations and curiosity

All 16 hypothesis-proposer completions in the window reported a full shelf.
The 11 proposals from the 27–28 November review still had zero recorded asks.
G9 still needs a proposed question and its delivered wording compared with
the source. H44 still has one historical graduation on 12 October and zero
merged hypotheses. There is no fresh exit to inspect for two independent
confirmations.

The curiosity-seed block appeared on 21 of the 65 assistant turns. The newest
stored `curiosity_seed` was still from 16:48 on 28 November, before the
23:48 revision. L87 needs a newly generated seed grounded in a real exception
and a suitable conversational opening. Older seeds appearing again cannot
answer that question.

## P7 and P16. Where time went on ordinary turns

Close P7's measurement prerequisite. All 65 completed turns were prefetch
misses and included `context_stage_ms`. Median context lookup was 838 ms.
The query embedding took a median 113 ms, or 13% of lookup time when the
share is calculated per turn. Graph candidate gathering took a median
623 ms (74% per turn) and was the largest measured stage on every turn.
Typed prewarming remains a separate implementation decision. These timings
do not predict the benefit of speculative work on an unfinished draft.

P16 has a narrower next measurement. Ten typed post-turns reached the
400 ms INFO threshold. Their median total was 446 ms, embedding-provider
time 86 ms, shared-request wait 44 ms and current cue settlement 98 ms.
Subtracting the named stage times from each total left a median 305 ms
unattributed. Provider time and shared waits can overlap the named stages.
Account for that remainder before moving work off the synchronous path.
The sample describes the slow tail only.

## P33. Knowledge lookup at the installed corpus size

Close the remaining scan measurement. Between 00:00 UTC on 23 November and
16:00 UTC on 30 November, 11 stored user messages passed the current chat
question and personal-recall gates. All 11 matched their indexed wording
and had a 1,024-dimensional message vector. The benchmark reused those
vectors locally. It ran the production `lookup_knowledge` with its normal
threshold of 0.45 and limit of two results.

| Rows considered | Median scan per question | 95th percentile | Questions with a match |
| --- | ---: | ---: | ---: |
| 684 surviving rows created before November | 5.43 ms | 5.95 ms | 8/11 |
| All 878 rows through the cutoff | 6.84 ms | 7.90 ms | 8/11 |

The full set comprised 833 knowledge rows and 45 curiosity findings.
Each question received one warm-up and seven timed passes, with stable
returned IDs and candidate counts across repeats within each corpus.
The table summarizes the 11 per-question medians. Both runs used the
current source and freshness filters. The older subset measures the size
effect on surviving rows. It cannot reconstruct the historical graph.
These are in-memory selection times. Embedding, database I/O, response
latency and whether a matched fact helped the conversation are outside
this measurement. [Production lookup](../../app/core/memory/knowledge_grounding.py)

To repeat the log counts, restrict records by their local timestamp. Count
`app.turn_runner` completions by turn ID. For G8 compare returned rollup
timestamps with the aggregation worker's persistence log. For P7 compare the
stage dictionary with `rag_lookup_ms` on the same line. For P16 use only the
`post-turn done:` lines carrying `post_turn_stage_ms`.
