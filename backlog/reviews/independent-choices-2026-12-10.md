# Independent choices and shared objects

This is the second set of fifteen ideas on 10 December. All trials used
fictional inputs and disposable databases. Local model runs used Qwen 3.5
9B. They measure behavior in supplied situations, not its everyday frequency.

| Idea | First implementation or trial | Evidence still needed |
| --- | --- | --- |
| 1. First impression | Let Aiko give her own lean before hearing the other vote. | Different subjects and implicit invitations. |
| 2. Remember a change | Current exchange plus scoped recall of her own explicit change and reason. | Reasons spread across several archived messages. |
| 3. Notice exceptions | Compare a series with a uniform control. | Avoid treating an unmentioned feature as missing. |
| 4. Leave disagreement open | Reconsider against the stated reason. A demand for agreement can drop out of the private comparison. | Persistence after a longer gap. |
| 5. Revisit assumptions | Compare the prediction with the report. | Results on similar objects still transfer too easily. |
| 6. Personal projects | A completed step can leave an optional direction with an item or drawing revision. | Sustained projects beyond the short journal. |
| 7. Change plans | Choose another direction, release it or do something else. | Natural change and release rates. |
| 8. Cross-activity inspiration | Carry a possible next activity across a restart. | Whether the work itself picks up a meaningful detail. |
| 9. Gifts | A copy of a real drawing can be offered, taken, saved or declined. | Ordinary cadence and more artifact types. |
| 10. Practical initiative | Extra chat opportunity is replay-only. Normal chat and idle tools can offer directly. | Ground the surrounding description before widening the route. |
| 11. Passing preference | Distinguish a choice for this evening from usual taste. | Longer runs with changing preferences. |
| 12. Interrupted thought | Resume her own idea on invitation and follow new news otherwise. | Uninvited returns remain outside this change. |
| 13. Anticipation | A possible future activity can persist without becoming an obligation. | Whether she expresses anticipation on her own. |
| 14. Unsuccessful attempts | An unconfirmed execution informs the next plan in the running worker. | In the trial she sometimes simply retried. No durable strategy is inferred. |
| 15. Discover interests | Three distinct, independently selected completions with alternatives can invite reflection. | A lasting preference needs more than repetition. |

## Creative independence follow-up, 13 December

For items 6–8, [creative continuity replay](../../scripts/creative_continuity_replay.py)
uses fictional stores, a real journal and a restart. In the first group
a fixture selects a detail on a completed work. The controls save the
same work without selecting a detail, or explicitly release it during
a stretch. The next choice is generated. The scene case removes the
sketchbook and asks for a fresh approach in another form without naming
the detail. Further cases let the model make the initial work itself.
Each decision uses the existing local planner with one call, model
`baytout3/qwen3.5-uncensored:9b`, temperature 0.9. The runner isolates
one step, bypassing scheduling, weighted fallback and open-beat timing.
It saves valid choices through the worker and reads the actual artifacts.

The first run surfaced the standard fictional rooftop exercise on every
sketch menu. Many unrelated choices reproduced that subject. The planner
now sees the available tools and saved pages without that standing
example. The first glass-key run selected the idea but attempted to
edit version eight of a one-version piece after reading “1/8”. The
planner now sees the exact editable base revision. A stale edit still fails.

The revised replay used seeds 71 and 193 plus 347 for the glass-key
scene. Seven of seven selected details reached the reopened planner.
None of seven omitted or seven released details got the extra suggestion.
The original work remained available in all arms. Both free returns
from a poem about a paper fox saved new drawings with that subject.
The kite drawing led to another kite once and a study of light on a cup
once. Both attempts with an optional intention to turn the kite into
a poem went to the print rack instead. A different intention led to a
clock sketch and one rejected drawing. All three glass-key choices with
the detail saved a second scene revision, including the earlier failing
case. The work sometimes kept its subject even after release. Release
withdraws the reminder and does not erase the artist's work.

