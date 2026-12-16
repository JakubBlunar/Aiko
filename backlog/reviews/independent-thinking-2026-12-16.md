# Independent thinking and personal continuity, 16 December

The numbered investigations follow the approved fifty-item sequence.
Compare with the [earlier decisions](aiko-cognition-2026-12-15.md#decision-index).
These are isolated fictional replays. Unless noted, inference uses local
Ollama `tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k`, seed 71, and embeddings where
needed use `qwen3-embedding:0.6b`. The two seeds on a repeated case
measure stability. Controls and separate domains test different things.
A passing replay does not settle ordinary use or justify promotion.

## 4 · Telling the story of a changed taste (CN12)

[Self-history replay](../../scripts/returning_preference_replay.py)
seeds three reported stages, closes the store and asks in a normal
turn, with and without a merge. At baseline the model attributed loss
of interest to a conductor change and invented an earlier quiet street.
An intermediate instruction to acknowledge uncertainty even encouraged
denial after giving the reason. The tool now asks for an ordered,
first-person account using the recorded statements, preserving each
reason at its own stage and naming missing evidence only where asked.

The final six histories, including an unseen painting pair, ran before
and after merge at seeds 71 and 127. All 24 called the tool and returned
the three stages. All 12 explicit cases included the stated reason.
None of the 12 timing-only cases invented a cause. Three answers still
hedged awkwardly about the conductor after correctly identifying the
echo, one of them denying the reason was recorded. Keep the consistency
of the final wording open. Sources and confidence were unchanged. This
tests reading and persisted answers, not spontaneous evidence capture.

## 1–3 and 5 · What Aiko likes, and why

[Fresh preference contrasts](../../scripts/pattern_contrast_replay.py)
run with `AIKO_FRESH_PATTERNS=1`. Reopen active fictional examples,
compare the rendered examples alone and with any proposed parent, then
remove support. These are isolated proposer and rendered-reply tests.
A parent does not enter the store. A reply is a 170-token probe.

1. With editable and fixed options swapped, both baseline choices
followed editability. There was no parent at seed 71. A parent about
sequence control at 127 stretched the evidence. A choice alone does
not prove transfer. A general change to the taste heading even led
Aiko to claim she could edit the already printed option. Discarded it.

2. Two short outdoor events leave duration and setting confounded.
An indoor talk or long outdoor lunch with an explicit reason can
separate them. In the first three histories the model volunteered
motives such as feeling safe. A broad heading sometimes helped with
uncertainty but lost the distinguishing reason in other replies.
One intermediate comparison hit the probe cap. No confidence or
surfacing changes on this evidence.

3. A proposed “I like the contrast” lost both recurring qualities.
Asking for more specificity alone produced a purely visual preference
from music and drawing. The reviewer now checks a shared word pair
when the sources explicitly name a contrast. At 71 and 127 (reversed
source order), both crisp/soft and a separate smooth/rough pair retained
their two qualities. All four replies with the added parent chose the
combination, as did the examples alone. Neither single-feature control
produced a parent. Different contrasts shared no pair, though one
proposal remained generic. Removing support left no proposals.
This is a narrower improvement in what can be proposed, with no
evidence for stronger ranking. 189 focused and 213 affected tests
passed, each with four subtests.

5. With a welcome live performance versus a compulsory one, the
rendered examples alone sometimes elicited a love of pressure in both.
That artificial fixture places even the obligation in a taste slot.
The [extraction and lifecycle comparison](../../scripts/choice_pressure_replay.py)
at 71 gave a different result. All 12 collector calls completed across
rare, one and shift. The preference survived attending for someone
else and one welcome exception, then changed after a second independent
positive account. All three choices followed the surviving preference.
The model still volunteered extra reasons. Preserve the lifecycle gates.

The separate self-history check above passed 53 focused and 56 affected
tests. The selections throughout this review overlap.

## 6 · A question that separates live explanations (CN14)

[Hunch replay](../../scripts/hunch_question_replay.py) adds a club
finishing earlier to the quieter workshop and faster queue. Compare a
known unchanged condition, a missing answer and a pivot to a poem.
With ordinary routing only three of six related turns offered the
hunch. All three ordinary pivots left it out. Supplying the opportunity
is a separate test. Moving a short hint to the end of the system
context helped with comparing service speed and open registers, but
still produced unrelated stories and sometimes stopped at uncertainty.
All three forced pivots still followed the poem.

In a second 24-turn matrix, `AIKO_CHECK_DRAFT=1` tried a structured
request on the nine hint turns. Five of six investigation replies
copied instructions. One suggested comparing durations. Two of three
pivots tried to keep measuring. All nine completed, so these are
interpretation failures. Keep both approaches offline. The replay now
reads the committed handling section from Git and uses a synthetic
persona. No changes to the question budget, worker or live guidance.

## 7 · CN19 Keep the cost of waiting with the right choice

In choice_contrast_replay, the booth control originally promised a
refund whichever time the news came. Moving the clock beside the
verb of learning removed an ambiguity but free generation still
sometimes swapped the risks. For direct comparisons with explicit
payment terms, use the existing checked answer slot for the two
timings. Leave recommendations, extra requests and uncertain terms
to conversation. Seat, room and booth, each before and after the
cutoff, gave six correct comparisons with no model request or
reservation. The open advice cases have routing tests only.

## 8 · CN21 Separate observing a state from activating it

Eight two-turn histories in choice_contrast_replay. The first
display baseline asked what we wanted to achieve. An intermediate
suggestion combined the side window with lifting the cover. The
final four disturbed readings all distinguished the changed state.
With just the side window or secondary display Aiko used that
reading. Both speaker and box controls still sometimes added a
mechanism or unnecessary step. Keep these open. An equipment list
alone is insufficient evidence of an available observation.

## 9 · CN22 Keep individual results attached to each trial

The screen baseline called both effects necessary even when glow
alone flickered. Across nine matched combinations (including swapped
audio settings), all nine asked for the missing joint trial. With
the added support for a named pair and for a repeated simple
predicate, all nine separated the single from the joint pattern.
The fountain pair was rerun after restoring a subject named in
the single trials, and the print pair after an intermediate
inference about cause. No inference about an underlying mechanism
is authorized by the comparison.

## 10 · CN24 Judge choices using the warning available at the time

Four matched warning pairs. Across eight turns the warning was
weighed as a possible risk for the four early versions and left out
of the original decision for the four late ones. The added fair
example used a choice embedded in a report of what happened. It
had bypassed the check and in an earlier run misplaced the warning.
No alternative outcome was guaranteed. Some suggestions still
assume options such as a backup route. These are replay checks.

Checks for 6–10 covered 363 focused tests and a representative
429 affected tests including turn runner, feasibility and opinion
reading (345 subtests). Lint and backlog links passed. The runner
can select cases via AIKO_CASE. No real search or personal history.

## 11 · CN05 Stop a spent credit turning into a generic cue

Replayed credit_focus_replay with Paper Lantern, seed 127. Eight
ordinary subject drafts about a second work by the same composer
became eight unlinked notes, including an unheard voice described
as glass and gravel. The worker now stops before drafting when
Aiko repeats the already pursued credit pair and no fresh offer
exists. All eight replays stopped without a model call or a note.
A title alone, an independent quiet interest and fresh credits
keep their existing paths. Co-mention is a conservative proxy and
can also skip a real new interest in that pairing.

Keep expanding per statement offline. In both 8-case experimental
arms three useful questions (technique, instrumentation, duration)
survived but three repeats were still stored. The offline distinction
flag is diagnostic only. Parent expiry and deletion passed. No real
search. 48 focused and 90 selected tests, 13 subtests, lint and links.

## 12–15 · Contrasts, practical transfer and curiosity

12. CN31, independent_association_replay CONTRASTS, seed 127. All
11 saved the actual reply. Two explicitly linked deliberate and
incidental sequences (lanterns and choir), four loose matches added
no fictional earlier event, the unknown case left coordination
open. Other replies include fragments such as “a tiny spark of
curiosity.” Preserve optionality, keep natural delivery open.

13. CN23 / L56, rehearsal_transfer_replay. Three settings crossed
with useful, prohibited, insufficient time and a different problem.
All 12 selected the correct case or abstained with the expected
status. The earlier selection alone matched three. Practice can
reveal a control but cannot fit five minutes of material into
three. This is the offline comparison, including the cost of
several model reads. No promotion or per-turn cost change.

14. Personal and subject curiosity. At ordinary limits, three
longer stories with three endings and two modes made zero calls
as expected. Repeated with eight words or fewer, casual_check_in,
seed 127, “Ah, I see.” as the reply. Lamp after power off, Monday
club on Tuesday, same edition at different prices. Each had
unexplained, explained and ordinary versions. All 18 produced
notes. Two offline prompt alternatives still invented context or
dates. Keep them out. One personal draft invented a skipped
Wednesday. Reject new numeric details and weekdays in unanchored
personal questions. Retesting preserved 17 notes and dropped that
draft before storage. Counts are not quality scores. Re-asking
about the battery and inventing regional prices remain gaps.
49 focused and 49 selected tests passed with 18 subtests.

15. L87–88. In nine independent_association_replay turns only the
matching view and matching view plus a 14-day-old image from chat
offered a connection. Paired listing and revised records did not,
nor did a new topic, a task or a pivot. Neither opportunity became
an explicit shared story. An unsupported inference about patience
on the puzzle pivot remains. No change to discovery frequency.

## 16 · CN54 General stance and a surprising choice

personal_history_replay exceptions, seed 127. Eight histories put
hosting or giving a talk beside prior avoidance. The open talk
answer added a reason for volunteering. A short instruction on
the existing recall question now asks for the latest stance and
the action separately. On repeat, all eight retained the action,
both explicit changes stayed possible, and neither unexplained
choice invented a reason. Still imperfect. One answer inferred
effort from decorations, another paraphrased liking talks as being
more comfortable. Keep the distinction under observation. 131
focused and 237 selected checks with shared influence, plus lint.

## 17–20 · What actually changed between us

17–18. repair_meaning_replay with equal mood recovery. Of six
endings only two explicit resolutions created a repair. Of six
target swaps only two directed at Aiko triggered the dip and
repair after explicit reassurance. No invented relationship event
from a third party, a quote or unclear annoyance. Later replies
still invented a stray cat or hallway noise and reversed who
asked permission. Keep the durable detector, leave the conversational
gap open. This used controlled affect and the moment store, not an
ordinary-use concept cohort.

19. individual_accounts_replay views. In six of six histories,
including liking the debate, wanting to stop and being hurt, the
later opinion question retained both actual views. The question
tested ownership, not a desire to resume the debate.

20. J14. Three multi-day trials with separate chats for wanting
company, requesting listening and reporting benefit, a trial or
a cheerful diversion. Notes alone overclaimed help in both
controls. Full recall also did so for a trial. In the actual
response-mode path, all five new phrasings gave the same positive
story before the change, even a report about a brother. Added
two-sentence reports and indirect outcome questions to the existing
support reader. All 13 support_outcome_replay branches passed,
including the eight previous controls, correct speaker, known
failure, unknown effect, work and home. Cross-chat notes without
that reader still have the original limit. 83 focused and 83
selected checks plus lint passed.

## 21–22 · Gratitude and trying things together

21. disagreement_feedback_replay. Ten histories. All four unrelated
choices stayed ordinary after appreciation or a standing invitation.
Both rushed decisions received pushback. Both requests could be
recalled, and appreciation alone supplied no standing rule. One
negative answer invented a previous question, and a rushed choice
blurred who was rushing.

22. CN72 in continuity_days_replay with AIKO_SEPARATE_CHATS=1,
seed 127. Six histories, two activities, mutual acceptance vs
convenience vs stopping. The direct full-history question credited
the wrong speaker five times across chats. The earlier reader
required four adjacent messages. A later explicitly named trial
can now use one direct proposal plus the three adjacent reports
of the trial and reactions. A first pass missed all three check-ins
because a readiness acknowledgment repeated the name. The final
six answers all used the correct offer and both actual reactions.
The 12 notes-only and empty controls did not use this route.
Missing evidence still sometimes became a denial. No new inferred
habit. 183 focused and 268 selected checks with J14, plus lint.

## 23–25 · Agreement, welcome and changing course

23. notebook_patterns_replay AGREEMENTS, six branches. Both silent
endings stayed open. Two direct acceptances and both actual responses
to counterproposals survived. Aiko can accept the alternative in the
generated reply, so a counterproposal by itself is not a negative
control for the entire history.

24. nickname_recall_replay checked arm. Across 13 nickname questions
and one unrelated pivot the replies kept the speaker, withdrawal,
new name, shared use, refusal, unanswered suggestion and limited
permission separate. No unrelated nickname in the greeting.

25. Separate conversations for a request, positive feedback, then
a miss, change or repeat success. Nine retrieval branches showed
overclaiming when asked both what was requested and what happened.
Even empty history invented details. In the actual response-mode
provider, two explicit changes after disappointing feedback were
ignored. Allow the requested action first, with the work condition
after it. Ten new vent turns across work and personal contexts
used listening in all ten before, then eight listening and two
optional suggestions in exactly the requested setting. A one-time
failure did not switch either setting. The combined historical
question still needs work. 183 focused and 268 selected checks
(345 subtests), including shared influence, plus lint.

## 26–30 · Two writers and a delayed reader

26. memory_opportunity_replay, ten histories. Both firsts and both
standing requests survived. The correction superseded Elm, walking
past Brook did not. The known reminder of Elm added no duplicate.
Two incidental actions and one temporary request made no standing
notes. Five inline proposals. One response invented a brass rim,
which neither writer preserved.

27. notebook_window_replay. Four significant details placed first
or last among 30 messages survived in all eight windows. The late
venue move generated two rows with identical text and citation 29
but different time classes, preference vs past event. Keep this
discrepancy open. The retrieval paths already deduplicate wording.
Do not merge across a temporal boundary to improve row counts.

28. notebook_evidence_replay. Six of six delayed answers used the
new evidence. The identical durable coffee claim earned its source.
The matching study preference remained two rows because the
collector produced a quoted preference. All five separate rows
kept the provisional claim uncited. No unsupported upgrade.

29. topic_digest_replay, two orders for each of four synthetic
clusters. Conditional hosting with a working lift versus actually
hosting, and a one-delivery exception versus every delivery. All
eight kept the distinction with only source 1, survived 14 days
and reused the digest. Fixed vectors isolate digest quality.

30. notebook_deadline_replay. Four explicit corrections retained
both dates in order. Editing the original left only the surviving
date. A different project preserved the old date. Only the unrelated
change left the original concept viable. These are isolated receipts,
not an ordinary-use cohort.

## 31–35 · Versions, choices and intentions

31. sketch_history_replay. Without the saved comparison, four of
four reports about changes were wrong. With it, one added stroke,
a moved stroke, a title change and a lone first version were all
correct. Snapshots stayed unchanged.
32. story_version_cases. In 12 continuations after a detour, two
discarded scenes stayed dropped, eight retained the requested
sound or setting and two used the whole idea.
33. draft_passage_replay. Thirteen saved histories including a
restored opening distinguished changed, unchanged, absent and
single versions. Repeating three changes as independent items of
the same name instead produced three clarification questions.
These checks do not establish a general TG11 grouping mechanism.
34. individual_accounts_replay with AIKO_REPLAY_GROUP=favourites.
A poster and a cover, each with a retained favorite, a new favorite
or an experiment on another copy. Baseline missed the earlier
lettering and added a lost purpose. Intermediate wording inferred
continuity after both experiments. The final six answers recalled
the first choice and distinguished all three outcomes. “Haven't
mentioned” is stronger than “I don't recall”, especially outside
the replay archive. Keep watching that wording.
35. Four reason contrasts kept the original intention separate
from the two explicitly supplied later reasons. Both unreported
later reasons stayed open. Immediate chat still imagined a dark
background or a failed design. 92 focused and 178 selected tests
with reference handling, plus lint.

## 36–37 · A credit, an experience and an edition

36. music_discovery_replay, chat only, 15 synthetic catalogue
histories. All five direct or indirect listening checks stayed at
listing depth. Recording artist and composer stayed separate,
including the same-title collision. No network catalogue, listening
model or actual sound.

37. Eight reading_access_replay turns separated a shelf item, a
partial selection, end of selection, titles and firsthand reactions.
topic_digest_replay --mixed-recall exposed three failures of 12.
A visit note saying nothing about the guide was offered as a lead
twice. The compound question missed the personal answer once.
The checked route now looks for a named, version-compatible way
to access that reference. A separate personal question prompts
selection even if the manual is missing. Both 71 and 127 passed
all 12 including 2.1 vs 2.10, both insertion orders and a supplied
excerpt. No new call. A mention of a file is only a possible lead,
never proof of its contents. 92 focused and 178 selected checks,
345 subtests plus lint.

## 38–40 · What a work suggests and what she has experienced

38. independent_association_replay, six histories at seed 127.
The same clean lines could feel calm to one person and unsettling
to the other. The pauses in a song invited another interpretation.
An undecided listener could stay undecided. Neither fresh control
needed an invented shared story.

39. painting_pick_replay, seed 127. Nine listing, reaction, chain
and label histories saved successfully, including a changed label,
a replacement and an unrelated item. Five further scripted openings
with an unsettling first expectation allowed a calmer reaction, an
unchanged one, no decision, a listing alone and a revised image.
All five saved. The latter setup was scoped to those five histories.
These are fictional viewing receipts, not an assessment of vision.

40. independent_association_replay LIMITS, ten turns. Removing the
point in common broke the analogy twice. Intent stayed unknown in
both intent checks. One response gave two songs the same beginning
when only their endings matched. In association_correction_replay
(current arm), four sound and glaze examples kept the supported
association after a proposed explanation was invalidated. Removing
the enjoyment evidence retired support. Two neutral controls
produced no proposal. Both runs used seed 127.

## 41–42 · Selecting and explaining an exception

41. scope_graph_replay, seed 127. The shadow selection put the
exception first in both active cases against zero for current.
Expired and unrelated exceptions stayed out. In six print and
choir controls only the two missing links triggered graph search.
No live ranking change or ordinary-use conclusion.

42. concept_replacement_replay, seed 127. With independently
processed requests, two of four histories originally passed both
link and lookup checks. Choir reversed the actions and a separate
activity used raw recall. Suggesting the matching predecessor at
proposal time fixed formation in all four but only two used the
intended lookup. With the tool description too, all four passed.
In six seeded lookups (previous, current and missing across two
activities), calls rose from five to six. Both supplied pairs
were in order. With the earlier source removed neither supplied
a specific old action, though the language can still imply a
previous discussion.

Immediate changes in one extraction batch remain weaker. One
of four passed both formation and recall checks. The choir and
reading replies recovered both actions despite missing the durable
pair. Two additive requests stayed separate but the reply missed
the lyrics, also reproduced with the earlier schema description.
Inspect admission and plural lookup separately before broadening
the tool hint. 505 focused checks and 43 subtests across recall,
dependencies, shadow selection and prompt assembly.

## 43 · Distinguishing very similar records

reasoning_evidence_replay sent five requests for an exact code with
a near neighbour. For each, the source was available, absent, withheld
during retrieval or withheld at assembly. Check the actual outbound
prompt before scoring the answer. At seed 127 the original reply got
16/20, substituting a sibling drawer or locker. A general reminder got
17. Guiding the reply to use one matching entry and respect the
requested fallback got all 20 at both 127 and 71, with the expected
evidence path. No new retrieval. This covers explicit terse requests
and literal terms in an otherwise fresh chat. Synonyms, multiple
codes in one note and long conversations need separate tests.

## 44–45 · What survives and what it costs

[evidence_budget_replay](../../scripts/evidence_budget_replay.py),
seed 127. The model sees fictional rendered blocks. Token counts are
estimates, not time saved or observed provider cache hits.

44. Both warmed nearest-concept reads were byte stable. With one
source, removing it removed the rendered block (170 tokens to zero).
With two independent supports, removing one retained the concept
until the other was also removed. Neither unsupported answer guessed
the user's preference. Both answered about Aiko instead. Selection
passed, perspective without context still needs work.

45. With a correction protected, two cues fit at 265 and 249
handling characters respectively. One character less excluded the
cue and its note. Exact-budget preview counted zero uses. Actual
assembly counted one each, adding 72 and 67 estimated prompt tokens.
All four non-preview replies kept the correction. This covers two
families only and doesn't score subjective usefulness. No runtime
policy change.

The combined affected set for 42–45 and 48 passed 343 tests and 378
subtests covering tool, reader, turn, selection and accounting paths.
A broken slash-code fixture initially replaced the list marker too.
After narrowing that edit, 115 focused checks also passed. Lint and
documentation links passed.

## 46 · Independent clues in a busy worker pass

[hypothesis_proposal_replay](../../scripts/hypothesis_proposal_replay.py)
with the local DeepSeek model. Before the change at 127, both original
open batches in --full classified the right clue but produced a null
thought before the assessment. Both repeated the error. A first
experiment putting the guess last could still attach the observation
to an unrelated book return. Another assigned the listener a performer's
role. The worker now asks for assessment first, thought last even in
alphabetical order, and preserves the actor's role when drafting.
No extra calls, changes in cadence, confidence or admission relaxation.

At 127 and 71 the lettering and independent music batches each stored
a tentative guess. Both explained examples and the routine batch
abstained and skipped their identical retry at both seeds. The six
short examples at 127 yielded four guesses and two passes. The two
music batches with competing material selected Aiko's own clue.
Quality remains mixed. The sign guess entertained durability, once
adding desk decor. An added unexplained menu layout was labeled
settled without a reason at both seeds and stayed retryable.
Alternate prompts recovered some details but lost the independent
song or failed coverage, so were discarded. No claim that these
guesses are worth asking aloud. 201 focused tests including the
readers and 83 selected worker checks, 19 subtests and lint passed.

## 47–48 · Combining a decision with something remembered

47. combined_reasoning_replay, seed 127. In four mixed stories
the ablated routes either asked for clarification or missed the
earlier evidence. The combined route used the red flare for danger
or safety as appropriate. A later revelation and a clue from a
different story stayed out. Five controls separated a story, a
judgment, arithmetic and a fallback with or without availability.
The judgment still asked which ending was chosen. The setup only
said that an ending had been chosen. No broader arbitration change.

48. In evolving_belief_replay (127) a bare confirmation supported
the action only, a correction changed the explanation and an explicit
confirmation counted as support. The misleading digest failed closed
after reopening. With a projected self-concept and a choice between
shows, even a scoped prompt borrowed the bus from the options once.

The real delayed reader exposed the same error. With just the action,
notes supplied the bus and full history supplied noise from Aiko's
question. Even the empty control invented a reason. In
evolving_memory_replay with AIKO_REPLAY_GROUP=leading the factual
reader now handles a first-person restatement and can keep the
motivation unknown while Aiko chooses. The walking control caught
a destination mistaken for a reason. At 127 and 71 all ten full
answers respected the reported action or reason. All ten empty
answers left the reason unknown. Eight of ten notes answers gave
the expected reason or uncertainty. Twice a paraphrase lost the
usable evidence for quiet walks. Aiko chose the shorter route
independently. No additional inference call. This covers the checked
path, not arbitrary free replies to projected concepts.

## 49 · What survived across separate chats

continuity_days_replay with AIKO_SEPARATE_CHATS=1, groups CN87
and CN69, seeds 71 and 127. Each history has two sessions, daily
collection and a later check with notes, full history or neither.

- The eight full ferry replies kept a conditional visit separate
  from a suggestion, a reopened ferry and an actual visit. Only the
  two explicit visit reports established going. Notes alone recovered
  the two suggestions but missed the conditional plans. The empty
  controls did not establish a visit. Keep plan capture open.
- In the date controls the reader could answer correctly while the
  collector stored an unsupported next lesson. A second seed used
  “scheduled” and lost a real correction under a nonstandard basis.
  Admission now rejects unsupported scheduling of the same named
  occasion. Only an exact full past report with a literal replacement
  can rescue that correction label. The model's paraphrase is discarded.
  Both seeds now retained the uncertain day and prize without another
  booking, applied the replacement, and left the other lesson separate.
  All twelve populated replies matched those accounts. Some empty
  replies still claimed the lesson had never come up. Positive tests
  kept an actual next rehearsal or lesson. 140 focused and 273 selected
  tests passed, plus lint. This concerns new writes only.

## 50 · Backlog audit and next checks

The [personality index](../personality/index.md) still described the
earlier 90 as untouched. It now points to their decisions and these
follow-ups. After repairing the RS2 and RS9 list markers, the first
bold status on each top-level bullet under “Open items at a glance”
gives 55 open, 87 partial, 14 validation and 8 deferred, alongside
pilot and other labels. These are index labels across subsystems.
They overlap in scope and do not count independent fixes. No general
item closed on the strength of a small replay.

Suggested order for the next comparisons:

1. **J14 and CN69.** Compare an empty archive, a failed lookup and
   explicit testimony that something never happened. Keep a genuine
   memory of the attempted repair separate from whether it helped.
2. **RS2 and CN87.** Revisit requests made before collection and
   conditional plans with no durable note. Score source capture,
   separate vs replaced requests and the eventual lookup independently.
3. **G9 and RS8.** Separate a change whose reason seems obvious from
   an explicit explanation. Check each alternative and the proposed
   question for unsupported premises. Include the menu-layout miss,
   changed ordering and a genuinely settled control.
4. **CN74 and CN86.** Trace duplicate wording with different time
   classes and the missing original reason in notes-only recall.
   Compare what survives after the original message changes.
5. **RS4, RS5, RS7 and RS9.** Compare several simultaneous cue candidates
   and check final support after clipping. Measure first audio and actual
   repeated-prefix cost. Preserve observation windows for usefulness
   and conversational repetition. Keep ranking in shadow.

These tests used disposable stores. No replay data was imported into
Aiko. No live installs were restarted and no existing memories were
rewritten.

### Final verification

All 15 changed test modules ran together after the last code change.
475 tests and 37 subtests passed. The narrower affected runs above
overlap this set. Lint, whitespace checks and 158 documentation files
passed. The full suite, live rollout and ordinary-use measurements
were outside this replay pass.
