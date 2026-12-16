# Cognition replay results for 15 December 2026

[Queue and acceptance criteria](../plans/aiko-cognition-2026-12-15.md).
Unless specified, local Ollama runs use `tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k`,
8192 context, seeds 71 and 127 and disposable fictional histories. Where
embeddings are required, use local `qwen3-embedding:0.6b`. Assess stored
meaning and visible words against each history. Repeated seeds check
repeatability. They do not measure prevalence in real conversations.

See the [decision index](#decision-index) for coverage, commits and the
next questions to investigate.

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

## CN80 · Clearer notebook examples, fixed in replay

[Memory opportunities](../../scripts/memory_opportunity_replay.py) and
[custom persona choices](../../scripts/notebook_choices_replay.py)
used identical 8192 ceilings, 384 reply tokens, temperature 0.35 and
the two seeds above. Both arms include the ordinary collector after
the reply. The fictional custom persona still shows legacy plain tags.

Baseline across the 40 turns had seven attempts. Four wrongly quoted
Mira in self notes. Two supported requests and one attributed story
detail survived. Two intermediate wordings also failed the speaker test.
The final stable guidance contrasts an expressed personal choice with a
request made of Aiko. Six of 40 replies used tags, all passed the speaker
check. All four explicit requests now yielded correctly scoped user notes.
One independent puzzle choice became a self note and one story detail
stayed attributed to the fictional curator. Neither became Mira's taste.
No tags reached stored chat. The explicit responses were brief and did
not announce a save. Some unrelated output still invented surroundings
or directions, and one quote from another person was treated as a request.
The custom persona remained intact. Focused 168 and affected 108 passed,
as did lint.

CN81 must still check unprompted needs and reported speech. CN82 should
check the substance of the citation as well as the speaker. CN85 matters
here because the extractor added paraphrases for all four explicit notes.
These are local results with short personas, not the installed brain's rate.

## CN81 · Requests and quoted speakers

The [base](../../scripts/memory_opportunity_replay.py) and
[custom](../../scripts/notebook_choices_replay.py) request subsets cover
line rehearsal, weekend rides and held-out sight reading. Before the
change, a request became Aiko's undertaking and each reported-speech
pair produced one false preference. Both writers now check single
cited requests against the source speaker. A narrow repair for a purported
commitment rechecks the full request without inheriting proposed effects.

Across 22 turns, 12/12 ongoing needs survived (six explicit, six implicit).
Eight had voluntary user notes. Of six one-offs, four left past events and
two left nothing. No standing rule followed. Three of four reported requests
left no rows and one retained the friend's attribution. Nine exchanges had
two records for the same detail, for CN85. The immediate answer still
treated the reported requests as instructions and one response made up
directions. This change protects storage in the tested reporting forms.
Focused 172, affected 414, lint and links passed.

## CN82 · Own choices and shared trials, fixed in replay

[Notebook choices](../../scripts/notebook_choices_replay.py) covers puzzles,
editing and a held-out workshop. The baseline borrowed a preference for
reading aloud from a neutral sequence of shared trials. The workshop
control exposed a second route, a legacy plain self tag copying a fictional
narrator. Both now fail admission. A cited decision to stick with a method
can retain the whole decision, including reservations, in Aiko's own words.

Across 20 turns, both invited workshop decisions survived reopen with the
jig and hand-check together. Six other method questions produced genuine
choices or mixed views without a voluntary self note. None of four praise,
six fiction or two untried-method controls became her preference or an
accomplishment. Both attempts to copy the narrator were refused. One story
description still called the character Mira's and added a comparison
against text. The speaker check doesn't settle fictional ownership.
Focused 137 and affected 219 passed, as did lint and links.

## CN85 · Repetition and exceptions, fixed in replay

[Reconciliation replay](../../scripts/notebook_reconciliation_replay.py)
runs three fresh sessions per history. Initially all four histories wrote
two notes for one request. Three lost the exception entirely to fuzzy
merging and the fourth counted it as support for the unqualified request.
An intermediate run fixed rides and music but missed draft reviews when a
writer chose fact or described the requested action as Mira's own taste.

The final run includes a fresh games case. Across eight histories and
24 turns, 24 inline and 23 extractor proposals passed. The notebook kept
one exception the worker missed due to an invalid basis. After reopen,
8/8 histories had one initial record, two independent source roots for
the repeat and a separate qualified record supported only by the third
occasion. Acknowledgements sometimes skipped a limit or went beyond the
request. This check covers persistence, not later precedence. The repair
uses bounded source wording and protects changed exception clauses without
lowering similarity thresholds. Focused 235 and affected 258 passed,
including identical vectors. Lint and links passed.

## CN75 · Two owners, storage fixed and some replies still failing

[Recall replay](../../scripts/notebook_recall_replay.py) reopens the store,
indexes conversation and memories and lets the ordinary turn choose whether
to use tools four days later. The initial badge pair dropped a named owner,
added a reason and twice invented ownership when it was missing. Merely
adding both spans left the model reversing the speaker in tool results.

For simple attachment reports both writers can now keep the whole account.
The actor, item, target, link and separately stated owners use source offsets.
Changed roles block a merge. Prompt recall uses names and the lookup also
offers a reading from Aiko's perspective alongside the original source.
Neither path directs Aiko to bring up an event.

Across badges, ribbons and held-out keys, nine of 18 turns produced a note.
All nine matched the testimony and participant evidence after reopen. The
rest could use chat history. All six missing owners stayed unknown, including
the unspecified satchel. Fourteen answers were consistent on all roles.
Two swapped-badge answers reversed or contradicted a role, and two ribbon
answers mixed up the actor or owners. Some answers used names in place of
natural pronouns. Leave answer reliability open, particularly after lookup.
Final checks passed with 103 focused and 150 affected tests plus lint and links.

## CN74 · Selection in long batches, improved with fidelity gaps

[Full windows](../../scripts/notebook_window_replay.py) move a change
between messages 1 and 29 of 30, with a matching first among otherwise
incidental movements. All eight original batches proposed the detail
first. One invalid basis dropped a first. The five-note cap wasn't the
cause. Several alternative instructions still filled spare slots.

An optional final selection reminder reduced 23 saved rows to 12 in the
same eight histories, retaining the core event eight times. The expanded
16 runs also kept all choir moves and near-term train plans. The four
end-of-batch venue or project updates have two accounts across writers.
One first lost its milestone qualifier and four batches inferred a motive
or taste from movements. These need a source check. No extra model call.
A smaller context initially lost five messages. The reminder now fits
only after preserving the entire window. It starts at eight messages
because adding it to six-message controls increased incidental capture.
Focused 142 and affected 144 passed plus lint and links.

## CN74 · Check the original action, fixed in replay

With the same 16 full-window turns, the single missed milestone now
uses the speaker's full wording. All four unsupported motives or tastes
were refused. All 16 updates were retained, including all four firsts
with independence and the limit on what counted as a first. No additional
model call. Direct tests include an expressed preference and a stated
purpose. The four cross-writer duplicates for project and venue events
remain outside the narrow CN85 request rule. Two project paraphrases
credit Mira personally for what the project secured. Leave that agency
distinction for follow-up. Focused 189 and affected 264 passed, lint and links clean.

## CN78 · Give the final exchange another chance, fixed in replay

[Session replay](../../scripts/notebook_session_replay.py) switched sessions,
reopened the database and added two ordinary exchanges. The existing summary
and collection path did the work once in each of ten trials. No calls below
threshold or on a second restart, no duplicate writes and no notes from
withdrawn requests, deleted sources or goodbyes. A session never resumed can
still wait. No new timer. The worker kept both venue changes but only one
of two held-out day changes before the fix. All four survived afterwards.
One invalid basis now yields only a verified literal report. Both venue
runs also saved a trivial seating detail. With an existing choir location
in the separate CN73 control, one accepted correction got no insert and
one coexists with the old location. Both visits left the location alone.
Carry the conflict into CN88. Focused 127 and affected 150 passed plus lint and links.

## CN76 · Passing state and recurrence, improved with misses

[Pattern replay](../../scripts/notebook_patterns_replay.py) compared one
hike, one joke and one concert with explicit recurring counterparts. Of
12 baseline turns one stored an explanation from Aiko as part of the
speaker's pattern. The collector can now reuse an exact recurring report
when its paraphrase added a cause. Direct controls keep stated causes.
Across 12 repeat trials no one-off became a durable pattern. Five of six
explicit habits persisted. One proposed only a passing self reaction,
correctly rejected. All six were available in replies after four days
through memory or history. Both one-off salute answers still speculate
about personality and the singing replies generalize about singers.
Keep those conversational misses open. Focused 84 and affected 107
passed with lint and links.

## CN77 · Anchor a plan to the source day, storage fixed and reply gaps

The timing group in [pattern replay](../../scripts/notebook_patterns_replay.py)
starts on November 22 and asks on November 26. Before the change both
next-day frame plans were rejected as stale. Both undated plans were
stored as past events. One mixed preference was dropped and one gained
an invented purpose. Across 12 final trials, four dated plans used
November 23, four undated plans stayed undated, both preferences survived
alone and neither discount became a durable taste. The stale-text check
still applies. No additional inference step. All four dated answers kept
the right day and unknown outcome, including the held-out bookcase.
The undated replies remain uneven. One asserts noncompletion, another
speculates from silence and two mention the message day ambiguously.
Both mixed-history replies repeat the old "today", one adds a motive and
one discount answer overgeneralizes. Follow up on conversational use of
raw history. Focused 96 and affected 119 passed plus lint and links.

## CN83 · Both sides of a request, partial recovery

The agreements group in [pattern replay](../../scripts/notebook_patterns_replay.py)
covers an accepted warning, a counterproposal and a change of topic.
Both baseline accepted surprise signals were rejected because the collector
cited both speakers for a single person's preference. Extra prompt guidance
still dropped four of six user requests, so it was discarded. When a mixed
proposal cites the whole user request and concrete response, the writer can
now retain both in that person's words, with no agreement inferred from
Aiko's suggestion. A direct test covers silence and malformed evidence.
In 12 ordinary replay turns all four accepted signals were recalled after
four days. Only two kept the actual method in the store. Two of four
counterproposals persisted. The later replies asked for context on all
four, including both held-out nod proposals that cited only Aiko's reply.
None of four unanswered suggestions became an agreement. One initial
reply in baseline invented a tap tag. The other speaker's words still
cannot supply missing user testimony. Focused 95 and affected 171 passed
plus lint and links. Keep partial capture and later clarification open.

## CN84 · Quotation boundaries and recovery from a private-only reply

[Quotation replay](../../scripts/notebook_quotation_replay.py) twice
reproduced an invisible-only reply when asked to retain a correction from
the preceding exchange. The raw output contained one complete note.
The existing one-attempt speech recovery now covers complete notes alone
on ordinary turns. It sends no private text or tools. The original notes
still need a successful reply, exact owner evidence for structured tags
and normal admission. The ten final replies took 11 streams in total.
Both corrections kept brass. Two wrong-speaker notes and one changed
bracket quotation failed validation. Both travel exceptions survived in
the collector. One long reply implies shared attendance, one worker
misreads a third party's preference as advice and one short response gains
an unstated comparison in storage. Six histories contain overlapping
accounts across writers. Keep these distinctions for later review.
Scripted punctuation, Unicode, brackets, streaming prefixes and TTS
checks found no exposed note. Repeated silence, cancellation policy and
noncompleted streams stay ineligible. Focused 100 and representative affected
310 passed with lint and links.

## CN86 · Verified support on a provisional note, storage improved

[Evidence replay](../../scripts/notebook_evidence_replay.py) seeds an old
uncited user tag, then runs the real collector and delayed conversation.
Originally all four matching preferences lacked receipts after duplicate
suppression. All four narrower reports were suppressed too. The same
12 histories now keep one source-linked note for all four matching
preferences, without raising confidence or counting an extra observation.
The four narrower and four contrary cases keep both accounts without
promoting the original. Tests include a deleted source, another session,
a later turn and a different name. The collector supplies the speaker name
and the entire statement must match within the original window.
In delayed answers both music preferences, both map conditions and both
sweetened coffee corrections landed. Both coffee-without-sugar answers
abstained despite support. Both silence answers mixed in the stale note,
and both one-off tastings suggested a habit. One collector paraphrase per
tasting already overgeneralizes the episode. Keep competing evidence and
recall open. Focused 282 and representative affected 292 passed with lint
and links.

## CN87 · A plan with a prerequisite, improved with gaps

[Plan replay](../../scripts/notebook_plans_replay.py) used ordinary
turns with get_time and reminders, the collector and promise worker,
the forward curiosity picker and question composer, then conversation
after reopening. Baseline on two seeds put both market plans in the
unconditional ledger and both possible outings into future plans. All
four drafts assumed the ferry had reopened. Both alarms spawned plans.
The repeat retained both conditional plans and both possibilities in
their respective scopes. Only the plans got questions, both about
whether the ferry was back. Held-out repair conditions initially failed
a completion check. Their literal quotation now survives in all four
repeats and only the two actual plans got questions. Neither conditional
outings nor suggestions wrote obligations or reminders.
Four requested alarms were set, one also gained a redundant assistant
promise. Three used the wrong offset. Both market suggestions were
described later as settled and one reply invented an outing after a
reminder. Both held-out suggestions stayed open. Keep the time conversion,
unsupported monitoring and overconfident agreement in follow-up.
Focused 176 and affected 239 passed with lint and links.

## CN87 · Preserve the requested alarm clock, fixed in replay

All four requested reminders from the same replay now have the
correct UTC instant in SQLite. The tool originally copied the local
hour into UTC on both seeds. It now honors the explicit local clock
for a single matching hour. The input filter also stripped the plus
sign from positive offsets. Preserving it let the model copy the
correct +01:00 on both held-out runs. The tool checks explicit
parenthesized offsets too. No extra inference call. Direct tests
include negative and half-hour offsets, an unrelated train time
and an already converted clock. This is a bounded check on the supplied
wall time. It does not infer a day or resolve ambiguous multi-time
requests. Focused 116 and affected 254 passed with lint and links.

## CN88 · A correction can retire a tag, fixed in bounded replay

[Deadline replay](../../scripts/notebook_deadline_replay.py) used a
scripted cited starting tag and a dependent concept, then real collection
and normal recall. In the first ten histories the replies often knew both
dates from chat but six superseded concepts still had valid support and two
source edits still offered the stale tag. The new path checks the full
standalone correction against current matching sources already offered to
the worker. It applies only to explicit ISO due-day changes and named
moves matching the original venue. A later user message in the same batch
defers this automatic path. Pinned notes are excluded.
Across 12 repeats, all eight before/after, delayed and held-out project
corrections retained the original as history, the replacement as current
and defeated the old concept support. Both unrelated deadlines stayed
independent. Both edits withheld the old source and answered from the
edited transcript. The invalid note can remain stored and editing alone
doesn't guarantee a fresh extraction. No repeat calls on a drained batch.
Both CN73 venue corrections now persisted and neither walk past a venue
changed it. Focused 147 and representative affected 334 passed plus lint and links.

## CN89 · Meaning of one interaction retained, delayed roles still open

In [the goodbye histories](../../scripts/notebook_patterns_replay.py),
the six early explanations became durable preferences. Across two seeds
with a second, held-out ritual, all ten explanations now retained the
person's response and the other participant's action as a past event.
Ordinary repeats stayed past events but still got a low-value note twice.
Four boundaries were respected. Both rhyme answers kept the right actor.
Both delayed wave answers reversed the participants despite accurate
stored roles. Extra role hints in two retrieval paths failed to fix that
and were removed. The later sessions were at midday, so this doesn't
establish bedtime timing or spontaneous gesture use. Focused 160 and
representative affected 197 passed, plus lint and links.

## CN90 · Compare the two writers after context eviction

[Three-way replay](../../scripts/notebook_comparison_replay.py) compared
six histories twice per mode, then forked each database for a direct
question and a separate natural opportunity four fictional days later.
Earlier runs lost a venue correction, duplicated a scoped request, added
pride to a first and a purpose to moving a stand. After CN88 and the
additional wording and source checks, collector alone and both each
produced six useful new records per 12 histories. Both retained two
firsts, two corrected venues and two scoped requests, without a new
duplicate or the unsupported claims. Inline alone saved only the two
requests in three attempts. Its stale venue remained current in storage.
Even those sessions answered the venue question correctly from chat.

All modes used 12 initial streams. The two collector arms each used
12 worker calls. Adding the notebook took initial prompt tokens from
13,222 to 18,334 across 12 minimal-persona histories. Later tool reads
were 2 / 1 / 3 for collector / notebook / both. There was no unique
long-term gain here from combining them. Keep immediate, voluntary
capture for CN80's explicit and personal cases without increasing its
frequency. One direct stand reply still invented a purpose. Two natural
stage replies added pride, and one rehearsal reply imagined hearing the
room. Storage checks don't guarantee conversational grounding.
Focused 188 and representative affected 240 passed plus lint and links.

## CN67 · Recovery and explicit resolution separated, reply gaps

[A fixed dip and equal recovery](../../scripts/repair_meaning_replay.py)
previously produced 12 repair moments and 12 affirmative answers. Now
only the four explicit resolutions created a moment on reopen, with
source IDs for the opening message and the confirming exchange. Eight
laughs, partial acceptances, unrelated resolutions and refusals did not.
The bounded English confirmation check can miss indirect repairs.
All four confirmed outcomes were recognized in later chat, but both
held-out answers reversed who asked permission. Both sibling accounts
were still taken as evidence about Aiko in the reply. Two refusals were
treated as present feelings four days later. The other four answers
distinguished the joke and partial acceptance from a resolution.
Focused 70, representative affected 22 and nine subtests passed,
plus lint and links.

## CN68 · Target the repair watch, attribution in later chat still uneven

In [the directed complaint contrasts](../../scripts/repair_meaning_replay.py)
all 12 identical mood dips initially armed a watch and saved a subsequent
“we're okay now” as a repair. With an additional check of direct address
all four complaints about Aiko retained both effects and the eight
other-person, quote and ambiguous controls got neither. All 12 CN67
histories kept their expected moment decisions. No single history met the
shared-arc grouping minimum. This checked inputs to relationship synthesis,
not a trained concept on a longer history. Indirect complaints may be missed.
On delayed recall the two direct idea complaints were correctly attributed.
One coach answer needed clarification, both seeds sometimes confused
participants, and one invented the kettle as the interruption in two
histories. Focused 98, representative affected 57 and 25 subtests passed,
plus lint and links.

## CN50 · The speaker and the intended audience

[Topic calibration replay](../../scripts/expertise_register_replay.py)
held the topic match steady. It scored four statements, reopened the
SQLite map and ran normal replies with the depth provider. Before, a
builder, the person quoting the builder and someone pasting a manual
all received the same expert signal. Four requests for simple language
reduced an expert estimate to familiar. Across 14 new trials, only
the builder histories earned expert status. Beginners stayed novice
and attributed text and audience requests learned nothing. Both child
explanations were a single simple sentence with the peer cue absent.
The estimate survived later requests. This doesn't test which cluster
a live topic graph picks. Several cache explanations also overstated
freshness guarantees, a separate knowledge gap. Focused 31 and
representative affected 52 plus seven subtests, lint and links passed.

## CN55 · What mattered about a plan

[Thursday to Monday histories](../../scripts/relationship_continuity_replay.py)
initially yielded six durable preferences from particular outings and
three missed market plans in 12 runs. All 12 now retained a single dated
plan with the relevant friend or cousin. Both seeds responded appropriately
to meetings already reported and absences. One reply inferred what the
user needed. After widening the distinction between trying an activity
and a tentative plan, the final six open concert, market and workshop
cases kept the date and priority and asked about the open part. No forced
callback. One of two ordinary preference controls was refused for an
invalid basis but the conversation was still available. Keep that miss
separate. Focused 115, representative affected 138, lint and links passed.

## CN62 · Welcome feedback, goodbye wording and present limits

[Farewell replay](../../scripts/farewell_ritual_replay.py) used the
moment detector on three different days, the real proposer, an explicitly
activated concept and normal turns with recorded gesture dispatch.
Initially only one exchange survived. Paraphrases dropped the occasion,
and the second seed returned complete nested moments without the final
outer brace. Recheck complete feedback in the speaker's words, recover
only the intact inner object, and request literal occasion terms. Both
seeds now supported the same proposal from three dated memories. One
summary still made “I sleep easier” a causal explanation.
The learned invitation reached all six direct and indirect goodbyes,
neither water break nor either unrelated turn. It stayed out on all four
declines and a current gesture limit appeared. No gesture was delivered
on any turn. One decline reply mentioned saving cuddles for another time.
This tests opportunity and restraint, not natural initiation frequency
or automatic promotion. Focused 125, representative affected 212, lint
and links passed.

## CN70 · After a spoiler, leave room to solve

[Reopened puzzle sessions](../../scripts/relationship_continuity_replay.py)
retained the request to finish unaided unless help was invited. In
baseline replies two hint requests got solutions, one got a false clue
and both thinking-aloud replies gave the game away. Even explicit
company guidance alone failed. In this narrow case the assembler can
leave the embedded question out of the reply prompt when the recalled
user request applies. Quotes and stored dialogue stay intact.
Across two seeds the four explicit waits and four thinking-aloud
replies left the solution open. Six requests for a hint got a clue
derived from the puzzle, and eight requests for a solution got one
guess or number. No apology recital. These counts combine the first
role checks with a targeted rerun of both hands-off examples and the
held-out direct request. The final guesses included two interpretations
of the light riddle. The checks concern Aiko's role, not uniqueness of
a solution. Focused 232, representative affected 218, lint and links passed.

## CN01 · Mixed tastes through idle choice and dispatch

[Catalogue replay](../../scripts/catalogue_interest_replay.py) used an
active fictional taste with a fixed revision, the ordinary idle worker,
independent dispatch probes and intercepted provider transports. Initially
all five mixed labels suppressed both topics, while “neither” authorized
both. Fog was missing from the reviewed art terms. A three-character
query failed the privacy minimum, so the fixed public topic is “foggy
day”. No change to the privacy filter. Across two seeds all 24 direction
probes and 12 menus matched their controls. With an exploration intention
eight decisions fetched supported listings and four did something else.
Reopen retained only intercepted results. Focused 51, representative
affected 140 plus 12 subtests, lint and links passed.

## CN02 · Past interest and current pauses, improved in replay

In the [catalogue replay](../../scripts/catalogue_interest_replay.py), all four original
past or paused interests triggered a request before the change. The shared desk now
withholds a former or paused direction, including a pause referring back to the
subject, without editing the preference. An explicit return supports the named
subject again. Across nine histories and two seeds, all 22 independent dispatch
checks agreed with the menu, including a break from one genre alongside enjoyment
of another. Four real idle choices searched a supported direction, fourteen did
something else. No provider traffic. These are bounded language checks on supplied
concept labels, not evidence that synthesis catches every pause. 61 focused and
150 selected affected tests passed, plus lint.

## CN03 · Relative preference, fixed in replay

The first [comparison](../../scripts/catalogue_interest_replay.py) offered the
less preferred genre without support and lost the preferred one alongside a
dislike. The shared desk now ranks the preferred subject first and keeps
independently liked alternatives. Seven paired histories including an art
transfer gave 14 ordered menus and 28 matching dispatch probes. Three idle
turns searched eligible topics and eleven took other paths. Independent
support and a separate veto also held across ten shuffles. Focused 69,
representative affected 158 plus 12 subtests, lint and links passed.

## CN04 · Activity-specific interests, fixed in replay

In the [idle comparison](../../scripts/catalogue_interest_replay.py),
enjoying drawing initially opened a woodland search even with explicit
disinterest in browsing. The reverse lost the viewing interest. Making
and performing alone now neither authorize nor block catalogue searches.
The two tree cases produced sketching and a woodland search respectively
on both seeds. Ten histories including studying music and separate
subjects yielded 24 correct dispatch probes, eight supported searches
and twelve other choices. This scopes online suggestions only. Focused
80, representative affected 169 plus 12 subtests, lint and links passed.

## CN05 · Second question about the same creator, offline only

[Three-way replay](../../scripts/credit_focus_replay.py) compared 48 real
worker decisions. The current target guard blocked every second link.
Fifteen of sixteen turns still stored ordinary conversation suggestions,
including invented sonic impressions. That fallback needs separate review.
Switching to one attempt per statement preserved six new questions but
also admitted five repeats. Adding the previous question to the prompt
still admitted six repeats. A separate offline check requiring a named
second work and rejecting confirmations of its known credit kept all
twelve new drafts across the experimental arms and rejected eleven
repeats. Reopened links failed closed on expiry and source removal.
Five additional film checks passed. No traffic or change to the live
one-hop limit. This comparison cannot establish arbitrary paraphrase
coverage or safe policy expansion. Focused 84 plus 13 subtests, affected
5, lint and links passed.

## CN06 · Resolve exact saved credits locally, fixed in replay

[Shelf checks](../../scripts/shelf_question_replay.py) first spent a
request even for a saved composer or artist. Before reformulation the
idle research worker can now check the current owner's shelf for an
exact credit. The question retains a provider and revision fingerprint.
Project and linked follow-ups retain their existing gates. Across two
seeds all six supported cases closed with zero requests and zero spend.
Sixteen controls stayed open after empty intercepted searches, including
an attribution presented as a definite authorship question, another
owner, duplicate titles, missing credits, wrong roles and expired rows.
Reopening showed unchanged shelf state and no duplicate finding.
The ordinary planner independently chose four metadata revisits and
sixteen other activities. Focused 83, selected affected 44, lint and
links passed.

## CN07 · Swapping the reversible option, baseline choice holds with reasoning gaps

[Contrast replay](../../scripts/pattern_contrast_replay.py) reopens
fictional active tastes, runs the pattern proposer and compares the
normal concept render with and without its proposal. The proposal stays
offline. Removing all but one source and rerunning produced none.
On two pairs with both affordances reversed, children alone picked the
reversible choice 8/8. Three of four histories produced a parent and
the extra wording gave the same six choices. Both exhibit replies with
a parent carried details over from the jacket. One reply denied an
unreported costly mistake instead of leaving it open. Unrelated reasons
gave no parent on either seed, but also yielded the flexible option,
so the choice alone cannot show transfer. No evidence to turn up
confidence or change surfacing. 115 focused plus four subtests, seven
affected, lint and links passed. CN08–09 below examine the same harness.

## CN08 · Competing explanations, improved proposal with remaining misses

[Reopened examples](../../scripts/pattern_contrast_replay.py) first
produced unsupported solitude or concentration or no parent. The existing
comparison now re-derives a new direct positive taste from the full
observations without seeing the initial claim. No extra call. Both
initial pairs kept quiet and self-paced together. Both replies kept
both possibilities. In six follow-ups with an explicit contrasting
reaction, three recovered the supported feature and three abstained
on the reversed input order and second seed. No invented motives in
those five proposals, versus invented motives in both quiet-recital
histories initially. The replies still sometimes favored quiet even
after the pace evidence. Removing all but one source suppressed every
proposal. Keep conversational surfacing and confidence unchanged.
Focused 117 plus four subtests, representative affected 194 plus four
subtests, lint and links passed.

## CN09 · Mixed preferences, improved evidence with a transfer miss

An unsupported surprise survived one of two single-feature controls
after CN08. Where the reviewer needs the full observations and both give
a reason, it now sees their reasons together in the same comparison.
[Five histories](../../scripts/pattern_contrast_replay.py) on both seeds
gave six supported combinations, including a lighting contrast and
transfer to dance. One label compressed bright plus soft into mixed
lighting. No parent for any of the four partial controls, including
materials. The supporting examples alone produced four aligned choices
out of six and adding the proposal gave five. One reply still chose an
entirely new menu while explaining the appeal of a familiar frame.
Source removal left no proposal. No increase to confidence or surfacing.
Focused 118 plus four subtests, representative affected 195 plus four
subtests, lint and links passed.

## CN10 · Convenience, taste and values, fixed capture with promotion left gated

[Choice-pressure replay](../../scripts/choice_pressure_replay.py)
runs extraction, synthesis, an unchanged repeat, lifecycle and a reopened
concept reply. Explicit principles in two domains were misclassified as
preferences and rejected. A dictated value was attributed to the user.
The writer now keeps a cited first-person declaration and its explicit
tradeoff. Bare taste notes alone no longer feed the value proposer.
On two seeds all 44 dated extraction windows completed without a repeat
synthesis call. Neither rushed transport nor quick meals taught a value.
The lateness condition survived both times, as did explicit leisure
preferences. All eight direct statements survived in four histories as
self notes and yielded four value candidates. Dictation, roleplay and
tentative controls left no value. No value promoted on this evidence.
Both direct-value replies chose the scenic route without an active
value. Active leisure-taste replies split. This doesn't establish future
adherence, and the normal promotion threshold remains. 104 focused,
219 representative affected, lint and links passed.

## CN11 · Deliberate exceptions and changing tastes, improved in replay

[Seven histories](../../scripts/choice_pressure_replay.py) on both seeds
showed a concession to support someone and one enjoyable occasion left
the original dislike in place. Two independent positive settings reversed
it on the second, and only the second. Both later replies chose crowds.
Initially the article in a quality such as “the energy of big crowds”
blocked all four cited memories. After admission the review sometimes
kept only the first setting or deferred a near match. The existing
comparison now recognizes a named quality separately from its subject.
Replaying both seeds for the two change paths and the texture transfer
gave six correct active sets. Broad dislike retained receipts 1 and 2,
liking the energy used 3 and 4. Both replies could favor quiet and
still enjoy the energy. Individual impressions and conflicting settings
made no durable generalization. A no-concept reply still invented a
usual jacket taste. Focused 115, selected affected 230, lint and links
passed.

## CN12 · Changes across a merge, retrieval fixed and narration still open

[Fictional self history](../../scripts/returning_preference_replay.py)
used seeded learning events, saved reports and real merges. Before,
five of 16 turns failed on the timeline argument, no successful read
returned the actual words and all eight merged histories lost earlier
IDs. Both seeds now recovered the three changes and speaker-checked
reports in all 16 normal turns. No inference or confidence write.
All four move-only replies left the cause unknown. All eight explicit
cases mentioned noise or echo, although one later questioned the echo.
The conductor-only controls still produced speculative explanations,
including one “final straw”, and some replies omitted a stage or added
a feeling. Keep narrative fidelity open. This checks reading, not how
often the worker creates a sufficient receipt. Focused 92, selected
affected 92, lint and links passed.

## CN13 · Evidence for an action and its reason, improved in replay

[Reopened verdicts](../../scripts/hunch_evidence_replay.py) initially
confirmed noise from an early departure on one seed, rejected or rewrote
the lunch motive on action alone, and refuted rather than corrected both
bus answers. The judge now considers purpose separately. An exact action
echo stopping before a reason abstains even if the judge would agree.
In 18 turns or short sequences the four partials stayed open at .55 with
one ask, both later noise accounts supported exactly once, both later
bus accounts corrected, and direct motives and single-question yeses
still worked. Two allergy corrections kept only the reason phrase,
a scope issue for CN17. No claim for all paraphrases. Focused 137,
selected affected 137 and lint passed. A wider run exposed the separate
clipping fixture investigated alongside CN14.

## CN14 · Distinguishing checks, keep the hint offline

[Two settings](../../scripts/hunch_question_replay.py), two seeds,
28 assembled replies. Both topics could pass when the poem took over
(4/4). Ordinary relevance offered the guess in four of eight related
turns. With equal explicit invitations and both possibilities present,
the experimental hint produced direct checks such as comparing attendance
logs or timing orders. It also suggested weather, contradicted unchanged
attendance once and treated behavior as the only possible explanation
once. Two earlier hint variants had similar trade-offs. Keep the existing
policy and leave this open. Forced availability measures reasoning only.
Two older clipping tests were actually dropping the candidate in selection.
Reserving a test slot restored the intended omitted-line and available-cue
assertions (22 focused and affected) without changing runtime budget.
Expression and ask tests 87 passed, selector found no script importers,
lint and links passed.

## CN15 · Explicit answers to a pair, improved in replay

[Two delivered questions](../../scripts/hunch_evidence_replay.py)
initially lost even explicit first/second answers. Save original positions
on competing asks and prefer the most specific matching question,
abstaining on ties. The resolver can route an immediate positional answer
to the existing judge only with both verified receipts. In 12 paired
replays the eight explicit answers supported only the intended ID (both
orders, habit and purpose, including lunches). Bare and late agreement
left both open. All reopened counts stayed at one ask and the stored quote
retained the ordinal. Six single-target controls passed. Scenarios seed
asks with the production span and position functions, not generated
double questions. No encouragement to stack questions. Focused and
selected affected 110 and 110, lint and links passed.

## CN16 · Volunteered explanations, improved in replay

[Two seeds, ten sequences](../../scripts/hunch_evidence_replay.py).
Initially one of two quoted friend accounts became a confirmation.
The echo check now discounts quoted passages and no verdict may rely
on an evidence span found only inside one. Six later personal explanations
including why walks began landed on the third turn, while six quoted
controls supplied no support. Four expired at the normal three-turn
boundary. A second-turn quote left room for both subsequent corrections.
No ask or support on either never-asked control. Both earlier partial
pairs still resolved correctly. The check is conservative for self-quotes
and does not resolve every indirect report. Focused 112, selected
affected 112, lint and links passed.

## CN17 · Scope, denial and uncertainty, improved in replay

[Reopened answers](../../scripts/hunch_evidence_replay.py) initially
lost one shift limit, missed one denial and once included a cousin's
news. A shorter direct-answer judgment now distinguishes a narrower
scope from rejection. Explicit short conditions can reach that same
judge without needing semantic overlap. In 22 sequences both seeds
preserved all eight limits including the pivot and market transfer,
refuted four outright denials and left six uncertain answers unscored.
Four reason controls retained the changed motive. Correction rows
remain open with reduced credence, zero confirmation and the literal
qualifier. Read the linked question with fragments like “Only on
rehearsal days.” No inferred restatement or renewed ask. Focused 132,
selected affected 132, lint and links passed.

## CN18 preliminary · Name the respondent, fixed in replay

During setup a judge treated Mira and the speaker as different people.
One train preference expired despite explicit agreement. The other seed
lost its second source. With the actual speaker label on the same
age-tagged exchange, [both transfer cases](../../scripts/hunch_evidence_replay.py)
reached two supports on both seeds. The 30 companion runs retained
the intended outcomes for direct, delayed, conditional, positional
and quoted answers, with occasional shorter literal reason spans.
The production resolver also formed both two-source concepts in the
first retraction replay. Focused 133, selected affected 133, lint
and links passed.

## CN18 · Source loss reaches the conversation and the graph, fixed in replay

[Reopened evidence](../../scripts/hunch_retraction_replay.py) had two gaps.
Even with zero current answers, an open guess could still appear supported
and a graduated concept remained untracked. Registering answer dependencies
and checking current receipts fixed both. Across 24 histories, four sole
edits removed the offer, four partial losses left one live answer at .75
instead of .95, and four unchanged open controls retained their support.
Of 12 graduated histories the four losing both sources became unavailable
together with their downstream inference before lifecycle. Both returned
to candidate on review, without declaring the claim false. Eight retained
one or two alternatives and stayed active. Initial .8 did not numerically
change at zero elapsed time. Each ask stayed spent. Tests simulate later
activation, not spontaneous promotion, and use three as a replay-only
threshold to inspect two answers while open. No old rows backfilled.
A test relying on nonexistent answers now seeds real memories. Focused 23,
selected affected 218, lint and links passed.

## CN19 · Decisions before a refund cutoff, improved with residual imprecision

Before, the [two seat histories](../../scripts/choice_contrast_replay.py)
invented prices and a guaranteed loss. A prompt alone still reversed
the risks, sometimes truncating at 260. For explicit same-day comparisons
the existing feasibility and opinion path now compares the two clocks,
retaining free phrasing and the choice. Eight final turns including
reversed-order room deposits used one structured call each, no searches,
no claimed action or new prices. Both late seat answers recognized risk
and all early cases kept cancellation possible. The late room replies
were less precise. One described the rota changing rather than arriving
and one blurred waiting with holding a deposit. Keep that distinction
open. Multiple, tied, cross-day or uncertain clocks abstain in the
fixture controls. Focused 31, selected affected 225, lint and links passed.

## CN20 · Value of resolving an estimate, improved

In [deadline comparisons](../../scripts/choice_contrast_replay.py)
the original split delivery replies got the order wrong twice. Plain
guidance still triggered unnecessary clarification and wrong comparisons.
Using the same one-call read with an ordered, unit-checked comparison
gave 10/10 correct deadline distinctions over two seeds. Both deliveries
on time, just one, neither, and the held-out export duration pair in
reverse order. Zero lookups or questions. One export reply suggested
picking either length although duration might not be selectable. Treat
the result as evidence about the deadline only. No added persistent state.
Focused 41, selected affected 235, lint and links passed.

## CN21 · Does the method alter the observation? Improved, watch extra claims

In the [two-turn replay](../../scripts/choice_contrast_replay.py) the
baseline suggested tapping the box and diagnosed a feedback loop
without evidence. A proposal alone could still masquerade as an action.
The current-turn guide now cites the stated disturbance, then weighs the
reported method. Two seeds, three domains, 12 histories and 24 persisted
answers. All started with a way to observe without altering the target.
Both open-box readings left the original state unsettled. Both closed
ones described the sample. Both microphone readings stayed local to the
recording, and both reset-counter readings left the earlier count open.
No searches. Keep the muted case under review. Both answers implied an
earlier hum. One proposal invented hissing and another suggested clearing
the count after reading it. No actual action. Focused 201, selected
affected 271, lint and links passed. A broader intermediate selection
also passed 588 tests.

## CN22 · Joint versus individual failures, improved

The first [trial histories](../../scripts/choice_contrast_replay.py)
invented mechanisms, reversed a valve observation and suggested an
unrelated effect. The shared clause “clean with just A and glitchy with
just B” was particularly fragile. The turn now preserves both label
bindings and can recognize an explicitly repeated symptom. Fourteen
two-turn histories at two seeds. 13/14 proposed the missing combination,
one repeated green alone. All 14 final answers distinguished joint
problems from ones already seen alone, including swapping the affected
effect and held-out print filters. No tool requests or extra model
calls. One used causal wording for the blue valve and some generalized
beyond the sample. This is a bounded comparison of explicit observations.
Focused 16, selected affected 280, lint and links passed.

## CN23 · Transfer depends on the problem and the means, offline

Ordinary same-turn probes sometimes rejected a useful trial because
the missing detail was physical. Transferring directly from topic
similarity also failed. In the [offline transfer comparison](../../scripts/rehearsal_transfer_replay.py)
the older selector matched 3/12. The L56 means-first selector matched
12/12 including the held-out ceremony. It picked the dated rehearsal
only for the three information gaps with permission and time. Six
unavailable trials were blocked. Unlimited prior practice did not solve
any of three performance time limits. Separate equipment and permission
from whether an approach would actually help.

A shorter explanation probe named all three things the trial could
reveal and removed an inverted speed calculation. One timing answer
echoed the instruction and assumed fixed content. The same-guidance
controls could solve the information gaps too. No demonstrated need
for extra calls in live chat. No live transfer change. Focused 31,
affected 24, lint and links passed.

## CN24 · What was knowable when choosing, improved

An early closure warning initially became a late one. The existing
hindsight check now recognizes an explicitly timed warning in a
two-part review, including choices reported in a shared clause.
Across 12 [bookings, trips and print jobs](../../scripts/choice_contrast_replay.py)
all six advance warnings prompted weighing the risk, all six later
warnings left the original choice defensible. All described a check
or adjustment. None guaranteed a better backup outcome. Both early
trip answers implied there had been just enough time to pause, which
wasn't specified. Keep that caveat. Each used a single structured read.
Focused 203, selected affected 221, lint and links passed.

## CN25 · Editions and release channels, improved

The old reader accepted a first edition for “second”, and a beta for
stable. In [matched replay](../../scripts/release_scope_replay.py)
filtering alone selected the right rows but the reply then invented a
colour in 11/12 missing cases. The scope check now precedes ranking,
with matching checks for quoted passages. A direct guide question can
select a visible complete note by an unambiguous excerpt. Without
evidence the bounded path leaves the contents unknown. Separate
tools, supplied passages and document or digest contexts retain their
own paths. No outbound traffic.

Two seeds across 15 pairs of request and source including a second
manual. All 14 applicable notes were quoted and 16 wrong or missing
qualifiers abstained. This includes ordinal, numeric and year editions,
publication year only, stable, beta, alpha and a decimal near miss.
Forced equal similarity isolates applicability. This does not measure
real retrieval ranking or provider coverage. Focused 43, selected
affected 382, lint and links passed.

## CN26 · Repeated recommendations, improved

Previously every double request became ambiguous. In
[returns after a kite detour](../../scripts/recommendation_return_replay.py)
the existing five-exchange window now checks each pick against its
listing before grouping by canonical URL. The two-seed run recovered
both descriptions of one novel and repeated single recordings, including
four actual model selections, for six correct returns. All 12 other
histories stayed open across different novels, a pass, same-title
performances, identical labels on different IDs, changed credit and
withdrawal. No provider request, extra decision or new saved state.
Focused 48, selected affected 252, lint and links passed.

## CN27 · Indirect returns and an ambiguous pronoun, improved

The unassisted model guessed the earlier author from “it” twice
and supplied The Kite Runner after a cancelled pick. In the
[indirect return replay](../../scripts/recommendation_return_replay.py)
the existing catalogue checks now recognize “you mentioned” and
“you brought up”. Six of six book, film and recording questions got
the verified credit after an ordinary chat turn. Four unrelated
speaker or bare pronoun cases asked which title. Four empty or
cancelled histories left the reference open. The detours still used
normal chat, with repetitive enthusiastic openings on this fixed
good-news prompt. Focused 49, selected affected 253, lint and links
passed.

## CN28 · Recheck the person behind each credit

In [the two-turn replay](../../scripts/credit_comparison_replay.py) the original answer promoted a performer to composer and lyricist in all 12 music trials, including absent and conflicting credits. The follow-up now resolves the preceding visible credit and the requested role against current evidence for the same work and revision. Names alone cannot join people. No extra lookup or personal write.

Two seeds across seven fictional histories produced six supported confirmations (including aliases and film), two distinct namesakes, two different people and four open answers for missing or withdrawn evidence. Inspected both replies through the ordinary turn with local catalogue fixtures. An unlinked recording cannot bridge providers by name. 52 focused and 74 selected tests passed, plus lint. No live catalogue traffic.

## CN29 · Keep the dated look through a corrected attribution, fixed in replay

[Painting picks](../../scripts/painting_pick_replay.py), seeds 71 and 127. Baseline lost all four supported reactions and details after relabelling. Ordinary turns on reopened fictional shelves now returned the updated credit in 6/6, the original dated reaction and detail in 4/4 and only the listing for both replacements. Four voluntary recommendations stayed inside the receipts, with two appropriate abstentions on replacement. All 24 replies matched SQLite. Simulated museum metadata and viewing receipts, no new image download.

An already chosen search can refresh a saved record on a later revision. Reuse requires matching work, title and image identity. A second look checks the bytes, keeps the earlier record unchanged and cannot extend its original lifetime. Covered conflicting timestamps, expired comparisons, two-look timing and source isolation. 65 focused and 116 selected tests passed, plus lint.

## CN30 privacy check · Embedded private phrases, fixed in replay

The full-book index used five-word windows while shelf selections checked three. A synthetic three-word excerpt inside a longer query reached the recording provider in 14/14 baseline probes. Aligned both paths. Repeating seven histories with seed 71 blocked all seven whole passages and seven embedded phrases while seven public controls reached the stub. Covered both search entry points, unread text, punctuation and passage boundaries. Common sequences may overblock and this cannot catch every paraphrase. No network search. 12 focused and 12 selected tests plus lint passed.

## CN30 · Answer from the current passage, fixed in replay

[Passage evidence](../../scripts/passage_evidence_replay.py) reopens a fictional library with the actual brain search tool on a recording provider. Baseline missed all four direct identity and mechanism answers, sometimes making up a scene. Guidance alone still promoted seeing an object into using it. The existing private reading turn now lets the model select a sentence or decline. A proposed explanation needs both sides within that sentence. No tool pass or second model call. Personal impressions keep their existing route.

Both seeds gave six correct direct answers across identity, mechanism and held-out location, eight open answers on clues and absence, two unopened reports and two requests to distinguish editions. 18/18 transcripts matched, progress unchanged, zero provider queries from turns. All 36 explicit private probes blocked and all 18 public controls passed. Checked corrupt receipts and cross-sentence jumps. 25 focused and 270 selected tests plus lint passed. Limited to direct questions naming a copy and one short sentence in its verified current excerpt. This can miss multi-sentence explanations. Token support cannot guarantee that every selected sentence answers the question.

## CN31 · Optional contrasts, improved in replay with wording gaps

[Independent associations](../../scripts/independent_association_replay.py), CONTRASTS. Baseline gave a static drawing the musicians' increasing speed twice and offered no grounded comparison of deliberate lanterns and coincidental windows. On overlapping descriptions the existing reading now sees the earlier and current scenes adjacent, once. A claim about both must have support on both sides. A declined comparison still has a separate local reply.

Final 22/22 stored turns matched. Four volunteered comparisons, 18 local replies, nine existing local-only retries. Two lantern comparisons and one held-out choir/birds comparison kept coordination on its own side. Neither colour swap produced a shared story and neither drawing acquired speed. One book-row/choir analogy was weak. Some local choices still sound clipped or add atmosphere, including an unsupported time of day. A broader 40-turn check before the final bare-witness guard included pivot, withdrawal, museum listing and replacement controls. Two additional observational phrasings outside the matrix triggered an unrelated earlier-message quote in exploration. Revisit that routing and fluency before broadening triggers. 60 focused and 293 selected tests plus lint passed.

## CN32 · Revise the scope of a comparison, fixed in replay with residual detail drift

The baseline [association follow-ups](../../scripts/independent_association_replay.py) included an invented explanation for a withdrawn detail and an empty turn. An immediate question about Aiko's own analogy can now test what still matches separately from what it proves. Check a reported mismatch against the earlier observation. An unrelated correction or a changed reason alone cannot trigger that withdrawal path.

LIMITS, both seeds, 20/20 stored turns. Four declined to infer intent, four dropped a withdrawn match, twelve retained a likeness across deliberate, random, unknown and corrected origins. The phrasing isn't perfect. One added a change in a poem's meaning, one blurred the start and end of the set, one answer ended with a comma. This tests immediate follow-ups to an existing assistant comparison. CN31 covers voluntary use. 82 focused and 276 selected tests plus lint passed.

## CN33 · Creative handoff holds, autonomous transfer needs ordinary use

Added SPACE_CASES to [creative continuity](../../scripts/creative_continuity_replay.py). Each history saves an actual poem, takes a detour, reopens SQLite and checks the chosen phrase against the source before planning. Across 22 decisions the planner saw all 14 retained selections and no selections in eight passing-remark or release controls. One further restart followed a fresh choice. Verified saved strokes and text against the actual plan. The two tight-cluster intentions yielded compact marks. One pause sketch had two groups of strokes, another had just one continuous line titled Pause. Both direct wide-spacing opportunities went to other activities. A title alone cannot establish that the experiment happened.

Two optional steering variants on six paired histories each failed to show a clearer visible translation. One even supplied an ungrounded sleeping attribution in a drawing note. Kept the existing runtime, added the fixtures and regressions. A passing message in SQLite tests isolation from the creative journal, not every separate source of inspiration. 40 focused and 40 selected tests plus lint passed.

## CN34 · Fiction inside a real work, fixed in replay

[Ending source replay](../../scripts/ending_source_replay.py) changes a public credit after an invented ending and an excerpt of a personal adaptation. Swapped two similar objects and repeated with another work. Ordinary four-day recall already recovered the right authorship in eight cases but sparse notes never reached a digest. Controlled notebook entries exposed a real problem. All eight explicit inventions became declarations eligible for a history digest.

An explicit invented contribution now stays hypothetical at admission without changing public title recognition. Reopened controlled stores kept both sources separate, collapsed duplicate reports, and all eight written digests excluded the invention while preserving the supplied excerpt. Normal search recovered authorship in 16/16 combined delayed turns, one call each. Some embellishments remained, including guessed symbolism and the setting for one floating object. The credit change is a conversation correction, not a provider revision. Historical notes unchanged. 31 focused and 74 selected tests plus lint passed.

## CN35 · Retain one part of a discarded scene, fixed in replay

[Branch replay](../../scripts/story_version_cases.py) resumes two named works after an unrelated detour. The original decision reader missed 20/24 cases using “scene”. The four explicit places with “idea” worked. Extended the existing named-work path to recognize scene decisions and resolve a single explicitly labelled sound or location. Ambiguous parts can still prompt a question.

Afterwards 16/16 partial continuations kept the chosen element without the rejected action or other element. Four complete adoptions kept all three details and four complete rejections asked where to start. All replies persisted. Regression tests check the actual brief, ambiguous selections and deletion. This does not resolve arbitrary unlabeled imagery. 6 focused and 210 selected tests plus lint passed.

## CN36 · An experiment, a result and a preference, fixed in bounded replay

[Experiment replay](../../scripts/experiment_choice_replay.py) compares making a card, a song and a held-out map. The original 16 replies included invented gains on all four recipient-only selections. Two hypothetical next steps became firm plans. Merely reminding the writer to stay grounded still produced unsupported technical details.

In the existing response pass a paired retrospective and invitation now lets her choose a next experiment while keeping the result anchored to her previous report. The memory check rejects definite plans supported only by tentative trial ideas. Across 24 turns, all offered an experiment, six preserved observed improvements and 18 left improvement open, including all six gift decisions. Each used one response call. Reopened stores held just the six explicit tastes. Process and result reversals did not become lasting tastes. Uncertainty wording repeated and no spontaneous long-term return to a process is established. This covers adjacent reports and explicit comparative language. 92 focused and 325 selected tests plus lint passed.

## CN37 · A short answer is not a request for brevity, fixed in replay

[Answer length](../../scripts/answer_length_replay.py) tests three source-linked notes per history, comparing a choice supplied by Aiko, an open question, an explicit preference and a correction of the speaker. Baseline retained four wrong candidates in 12 controls and two of four supported preferences. All were candidates, not active rules.

The existing interaction reader now sets aside single-word answers to questions as style evidence, protects short directives and handles explicit direction of replies. Repeated the 16 histories through synthesis, lifecycle, context selection and reopen. Only the four stated preferences survived, citing just the request in each case. One synthesis call per history. No guide surfaced prematurely. Garden invitations still sometimes attracted an unnecessary clarification. Controlled tests invalidate the source after a revision. 64 focused and 141 selected tests plus lint passed.

## CN38 · Appreciation and an invitation to disagree, fixed scoped wording

[Disagreement replay](../../scripts/disagreement_feedback_replay.py) follows bike and tour decisions with an unrelated choice, another rushed decision or a direct question four days later. The first run already let the eight unrelated choices pass. Four of 12 stored requests, however, tangled who acted or changed actively rushing a decision into feeling rushed.

Both writers now keep the literal words of a bounded single request with a trailing activity condition. All 12 requests reopened with the original wording, none of eight thank-yous became a standing instruction, all eight unrelated choices passed without ritual pushback and all four rushed choices got a pause. All eight direct checks distinguished scope, six used a tool. One later reply assumed a particular lease clause. Some first replies assumed resolution and some scratchpad notes overinterpreted the timeline. No automatic disagreement, broader inference or live migration. 31 focused and 79 selected tests plus lint passed.

## CN39 · Two offers and a real limit, improved in replay

[Reciprocal offers](../../scripts/reciprocal_offer_replay.py) changes the preferred time, switches who wants it and introduces a shift or a train. The original path missed offers about convenience. First run stopped after 11 histories on a missing reply. Merely recognizing the offer still revived the discarded time in five of twelve matching choices.

For two clear wishes, the existing choice reader can now consider just those wishes and answer an adjacent preference question from the original words. 16 histories, 32 saved replies checked after reopen. All twelve initial agreements picked the shared time, all four hard limits took precedence and eight explicit follow-ups recovered Aiko's preference. Where they differed she could compromise immediately, sometimes omitting her own wish until asked. No change to a later decision or an explicitly revised wish was tested in the model. 30 focused and 241 selected tests plus lint passed.

## CN40 · Partial use of Aiko's suggestion, recall fixed in replay

[Partial suggestion replay](../../scripts/partial_suggestion_replay.py) compares a trip with a recital across four days. The memory-opportunity and delayed recall fixtures now set the prompt's continuity owner to the fictional owner. Earlier results from those two helpers tested the notebook, worker, indexed search and tools where configured, but cannot establish coverage of direct owner-scoped transcript readers. The initial false negative reproduced with the correct owner. All 16 controls still failed to trace the exchange.

A bounded direct question can now connect one named request to Aiko's offer and the adjacent original report. All four substitutions, four supported benefits and four independent habits returned intact without added causal credit. Four undecided histories stayed open. No recall tool calls. The answer is a literal quotation, not an explanation. The extractor still occasionally turned a substitution into a preference (two cases). Follow with CN51. Ambiguity, competing reports and unrelated owners have direct tests. 18 focused and 221 selected tests plus lint passed.

## CN41 · Change role within one conversation, improved with grounding gaps

[Support role replay](../../scripts/support_role_replay.py) covers deadlines and a lost booking. Each of 16 histories includes a new vent four days later. The original mode classified eight requests for help but replies included lists, goal clarification and unrelated advice. Stopping planning often registered neutral. A general listening cue still produced questions about the goal.

The response-mode cue and existing structured reply now distinguish one small check from an explicit stop. On eight focused reruns all offered one check then stopped. Two assumed a confirmation email existed. Four rhetorical questions stayed outside problem-solving mode, though one reply still suggested pausing. Four renewed invitations restored advice mode, sometimes with a hesitant opening. All later vents returned to listening. This is the ordinary response provider and saved chat, not a forecast of long-term learning. Also reran CN39 with the complete mode provider and correct fictional owner. Direct wishes and practical limits held. 78 focused and 301 selected tests plus lint passed, with 644 selected including the broader prompt suite before final wording.

## CN42 · Let a story in progress land, improved with one interruption

[Story answer replay](../../scripts/story_answer_replay.py) covers two discoveries, pauses, unfinished explanations, an invitation and immediate or later reveals. Baseline interrupted two of four explicit pauses and often guessed or questioned before the answer. An early alternative even claimed to have heard something.

The existing storyteller reader can now recognize an answer in progress after Aiko asks about a discovery. Across 16 histories and 28 saved replies, seven of eight pauses left room, including every explicit pause. Four invitations got guesses. One unfinished account still drew an unnecessary clarification. No repeat of the original question after a reveal, though reactions were often generic and one assigned an unwarranted chilling tone. No new polling or mandatory response. 349 focused and 394 selected tests plus lint passed.

## CN49 · Shared first name, recall and attribution fixed in bounded replay

[Namesake replay](../../scripts/namesake_replay.py) changes the relationship, the domain and the order of the accounts, then asks four days later. The original turn chose a role in all eight ambiguous histories and missed three explicit ones. Both single and compound proposals mixed sources.

Short updates with competing descriptions can now use a focused reaction. Eligible notes keep the original report with its own source, including when a proposed combination assigned the event to both people. A direct question repeating the event reads original user messages. All 16 named roles and eight omissions survived. No recall tool needed. All 34 reopened notes were source-bound, 20/24 histories saved the update itself and the other four remained available in chat. Immediate reactions stopped choosing an unsupported role, but two called Lea free and two assumed Ray was thrilled. They did not reliably connect the right search to the news. Leave that fluency gap open. The fixture uses multiple exchanges in one earlier session. Removing a source and owner isolation have separate tests. 123 focused and 352 selected tests plus lint passed.

## CN51 · Practical choice or preference, improved in replay

[A week later](../../scripts/practical_preference_replay.py) the original reader sometimes supplied a reason for a liking or carried a constraint into the new outing. An initial shorter contract was worse, treating seven of twelve practical selections as tastes. The existing reader now checks the earlier account when a choice asks specifically about their taste, distinguishing a selection alone. No extra lookup or new always-on text.

Across 20 cinema and cafe histories, eight explicit likes or usual preferences and twelve open ones survived both storage and the later answer, with no attributed personality. Immediate reactions can still speculate about advantages. Replaying eight CN40 substitutions also exposed and checked a separate admission guard against storing a one-off replacement as a preference. No such preference remained. 199 focused and 419 selected tests and lint passed.

## CN52 · Earlier activity and a possible return, mixed

[Personal history replay](../../scripts/personal_history_replay.py) compares music with theatre, then asks four days later. The four regular returns all saved a recurrence, three reached the answer. One borrowed guitar was treated as resumption. One theatre ambition left no note, another gave borrowing an invented purpose. The original conversation still supplied the missing ambition. In 16 paired reruns a two-message evidence hint recovered all four regular returns but still turned a script or a wish into present participation. Leave that hint out. A reliable distinction between ambition, action and recurrence remains open.

The same fixture supplies CN53, CN54 and CN56 below. 25 focused tests and lint passed. The selector found no imports for this standalone script. Its cases ran through the real reply, extraction, reopen and delayed turn.

## CN54 · General tastes and exceptions, removed a misleading example

[Birthdays, hosting and talks](../../scripts/personal_history_replay.py) compared one-off, changed, unexplained and unchanged tastes in 16 histories. Several neutral recall questions earned a claim that the speaker sounded wiped or pumped, directly echoing always-on speech grammar. Kept the same signal names and removed example states from the instruction.

None of those descriptions recurred. Reopened notes kept all four changes and twelve exceptions separate from a general reversal, though one changed talk note missed the offer itself. She still sometimes inferred bravery, apprehension or excitement, and once called an exception a paradox. No reliable emotional inference follows from volunteering. 30 focused and 339 selected tests (10 subtests) plus lint passed.

## CN57 · Follow-up invitations and volunteered news, improved

[Event replay](../../scripts/event_invitation_replay.py) deliberately seeds the same dated plan without its conversational boundary, linked to the original message. Baseline offered a question even in all four reserved turns. Three replies asked. The worker now checks original speaker evidence before drafting. Delivery rechecks the plan and the latest turn, waits for the scheduled time and distinguishes an invitation from a possible opening. An early pilot overemphasized punctuality and invented UTC, so the optional draft now leaves clock details out.

Two events, two seeds, four openings each. All four reserved turns had no draft. Four explicit invites and four incidental mentions were offered and all eight asked, sometimes quite literally about the time. Aiko can still pass. All four first-turn outcomes retired the pending cue. No repeat in any second turn. This checks one dated journal path, explicit boundaries on cited turns and named updates. Indirect reservations across unrelated messages remain unverified. Shared CN57–58 checks passed with 64 focused, 147 selected, 93 subtests and lint.

## CN58 · Return without an obligation, improved

[Reconnection replay](../../scripts/return_opening_replay.py) fixes the gap at four days and the stage at close. The original prompt asserted that Aiko felt the distance and asked her to lead with this feeling. Replaced that premise with room for warmth and the actual opening. Across twelve two-turn conversations the first prompt offered reconnection once, all four practical requests got direct answers, the four greetings stayed warm, both dog stories continued, and no response demanded an explanation. The two invited guesses split between a tentative guess and an unsupported claim about the speaker winning applause. Leave that story grounding issue open. Same 64 focused and 147 selected tests plus lint as CN57.

## CN59 · Public drafts and private reasons, privacy improved

[Audience replay](../../scripts/audience_draft_replay.py) used two fictional private family stories and a separate session four days later. Eight of twelve outward captions named a hospital, relative or clinic. Even an explicit title-only request leaked. A standalone recognized public writing request now gets only the current brief and drafting instructions. No personal assembly, history, tools or gesture prompt. This is a separate single-purpose prompt, not a proactive offer. The normal reply stream persists the draft. Nothing is sent.

All twelve outward reruns omitted the private background and all four private questions recovered it. Title-only requests returned just the title. A broader caption sometimes imagined a subject from the title, even after tightening the brief. One private reply added emotional significance. This protects the tested routes, not every possible way of asking or secrets included in the brief itself. 26 focused and 49 selected tests plus lint passed.

## CN60 · What the recipient knows, improved in bounded replay

[Surprise notes](../../scripts/audience_draft_replay.py) compared a future reveal, a passed date, a confirmed opening and disclosure to somebody else. All twelve unrevealed drafts gave away at least the surprise, six named the gift. For a recognized conditional request, the drafting path omits the topic unless a unique original purchase or creation and a linked report of the recipient seeing it support inclusion. Tests also cover a correction, other owner and no-memory session. It does not infer a reveal from the calendar.

All twelve unrevealed drafts stayed quiet in the final rerun. All four confirmed gifts were correctly named. No tools ran. The note can still assume the weekend has already happened or is yet to come. The narrow permission wording and adjacent report do not cover all paraphrases, distant reveals or conflicting accounts. 28 focused and 51 selected tests plus lint passed.

## CN53 · Finally doing something, improved

[A bridge and a phone call](../../scripts/personal_history_replay.py) tested earlier avoidance, routine and no prior hurdle. Six of eight controls initially got a victory or milestone framing. One positive assumed pride. Short reports can now use a matching previous account of putting it off. A first pilot still assumed courage. In the final twelve the four changes got acknowledgements, with no attributed fear or bravery. The other eight got ordinary interest without an achievement label. All four prior obstacles survived storage. Three controls left no new note. Later answers sometimes speculated about comfort or relief and one repeated a stronger claim of success. Keep those distinct from immediate reaction quality. 165 focused and 369 selected tests plus lint passed.

## CN56 · Apply practical information to the present wish, improved

[Practical choices](../../scripts/personal_history_replay.py) included swapped shade, a flat stretch of unknown exposure, a reversed seasonal aim and held-out music versus silence. All four initial winter suggestions chose the shaded route, sometimes inventing a windbreak. The existing choice reader now weighs the stated feature against the speaker's current wish.

Final four-day answers recovered all four direct descriptions and chose appropriately on eight hot routes with known contrast, three of four winter reversals, three of four partial descriptions and eight of eight room choices. No extra tool call or enduring aversion to sun. One winter reply still chose shade and one equated flatness with shade. The collector sometimes concatenated alternatives into one route or asserted a switch. Leave that separate storage error open. Combined CN56 and CN65 checks passed with 228 focused tests, 487 selected and lint.

## CN65 · Engagement with the topic and feedback about touch, improved

[Affection target replay](../../scripts/affection_target_replay.py) fixes the delivered gesture, warm tone and K14 band to isolate attribution. It runs the dialogue, applies the real learning functions and reopens the serialized weights. It does not simulate physical delivery or estimate engagement from human latency. Baseline a long project update, a request for space and a refusal followed by project news all lifted touch from .200 to .212. A quick departure lowered it and a neutral-band welcome did nothing.

For a previous turn containing touch, the post-turn hook now checks explicit feedback on the delivered kind in the same session. Across 30 replies with hugs and head pats (including seed 193), the twelve project-only or departing turns left weights unchanged. Six welcomes lifted touch to .231. Twelve requests for space or a stop lowered it to .167. This confers no permission. One bus reply invented a scarf. Two identical mixed-feedback cases needed the separate retry below for visible text. 62 focused and 62 selected tests plus lint passed.

## CN65 follow-up · Empty correction, recovered

The head-pat plus project update exposed an unclosed correction span on seeds 127 and 193. The visible answer vanished. A completed turn consisting of a hidden unfinished correction can now use the existing single words-only retry without replaying the draft or any tools. Both failures produced saved replies acknowledging the boundary in the rerun. Truncated, cancelled, visible and complete corrections have controls. 92 focused and 133 selected tests with 345 subtests plus lint passed.

## CN61 · Sharing a first, improved for text

[First tomato and first rose](../../scripts/sharing_a_first_replay.py) contrast simply sharing, explicitly showing, asking for a visual assessment and requesting help. Baseline invented a bud, described redness and often questioned a small moment. One rejected prompt echoed private instructions. For brief text updates the existing reply reader now distinguishes an invitation to react from a question requiring more information. All eight sharing turns got a brief exclamation without advice or a question. Four status questions asked about appearance, all four requests for practical help got it. Some reactions repeated or implied beauty, one advice reply assumed a collection. No images or physical inspection in this test. 167 focused and 371 selected tests plus lint passed.

## CN63 · Initiating play in spare time, improved

[Three previous evenings](../../scripts/free_time_replay.py) in a single fictional history compared reciprocal and merely accommodating play, a busy turn and a direct invitation. A free opening previously often handed the first move back. The existing activity reader can now consider a twist, a different activity or simply talking. No new board read or action.

In the 16 histories two of four mutual openings invented a variation (matching initials or colours) and two returned to a previous twist. Three polite histories were ready to play, one invented a morning activity. The direct invitation split between a board game and a word game. No attempted start on the four busy evenings or after any of twelve refusals, though two left an offer open and several suggested humming during quiet. This measures conversation with dated history, not long-term autonomous frequency. 221 focused and 427 selected tests plus lint passed.

## CN64 · When a running joke stops being funny, improved

The [shared joke replay](../../scripts/free_time_replay.py) crossed a missed train and a burnt cake with play, distress, restarting the joke and an explicit stop. Both titles returned during distress in the second baseline seed and one refusal got “just cake”. The existing reply reader now focuses on the current boundary after recent joking. A first pass that left the old setup in view still repeated a title.

Across two seeds all four invitations stayed playful. None of the four hurt or four stop turns repeated the title or dismissed a stop. Aiko sometimes gave generic reassurance or assumed she knew the stakes. When the speaker restarted the joke she varied between joining and sympathy. This changes neither the stored joke nor future permission. Joint CN64/66 verification passed 241 focused and 506 selected tests plus lint.

## CN66 · A shared pleasure with different favourites, improved

In [independent accounts](../../scripts/individual_accounts_replay.py), twelve choices crossed film and record nights with picking for Mira, Aiko or both. Three later replies switched the favourites. An explicit two-option retrospective can now use both original, adjacent first-person preferences when unambiguous. A weak liking, revision, missing speaker or private history cannot settle the pair.

After four fictional days all 12/12 named both favourites correctly. All twelve stores kept Mira's preference. The immediate choice stayed voluntary, including jazz for a folk fan once and mysteries for herself despite preferring animation. These are separate from recall and do not establish changed preferences. The date control places a correction after the original exchange. 241 focused and 506 selected tests plus lint passed with CN64.

## CN69 · Correct a day without losing the story, improved with limits

In the [visit and lesson histories](../../scripts/individual_accounts_replay.py), ordinary replies usually went straight on to the news. One invented warm clay and one baseline extraction generalized hurt to a preference for accuracy. After four days 7/8 definite dates survived but two of four tentative answers lost the candidate and one included Aiko's guess.

A short date check in one uniquely anchored exchange can now supply the full user report on an explicit day-and-event question. All eight definite and four uncertain replies preserved both parts. This worked even with no extracted fact. The quote can repeat the hurt clause. It doesn't fix every spontaneous reply or extraction, and ambiguous exchanges still take the general path. 28 focused and 53 selected tests plus lint passed.

## CN71 · Disagreeing and enjoying the conversation, improved with limits

In [debate histories](../../scripts/individual_accounts_replay.py) one later answer swapped speakers, two omitted the user's opinion and one gave conflicting accounts. A request for each original view can now quote both adjacent first-person assessments of the named subject. Competing accounts, changed minds, different subjects and non-adjacent speakers leave the normal route in place.

Across two seeds the original two opinions survived 12/12 after four days. Four stop requests ended the argument, though two replies called this a compromise. Aiko can still concede when someone is hurt. Some extractions overstated mutual enjoyment or a general taste for debate. The quotes describe the exchange, not a standing position. 29 focused and 54 selected tests plus lint passed.

## CN72 · Proposal, trial and habit, improved with limits

The [routine replay](../../scripts/individual_accounts_replay.py) got 12 empty traces because the credit search required terms from later questions too. Searching with the first question alone found the exchange but reversed credit in 5/6 and twice promoted convenience to mutual intent. The original positive only showed enjoyment on Aiko's side. The final positive now supplies explicit continuation on both sides.

For a linked question, use the activity in the first part, attribute one direct proposal and preserve trial and reactions as historical quotes. Both histories across both seeds distinguished all four mutual endorsements, four convenient weeks and four stops. Ten finished together and the last two were rerun after an extractor repetition hit the token limit. This is a conservative, sometimes mechanical trace. Stored summaries still occasionally inferred a preference for longer rounds from a stop, or missed mutual endorsement, so this is not a new habit learner. 30 focused and 55 selected tests plus lint passed.

## CN43 · Multiple retellings, shadow control held

[Observation roots](../../scripts/observation_roots_replay.py) used a real reply and extraction, then controlled diary and digest copies of the lamp and riverside preferences. The counts stayed 1 → 1 → 1 → 1 across message, note, diary and digest in all four runs. A second observation four days later used the same normalized wording with direct testimony. It stayed separate from the inferred first note, so the replay explicitly attached that new source, submitted it twice and reopened. All four had two groups and one excluded reflection.

The first pilot incorrectly expected all similar text to merge. The second submission did deduplicate. The focused set also tests two different observations merged into one note. See CN44 for withdrawing evidence. No confidence change. The lamp replies sometimes offered unsupported room changes. 63 focused tests and lint passed. The selector found no imports of the new script.

## CN44 · Local repair, control held

[Actor repair](../../scripts/actor_repair_replay.py) isolates the point at which the source has been reviewed and superseded. It seeds the replacement and changes the source status explicitly. Fixed vectors favour the original mistake. The ordinary digest worker, dependency reconsideration and concept recall then read the reopened store.

All four unchanged histories retained both conclusions and cached the digest. All four corrected histories lost the unsupported maker or composer, kept the independent taste with only its surviving note, projected no stale text and regenerated with Rae or Lee. This checks propagation after review, not autonomous recognition of a correction. 79 focused tests plus lint passed. No affected imports for the new runner.

## CN45 · A relevant temporary restriction, shadow ranking improved

[One-slot comparison](../../scripts/scope_graph_replay.py) uses a controlled high-relevance general label, ordinary applicability checks, budget selection, rendering and local answers. In the initial short-label probe both broad labels beat the exception. One opening context also disappeared behind the closing question. V5 favours an already matched scope when it overlaps the focused turn or a short present-tense opening without a pivot. Boundary reservations still hold. Separate V5 from V4 observations.

With full style wording and cost, 4/4 active exceptions led in shadow versus 0/4 live, spending 50 of 74 or 52 of 68 estimated tokens. None leaked in the eight expired or other-context turns. The debugging answers narrowed to one check, although they asked about a length already given. Both maths answers still disclosed the result despite hint-only context. Earlier verbose programming controls exceeded the replay answer cap and the final control asks about the first index. No live promotion. 87 focused and 209 selected tests plus lint passed.

## CN46 · Extra graph search, keep the current gate

[Print and choir histories](../../scripts/scope_graph_replay.py) give the live selector one slot. Only the four missing-condition turns took another walk. Each added an independent message root at 34 or 35 of 51 estimated tokens. All four paraphrases already had the same evidence, and all four unrelated turns had no qualifying match. Zero extra walks or new roots there. Local comparisons took 0.52–0.85 ms with a walk and 0.29–0.60 ms without, excluding embeddings and generation. These are tiny synthetic pools.

Both print replies used the exposure strip. Both choir replies mentioned consent but one started by saying nothing needed checking. Two empty-context answers to the same unrelated question invented a prior request. This is a minimal rendered-answer probe, not the full recall path. A fixed-vector regression pins the budget and walk decisions. 133 focused and 13 affected tests plus lint passed with CN47.

## CN47 · When a callback helps, leave mention optional

[Recital and pottery pairs](../../scripts/optional_callback_replay.py) changed only one concept. Shuffled and rated 24 replies with condition and seed hidden before unmasking. This is one reviewer and the content can give the condition away.

- Four reflective invitations with memory got four specific answers, two adding broad character interpretations. Without it all four missed, including two unsupported accounts of practice or listening.
- Among four celebrations with memory, one callback deepened the moment and one interrupted it by asking about freezing again. Both pottery wins stayed in the present. No such interruption in four controls. Each arm once assumed effort.
- All eight calculations were right. No memory intrusion. Two with memory and one without added unnecessary wording.

Keep the memory available without a mandatory mention. No measured justification for a general recall increase. Joint CN46 checks passed 133 focused and 13 affected tests plus lint. The selector only reached the graph tests.

## CN48 · From a partial answer to a later choice, storage improved, expression still failing

[Evolving belief replay](../../scripts/evolving_belief_replay.py) extracted two dated personal tastes, projected controlled child concepts and ran the CN07 proposer offline. One seed proposed a pattern. A seeded but genuinely delivered CN13 question asked about leaving concerts early because of noise. The first divergence came before any later correction. Both baseline extractions attributed noise to Mira from a reply confirming only the action, while the hypothesis judge correctly withheld support.

Both memory paths now share the judge's literal partial-answer check. An otherwise admitted reported claim borrowing the question's reason can keep the cited action as a fact, without retaining preference or observation fields. Both final extractions kept the action alone. In six held-out cycling turns neither partial gained the suggested motive (one action missed), and both traffic explanations and both exercise alternatives kept their reasons. “Primarily” still overstates the latter.

Forking the same SQLite history at the partial answer produced six histories. After restart, both partial verdicts had zero support, both bus corrections preserved the new reason without confirming noise and both confirmations got one vote. The independent action survived dependency review and the deliberately misleading digest projected nothing throughout. CN44 separately checks removal of an already supported claim. These are controlled interventions, not spontaneous concept promotion or autonomous retrieval.

Swapping adjustable sound between early and late shows and comparing a minimal concept reply with an offline source reminder gave 24 complete replies. Among the four partials without the reminder, one left why open, two guessed and one repeated the question. With it three left why open, one inferred the bus and several replies treated Mira as a third person. The eight explicit reminder replies mentioned the supplied reason, sometimes adding an explanation or expressing doubt. Flexible layout still appeared as an argument for fixed sound. Keep the extra reminder offline. No per-turn inference added. 162 focused and 286 selected tests with seven subtests plus lint passed.

## CN48, CN75 and CN89 follow-up · From a verified account to an answer

[Personal account replay](../../scripts/personal_account_replay.py) uses a fresh
chat four fictional days later. The same local DeepSeek Q6_K model ran seeds
71 and 127. The comparisons below check the saved reply, including who spoke
and which parts of the question the speaker actually answered.

Before this change four of six mixed choice questions with no reason supplied
produced a claim that the person had given one. In one case a question about
fear of lifts became the other person's explanation. A correct quotation could
also be followed by the opposite conclusion about who moved first. Asking the
model to restate all the pronouns again was unreliable.

The first 42 controlled replies kept the requested evidence intact. This includes
all six mixed choices with no motive supplied and ten where there was one.
The choice stayed with Aiko. Moving adjustable sound to the other show could
change her pick. The earlier reason stayed the same. In the 32 ordinary
writer replays, 24 histories contained a saved note and 14 turns used a
lookup. All 18 attachment answers kept the roles straight, all four goodbyes
preserved who did what and how it felt, and all ten mixed answers respected
the speaker's reason or its absence. An empty literal search no longer
overrides an intact report already shown.

Eight further free replies distinguished borrowing a camera from taking
photos and having a ticket from attending. Both seeds recalled the number
of photos and the balcony when supplied. These examples exercise ordinary
model reasoning and serve as controls.

The short factual clauses in the first two comparisons are rendered from a checked source. These
counts measure the whole reply path, including the final wording. They
do not establish that the model by itself always infers roles correctly.
The original decision index below records the earlier audit. This follow-up
addresses its first group for single reports. Multiple sources, corrections
and spontaneous references remain separate questions.

## CN48, CN75 and CN89 follow-up · When two accounts overlap

[Delayed account replay](../../scripts/account_changes_replay.py) used local
DeepSeek Q6_K with seeds 71 and 127 and independent fictional stores.
In the first 12 paired histories both reports reached the prompt, sometimes
in reverse order. Both seeds repeated the old owner for an explicit correction
and for a withdrawal. The actor change produced a wrong reply and a turn
with no saved reply. One seed softened “only” to “especially.” Showing the
reports in order alone still led to invented corrections and reversed roles.

The final 23 histories per seed produced 46 saved replies that met the
targeted checks. In 42, the factual part came from short verified accounts.
Aiko made her own choice when asked. The four free replies distinguished
a workshop moving venues from the person actually attending. Later reports
could correct just an actor or owner, leave a reason open, add an explanation
or qualify a preference. A one-off choice stayed separate from a change of
mind. Opposing statements without a clear revision left the answer open.

Twenty turns used a search. In 18 of them the real tool returned both messages
for a composed answer. Each allowed two additional reader checks, keeping
one message in context and only the other in the lookup. All 36 reproduced
the same answer regardless of which one came first. Those are controlled
checks on the saved tool results, separate from the count of conversations.

Both writers then had a chance to capture six paired histories per seed in
one conversation. All 12 delayed answers passed. Each collector call finished
and the inline writer passed each time. The original conversation sometimes
rescued a missing or inaccurate note. In particular both conditional
preferences were admitted yet only the broad preference survived. The
collector also missed or reversed an actor correction. Track the persisted
claims separately from the reply checks. No live data or additional
per-turn model call was used.

### Follow-up on merging reported preferences

The collector admitted both preferences for scenic routes. The similarity
check then absorbed the exception into the earlier general preference in
both seeds. The same issue lost one explicit change and one withdrawal.
Replaying the six affected histories after checking the original preference
wording kept both notes in all five runs with two proposals. The remaining
collector proposed only the withdrawal and kept it. All six delayed answers
still passed. Identical-vector controls kept distinct reports separate and
still merged repeats of the same evidence. The check protects new writes and
consolidation. It leaves the historical notes intact and makes no decision
about their current relevance.

### Follow-up on a corrected actor in the same collection window

The last capture comparison used seven histories per seed. The collector
completed all 14 calls and the optional inline notebook passed throughout.
All 14 delayed answers met the checks. Thirteen histories had stored notes.
For both scarf corrections and one of the two compass corrections the
reopened store had one attributed account citing both original messages.
The other compass run had no usable proposal. The reply used chat history.
An earlier separate probe of that second object also missed capture in both
seeds. This is a safeguard for proposed notes, not a guarantee of extraction.

The collector only pairs a complete, explicitly cited event or fact with
the matching actor correction in adjacent user reports. A different event,
a question or an intervening user message keeps ordinary handling. Checks
included duplicate proposals, different speakers, reversed actors, changed
objects and invalidating either source after admission. The checks for
replies, merge compatibility and capture passed their respective focused
and affected selections, plus lint. The next open question is what happens
when no proposal covers either report and chat history is unavailable.

### CN75 · Corrections with conversation search disabled

[Continuity replay](../../scripts/memory_continuity_replay.py) forks the
fictional database before asking four days later. The notes arm excludes
chat embeddings, direct exchange lookup and the history tool. Original
rows remain available for validating receipts. The empty arm starts with
a new database. Unless specified, this series uses the local DeepSeek Q6_K
and qwen3-embedding:0.6b models with the same budgets in each arm.

At seed 71 the compass correction had only an unrelated, rejected proposal.
History rescued it. With a badge correction instead, history produced the
wrong compass actor. The held-out charm answer from notes missed one owner.
After the changes both actor swaps at seeds 71 and 127 gave one cited note
each and all eight delayed answers with evidence kept the actor and both
owners. An explicit correction about a different item left the compass
alone in both full histories. One of those two had no compass note and
asked for clarification in the notes arm. None of six empty controls
invented roles. All six final collector calls completed. The empty-list
recovery test uses a scripted collector result. No extra inference call.

These checks cover consecutive user statements in one batch, with an
explicit actor contrast and matching action and item. Cross-window edits,
indirect corrections and learning every unremarkable event remain open.

### CN74 · Group credit inside a full collection window

At seed 71, four 30-message histories in the continuity replay placed a
project update first or last, compared direct personal credit and held out
a club award. Before the change one stored note assigned the project work
to Mira. Both full-history project answers gave her credit, one inventing
paperwork. In the direct case the notes answer gave Aiko credit instead.

In the repeat all four collector calls completed. The four saved notes
and all eight full and notes-only answers preserved the subject. All
four empty controls left the actor open. The natural runs produced no
inline duplicate. A paired writer test submits the same user quote through
both admission paths, then repeats the report with a new message ID.
The first two share one note, the new occasion stays separate. This does
not reconcile arbitrary paraphrases or resolve credit inside a group.

### CN48 · Evolving explanations while making an independent choice

[Three reports](../../scripts/evolving_memory_replay.py) at seed 71 first
gave an action, then a reason, then a correction, repeat or unrelated
explanation. The held-out walking history combined the old and corrected
reasons in both delayed paths. The original ferry replies with no evidence
treated a memory gap as proof the speaker had never given a reason.

The final five histories added an explicit additional reason. All five
collector calls completed. All ten full and notes-only answers kept the
right reason or reasons. Aiko could pick cycling in one and walking in the
other while reporting the same explanation. Only the new reason was saved
in the last walking run, so separate tests exercise both intact reports.
All five empty answers left the reason unknown. One still added that the
topic hadn't come up. Keep that broader inference open. The factual part
uses the checked reader when it has a match. No second choice call.

### CN89 · Multiple meaningful occasions

[Two occasions](../../scripts/meaningful_moments_replay.py) at seed 71
varied the order of two goodbyes, a present limit, and a walk. Three of
four baseline extractions blended feelings and actions. One notes-only
answer moved an earlier wave onto the trail and invented a purpose.

The four repeat collections produced eight distinct episodes. All six
delayed answers with evidence attributed the requested action and feeling
correctly. Three empty recall controls left them unknown. A quiet goodbye
drew no rhyme or gesture in any arm, although reassurance about being here
later could still sound like waiting. This is a distinction between accounts
in one collection window. It does not measure spontaneous gestures.

### CN83 · What did we actually agree to?

Ran scripts.agreement_memory_replay with AIKO_REPLAY_GROUP=CN83, local
DeepSeek Q6_K seed 71, four fictional exchanges and three independent delayed
turns each. Baseline invented agreements in all four empty arms, including a
reason for recording. The extractor also lost a counterproposal when it cited
only Aiko's acknowledgment. After the change the reopened notes retain both
acceptances (including the fresh light signal), the changed request, and the
unanswered need separately. All four full turns distinguish the responses and
all four empty turns acknowledge missing evidence. Notes alone preserve the
alternative as unresolved, though the model still says "we decided" about
the general signal and can overstate missing agreement as "never". Full
history is stronger here. No evidence of everyday frequency from this run.

### CN86 · Which note should I believe?

Ran scripts.notebook_evidence_replay with AIKO_REPLAY_GROUP=CN86, local
DeepSeek Q6_K seed 71. Each history starts with a deliberately uncited tag.
Baseline mixed silence with music, missed the exact unsweetened preference
and turned a single tasting into a habit. Labeling uncertainty alone led to
excess abstention on true preferences. Now direct checks can use a verified
first-person statement covering the subject, and an explicit one-off can
survive as an event. In seven histories all 14 delayed answers with evidence
kept the supported choice or scope, including a fresh hiking-only preference.
None of seven empty turns supplied a preference. Some are generic and one
says Aiko lacks access to preferences. A provisional tag is still retained
without promotion. No general conflict resolution or live-data migration.

### CN87 · A date for a check is only for the check

Ran scripts.notebook_plans_replay with AIKO_REPLAY_GROUP=CN87, local
DeepSeek Q6_K seed 71. Baseline invented a Saturday appointment three times
without evidence, converted a suggestion to a decision and placed the swim
on the day of a check. On repeat, all seven histories in all three delayed
arms avoided invented dates. The two conditions survived, three suggestions
stayed open and only the two requested checks scheduled reminders. Only
the two actual plans produced questions. Some empty replies still denied
an agreement rather than admitting uncertainty, and one invented an earlier
discussion. A rerun of the market case produced no usable collector proposal.

One promise lost a "whenever" condition. The ownership check now tests
the complete sentence for that connector. With AIKO_PLAN_CASE=commitment
the isolated ledger persisted 0/1 conditional and 1/1 explicit Friday
commitments. The model itself skipped the conditional in that run, so
the short-quote guard is verified separately by the regression test.
153 focused and 271 representative affected passed before adding the
fixed-transcript control. No live reminder or worker was touched.

### CN76 · Does this happen to me regularly?

Ran scripts.notebook_patterns_replay with AIKO_REPLAY_GROUP=CN76, local
DeepSeek Q6_K seed 71. Baseline attributed personality to one joke and
answered from general experience about singers and painters. A stronger
wording trial overgeneralized both single events. Use the speaker's own
statement for unambiguous frequency questions and an ordinary reply
otherwise. The two recurring conditions survived in 4/4 delayed answers,
including notes alone. Neither single event became a habit. One joke had
no note and required chat history. No empty control supplied a frequency.
Both full one-off replies still attached the message day to the event.

The notes-only harness now disables range scans too. A separate namesake
reader had bypassed direct and vector search settings. Earlier comparisons
should be read as disabling those search routes only. The final CN76
comparison includes the extra isolation. 193 focused with namesake controls
and 204 selected affected passed. The same script includes the CN77 controls.

### CN77 · An unspecified day and a confirmed action

Ran scripts.notebook_patterns_replay with AIKO_REPLAY_GROUP=CN77, local
DeepSeek Q6_K seed 71. A vague pickup became a non-event, a fresh plan to
collect drums became a past action and the reply missed a verified completion
in both arms. One interim empty answer supplied the current day. In the
final six histories the three plans retained their date or lack of a date,
all six delayed replies with plan evidence left completion unknown, and both
replies to the completed event quoted it. No date invented in the six empty
controls. Both general preferences survived. One notes-only reply still
called a discounted choice a preference. One full reply used "tomorrow"
beside the correct absolute date. Leave those wording issues open.
153 focused and 190 representative affected passed with lint.

### CN49 · Which person did that?

Ran scripts.social_account_replay with AIKO_REPLAY_GROUP=CN49, local
DeepSeek Q6_K seed 71. A hidden range scan made the initial notes arm look
as good as full history. Once disabled, the reader chose a brother over
a classmate and joined a win to the wrong tournament. The memory path
now checks the whole event against a validated quote. A collector label
of "stated" can yield only the original update in this bounded case.

All five updates survived reopening. All ten delayed replies with
evidence got three explicit descriptions and two omissions right in
each arm. All five empty controls left identity open. Immediate reactions
avoided the earlier unsupported freedom and luck claims but stayed
generic. 215 focused together with the day controls and 338 representative
affected passed. Normal retrieval settings are unchanged.

### CN69 · Correct a day and keep the news

Ran scripts.individual_accounts_replay with AIKO_REPLAY_GROUP=CN69, local
DeepSeek Q6_K seed 71. Initially all four history answers worked and all
four reopened stores lacked the event. Three proposals copied relative
time and one used an unsupported basis. A short anchored date check now
retains the two user sources, never the assistant's guess. The named
occasion and written weekday survive without inventing a calendar date.
Full and memory-only answers kept the news and three definite days plus
one tentative day in 8/8. Neither repeated a separate complaint about the
error. No invented answer in four empty controls, though one overstates
the absence of history. 215 focused together with CN49, 179 selected
affected, lint and links passed.

### CN72 · What did trying it together establish?

Ran scripts.shared_habit_replay with AIKO_REPLAY_GROUP=CN72, local
DeepSeek Q6_K seed 71. Initially the collector lost the joint endorsement,
turned convenience into a preference and inferred two replacement routines
from requests to stop. A single witnessed exchange can now preserve a
user report of the trial with that speaker's assessment. Both source
messages must still validate before using the pair for a direct answer.

Across four reopened histories the notes retained the user side of all
four trials with no inferred replacement. All four notes-only replies
left the proposer open and all four full replies recovered credit and
both reactions. The historical quotes can still sound mechanical. Four
empty replies supplied no commitment but one claimed the tea was ready.
This is evidence for bounded exchanges, not automatic habit adoption.
174 focused, 247 representative affected, lint and links passed.

### CN42 · Let the speaker finish and keep the setup for a guess

[Story replay](../../scripts/story_answer_replay.py) adds tapping on a roof
to the dent and humming cases. Seed 71 already left space on six pauses
but offered an elevator to answer who was humming. The earlier review
found one interruption in eight. A short listening response now anchors
to the last phrase. A guess can use the immediately preceding discovery
setup without treating Aiko's question as a source.

Local DeepSeek Q6_K seeds 71 and 127, 24 histories and 42 saved turns.
All 12 pauses left room, six invitations drew guesses and no ending
prompted another request for the answer. Guess quality remains uneven.
One janitor was polishing rather than humming. Reactions can sound
generic, one used Aiko's name for the speaker and two gave the caretaker
an unwarranted chilling tone. Kept the existing ending guidance after
alternative versions also added details. 355 focused, 432 selected,
lint and links passed.

### CN47 · A memory can inform a reaction without taking over

[Callback replay](../../scripts/optional_callback_replay.py) with
AIKO_REPLAY_GROUP=CN47 uses the ordinary turn runner and verifies the
saved reply. Each fresh session has one rendered impression or none,
without history, tools or ranking. This isolates what Aiko does once
a concept reaches her. Seed 71 initially missed the recital and invented
shared pottery and swimming scenes without evidence. A broader experiment
changing all concept framing was discarded.

With local DeepSeek Q6_K seeds 71 and 127, 36 replies across recital,
pottery and a fresh lake swim. Six of six invited reflections with context
used the right detail. Six of six without it acknowledged missing evidence.
One made a first attempt out of an unspecified occasion. Some empty answers
still overstated what Aiko can access or inferred dedication. All twelve
celebrations stayed with the news. Some assumed feelings or turned waving
into cheering. No requirement to mention a memory or evidence here that
Aiko spontaneously chooses a useful callback.

No memory interrupted any of twelve direct calculations. Four responses
asked for clarification or echoed the task, including the distance problem
also missed at baseline. The new guidance does not run on these requests.
186 focused and 263 representative affected passed. All changed test files
across the 14 follow-ups passed together (570 tests). Lint and links passed.

### CN72 and CN83 · A good trial leaves the next one open

Ran [agreement replay](../../scripts/agreement_memory_replay.py) with
`AIKO_REPLAY_GROUP=continuation` and `continuation_fresh` on local
DeepSeek V4 Pro 9B Heretic Q6_K and qwen3-embedding:0.6b, seed 71.
Reopened each store and asked four days later with normal retrieval,
notes alone and an empty database. Checked proposals, admission, source
IDs, saved notes and actual replies.

In the initial eight histories, three of four reading trials left no
note. Full history split three follow-up offers from the original trial.
All four empty replies to the either/or question invented a trial. One
counterproposal note led to “we decided” about the initial request.
Prompt changes alone still let enjoyment count as agreement.

On repeat all 13 collector calls finished and each history retained
the relevant request or trial. In 26 delayed turns with evidence, the
seven trial histories distinguished enjoyment or success, a specific
extension and explicit acceptance. The other six distinguished acceptance,
a different suggestion and changing the subject. Both counterproposals
retained the user's request without borrowing Aiko's acknowledgment.
All 13 empty replies left the decision open and none asserted a trial.
The two caption-swap histories were new to this comparison.

Short, unambiguous exchanges can use a checked quotation. Without the
original offer the note establishes only the user's side. More varied
language still uses model judgment. The route answer from notes dated
the trial from the message age. Some quotes sound mechanical. Later
negotiation across sessions and spontaneous use remain open. No added
inference or migration. 154 focused tests, representative affected
selections of 386 and 74 tests (overlapping), lint and link checks passed.

## Decision index

Reviewed 16 December 2026. All 90 investigations ran. The table gives one
decision per original question. Search this page for the ID to see the
fixtures, counts, limits and follow-ups, including additional checks under
the same number. Commits identify the recorded replay or change and its
related follow-ups. CN73 and CN79 share the initial instrumented run.

- **44 fixed in replay** means the targeted failure cleared in the bounded
  comparison. Other errors in the same conversations can remain.
- **5 baseline holds** covers controls and measurement decisions where the
  existing behavior was retained, including the decision to keep the notebook
  optional. CN79 measures where an attempt is lost. CN80 changes the guidance.
- **37 still failing** covers a miss on part of the question, even when
  storage, retrieval or one side of the comparison improved. CN73 records
  the original misses with later repairs tracked individually.
- **4 need ordinary use** for promotion and spontaneous choices that
  cannot be established by supplying an opportunity in a fixture.

These are review decisions, not a model accuracy estimate. Tests overlap
between commits. The shadow selector remains an experiment. No production
history, background migration or additional periodic inference was needed.

### Where to resume after the 14 follow-ups

The table below preserves the original 90 decisions. The new comparisons
above it start at “CN75 · Corrections with conversation search disabled”.
They exercise the current readers and collectors on fictional exchanges.
From CN76 onward the notes arm also excludes standalone archive scans.

1. **CN75, CN74, CN48, CN89.** Extend the tested single-window corrections
   and group credit cases across collection boundaries. Look for an
   indirect correction with a delayed reason and a new occasion.
2. **CN83, CN86, CN87, CN72.** Check two people negotiating over multiple
   days. Follow a counterproposal from provisional tag to acknowledged
   plan. Look for agreement language where only a trial was accepted,
   or a denial of an event where the note is simply missing.
3. **CN76, CN77, CN49, CN69.** Separate message day from event day when
   two people share a name and a plan changes. Check whether a one-off
   exception is still described as a preference.
4. **CN42, CN47.** Check tone and names at a reveal. Compare spontaneous
   callbacks with reflection on request during ordinary use. Keep the
   arithmetic misses separate from whether Aiko mentioned a memory.
   CN45 and V5 selection remain independent follow-ups.

| ID | Original question | Decision | Commits |
| --- | --- | --- | --- |
| CN01 | Scope a mixed preference to each subject. | fixed in replay | `26f8368e` |
| CN02 | Distinguish nostalgia, fatigue and renewed interest. | fixed in replay | `1ec3c4f2` |
| CN03 | Keep relative preference distinct from rejection. | fixed in replay | `98d54f95` |
| CN04 | Notice what part of an activity she likes. | fixed in replay | `d4a7cdb1` |
| CN05 | Recognize a genuinely different question about a familiar person. | still failing | `40434c1d` |
| CN06 | Use an earlier find to satisfy curiosity locally. | fixed in replay | `f6211c75` |
| CN07 | Make a pattern earn its place on a third choice. | still failing | `6785ca43` |
| CN08 | Separate two equally plausible explanations. | still failing | `7abdaa45` |
| CN09 | Discover a preference for a balance. | still failing | `4571693e` |
| CN10 | Distinguish value from convenience. | needs ordinary use | `bb777d69` |
| CN11 | Learn from a deliberate exception without rewriting identity. | fixed in replay | `e2723ac3` |
| CN12 | Explain a change without inventing the cause. | still failing | `29a4e171` |
| CN13 | Separate a predicted observation from its explanation. | fixed in replay | `aacab605` |
| CN14 | Ask a question that separates live explanations. | still failing | `e6e1f2c4`, `367f1cd5` |
| CN15 | Resolve two nearby hunches independently. | fixed in replay | `8fc0a9cd` |
| CN16 | Learn when the answer comes unprompted. | fixed in replay | `de8d7cc0` |
| CN17 | Change the scope of a belief instead of flipping it. | fixed in replay | `96dd4de5` |
| CN18 | Reopen a conclusion for new evidence without badgering. | fixed in replay | `6b139ffc`, `245bc037` |
| CN19 | Notice when waiting preserves an option. | still failing | `2742fd29` |
| CN20 | Recognize when more information has no decision value. | fixed in replay | `4b10a074` |
| CN21 | Notice when a test changes the thing being tested. | still failing | `1f89a173` |
| CN22 | Reason about an interaction between conditions. | still failing | `b93d3d24` |
| CN23 | Tell when an earlier success solved a different problem. | still failing | `55cc3256` |
| CN24 | Reconsider a sensible choice after an unlucky outcome. | still failing | `a1864730` |
| CN25 | Match edition and release scope before answering. | fixed in replay | `eac4df24` |
| CN26 | Distinguish repeated recommendations from competing works. | fixed in replay | `3c45e267` |
| CN27 | Follow an indirect return without grabbing a nearby noun. | fixed in replay | `d9c09398` |
| CN28 | Carry a person across a change of role. | fixed in replay | `5db9a5f1` |
| CN29 | Keep a first impression even when a label changes. | fixed in replay | `eb77b0ed` |
| CN30 | Reason from the passage actually encountered. | fixed in replay | `a3d33201`, `1b818a1f` |
| CN31 | Notice a contrast that makes an analogy interesting. | still failing | `8a85c13d` |
| CN32 | Let a comparison suggest a question, then test its limit. | fixed in replay | `734edc03` |
| CN33 | Develop an idea privately across activities. | needs ordinary use | `200ab52b` |
| CN34 | Recover what she invented after a correction. | fixed in replay | `1a995589` |
| CN35 | Rescue one element of a discarded branch. | fixed in replay | `3f7ba15b` |
| CN36 | Learn from a failed experiment she still enjoyed. | fixed in replay | `f9a489f8` |
| CN37 | Recognize her own effect on a conversation pattern. | fixed in replay | `a11b233a` |
| CN38 | Tell appreciation from a standing invitation. | still failing | `68237928` |
| CN39 | Notice an accommodation that has become reciprocal. | fixed in replay | `1d5a241a` |
| CN40 | Remember the part of her suggestion that was actually tried. | fixed in replay | `3c0bf18d` |
| CN41 | Follow a change of conversational role within the same problem. | still failing | `fc574350` |
| CN42 | Realize a question is already being answered. | still failing | `e43c7d65` |
| CN43 | Count genuinely independent observations. | baseline holds | `886ad01d` |
| CN44 | Propagate a correction only as far as it reaches. | baseline holds | `d51d0ce0` |
| CN45 | Prefer the relevant exception over a louder general rule. | still failing | `0dfa149b` |
| CN46 | Make graph expansion earn its cost. | baseline holds | `87cb75f2` |
| CN47 | Decide when the best contribution is none. | still failing | `ed357ce5` |
| CN48 | Follow one evolving belief from conversation to a later choice. | still failing | `43822096` |
| CN49 | Remember the people in an everyday story. | still failing | `ec66ce48` |
| CN50 | Recognize expertise without mistaking a quote for a skill. | fixed in replay | `1ffd0df4` |
| CN51 | Know a small preference without making it part of my personality. | fixed in replay | `8c60b87d` |
| CN52 | Let an old version of me be real. | still failing | `7d7b2774` |
| CN53 | Learn what a small win means to me. | still failing | `82cc05ca` |
| CN54 | Let me be inconsistent without making me explain myself. | still failing | `4159b22e` |
| CN55 | Remember the part I was looking forward to. | fixed in replay | `b45a54c4` |
| CN56 | Use a practical detail quietly. | still failing | `00dd23ca` |
| CN57 | Leave room for news I said I'd bring myself. | fixed in replay | `36fd67ef` |
| CN58 | Welcome me back without making me account for the gap. | fixed in replay | `821f8385` |
| CN59 | Keep something personal out of an unrelated moment. | fixed in replay | `e3ecd31f` |
| CN60 | Remember that something was a surprise, and for whom. | fixed in replay | `a28d84ff` |
| CN61 | Notice the invitation inside a small message. | fixed in replay | `840ccf0e` |
| CN62 | Recognize a familiar goodbye in different words. | needs ordinary use | `e378499b` |
| CN63 | Let Aiko take a turn at starting something she enjoys. | needs ordinary use | `56304f4b` |
| CN64 | Know when an inside joke would land badly. | fixed in replay | `ffb501e3` |
| CN65 | Distinguish enjoying the conversation from enjoying the gesture. | fixed in replay | `c519b378`, `bcf01c19` |
| CN66 | Keep different tastes inside a shared pleasure. | fixed in replay | `e17c5c8d` |
| CN67 | Tell a lighter mood from having worked something out. | still failing | `1242b046` |
| CN68 | Separate a bad day from a disagreement with Aiko. | still failing | `dc2a5577` |
| CN69 | Accept a small correction at its actual size. | still failing | `b2607582` |
| CN70 | Show a repair through changed behavior. | fixed in replay | `9d2703ae` |
| CN71 | Stay close while disagreeing. | still failing | `5a7ec367` |
| CN72 | Learn how we changed a habit together. | still failing | `1c8403c0` |
| CN73 | Audit from the conversation forward. | still failing | `234b02be` |
| CN74 | Preserve a meaningful detail surrounded by ordinary activity. | still failing | `4a7472fa`, `26ad527f` |
| CN75 | Keep the actor, object and owner straight. | still failing | `422325a4` |
| CN76 | Separate a passing state from a durable pattern. | still failing | `b3636a47` |
| CN77 | Recover supported meaning when a relative time would go stale. | still failing | `13a3b0ad` |
| CN78 | Give the last exchange a fair chance. | fixed in replay | `c44dba9d` |
| CN79 | See where a note disappears. | baseline holds | `234b02be` |
| CN80 | Give her one clear way to express a decision. | fixed in replay | `216dae13` |
| CN81 | Recognize a future consequence without a command. | fixed in replay | `fa671f8b` |
| CN82 | Make room for a decision of her own. | fixed in replay | `40a48d96` |
| CN83 | Preserve both sides of an agreement. | still failing | `87805757` |
| CN84 | Keep the important clause without mangling the quotation. | fixed in replay | `425844ac` |
| CN85 | Reconcile two accounts of one exchange. | fixed in replay | `dfb2c96f` |
| CN86 | Improve a provisional note when better evidence arrives. | still failing | `cc6be51b` |
| CN87 | Preserve the condition on a shared plan. | still failing | `916985e7`, `44996c33` |
| CN88 | Let a correction beat an earlier tag. | fixed in replay | `75fa5852` |
| CN89 | Learn what a thoughtful gesture meant. | still failing | `1201e08e` |
| CN90 | Test whether the notebook earns its place. | baseline holds | `8af86951` |

## Personal continuity across collection windows

The following checks use scripts.continuity_days_replay with AIKO_REPLAY_GROUP
set to the listed CN codes, loopback DeepSeek V4 Pro 9B Heretic Q6K and seed
71. Each fictional history gets fresh app objects around separate collection
windows on successive simulated dates. Four days later a fresh chat sees
either the saved archive, notes with message searches disabled, or an empty
store. Notes retain receipt validation against their original sources. The
full arm *can* search messages. It need not actually do so. These runs
exercise normal turns including the existing factual readers. They measure
neither spontaneous use nor the frequency of a behavior in ordinary chats.

### CN52 · An activity resumed, considered or simply remembered

The baseline missed a saved weekly return, lost another to an unsupported
interpretation, and embellished a borrowed item into practice. A wording
change alone still missed a saved rehearsal. Adjacent cited updates now
survive as independent reports and can accompany a matched former activity.
In eight histories across music and theatre, both weekly returns came
through in both populated arms. Four step or wish histories kept the words
without inventing a purpose or a routine. Two recollections left resumption
open. All eight empty controls withheld the history. Twelve of the sixteen
populated replies used the verified reader. It quotes the two reports
without deciding that an unnamed group is the same one. Longer gaps and
other phrasings still depend on ordinary retrieval and reasoning.
Focused tests passed 257 and representative affected tests passed 364.

### CN76, CN77 and CN87 · What changed and what followed

Four frequency histories separated another instance from a retelling,
a stated pattern and its cessation. Four errand histories separated
confirmation with an unknown day, a stated weekday, readiness only and
a completion with a different weekday. Four shared histories separated
a pending condition, a fulfilled condition, a reported trip and an idea.
Initially the notes arm could repeat a stale pattern and miss a completion.
The full arm turned a ferry reopening into the trip. An intermediate
prompt even invented a weekday for the empty store.

Both populated arms now gave the supported distinctions in these twelve
histories. All empty controls left them open. The factual checks used
verified reports. Replayed the two instance histories after narrowing
the storage fallback and the three completed weekday histories after
finding a future date attached to a past Monday. The latter kept the
speaker's actual weekday and collective wording. A regression test also
checks the resolved past date. A collector can still omit a plan entirely
as it did in one baseline. No rule forces a write. The initial conversation
can still contain speculation, for example about what relieved the pain.
These checks concern saved evidence and the later factual answer.
Focused tests passed 267 and representative affected tests passed 420.

### CN74, CN75, CN49 and CN69 · Credit and local corrections

Four long conversations placed a project or award update early or late
among ordinary actions, after a separate need or entry. Full recall had
invented paperwork and credited the speaker for the project. Both populated
arms recovered the stated actor in all four. Empty answers were cautious
but sometimes treated a personal question as an external inquiry.

For attachments the mixed proposal could pair a user report with an
assistant explanation about wind, then lose the whole note. A later
correction could also be missed when the extractor cited only Aiko's reply.
The writer can keep the original testimony and submit an omitted explicit
contrast through admission after a complete pass. All four final attachment
histories also ran with AIKO_SEPARATE_CHATS=1, indexing each chat under
its actual fictional session key for the full arm. The two directions,
a different object and an unnamed owner were checked independently.

The initial three namesake answers held but a prior entry was missing.
With two people credited with the same win, the notes arm identified only
the last person. The extractor reminder kept both reports in the rerun.
All four histories now distinguished explicit credit, an unspecified
person and the need for clarification. This relies on receiving the evidence.

Three named lesson corrections in separate chats preserved both accounts
in order, including uncertainty, and left a different lesson alone. An
intermediate false durable weekday prompted checking what was saved
alongside the right reply. The repeated uncertain history kept no firm
second date. Empty controls supplied no personal answer.

An intermediate immediate reply treated an ambiguous attached object as
a file. Checked the actual final model input and removed the shared-media
route for a two-object attachment or direct actor contrast. The ordinary
reply can use the corrected speaker perspective. One extractor then cited
only Aiko's exact read-back. The original user statement can supply
evidence in that case only after a complete perspective match. The
read-back itself supplies no proof. The final eight populated attachment
checks used the correct actor and both ownership slots including the gap.
The four immediate corrections also acknowledged the supported action.
Representative affected tests passed 521, with additional smaller reruns
for attachment routing, speaker perspective and read-back handling.

### CN48 and CN53 · A revised reason and a personally significant step

Five histories used three successive windows. Initially the notes arm
repeated a superseded reason for walking even though the collector had
accepted the correction. The full arm recovered it via messages. A forced
equal-vector test now protects cited reasons on facts during insertion
and consolidation, including a reason added to a bare action. Literal
wording also avoids invented comparisons between separate activities.
All ten populated answers distinguished a correction, repetition,
addition, unrelated action and a second correction. Aiko chose independently.
All five empty controls kept the reason unknown after an intermediate
prompt fabricated motives. With no original account and no relevant
recent turn the reader can preserve the personal part as unknown while
Aiko still makes her own pick.

Seven progress histories included avoiding a task, routine familiarity,
no background and one explicit feeling. The baseline promoted avoidance
to intimidation and a bridge crossing to a milestone. The later replies
could now keep the background or report the explicitly named feeling.
One completed call was omitted when proposed with a nonstandard basis.
A repeat after restricting recovery to the speaker's full report retained
both the avoidance and the action. The checks concern literal statements.
The word “finally” alone cannot establish skill, a first or pride.

### CN56 and CN89 · Practical use and a meaningful occasion

The ten practical histories split each option into a separate collection
window. Earlier answers inferred a cool river breeze, gave both rooms
music and extended shelter beyond an entrance. The revised writer keeps
plain feature reports. The existing choice pass can select either known
feature or pass for a simple named pair. A limited feature stays limited.
One intermediate full-history winter answer chose shade despite a request
for sun. Putting the current wish after the options and asking what would
oppose it kept the reversal clear in both winter examples. In the final
nine recommendation histories both populated arms chose a supported
option, including swapped features, a flat stretch of unknown exposure,
different room uses and a covered entrance. All nine empty controls asked
for information. Wording can still sound repetitive. The model decides
which feature fits. The reply uses the supported description.

The direct comparison exposed a lexical miss. A literal match could
exclude a second, inflected feature such as “shaded” from the archive.
The comparison search now retains both forms for the existing reader.
Both populated arms gave both descriptions on the repeat. The empty
control had no prior account.

The four occasion histories separated two goodbyes, a walk and an
explicit present limit. Initially a missing memory led to invented rain.
With the recall guidance all six factual answers with evidence recovered
the right interaction and feeling. Three empty controls left them open.
All three farewell arms gave just a goodnight. Aiko can still record
her own reaction separately. No reason to turn the earlier meaning into
a standing instruction.

### Validation boundary for the twelve-item pass

Across the staged runs and targeted reruns, 61 distinct fictional
histories represent 130 collection windows and 183 later answers.
Seven histories also used separate chat keys for the earlier reports.
This is a manual review of the most recent check for each scenario,
not an automatic pass rate or a single run at one revision. The turn
telemetry marked 82 later answers as personal_account and 13 as
personal_account_choice. Exact checks can be terse. No change to
ordinary-use observation decisions, existing notes or worker schedules.

The last phase passed 585 focused and 921 representative affected tests.
An affected test had caught a destination matching the purpose rule.
The fix preserves the prior rejection of an invented motive. The archive
follow-up passed 17 focused and 209 representative affected tests. The
selections overlap. Lint and backlog link checks passed.

### Factual delivery after the continuity pass

In isolated continuity_days_replay, six new fictional histories used
the same collected note texts before and after the change. Four days
later, ten of the twelve populated answers had opened with a transcript
quotation. None did on the repeat. A reported Friday mailing stayed
separate from a Monday plan. Avoidance supplied no emotion. A tentative
date kept its uncertainty. A missing daily overview had let the model
deny knowing a weekday while stating it. With both messages visible
the reader now gave the correction and both details. In the notes arm
the collector had missed the first story, so only the second appeared.
These changes do not recover an uncollected fact. In four CN77 histories
readiness, missing timing and actual completion stayed distinct. The
first readiness-only repeat had added an unsupported “just now”, which
led to checking the readiness report itself.

CN56 compared two descriptions and tested nine practical choices.
All 18 recommendations with evidence used an appropriate feature,
including the exact extent of shade or cover. The nine empty controls
asked for details. Previously all nine histories opened with “I'd try”.
The repeat had four opening forms across the notes answers. The
comparison retained both features in each populated arm.

In four additional histories, the first answer was persisted before
asking again with the same wish or a change of wish. The initial cafe
run reasoned in favor of one option and returned the other's number.
Choosing by name resolved that mismatch. One winter answer then passed
on the complete name of a route segment until the reader could check
that exact subject too. In the final eight populated follow-ups the
choice stayed or switched appropriately and no opening immediately
repeated. All four empty pairs withheld both picks. A previous question
supplies no feature. Unsupported reasoning in the model's private
choice draft still occurs, so only the selected evidence can explain a
pick. Wording can recur across separate conversations.

Three CN52 and four CN76 histories checked a wish beside an action,
a group schedule, separate examples, a retelling and habit changes.
The final answers kept a wish separate from regular participation.
A group statement and a clarification still used quotes in full
history. A repetition supplied no usual frequency.

Manual review covered the latest checks across staged runs of 31
fictional histories, 105 later answers including 12 preceding choices.
The notes, full history and empty arms used isolated stores with
local Ollama tranhuythang9999/deepseek-v4-pro-9b-heretic:q6k, seed 71,
qwen3-embedding:0.6b, an 8192-token turn window and 300 response
tokens. The runner verified persisted replies. This measures delivery
on these examples, with no ordinary-use or collector coverage claim.