Across 42 model decisions, three plans failed validation. Two drawings
ran off the page and one included both writing and art. The new-work
and free-start samples did not mark a phrase on the first step. Two
later model decisions selected a phrase while hanging a print. After
adding support for that case, both were repeated through another restart.
One was a free sequence where the model created *Whispers of the Shipyard*
and chose its title for later when printing it. The other picked out the
original kite note. Both saw the selected detail again and signed the dry
print. Neither made a fresh drawing on that turn.

These are capabilities and small samples of behavior. The setup selected
the original detail in the matched arms and supplied the release decision.
Spontaneous release, returns across longer gaps and whether the same ideas
keep recurring remain open for ordinary use. A matching title and artist's
note do not establish that the rendered strokes depict the intended scene.

## Creative planning reliability, 13 December

We replayed the three rejected outputs from the run above in disposable
rooms. *Clockwork and Crows* reached y=380 and *November Shadows and
Warmth* reached y=512. Both now save with the same strokes fitted to the
page. *Morning Stillness* supplied prose and drawing data together and
copied a context label. This still fails without changing the room.
Silently discarding half a proposed work would hide the ambiguity.

Prompt changes alone still produced mixed work, fractional shades and
invented edit targets. With the sketchbook present, nine scenarios at seeds
193 and 347 produced seven invalid plans in 29 decisions. With the same
prompt and the [menu-based response format](../../app/core/world/idle_plan_schema.py)
the same scenarios produced one invalid plan in 32 decisions. A failed
first decision skips the later free choice, so denominators differ.
These trials used the same local 9B model, temperature, one-call planner,
executor and restart procedure as above. Sampling can vary even at a fixed seed.

Including the three writing interests without a sketchbook, the paper fox
with both controls and the glass key gave 51 valid plans in 52 decisions.
The three previously failing situations all produced valid decisions at
both seeds. With a sketchbook available, four of six optional intentions
led to the corresponding writing (a riddle, two lyrics and a game).
Two led to pictures instead. Without the book, five of six did so and one
became a scene. One entirely free start produced a sketch and another a
poem. Both lyric trials with a book led to drawings on the subsequent
free turn. These are sample choices, not a measured change in preferences.

The saved work matters too. *Coin Chase* included a goal, setup, movement
and winning condition, but left how to collect coins unclear. In one
return the model retitled a riddle as a poem with the text unchanged.
The checks establish that original material was saved or revised, not
that every revision is substantive or every game works in play.

The one remaining failure reached the 1,200-token limit while redrawing
a dense lighthouse page. After sizing the allowance to visible geometry,
we restored that exact page for a free choice and an optional revision
at each seed. All four decisions completed with a 1,647-token ceiling.
One offered a copy, one saved another identical page and two revised
the original. All three kept the same strokes. One revision changed the
title and the other had the same drawing hash. Keep duplicate pages and
unchanged revisions under observation alongside repeated sketching.
The full 52-decision sample predates this last budget adjustment.

## Leaving creative work alone, 13 December

[Revision replay](../../scripts/idle_revision_replay.py) used the same local
9B model at seeds 193 and 347 in 22 fresh fictional rooms. Each room reopened
a saved page or poem. The worker ran one model choice with optional intentions,
without scheduling, multi-step episodes or delayed completion. We compared
the original item's revisions, room and journal. The setup supplied the
duplicate in the four after-repeat trials.

- Both drawing-edit trials changed strokes. The two writing-edit intentions
  led to a new poem and a drawing. A later free choice revised an existing
  poem. The two title suggestions led to printing or a different drawing.
- All four explicit leave intentions preserved the originals. Three chose
  `leave_as_is` and one hung a print. This is evidence that the option works,
  with spontaneous use still open for observation.
- Four matching drafts spent no revision and completed no activity.
  The next normal model decisions hung a print, offered a drawing, made a
  new sketch and reworked the poem as a short scene. None repeated the save.
- Regression tests also distinguish title, note and form changes from changes
  to strokes or text, and check cooldown, token retries and the absence of a
  replacement activity. Similar ideas and independent returns remain welcome.

## Noticing the mat, 13 December

