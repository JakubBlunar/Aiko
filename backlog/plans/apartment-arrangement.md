# Letting Aiko arrange her apartment

Started on 13 December 2026. Start with a reliable account of what moved,
then let Aiko decide what belongs where. Leaving a book out, keeping a
favorite in sight, making room for a new project and doing nothing are
all reasonable choices. A tidy room is only one possible outcome.

## Baseline before implementation

| Situation | Current behavior |
| --- | --- |
| A portable item is out of place | Chat can pick it up and put it down. The idle desk tidy tries to return all portable strays there to their home spots. Reading can borrow a book and put it back. |
| Aiko wants to put something away | The household organizer has eight storage slots. Retrieval checks available space. This is separate from placing an object inside a particular box. |
| An open box is nearby | A box can hold up to eight eligible portable objects. The object must be at the box or in her hands. Closed contents stay private until observed. A full surface can send a removed object to her hands. |
| Aiko wants to arrange something | She can set pencils beside the sketchbook, arrange seasonal decorations and display certain belongings at the tree. These actions can establish a home spot. There is no general idle choice of a new home for an ordinary item. |
| Aiko might part with something | Existing household protections, favorites, reserved items, the recoverable bin and its expiry have their own rules. A nonempty box is excluded from disposal. The shared keepsake box has its own note system. |

See the [room guide](../../docs/aiko-room.md),
[household actions](../../app/core/world/home_actions_mixin.py),
[box rules](../../app/core/world/apartment_objects.py),
[placements](../../app/core/world/apartment_placement.py) and
[organizer](../../app/core/world/home_belongings.py).

## What the probes showed

I used disposable seeded worlds, a fixed narrative clock and direct worker
or household actions. These probes test feasibility and recorded outcomes.
They do not measure how often Aiko would choose the actions.

- **A tidy can record work that never happened.** I put a nonportable
  decoration whose home was the shelf on the desk. It was the only stray.
  Forcing `tidy_desk` reported success and journalled “put a few things
  back where they belong from the desk”. The eight desk items and their
  positions were identical before and after. Adding a portable pin as a
  control returned just the pin to the shelf with the same plural summary.
  [Candidate generation](../../app/core/world/idle_activity_candidates_mixin.py)
  tests location, [restoration](../../app/core/world/world_carry_mixin.py)
  checks portability later and the [worker](../../app/core/world/idle_activity_worker.py)
  broadcasts restored rows without requiring a movement receipt.
- **Choosing a box and its contents is awkward.** In a desk fixture a
  shelf pin was ineligible until picked up. Five valid item choices then
  competed for one `put_in_box` example. The [model menu](../../app/core/world/idle_activity_composition_mixin.py)
  samples one action per family before its overall limit of 24. A choice
  missing from that sample tells us little about her taste.
- **Taking something out can silently change its home.** Retrieving the
  pin set its home to the box's spot even when she took it into her hands.
  Borrowing something briefly can therefore change where it returns later.
- **Reversals are possible.** Right after putting the pin away, taking it
  out was eligible. With room at the destination, organizer retrieval was
  also eligible immediately after storage. The existing twelve-hour pause
  covers opening and closing a box and arranging decorations. It doesn't
  cover these item moves. This establishes eligibility only.

## Implementation and replay

Use `python -m scripts.room_arrangement_replay --seed 419` with the installed
local `baytout3/qwen3.5-uncensored:9b` model. Each case uses a separate
fictional room and one planner call. A day intention gives direction
in paired cases. Free choices are separate. These checks cover choice
and persistence, without estimating everyday frequency.

### 1. Honest tidying

Seeds 419 and 829 returned only the clover pin in both mixed cases.
With only the immovable decoration, the menu omitted tidying and she
made tea or drew. With no intention she made a drink twice. The separate
executor replay matched the saved move and rejected a different destination.
Tests cover full, moved and already completed targets and journal behavior.

### 2. Trying a spot or making it home

