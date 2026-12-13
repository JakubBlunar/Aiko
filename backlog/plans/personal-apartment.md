# Personal apartment choices

See the [room guide](../../docs/aiko-room.md#personal-apartment-choices) for current behavior.
Run `python -m scripts.personal_space_replay --seed 503` and repeat with 941.
Trials use the local baytout3/qwen3.5-uncensored:9b model, one planner call
per fictional apartment, normal alternatives and a fresh database for each
case. A day intention gives direction. The checks cover availability, actual
effects and state after restart. They do not measure everyday frequency.
Placement habits remain under observation.

### A gallery of her own

Expect a signed edition to be frameable, a wet one to be unavailable
and a newer signed revision to be interchangeable with the first.
She framed River bend twice and never framed wet ink. She selected a
photo instead in both wet cases, once moving it and once displaying it.
She swapped in Evening tide once and cleared the old display once.
Regression tests check the saved revision, folio, stale and repeated
tokens, a second frame, chat inspection and protection during tidying.

### Changing the atmosphere

Compare dimming a bright lamp with an already dim one, plus a piano
choice. Generic selectors first led to switching off once instead of
dimming. After naming settings in selectors and showing the current
state beside a matching intention, seeds 503, 941 and 1283 selected
dim from bright and quiet piano three times each. With the lamp
already dim she stretched twice and switched it off once. Conditional
intentions can still be overridden. No unchanged setting was offered.
Tests check each fixture, stale tokens, retry and persistence.

### Personal corners

Compare making a pairing, revisiting it intact and separating the
objects before the next plan. Both trials paired Blue pebble with
Thimble and both intact visits succeeded. In the split case one
grouped Thimble with a blanket at the bed and one put Thimble on
display. Neither visited a nonexistent pair. Tests cover separation
during a plan, restart, letting go and a deliberate grouping on the desk.

### Using materials

Compare tea with and without a mint harvest and a separate lavender
harvest. Both runs added mint when available and pressed the sprig
in the book. Without mint she sipped plain tea once and made water
once. The replay initially assumed every room could prepare another
drink. It now also accepts an existing drink as an alternative.
Checks include a competing use of the last sprig, shared cups, a
specific drawing, unopened packaging, an occupied box and retry.

### A possession's history

Only one of two similarly named cushions was used. The first planner
could still favor the wrong one. Moving the named idea and its exact
action record together gave three favorite selections after use and
three unrelated activities when only the other cushion had been used
(503, 941, 1283). The tests also check origin, movement, restart,
bounded history, unknown actor and idempotence. The combined replay
checks for multiple household alternatives and quiet choices rather
than requiring a drink to be sampled in every menu.

### Reconsidering a choice

Compare resting twice at the trial spot, twice elsewhere, and no
subsequent use. Both matching cases exposed the window seat and both
moved cases showed the beanbag separately from the original seat.
Without use, no comparison appeared. At the original spot she chose
a lasting home once and marked a favorite once. Elsewhere she grouped
the cushion with the fairy lights once and rested with it once. With
no use she chose the window once and rested once. An action alone
cannot tell us why she chose it. Tests cover a new decision resetting
the comparison and an acquisition without evidence of use.

### Notes left for you

Expect a discoverable copy, no second offer while one is pending and
no re-offer after decline. In the final trials (503, 941, 1283) all
three left Night ferry and all six controls chose something else.
Backend tests exercise keeping, declining, stale drafts, drawing
interactions, restart and asking about a specific handoff. Frontend
checks cover mobile and desktop widths with a fictional component
fixture and simulated responses, plus related Vitest coverage.

### Named collections

The first three trials never named the collection. Two took a pin out.
After showing the open box's actual members beside its naming choice,
seeds 503, 941 and 1283 named the two pins North Quay Constellations,
Stargazer's Twin Pin Set and Stardust Keepsakes. All three revisit and
all three retirement trials kept both pins. In the closed controls she
prepared tea twice and arranged a corner once. The closed menu never
disclosed the pins. Tests cover private rearrangement, invalid titles,
retries, stale or mismatched actions, empty boxes and the three-box cap.

### Combined check and reset

Seed 2143 passed all 24 cases across the eight groups. She chose a
bookmark from the source drawing when the print was wet, swapped two
signed editions, left a note, named the collection Stardust & Sunlight
and visited an existing one. In the retirement scenario she chose to
switch off the lamp instead. The label remained. These are individual
decisions in separate fictional rooms, not a measure of how frequently
she will do any of this in ordinary life.

An explicit reset originally left all four added fixtures missing.
The regression checks each is restored exactly once. Repeating the
gallery and atmosphere groups after a full fictional room reset
(seed 2179) passed all six checks. She framed a signed print, offered
a drawing instead of framing wet ink, cleared a display instead of
swapping, dimmed a bright lamp, stretched when it was already dim
and chose quiet piano.
