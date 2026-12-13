# Away life: continuity, choice and saved work

Implemented 2026-11-06. Restart required; ordinary-use behavior is pending.

## What the audit found

Read-only live diagnostics showed an awake, quiet session at overnight idle depth,
with the full 60-second LLM budget. Away activity, hobby, sleep lifecycle, room
evolution and plant growth had run. This was not a general scheduler starvation
problem. The garden worker had no runs in that snapshot, while Aiko was staying
in an authored scene without its own garden.

The eight-entry activity ring contained repeated desk tidying, drawing ideas,
wandering about the user, a snack and an imagined outing. The current hobby was
an old basil-vein research idea; a label alone did not establish useful progress.

Source tracing found several concrete limits:

- Startup registered idle workers, then detector initialization overwrote eleven
  worker handles with `None`. Scheduler ownership survived; diagnostics and
  providers using those handles could not see their workers.
- Free activity choice requested arbitrary verbs but admitted only three item
  effects or generic thinking/rest. Unsupported actions were correctly rejected,
  but there was no supported way to make an original piece of writing.
- Wandering explicitly meant thinking about the user. Tidying was offered for a
  clean desk, and a hobby intention could be satisfied by tidying that desk.
- A single reading step could satisfy an intention to finish the whole book.
- Open beats lost their completed-step receipts, ignored journal-write failure
  and later called an interruption a resumption without executing further work.
- A slow model choice could apply after a scene or item changed.
- Garden visits were scoped to the current scene. Relaxation claimed tea or
  reading without checking supplies; return poses could project sleep or reading.
- Room maintenance independently consumed tea and advanced books, competing with
  the explicit activity path.
- Plant growth already covered all scenes, but mutated live mirror rows before
  saving. A failed save could leave only the mirror advanced.

## Implemented behavior

### Work she can actually make and revisit

The existing model-choice path can choose an original poem, short fictional
scene, character sketch, wordplay, riddle, song lyrics or rules for a small
game. These are written works. A lyric does not imply a performance and
a set of rules does not mean anyone played. Aiko supplies the actual text.
She can choose her own subject, start a work, revise it, retitle it or leave
it alone. She can also stretch, think or rest.

`idle_creations.py` validates the output and saves it as a world item. Every
successful revision retains the earlier text, title, form, timestamp and text
hash. Updates use an expected timestamp so an intervening edit cannot be
overwritten. Duplicate text, invalid output and failed saves earn no creation.
The bounds are 40–1,400 characters, eight revisions per work and three saved
writing steps per local day. Earlier works are retained.

When writing or drawing is available, the Ollama planner builds its response
format from the current menu. Choosing an activity determines which fields
can follow. Aiko can explore one part of an idea and leave the rest for
later. Providers without optional schema fields keep the ordinary JSON
prompt. All routes validate the result before execution. A drawing and a
piece of prose in the same response invalidate the plan in either direction.
A new [sketch](aiko-room.md) can be fitted to the page before execution.
The planner still uses one call, with no retry or forced rotation.

When the planner sees prior work, it can leave it as it is, do something
else or choose an edit. Before moving, the worker compares the proposal
with saved work. A new page with an existing page's strokes or a new piece
with already saved words does not need another copy. Edits compare with the
specific page or writing. A changed title, note or form can be the whole
revision. The journal distinguishes those changes from new strokes or prose.

A deliberate pause or a matching draft takes the normal cooldown without
a replacement activity, journal entry or use of the daily allowance. After a
match, the next planning call in that worker gets a short reminder that
nothing was added. It can leave the work alone. No rejected draft is stored.

Writing suggestions, practice evidence and revision saves require an intact
sequence of Aiko's own creative fiction. The planner and save path both check
authorship, revision order and each text hash. A work with an outside edit
can still be inspected while its revision history is ineligible for reuse.

On a direct question about the opening or ending of a named draft, Aiko
can compare the first or last nonblank line across all verified versions.
If a prose version fits on one line, she compares the first or last sentence
instead, unless asked about a literal line. She names the scope of the
comparison. A restored opening counts as a change she tried. A lone draft
cannot establish that she tried a rewrite. A title from an earlier revision
can identify the work, but two matching works need clarification.
Questions about whether a named work still starts or ends the same way,
or whether she changed how it starts or ends, use this same comparison.
Requests to make a new edit stay outside the comparison.