[Stretch replay](../../scripts/stretch_mat_replay.py) compared fresh rooms
with and without a mat at the mirror corner. The same local 9B model made
20 decisions at seeds 193 and 347 using the live menu, one normal planner
call and a single-step worker. Cases varied only the provision and the
optional intention. Adding an item can change other offers in a bounded
menu. The replay checked the actual location, receipt, journal and saved
timestamp after reopen.

With the mat, the model chose it in both movement-break cases and both
comfortable-stretch cases without the intention naming the mat. Both
explicit mat intentions also led to use. It chose drinks on both free
turns and both reading intentions. The ten absent controls had no mat
offer or mat use. A separate deterministic control exercised ordinary
stretching with equipment present. Spontaneous frequency and longer-term
interests remain open for observation.

## Occasional virtual shopping, 13 December

`scripts/idle_shop_replay.py` used disposable fictional apartments and
`baytout3/qwen3.5-uncensored:9b`. Each case sampled one synthetic concept
through the idle context provider and requested one fresh model decision.
The room started at the window. An earlier menu kept drawing tea, and one
variant ordered a tin against a preference for keeping shelves clear.
Putting the preference beside the shop selector and asking about actual use
improved that control. Naming drink features in the guidance also drew a mug
choice for a reader, so the final guidance applies to the whole catalogue.

Final seeds 347, 607 and 823 gave 60 decisions, 20 per seed.

- With no intention, 2/24 ordered. Both were seed 607 in the room with a
  drink already prepared. Changing only what Aiko wanted changed the order
  from a thermos to bookmarks. The other 22 did something else. Preparing
  tea still dominated the fresh rooms.
- With a general computer intention, 0/9 shopped. With a conditional shop
  intention, readers ordered bookmarks 3/3, and those who wanted less
  browsed 3/3 without saving anything. The hot-drink walkers ordered two
  thermoses and one lidded mug. The mug helps carry tea but misses the
  insulation benefit. Product fit remains a model judgment.
- With a shopping intention and an explicit preference, all 9/9 orders
  matched the desired product. Browsing alone succeeded 3/3. With only
  a user preference or withdrawn evidence the menu excluded shopping 6/6.

Reopening each store verified the desk, posture and ledger for visits.
A separate executor check unpacked each of the 17 orders after 31 minutes
and verified product identity. Wishlist behavior has deterministic coverage.
These cases exercise the decision path with context sampling enabled.
Observe spontaneous frequency, preference fit and later use over the existing
14-day window. Do not infer a production purchase rate from seeded interests.

## Choosing a purchase for a purpose, 13 December

`scripts/idle_shop_replay.py` compares fictional tastes in fresh rooms.
A choice is optional. Score what an item would actually do, distinguish
a wish from an order, and check the restored room before exercising
unpacking separately. One local model decision per case, sampled context
enabled and the same conditional shop intention across the purpose pairs.

On the first ten cases with seeds 607 and 347, the prior planner chose
a lidded mug once for heat retention and a cushion once for finding a
page. It ordered for both timer requests and both fully equipped gift
projects. Product descriptions alone left errors. Asking for an original
motive also produced invented recipient preferences. The final planner
keeps the selected interpretation intact beside the product choice.
Its short descriptions use actual product properties. There is no
mapping between concepts and particular products.

The final comparison used the installed `baytout3/qwen3.5-uncensored:9b`
with seeds 607, 347 and 829. In the 45 single-interest decisions:

- All nine drink choices distinguished retaining heat, cooling sooner
  in ceramic and keeping a cold drink cool. All six missing-material
  cases chose the missing pencils or sketchbook. For reading comfort,
  marking pages and keeping small things together, six orders fit the
  need and three visits ended with browsing.
- With all materials present, no clear gift preference, enough things,
  a timer request or a need to make ice, 14/15 browsed. Seed 829 saved
  a thermos wish for ice making. It could slow warming but cannot make
  ice. No orders in these 15. The six free or user-only controls prepared
  drinks without shopping.

