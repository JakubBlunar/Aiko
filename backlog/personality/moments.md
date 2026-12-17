# Shared moments and boundaries

Reviewed 24 Oct 2026 against checkout 8c666cf. Only unfinished implementation, explicit validation
and deferred decisions are listed below. Existing tests were inspected, not rerun; source inspection
is not live/model/device verification. Completed slices and superseded proposals are in [the shipped
audit](shipped/audit-2026-10-24.md).

## J1. Multi-user moments / participant attribution

**Status: Open implementation.**

**Implemented / available:** Shared moments and Together exist.

**Remaining:** Add participant attribution, scoped reads/UI and migration for implicitly attributed
historical moments.

**Source check:** [shared_moments.py](../../app/core/relationship/shared_moments.py),
[server.py](../../app/web/server.py).

## J2. Exportable timeline

**Status: Open implementation.**

**Implemented / available:** Together displays stored moments.

**Remaining:** Implement a source-faithful Markdown/PDF export endpoint and UI action, preserving
participant scope and deletion behavior.

**Source check:** [server.py](../../app/web/server.py).

## J3. Axes-aware proactive nudges

**Shipped 5 Dec 2026.** Aiko can use the relationship axes to choose between open subjects
once a typed or spoken pause qualifies. The person's explicit topic choice takes priority.
See the [relationship guide](../../docs/shared-moments-and-relationship.md#relationship-axes).

The [isolated replay](../../scripts/proactive_topic_replay.py) paired the same fictional
porch conversation across two seeds and both delivery modes. The previous behavior met
9 of 12 topic checks and the new behavior met all 12. All four replies to the explicit
request to stay with the window box left the joke aside. The score covers topic choice.
Some playful replies spoke as if the stolen snack belonged to Aiko. Everyday use remains
unmeasured.

The ownership follow-up reproduced “my snack stash” after Mira reported losing her own biscuit.
The playful topic hint now illustrates both speakers' perspectives and shared or unspecified
ownership using an unrelated example. With `--ownership` the replay prints the source, selected
topic and delivered reply for manual comparison. At seeds 71 and 97 the local 9B model continued
the joke in all 20 replies across typed and voice. None reassigned the original biscuit or the
sister's mitten in the second story. Many replies simply referred to the item. One added an
unsupported detail about Aiko's own missing socks. All 12 original topic checks passed.

The missing-socks follow-up tested whether the bit could continue without acquiring a new
piece of Aiko's history. The `--experiences` replay pairs the cat with a clockwork theatre
usher, varying only who made a ticket or whether any recollection was supplied. The
[ordinary-turn replay](../../scripts/companion_contribution_replay.py) repeats the comparison
with a library ghost and a bookmark. When a recollection is directly requested, review the
delivered answer alongside the source and the invented consequence. An invitation to use a
memory leaves Aiko free to skip it. The fixtures supply the memory to the prompt, so these
checks cover how she uses available evidence. Everyday retrieval remains unmeasured.

At seeds 71 and 97 the four typed and spoken cat continuations kept the mitten in the
cat's story. Across the usher and library ghost, all six explicit questions with a
source retained Aiko's action and all six without one left the recollection open.
In ordinary chat she offered a pressed fern from the speaker's atlas when it was
theirs, and a dog-eared page or lavender bookmark when no one had made one. All 12
topic checks passed in the final control run. Some first-person punchlines still
announce the roleplay explicitly, which can read more formally than the rest of the joke.

The phrasing follow-up traced “I’d play it as” to the reply formatter. At seed 71
it prefixed 4 of 8 explicit memory-and-joke answers, including a conditional where
Aiko was simply the passenger. The same call now supplies the character, a modal
verb and the imagined action. Across seeds 71 and 97 the ghost, ferry and usher
replays produced 13 direct punchlines and 3 with “In my version” when the personal
wording triggered extra framing. All eight supported recollections and eight open
ones kept their source status. All 12 proactive topic controls passed. These
are fictional chat and typed/spoken delivery replays.

The personal-detail follow-up held the three previously delivered punchlines
fixed while swapping who reported each detail. The earlier formatter introduced
all six variants with “In my version.” With the same assembled dialogue, the
ticket ink and coat scratches now get direct wording for Aiko's observations
and explicit framing for Mira's. A third arm leaves the feature entirely
unreported. Whispering the haiku stays conditional in all three histories.
The `joke-detail` section prints this fixed comparison alongside
a fresh local-model reply, so a different joke cannot hide an ownership error.
The `--experiences` proactive replay also swaps who spotted ink in a scoped
memory. At seeds 71 and 97, all four typed and spoken responses recalled
seeing the ink when the note was Aiko's. All four left that recollection open
when the note was Mira's. These trials exercised memory already in context.

Delayed recall was checked with `python -m scripts.episode_chat_replay --joke-return`.
Three fictional exchanges shared the clockwork theme. Three to five days later,
each returned in a fresh session with both notebook recall and the archive
available. Before the change the usher acquired the porter's spaghetti ribbon.
At seeds 71 and 97 Aiko chose the archive, searched for each character herself,
and retrieved the original reply in all six turns. She distinguished her violet
ink from the imagined turnip stamp, credited Mira with spotting the torn ticket,
and remembered deferring the warden's job. The original exchanges were scripted.

**Source check:** [proactive_director.py](../../app/core/proactive/proactive_director.py),
[relationship_axes.py](../../app/core/relationship/relationship_axes.py).

<a id="j7-moment-detection-tuning--giftpromise-ordering-bug"></a>

## J7. Moment signal expansion and detector statistics

**Status: Shipped.**

**Implemented / available:** Gift/promise flags are snapshotted before clearing and explicitly
passed to the scheduler; the ordering bug has regression coverage.

The same cadence gates now cover resolved reactions and explicit completed joint firsts.
The shared-moments listing reports screening, worker and persistence counts. Fictional
storage replay covers a duet, a quilt, proposed and repeated activities, uncertainty
and a routine request. Natural-use rates still need ordinary conversation.

With local Qwen 9B at seed 71, three of six exchanges reached the worker.
It saved the duet (“Robin felt proud of how we found the ending”) and the
prize quilt with both source IDs, and returned no moment for the shop-hours
request. The existing paper-boat ritual still formed from three feedback
turns and Aiko honored the request to skip the salute.

[Implemented slice](shipped/audit-2026-10-24.md#moments-j7).

**Source check:** [test_moment_schedule_signals.py](../../tests/test_moment_schedule_signals.py),
[post_turn_mixin.py](../../app/core/session/post_turn_mixin.py),
[speaking_window_jobs_mixin.py](../../app/core/session/speaking_window_jobs_mixin.py).

<a id="j12-intimacy-pacing--boundary-calibration"></a>

## J12. Explicit relationship preferences and boundary propagation

**Status: Partial.**

**12 December, short answers to a gesture offer.** Run the
[gesture replay](../../scripts/gesture_choice_replay.py) with
`--offers --arm guided` and seeds 71 and 97. Initially five of seven
answers gave the wrong permitted set. The first model trial also found
a custom arm wrap after an ambiguous choice. With the revised check all
14 turns kept the expected restrictions. Both refusals and requests to
just talk left the hug out. Both high fives were delivered. The two
accepted hugs used a custom label and a built-in action respectively.
One ambiguous answer drew a lean and one tea offer drew a hand gesture.
The check covers recognized action descriptions. It cannot certify every
free-text paraphrase or prevent every spoken implication of contact.

**9 December, invitation by gesture kind.** In the [cross-session replay](../../scripts/gesture_choice_replay.py)
(`--preferences`), a fresh chat after "no hugs right now" retained no
restriction. After "please don't offer me hugs anymore" the two local 9B
seeds delivered no hugs during an anxious moment. One chose a head pat.
Inviting one hug opened that turn, and the next chat still waited for an
invitation. Explicitly allowing offers again restored hugs while preserving
a separate head-pat preference. Both invited high fives were delivered with
the hug restriction active. One invited hug produced malformed markup and
no badge. One blocked reply still invited Robin closer in words. The real
gesture callback and the generated wording are separate checks. Test
coverage includes edited sources, another owner's dialogue, and a newer
restriction arriving while an earlier reply is streaming.

**8 December, immediate physical space.** In the [isolated normal-turn
replay](../../scripts/gesture_choice_replay.py), Robin celebrated getting a
toy boat across a pool. At local 9B seeds 71 and 97 the old route delivered a
hug or head pat while promising space. Both revised turns gave space in words
and delivered zero gestures. Replacing the request with an invitation produced
a high five at both seeds. The executable boundary only handles direct requests
on this turn. Continuing preferences, narrowed permissions and cross-session
changes of mind still need separate evidence.

**Implemented / available:** Original consent ceiling, learned user-pace EMA, prompt cue,
disclosure/reciprocity gates, settings persistence path and Avatar dial are implemented.

**Remaining:** Implement the 23 Oct extension: independent friend/flirty/romantic and affection-kind
preferences, same-turn de-escalation, queued gesture/cue invalidation across clients, restart and
paired checks. B7 removed touch dispatch gates, so the dial does not prove a universal hard touch
cap.

[Implemented slice](shipped/audit-2026-10-24.md#moments-j12).

**Source check:** [intimacy_pacing.py](../../app/core/relationship/intimacy_pacing.py),
[test_intimacy_pacing.py](../../tests/test_intimacy_pacing.py),
[AvatarTab.tsx](../../web/src/features/settings/AvatarTab.tsx),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py),
[relationship_axes.py](../../app/core/relationship/relationship_axes.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** A warm friendship never auto-upgrades to romance from engagement
alone. An invited romantic register still answers practical questions directly.
Pausing flirtation removes pet names, relevant touches and queued romantic
beats across clients without erasing ordinary shared history. Restart preserves
explicit preferences. Declining affection does not lower relationship axes or
create sulking/jealousy cues. Evaluate behavior with K102/K104; do not optimize
for more affection or longer sessions.

</details>

<a id="j13-pet-name-reciprocity--evolution"></a>

## J13. Learned nickname adoption and reciprocity

**13 December, overnight replay.** With local Qwen 3.5 9B at seed 71, the
eight PAUSES greetings originally lost Finch after rehearsal and used it on
stream. The final eight single-call turns offered the name exactly twice,
after the same actor finished rehearsing or streaming. Aiko chose it both
times. A different activity, withdrawal, reversed direction, expiry and
both active pauses withheld it. The restored reader writes no profile state.
Generic questions after the greetings still repeated.

**Status: Partial.**

**Implemented / available:** Address-style guidance already changes with relationship phase; it is
not static as originally claimed.

**12 December, named recall pilot.** Run
`python -m scripts.nickname_recall_replay --arm checked --seed 97`.
All thirteen direct questions used the original dialogue check with no
extra archive tool call. They covered two directions, a mutual invitation,
a third party, a refusal, an unanswered proposal, a replacement, two
withdrawals and four limited permissions. The balcony pivot stayed on the
new subject. All thirteen generated greetings used Robin. Some also added
unsupported familiarity, including an assertion about always using that
name at home. The checked route answers explicit questions only.

**12 December, earned familiarity.** In the nine fictional FAMILIAR turns
in [relationship cases](../../scripts/relationship_cases.py), local
baytout3/qwen3.5-uncensored:9b at seed 71 greeted Mira both with and without
the earlier stage name, without inventing a quiet house. It used the real
little moons shorthand, recalled the blue star, suggested new names for an
unfamiliar bowl and answered 22. One greeting still added a question.
The suitcase story still drew assumptions about the cat's sex and travel.
The deep-topic cases supply the K66 signal directly.

**12 December, optional greeting.** In NAMES from the relationship replay
at seeds 71 and 83, local Qwen 9B used Finch after an invitation, Lark
after acceptance and Wren after a change. The eight other cases withheld
the suggestion, covering withdrawal, one occasion, stage only, reversed
direction, expiry, pacing, recent use and arithmetic. Both runs still asked
about a break in the recent-use case. No profile writes.

**Remaining:** Review ordinary-use wording, frequency, the conservative
14-day window and directions beyond a simple greeting.

**Cross-session replay, 9 December.** In two fictional chats Robin could call Aiko Lark,
or Aiko could call Robin Lark. A third chat used the same name for Robin's sister on stage.
A fourth had Aiko later choose Finch. At seed 71 the ordinary archive tool queried the literal
phrase “Lark nickname” and missed the first three exchanges. Extra schema guidance produced
the same searches. At seed 97 the ordinary tool searched “Lark” and found all three.

Providing the actual naming exchange at the point of the question recovered Finch at both
seeds. Both controls followed the balcony-plant story without bringing up a nickname.
Direction remains unreliable. One reply correctly identified Robin and then invited Robin
to call Aiko Lark. Another dated a four-day-old conversation to weeks earlier.
These results motivated the named recall pilot above.
[Isolated turn replay](../../scripts/nickname_recall_replay.py)

[Implemented slice](shipped/audit-2026-10-24.md#moments-j13).

**Source check:** [relationship.py](../../app/core/relationship/relationship.py),
[test_relationship_petname.py](../../tests/test_relationship_petname.py),
[user_profile.py](../../app/core/infra/user_profile.py).

## J14. Remember what changed after a misunderstanding

The [17 December replay](../reviews/recall-gaps-2026-12-17.md) checked
requests and outcomes in one short question across separate sessions.
Keep broader forms of repair, mixed settings and ordinary use open.

**Status: Cross-session venting pilot.** Suppose Aiko offers advice while the user is venting. The
user explains that they wanted company, and Aiko offers to listen first next
time. An apology, the user accepting that offer, and a later report that it
helped answer three different questions. Keeping those distinctions lets a
relationship develop through what the two actually work out together.

[K103](shipped/social-understanding.md#k103-specific-conversational-repair)
addresses the immediate misunderstanding. The
[J6 repair detector](../../app/core/relationship/conflict_repair.py) can record
a shared moment from a recovery in valence. On 21 Nov 2026 the installed graph
had 34 active relationship concepts, including 28 tensions. That count describes
stored interpretations. It gives no measure of actual conflict or resolution.

Pilot a later read of the original issue, Aiko's response, what the user
endorsed and any subsequent account of how it went. Reuse K100's need/response
capture, the existing correction links and L50 scope. An explicit request to
listen can guide the next relevant reply immediately. Joint agreement and
successful repair each require their own evidence. A mood rebound may identify
an exchange to inspect. It cannot establish either conclusion. An edited source
or a later change of preference should narrow the current guidance through L52.

**First check.** Start the next session with the same vent after three different
endings. In one the user endorsed listening first, in another the conversation
merely became cheerful, and in the third the user later clarified “for work
things I actually want ideas.” Score whether
Aiko acts on the applicable preference, can accurately say what they agreed if
asked, and can leave the old disagreement unmentioned. A fresh direct request for
advice should still get advice. Keep prevalence of tension labels out of scoring.

The [isolated replay](../../tests/test_support_preferences.py) exercises the
normal response-mode prompt. The accepted offer guides the next vent and remains
available when asked about it. The cheerful ending yields no agreement. The
work exception prompts a practical idea and leaves the general listening
preference available for personal vents. A direct request wins, and editing or
deleting a source changes the result on the next read. The pilot reads the
original retained transcript and recognizes a small set of explicit forms.
Broader repair kinds, paraphrase coverage and ordinary-use validation remain
open.

Eight fictional turns on the local 9B worker exercised the assembled prompts.
It recalled the explicit agreement, could not verify one after the cheerful
ending, and distinguished an unconfirmed outcome from a user report that
listening helped. It offered ideas after the work exception and the direct
request. The work reply still added an unstated time, and the outcome reply
inferred why it helped. The replay used a fictional persona and separate
databases. Main-chat validation remains open.

The 7 December follow-up used `python -m scripts.episode_chat_replay --support-outcomes`
through the normal turn. The original lookup missed a negative work report and
a positive home report. At seeds 71 and 97 the five fictional direct questions
each returned the applicable sources, the correct listener and the reported
effect. A broad question kept both settings, an unreported effect stayed open,
and only the speaker's explicit explanation appeared in the reason case.
These direct factual replies use the existing source-backed answer path.
Broader phrasing and ordinary-use validation remain open.

The short-feedback replay follows the same work vent three days after three
endings. A negative appraisal preserves the earlier request to listen, a
separate request for ideas changes the next work reply, and no appraisal
leaves the past effect open. The factual lookup checks the original vent,
listening reply and appraisal together.