The journal records a canonical title/revision receipt, not the model's claim
about what happened. Fiction stays in the work, outside autobiographical
memory. A pursuit note can record the act of saving a revision with its receipt.
`inspect_item` opens the latest or an exact revision with bounded text paging;
the World tab has a reader and revision selector. Ambient item lists omit the
full revision archive. Inspection marks text whose saved hash no longer matches.
Writing does not add a subject-specific offer to the legacy idle-seed ring;
future proactive offers must use the cue pool and its consumption tracking.

This is a completed-text creation slice of IM4. It is not a general artifact
job system, gift delivery, a drawing engine or unrestricted world authoring.

### An optional writing exercise

While saving an original, Aiko can choose to practise ending on an image.
The worker can revisit this aim with a revision or a separate new work. It
records the source revision and the exact passage the writer picked. Asked
about practice, Aiko can quote the original and later endings and distinguish
an image left at the end from one followed by explanation. The comparison
requires matching saved text and Aiko's authorship. Ordinary requests for
a new scene can use the aim too. The user's requested ending takes priority.

### A life with continuity and room to wander

Wandering is independent of the user. Tidying requires actual displaced items.
Drawing ideas remain ideas, rather than a claim that a drawing exists. Awake
rest uses an awake world activity; SleepStore/SleepLifecycleWorker still own
actual sleep. Their scheduler admission policies and compute budgets are unchanged.

Open beats retain completed-step receipts. Their elapsed window does not earn
additional chapters, research or creative revisions. An interruption records a
pause, not an invented return to work. Failed journal writes keep a recoverable
beat rather than replaying the world action. Scene, item and mutation-guard
checks are repeated after model choice. Movable reading material follows the
chosen spot; watering and tea use their item's actual location.

The garden worker closes a watering or harvesting intention when it completes
that action on the original plant. New intentions record its item ID. An older
intention can match by its wording when that identifies a single plant.
Hobby intentions require a newly saved research finding. Finishing a book
requires the actual final supplied passage. Completion phrasing avoids bare
relative dates. Room maintenance refills an empty pot, replenishes low cookies
and consolidates food; reading and drinking belong to explicit activities.

An interrupted reading session leaves an optional return for up to three days
in the existing activity journal. The offer follows the same book, reading
progress and observed spot. Two independent model selections of the same
reading seat, with both the window and beanbag available, can gently influence
the weighted reading plan. Only a fresh reading action advances a passage.

### Access to her own garden

After at least two hours of quiet absence, the garden worker can visit the known
home garden while Aiko is staying in another scene. It still respects daylight,
cooldown, sleep, deliberate placement and active shared conversation. An open
away activity takes precedence. It creates no scenes and visits no arbitrary
authored destination. After the visit she settles in her home scene; a later
deliberate placement cancels automatic return as before.

Outdoor relaxation no longer invents refreshments, books or weather findings.
Plant promotion works on a detached proposal, so failed persistence leaves the
live mirror unchanged. Passive growth remains independent of Aiko's location
and may continue during sleep.

## Verification and follow-up

Focused regressions cover saved revisions/reopen, stale edits, output rejection,
duplicate/quota limits, tool paging, journal recovery, receipt preservation,
earned intentions, worker identity, cross-scene garden visits and sleep/placement
vetoes. The related frontend tests cover reader rendering and version choices.
The affected-test selector expands through shared session initialization; a
representative world/idle/sleep/prompt/tool set is used instead of the full suite.

Results: 943 affected tests and 319 subtests passed; the explicit linked/final
integration set passed 452 tests and 24 subtests. Focused runs after the
writing/persistence adjustments passed 115 tests, then 26 writing/seed tests
verified the cue-accounting boundary. These sets overlap.
Related frontend checks passed 13 tests, and `npm run lint` passed. All Python
checks used the managed runner and disposable databases. No live model generation
or ordinary-use naturalness is claimed from these results.

After restart and several normal away periods, check:

1. Worker handles agree with scheduler registration and day-intention diagnostics.
2. Garden visits occur from an authored room without interrupting shared activity.
3. Writing remains optional and varied; a claimed revision opens the exact saved text.
4. Pauses remain pauses, book completion is earned, and awake rest never implies sleep.
5. Sleep suppresses waking activities while permitted passive/synthesis work continues.