The first version selected temporary placement even for a lasting change
on both seeds. After naming the two outcomes at the destination, seeds
419, 829 and 1381 placed the cushion at the window temporarily in all
three trial cases, changed its home in all three lasting cases and
stretched in all three unrelated controls. Reopening checked current
and home locations independently. Tests cover a subsequent desk tidy,
chat choice at the current spot, full destinations and stale tokens.

### 3. Choosing a box

With seeds 419, 829 and 1381 she brought the right pin over and
stopped with it in hand three times. With similar pins and tins she put
Gold leaf pin in Sky tin twice and made juice once. With the lid closed
she opened it twice and made juice once. No choice bypassed the lid.
Tests also cover a full box, changed lid, hand capacity, reopening,
private changes and retry.

### 4. Giving a recent move time

Across seeds 419, 829 and 1381 the pastels were always available
for retrieval one hour after storage. She made drinks in all three
open choices, stretched in all three break cases and retrieved the set
in all three drawing cases. Tests distinguish boxes, objects and
destinations and cover restart, expiry and immediate chat retrieval.

### 5. A familiar spot

With scripted past moves and fresh decisions (419, 829 and 1381)
she used the familiar window seat three times and a newly familiar
beanbag three times. With a full window seat she used the desk twice
and the beanbag once. With the window still available and a desk idea
she chose the desk twice and the window once. The normal inspect_item
tool gave the correct current location before and after reopening every
room. These checks cover tool output, without testing a spoken answer.
A separate scripted planner test builds the evidence through the worker
and verifies that accepting the hint adds no new evidence.

A final run of all 16 cases with seed 2309 passed the room checks.
She tried the desk despite the familiar window, retrieved the pastels
for drawing and chose to brush her teeth in the two-pin case.
The five changes are implemented. Ordinary use can show whether the
strict evidence filter leaves enough independent choices. Review
completed decisions and alternatives before inferring a habit.

## Original proposal

1. **Make tidying report the actual change.** Share one eligibility check
   between planning and execution. Revalidate exact item, source, destination,
   capacity, reservation and home at execution. Prefer the existing transactional
   household actions. Record which items actually moved and from where to where.
   If nothing moved, skip the success entry and intention credit. Exercise
   empty, immovable, single, mixed, full, moved-during-planning and retry cases.
2. **Give her a choice between borrowing and choosing a home.** Offer a
   small set of useful destinations for one eligible possession. A temporary
   move preserves its home. An explicit decision to keep it there updates the
   home and survives restart and later tidying. Try a cushion by the window
   for one afternoon versus keeping it there. Respect current scenes, shared
   activity, in-use tools, offers, loans, gifts and intentional placements.
   Leave permanent changes to the model or a deliberate user action.
3. **Let her choose what goes into which box.** Sample a small number of
   open boxes and a few compatible visible objects per box. Bind a choice to
   the existing action token. For a distant object, first bring it over.
   Recheck capacity, accessibility and whether she still wants to put it away.
   Let her stop between steps. Compare two pins with similar names, a full
   box, an unopened shared parcel and a private rearrangement while closed.
   A previous sighting is evidence of where it was, never a peek inside.
4. **Remember the arrangement without turning it into a chore.** Use recent
   successful moves by object and destination to soften immediate reversals
   in idle selection. Keep requested retrieval and a genuine new use available.
   A project left out for another day can remain where it is. Compare storing
   then retrieving for no new purpose with needing the item to draw.
5. **See if she develops habits of her own.** Only after multiple independent
   choices with real alternatives, offer the usual place as an option. Exclude
   automatic returns, random picks, sole destinations and user instructions
   from evidence of preference. Try the usual spot, a new favorite and an
   unavailable spot. Ask where the item is after a move and after a restart.

Use the existing planner, household executor, journal and 14-day decision
history. No new periodic model call, cleanliness score or scheduled reset.
Review actual alternatives, completed moves and subsequent use before
drawing conclusions about repetition or preference.
