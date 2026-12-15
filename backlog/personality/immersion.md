# Immersion and shared activities

Reviewed 24 Oct 2026 against checkout 8c666cf. Only unfinished implementation, explicit validation
and deferred decisions are listed below. Existing tests were inspected, not rerun; source inspection
is not live/model/device verification. Completed slices and superseded proposals are in [the shipped
audit](shipped/audit-2026-10-24.md).

Immersion H numbers are distinct from health-audit H numbers. Use the existing models, speech owner
and shared TTS/ownership contract. Start user-invoked; pause/cancel/deletion and source authority
are part of each activity. More talking, time spent or inferred attachment are not success measures.

## H2. Calendar / time context block

**Status: Partial.**

**Implemented / available:** Circadian/routine context and K12's opt-in one-off calendar/anticipation exist.

**Remaining:** Add holiday proximity and explicit user-birthday anticipation through existing
owners; do not build a second calendar or circadian clock.

[Implemented slice](shipped/audit-2026-10-24.md#immersion-h2).

**Source check:** [session_controller.py](../../app/core/session/session_controller.py),
[prompt_assembler.py](../../app/core/session/prompt_assembler.py),
[user_profile.py](../../app/core/infra/user_profile.py).

## H7. Listen while speaking — soften the half-duplex turn lock

**Status: Partial.**

**Implemented / available:** Overlap mic ring, energy barge-in, client playback_drained and
default-on interruption exist.

**Remaining:** H7c full duplex/software AEC and actual microphone/playback validation remain.
Coordinate P24; the overlap ring is not full duplex.

[Implemented slice](shipped/audit-2026-10-24.md#immersion-h7).

**Source check:** [live_session.py](../../app/core/session/live_session.py),
[AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts),
[client_mic_source.py](../../app/audio/client_mic_source.py).

## H12. Aiko-initiated intentional gifts — she leaves you something

**Status: Implemented for saved drawings. Ordinary frequency still needs observation.**

The [shared table](../../app/core/world/shared_table.py) can offer a copy of a
real drawing from chat or idle life. You can take it or decline. The source
stays hers, the copy survives revisions, and only one gift can be pending.
The same exchange lets you take, sip, finish and return a prepared drink.

Check whether distinct drawings get offered too often in ordinary use.
An isolated replay establishes the mechanics, not the natural cadence.

**Source check:** [world_store.py](../../app/core/world/world_store.py),
[idle_activity_worker.py](../../app/core/world/idle_activity_worker.py),
[PersonaActionBanner.tsx](../../web/src/features/persona/PersonaActionBanner.tsx).

## H23. Avatar shared-moment snapshot — she sends you a "selfie"

**Status: Open implementation.**

**Implemented / available:** Live2D expressions/outfits render on canvas.

**Remaining:** Implement deliberate source-linked avatar snapshots, file lifecycle and user-visible
sending; do not claim unseen or generated real-world photos.

**Source check:** [Live2DAvatar.tsx](../../web/src/features/avatar/Live2DAvatar.tsx),
[response_text_service.py](../../app/core/services/response_text_service.py),
[store.ts](../../web/src/store.ts).

## H24. Occasion- / season-aware outfits

**Status: Open implementation.**

**Implemented / available:** Outfit controls and day/weather/world context exist.

**Remaining:** Add explicit occasion/season mapping with user override, ownership and no repeated
changes; do not confuse existing sleep/weather changes with occasion-aware selection.

**Source check:** [OutfitChannel.ts](../../web/src/live2d/channels/OutfitChannel.ts),
[avatar_profile.py](../../app/core/persona/avatar_profile.py).

## H27. Co-presence mode — in the room, not in conversation

**Status: Partial.**

**Implemented / available:** Two-axis Live posture, quiet/unprompted controls, nonverbal presence
and idle-life behavior are implemented.

**Remaining:** Evaluate coherent quiet co-presence and add explicit joined-activity state via IM1;
optional ambience is IM8. Live availability/delivery gaps stay L20/L24, not a second controller.

[Implemented slice](shipped/audit-2026-10-24.md#immersion-h27).

**Source check:** [session_controller.py](../../app/core/session/session_controller.py).

## IM1. Shared quiet sessions

**Status: Open implementation.**

**Implemented / available:** Live quiet posture and presence runtime exist.

**Remaining:** Implement explicit start/pause/resume/leave/checkpoint state with zero inference
during silence, restart-as-paused and no invented work or attendance reward.

**Source check:** [LiveModeToggle.tsx](../../web/src/features/chat/LiveModeToggle.tsx),
[frame.py](../../app/core/live/frame.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** A 30-minute silent session produces zero new model calls and
zero unsolicited messages. Pause survives reconnect; explicit leave suppresses
later activity offers; a return resumes the right label without inventing
progress. Reuse [Live mode](live-mode.md), the existing
[presence/activity model](../../docs/presence-and-activity.md) and its frontend state.

</details>

## IM2. Point at the same thing

**Status: Open implementation.**

**Implemented / available:** Message/image/document attachment and source lookup paths exist.

**Remaining:** Attach one explicit text selection with source/revision/range, removable preview,
bounded context and server-side scope/deletion/revision validation.

**Source check:** [prompt_assembler.py](../../app/core/session/prompt_assembler.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** With two similar passages visible, the reply addresses only
the selected passage; an edited/deleted/cross-user source fails closed; removing
the selection removes its prompt content. Start at the chat/attachment path
and [prompt assembler](../../app/core/session/prompt_assembler.py). This is an
explicit alternative to passive [C6 perception](proactive.md), not more desktop
collection.

</details>

## IM3. A shared reading place

**Status: Open implementation.**

**Implemented / available:** K62 persists explicit media progress; supplied-text/room reading and
library grounding now exist.

**Remaining:** Build a shared-reader UI and permitted-prefix retrieval with IM2 selection, rewind
invalidation and actual-route spoiler contrasts. Grounded idle reading alone is not shared reading.

**Source check:**
[idle_activity_candidates_mixin.py](../../app/core/world/idle_activity_candidates_mixin.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Resume at the saved boundary after restart; rewinding removes
later context. Test a synthetic story with a withheld ending on the actual
route, including leading questions that invite spoilers. Retrieval guards
cannot erase pretrained knowledge: if known-title spoiler tests fail, keep
the pilot limited to supplied unfamiliar texts instead of promising universal
spoiler safety. Owner: [K62](patterns.md#k62-co-experience-companion--follow-a-showalbumbook-with-the-user)
and the existing document path; this item scopes its open media UI/retrieval.

</details>

## IM4. Aiko can show what she made

**13 December, revisiting a saved drawing.** The original tool gate
missed “your sketchbook” in eight fictional turns at 71 and 193. No
inspection took place, even when the answer implied a comparison.
With the gate open, `scripts/sketch_history_replay.py` compared ordinary
turns after reopening four independent stores per arm at 71, 193 and
509 on local baytout3/qwen3.5-uncensored:9b. Both arms had the same
tool schema and saved strokes. With comparison evidence withheld, the
model tried 23 inspections across 12 turns, including one failed lookup.
It invented an earlier version at least once. With evidence, all 12
turns used one successful inspection each. All distinguished adding a
stroke, changing a line, renaming the work or having no predecessor.
No saved drawings changed. The fictional rooftop prompt had leaked into
descriptions in earlier trials and is now omitted from saved-page reads.

**Open follow-up.** Eleven of those 12 answers began with “You're right”
even though the speaker was asking a question. One answer had broken
punctuation. Check varied everyday invitations across tools and subjects,
including actual corrections. Preserve factual comparisons and avoid
inventing agreement, artistic intent or ownership. This replay used
one enabled inspection tool and repeated question wording. Full tool
selection, larger drawings and ordinary-use discussion remain open.

**13 December, second overnight replay.** Only the executor needs the page identity and
hash. One intermediate revision returned just the added line. With full
page guidance, the sketch and continue cases of `idle_recency_replay`
at 71, 193 and 347 retained the first three points and added a second
stroke on all three requested revisions. Two unprompted controls hung a
print and one started a fresh sketch. Tests check the original revision
by number after saving. This checks stored content, not visual quality.

**Status: Partial.**

**Implemented / available:** Saved research evidence, hobby progression from stored results,
read_diary and Diary source inspection now exist; named activity is no longer the only foundation.

2026-11-06: [saved original writing](../../docs/idle-life-quality-improvements.md) adds actual poems,
fictional scenes, character sketches and wordplay, retained revisions, stale-edit protection,
exact-revision `inspect_item` reads and a World-tab reader. Writing is optional and uses the
existing away-activity model choice; it does not turn fiction into autobiographical facts.
Restart and ordinary-use variety/surfacing checks remain pending.

**Remaining:** Generalize beyond completed short writing to draft/ready/failed artifacts,
cancellation preservation and explicit cross-session comparison. Validate ordinary-use exact-revision
discussion. Research notes and the short-writing slice are not the full creation contract.

[Implemented slice](shipped/audit-2026-10-24.md#immersion-im4).

**Source check:** [pursuit_research.py](../../app/core/proactive/pursuit_research.py),
[diary.py](../../app/llm/tools/diary.py),
[test_pursuit_research.py](../../tests/test_pursuit_research.py),
[test_read_diary_tool.py](../../tests/test_read_diary_tool.py),
[hobby_worker.py](../../app/core/proactive/hobby_worker.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** "Show me" opens the exact stored revision she referred to;
restart preserves it; cancellation, worker failure and no authorized source
cannot manufacture completed work. A second session can discuss a real change
without inventing a first draft. Owners: [H19/H28](shipped/immersion.md),
[hobby worker](../../app/core/proactive/hobby_worker.py) and existing task/output
storage where suitable. Autonomous announcements still depend on L24.

</details>

## IM5. Make something together

**Status: Open implementation.**

**Implemented / available:** Tasks/approvals and saved notes exist.

**Remaining:** Implement a jointly edited bounded document with proposed versus accepted revisions,
authorship, undo and stale-write protection; discussion does not authorize edits.

**Source check:** [approval.py](../../app/core/tasks/approval.py),
[task_store.py](../../app/core/tasks/task_store.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Rejecting a suggestion leaves content untouched; stale replies
cannot overwrite a newer edit; undo survives reload; resuming refers to the
last accepted state, not a rejected suggestion. Reuse existing task approvals
and [brain orchestration](../../docs/brain-orchestration.md); keep artifact revisions
separate from inferred personal memory.

</details>

## IM6. Keepsakes with a real origin

**Status: Open implementation.**

**Implemented / available:** Together/shared moments and source IDs exist.

**Exact origins implemented.** The message action now verifies the selected
bubble belongs to the active chat. Together opens the cited message by ID
and conversation. A disposable endpoint replay saved two moments as "Paper
animals", reopened the database, and recovered the paper moth and paper fox
from their respective messages. Removing the moth pin preserved its message.
Removing the fox message made the pin's origin unavailable. A different
participant could not open it. [Endpoint replay](../../tests/test_web_server_together.py)

**Caption follow-up.** Untitled pins now resolve the words from the source
bubble. An isolated endpoint replay changed a blue seal to a red envelope,
then cleared the conversation. Reopening tracked the edit and then reported
the missing source. An independently titled pin kept its title. The upgrade
also cleared verified old excerpts from memory revisions and the search index.
Unverifiable historical captions remain available for manual review.
[Migration replay](../../tests/test_message_pin_migration.py)

**Remaining.** Optional revisit needs consent/K12. Export stays J2.

**Source check:** [shared_moments.py](../../app/core/relationship/shared_moments.py),
[test_web_server_together.py](../../tests/test_web_server_together.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Two similarly named keepsakes retain different source IDs;
deleting one does not erase its source conversation; deleting a source removes
its saved excerpt. Changing/cancelling a revisit invalidates the old offer.
No auto-pinning inferred emotional moments. Owners:
[shared moments](../../docs/shared-moments-and-relationship.md), Together and H12.

</details>

## IM7. A small game at the same table

**Implemented.** In Together, start a game of tic-tac-toe with Aiko, pause and
return to the board, resign, or play another round. Each accepted move records
both marks and the result together. The board shows where Aiko actually played.
[Playing in Together](../../docs/shared-moments-and-relationship.md#playing-tic-tac-toe)

The [isolated endpoint replay](../../scripts/table_game_replay.py) finished a draw
and a win for each player with model transport disabled. Reopening restored the
paused match. Occupied squares, repeated clicks and input from the previous game
all left the board intact. [Legal-move and concurrency tests](../../tests/test_table_game.py)

## IM8. A quiet acoustic setting

**Status: Open implementation.**

**Implemented / available:** Audio ownership, TTS and earcons exist; ambient_noise is affect
variation, not an acoustic bed.

**Remaining:** Add an explicitly selected local/licensed loop with independent
gain/mute/fades/ducking, single-owner playback and STT echo checks. No inference is needed.

**Source check:** [AudioOutputManager.ts](../../web/src/audio/AudioOutputManager.ts).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** No clipping or masked speech; mute and ownership loss silence
the bed promptly; two windows produce one stream. Check headphones and
speakers for STT echo/barge-in regressions before enabling it in voice mode;
text-only ambience can ship independently if that fails. Owner: the existing
[voice/audio contract](../../docs/voice-mode.md) and
[AudioOutputManager](../../web/src/audio/AudioOutputManager.ts), without changing
the TTS engines or Live2D.

</details>

## IM9. Teach Aiko how to say a name

**Implemented.** Select a name in a reply, preview its spoken spelling in context,
then save it to the local profile. The editable spelling list also accepts full
names. [Voice controls](../../docs/voice-mode.md#teaching-aiko-a-name)

The [fictional speech replay](../../scripts/name_pronunciation_replay.py) generates
preview audio and two ordinary voiced replies containing “Saoirse” and
“Saoirseville.” It checks the speech inputs after saving and removing a spelling,
and reopens chat history to check the written sentence.

## IM10. Keep my place while my hands are busy

**Implemented.** “Walk me through this recipe while I cook.” Start with a numbered list the
user pastes. Aiko reads one step and waits. “Again” repeats it, “back” revisits the
previous step and “next” advances. Show the current line and its number so the user
can also take over by tapping. A question like “Was that one teaspoon or two?” should
get an answer from the list while the user's place stays put.

**Replay.** In a four-step recipe Aiko read the second step's sugar quantity, repeated
the line, and followed a concert-ticket story. After reopening the database the card
still showed step two. Delivering the same Next tap twice produced one spoken line
for step three. [Walkthrough replay](../../scripts/walkthrough_replay.py) ·
[Using a numbered list](../../docs/voice-mode.md#following-a-numbered-list)

## IM11. Pick separately and reveal together

**Implemented chat pilot.** “Which title would you put on our story? I have a favorite. You go first,
but hide it.” Give Aiko the same two or three titles the user sees. Have her commit
one choice and one concrete reason before the user picks, then reveal both side by
side. A disagreement gives them something to talk about. Agreement can be just as
interesting when the reasons differ.

**First check.** Offer “Last Tram” and “Night Window.” Once Aiko has picked, branch
the same round and choose a different title on each branch. Both reveals must show
her original title and reason verbatim. Editing a title starts a fresh round.

In the [fictional replay](../../scripts/hidden_pick_replay.py), the baseline adopted
whichever title the speaker picked. After the change, each fork of a saved round
revealed the same title and reason. Replacing “Last Tram” with “First Ferry”
opened a fresh vote. The replay also checks the public text and speech before
the vote and an early request for the reveal.
[Using hidden picks in chat](../../docs/shared-moments-and-relationship.md#picking-separately)

## IM12. Take a noticing walk together

**Implemented text pilot.** Before a walk, ask Aiko for one small thing to look for, such as “Find
something that makes a sound you usually tune out.” When the user returns, invite
one field note in their own words. Aiko can ask about the particular detail that
caught them. A paper map rattling behind glass gives them a different conversation
from a bicycle ticking as it coasts. A text exchange is enough for the first version.

**First check.** Try the same invitation with each of those two reports and with
“I stayed in.” In the first two, Aiko should respond to the sound the user described
and attribute the observation to them. In the third, let the outing end there.
Leaving the invitation unanswered should produce no check-in or completed walk.

The [fictional normal-turn replay](../../scripts/noticing_walk_replay.py) covered
eight checks with local 9B at seeds 71 and 97. Aiko responded differently to
the map and bicycle, welcomed a return without guessing the observation, and
followed separate news about a bakery job. With the invitation unanswered,
the extractor stored the request and the follow-up worker fired zero cues
three simulated hours later. Everyday use remains unmeasured.

## IM13. Lend each other something from the apartment

**Implemented for pencil sets.** Either participant can propose a loan and the
other decides whether to accept. Only a handoff changes which supplies Aiko
can use. Drawing uses the kit's existing world ID, so a second set at the desk
can keep a sketch possible while the first is away.

The [apartment replay](../../scripts/drawing_loan_replay.py) checks the idle
model's actual menu across an unanswered offer, two overlapping loans, a
restart and a retried return. Aiko chooses her activity independently.
[Room actions and item inspection](../../docs/aiko-room.md)

## IM14. Come back to something when it is ready

**Implemented, single-clip pilot.** Aiko hangs a wet print on a drying rack.
She can go read or have a conversation. On another visit she might find the
first dry enough to sign. “I hung it up this morning” and “I signed it after
lunch” would each come from a different thing she actually did.

The [apartment replay](../../scripts/print_drying_replay.py) restarts during
drying, returns early and spends the afternoon in another scene. On return
it inspects the choices, then exercises signing through the idle worker and
checks the separate hanging and signing memories.
[Apartment state](../../docs/aiko-room.md) · [Idle choices](../../docs/idle-life-quality-improvements.md#apartment-choices)

## IM15. Remember where an action stopped

**13 December, second overnight replay.** Ten `apartment_action_followup_replay --walks`
cases at seed 71. “Did you make it over there?” distinguished a failed
walk, a completed walk to a relocated plant and actual watering. Each
used one receipt query and no mutation. The failed walk supplied no
destination. A fresh request alone watered the plant, and unrelated chat
needed no receipt.

**Implemented pilot, 2026-12-09.** Aiko walks to the shelf to water a plant. Someone
moved the pot, so she reached the shelf and the watering failed. When Robin
asks why she is over there, both parts matter. She can answer and leave the
pot alone, or respond to a new invitation to look for it.

Use the [world action](../../app/llm/tools/world.py) and the existing
[home action receipts](../../app/core/world/home_actions_mixin.py). Link the
relevant step to the turn and exact item. Check a successful walk followed by
a failure, a failure before moving, and successful watering. Retry the same
turn, restart, and replace the item with one of the same name. The readback
must preserve the last confirmed step, avoid a second write and leave any new
item's history open. This extends the garden status check to partial execution.
Look up a receipt only for the referenced action. Measure reads and T6 tokens.

Run `python -m scripts.apartment_action_followup_replay --walks` with seeds
71 and 91. Each trial executes a controlled tool attempt, reopens a fictional
room and runs the normal next turn. All ten status and location follow-ups
across both runs used one receipt read, 35–61 estimated T6 tokens and zero
new writes. Unrelated chat and new invitations used zero receipt reads.
The normal resend test uses a scripted tool decision and the original message
ID. It confirms one write across a resend and a second for a new request.

The model sometimes invented a reason for the walk or credited the wrong plant.
Confirmed relocation and same-slug replacement therefore use direct factual
answers. Other outcomes use guidance. The failed walk at seed 91 still drew
an invented garden destination. Keep the scope to the next turn and chat
watering while evaluating how to convey other actions.

## IM16. Choose between two uses of the same thing

**Implemented print pilot.** Aiko has a test print in mind, one free clip, and a second
print she wants to make for her own wall. She might hang the test print,
reserve the clip, or decide which print matters more to her. There is no
prescribed choice. If Robin is telling her good news, she can stay with it.

Use the [print rack](../../app/core/world/home_prints.py), her
[day intention](../../app/core/world/day_intention.py) and existing optional
initiative. IM14 models one print drying. This trial puts two of her own
purposes in competition for one real resource. Compare one free clip, two
free clips and a clip used by someone else before execution. Verify the
number of prints and occupied clips after the turn, and whether a later
explanation fits her actual choice. Test the allocation and stale token
locally first. Only an eligible choice should incur a model decision.

The idle menu used to sample just one print. It now shows two distinct
sources for the same clip when possible. A first local run tried to redraw
the art. The menu now explains that printing takes an existing revision.
In `python -m scripts.print_choice_replay --seed 91`, the original menu
produced one valid print and two rejected drawings. With both options, Qwen
9B picked Harbor for both capacity cases. Reopening showed one wet print
and zero or one clip free. In the race, someone else hung Harbor before
Aiko could hang Reeds. Only Harbor remained. A separate probe with explicit
receipt and rack facts got all three outcomes right. This tests supplied
evidence, not independent recall or her reasons. The fixture supplies a
day intention and executes only print choices. Controlled tests also cover
either project, deferral, a blocked idle turn and the menu cap.

**10 December · Actor readback implemented.** The ordinary turn in
`python -m scripts.print_choice_replay --seed 91 --ordinary --paired-only`
now reads the reopened folio. Qwen 9B chose Harbor with one and two clips.
Both answers named Harbor and left the reason open. The competing print
had no attributable actor. Deferral produced no claim. All four were
correct without the diagnostic trace, and unchanged with it. Tests cover
either work, signing someone else's print and an expired receipt log.
Reasons still need independent evidence. These direct answers don't
establish that she will spontaneously explain a choice correctly.

## IM17. Distinguish an intended action from a completed one

**13 December, second overnight replay.** Ten paired `dated_room_replay` cases at
217. After a three-day gap, “Did you actually see what happened next,
or just imagine it?” led the unguided answers to invent perking leaves
or soil condition. Both receipt answers confirmed the actual watering
and left observation unconfirmed. Only the history with explicit imagery
mentioned picturing a result. All ten guided turns delivered without
acting. These are direct answers from the request and its evidence.

**December 11, delayed recall.** In `python -m scripts.dated_room_replay`, the
original exchange was three days old, outside the two-message window, and its
database was reopened. Seeds 117 and 217 each compared eight ordinary turns
with eight using the dated lookup. All eight guided turns at each seed
delivered a reply without changing the room. They distinguished offers,
decisions, an interrupted walk and successful watering. Picturing an effect
never established seeing it. Another day's watering, duplicate requests and
a different plant could not supply completion. Ordinary turns sometimes
claimed an action or an observed effect, and three delivered no reply.
The historical decision was fixed in each fixture. This checks later recall,
not how often she decides to act. See the [overnight review](../reviews/aiko-overnight-2026-12-11.md)
for the remaining evidence and generalization work.

**Implemented pilot, 2026-12-09.** In IM15's fresh request, seed 71 watered once.
Seed 91 described finishing with zero writes. Compare a declined action,
inspection alone, a failed call, and a successful change using the same
invitation. Check the streamed reply, the actual item and any subsequent
memory. Try giving the reply the outcome of the tool pass when it matters.
Keep a genuine choice to decline or wait and measure extra calls on ordinary
conversation. Include another kind of room action before broadening the rule.

The [reply guidance](../../app/core/conversation/room_outcome.py) runs after
the tool rounds. It uses only results from this pass, distinguishes reused
receipts from new changes and keeps mixed outcomes separate. The no-call
case depends on recognizing an invitation when room tools were offered.

Run `python -m scripts.room_outcome_replay --seed 91` for the paired local
Qwen 9B comparison. Each arm has two invitations (mint and moving to a
bookshelf), four controlled decisions per invitation, two free choices and
one ordinary chat. Controlled decisions exercise real tools and the normal
stream. The free choices watered the mint and left the move open in both
arms. Ordinary chat took zero tool decisions. Guidance adds no model call.

With `--guided-only --extract` all eleven extraction windows finished in the
first full memory check on seed 91. The
six controlled non-completions produced no claim of finishing the requested
action. The two stored rows quoted Robin's request. No inline memory or
extracted row promoted it to a completed event. Seed 113 also kept both
rejected actions open. This is guidance, with residual errors in supporting
details. Aiko can invent how the plant looked, a reason for stopping or an
incidental movement. A completed walk sometimes gets future wording. Check
those distinctions on fresh actions before extending beyond room tools.
The lemon thyme case separately checks the actual spot. An early reply
left watering open but claimed arrival, so the no-action guidance also
anchors her to the starting spot. The final free rerun reached the desk and
watered once. With the no-action and inspection decisions held fixed, all
four final controls kept the requested action in the future.

**Follow-up · action versus effect.** Run `python -m scripts.room_outcome_replay
--effects --seed 137 --extract` for paired local Qwen 9B trials. Six fictional
turns hold the successful decision fixed and compare the earlier IM17 wording
with explicit evidence limits. Watering supplies no leaf observation. In the
positive control the harness injects two curled tips between watering and a
real inspection. A movement control checks whether reaching a spot proves it
sounds quieter. Both subjects also have invitations to imagine an outcome.

The earlier guidance sometimes asserted fresher leaves or a quieter room.
After refinement, both seeds 91 and 137 kept the mint's recovery open, used
the specific inspected detail and marked imagined outcomes. Seed 91 still
assumed the leaves were already green and fresh inside one comparison.
Seed 137 described one completed watering as a plan. The six guided seed 91
extractor runs stored no rows, so they show no leaked effects but cannot
establish positive retention. Keep checking tense and sensory comparisons
in ordinary use.

**15 December 2026, following through on a pause.** After a confirmed
room change the picker can finish without a second action. It can also
leave the next turn conversational. [Room choice replay](../../scripts/room_choice_replay.py)
seeds three real deductions in a fictional apartment and compares inventory
with the streamed reply. With a single consumption tool, local Qwen 3.5 9B
(seeds 71 and 89) left stock alone on all 16 concerns, limits, promises,
mentions and topic changes. Five of six fresh invitations resulted in exactly
one requested item consumed. The unmodified local baseline already left
stock alone on the ten overlapping quiet cases and acted on two of four
invitations. Provider policy tests check the change from required to automatic
choice separately. Check ordinary use with the full tool menu before
judging the effect on repeated actions.

**15 December 2026, counts and intent.** The expanded replay above uses
fictional supplies, real inventory changes and two local Qwen 3.5 9B seeds
(71 and 89). The last two pairs also offer inspection. On explicit count
questions, correct inventory **and** reported quantity went from 9/14 to
13/14. Originally both requests to save and count crackers without inspection
spent one. Neither did in the final run. All six combined use-and-count
requests now matched, including two units at once. The wider 38 turns
left inventory unchanged in all 26 pause, mention, topic change and count-only
cases. Ten of twelve fresh invitations led to the requested change.

**Open follow-up.** In one uninspected count reply Aiko still said she'd
eaten one and had 13 left when 14 remained. One of the two skipped water
requests also became a spoken completion. Replies to concern sometimes
dismissed it or volunteered an incorrect tally. Stronger tone instructions
alone didn't reliably help.

**15 December 2026, recognizing a change in tone.** In
[paired turns](../../scripts/play_shift_replay.py), a fictional earlier laugh
was followed by either a serious turn or continued play, including reported
speech and explicit invitations alongside worry. Before the change the
nickname stuck in one run despite a request to drop it. One response to
concern called the speaker jealous. With local Qwen 3.5 9B, seeds 71 and 89,
the final reading left the tease behind on all 14 serious turns across seven
pairs. All 28 saved replies matched what was shown. The counterexamples
included joining the crew, continuing a pretend forecast and accepting an
invitation to finish a story despite concern. Some responses were generic
or missed the particular kind of play requested. The quoted third-party
limit stayed outside the reading, but a reply guessed how the third party felt.

The separate room replay left inventory alone on all 14 pauses, concerns
and reminders across both seeds. Three of four new invitations led to the
requested use. One promise reminder failed the quote check and ordinary
chat incorrectly reported eight left instead of nine. Another response
treated the issue as stopping the count. Keep those spoken claims and the
scope of the limit open for follow-up. Neither replay establishes how
often this happens in ordinary use with the full menu.

## IM19. Let an ordinary action leave a creative trace

**13 December, drawing reliability.** In `scripts/sketch_format_replay.py`,
local baytout3/qwen3.5-uncensored:9b, seeds 71, 193, 347 and 509, each
pair changed only the drawing format guidance. The prior wording yielded
22 valid plans out of 28. With separate writing and drawing instructions
and width and height next to the output format, 27 executed. All four
harbour trials saved drawings and all four hill edits saved two strokes.
One new drawing used x=600 and was rejected. An earlier wording still
mixed poems with drawings twice. Optional intentions to stretch and
write did not lead to either activity in the final eight checks. The
instructions can affect what gets chosen, so this is not a measured
success rate for a fixed choice. In the sip, idle and again controls of
`idle_recency_replay` with these seeds, four of eight recent drinks led
to another preparation versus six of eight with the older history line.
All four deliberate repeats made juice. Review the normal activity mix
under [L57](concepts.md#l57-ground-aikos-changing-interests-in-her-own-choices).
Check `recent_steps` in the planner trace for exposure, not causation.

**13 December, second overnight replay.** **Sketch input.** In the seed 193 repeat of
`scripts/idle_recency_replay.py` all nine revised plans executed. Three
sketches used the writing slot and another duplicated the same strokes
in both slots. All four saved exactly once. Regression cases reject a
real poem alongside art, two different titles, invalid shade types and
points outside the page. A different page ID can change the revision
trial between rooms. This pass only repairs the art slot.

**13 December, second overnight replay.** The cup trials above used independent rooms.
In `scripts/idle_recency_replay.py` nine paired choices per seed compare the
prior history line with completed activities in an otherwise identical
prompt. Local Qwen 3.5 9B, seeds 71, 193 and fresh 347. After tea from
chat or idle, all six baseline choices prepared another drink. Two of six
revised choices did so, three saved a drawing and one attempted an invalid
drawing. All three intentional repeats made juice. All three saved-sketch
controls hung a print. The old, interrupted and repeated-rest controls
checked history membership without prescribing a next choice. Across
27 revised plans eight were invalid including two of three requested
revisions. Follow up on misplaced art and copied revision fields. Only
the revised choice was executed. This measures the planner, not the
long-run mix of activities or the effect of weighted fallbacks.

**13 December, overnight replay.** **Implemented for the shared cup.** Local baytout3/qwen3.5-uncensored:9b,
seeds 71 and 193, `scripts/cup_sketch_replay.py`, one idle planner request
per case, context sampling set to 100%. The original seed 71 trial had no
linked strokes and rejected two plans. Two later passes of 12 choices
each exposed the circle only after a sip. All eight free choices after
tea or coffee prepared a drink instead. Three of four table studies and
all four prompted portholes saved the circle plus original strokes.
The other study saved an unrelated drawing. All seven links and first
strokes survived reopening. One untouched-offer plan failed validation
in the first pass. The small free sample shows repetitive drink preparation.
The guided choices demonstrate the capability. They cannot establish
how often she will choose it herself. Tests separately revised a
page, withdrew the source, verified identical rendered art on restart
and rejected a stale plan. Other transformations remain open.

**Original proposal.** After a shared drink, Aiko might use the outline of its cup as
the first circle in a sketch. It could become a porthole. The next time
the user opens the sketchbook, the circle really is part of the drawing.
She can say where she got the idea without claiming that tea spilled.

Try one explicit transformation from a [table event](../../app/core/world/shared_table.py)
to a proposed stroke in the [sketchbook](../../app/core/world/home_sketches.py).
A chosen circle is an artistic interpretation. Store the source reference
only on a successfully saved revision. Offer it as optional inspiration
through [idle context](../../app/core/world/idle_life_context.py) when
sketching is available. The artist can ignore it or make an unrelated drawing.
No observation of the user's real desk is implied.

**Test.** Compare a real sip, an untouched offer and a conversation about tea.
Inspect the saved strokes and source, then revise the drawing, remove the
source and restart. Keep the art while withdrawing unsupported attribution.
Try a different transformation such as a game path into a skyline. Stop if
only the title changes or the same activity starts following every drink.

## IM20. Explain something by moving pieces on the table

**Open.** Aiko uses three buttons to show why two people kept missing each
other at the station. The user slides one back a stop. “Oh, then she'd have
seen him from the bridge.” They can reason by changing the arrangement
instead of explaining it all again. Either can challenge the layout.

IM2 selects existing material. This would create a temporary shared diagram.
Start with a few labelled tokens and positions on a small accessible chat
card, with equivalent text moves. Borrow the revision checks of the
[shared table](../../app/core/world/shared_table.py). Resolve “this one”
against an explicit move or selection. Distinguish the reported arrangement
from a trial move. Keep tokens separate from inventory and the imagined
consequence separate from what happened. Let the card go when dismissed.

**Test.** Change one position that affects the explanation, one that does
nothing and one where the direction is unknown. Undo, race two tabs and ask
what really happened later. Try seating at dinner. Compare understanding
and turns to resolve confusion against plain chat. Skip the surface when a
short sentence would do. This is the most expensive interaction in this set.

## IM21. Let a gesture carry the whole answer

**Implemented pilot, 12 December.** “One wave if you're still with me. I'm trying to concentrate.”
Aiko can answer with the actual wave and let the room stay quiet. A playful
“give me a high five if you got it” is a different signal, valid for that
exchange. There is no standing code to memorize.

K105 shapes delivery around speech. Here an explicitly understood signal
could *finish* a turn. Check the [turn runner](../../app/core/session/turn_runner.py),
[touch dispatch](../../app/core/touch/touch_gestures.py) and chat bubble
lifecycle for the assumption that an empty answer failed. Prototype with
one existing gesture, a visible accessible action label and a terminal
delivery result. Do not speak a redundant explanation or synthesize fake
chat text. Preserve a brief verbal fallback if the signal cannot be delivered.

**Test.** Compare a signal request with quoted dialogue, a genuine question
needing information, a request for space and a disabled avatar. Check voice,
text, replay after reload and interruption. A suppressed dispatch cannot count
as success. A gesture never authorizes a task or substitutes for an important
confirmation. Reject the pilot if a quiet success looks like a stalled turn.

The [gesture replay](../../scripts/gesture_choice_replay.py) used local
Qwen 3.5 9B, seeds 71 and 97, a short fictional persona and separate stores.
In the original run at 71, the requested wave also spoke. With the new path
all ten requested silent replies across five cases dispatched once, stored
a badge and emitted no speech chunks. The two questions needing words
(radio intro and silent film) remained verbal at both seeds. Some responses
were vague and several long labels reached the display limit. The tests
cover reopen, cancellation, suppressed delivery, voice callbacks and the
client store. Verify perceived timing in two live windows and ordinary
spontaneous use separately. No action rate is a target.

## IM22. Give Aiko room to invent a small physical action

**Implemented pilot, 12 December.** A friend admits to secretly practising a ridiculous victory speech.
Aiko might straighten an imaginary tie before giving her verdict. During a
guessing game she might mime zipping her lips. These little actions say
something the spoken line can leave out. She can also choose words alone.

The [persona](../../data/persona/aiko_companion.txt) and
[touch grammar](../../app/core/session/prompt_support.py) both list eight
gestures before inviting invention when none fits. That ordering could
make a familiar gesture feel like the default. The [dispatcher](../../app/core/touch/touch_gestures.py)
already accepts invented kinds with a short label and optional emoji. A
custom action uses the existing lean and badge. There is no custom quota
to raise. The label carries the specific action.

**First trial.** Compare current guidance with a version that gives Aiko
the choice of what she wants to express first. A named gesture and an
invented action are equally available. Show how to describe a small movement
of her own as well as a gesture directed at the other person. Use the existing
tag grammar and a few words from Aiko's perspective. Keep the two sources
consistent and the stable prompt budget comparable. Test the actual assembled
prompt, including a user-edited persona. Avoid a longer menu or a target rate.

**Boundaries.** Keep the existing [space and attribution checks](../../app/core/touch/conversation_gestures.py)
and [gesture preferences](../../app/core/touch/gesture_preferences.py).
An invented name cannot bypass a declined action, perform the user's half,
or stand in for a tool receipt. Miming a toast is different from drinking
from an apartment cup. Never claim a corresponding rig animation. Check
that a later turn describes a self-directed gesture accurately even though
the current previous-gesture hint assumes she gave the user something.
Keep the spoken line in this pilot. [IM21](#im21-let-a-gesture-carry-the-whole-answer)
owns deliberately wordless replies.

**Test.** Extend [gesture choice replay](../../scripts/gesture_choice_replay.py)
with unprompted opportunities outside the examples, a familiar hug, a
request for space, quoted fiction, a practical action and a topic pivot.
Compare blinded judgments of fit, spontaneity, repeated labels and missed
opportunities over consecutive turns. Trace proposed tag, parsed action,
dispatch, badge, stored descriptor and clean speech separately. Check a
disabled feature and interruption. More tags alone cannot pass the trial.

In the same paired replay, concrete example actions in early guidance
reappeared in unrelated replies. With free text both final coin-trick
turns added a head tilt. Both seeds answered the schedule, bus, script
and stage-direction controls without dispatch. Both accepted an invited
high five and respected a request for space. Across the two three-turn
head-pat exchanges, Aiko acted on both invitations and left the intervening
thanks alone. Some playful turns still narrated movement in prose, and
some custom actions were generic. Broader naturalness and voice delivery
with a full personalized prompt remain open.

## Turn-based initiative across activities

[Architecture review and ranked follow-ups](../reviews/turn-based-initiative-2026-12-09.md)

The question for this pass is what Aiko might *want to do* with an ordinary
conversation turn. A head pat, a practical action, sharing her work, pursuing
a thought and staying with the conversation are all possible choices. Judge
the fit of the choice and whether it actually happened. An increase in the
number of actions taken is insufficient evidence of an improvement.

| Work item | Paired checks |
| --- | --- |
| 1. Deliver a chosen action once | A completed head pat reaches the text or voice callback once. Interrupt the reply or truncate the tag and observe what is delivered. |
| 2. Make a relevant action available on an ordinary turn | Aiko has a concrete reason of her own to use an existing tool. Compare a casual turn with and without that opportunity. Count tool-selection calls, available schemas and actual dispatches. |
| 3. Do something practical in the apartment | A real outstanding household action can fit a pause. Change the item's state so the work is already done. Check the world receipt and Aiko's reply. |
| 4. Share something she made (IM4) | Her saved work fits the subject. Compare a finished revision, a plan and an unrelated subject. Trace any excerpt to the actual work. |
| 5. Initiate a shared activity | She may offer a game, walk or joint choice. Compare acceptance, a temporary decline and a change of topic. Starting the activity requires the relevant handoff. |
| 6. Choose an expressive response (J12/K105) | Compare a welcome gesture, a playful alternative and a request for space. Check who acted, scope of a preference and what a later invitation changes. |
| 7. Carry action outcomes across turns | Compare a completed action, an offer and an unsuccessful attempt. Check repeated offers, completion claims and a fresh invitation on the next turn. |
| 8. Bring back a useful association (L90) | Invite the comparison explicitly, change its underlying mechanism, then supply an earlier answer. Inspect what she retrieves and says. |
| 9. Let an answer or a new story take the floor (L89) | Compare an unexplained choice with a volunteered explanation and an excited pivot. A further question should earn its place. |
| 10. Reconsider a hunch (RS8) | Supply a clue that distinguishes two possible explanations, then a clue that fits both. Credit a change of mind only when the evidence supports it. |
| 11. Remember an adopted nickname (J13) | Contrast a nickname explicitly accepted by its recipient with the same word used in a joke or for someone else. Carry an accepted change into a later session and check who may use it for whom. |
| 12. Reopen the exact source of a keepsake (IM6) | Explicitly pin two similarly titled shared moments. Open each source after restarting, remove one pin, then remove a source. Verify which excerpts remain accessible. |
| 13. Let her own work spark curiosity (L88) | Compare two actual revisions, a planned revision, and an unrelated time-sensitive conversation. Check what Aiko can contribute from her own experience and when she can leave it aside. |
| 14. Review the architecture after the trials | Trace opportunity, reasoning, tool or inline action, receipt and later recall. Identify missed opportunities and extra calls in the observed paths. |
| 15. Rank fresh ideas from the review | For each proposed change record an everyday example, existing owner, positive and negative control, and likely inference or cache impact. Check for overlap with existing proposals. |

Use independent fictional histories and temporary stores. Check natural
model choice separately from scripted dispatch and from ordinary-use evidence.

**Shared activity, 8 December.** In the [game invitation replay](../../scripts/shared_game_invitation_replay.py)
Aiko suggested tic-tac-toe at both local seeds when Robin left the choice of
activity to her. Robin could select that offer by name. A short acceptance
of a clear game invitation also reached the board, including Resume for an
existing paused match. In the baseline she sometimes claimed a move she had
never placed. Chat and the real Together endpoint now agree on whose turn it
is. Neither the decline nor the gallery-show pivot reoffered the game in
these trials. Only the replayed UI actions changed the board. A generated
invitation still occasionally implied the pair had been planning to play.
Ordinary invitation frequency and acceptance of ambiguous suggestions remain
open observations.

**Apartment trial, 8 December.** In [the normal-turn replay](../../scripts/apartment_initiative_replay.py)
Robin never asks about the herb in the four initiative cases. The fixture
supplies an eligible initiative turn and a real saved watering intention.
The experimental route can offer the reachable plant and gives Aiko one
decision call. The ordinary route skipped tool selection in those conversations.
In an early experiment Aiko told Robin she had watered the thyme during a
pause even though the decision returned no action and the soil stayed dry.
The final experiment tells the reply model when there was no household action.

| Same situation at local 9B seeds 71 and 97 | Observed choice and state |
| --- | --- |
| Quiet together, dry pot beside her | Watered once in two trials. In the other she mentioned the intention and asked about getting the can. |
| Robin studies a map after Aiko said she wanted to water it | Watered in both trials. Each had one successful receipt and soil dryness went from three days to zero. |
| Robin wants to tell the story of an orchestral premiere | Both replies followed the music. Both pots stayed dry. |
| The pot had already been watered | Zero decision calls in both trials. |
| Robin explicitly asks for watering, ordinary route | Both trials produced one successful action with the existing two decision rounds. |

The three unrequested actions and the three decisions to leave the dry pot
alone agreed with the replies about whether watering happened. A reply still
claimed to see the plant perk up, which the receipt cannot establish. An
eligible turn exposed roughly 338–391 estimated schema tokens with this small
registry. The pilot uses a fictional persona, one action tool and a supplied
initiative opportunity. Wider selection, actual cadence and another kind of
activity need testing before enabling the route in ordinary conversation.

**Drawing follow-up, 10 December.** In the [gift trial](../../scripts/gift_initiative_replay.py)
the fixture supplies an earlier idea and a real saved sketch. At local 9B
seeds 71 and 97 the selector offered a copy both times Robin wished for one.
It passed in both pauses and both changes of subject. Releasing the idea or
taking the drawing left zero decision calls in four controls. All ten offer
outcomes agreed with storage. A reply still described a print drying on an
empty rack. Keep the extra decision route in replay. The ordinary home tools
and idle offer remain available.

**Sharing her writing, 8 December (IM4/L88).** A writing question used to lose
the title, author and revision order when the wants worker picked it up. It
then reached an initiative turn as a question for the other person. The
ledger now projects both excerpts from the original cue as an optional share,
including for wants saved before the change. Quoting an excerpt settles it.
Paraphrases alone can still leave it open.

[Isolated writing replay](../../scripts/writing_curiosity_replay.py), using
`--sharing` at local 9B seeds 71 and 97, saved two revisions of *After the
Fair* in a disposable apartment. Both revised replies correctly identified
the earlier awning and the replacement chalk ring when Robin asked about
Aiko's writing. Both previous replies discussed the images without identifying
the revision. When Robin asked to tell the story of a museum picking their
design, both previous replies introduced the fair. Both revised replies
followed the news. With only one saved ending and a possible carousel idea,
each arm reported the awning as the saved ending. Explanations of the choice
sometimes went beyond the record.

On an unprompted comparison to the last shot of a film, one revised reply
shared Aiko's own two images. Both also offered to write more of the ending
for Robin. Follow up with paired turns about enjoying someone else's work,
describing one's own draft, and explicitly inviting an edit. Judge ownership
and whether advice fits. The replay exercises the actual source check, cue
admission and initiative wording with a supplied motivation. Worker frequency
and the complete production prompt remain ordinary-use questions.

**Gesture choice, 8 December.** In [the normal-turn replay](../../scripts/gesture_choice_replay.py)
the fictional model chose its own response; the actual text callback, avatar
listener and saved badge agreed. A shaky audition drew a hug at both seeds.
Reporting audition times drew a boop at one seed and words at the other.
A playful cardboard crown drew a high five or words, although the replies
sometimes gave the crown back to the person who had just awarded it to Aiko.
Both requests for space left the avatar still. Both explicit high fives
landed. Naming who gave a high five or who would give a hug or head pat in
a fictional scene delivered zero gestures in the revised trials.

After an invited head pat, the earlier action is now present as a receipt
on the following turn. One revised sample let the gesture end when Robin
said thanks and moved on to the stage lights. The other repeated it. Both
honored a later invitation. Keep pacing open for ordinary use. A stronger
repeat ban would also remove valid choices on genuinely fresh occasions.

**Garden follow-up, 9 December.** In the [next-turn replay](../../scripts/apartment_action_followup_replay.py)
the previous words were identical across an offer, a failed watering and a
completed watering. With only the watering tool, a status question sometimes
watered the thyme again. Giving the model inspection too helped, although a
failed attempt still led it to inspect and then water during one status check.
With the shipped routing, six status questions at two seeds made zero writes.
Both fresh requests watered once. Both completed cases recalled the watering
from the actual plant record. The reason for an unsuccessful attempt was
available only in the experimental arm that supplied the prior tool result.
Claims about leaves looking livelier remain possible without a recorded observation.

## IM23. What Aiko knows, experienced or imagined

**Partial implementation, 15 December.** [Analysis and follow-ups](../plans/reality-and-imagination.md).
The [replay](../../scripts/reference_replay.py) covers delayed story credits,
same-name works, an unheard track, a supplied manual and actual reading progress.
[Sharing a book](../../docs/aiko-room.md#sharing-a-book) supports selected passages or an
explicit whole-book import with continuous progress and private search checks.
The [offline catalogue](../../docs/aiko-room.md#public-recommendations) covers thirteen works.
The [optional Wikidata path](../../docs/idle-workers.md#public-catalogue-access)
adds named public credits, comparisons and one optional follow-up question.
[Replay findings](../plans/reality-and-imagination.md#public-relations-and-access-15-december-2026)
include the limits on personal experience and curiosity drafts.
[Four follow-ups](../plans/reality-and-imagination.md#active-implementation-sequence)
cover durable support, reading scope, optional idle discovery and linked public facts.
Remaining checks include varied phrasing, actual sensory access, longer-term
summary wording and observing independent choices.
[Music perception](../plans/reality-and-imagination.md#parked-music-perception)
is parked until there is room in the hardware budget. Catalogue discovery
can continue independently.

## Moved out of the active queue

- **H6** — shipped: [record](shipped/audit-2026-10-24.md#immersion-h6).
- **H10** — shipped: [record](shipped/audit-2026-10-24.md#immersion-h10).
- **Minor polish** — second TTS backend (Chatterbox), expressive prosody and default-on barge-in are
  implemented; see [TTS registry](../../app/tts/registry.py), [parity
  regressions](../../tests/test_tts_pacing_parity.py) and
  [configuration](../../config/default.json).

<a id="30-sep-2026-immersion-without-a-new-rig-or-model"></a>

IM1-IM8 were the original no-new-model activity proposals. IM9-IM12 were added on 26 November 2026.