The 2026-11-09 hobby follow-up adds a seven-day stall exit without awarding timer
progress, omits stale standing updates, and rejects close rewrites of recent
project subjects. A late saved finding is applied before stall retirement. See
`idle-workers.md` for the behavior and limits; ordinary-use pacing still needs
observation after restart.
General draft/ready/failed artifacts and intentional gifts remain in IM4/H12.
## Apartment choices

When the sampled context contains an active, supported taste, pursuit,
aspiration or value of Aiko's own, the planner can offer one optional
`home_shop` choice at her computer. She sees available products together
and can ignore them. When several interests compete and a day intention
is still open, the visit starts with `focus`. Aiko can keep the intention
in view or choose null to change direction. Both paths leave every
admitted interest available. This choice neither completes an intention
nor creates a new one. She selects one reference in `inspired_by`.
Before wishing or ordering, the model repeats the selected concept label
in `purpose`, then assesses `fit` and chooses from live options. The schema
pairs each reference with its admitted text (up to 420 characters). Only
a `useful` assessment allows a wish or order. She can still just browse.
The parser checks both conditions even for unconstrained responses.
This keeps the interpretation beside the decision without saving a new
motive in the journal or ledger.

Aiko considers what would help and whom it would help, including a possible
gift project. She pictures using the unpacked item and checks whether
the listed feature does the job she wants done. Preserving or displaying
something presupposes it already exists. If the necessary function is
missing, she can browse or move on without even adding a wish. She judges
product fit herself. There is no extra model call, scheduled purchase or
automatic conversion of wishes. The weighted fallback cannot shop, cancel
orders or discard shop purchases. It can still unpack a delivered parcel.
[Household limits](aiko-room.md#virtual-shopping-storage-and-the-bin) apply
again when the action runs.

The existing away planner can suggest a direction for later with `next_interest`.
It can change medium, keep going, release an idea or leave the field empty.
The journal ties a direction to a completed item action. For drawings it checks
the saved revision again. Only the newest idea in the last eight entries and
seven days can surface, when its source and activity are available. An idea
doesn't reserve an item, execute a tool or create a promise.

Aiko can also select a detail from a piece she is making, without deciding
what medium to use next. The optional top-level `return_to` quotes 3–80
characters from a drawing title or note, or a writing title or text. The
planner keeps the location of that phrase and its hash. The existing journal
attaches it to the saved revision only after the activity completes.
An explicit direction such as offering a gift takes precedence. An
explicit selection while printing, signing or offering a copy must
match the copy receipt and its exact original page and revision.
Handling a copy alone never selects a detail.

After a pause or restart the planner checks the source, age, phrase and
available activities again. It can offer that detail as fictional material
when writing or drawing is possible. The artist can approach it differently,
leave it alone or use `next_interest=release`. A later completed creative
activity retires the earlier suggestion, even if it explored something else.
A new interest can replace it. Release removes the suggestion while the
original work remains available to read or edit. The planner records the
offer as optional inspiration, so it cannot count as independent evidence
of taste. No additional inference, activity weight or conversation cue is
involved. When writing is available, editable pieces show the exact item
and base revision to use. Pieces at the revision limit remain readable.

Three separate completed choices of the same pursuit with real alternatives
can invite reflection on the attraction. Prompted choices, fallback picks and
interruptions don't count. This doesn't write a lasting preference. A failed
execution can inform the next plan in the running worker without adding a
retry loop. These hints use the existing planning call.

A movement break can happen anywhere or on an accessible
[stretching mat](aiko-room.md#stretching-mat). The model sees the mat's
current spot with its household action when offered. Both choices count
as stretching. The weighted fallback keeps its single ordinary stretch.
There is no exercise schedule or extra planning call.

The idle chooser can hang a print from an existing sketch and return to sign
it once dry. Reading, wandering and other activities stay available. An
afternoon spent elsewhere can dry the paper. A signing entry in the idle
journal or a pursuit note requires a successful visit to the rack.

Both idle selectors offer ordinary household actions alongside reading, rest
and other activities. A sealed parcel can wait. A box just opened or closed
and a decoration just arranged receive a twelve-hour break from idle reversal.
Conversation can still use the household actions immediately. Opening a box
adds its observed contents to the completed activity summary.

Aiko can set out pencils beside a sketchbook for another day and mark a
passage she has read. A recent bookmark can surface on a book-related turn
or an invitation to share. After seven days, mentioning the title still finds
it. The excerpt is verified against the book before it reaches a conversation.
She can follow a different subject or leave the bookmark private.