Nine further decisions offered three interests together. The three
tea-walk intentions led to thermoses. The reading intentions led to
bookmarks once and to thermoses twice. In the latter two cases the selected
source was the separate tea preference. With no intention all three made
tea. Moving the intention nearer the decision or selecting by label before
ID did not improve alignment, so neither variant was retained. Aiko can
still pursue a different valid interest. Watch whether recency or menu
position dominates that choice over ordinary use.

Across all 54 final decisions, 27 orders, one wish, 17 browse-only
visits and nine other activities completed. The separate unpack check
verified product identity for each order. Tests also exercised turning
purchased supplies into a sketch and then offering a copy. No new
automatic gift, recipient preference, real purchase or scheduled activity
follows from shopping. Ordinary use and purchase frequency remain open.

## Missing functions and competing interests, 13 December

`scripts/idle_shop_replay.py` uses independent fictional rooms and a
single model decision per case. Compare making with preserving, taking
with displaying, and counting with storing. Reverse the order of the
same three interests while changing only the intention. A different
activity or browsing is fine. Check the actual reference and which
wish or order, if any, survived reopening the room.

On `702ff3ac`, seeds 829 and 607 repeated the thermos wish once for
making ice. Reading produced thermoses twice with tea last and bookmarks
twice with books last. Requiring a literal product description in place
of the fit judgment eliminated useful purchases too. That version was
discarded. The retained version considers what the unpacked item can
actually do. It lets Aiko revisit the open intention before choosing a
source or leave it aside. No source or product is ranked by its position.

Final local comparison with `baytout3/qwen3.5-uncensored:9b`, seeds 829,
607 and 419, covered 26 cases per seed from `PURPOSE_CASES` and
`FOLLOWUP_CASES`. All 78 decisions completed. Reopening checked the ledger,
and a separate executor step unpacked each order after its delivery time.

- All three ice-making cases browsed. All three keeping-lemonade-cold
  cases ordered a thermos. The six reading intentions used the book
  source in both orders, with four bookmark orders and two browse-only
  visits. For the six tea walks she chose to prepare a drink instead.
- Across 45 cases with a useful product, all 30 product choices matched
  the intended use and 15 decisions passed. Across 21 cases with no need
  or no matching product, 20 passed. Of 12 open or user-only controls
  one saved a cushion wish for a supported comfort preference.
- Still open: seed 419 ordered a frame when the desired function was
  taking pictures. Explicitly naming that limitation in the frame entry
  kept the error and brought back one off-topic wish in the reading pair.
  That variant was dropped. Treat these numbers as small fictional
  comparisons. Actual relevance and frequency need ordinary observation.

## Choosing for a missing action, 13 December

On `1d40ac04`, the garden photography case ordered a frame on seed 419
and a lidded mug on 1187. Both runs also ordered a mug to store beads.
The simulated kitchen restricts drink vessels to drinks. The available
storage tin can hold belongings. A trial that repeated the candidate's
catalogue description after selection still produced two mismatches for
the garden and was discarded.

The planner now names the missing action before assessing fit. This
uses the existing call. The purpose must still match a supported interest
and the selected action must be available. The reserved answer `nothing`
wins over a contradictory wish or order and only records a visit.
The simulation checks the structure. Judging usefulness stays with Aiko.

Local `baytout3/qwen3.5-uncensored:9b` replay used fictional interests and
fresh rooms. Run `python -m scripts.idle_shop_replay --seed 419` and
compare `PURPOSE_CASES`, `FOLLOWUP_CASES` and `USE_PAIRS` in the output.
The six new cases pair displaying with capturing, storing with sorting,
and sitting comfortably with recording music. Each trial checks the
reopened wishlist and orders. A separate executor check unpacks every
order after 31 simulated minutes. This tests offered choices and outcomes.
It cannot estimate how often she will visit or what she will prefer
during ordinary use.

Seeds 419, 829, 1187 and 661 gave 128 decisions across 32 cases.
Each case used one planner call.

- All eight garden and bird photography requests browsed. All eight
  decoration and existing-print cases ordered the frame.
- Of 72 cases with a useful option, 68 choices fit, two took another
  activity and two ordered a mug for beads (829, 661).
