# What Aiko can learn from taking part

12 December 2026 · Source review at `bc49d560` and an isolated L75 check.
All twelve proposals are open. Examples below are fictional. No live chat,
learned concepts, avatar assets or runtime settings were changed.

The most promising question is **what difference did Aiko herself make?**
Her invitation can shape the answer she remembers as a preference. Her last
sentence can determine how much of her new story makes sense. A gesture
can invite a response without deciding for the other person. These effects
are visible across turns and give us concrete tests for a more convincing
companion, even with the current rig and speech engine.

## What works today and where it stops

### Creative collaboration

[L75](../personality/concepts.md#l75-make-something-new-out-of-two-different-perspectives)
has good evidence for the eight recorded vault and capsule variants, including
distinguishing a working entrance from sound coming through a vent. Three
focused tests passed on this checkout. The tests exercise different layers.
In particular, calling the route helper with a list of clauses skips the
question of which clauses reach it.

Using [the dated fixtures](../../scripts/shared_creation_cases.py) and
[the replay seeder](../../scripts/longitudinal_reasoning_replay.py), I held
the sealed hatch, empty capsule, pilots and final invitation fixed in a
temporary database. Each row used an independent fictional owner.

| What the history established | In the same wish | In a later user message | Later message names the story |
| --- | --- | --- | --- |
| A service tube admits the pilots | Use tube | Ask for a way in | Ask for a way in |
| The usable tube is now blocked | Ask for a way in | Use tube | Use tube |

These are [the selector's](../../app/core/conversation/shared_creation.py)
instructions or direct questions. There was no new model generation.
To separate the effects of timing, speaker and wording, I crossed day 8
or day 9, assistant or user, named or unnamed story and opening or closing
the route. All eight split openings prompted the unnecessary question.
All eight split closures retained the route. Day 8 uses the same session
and timestamp with a later message ID. These are variations of one fixture,
so they cannot estimate a failure rate in ordinary use.

The wish filter drops the plain update before route evaluation, and the
empty-room test reads the latest selected wish. First isolate the factual
state of an accepted project. Branching into alternative endings is a
separate step.

### How she comes to believe something

[Taste synthesis](../../app/core/concepts/proposers/taste_aiko.py) has a
comparison between topic engagement and Aiko's baseline. The
[communication style proposer](../../app/core/concepts/proposers/communication_style_user.py)
combines clusters, deliberate anchors and a style digest. A pattern can
have several real, independent sources and still admit multiple readings.
Who suggested the format each time? Which detail did she praise when she
liked two very different things?

[ConceptView](../../app/core/concepts/concept_view.py) already exposes
evidence packets, independence, scope, revision and hypotheses. Start by
changing what a proposer compares. Keep the original remarks and test
one interpretation on a case excluded from synthesis. A stronger sounding
summary is a poor reason to create a permanent concept. In particular,
avoid feeding a suggestion back as evidence for the idea that generated it.

### Which thoughts actually reach speech

In the [assembly path](../../app/core/session/prompt_assembler.py), checks
including hindsight, shared creation and project purpose are gated on
earlier guidance being empty. The [private reader](../../app/core/conversation/opinion_read.py)
also checks whether its replacement fits. The [turn runner](../../app/core/session/turn_runner.py)
can use a direct reply, a private assessment or ordinary generation.
A missed idea could have been unavailable, displaced, or available and
sensibly ignored. Trace those separately before tuning retrieval.

The [K117 comparison](../personality/patterns.md#k117-let-what-matters-to-aiko-shape-how-a-moment-feels)
already found a tie with concepts alone on held-out replies. That makes a
good control for this batch. Try richer use of the current evidence before
spending another inference on every conversation. Keep optional moves in
competition under [stance](../../app/core/conversation/stance.py).

### What happened in the apartment and what the user knows

[Idle context](../../app/core/world/idle_life_context.py) budgets optional
sources and checks evidence for active Aiko concepts. The
[shared table](../../app/core/world/shared_table.py) distinguishes an offer,
recipient action and consumption. A gift can refer to an exact drawing
revision. That gives three independently checkable events for one story.
Aiko made something, she shared a particular version, and the recipient
responded. Any one may be missing. A later story can start from the part
the listener contributed without pretending they watched her work.

The [December trials](independent-choices-2026-12-10.md) already cover
carrying an idea across activities. A stronger test is whether the next
artifact *itself* changes. Check the actual geometry and provenance of a
saved drawing. Leave idle choices unrelated to chat available.

### Expression without more model controls

[Touch dispatch](../../app/core/touch/touch_gestures.py) has eligibility,
cooldowns and a descriptor. The [socket handler](../../web/src/hooks/useAssistantSocket.ts)
fans an event out to the avatar and a [chat badge](../../web/src/stores/slices/chat.ts).
The badge prefers a streaming draft and can fall back to the last assistant
message. The turn runner checks for text after stripping tags and has a
special control-only path for sleep. The registered wave has zero lean
and no overlays. A bare tag alone is therefore a poor design for an
unmistakable quiet answer. Verify turn identity, visible acknowledgement
and an accessible equivalent before judging the performance.

The [initiative review](turn-based-initiative-2026-12-09.md) asks whether
she chose and delivered an action. The next questions are who completes it,
whether it can stand alone and what consequence it leaves. No new motion,
driven parameter, voice model or simulated user reaction is assumed.

## Suggested order

First address the separate-message L75 gap above. Then try the first
three experiments before expanding the architecture.
The linked entries own the scope, failure cases and acceptance tests.

| Order | Proposal | What would justify keeping it |
| --- | --- | --- |
| 1 | [L95 · Her part in a pattern](../personality/concepts.md#l95-notice-her-own-part-in-a-pattern) | Changing only who led changes what she learns and how she approaches a fresh invitation. |
| 2 | [K118 · Where the listener left off](../personality/patterns.md#k118-pick-up-her-own-story-where-the-listener-left-it) | The same idle accomplishment makes sense to a newcomer and a collaborator with different amounts of setup. |
| 3 | [IM18 · Meet halfway](../personality/immersion.md#im18-meet-a-gesture-halfway) | A two-person moment feels natural, including when the user simply keeps talking. |
| 4 | [L94 · Unexpected common quality](../personality/concepts.md#l94-discover-what-two-surprising-choices-have-in-common) | A tentative taste explains an unseen choice better than the topic alone. |
| 5 | [L96 · Another way to the point](../personality/concepts.md#l96-find-a-different-way-to-get-the-part-that-matters) | Aiko invents a useful option and discards it when the reason changes. |
| 6 | [K119 · A passing comparison](../personality/patterns.md#k119-think-inside-a-comparison-for-a-little-while) | She can think with a metaphor and return cleanly to literal speech. |
| 7 | [K120 · A part for the user](../personality/patterns.md#k120-leave-the-other-person-a-good-part-to-play) | The next turn can genuinely redirect the scene. |
| 8 | [IM21 · A quiet answer](../personality/immersion.md#im21-let-a-gesture-carry-the-whole-answer) | A signal is legible, accurately recorded and sufficient without redundant speech. |
| 9 | [IM19 · A creative trace](../personality/immersion.md#im19-let-an-ordinary-action-leave-a-creative-trace) | A shared action can inspire a visible detail in later independent work. |
| 10 | [L97 · Alternative versions](../personality/concepts.md#l97-keep-a-what-if-separate-from-the-story-we-kept) | A discarded idea remains accessible without leaking into the agreed story. |
| 11 | [RS10 · Two operations in one answer](../personality/reasoning-surfacing.md#rs10-let-two-kinds-of-reasoning-inform-one-answer) | A measured conflict justifies composing two checks within the current budget. |
| 12 | [IM20 · Tabletop explanation](../personality/immersion.md#im20-explain-something-by-moving-pieces-on-the-table) | A shared representation resolves confusion faster than words alone. |

## Evidence before adoption

Use paired fictional histories in temporary stores. Compare the current
route with the smallest proposed change under the same model, seeds and
budget. Hold out a different subject and phrasing. Include an ordinary
turn where the best outcome is to leave the idea alone. Inspect the
source, chosen guidance, delivered turn and what survives a later recall.
Repeat with a source edited or withdrawn when the proposal uses memory.

For physical trials separate voluntary model choice from deterministic
dispatch tests and an actual two-window UI check. A receipt cannot prove
the gesture felt right. Compare the exchange blind where possible, including
the following user turn. Track unwanted prompts, false claims, latency and
additional calls alongside successful choices. Keep stable prompt tiers
unchanged in the first trials. No new polling loop or default recall on
every turn. Ordinary-use validation remains a later decision.
