# How Aiko spends time while you're away

Aiko can pick up a book, work on a drawing, make tea, tend the garden or
simply rest while the app is running and the conversation is quiet. You may
notice a new page in her sketchbook long before she mentions it. You can
open the book, ask about it or carry on with something else.

When planning, Aiko can say she enjoys doing an activity for its own sake.
That can support a taste after three separate days of freely choosing and
completing it with alternatives available. The taste pass checks the last
64 pursuit notes and their execution records. A reminder, an intention,
a practical errand or simply repeating an activity doesn't establish enjoyment.
Aiko can still choose any of those activities, or change her mind later.

For example, Aiko might save a sketch and pick out a phrase in its title
that she likes. On another visit she could use it in a poem, print a copy
of the drawing, or ignore it and stretch. If she does print it, the paper
can dry while she's doing something else. Signing it or offering it to you
takes a separate action. An offer leaves the decision to take it with you.

- [When an activity can start](#when-an-activity-can-start)
- [How she chooses](#how-she-chooses)
- [What survives and what you hear](#what-survives-and-what-you-hear)
- [Writing and revision](#work-she-can-actually-make-and-revisit)
- [Continuity and interruptions](#a-life-with-continuity-and-room-to-wander)
- [Garden visits](#access-to-her-own-garden)
- [Hobbies and research](#hobbies-and-research)
- [Apartment choices](#apartment-choices)

## When an activity can start

The [idle scheduler](idle-workers.md) shares time between activities,
memory work and other workers. The away activity worker handles choices
in the room. Sleep, plant growth, garden visits, hobby research and
housekeeping have their own rules. Turning off `agent.away_activities_enabled`
disables the room activity worker and its return cue. Other workers can
still run.

| Default | What it controls |
| --- | --- |
| 30 seconds | Scheduler wake interval. A wake can pass without an activity or a model call. |
| 20 seconds of quiet | Initial idle threshold. An active voice session or a turn in progress can keep the scheduler waiting. |
| 20 minutes | Away worker scheduling interval. Readiness, demand and available compute affect when it runs. |
| 30 minutes | Protection after deliberate placement, so an autonomous move won't immediately undo it. |
| 90 minutes | Normal cooldown between away activities. A pending bath routine has its own timing. |
| 4 hours away | Minimum gap for the ordinary conversation cue about a journal entry. She can do things much earlier. |

These are bundled defaults. The interval, cooldown and return gap are
`memory.away_activities_interval_seconds`, `memory.away_activities_cooldown_seconds`
and `memory.away_activities_min_gap_hours`. Changing the return gap affects
what can surface in chat, without speeding up her day.

Sleep, a shared activity in conversation or a garden visit can hold up
a new choice. An unfinished activity gets attention first. The worker
checks the scene and available items again after planning, so a move or
edit during a slow decision can invalidate the plan.

## How she chooses

1. **Look around.** The worker builds a menu from the current scene,
   carried items and actions the household can actually perform. A book
   needs text to read. A tidy desk doesn't need tidying. A ready household
   follow-up can take precedence over a fresh choice.
2. **Consider a direction.** On the first opportunity of a local day
   she can get an intention from a room need, an interest, a hobby or an
   ordinary activity. It can remain unfinished and expires with the day.
   A separate, optional sample of context can bring in recent conversation,
   memories, concepts and research. She can follow an unrelated idea.
3. **Choose a step.** With a model available, the default chance of trying
   the model planner is 50%. It can propose original work or choose a
   household action. Otherwise a weighted draw picks from available
   activities. The draw also covers failed or invalid model plans.
   A deliberate choice to leave a draft alone ends the opportunity.
4. **Check the result.** The room executes the chosen step. A receipt
   records what actually changed. Wanting to give someone a drawing,
   saving it and handing over a copy are different outcomes.

The context sample has its own default 50% chance and a budget of up to
900 tokens. It is independent of the planner choice. Both routes can
consider recent activity. They look back at up to six completed steps
in 24 hours, including Aiko's household actions during chat.
The draw also considers the time of day, mood and open intention.
A cup she made while talking can influence her next quiet afternoon.
She can still make another one or keep sketching if she wants.

## What survives and what you hear

| Where to look | What it tells you |
| --- | --- |
| [World](aiko-room.md) | The actual state of the room, including books, drinks, parcels, drawing pages and saved writing. These have their own lifetimes. |
| Activity journal | The last eight entries by default. It carries recent experiences, interruptions and optional ideas for later. Older work can still exist in the room. |
| Settings → World → Idle life | A 72-hour view by default, with 14 days of diagnostic history. Expand a run to see options, the selection route, rejected plans and completed steps. |
| Conversation | On a qualifying return the newest unseen journal entry can compete with other things Aiko might bring up. She can leave it unspoken. |

An offer in the journal history doesn't prove Aiko said it aloud. If
you're curious about a specific object, check the object or its saved
revisions. To understand repeats, compare a few
[decision histories](idle-workers.md#idle-life-behavioral-history).

For example, if she sketched twice, open the second decision. Did
`recent_steps` include the first sketch? What alternatives did
`model_options` offer? Did she choose it herself or did the worker fall
back to a weighted draw? A run of sketches alone can't establish a lasting
preference. Review flags such as repeated reheating help you find sequences
worth checking. They never force a change. Gaps in the recorded history
leave that stretch of time unknown.

## Activities in detail

### Work she can actually make and revisit

Aiko can write an original poem, short fictional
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

When writing, drawing or shopping is available, the Ollama planner builds its response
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

The journal records the title and revision from the save receipt.
Fiction stays in the work, outside autobiographical
memory. A pursuit note can record the act of saving a revision with its receipt.
`inspect_item` opens the latest or an exact revision with bounded text paging;
the World tab has a reader and revision selector. Ambient item lists omit the
full revision archive. Inspection marks text whose saved hash no longer matches.
Writing does not add a subject-specific offer to the legacy idle-seed ring;
future proactive offers must use the cue pool and its consumption tracking.

[Sketchbooks](aiko-room.md#editable-sketchbooks) have a separate page and
revision history. Offering a drawing as a gift uses a copy, so the original
stays in her sketchbook.

### An optional writing exercise

While saving an original, Aiko can choose to practise ending on an image.
The worker can revisit this aim with a revision or a separate new work. It
records the source revision and the exact passage the writer picked. Asked
about practice, Aiko can quote the original and later endings and distinguish
an image left at the end from one followed by explanation. The comparison
requires matching saved text and Aiko's authorship. Ordinary requests for
a new scene can use the aim too. The user's requested ending takes priority.

### A life with continuity and room to wander

She can wander or imagine an outing without leaving the simulated world.
Resting keeps her awake. The sleep lifecycle manages actual sleep.

On her first activity or after at least three hours since the previous
one, an eligible step has a 35% default chance to start a sequence of
up to three related steps. A single activity can instead stay open
(30% by default). Sequences, outings and household actions are excluded
from that second draw.

In turn-based chat, coming back while she's occupied can give Aiko a
chance to react to the interruption. This takes precedence over a recap
of completed activity and marks the open step as interrupted. Live
presence skips this return cue.

An open activity keeps receipts for completed steps. Waiting earns no
additional chapters, research or creative revisions. After a pause, it
takes a new action to make progress. If writing the journal fails, the
worker keeps the activity for recovery without repeating the world action.
Movable reading material follows her to the chosen spot. Watering and tea
use the item's actual location.

The garden worker closes a watering or harvesting intention when it completes
that action on the original plant. New intentions record its item ID. An older
intention can match by its wording when that identifies a single plant.
Hobby intentions require a newly saved research finding. Finishing a book
requires the actual final supplied passage. Room maintenance can refill
an empty pot, replenish low cookies and consolidate food. Reading and
drinking require explicit activities.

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
authored destination. After the visit she settles in her home scene.
A later deliberate placement cancels automatic return.

Outdoor relaxation no longer invents refreshments, books or weather findings.
Plant promotion works on a detached proposal, so failed persistence leaves the
live mirror unchanged. Passive growth remains independent of Aiko's location
and may continue during sleep.

### Hobbies and research

A longer project can give Aiko a question she wants to explore. The
[research workers](idle-workers.md#research-grounding) can look up a
public question after the privacy check, or reuse a current answer.
Private reflections and questions meant for you stay local. The project
advances on a relevant saved finding with evidence from search excerpts.
A failed search or time spent waiting earns no progress.

A finding can give her something to share without waiting for a long
absence. At a milestone, a [diary entry](diary-journal.md) can link to
the saved finding separately from the short activity journal. A project
can end after seven days without progress. A late finding is considered
before closing it.

## Apartment choices

### Shopping at her desk

When the sampled context contains an active, supported taste, pursuit,
aspiration or value of Aiko's own, the planner can offer one optional
`home_shop` choice at her computer. She sees available products together
and can ignore them. When several interests compete and a day intention
is still open, the visit starts with `focus`. Aiko can keep the intention
in view or choose null to change direction. Both paths leave every
admitted interest available. This choice neither completes an intention
nor creates a new one. She selects one reference in `inspired_by`.
Before wishing or ordering, she revisits the selected concept in
`purpose` and names the missing action in `need` (up to 100 characters).
She then judges `fit` and chooses from the available options. The menu
shows what she can do with each item and names the choices by use.
She starts from `no_match` and can choose `useful` when a listed action
can get her from the starting point to the result she wants. A lidded
cup can cover a drink. A tin can hold small objects and let her
take them back out. Insulation can keep an already cold drink cold for
longer. Making ice would require a different capability.

These names only apply to the planner's current menu. Each wish or order
still points to a specific available product and its original action
token. The room rechecks that token at execution. The planner can pick
another interest, browse without saving anything or skip the shop.

The planner checks that the purpose matches the selected source, the need
is present and bounded, and the fit is `useful` before allowing a wish or
order. An explicit `nothing` in the need field turns a conflicting product
choice into a browse. These checks also apply to plain JSON. The need
stays in the decision and never becomes a new motive in her journal or
household ledger. The model still judges whether a product actually fits.

Aiko considers what would help and whom it would help, including a possible
gift project. She pictures using the unpacked item and checks whether
the listed feature does the job she wants done. Preserving or displaying
something presupposes it already exists. If the necessary function is
missing, she can browse or move on without even adding a wish.
The existing planner does this in one call. Visits are optional and
wishes never become orders automatically. The weighted fallback cannot shop, cancel
orders or discard shop purchases. It can still unpack a delivered parcel.
[Household limits](aiko-room.md#virtual-shopping-storage-and-the-bin) apply
again when the action runs.

An idle visit is virtual and uses no money or external shop. Even a
browse starts a 24-hour break. Any order starts a seven-day break from
idle shopping. An outstanding parcel or three retained shop items also
pause visits. A parcel takes 30 minutes to arrive and can wait unopened.

### Returning to an idea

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

### Movement, prints and household choices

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
and other activities. She can prepare a [drink to share](aiko-room.md#household-drinks-and-shared-actions).
Taking it, drinking it and leaving it untouched have different effects.
She can also explore [boxes and seasonal decorations](aiko-room.md#boxes-gifts-and-christmas-decorations).
A sealed parcel can wait. A box just opened or closed
and a decoration just arranged receive a twelve-hour break from idle reversal.
Conversation can still use the household actions immediately. Opening a box
adds its observed contents to the completed activity summary.

Aiko can [try a spot or choose a home](aiko-room.md#where-things-belong)
and bring a possession over to a box before deciding whether to put it
inside. The planner can notice a recent move or remember a place she
has chosen independently on different days. Either way, she can leave
things as they are or try a different arrangement.

Aiko can set out pencils beside a sketchbook for another day and mark a
passage she has read. A recent bookmark can surface on a book-related turn
or an invitation to share. After seven days, mentioning the title still finds
it. The excerpt is verified against the book before it reaches a conversation.
She can follow a different subject or leave the bookmark private.