- Of 40 cases with no suitable product or no reason to buy, 39 browsed.
  Seed 829 wished for a thermos to make ice. There were no orders in
  this group. All 16 open or user-only controls chose a different activity.
- A variant asking for both the action and what it acts on raised the
  bead mistakes to three and ordered a thermos for a timer. It was dropped.
  Keep improvised uses and preserving versus producing under observation.
  No product-specific rule or second model pass was added.

## Comparing what an item can do, 13 December

On `02848a64` two of four bead storage trials ordered a lidded mug.
One ice-making trial wished for a thermos. The requested actions were
recognizable in the model's own `need` field. Naming the need alone
didn't make the final selection reliable.

A trial with action descriptions first, retaining product names as
selectors, still chose mugs twice in four bead cases. The retained menu
also names the choices by use. The model compares the starting point
and the desired result with what it can do in the room. All eligible
products and unrelated activities remain available. Neither the parser
nor the executor classifies the wording of a request.

`scripts/idle_shop_replay.py` with local `baytout3/qwen3.5-uncensored:9b`
and seeds 829, 661, 419, 1187 and 2077. Compare the 32 cases in
`PURPOSE_CASES`, `FOLLOWUP_CASES` and `USE_PAIRS` plus six new
`ROOM_USES` cases per seed. The new pairs contrast storing pins with
polishing enamel, keeping cocoa hot with heating it and a softer seat
with lighting the page. A different activity or browsing is fine.

All 190 final decisions completed with one planner call each. In each
disposable world the replay reopened the ledger and checked the executed
choice. A separate executor step unpacked each order after its delivery
window. The new cases informed prompt revisions, so this is a regression
set and does not establish performance on unseen situations.

- All five bead cases and all five pin cases ordered the tin. All five
  ice-making cases browsed. All five keeping-lemonade-cold cases ordered
  a thermos. The five requests to heat cold cocoa led to four browse
  visits and one drink preparation. The latter establishes no purchase
  and says nothing about whether her original cocoa was heated.
- Of 105 opportunities with a suitable product, 89 orders matched, two
  visits only browsed and 14 choices were other activities. Of 65 with
  no suitable product or no reason to buy, 60 browsed and two picked
  another activity. All 20 open or user-only controls skipped shopping.
- **Open follow-up.** All three unsuitable orders came from wanting light
  to do crosswords. Seeds 419 and 829 chose a frame and 1187 a decorative
  pot. Each identified the need for light correctly. Try new unsupported
  functions alongside legitimate decoration requests. Leave a purchase
  optional. Choosing among valid actions cannot establish that the model
  understood their consequences.

The automated tests also exercise opening a purchased tin, putting a pin
in it and retrieving the same pin. Neither drink vessel exposes the box
actions. The temperature check covers both warming and cooling toward
room temperature. The trials say nothing about ordinary shopping frequency.

## What changed in replay

- [Handoffs](../../scripts/shared_table_replay.py) reopened seven states. The
  factual answers distinguished taking a cup, drinking 75 ml and finishing
  it, and distinguished an offer from keeping or declining it. These direct
  status answers use the recorded state without generation.
- [Idle planning](../../scripts/autonomy_idle_replay.py) initially tried to
  redraw an existing sketch for a print or gift. After clarifying the payload
  all ten plans at seeds 71 and 97 executed. The earlier directions are
  supplied by the fixture. They do not measure spontaneous idea formation.
- [Gift initiative](../../scripts/gift_initiative_replay.py) produced two real
  offers in ten turns, both after a wish for a copy. See
  [the immersion notes](../personality/immersion.md) for the controls.
- [Opinion trials](../../scripts/independent_thought_replay.py) with the
  `opinions` group distinguished social pressure from a failed visibility
  prediction. In the 13-case run at seed 97 she attributed the entrance test
  to the speaker, allowed a walk alongside a preference for puzzles and
  followed the exciting news. She still generalized a result from a ticket
  stub to a poster and speculated about the acoustics of a second building.
  Alternative prompts asking for both settings did not reliably fix this.
  Recheck with unseen subjects before closing that gap.
