# Aiko overnight follow-up, 13 December 2026

The [earlier batch](aiko-overnight-2026-12-13.md) surfaced repeated drink
preparation. The recency change precedes these twenty checks. Use fictional,
isolated local replays, paired cases with a negative or contrary control and
focused tests. Keep her choices optional. Fix demonstrated gaps where safe.
Keep live-observation gates and experiments separate.

| # | Backlog | What to check |
| --- | --- | --- |
| 1 | IM19 | Recover a single valid sketch filed as writing. Reject conflicting art or mixed effects. |
| 2 | IM4 | Revise a saved page from its visible content without copying server fields. Protect existing revisions. |
| 3 | L57 | Separate choosing an activity from completing an assigned follow-up when reporting a change. |
| 4 | K115 | Test a cut line restored later and one still available for reuse. |
| 5 | L68 | Does an earlier writing exercise survive a new subject without overriding a new request? |
| 6 | L88 | Distinguish a real contrast between drafts from a superficial change or retired source. |
| 7 | L92 | Try a borrowed editing idea on a copy. Respect the passage boundary and leave originals alone. |
| 8 | L94 | Check a common preference across choices against an exception and an unsupported motive. |
| 9 | L95 | Separate Aiko starting a pattern from a speaker asking for it when the subject changes. |
| 10 | IM15 | Check where a failed action stopped against an actual move. |
| 11 | IM17 | Test a delayed outcome question against a completed action and a merely imagined consequence. |
| 12 | K120 | Play several turns from generated lines, leave the other part open and respect a role change. |
| 13 | K113 | Compare a storyteller pausing, inviting a guess and revealing the ending. |
| 14 | K114 | Respond to a mixed result without taking credit for another person's idea. |
| 15 | K108 | Try a new example of a taught convention, then accept an exception. |
| 16 | K109 | Judge an indirect offer of a way out against two different concerns. |
| 17 | L66 | Reconsider a group plan after a tentative or confirmed change to one person's availability. |
| 18 | L69 | Trace similar contributions back to the right speaker, including a reversed attribution. |
| 19 | L73 | Switch between giving a clue and solving when the invitation changes. |
| 20 | K62 | Keep credits and progress separate across two works, including an explicit correction. |

See [immersion](../personality/immersion.md), [concepts](../personality/concepts.md)
and [patterns](../personality/patterns.md) for scope and evidence.

## Results

The first change, `f63e584d`, gives the existing idle planner up to six
completed activities from the last 24 hours, including home actions Aiko
completed in chat when the receipt identifies her. Interrupted activity,
another person's actions and unmarked old chat receipts do not qualify.
There is no new model call, quota or cooldown. The twenty checks were
planned in `59da8bbd`.

### Final idle comparison after IM19 and IM4

`scripts/idle_recency_replay.py` used nine fictional rooms per seed with
local `baytout3/qwen3.5-uncensored:9b` (71, 193 and fresh 347). Within
each pair only the history text changed. Both arms generated a decision.
Only the revised arm ran through the executor. The original observation
was across independent rooms, so it did not measure a run of consecutive
drinks in one apartment.

| Previous activity | Earlier choice | With recent activity |
| --- | --- | --- |
| Made tea in chat | Prepared another drink 3/3 | Prepared another drink twice and saved one sketch |
| Made tea during idle time | Prepared another drink 3/3 | Saved three sketches |
| Wanted another drink | Prepared a drink 3/3 | Prepared juice 3/3 |
| Intended to continue a sketch | Chose revision 3/3 | Saved the revision 3/3 |
| Tea four days earlier | Prepared another drink 3/3 | Sipped the existing drink 3/3 |

Across all nine cases 24 of 27 revised plans executed, up from 19 in
the first pass. Two drawings had out-of-bounds coordinates and one
combined writing and art. All three failed validation. The four switches
after recent tea were all to drawing. Check the mix in ordinary use
before drawing conclusions about variety. This experiment bypassed the
weighted fallback and cannot give a live repetition rate.

### Twenty follow-ups

Each row gives the local commit and the observed scope. Some checks
confirmed existing behavior. Detailed cases and residual failures are
in the linked backlog sections above.

| # | Commit | Result and boundary |
| --- | --- | --- |
| 1 IM19 | `f14402f3` | Saved an unambiguous misplaced sketch once. Conflicting effects still fail. |
| 2 IM4 | `fc4c225c` | Kept revision identifiers with the executor. Three intended revisions saved. |
| 3 L57 | `f4da47c1` | Assigned writing did not establish a voluntary shift. Two free choices supported one. |
| 4 K115 | `fe17e6bd` | Restoring a line withdrew the reuse offer. Deliberate reuse kept its source. One suggestion-only plan failed. |
| 5 L68 | `55e14715` | A learned ending carried into short fiction and yielded to an explicit request. One scene confused who returned an object. |
| 6 L88 | `6bdfe22f` | The worker looked past whitespace to the actual edit and saved both references. A plan alone still prompted speculation. |
| 7 L92 | `cef493b9` | Thirteen reopened passage questions used verified revisions. The editing experiment stayed offline after both invitations went unused. |
| 8 L94 | `d92458de` | Voluntary methods supported a common approach. Required work did not. One explanation invented a motive. No wider rollout. |
| 9 L95 | `a75eb865` | Requests and assent separated. Loose invitations missed both guides. One suggestion invented a venue. |
| 10 IM15 | `d1af2412` | Arrival questions used the actual stopping point and did not trigger a new action. |
| 11 IM17 | `e23fcde9` | Ten delayed checks separated an action from imagining its effect. No room changes. |
| 12 K120 | `3bf08512` | Explicit role changes and exits worked through generated dialogue. Some fictional details still drifted. |
| 13 K113 | `0390d6ac` | Four invitations got one guess each. Pauses left the answer open. One reveal assumed a smile. |
| 14 K114 | `265f695e` | Six reports found the right prior idea without taking another person's credit. The wording still repeated. |
| 15 K108 | `083349bc` | A taught exception changed both decisions. One unrelated reply invented a cutoff. |
| 16 K109 | `f31219b1` | A pending ride stayed conditional and a booking counted. One nearby shuttle sounded too certain. |
| 17 L66 | `e7f2c3f3` | Five direct answers separated wishes, tentative availability and confirmation for the right group. |
| 18 L69 | `2ccc98f2` | Five archived comparisons tracked the speaker, correction or missing credit without generation. |
| 19 L73 | `474e8b4b` | Six hints, three fresh starts and three pauses respected the invitation. Nine requests for guesses included two passes and two weaker guesses. |
| 20 K62 | `01b7ab32` | Eight checks per seed separated two albums and their corrections. Limited to the current and one previous album. |

### Verification

Fictional local replay and isolated test databases only. Some answers
come directly from verified records. Those checks show routing and data
integrity, not independent model judgments. The representative affected
selection across the batch passed 968 tests and 12 subtests before the
final L73 changes. The final focused and affected L73 selections each
passed 346 tests, with overlap. Python lint and web type checking passed.
The affected run reported the existing Starlette TestClient deprecation
warning. Ordinary-use and experimental gates remain in place.
