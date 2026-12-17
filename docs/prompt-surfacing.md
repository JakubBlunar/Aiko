# Prompt surfacing and brain-lane decisions

This is the semantic companion to [context-budget.md](context-budget.md):
**what reaches Aiko, why it is there, what it permits, and what happens next**.
The budget document describes the token allocation of `relevant_context`, not
a universal selector over all prompt material.

Source audit: 2026-09-27. This document describes checked-in code, not proof
that a running backend has loaded it. Implementation facts and proposed changes
are kept separate. Prompt presence is not evidence of attention, use, successful
delivery, user agreement, or a justified memory write.

Implementation update: the S1-S6 bounded pilots below are now implemented.
The initial production measurements predate them; the October follow-up below
records post-rollout findings. Naturalness and decision quality still need
isolated multi-turn evaluation before broader rollout.

## Reading map

- [context-budget.md](context-budget.md): T3 retrieval selection and overflow.
- [prompt-caching.md](prompt-caching.md): prefix lifetime and cache boundaries.
- [cue-pool.md](cue-pool.md): subject-specific inventory and consumption.
- [brain-orchestration.md](brain-orchestration.md): turn and task ownership.
- [memory-tiers.md](memory-tiers.md): storage, promotion, retrieval and decay.

## The path through one turn

```mermaid
flowchart TD
    SOURCE["Messages, stores, sensors, worker results"] --> PROVIDER["Provider-specific eligibility and rendering"]
    POOL["Cue pool: pending subject-specific offers"] --> CLAIM["Topic, cadence, freshness and claim checks"]
    CLAIM --> PROVIDER
    PROVIDER --> BASE["T0-T6 system base: facts, state, constraints and nudges"]
    BASE --> SEEDS["Admit topical share pilot and curiosity seeds"]
    SEEDS --> HANDLING["Conditional handling for rendered blocks"]
    HANDLING --> STANCE["Final stance and response-shape guidance"]
    STANCE --> SIZE["Measure system base; reserve T3 budget"]
    STORES["Memories, clusters, concepts"] --> T3["Turn-relevance selection"]
    SIZE --> T3
    T3 --> PROMPT["Insert T3, pack history, append current user text"]
    PROMPT --> COMMIT["Commit included pooled claims; discard retry/preview claims"]
    COMMIT --> BRAIN["Tool decision and substantive reply"]
    BRAIN --> OUTPUT["Text, actions, tags and delivery"]
    OUTPUT --> FEEDBACK["Consumption, outcomes and memory processing"]
    FEEDBACK --> SOURCE
```

The controlling implementation is
[PromptAssembler](../app/core/session/prompt_assembler.py), especially
`assemble_with_budget`. **Provider execution order and prompt reading order
are different.** The assembler builds most providers first, appends their
results in the T0-T6 ladder, computes conditional handling and stance, then
builds `relevant_context` and inserts it into the earlier T3 position.

Consequences of that order:

- T3 has a shared budget across memories, clusters and concepts. Most other
  blocks have their own gates and bounds. Pooled claims are staged until final
  inclusion; other eager provider effects are not generally transactional.
- The final stance sees named, nonempty registered blocks, not a semantic
  comparison of every individual memory, concept and cue.
- Most steer blocks remain in the prompt after stance computation. The
  assembler does not generally remove losing offers, and stance prose renders
  only for `FOLLOW`, brevity, or sequencing, not every chosen stance.
- `curiosity_seeds_block` is a special case: its slot is reserved, then stance
  admission is checked before its provider runs. The topical share pilot also
  removes losing interest-drift/associative-wander blocks before handling.
- Conditional handling is selected before T3 is built. Registering a block
  name alone does not make arbitrary later-inserted content claim a note.

The vocabulary and offer mapping live in
[stance.py](../app/core/conversation/stance.py). Its current implementation
includes prompt guidance, topical-share and curiosity admission; older descriptions of K92
as entirely shadow-only are historical, not the current assembly contract.

## What a surfacing measurement means

| Stage | Evidence | What it does not establish |
| --- | --- | --- |
| Produced | A worker or store has material | A suitable conversational opening exists |
| Eligible | Provider-specific gates permit consideration | It will win admission or fit |
| Rendered | Named block is nonempty in assembly telemetry | The model used its contents |
| Expressed | Reply matching or action records support use | The user received or accepted it |
| Delivered | Identified text/audio receipt | Reading, hearing, understanding or agreement |
| Learned | A validated write or evidence update | That repeated exposure made a claim true |

`turn_prompt_blocks` and `PromptTelemetry.block_chars` describe block presence
and size. They are not a record of hidden model reasoning. A useful diagnostic
must keep the stages separate rather than treating every empty block as a
failure or every rendered block as success.

`embed_calls` and `embed_ms` measure provider requests started on the turn
thread. Overlapping misses for the same text and embedding route share one
request. `embed_waits` and `embed_wait_ms` measure joins to a request already
in progress, including waits that time out. Distinct keys can proceed in
parallel. Clearing the cache starts a new set of requests while callers
already waiting can still receive the original result. Ordinary completed
cache hits increment neither counter.

`rag_lookup_ms` times the entire relevant-context region. The `context_stage_ms`
map in `turn done` and `get_last_response_detail` splits that build into archive
lookup, prefetch lookup, the shared query embedding, memory and graph candidates,
budget selection, and rendering with surfacing accounting. A prebuilt prompt
carries timings from when its context was built.

`graph_stage_ms` breaks down the existing `context_stage_ms["graph_candidates"]`
interval in the same log and last-response diagnostics. The consecutive wall-clock
intervals cover cluster lookup, standing and other surfacing state, preference setup,
core selection, cluster snapshot, temporal priming, activation, relevance, affective
evidence, hypotheses, importance, scoring, and preparation of generalizations and
arcs. Core selection and scoring include any preference projection they perform.
`remaining` measures the tail to the parent timer's endpoint. Compare the child
times with the parent before rounding. Adding them to the parent double-counts
graph work. A shortcut that bypasses the graph returns an empty breakdown.

If the shared query embedding fails, memory recall skips that request for
the turn when it would use the same embedder. A different recall embedder
can still run, and a subsequent turn can retry the original route.

The message search indexer backfills retained history in bounded insertion-ID
pages up to the latest message at startup. The live write listener handles
subsequent inserts. Backfill reads the canonical transcript without pruning it.

For informational questions, knowledge grounding computes the query norm
once, then keeps the highest-scoring distinct learned facts up to the prompt
limit. Scores are compared across knowledge and curiosity findings, with
stable source order for ties.

`get_last_response_detail` reports the post-turn cascade as `post_turn_ms`,
with provider work in `post_turn_embed_calls` and `post_turn_embed_ms` and
shared-request waits in `post_turn_embed_wait_ms`. Cue settlement asks for
the combined turn vector only when a whole-turn cue has an embedding. It
shares the vector with the gap resolver and other whole-turn cues.
The `post_turn_stage_ms` map also appears in the post-turn completion log.
It times reply embedding, knowledge-gap resolution, awaiting and current cue settlement,
deferred opinion checks, and cue and prompt accounting. It also covers concept-selection
shadow work, media exchanges, self-correction, memory revival, hypothesis resolution
and listening, stance recording, and surfacing outcomes. A hook that raises still contributes its
elapsed time. `post_turn_unattributed_ms` is the cascade duration outside the named
stages, calculated before rounding. Embedding and shared-wait counters can overlap
with these stages.

The surfacing-outcomes report replays the six default semantic thresholds
in one ledger query. Each threshold counts only settled, non-lexical rows
with a recorded score at or above the threshold.
The report's unsettled count uses an index containing only pending rows.

The `cue_outcomes` section counts cue showings. Each row groups a cue family,
the current pool state and the latest retained feedback linked to the exact
assistant message. A cue can be recorded as unasked on one turn and answered
on a later retry. Family-only records and pruned pool entries keep their
showing count with a null pool state. Missing turn feedback also stays null.
The engagement denominator counts showings with a following-turn label and
the echo denominator counts showings with an echo judgment. A cluster's
selection score describes topic affinity. Cluster echo remains unmeasured.

`get_cue_outcomes` builds reach and decline reasons from one grouped read
of the requested time window. Filtering by cue narrows the decline reasons
while reach still covers every cue in that window.

Pass `include_question_reactions=true` to see which questions the person
explicitly welcomed or objected to. The report checks the actual question,
the next message in that conversation and the cue's saved message IDs. For
example, “I'm glad you asked about the fern sketchbook” can identify a
question about that book. General thanks and answers to the question leave
the reaction unknown. The report counts each cue's latest retained ask once,
shows how many have a verifiable exchange and includes source IDs for up to
20 recent explicit reactions. This is an on-demand measurement.

## Sources and ownership

| Material | Producer or refresh | Reader and lifetime | Meaning for the brain |
| --- | --- | --- | --- |
| Persona, grammar, learned expression | Persona files, avatar capabilities, learned style/profile stores | Assembler helpers; mtime and static-slice caches | Identity and output contract; not evidence that an event occurred |
| Relationship, goals, agenda, beliefs | Their stores and off-turn workers | Inner-life providers; per-provider gates | Standing context, commitments, or corroborated impressions |
| Summary, thread note, continuity | Summary and thread-resummary workers; previous session | T2 plus age-tagged recent history | Compressed narrative, not a replacement for cited evidence |
| Memories, clusters, concepts | SQLite source stores, vector retrieval, concept lifecycle | `build_relevant_context`; one per-turn budget | Facts, impressions, associations and tentative hypotheses with distinct provenance |
| World, activity, sleep, affect | Authoritative state plus permitted observations | Ambient providers and situation snapshot | Current state; inferred continuity cannot override incompatible world state |
| Current-thread understanding | Speaking-window situation observer | K97 `conversation_situation_block`; bounded and freshness-checked | Question/goal, reported facts, tentative interpretation, unresolved premise |
| Subject-specific offers | Worker `CueProducer`, or surface-time event producer | `CuePoolMixin`; policy, topic, cadence, TTL and consumption | Optional move, not a new fact or a command to ask |
| Style, repair, relational detectors | Recent turns and post-turn signals | T5/T6 providers, often one-shot | How to meet this turn; repair is not interchangeable with optional novelty |
| Task state and result | Task orchestrator and report decision | Running-task and result-cue providers | Running, blocked, finished and reported are different states |
| Delivery evidence | Turn lifecycle and identified client receipts | K99 bounded in-memory ledger | What may have been presented or played, never proof of agreement |

Most provider wiring is in
[speaking_workers_init_mixin.py](../app/core/session/speaking_workers_init_mixin.py)
via `set_inner_life_providers`. The implementations are on the session's
`inner_life_part*` and feature mixins; the wiring names the owning renderer.
Special-purpose task/attachment/Live wiring is not a second universal selector.
The assembler itself owns ordering, static slices, formatting and budgeting.

Background workers have their **own** prompts and concept diets. They do not
all receive the main-chat system prompt, nor does their private output become
shared conversational knowledge merely because it was stored. See
[idle-workers.md](idle-workers.md) and
[concept-integration.md](concept-integration.md). Worker output must cross its
store, validation and provider boundary before it can influence the next turn.

### Complete registered inventory

The assembler reads avatar capabilities and motion names only when the persona has text.
With an empty persona, overlay, outfit and motion grammar each report zero rendered characters.

A standalone public caption, announcement or similar explicitly shared copy
uses a [separate drafting prompt](../app/core/conversation/audience_draft.py).
It contains the current brief and drafting instructions alone. It never
loads the conversation, consumes cues or offers tools. The normal reply
stream still saves the draft locally. This is a bounded English request
recognizer. Private questions and general conversation retain their normal
context. A brief can itself contain private information, so review any
draft before sharing it.

For a note to someone else the same drafting prompt leaves out remembered
details by default. A request to mention a gift if they know about it can
supply just the item and recipient when one original account identifies
the gift and the next speaker update explicitly confirms the reveal.
Competing purchases, an intervening question, uncertainty or a later
correction can keep it out. A proposed date alone authorizes nothing.

A return after a long gap can colour the tone of the first reply. The
reconnection cue leaves the reason for the gap and both people's intervening
activities open. A story or urgent question can come first.

The stable speech grammar names the optional vocal tone and user state cues.
Only the actual turn supplies evidence for the speaker's state. The grammar
leaves out example diagnoses that could be mistaken for observations.

There are **125 names** in `_PROMPT_BLOCK_TIERS` in the audited checkout:
11 T0, 9 T1, 3 T2, 1 T3, 10 T4, 11 T5 and 80 T6. Registration describes
placement, not frequency, priority, permission, or a guarantee of rendering.
The following tables enumerate that registry; T6 is grouped by purpose for
navigation, not reordered here as a proposed prompt.

| Tier | Registered blocks | Selection and interpretation |
| --- | --- | --- |
| T0 | `persona`, `speech_grammar_addendum`, `overlay_grammar_block`, `outfit_grammar_block`, `motion_grammar_block`, `touch_grammar_addendum`, `learned_style_addendum`, `profile_block`, `petname_block`, `catchphrase_block`, `voice_adoption_block` | Stable contract and learned identity/expression. Capabilities and data availability still gate individual blocks. T0 is a cache-lifetime category, not a declaration that every sentence is factual. |
| T1 | `relationship_block`, `milestone_block`, `axes_block`, `arc_block`, `agenda_block`, `goals_block`, `coactivation_block`, `day_color_block`, `trusted_beliefs_block` | Store-derived relationship/day/arc context. Milestones can be one-shot; trusted beliefs are corroborated impressions, not omniscience. |
| T2 | `continuity_block`, `summary_text`, `thread_note_text` | Summary and thread notes plus an opening-session bridge. Recent raw messages remain separate chat messages. |
| T3 | `relevant_context` | Shared memory/cluster/concept selection, with pinned/core and turn-relevant lanes, source floors, caps, diversity and habituation. Includes tentative material through explicit hypothesis paths. See the budget reference for exact scoring. |
| T4 | `grounding_block`, `ambient`, `circadian_block`, `pajama_block`, `ambient_noise_block`, `world_block`, `activity_block`, `weather_block`, `hobby_block`, `sensory_anchor_block` | Situational background. Grounding fusion can replace several component blocks; an empty component is not necessarily lost information. A hobby trend is not evidence that a particular activity was completed. |
| T5 | `affect_block`, `vitality_block`, `mood_hint`, `mood_inertia_block`, `mood_drift_block`, `mood_shell_block`, `intimacy_pacing_block`, `emotion_episode_block`, `style_signal_block`, `user_state_block`, `vocal_tone_block` | Response register and state. Provider-specific freshness, thresholds and one-shot transitions apply; these are not all disposable under aggressive assembly. |

| T6 family | Registered blocks | Admission or semantic boundary |
| --- | --- | --- |
| Present understanding | `sleep_state_block`, `conversation_situation_block`, `delivery_provenance_block` | Sleep/world authority, freshness-checked working understanding, bounded delivery evidence; not optional floor-taking offers. |
| Repair and interpretation | `belief_gaps_block`, `clarification_block`, `calibration_block`, `rupture_block`, `self_correction_block`, `dropped_topic_block`, `user_correction_block`, `fact_reversal_block`, `promise_followthrough_block`, `misattunement_block`, `implicit_need_block`, `opinion_injection_block`, `boundary_clash_block`, `stance_persistence_block` | Each detector decides from its own evidence. Some correct an owed mistake; others offer a take. Same tier does not mean same priority. |
| Return and private continuity | `reconnection_block`, `session_clock_block`, `absence_curiosity_block`, `turning_over_block`, `sleep_return_block`, `caught_mid_activity_block`, `away_activities_block`, `narrative_block`, `upcoming_horizon_block` | Time/gap/state checks. Return cues compete through the gap-cue rules. Prepared narrative context is not a standing `SHARE` offer in current K92. |
| Answer, callback and relationship offers | `forward_curiosity_block`, `concept_hypothesis_block`, `follow_up_block`, `growth_witness_block`, `self_callback_block`, `aspiration_momentum_block`, `wellbeing_concern_block`, `shared_ritual_block`, `second_thought_block`, `companion_activity_block`, `interest_continuation_block`, `anniversary_block`, `inside_joke_block`, `tension_block`, `appreciation_block`, `reciprocal_vulnerability_block` | Pool or feature-local gates. Concept hypotheses have topical and lull paths. K98 is one answer-earned successor, not the original ask left alive. |
| Novelty and expression regulation | `novelty_block`, `stagnation_block`, `style_pattern_block`, `question_balance_block`, `tease_rhythm_block`, `self_noticing_block`, `vulnerability_budget_block`, `user_reactions_block` | Recent behavior or a specific reaction; novelty runs before stagnation consumes its measurement. Style guidance does not establish content truth. |
| User material and work | `attachments_block`, `seen_image_block`, `running_tasks_block`, `task_cues_block` | This turn's attachments, bounded local vision result, active work and parked results. A task report is not permission to repeat the task. |
| Initiative and own interests | `initiative_block`, `thread_ownership_block`, `wants_block`, `topic_appetite_block`, `pursuit_lean_block`, `taste_lean_block`, `conduct_notice_block`, `concept_learning_block`, `dormant_interest_block`, `tease_ledger_block`, `curiosity_seeds_block`, `idle_seeds_block` | Cadence, relevance, pressure and feature gates. Wants can arm a thread; curiosity seeds uniquely use K92 pre-claim admission. |
| Knowledge and topic register | `knowledge_gaps_block`, `knowledge_grounding_block`, `knowledge_gap_notice_block`, `topic_temperature_block`, `topic_confidence_block`, `earned_familiarity_block`, `user_expertise_block`, `associative_wander_block`, `long_arc_callback_block`, `interest_drift_block`, `curiosity_gradient_block` | Topic-graph, evidence and familiarity reads. A knowledge gap can invite asking or learning; it is not itself a tool call. |
| Final coordination | `live_talk_about_block`, `handling_notes_block`, `stance_block` | Exact admitted Live intent, conditional instructions, and selective stance/shape prose. None replaces tool permission enforcement. |

### Retrieval is broader than a memory list

[inner_life_part1.py](../app/core/session/inner_life_part1.py) owns
`build_relevant_context`; [rag_retriever.py](../app/core/rag/rag_retriever.py)
gathers and annotates hits. Message and document retrieval can contribute
evidence too. Source IDs, dates, inferred-versus-stated phrasing, concept
confidence and hypothesis separation matter as much as ranking.

The T3 builder can mark selected memories surfaced before the eventual model
call. This is a selection/use-count signal, not confirmation of their content.
Likewise a concept's habituation or earned standing must not be confused with
confidence: usefulness and truth are different axes.

K97's current-thread set is a separate **working** representation in
[conversation_situation.py](../app/core/conversation/conversation_situation.py)
and [conversation_situation_worker.py](../app/core/conversation/conversation_situation_worker.py).
It is not another durable memory store. It preserves cited observations apart
from interpretation, replaces rather than accumulates the set, and discards
late observer results. The
[situation provider](../app/core/session/conversation_situation_mixin.py)
joins that state with authoritative world information and suppresses stale or
incompatible claims. An unresolved premise is context today, not a structured
request to the tool gate.

For a named collaborative work, [story versions](../app/core/conversation/story_version.py)
can reconstruct an explicit pitch and a user decision from short dated
remarks. An adjacent rejection can keep a fragment. If you ask to keep just
the setting or sound of a discarded scene, a single clearly phrased place
or labelled sound can supply that fragment from the pitch. She can ask
which detail you meant when the wording is ambiguous. The next scene can
weave it into the action. The scene prompt asks for the image and its
effect on the surroundings, keeping the writers outside the scene while
allowing a specified viewpoint or character. The reader uses the accepted brief separately
from competing pitches, prepending the first fragment if its key words
are absent from the generated scene. A discarded pitch
is available on request. An unresolved choice gets a question. There is
no independent version store.

For a request to combine both writers' ideas in a named piece, the
[shared creation reader](../app/core/conversation/shared_creation.py)
can recover one dated wish from each writer. An explicit project name
can anchor a direct creative reply in that exchange. Another title, a
separate session or an intervening message cannot supply that link.
When a contribution is missing Aiko can ask for it. For two lines the
opinion reader places both dated wishes beside the request. When exactly
one writer asks for a short sign, trace or hint, it can repeat the quoted
detail as the focus for the second line. It keeps the original wording
including the timing. For an explicit imminent start or recent end, the
focus can suggest preparations or traces left behind. A request to keep
people offstage can favor still life. A longer detail stays in the source without being
cut to fit. This uses the existing turn budget and leaves the rest of
the system context separate. Only two distinct lines pass the format
check. The story details and their fit to the brief are model decisions.

For an indoor meeting in a closed setting, a separately stated route in
the same named work can supply a way in. Either writer can establish it.
A proposal leaves access open. Closing one named passage can leave a
different one available.

For a requested update to a named saved draft, [listener evidence](../app/core/world/draft_update.py)
can come from an earlier chat. An intact named passage followed directly
by a specific response can let the update skip an unchanged opening.
The archive is read lazily. Ambiguous feedback keeps the setup, and asking
for the whole work still returns the complete current text.

[Improvisation](../app/core/conversation/improv.py) uses the current reply
slot for an explicit invitation with both roles assigned. Aiko can answer
one line in character and follow a marked turn within three user messages.
A specific request for both parts allows a full sketch. The two performance
modes bypass real tools, and structured replies strip gesture tags. An
explicit out-of-character question can return to ordinary answers.

An explicit swap naming both roles in reverse can follow two unmarked
lines from the user. It needs the matching invitation within three user
turns. Ordinary unmarked dialogue alone does not force acting mode.

A [temporary comparison](../app/core/conversation/temporary_comparison.py)
can pair short labels with tasks within three prior user messages. A later
correction can change the pairing. Straight identification and a two-option
priority question can use a checked answer. A request to play inside the
image can use the opinion reader. These readings bypass real tools. Marked
figurative evidence alone does not establish literal memory or shorthand.

During recall, a recognized leading comparison is labelled separately
from any following report. For a direct ownership question about one
of its images, the existing ownership reader checks literal user accounts
mentioning the item. A separate purchase can supply the answer. A mapping
alone leaves ownership unknown. A correction can use up to three prior user
turns in the preceding six messages to recover the frame. The extractor
also asks for a separate quote for a real statement after the comparison.
At memory admission a correction can inherit an explicit comparison
from up to three prior user messages in the same conversation, including
the preceding extractor window. The cited clause must use an established
label with a known meaning or an explicit correspondence such as
“represents”. Independent facts and statements after a pivot remain eligible.

When asked how a named short work is coming along, the
[draft update reader](../app/core/world/draft_update.py) checks verified
revisions against up to 16 messages in this chat. A named passage followed
by a specific response can support skipping a shared opening. Otherwise
Aiko includes the setup. A request for the entire work includes it too.
This path covers intact drafts up to 580 characters.

Chat reactions use the existing one-shot K32 block. The click carries
the target revision and count. Assembly checks the active conversation,
saved count and current reply, then groups by message and kind. It quotes
up to three distinct replies, with shorter anchors for visible messages
and a delivered gesture label where available. A switch clears pending
clicks. An undo can cancel an unseen click even if older counts remain.
Content or gesture replacements clear the old counts. Rendering or
dropping the block has no relationship effects and schedules no retry.

Direct reaction questions can use a checked answer from the 32 most
recently authored replies with saved reactions in this conversation.
The messages have timestamps but the clicks do not. A general laugh
question also requires a match in the last twelve history messages.
The answer identifies the reply, leaves the precise line open and gives
two examples if more than one reply matches. A button on a delivered
gesture cannot establish that the recipient performed the gesture too.
These reads respect the reactions setting and apply no click effects.

If asked what a reaction meant or which part landed, a single matching
reply in the last twelve messages can point to the speaker's own short
explanation in the following exchange. A clear correction replaces it.
The answer quotes the speaker with any qualifications intact. A report
about someone else's laughter cannot identify the speaker's favorite
line. Without a supported explanation the click still identifies only
the whole reply. A checked answer skips a second tool search.

A first laugh can confirm a single humor register when the text stands
alone. Eye rolls remain ambiguous. Repeated clicks on a reply don't stack
style boosts. A hug click does not grant touch permission. The existing
mood and relationship updates are separate from these style choices.

A laugh applies to the exchange that earned it. When the latest words
suggest a change of tone, the [social cues](../app/core/conversation/social_understanding.py)
can set aside the pending tease suggestion for this reply. Direct requests
and recent banter help identify these turns. A quoted line alone doesn't
trigger the check. The speaker can express concern and still invite play.

On an ordinary text reply with no tool result, the existing
[reply reader](../app/core/conversation/opinion_read.py) can use the current
reply instruction's budget to consider the newest words alongside up to
three preceding messages. It checks a short quote against the latest input
and returns only the spoken reply. An incomplete or unsupported reading
falls back to normal chat. Tool selection keeps its usual instructions and
a completed action keeps its result. The reading creates no standing rule
or new relationship record.

On a new invitation to joke, tease or choose between two named gestures,
the [style reader](../app/core/relationship/reaction_patterns.py) checks up
to 400 original messages over 14 days for that owner. Recency follows the
reply date. Click timestamps are unavailable. Two distinct surviving replies
can suggest a style when each has one clear signal. Laughter can support
wordplay, absurd humor, self-directed humor or invited teasing. Hearts or
hugs on standalone gesture receipts can inform the choice between currently
offered gestures. Mixed gestures, combined speech and action, competing
styles or a withdrawn click supply no such preference on their own.

A direct explanation immediately following a laugh in the same chat can
disqualify that reply as evidence for a particular style. For example, timing
alone gives no credit for wordplay. A contiguous correction takes precedence.
This read adds no permission and makes no permanent preference change.

Aiko can ignore the suggestion. Recent contrary feedback can suppress it.
Standing gesture limits and requests for space still apply at delivery.
The reader uses the reaction, humor and affection switches and withholds
suggestions at the reserved intimacy ceiling. It creates no permanent
preference. Removing a click changes the next read. Earlier mood and
style updates are not rolled back.
Passive engagement still uses the preceding turn.

For a story about people who received different information, the situation
observer can keep up to four user-message IDs in its existing social frame.
On a relevant follow-up the provider reads those messages in order. A telling
with an explicit difference in access and the immediately following question
can also qualify before the next observer run. This uses the existing
conversation-situation setting and T6 block.

On a qualifying turn the main chat model gets the assembled conversation and
a short request for a quoted source and a spoken answer. The runner checks
the quote against recent user messages before releasing the answer. A tool
result or a more specific reply takes priority. A truncated or unsupported
reading falls back to ordinary generation. The private reading creates no
memory or relationship record. A matching quote establishes provenance only.
The interpretation and the speaker attribution still depend on the model.
See the [story reader](../app/core/conversation/story_reply.py) and the
[fictional comparison](../scripts/story_perspective_replay.py).

A named question can also reach across a short aside to a handoff within
the same eight-message quote window. For a directly stated weekday change
and a quoted promise to call, a narrow check can report the last known
day while leaving delivery open. A subsequent receipt takes precedence.

When the user asks whether a whole plan fits, the existing current-reply
guidance can include differences between the stated times or quantities.
For fully recognized schedules, continuous lengths and equipment widths,
Aiko can give the checked answer directly. She offers an earlier arrival
when the activity starts on demand and the user can move their arrival.
Additional conditions such as a transfer keep the whole question with the
chat model. A related follow-up can use the immediately preceding user turn.
For lengths, the check compares millimetres, centimetres, metres and inches
exactly, including the abbreviations `mm`, `cm` and `m`. A width limit applies
to the intact item. If the task requires a larger tool, Aiko leaves its
availability open unless the speaker says otherwise.
For a continuous piece, an explicitly additional allowance on that piece
increases the minimum. An allowance already included in the length counts
once. For an extra length from the same material, compare the total stock
while preserving the continuous minimum for the original piece. A separate
material needs its own supply.
On a question comparing a refundable commitment with waiting, explicit
same-day clocks can establish whether the answer arrives before the
refund expires. Aiko gets the ordering and the difference between
risking availability and committing money. A direct comparison with
explicit payment terms can use the checked reply. Requests for a
recommendation still go to Aiko. Nothing is booked.
For questions about checking two time estimates, the same turn can
compare both against one explicit upper limit. If both fit or both miss,
knowing which applies cannot change that deadline result. A start
time, ambiguous boundary or mixed unit does not establish a finish.
See the [feasibility checks](../app/core/conversation/feasibility.py).

For a direct question about risking a payment, an explicit full refund
and known update time can support a cutoff comparison on their own.
The comparison leaves availability and the choice to the user.

When someone asks whether they chose well, with or without a question
about next time, [decision hindsight](../app/core/conversation/decision_hindsight.py)
can keep a clearly dated warning with the evidence available at the time
or set it aside for the later lesson. The choice may be part of a
sentence reporting its outcome. A bad outcome alone cannot establish
that the other choice would have worked.

When someone asks how to check something and explicitly describes how
a method interferes, the [observation guide](../app/core/conversation/observation_checks.py)
can highlight a less disruptive alternative, including when a check
activates something. An explicit way to see, read or hear the result
can be compared with the action to avoid. On an immediate related
report, Aiko compares the method actually used with the stated effect.
An observation after a change can leave the original state unknown.
The interference can precede the question when it explicitly refers
back to the action. A request for one check can also build on two
possibilities in the previous user turn. No test is run or stored.

For a baseline and two separate trials the [comparison](../app/core/conversation/trial_comparison.py)
can identify a missing joint trial. When the same pair returns together,
Aiko can compare that observation with the individual results. If one
sentence gives different outcomes for the two settings, each outcome
stays next to its setting. A named combination must match both
conditions. A result repeated verbatim in a single trial can also
inform the comparison, including in a compact report of all four
trials with two distinct outcomes. It supplies no underlying cause.

When the user invites alternatives, the [choice reader](../app/core/conversation/alternative.py)
can use a stated aim and a constraint from this message or the preceding user
turn. Aiko can keep a working plan, suggest another way to achieve the aim,
ask what matters or explain what would be lost. A refusal or prohibition
prompts her to consider what remains available. In a private comparison,
an explicit reason can be labelled separately from the initial idea. If
Aiko identifies a missing part in her quote of the user's priority, the
reply explains the loss. Losing a feature of the original method alone
can still leave room for a suggestion. The existing reply slot checks
that the quote occurs in the user's own words. Only the selected line
reaches chat. The quote check cannot establish that a suggestion will
work. This comparison creates no plans or commitments.

After an explicit withdrawal followed by a new aim, only the replacement
can support the priority quote. Earlier constraints remain visible. A
joint requirement prompts a check of whether everyone can participate.
This includes a joint aim stated just before someone declines. For a
direct request to do an activity together and a single named refusal,
the reader can compare the two actions in isolation. It considers
whether one requires the other, including when phrased differently.
A matching refusal rules out the full group. If the activities can be
separated, Aiko can keep the requested activity conditional on willingness.
An unspecified refusal calls for clarification. Only the user's words
can supply the activity in this comparison. More complex joint goals
still use the broader comparison. When the speaker instead wants
everyone's contributions, a separate choice lets Aiko ask to keep the
original work with permission, invite optional written input, or leave
the question open. She can name the material from the cited words.
That choice uses a single matching phrase from the speaker. If a ban
applies to a way of preserving existing material, the reader can consider
whether keeping the original is allowed. A revised request for written
input can still invite a suggestion in Aiko's own words. The check depends
on the reader recognizing what the goal requires.
A request to locate something later calls for a lasting reference, while
exact reproduction calls for checking what an approximation loses. If
the reading cannot cite a source for an explicit refusal or ban, Aiko can
decline to suggest a workaround without another model call.

When a count range falls entirely on one side of the speaker's decision
rule, Aiko can recommend that choice in her own words using just the
figures supplied. A range crossing the boundary can justify one question.

For a comparison of two groups, Aiko can use the counts in the user's report
or a directly related follow-up. She compares total output, output per
session, or the share of sessions with a finish according to the question.
The speaker can give the two observations in separate sentences or on
adjacent turns. If one count is for sketches and the other for posters,
Aiko can give the known sketch count or average and ask for the missing
one. A fresh pair of observations takes precedence over the earlier report.
An hourly comparison accepts minutes, hours or a duration combining both.
A total for a group and an explicit duration for each session give
different denominators. Aiko can give the known rate when only one
group's duration was reported.
Several finishes can occur in one session. When both session counts are
known, the reader checks whether the comparison holds for every possible
distribution of finishes. Three pages in ten sessions mean at least one
and at most three sessions with a finish. Two successful sessions out of
five beat even that upper bound. When the ranges touch, Aiko can say
which side could tie but cannot win. Overlapping ranges leave the winner
open. A follow-up about pages per session uses output counts instead.
A missing denominator leaves the other group's known result available. A group
with zero opportunities has no observed rate. Reports with additional
conditions go through ordinary chat with guidance on the requested measure.
See the [outcome comparison](../app/core/conversation/outcome_comparison.py)
and [paired replay](../scripts/practical_reasoning_replay.py).

For an empty record, Aiko can compare the period asked about with the
period actually observed. A blank visitor book during staffed hours and
empty footage during an outage give different evidence about visits.

For a question about a story told out of order, the current-reply guidance
follows the narrated event times. In a separate story about an earlier
choice, a reason such as “so we could rehearse” can explain the booking.
A suggestion elsewhere in the same remark can still be considered on its own.

For possession questions, the current-reply guidance
can identify the last named handoff and ask which item came back when a
later return leaves both the person and the item unspecified. It
can focus on the moment the user asked about. A small check can answer
possession questions when all the reported actions refer to one object and
one occasion. It can use up to three consecutive recent user messages
with time cues, even when the time comes at the end of a sentence. It
orders the events, carries the last known holder through a proposed
handoff, and recognizes a return by the person who received the object.
An earlier packing detail can arrive last. A promise to return something
or give it back leaves the last known holder in place until a return is reported.
A return settles who has it without establishing where they put it.
When multiple objects are named, it compares only events for the one
asked about. Two matching objects can prompt a reference question.
Unresolved pronouns, possible aliases and unsupported timelines stay
with ordinary chat.
For a reported change of weekday or meeting place, the
[recipient check](../app/core/conversation/plan_recipients.py) can compare
the current plan with the last instruction known to have reached each of
two people. It reads a shared initial instruction, a change communicated
to one recipient and explicit corrections or acknowledgements in up to
three preceding user turns and the question. Correcting whom the speaker
told leaves an independent acknowledgement intact. It qualifies predictions
about where someone will go. Unclear relays, unconfirmed messages and other
perspective questions remain with the existing viewpoint reader.

When one person offers or promises to pass the change on, the last
confirmed instruction still anchors the other person's expectation.
A named person sending a message about the change still leaves receipt
open. An explicit report of receiving the update or a reply confirming
the new day or place can establish receipt. The
question must match the event, and confirmation by someone else leaves
the named person's knowledge open.
See the [timeline check](../app/core/conversation/narrative_reasoning.py).

When a user reports a story's outcome, Aiko can relate it to an explicit
hope or promise in the same message or five recent user turns. A small set
of responses covers shared food and getting selected for a programme or
set list. These can acknowledge two stakes or a released promise. Other
related endings use current-reply guidance.

A short request for a repeat can be encouraging when both the requester
and the work match the storyteller's hope. Otherwise the reply can
enjoy the request on its own. If the speaker gives a reason for asking
again, a short reaction can acknowledge that explanation without
inferring enjoyment. The check uses a direct hope in the same message
or preceding user turn. Questions, quoted hopes and ambiguous pronouns
stay with ordinary chat.

A reason expressed as “so I could” or “in order to” can also explain why
an update matters. When a recent reason and the update share a subject,
the [story stakes check](../app/core/conversation/story_stakes.py) can
pass the aim separately from the news to the existing reply reader.
An intermediate step leaves the desired experience open. A change of mind
or a shared word describing a different subject can leave just the news.
For a simple departure, opening or approval the reader can express hope
for the stated aim. A contrasting clause or explicit cancellation can
instead carry the news, even if it uses different words from the goal.
These reactions can stand on their own without a follow-up question.
The reader checks the model's quote against the update itself. An invalid
reading falls back to ordinary chat. This uses the current conversation
and writes no long-term record.

If Aiko has voiced a worry and the speaker offers a way out, the opinion
reader can consider whether it helps. For an explicitly qualified offer,
it reads the proposal alongside what the speaker said before and after it.
It checks a quote from that account, judges whether the prerequisite is
confirmed, pending or lost, and separately decides whether Aiko feels any
relief. Short replies express those judgments. An immediate question about
her feelings uses the original exchange again.

A short report of a possible exit, ride or backup followed by a direct
question about how it feels can also invite this reading. Her own recent
worry is required. The report need not promise that the option will work.

When an agreement gives someone a confirmation deadline and assigns a backup,
Aiko can compare the reported confirmation time with the cutoff. “By” includes
the cutoff and “before” is strict. A report that someone still hasn't confirmed
only covers the named party through the time of the check. If the last check
was before the deadline, seeing a later clock time leaves a gap. Aiko can
ask whether confirmation came in time. When the reported window is still
open she can explain both possibilities. An explicit check past the cutoff
settles responsibility even if a later confirmation has no timestamp.
A corrected confirmation time replaces the earlier time while keeping
independent checks. Reading a message by the deadline establishes timely
confirmation. Reading it later leaves the arrival time open. Two possible
times settle responsibility if both lead to the same branch.
A proposed late offer leaves the original
agreement in force. A joint acceptance can change it. A question about actual
delivery uses the reported outcome even if the confirmation time is unknown.
See the [agreement check](../app/core/conversation/contingency.py) and the
[fictional replay](../scripts/narrative_reasoning_replay.py).

A direct question about where to meet can use a two-location agreement
phrased in the present tense. The answer follows the place selected by
the agreement, without claiming anyone has already gone there.

For less structured accounts in one message, the existing opinion
reader can ask Aiko to cite the relevant words before answering a
question about two dates, attendance from a sign-in sheet, or the
availability of a counted group. Only the statements before the question
can supply the quote. Comparing dates requires both excerpts in order.
The model chooses the wording and conclusion. If a quote fails the check,
ordinary generation can still answer the question.

For questions about an apparent disagreement, Aiko can compare each
speaker's stated milestone with their date or time. A missing definition
can prompt a focused question. A speaker's guess about what someone else
meant can support a conditional answer. A later report of that person's
own explanation can settle the meaning while leaving the disputed date
open. The reader can use up to five preceding user turns for a follow-up.
Either speaker's explanation can come first. If only one meaning is known,
Aiko can ask about the missing one. A matching explanation with a final
“too” can still refer to the same event. When labels or speakers change,
or additional evidence needs interpretation, ordinary chat takes over.
See the [meaning comparison](../app/core/conversation/meaning_disagreement.py).

On the next ordinary reply, [exchange context](../app/core/conversation/exchange_context.py)
can separate a lighter mood from an explicit repair after an apology,
the target of a complaint from its intensity, and enjoyment of a debate
from agreement. It uses the two adjacent messages, skips intervening
tool calls and adds guidance to the generation copy only. It never writes
relationship state or changes the evidence required for a lasting repair.

The same exchange can help Aiko distinguish appreciation for speaking
up once from a request for future pushback, or give someone a starting
phrase without choosing their topic. A one-off choice can coexist with
a stated usual preference. An explicit change can stand on its own.
For an avoided activity mentioned after a workaround, the progress
reader checks the action and object before highlighting a change.
Two introductions in one message can also flag an ambiguous first
name in the next update. An earcon in an otherwise supported reaction
is stripped before the quote check.

When someone reports getting Aiko something, she can imagine its use.
The report alone leaves physical contact and the giver's motive open.
An earlier interest can be relevant without establishing that the giver
remembered it. A brief reaction to a find can also use a visible interest
of Aiko's in the [observation reader](../app/core/conversation/independent_association.py).
The reader still checks for claims of personal access. An earlier open
commitment keeps its own rules. No new retrieval or generation pass is
needed for these distinctions.

Either account can put a date before or after the event. An explicit
reference to the same object with the same actor and action can support a
conditional conflict. Repeating an object alone does not establish that
both speakers mean the same occurrence.

Aiko can follow the news in a shared recording, photo or piece of writing while
keeping track of who passed it along and who made it. A later credit question
can use the preceding account, including an explicit creator. A plan to make
something still leaves completion open. The existing reply reader checks a
quote from the user's account and lets Aiko choose a response to the news.
On a direct authorship question it distinguishes a creator credit from a
handoff. An incomplete reading falls back to ordinary chat.

An empty record can support a conclusion about the period it covered.
For a recognized visitor log or feeder camera, Aiko checks whether recording
was optional, continuous or interrupted. A reported visit during a gap can
coexist with an empty record. Broader questions about a missing trace can use
ordinary reply guidance. See the [coverage check](../app/core/conversation/missing_clue.py).

For a direct question about who was there, Aiko can also compare the
group being asked about with an explicit sign-in rule. A visitor log
can leave staff unaccounted for. The check preserves the named group
when guests or visitors sign in. A record explicitly covering everyone
supports a stronger conclusion for the recorded period. A conflicting
report or an additional qualification leaves the answer to ordinary chat.

The same reader handles direct questions about an unanswered message. It
can distinguish an invitation that asked for acceptances from one that
asked for declines, and keep the actual headcount open in both cases.
It can read the speaker's account (“I asked anyone who could make it to
drop me a line”) or the invitation's own words (“If you can't make it,
just give me a shout”). The rule, a deadline update and an empty inbox
can arrive in separate messages. The reader checks the current message
and up to two preceding user turns in order. A fresh instruction can
replace the old one. A different invitation can prompt a question about
which rule applies, and a stated in-person confirmation still counts.
“Let me know whether you'll be there” asks for either answer, so an empty
inbox leaves both acceptances and declines unreported. The order of updates
also matters. If the speaker last checked before reporting that the deadline
passed, later replies are unknown. A fresh “still no replies” settles the
inbox status through that check. A rewritten invitation can change both
the requested response and the deadline. A check before the rewrite
leaves later replies open. Withdrawing the request for replies leaves
attendance open and preserves a separate in-person answer.
For a review with an explicit agreement about silence, it checks whether
the review closed and repeats the agreed scope. A request for feedback on
its own leaves clearance open. Qualified or unfamiliar accounts can use
ordinary reply guidance.

For a group choice, Aiko can intersect explicit weekday or film lists for
everyone mentioned or a requested subset. She keeps tentative changes
separate from confirmed availability, applies stated withdrawals, and
identifies a missing participant's list. An extra day or film preserves that
person's earlier choices. An explicit restriction replaces their choices,
including tentative ones, before Aiko checks the group again. If a previously
confirmed option becomes a maybe, only that person's answer for that option
changes. A later confirmation or withdrawal settles it. A follow-up can
change which people to include without losing their earlier answers.

A named participant who might be free on a weekday leaves that day
tentative. Being free after all confirms it. Saying they would prefer
a particular day leaves their availability alone.

When the question gives a group size and two people have provided lists,
another person's first tentative offer or confirmation can fill a place
in that group. Aiko checks the count and who is included before giving
a shared option. A preference or withdrawal alone cannot introduce a new member.
A direct confirmation of the same day immediately after a first withdrawal
can supply that person's availability in a counted group.

An explicit preference belongs to one participant. Changing or withdrawing
it leaves availability and outstanding conditions alone. If several choices
work, Aiko can name the relevant preferences, including conflicting ones.
She leaves out preferences from people outside the requested group.

A condition such as “if the room is available” belongs to one participant
and one option. Aiko mentions it only when that option could work for the
requested group. An update without a weekday can qualify a person's sole
remaining day. For “everyone except” a named person, only the remaining
participants' constraints apply. An unlisted name leaves the intended
group open. Confirming attendance settles their answer without proving
what happened to the condition.

An indirect update can change the status of a condition without settling
the person's answer. If one live offer matches both the subject and the
property being reported, the reader keeps the latest report with that
offer. It can handle service cancellations and restorations, whether
something works, and whether a place is available or open. A later group
question still filters by the people and options involved. A direct
confirmation or withdrawal supersedes the pending offer. Ambiguous
matches, unsupported wording and competing conditions use ordinary chat.

For a standalone update the existing reply reader makes one short model
call. Aiko can simply react or choose to express hope, wait or ask. The
reader accepts brief expressions of feeling and builds any reference to
the person and option from the speaker's offer. It checks sentence openings
in up to three recent assistant replies and avoids another question after
a recent one. An invalid reading gets a short fallback that leaves the
outcome open. A similar report about a different subject can get a reaction
to the news alone. Direct group comparisons still use checked replies.
See the [group comparison](../app/core/conversation/group_options.py)
and the [fictional comparisons](../scripts/everyday_reasoning_replay.py).

When a time question refers to a clock value in the current or preceding exchange,
current-reply guidance asks Aiko to give the listed time for the requested event.
For a direct format question about one source reading, the existing practical
answer path can compute its 12-hour equivalent. If the source omits the event's time
or leaves a necessary AM/PM distinction open, she can say which detail is missing.

When the speaker asks whether a named project served its purpose, the
[project check](../app/core/conversation/project_purpose.py) can compare a
single original aim with a completion report and subsequent updates.
A later explicit account of the intended group using that project can
supply one example. A correction can withdraw it. Plans, delivery and use
of a similarly named project leave the benefit open. A pronoun on a later
turn needs conversational context.

A question about what catches Aiko's eye can draw on her observations
from separate days. The [visual detail reader](../app/core/conversation/eye_for_detail.py)
looks for a reason within each observation and skips reasons she denies
or attributes to the speaker. For a simple list it can choose a present
detail that fits those reasons. A description of where something used
to be doesn't establish that it is still visible. More involved requests
go to ordinary chat with the relevant observations when available.

If a completed reply disappears inside an unfinished correction tag, the
existing plain-words retry can ask once for a fresh reply. It leaves out
the discarded words, never repeats a tool pass and skips interrupted or
truncated streams.

A short text update pointing out a first can get a brief reaction. A
question about its visible condition can instead prompt a request for
a description. A how-to request retains the ordinary help path. The
text-only reader steps aside when the latest turn contains an image.

For a brief report of finally doing an activity, the previous speaker turn
can supply an actual obstacle. A matching report of putting it off gives
Aiko room to notice a change. Otherwise a simple reaction can leave the
significance and feelings open. The existing reply reader owns this choice.

A personal goal can still matter after a partial attempt. The milestone check
compares each reported action with the speaker's own goal, including how they
wanted to do it. An earlier success can retire that connection. A condition
attached to a different person's effort or another task in a separate sentence
cannot complete it. Aiko can still acknowledge the occasion on its own.

When someone downplays their part in a quiet outcome, the milestone path can
bring a dated remark about their own earlier preparation into current-reply
guidance. The current or immediately preceding update needs enough context to
identify the occasion. A plan, someone else's preparation, or a later correction
can withhold the offer. Aiko decides whether to credit the work, and the
outcome's cause stays open unless the speaker supplies it.
The existing reply reader can acknowledge the preparation using the speaker's
own action or simply react. If she skips credit, a brief opening reaction
can stand alone when the rest speculates about the effect.
The reader looks for the speaker's action and the occasion in the same
sentence. It can pick that sentence out of an account with several actors.
An explicit purpose can help identify the event, and credit stops at the
action itself. For a plain time reference, only clear setup actions such as
testing or packing qualify. When the evidence points to a plan, another
person or a correction, a short reaction can stand alone even when the
account is from an older conversation. A direct report from beneficiaries supports
acknowledging their feedback. A correction about how things happened can
stand on its own. Neither path adds a witness or an imagined consequence.

When a question names a shared routine and weekday, the routine reader
checks both before looking for a change. It can ask which routine the
speaker means if two activities share the day. An explicit replacement
can lead to a later account of what survived, even when that account
mentions only the new activity. The reason for the change alone doesn't
identify its replacement.

When someone considers changing a routine to save time, effort or money, the
routine path can offer their own earlier account of what they valued about the
activity. It checks the named activity and any explicit weekdays. Aiko can ask
whether the valued part would survive or simply acknowledge the saving. A
general request for her view can use a value the speaker named in the next
sentence of the same remark. The speaker's words ground a question about it.
If the speaker describes a replacement, the opinion reader can respond to the update
in their latest words. A linked later correction also retires the older concern
from this lookup.

For a direct question about what the change would cost, a named routine
can distinguish two activities shared with the same person. The comparison
keeps the action and its object together. Continuing one part of a shared
activity can leave the rest open. A change to another routine with that
person needn't retire the original account.

An everyday report that gives something an invented rule per item can invite a
short playful reply. The reader can add one consequence and give the speaker the
floor. A stated monetary toll can retain its exact amount and unit. An explicit
turn back to a practical question gets its own reading so the joke can end.
If the speaker explicitly ends the joke and supplies both a real-world fact
and a question about it, the reader can answer from that turn alone.

After a playful rule or a single subject speaking in a joke, an explicit
switch back to reality can still refer to that subject by pronoun. For a short question
such as "Jokes aside, can it really ...?" the reader carries the subject
from the preceding user message into the question and leaves the fictional
rule and Aiko's banter out of the model input. The same read distinguishes
feelings, ordinary functions and features that depend on the particular
item. Multiple subjects or a question explicitly inside the story keep
the ordinary conversational context. Asking what to read, sing, play or
tell it next, or requesting a specific kind of performance within that
premise, can invite a playful title.

A question that pairs a recollection of Aiko's own action with a hypothetical
can also use the opinion reader. Its private response separates the remembered
action from the invented consequence. It checks the speaker of earlier dialogue
and the provenance of factual self-memories already in the prompt. A question
about the past is insufficient evidence on its own. Aiko can acknowledge a
gap and still write her own punchline in that turn.

For an ordinary invitation to choose what she would offer someone, the same
reader can ask for the proposed object and one fitting detail. The delivered
line phrases it as an offer. The choice can reflect a remembered object or
something she has just imagined.

When the person makes a case and asks which alternative Aiko would pick, the
opinion reader asks her to choose for that occasion, using her earlier reason
and whatever new reason the person offered. A reply such as “I'd vote because
everyone gets a say” can establish her position when voting was one of the
named options. An invitation to combine methods still leaves room for a
compromise. If Aiko expressed a concern about an idea, a short "what if"
about the same subject can revisit whether a change addresses that concern.

For a follow-up asking her to choose again, a brief demand to agree on
an established alternative is left out of both the private comparison and
the fallback prompt. The question stays, and the stored message is unchanged.
When the person offers a reason, the reader checks the earlier basis against
Aiko's last reply and the new point against the words before the question.
The two reasons can favor the same option. Aiko decides which matters more.

For a possible benefit, she can weigh both reasons, give her own choice
and keep the benefit she names with its option. The requested wording
leaves actual use and outcomes open.
A short "come on, just pick" demand can be set aside while a reason or
qualification stays in view.

An uneven comparison can weaken an explanation while leaving a separate
personal reason intact. If asked about both, Aiko can retain her own
previously stated reason. A direct update about one or both options can
prompt reconsideration. Offering samples for both establishes that both
offers existed. Sales alone leave people's reasons and broader tastes open.
When a shared condition is followed by a question about overall preference,
the reader can quote the speaker's short comparison intact to keep the
observed result with the correct option.
One person's preference cannot speak for the group. When Aiko keeps a
choice under pressure, her own reason can carry the reply without attributing
feelings to the other participants.

Explicit requests for an independent first impression, a fresh look at an
earlier preference, a pattern, a passing inclination or an interrupted
thought can use the same [opinion reader](../app/core/conversation/independent_view.py).
The reader checks a quoted detail against the exchange. Aiko's previous reason
must come from her own last reply. When resuming an idea, the source must be
one of her own messages. The private comparison can leave out a standalone
demand to agree. The saved exchange stays intact. A matching quote alone
cannot establish that a test applies in a second setting.

When asked for her own choice between two quoted works, Aiko can read
both without a standalone A/B or ordinal vote. The ordinary fallback
gets the same comparison. The stored message keeps the vote, and a
reason, audience or editing request stays visible. The opinion reader
compares the writing and checks its excerpt against the supplied works,
allowing enclosing quotation marks. Neither choice is preferred by code.

When direct recall is enabled, a standalone question about why Aiko changed
her mind on a named subject can retrieve her own explicit change and reason
from one message. The lookup uses the existing 180-day, 1,500-message owner
window. Distinct matches call for clarification. An adjacent event by itself
doesn't establish the reason. No additional background worker is involved.

During a shared puzzle, a short request such as “Just a nudge” can use the
clue from the preceding turn. For a recognized clue the hint draws on its
wording. A crossword can also use its supplied length and crossing letters.
If the speaker asks for time, Aiko gives them the floor. An explicit invitation
to guess can switch her role one turn after a hint. These invitations are local
to the exchange. A one-hint request following a short question can draw
on its wording too. When someone describes working on a puzzle themselves,
the question inside the puzzle can be part of their thinking aloud.
If an active recalled request asks to finish puzzles unaided, a short
embedded clue can be left out of the generation prompt for that turn.
The original conversation still contains it. A new hint or answer
request keeps the clue available.

An explicit switch to a different puzzle can require a new clue. When a
single crossword clue has a parenthesized length and the speaker asks
for a guess or the answer, the opinion reader compares possible words
against the defining detail of that clue. Only its selection can reach
chat. The length check never promotes a discarded possibility. Aiko can
pass. A clear request for a moment during the puzzle gets a short
acknowledgment without a hint. Additional constraints or a request for
an explanation stay in the full conversation.

When the speaker asks for her view on an idea, Aiko can try it on an imagined
case. An immediate follow-up such as “Even if it’s sealed?” can change that
case without repeating its name. The opinion reader checks the proposed change
against the speaker’s words and the earlier reason against Aiko’s own reply.
She decides whether the change addresses what mattered to her.

A standalone explanation of a personal convention can invite Aiko to try it.
The opinion reader grounds her example in the speaker's wording. If they accept
or correct her example and ask for another, the original convention still
applies. For a rule with an explicit before, after or until clause, Aiko can
choose an imagined setting or simply acknowledge the convention. The reader
keeps the speaker’s mark and condition together in the reply. When the next
turn supplies candidates and asks which gets the mark, the reader compares
the observations with the condition. It can ask for a missing fact.

If the speaker gives an exception with the examples, the comparison
retains the original mark and checks the quoted exception against the
update. The exception can leave no qualifying example.
Aiko can invent an object to try other rules on. If she draws on a
personal detail about the speaker, the reader asks for their own words and
checks the quotation. On a new rule her earlier guesses are left out of that
reading. When Aiko invents a scene, she frames the setting as imagined and can
say in first person how she would apply the rule. An observation the speaker
shared stays attributable to them. A direct request for a deliverable takes
its usual chat path.

When Aiko recently expressed both anticipation and a specific concern about
a shared situation, the current-reply reader can use the speaker's update to
weigh what changed. It checks the cited words against their report. On an
immediate follow-up it can look back past Aiko’s own reaction to the result.
This uses recent dialogue and adds no relationship grievance or reminder.

An explicit offer to leave early, stop or switch can also follow a concern
Aiko voiced on its own. The reader compares her words with the speaker's
offer and lets her judge how it feels to have that choice. An immediate
question about the offer can reuse those two sources.

When a practical question interrupts something Aiko was looking forward to,
she can use the facts supplied to answer it directly. If the speaker later
returns to a missed pleasure, the reader compares their report with Aiko's
own recent words. She can acknowledge their disappointment or share what
she had been looking forward to. For the latter, the reader reuses her
original description in the past tense. Finishing the interrupted task
alone supplies no further outcome.
Nothing schedules a later mention. A simple timetable question that repeats
the event in an explicit listing can return the printed time directly.

An invitation to give a view on a new schedule or similar change can use
the routine reader. It pairs the speaker's update with dated remarks about
the activity that ends or continues. Speaker labels let Aiko distinguish her
pleasure in hearing someone's stories from their pleasure in the activity
itself. For an invited reaction, the reader checks the words about what
happens to the activity. An attached qualifier such as “might” in “might
end” stays with the cited change. Aiko can still respond to the benefit
alone when that is what she wants to share. An extra hour of sleep tells
her nothing about the time available for another breakfast. If the speaker
adds that eating at home might fit, even on the next turn, she can take
that possibility into account while leaving the decision with them.

When someone names the act they are rooting for and reports that act's win,
the story-stakes reader can keep the reply on their good news. A later
question about what Aiko would replay can draw on her own dated reasons.
Celebrating the result alone supplies no personal preference. A separate
reaction to the work in the same message can still count, with its original
qualifications available to the reader.

When someone shares a short result and says how they feel about it, the
opinion reader can respond to the result alone. The speaker's previous
message can supply a missing detail. Another complete announcement and
Aiko's own guesses are left out of this reading. The reader checks the
quoted news against the current message. Aiko can share the excitement
or recognize a worry without assuming what the person applied for, won
or was offered. The broader celebration guidance leaves the work involved
and what comes next open unless the person supplies those details.

When a later sentence announces an event is on or has been approved, the
ordinary reply reader can focus on the announcement and any action the speaker
reports after it. An explicit change of subject can leave the earlier detail
out of that reading. A reference back can keep it available. Aiko chooses
which part to react to, with a whole sentence from the update as evidence.
For a bare announcement, a grounded part of her response or the literal status
can carry the reply when a draft imagines a scene. If the speaker reports their
own action, Aiko can refer to it directly or offer a fresh comparison in her
own voice. With just the news, she can also ask how the speaker heard or feels
about it. The reader sees her recent opening and can choose another approach.
This uses the existing turn reader and requires no recall search.

For a celebration the same call can privately notice a concrete detail from
the speaker and draft two short reactions. Aiko decides whether to say
anything about it. The private observation supplies no evidence, earns no
score for repeating words and never gets appended to her reply. A direct
request to skip the details favors the brief draft when both rank equally.

When people share an activity, Aiko can enjoy that they did it together
without assigning individual parts. If the speaker describes separate
contributions, she can acknowledge those too. The same guidance applies
when the news includes a plan or worry. A few common expressions of
company in the speaker's own statement invite a group reaction. The
reader checks for negation and ignores quoted instructions. It also
prefers a draft that avoids putting Aiko in the group or judging how
someone looked without support. These are preferences between drafts,
and no participant list is inferred or stored.

When a short account invites listening, Aiko can respond to the person
telling it without naming a feeling for them. An explicit vent, silence
in a personal story or several reported feelings can use this reading
if no more specific reply has taken priority. The listening and reassurance
signals suggest how to respond. They supply no evidence of an emotion.
When someone clarifies an earlier guess, Aiko can also acknowledge a
feeling that came with the clarification. Both readings compare two short
drafts in the existing turn. A direct attribution is stronger when the
speaker actually named that feeling for that person. Aiko can express
her own reaction either way. These English cues only rank alternatives
and cannot interpret every paraphrase.

When someone simply reports finishing something, Aiko can express
interest without deciding how satisfying it was. For a short update
ending in a duration, the reply reader presents the event and elapsed
time separately in the speaker's words. Aiko can ask herself what
reaction would still fit whether the task was easy or hard. When someone
describes the work directly, she can acknowledge it. The same distinction
applies when an answer clarifies a previous question. Direct praise for
hard work is compared with the person who did it in the account. Finishing
quickly supplies no measure of skill, and spending longer supplies no
measure of dedication. These readings reuse the current reply slot and
the two drafts from one generation. They add no memory or scheduled work.

The [reader](../app/core/conversation/result_news.py) weighs whether the speaker
described the work, its duration, a definite plan or someone else's reaction.
It prefers a line that keeps those details grounded. A possible next step
doesn't establish a commitment. If both drafts add unsupported context, a
standalone celebration Aiko wrote can carry the reply. The reader also
favors a statement over a question. A short echo of the speaker's words
followed by a reaction can carry delight without asking for an answer. The
reader compares openings and endings with Aiko's last three replies. A repeated
standalone exclamation can drop out when a full reaction follows. This
comparison uses the current history and stores no additional state. It
cannot verify every paraphrase. A worried update keeps its own single
response so the concern gets room.

The companion persona treats a newly invented joke as an invitation to play
out one consequence. The speaker can change the premise or turn to a practical
question on the next line. An established shared joke still follows its usual
inside-joke path.

For a direct request for Aiko's impression of creative work, or a comparative
prediction revisited in light of a new detail, current-reply guidance can ask the
chat model for a short reply grounded in source wording. On a plain choice between
two quoted works, the reading sets aside a standalone “I like the first/second”
vote. The saved message keeps the vote, and a reason or constraint stays in the
reading. For a revised prediction, the model sees both the earlier exchange and
the new detail. When the model judges that an explicitly unequal condition
weakens its explanation, the reply names that condition in the speaker's own
words and leaves the cause open. A completed reading can supply the spoken reply. An unusable
reading falls back to ordinary generation, and a tool result takes precedence.
When someone invites Aiko's take on an idea, the same reader can try it on one
concrete example. The speaker's wording sets the scope, including whether they
are describing a personal pleasure. A variation can refer to an object by
name when that name belongs to the preceding idea or stated wish.
A change in what something contains can matter separately from a change
in presentation. Its effect depends on
when the earlier concern applied. An immediate suggested variation can draw on
the preceding exchange so Aiko can see whether her original reason still holds.
The reading takes its supporting quote from the current message.
When someone counters a reasoned preference, the same reader can weigh their
reason against Aiko's preceding words. Aiko may hold, qualify or revise her
view. When someone asks what changed her reading of a work, the taste path
looks for a matching original exchange, including who said what. Competing
exchanges can prompt clarification, and a final preference alone leaves the
origin open. For a fresh choice, a later preference explicitly tied to a kind
of work can give way to an earlier general reason outside that scope.
For a fresh pick between two short named options the reader can return
the choice and a quality Aiko likes about it. This keeps the explanation
focused on her taste when little is known about the new work. When
two passages are introduced as “in one” and “in the other,” the reader can
choose between their actual words. A reason attributed to Aiko in that reply
must come from her own selected remark. See the
[opinion reader](../app/core/conversation/opinion_read.py).

When Aiko has just described a mental image and guessed its cause, a matching
update can invite her to reconsider the guess. A direct question about
whether the image still fits can follow that report. The update itself
must establish the subject, and uncertainty can survive the question.
She decides whether she still likes the image. An explicit question
later can retrieve up to 1,200 characters
of dated remarks from the speaker's permitted history. The reader distinguishes
Aiko's association, the reported cause, and each person's latest stated reaction.
For a multipart question it can quote a short factual statement directly and
acknowledge a missing reaction separately. A tentative account leaves the cause
open. This uses the existing turn guidance and adds no scheduled work.
The taste proposer describes what Aiko enjoys discussing. A conversation
about an experience alone cannot establish that both people took part.

When someone names an album and says how far they listened, the shared media
context can carry that progress into a later conversation about the same title.
“I listened through track 3” establishes the first three tracks in order.
Playing one track on shuffle establishes no such boundary. The listener can
correct their progress or ask Aiko to stop tracking the album.
For a direct listening-record question, the existing reader checks the
requested value against the listener's account. A confirmed track answers a
progress question. A performer needs a credit on that recording. An earlier
guess from Aiko or a name attached to a different release leaves the artist
open. Ordinary discussion of the music keeps its conversational reply path.

Switching directly between albums retains the previous album's
bounded references in the same record. An explicit question about the
artist on that exact title or how far the listener listened through
it can use those references without switching back. A named credit
can update that record. Returning to the album with a new progress report
applies the new listening boundary. A third album evicts the oldest.
Stopping tracking or switching to a book or show clears the extra slot.

For a named show or book, the same media thread can retain a stopping point
such as “partway through chapter 6” or “12 minutes into episode 4.” Only a
reported position supplies a minute mark. The length of a break leaves the
last known position in place. A correction replaces an earlier finish,
even after the correction leaves the recent discussion window. A plan to finish
later leaves that point in place. A direct “Where did I leave off?” question
that names the work uses the person's last reported position. Older records
still supply their existing progress boundary and discussion.

A show or book bookmark also points back to the person's progress message.
Aiko can use an event described there or in their immediately following
message explicitly about the pause. A later correction moves the bookmark
and its evidence together. When asked what was happening, she can recall a
described event or say that the position is all she knows.

A completion question such as “I finished episode 4, right?” leaves the saved
bookmark in place. For a direct check about a particular episode or chapter,
the practical-answer path can confirm a reported finish, give the last partial
position, or acknowledge that Aiko has no confirmation. If the bookmark has
no matching entry, a recent explicit user report about that work can supply it.

### Following an episode

“We're watching episode four of Paper Comet”, “I'm on Paper Comet S02E04”
and “We paused twelve minutes into episode four” use the same local bookmark
in typed chat and finalized speech. A title in the preceding turn can carry
into an episode answer. An implicit update needs a recent local reference.
Name the show again after a topic or session change. The viewer can say
“Stop following this show.” A per-user record keeps up to six displaced
shows in addition to the active media thread. Each has up to four exchanges
and twelve completion reports. Changing seasons resets that show's evidence.

The numeric ceiling retained for compatibility isn't proof of viewing.
Starting episode 5 leaves episode 4 open. Finishing 5 confirms that one
episode. “We're caught up through episode five” confirms a run. Rewinding
or correcting a position retires later evidence, including during a lookup.
Older records without a completion source cannot authorize a lookup.
Repeated episode numbers, unusual editions and informal language can be
ambiguous. Check the displayed bookmark before connecting a source.

On a recognized show discussion, the media provider supplies a bounded
context with the persona, reported position and attributable conversation.
The ordinary history, general search tools, recall and optional offers sit
out that turn. For interpretation the prompt substitutes “the show” for the
title to reduce spoilers from model knowledge. The original chat and bookmark
keep their wording. Aiko can offer a theory, reconsider it or respond just to
the moment. A show's events, the viewer's observations and Aiko's guesses
carry different weight. A chat report gives her no video or audio access.

#### Optional sources

1. In **Settings → Memory → Knowledge → Shows and episode sources**, enable
   **Match anime automatically** once if you want online matching. Conversation
   web search also needs to be on. Then say “We're watching Fruits Basket,
   episode four.” Aiko can ask which adaptation (“The 2019 one”) and which
   season (“The second season”). You can include both up front with
   “We're watching Fruits Basket (2019) season two episode four.” If the
   title alone needs correcting, try “It's called Fruits Basket.” Answer
   right after her question. Moving on leaves the match open.

   This is off by default. Local aliases use a series ID. Other titles can
   go through the public search privacy check to [TVmaze's show search](https://www.tvmaze.com/api#show-search).
   Only the extracted title is sent as the search term. Automatic matching
   checks animated entries for an exact name after case and punctuation
   normalization, then checks the season list by ID. Only numeric choices
   and episode counts survive in the metadata cache. Fuzzy suggestions,
   plot summaries and episode names never enter the matching conversation.
   One version and one season need no question. Mention a different season
   explicitly when switching. Manual series and season settings take
   precedence. Use those for a different listing or translation. Keep
   specials, split seasons and absolute numbering unlinked if they don't match.
2. With conversation web search enabled, a relevant question about a
   confirmed finish can use the free [TVmaze episode API](https://www.tvmaze.com/api#episode-by-number).
   Requests send the public show ID, season and episode number. These can
   reveal a viewing interest. The episode request sends no chat or search
   string. Neither path requires a tracking account, key or background
   polling. A request may add latency. “Don't look it up” skips both
   requests on that turn. Disconnect a series or clear all permissions
   in the same panel. Turning off automatic matching removes automatic
   links and resets per-title exclusions. Manually linked series remain.
3. For a precise pause, optionally supply a matching UTF-8 SRT or WebVTT
   file under 500 KB. Confirm the cut and timing yourself. The Aiko server
   accepts plain numbered or unnumbered cues with full hour timestamps.
   It keeps at most two lines from cues entirely within the last 30 seconds
   ending at or before that minute. A cue straddling the pause stays hidden.
   The reader stores one excerpt per viewer outside the document index.
   Advancing the bookmark makes it ineligible. Forget it in the panel.
   Neither speaker identity nor silent action follows from the subtitle.

TVmaze data is credited under [CC BY-SA](https://www.tvmaze.com/api#licensing).
The isolated SQLite public episode cache keeps an eligible opening sentence,
source URL, lookup coordinates, retrieval time and response hash. Reuse lasts
one day for hits and five minutes for misses. Requests back off on 429/503.
Source text can reach the configured chat model. Direct excerpt replies remain
in chat but are excluded from worker transcript formatting. Disconnecting a
source doesn't delete chat or previously cached public entries. Idle searches
skip recognizable plot questions for tracked titles. A provider synopsis
may be incomplete, and recognition and model behavior cannot guarantee that
every spoiler or unsupported inference is caught.

## Gates, arbitration and assembly effects

The per-topic expertise estimate learns from the person's own wording.
Quoted speech, common pasted attributions and requests for a particular
audience or plain language can be skipped. An explicit request for simpler
language also bypasses the depth hint for that reply. The existing estimate
stays available on later turns.

With opt-in taste candor enabled, the existing stance offer omits the
opinion while offering a chance to ask. An immediately adjacent affirmative
answer to an actual permission question in the same chat can surface the
unchanged taste for up to 30 minutes. A decline leaves it out. The 14-day
cooldown counts offers, including ones she chooses to skip.

A disclosure boundary can support a voluntary decline and a less personal
alternative. On the next turn in that chat, a repeated request can get an
ordinary public example. It does not authorize exposing a private detail.
An unrelated request can be answered directly.

### Cue admission and consumption

[cue_accounting.py](../app/core/proactive/cue_accounting.py) owns `CueSpec`,
`CuePolicy`, gap ordering and decline vocabulary.
[cue_producer.py](../app/core/proactive/cue_producer.py) selects available rows;
[cue_pool_mixin.py](../app/core/session/cue_pool_mixin.py) owns claims and
post-turn settlement.

1. Production fills a policy-sized inventory; a stocked shelf can correctly
  leave its producer idle.
2. Availability checks pending state, TTL and `not_before`. First claims can
  be cadence-blocked while a retry remains available.
3. Provider predicates decide topical or situational eligibility. Semantic
  ranking chooses among admitted rows; it does not authorize an excluded row.
4. During assembly, `take_pool_cue` stages its row in an attempt-local context.
  Only final included text in the registered destination block commits the
  surfacing and post-turn registration. Retries and previews leave it unspent;
  repeated claims of the same row within an attempt commit once. Standalone
  callers retain immediate behavior. Surface-time producers are a separate,
  still-eager recording path.
5. Post-turn matching checks subject evidence using the policy's lexical or
  semantic method and assistant-only or whole-turn scope.
6. A match becomes `used`, or `awaiting` for an answer-required cue. A miss
  retries or expires under bounded counts. `either_party` cues can resolve
  when the user raises the subject without prior cue surfacing.

The gap mutex is local competition for a lull, not a universal prompt
allocator. `concept_hypothesis` can ride the current topic without spending
that gap slot. K98 additionally checks session, quiet mode, current topic and
decline at the shared claim boundary, including exact-ID Live claims.

### What K92 currently decides

`_OFFERS` maps block names to stances, then `decide` computes desire, a hard
interruption ceiling, and the permitted rung. Brevity and sequencing are
separate outputs. Registration order breaks same-stance ties; the decision
does not compare the evidence or substance of every offered sentence.

`_render_stance_block` stores the assembly-time decision. `render_block`
emits prose only for following, brevity or sequencing. Therefore a recorded
`SHARE` is **not** proof of either an explicit final `SHARE` instruction or
a shared observation in the output. Most losing steers are still present.

The phase-3 pilot in
[inner_life_part3.py](../app/core/session/inner_life_part3.py)
checks `admits_offer` for curiosity seeds before calling their renderer.
A stronger offer, a more specific ask, an interruption ceiling, or an
imperative want can keep that stock unspent. Interest drift and associative
wander now use the same policy after candidate rendering but before their
pooled claims commit. Same-rung tie order remains policy-defined, not a new
semantic utility score. Other offers remain independent. This does not make
all providers side-effect-free or the whole prompt transactional.

### Adaptive curiosity pacing

The existing `question_balance_block` also gives a single question room to
land, before the rolling question-ratio brake needs to fire. It reads the
latest assistant reply from the active session's saved history, so restart or
session switching cannot accidentally reset the pacing.

After a question, pooled curiosity seeds, forward curiosity, gradients,
knowledge-gap notices, concept hypotheses and dormant interests may surface
only when their subject matches the current user message. The mandatory
row-level check uses the shared lexical/cosine topic matcher and runs before
claims, including retries: unrelated stock remains pending and unspent, with
a `question_balance` decline. Topical follow-ups and answer-earned
observations remain available. The prompt says to stay with the answer, not
append another backlog question or repeatedly announce curiosity.

This is not a fixed cooldown or an output rewrite: a question-free reply
releases the single-turn brake, and the existing rolling ratio can still
hold a longer question-heavy streak. `question_balance_enabled=false` or
`question_balance_suppress_turns=0` disables the adaptive brake. Explicit
debug forcing bypasses its topical check, but not rolling-ratio suppression.

### Conditional handling

[prompt_assembler_helpers_mixin.py](../app/core/session/prompt_assembler_helpers_mixin.py)
combines `CuePolicy.handling_section` and `HANDLING_SECTIONS` from
[prompt_support.py](../app/core/session/prompt_support.py). Headers must match
the persona section exactly, and the block must resolve as a nonempty local
in assembly. Shared notes are text-deduplicated. Inline persona versions can
override companion-file versions; changes to either file invalidate the split.

The [prompt and delivery contract](../tests/test_prompt_output_contract.py) runs the
same fictional turn with a curiosity cue present and absent. It checks the system
message received by the chat provider, including the matching handling note, and
compares the streamed chat text, SQLite transcript and speech callback for plain
and tagged responses. Its long ticket number makes speech-only formatting observable.

P50's default is 5,000 characters. The pilot reserves compact correction,
repair and delivery constraints, plus `CuePolicy.essential_handling` for the
topical-share types, second thoughts, calendar anticipation, shared-interest
follow-ups and quiet curiosity. A shared-interest follow-up can offer something
the answer changes while the same conversation stays on that subject. A preview
can withhold that follow-up. An actual pivot or refusal retires it.
Quiet curiosity can offer two distinct seeds. They share one handling note,
and both stay available if the note cannot fit. Each seed's formatted line
retains its own cue ID even when its topic changes case or is shortened.
Optional long notes drop first. A pilot cue whose
essential note cannot fit is omitted without spending its pooled claim.
This includes idle research excerpts and Aiko's dated reflections on her own
feelings. The idle slot also carries thoughts from her activities. Only a
pooled research excerpt brings the search-source guidance. Each distinct
note costs its rendered length, including the blank line between notes.
Protected constraints may exceed a deliberately tiny budget. Other notes keep
the existing largest-first policy, including its final-note floor; the lead-in
is additional. This is not yet mandatory-note coverage for every provider.

Stance admission removes only the declined provider's prompt slot. A correction
or selected cue keeps its place even when its wording matches a declined cue.

On informational turns a public-knowledge bullet yields to retrieved memory
only when the complete entry for the same memory ID already carries its claim
and source qualification. A quote in chat can repeat the claim while leaving
the public source worth showing. Only the grounding slot is shortened.

### Empty, replaced and retried are different

- Disabled provider, missing store, stale source, no match, cadence hold,
  priority loss and provider exception can all end as empty text.
  `_safe_provider` now records `unwired`, `empty`, `rendered`, or `error` and
  an exception class, never its message. The two topical-share providers also
  record aggressive gating. Untouched bespoke provider catches remain unknown;
  block-size telemetry alone still cannot diagnose them.
- Grounding fusion can replace separate ambient blocks with one line. That
  is compression, not a silent provider failure.
- Overflow makes `TurnRunner` call `assemble_with_budget` again with
  `aggressive=True`, skipping a hand-selected set of providers and reducing
  history. The out-of-band trace retains both attempts and discards first-pass
  pooled claims. Other eager one-shot state can still change during the first
  attempt. This remains a bounded pilot, not a global rollback mechanism.
- A prompt preview using real assembly is not necessarily read-only.
  `build_eval_messages(full_context=True)` explicitly uses the real assembly
  and retrieval path with `preview=True`, protecting pooled claims, not all
  caches or retrieval accounting. Use isolated state for replay.

In new assembly receipts, `handling.note_chars` counts the rendered note text retained
after budget selection. Shared passages count once under the first contributing block.
The lead-in and separators are included only in the overall handling block size.
Older receipts omit this field.

`get_prompt_block_costs` now includes `surfacing_trace` from the public last-prompt
snapshot: at most two attempts, provider verdicts, source IDs/revisions, claim
states, final block inclusion, handling omissions and the final stance decision
when available. It stays out of per-turn WebSocket metrics. Provider errors
remain eligible operational declines; unknown coverage must not improve a
reach denominator. Downstream feedback stays on the existing cue rows.

## What to say or do

[turn_runner.py](../app/core/session/turn_runner.py) owns the actual call path:

1. Persist the user input, assemble, and reassemble aggressively if needed.
2. Run the cheap gate in
  [tool_pass_gate.py](../app/core/session/tool_pass_gate.py). It sees user-text
  family patterns plus continuity signals: active tasks, finished-task
  context, prior tool dispatch, and a debug override. Unknown tool families
  conservatively permit a pass. K101 adds one fresh K97 `recall_needed` hint
  for a material unresolved premise linked to the current goal.
3. When admitted, narrow schemas to matching families plus the configured
  core. Ordinary empty narrowing retains its fallback. A premise-only pass is
  strictly limited to enabled built-in recall tools, even with routing disabled:
  no empty-subset widening and no out-of-allowlist dispatch.
4. Call `chat_with_tools` with the assembled conversation. Usually force a
  choice with `respond_directly` as the no-tool option; finished-task context
  relaxes to `auto`, subject to client policy. Default maximum is two rounds,
  also subject to client limits.
5. Dispatch real calls, append identified results, then stream the substantive
  reply. Large tool exchanges can cause further trimming of old history.

On an ordinary reply, the model can request a clarification when an unresolved
reference, goal, time, place, requirement, or other detail prevents a useful
answer. It chooses a leading `[[clarify:…]]` directive in the same reply call.
The response boundary turns that into one short question using fixed wording.
It discards text and action tags after the directive before display and
persistence. The model decides when clarification is necessary. A clear
request or an answer supplied by the conversation should proceed directly.

A clear question about an earlier action, location or event time can
use the same evidence check as a question about a shared experience.
It can quote a matching report or leave the answer unknown. A time
needed to carry out an instruction is still a valid clarification.
For a question about where or when the speaker chose “that one”, the
report reader can ask which item they mean if multiple items fit.
Explicit lookup requests retain their own path.

Clarification guidance also covers the premise of a question. Asking about
an object can imply Aiko helped make it. For direct “what” or “which”
questions about something “you and I” did or “we” did “together”, the
ordinary reply reader distinguishes an event from a proposal or an unknown.
It can quote a whole earlier user statement from recent chat or a verbatim
recalled snippet, including one that names a different partner. This keeps
the speaker's pronouns intact. An unresolved reading or an unverifiable
quote gets the same neutral reference question. The model still judges
relevance and whether the event happened. This uses evidence already in
context and triggers no additional retrieval or memory write.

An open invitation such as “Does that remind you of anything?” or a volunteered
comparison such as “It makes me think of a tiny greeting” can use the existing
T6 reply reader. A matching open curiosity has priority. Otherwise Aiko chooses
between a fresh image, a detail from an earlier account, and passing on the
connection. Accounts come from recent dialogue and original words already
present in recall. The reader keeps the speaker with the selected account.
Where a change of pronouns would be ambiguous, Aiko quotes the original words.
The same reply call supplies the image or selects the story.

A short observation can also prompt a callback without an invitation. Aiko can
pick up a reported resemblance or rhythm, or recognize two details in a scene
from an account already in view. For a sequence, at least one match must come
from the sequence itself. A recently voiced account is left out of the choices.
A later explicit correction about who was there can also remove an earlier
account from consideration for the reply.
The existing reply reader can select an account, offer a fresh image, or simply
acknowledge the observation. Questions, explicit needs and topic changes keep
their ordinary routing. This uses recent dialogue and already surfaced original
words. It adds no retrieval pass.

On a short, emphatic personal update, an already visible impression about
the speaker or the relationship with a matching topic can inform Aiko's
reaction. Mentioning it stays optional. A direct invitation to reflect on
progress instead asks for an earlier account, keeping the limits of that
account or acknowledging a gap. Other sources such as conversation history
still count. This guidance accompanies the current message only in the
reply request. It leaves the transcript, concept ranking and cached prefix
alone.

Conversational reminders such as “Which was the one we picked together?”
use that same identification path. Checks such as “Did we ever get around
to it?” or “Was it you I went with?” ask a different question. The reader
sees earlier user turns newest first, without Aiko's own guesses. It selects
a relevant statement and the reply preserves the original words, including
corrections, negative answers and proposals. If no statement can be verified,
Aiko can say she can't tell. An unclear referent can still prompt “Which one
do you mean?” These patterns cover single questions. Invitations and more
open-ended phrasing remain with ordinary conversation.

For partner questions such as “Were you the one who painted the bench
with me?”, the reader filters recent user statements by words in the
requested object when available. It checks the selected quote again
for that subject and explicit participant wording. A bare “we” leaves
the partner open. A copied history age label can be stripped before
checking the complete statement against the original.

For direct requests such as “What did I say about the size?” with earlier
user messages, the existing reply reader looks for the requested detail
even when the user expressed it differently. An explicit absence can answer
a question. The reader selects the value and a short passage containing it.
The reply uses whole sentences from an earlier user message or a verbatim
user snippet. This preserves qualifications and keeps Aiko's own guesses
out of the report. A summary can still inform ordinary recall but cannot
serve as a direct quotation. Competing subjects can lead to a reference
question. A missing detail can be acknowledged as missing from the
available conversation. Invalid readings fall back to ordinary chat.
This uses the existing per-turn guidance slot and makes no memory write.

When direct recall is enabled, those same questions can use original
messages outside recent history. Explicit requests for what the speaker
first said or settled on keep the subject separate from the requested
version. The reply reader sees the dated statements in order and selects
the original report or a later correction as requested. The relevant-context builder looks for
subject words in up to 1,500 dialogue rows from the last 180 days or a
requested time window. It includes the current chat because its older
messages may no longer fit. Existing message and memory hits can point to
older originals. If neither route finds a candidate, one wider search
can nominate up to eight messages with the existing query embedding.
The ordinary retrieval threshold is unchanged. This search is specific
to direct questions about the user's words and respects disabled message
search. It adds no embedding call.

SQLite supplies the text and verifies the owner, speaker, date and
session. Private `:noremember` chats, questions and assistant messages
are excluded. A correction in the next user message within ten minutes
can travel with the original even if it omits the topic. The existing
context region admits at most six dated statements within its budget
and records their IDs in `original_exchange_message_ids`. The reader
decides whether they answer the requested detail. It can select one
or two in-scope IDs, distinguish both originals in order, or leave
the answer open. Without recent dialogue or a matching original or
memory, Aiko can say she couldn't find the message. This bounded
search cannot establish that the person never said it.

For a short request for help with a subject, the existing reply reader
checks the conversation for an actual task. Aiko can answer a task already
given or ask one goal question. Naming the contents of a project alone
doesn't establish the desired result. The decision uses the current turn
and conversation history without a separate planning pass.
Ordinary replies can make a connection when an earlier message or a
recalled exchange supports it. A familiar topic alone gives no reason
to imply that the two have discussed it. There is no extra retrieval
pass or requirement to bring up a memory.

For direct questions like “Does that remind you of anything I told you?”
the existing reply reader separates a factual answer from the connection.
It checks for a supporting phrase of at least three words in earlier
turns or personal recall passages and a content word shared with the link.
For “what I told you,” earlier chat lines must come from the user. This
also applies to retrieved snippets, where “You said” marks Aiko's own
words. For “what we discussed,” either speaker can supply the detail.
Aiko can bring back her own suggestion without implying it was adopted.
The current question, general knowledge and document extracts cannot
supply that phrase. An unsupported link gets a brief acknowledgement
that nothing comes to mind. This check can miss short or paraphrased
evidence. The model still judges relevance and who did what.

When someone recounts seeing, trying or borrowing an item, ordinary
conversation can follow what caught their attention without assuming
they took it home. A connection to an earlier suggestion can stay about
that suggestion. For direct ownership questions in the report or the
next turn, the reply reader checks the proposed source phrase against
the user's statements. A sighting leaves ownership open. Borrowing or
renting alone supports temporary use. A stated owner or purchase for
oneself can support a direct answer. This uses the existing turn context
and does not write an ownership fact or start a separate search.

When the user explicitly asks for one suggestion, such as a substitute,
title or name, the same reader can weigh the stated constraints before
giving one pick. Only the reply reaches the conversation. The reader can
ask for an essential detail. Requests for multiple options stay on the
ordinary path.
An explicit format request such as “just the formula” or “give me the
answer only” applies to that reply. The existing reader uses the exchange
in speaker order and asks for the answer with its symbols and units intact.
It can still ask which item the user means or acknowledge a missing fact.
Quoted phrases, short questions alone and later turns don't set a brevity
preference. This guidance adds no planning pass and leaves specialized
requests such as an explicit fallback for a missing fact on their own path.
If the user explicitly says what to answer when a fact is missing, the
turn-local guidance asks Aiko to match the exact subject and use that
fallback when needed. A similar item's value cannot fill the gap. This
is guidance, so it does not enforce an exact output string. Explicit
requests to ask or check stay on their normal path.
After “Which one do you mean?” the ordinary prompt keeps the question in
its assistant role between the original request and the user's answer.
Turn-local guidance asks Aiko to use the final selection, distinguish a
shared description from a unique match and follow a change of topic.
For a short replacement such as “The tall one, sorry, I meant the short
one,” the final reply prompt can use just the last selection when both
descriptions appear in the earlier user message. A relative choice like
“the other one” or an additional instruction keeps the full wording.
The stored user message always retains the revision.
Verified episode matches still use their resolved request. Other clarification
questions can be supplied as context instead of a separate assistant turn.
All remain in the conversation transcript.

When a request for a recommendation names two alternatives and a current
wish, the reply reader can weigh a supplied feature against that wish.
It spends the same reply budget and adds no ongoing preference.

For a direct question about the speaker's own preference between options,
the reply reader can use original statements already in view. A practical
reason for one choice need not establish a taste or still hold.

When someone pauses a story with “you'll never guess what happened,” the
ordinary reply can give them the floor. An explicit invitation to guess
lets Aiko play along. If the same message already gives the ending, she
can react to it immediately. The reply reader uses the current telling;
a guess invited on the next turn can also draw on the speaker's preceding
setup. “Guess what” alone supplies no evidence that the news is good.

When the speaker starts answering Aiko's question about a discovery and
breaks off mid-story, a small listening response can leave room to finish.
When they invite a guess after a discovery question, their immediately
preceding setup can help Aiko tell what kind of answer would fit.
An invitation to guess or an ending already supplied changes that response.

Short invitations such as “Have a guess!” can accompany the setup or
follow it. They give Aiko one guess and leave the answer to the teller.

Ordinary chat also distinguishes what a change makes possible from what
the speaker decided or actually did. An earlier finish can be welcome on
its own. Aiko may connect it to a class the speaker mentioned, but whether
the timing works, whether they want to go, and whether they went each need
their own support. She can leave the class out when the relief is the point.
For a report ending in an explicit new opportunity or an expression of
relief, the opinion reader can ground her reaction in a sentence from the
current message. The speaker's previous turn can identify what they mean.
An earlier suggestion from Aiko supplies no evidence that they took it up.

When someone reports trying part of a suggestion, a later sentence about what
they might try next can coexist with an actual result. The shared-influence reader
matches the earlier suggestion against the report. If the outcome stands on its
own, Aiko can react to it directly. “The handoff went smoothly” leaves the cause
open. “The handoff went smoothly because the cards showed who went next” gives
her a reason to credit the cards. The reader keeps qualifications and dependent
sentences together. An explicit invitation to imagine the trial uses a conditional
reply and can match a suggestion from the recent conversation.

When asked both what improved in her own trial and what she might try next,
Aiko can offer a new experiment in the same response. The reader keeps
a reported change separate from her idea. Enjoying a process or picking
a version for someone does not establish an improvement.

When a report about an earlier suggestion includes a drawback, Aiko can
acknowledge what happened and leave the next event open. The reader uses the
speaker's last observation together with any qualification that follows it.
A single observation can carry the whole trade-off. For example, “the
timetable covered the contact list” gives her something to react to even
when the speaker leaves its practical impact unstated.
She chooses her reaction and can include the preceding observation when both
matter. Moving an obstruction establishes the move. A report that people can
get through establishes restored access. This uses the same turn's opinion read.

A two-part update contrasting an outcome with an obstruction can also
check the recent proposal history. It still needs one unambiguous match.
Aiko can react to a quoted detail without taking credit for another
person's suggestion. A match alone does not establish cause.

When both speakers suggested the same feature for the same project, Aiko
can identify and quote the earliest suggestion she found in the available
history. This leaves authorship and adoption open.

Tool descriptions live in schemas; the registry is rebuilt from enabled
capabilities. A background workflow uses its own planner/skill inventory and
returns through the task system. Long work, privacy-sensitive access and
approval policies stay with their existing owners; a conversational want,
Live intent or inferred premise is not authorization. See
[tools.md](tools.md), [skills-framework.md](skills-framework.md) and
[task-approvals.md](task-approvals.md).

The recall pilot requires a fresh active working set, compatible authoritative
state and current goal-word overlap. Declines, topic changes and longer
declarative replies suppress it. Each evidence-linked need gets one attempt;
`respond_directly` remains valid. It is a conservative lexical pilot, not
general semantic proof that the current prompt lacks an answer.

A separate explicit return to a named troubleshooting problem can use a
validated historical comparison for up to seven days, including one parked
comparison. This does not refresh the world or reopen general recall. A
request for a next step gets the reported result and the proposal tied to
that outcome. An unreviewed correction still blocks reuse.
A standalone question about what the named test showed can use the same
source-checked recap as a question about which explanation fits. A new
observation, a mixed request or a different device cannot use that shortcut.

When the working check has already been asked and the speaker is waiting,
the decision prompt can leave both branches open without assigning another
test. A recorded answer instead points to the step tied to that answer.

When Aiko proposes a comparison, a condition she suggests holding steady
belongs to that test. Her proposal alone cannot establish a user constraint.
A report that the control also changed can remain a cited observation even
when neither explanation can be favored.
Grouped readings are compared separately when the report distinguishes
two sets of trials. An explicit retraction with a replacement can focus
the assessment on the new reading. The full report remains the source.

Task state reaches the brain through separate active-work and result blocks.
The report decision can surface now, park, or drop discretionary results;
user-requested results have a distinct reporting floor. A reportable result
can therefore exist before it is said, and saying it does not mean the task
must be run again. Do not put prompt instructions into a verbatim prepared
nudge: that path speaks stored text rather than asking the brain to compose it.

### Live is a second admission path, not a second brain

[cue_adapter.py](../app/core/live/cue_adapter.py) projects bounded source
references and server-owned purpose into a small-model menu. The policy can
propose an intent, but
[main_wake.py](../app/core/live/main_wake.py) and
[live_mode_mixin.py](../app/core/session/live_mode_mixin.py) retain the speech
gates. Freshness, new user intent, floor, sleep/quiet settings and source
availability are rechecked at dispatch.

`live_talk_about_block` resolves the exact cue through the shared claim owner;
it must not substitute a sibling when the selected source disappeared. L17
can reconsider a missed cue once on a real new opportunity, not every
heartbeat. A valid share is not an ask, and neither is permission to start an
external activity. K97, K98 and K99 contracts are recorded in
[shipped/cognitive-continuity.md](../backlog/personality/shipped/cognitive-continuity.md).

## What to memorize

There is **no single brain-lane memory admission decision today**. Durable
writes, working understanding, hypothesis testing and task records have
different owners. The main model can nominate memories in its output; several
workers independently extract or revise state later.

| Route | Input and destination | Current admission and provenance |
| --- | --- | --- |
| Plain `[[remember:...]]` | Raw assistant output to `kind=self_tagged` memory | Shared evidence admission; literal supported user statements may be long-term/stated. Unsupported paraphrases are inferred scratchpad notes, with proposal identity kept separate from user evidence |
| `[[remember:self:...]]` | Aiko's self-note to `kind=self` | Intentional self-note stays long-term and inferred, never user testimony |
| `[[diary:...]]` | Self-authored journal to diary memory | Long-term, separate entries, dedupe bypass; sleep gate. Subjective record, not external evidence |
| Batch extraction | New transcript window plus labeled read-only preceding context | IDs and quotes validated against new rows and source speaker; scratchpad writes carry admitted evidence. Persisted pending batches resume partial application without another model call |
| Other semantic tags | Moments, predictions, goals, conflicts and activity | Parsed post-turn and routed to their own stores/workers; not interchangeable with plain remember tags |
| Correction and verification | User corrections, conflicting memories, researched facts | Dedicated confirmation/supersession paths; retain correction lineage rather than treating a rewording as reinforcement |
| Working understanding | K97 cited current-thread evidence | Per-session situation state, not automatic promotion to long-term memory |
| Hypothesis answer | A raised question and candidate answer | Cue `awaiting` plus answer adjudication; graduation is a separate evidence gate |

The main-model tag path is in
[turn_runner.py](../app/core/session/turn_runner.py); the broader tag dispatch
is in [post_turn_mixin.py](../app/core/session/post_turn_mixin.py). Both operate
on the appropriate raw output while the
[response-text service](../app/core/services/response_text_service.py)
strips control tags from transcript/spoken text.

[MemoryStore.add](../app/core/memory/memory_store.py) remains the mandatory
long-term write boundary, with SQLite ownership and LanceDB mirroring,
deduplication/restatement checks and temporal backstops. Those checks do not
by themselves prove that a model-authored user claim was explicitly stated.
The shared adapter in [memory_admission.py](../app/core/memory/memory_admission.py)
does not equate deliberate annotation with testimony. Its initial validator
only admits unambiguous whole-source literal support as stated; it does not
pretend that quote inclusion entails a paraphrase. Wrong-speaker/out-of-window
IDs are rejected, working-destination candidates are not stored as memories,
and missing/uncertain evidence stays provisional. Inferred `self_tagged` rows
also receive the existing inference label in RAG output.

[memory_extractor.py](../app/core/memory/memory_extractor.py) prevents repeated
mining through a per-session watermark. A readable empty result advances;
unparseable output or a failed model call does not. Nonempty batches checkpoint
their admitted candidates and per-item progress before advancing. An admission
key makes retrying an inserted row idempotent without reinforcing it. Explicit,
supported correction references can preserve `supersedes_memory_ids`; older
rows remain available. No legacy corpus rewrite or general paraphrase judge is
included in this pilot.

### Feedback is not independent evidence

Post-turn code settles cue subjects, records outcomes, updates working state
and schedules workers. Memory revival uses lexical/semantic reply matching;
promotion can use age, use count or revival. Concept standing uses item-level
echo evidence, separately from concept truth/confidence.

Three loops must remain distinct:

- **Recall usefulness:** the item helped formulate a reply.
- **Conversational fulfillment:** the offered question or observation landed.
- **Epistemic support:** an independent source actually supports the claim.

Repeated retrieval, Aiko repeating herself, or an engagement label copied to
many surfaced items is not additional testimony. K99's
[delivery.py](../app/core/conversation/delivery.py) adds bounded receipts but
does not turn every memory, summary or cue outcome into a
delivery-aware record. Cue rows now retain a bounded feedback history; H7 joins
the actual asked text/message, source proposition, answer ID/time, independent
delivery status, adjudication outcome and applied/not-applied update. Generic
topic matching is labeled `answer_matched`, not semantic acceptance. A completed audio clip cannot authorize storing
"the user agreed"; a missing receipt cannot justify automatically repeating it.

### Hypothesis expression and evidence repair (22 Oct 2026)

The offline audit found topic-matched statements recorded as asks and unrelated
replies counted as confirmations. Hypothesis cues now require a conservative,
target-linked question/request span before spending an ask; whole-reply cosine
cannot establish one. The exact span is retained. This call-free English matcher
can miss semantic paraphrases, so a missing receipt is not proof that no question
was expressed. Legacy awaiting cues without a verified ask fail closed rather
than generating new evidence. No historical backfill is performed.

Direct answer judgments receive the actual question. Short acknowledgements
only bypass topical gating for direct answers; short passive observations need
explicit subject overlap. Settling verdicts must cite an exact user-reply span;
missing/invented evidence is an adjudicator failure, not a denial or confirmation.
Stored answer memories retain the quote and attribution instead of declaring
that the user confirmed the model's interpretation. These checks establish
expression/provenance contracts, not general semantic entailment. Broader L55
model evaluation remains necessary.

## Evidence from the running installation

Read-only audit on local 2026-09-27, with the report clock at approximately
2026-09-26 23:02-23:05 UTC. The 14-day SQLite window began around
2026-09-12 23:05 UTC. These are rolling snapshots, not a frozen benchmark.
Only aggregate software behavior is recorded here, not personal facts or
transcript excerpts.

| Measurement | Observation | Interpretation and limit |
| --- | --- | --- |
| Registry | Checkout: 125 blocks; live diagnostic: 123 | The process does not match the audited registry. Do not credit recent K98/K99 changes with these historical results. |
| Latest typed prompt | 34 rendered blocks; estimated 17,407 system tokens; T3 16,224 chars; handling 3,276 chars | One prompt, not a distribution. Token values are heuristic estimates, not measured reasoning capacity. |
| Latest stable head | Persona 42,125 chars; T0 estimated 11,379 tokens | Cache-friendly still means model-visible. Cost and cognitive competition are separate questions. |
| 14-day recorded prompts | 394 distinct assistant messages; mean 33.3 nonempty blocks; mean 76,136 summed block chars | Sum excludes framing/history; large size alone does not establish interference. |
| 7-day lead-cue presence | 232 turns; wants 100%, hobby 100%, curiosity seeds 72.8%, initiative 8.2% | Persistent background is not evidence of a deliberate choice. These blocks do not all offer the same stance. |
| 14-day response shape | Median 33 words; 2.5% question endings; 13% anaphoric openers | Question endings miss questions earlier in a reply. These are not direct reasoning or naturalness scores. |
| 14-day cue funnel | 3,900 decisions; eligible declines: 1,668 `topic_miss`, 528 `provider`, 64 `lost_priority` | Generic declines obscure the actual cause. Low reach can be correct topic selection. |
| Hypothesis loop, lifetime | 75 rows; 12 ever asked; only 1 of those has a verdict; 0 graduated | H7/H44 remain relevant. This does not establish that the unanswered/unscored cases contained an answer. |
| Memory source column, 14-day surviving rows | 1,044 rows created in-window; 12 with `source_message_id`, 1,032 without | Not an all-writes audit. Metadata, task provenance and source sessions can carry other lineage; missing this column is not proof of fabrication. |
| Plain self-tagged memories in that cohort | 9 long-term `stated` rows, all linked to an assistant message | Confirms the writer path is used. Does not establish whether any particular stored claim is false. |

The lead/follow command also prints lifetime stance totals. Those are **not**
the same seven- or fourteen-day cohort and were not used as a current stance
rate here. Stored decisions span changing policies; replay requires policy
versioning and isolated state, not silently rewriting the production ledger.

### Reproducing the evidence

From the repository root in PowerShell:

```powershell
.venv\Scripts\python.exe scripts/lead_follow_report.py --windows 7,14
.venv\Scripts\python.exe scripts/cue_reach_report.py --days 14
.venv\Scripts\python.exe scripts/mcp_call.py get_prompt_block_costs --arg top=15 --timeout 12
```

For SQLite, open `file:data/chat_sessions.db?mode=ro` with URI mode and set
`PRAGMA query_only=ON`. The content-free source-column query is:

```sql
SELECT COUNT(*) AS surviving_rows,
       SUM(source_message_id IS NOT NULL) AS linked,
       SUM(source_message_id IS NULL) AS unlinked
FROM memories
WHERE julianday(created_at) >= julianday('now', '-14 days');
```

Group `turn_prompt_blocks` by `assistant_message_id` **before** averaging
block counts or sizes. Do not count its rows as independent turns. Do not open
the live LanceDB with guessed embedding settings, force workers, or run
synthetic messages against the live relationship for this audit.

## Implemented pilots and remaining scope

The initial S1-S6 implementations are described above. The following proposals
remain the evaluation and expansion contract, not a claim that every provider,
writer, or feedback consumer is covered. Prefer replacing competing guidance
over adding more always-on text or another planning pass.

**2026-09-28 follow-up fixes:**

- K82 now requires the selected missed fragment itself to be question-like by
  default. Short thanks are excluded; opted-in statement callbacks retain their
  statement framing. Conditional handling no longer invents an unanswered ask.
- Anniversary prompt offers share the existing six-hour cooldown across all
  moments, using persisted stamps. A queue of eligible anniversaries cannot
  occupy successive turns simply by selecting a different memory each time.
- The current-situation worker requests compact JSON with a 1,536-token default
  output budget (previously 480, before the working-set schema expanded).
  `output_limit_hits` and invalid-output details expose cap hits through the
  existing worker diagnostics. Invalid output still preserves prior state.

These fixes have deterministic regression coverage; their effect on natural
conversation still requires post-restart observation.

**2026-10-15 follow-up:**

The October 1-13 cohort contains 642 replies, with prompt/cue/stance ledgers for
639. Anniversary exposure fell to 18 prompts. Of 327 retained situation-worker
reviews, 95 had invalid situation output, 15 were stale and only one hit the
output limit. All identify the same worker model; temporary main-chat route
trials do not explain those worker failures. These are bounded retained reviews,
not every worker call, and their original rejection causes were not recorded.

- Prefix rotation now registers the rendered block against its staged source
  claim. Final inclusion still requires actual text and a registered destination;
  previews and overflow retries do not spend showings. Previously, a changed
  `Heads-up:` prefix could leave an included cue marked omitted and untracked.
- Invalid worker output now records a content-free, field-specific
  `validation_reason`, aggregated in worker `invalid_reasons`, warning logs and
  the existing bounded judgment-shadow history. JSON, evidence, relative-time,
  working-set and successor failures remain distinct. Prior valid state and
  acceptance rules are unchanged; old failures cannot be retroactively classified.
- When admission and the final stance agree on a pooled pilot cue, its existing
  text moves immediately before the handling notes at the T6 tail. The trace
  records `optional_choice.focused_block`. No wording, prompt size, topic
  thresholds or interruption ceilings change, and losing or budget-omitted cues
  are not restored. This is a layout intervention, not proof of improved expression.

Claims, diagnostics and layout have deterministic regression coverage. A backend
restart is needed to load them; subsequent established-model observations must
measure expression and rejection reasons without treating a temporary model
trial as a new baseline. No live history, cue rows or memories were rewritten.

| Order | Work | Existing home | Cheapest discriminating check |
| --- | --- | --- | --- |
| 1 | Explain every stop in the surfacing path | G6 and P43 | Inject disabled, empty, stale, cadence, topic, exception and lost-priority cases; each must remain distinguishable after final assembly |
| 1 | Evidence-bound memory admission | New K100, extending F16/K97 | Assistant conjecture cannot become user testimony; explicit user correction keeps its source and supersedes the older claim |
| 2 | Choose candidates before spending them | K92 phase 3, K93 and P43 | Two conflicting offers plus forced aggressive reassembly: only the final admitted offer spends a showing, and no one-shot is silently lost |
| 3 | Let a specific unresolved premise open a bounded tool decision | New K101, extending K97 | A fresh, relevant information need can expose an enabled read capability without requiring a keyword; stale/irrelevant/unauthorized needs cannot |
| 3 | Select cue and essential handling together | P50 follow-up inside P43 | Tight budget keeps a repair/provenance warning with its content; optional long prose drops first |
| 4 | Close the answer and delivery feedback loop | H7/H44 and K99 follow-up | Separate not expressed, delivery unknown, no answer, unrelated answer, accepted answer, adjudicator failure and applied update |

### S1. A reasoned trace, not another score

**Bounded offline pilot (23 Oct 2026).** Post-turn prompt accounting now also
persists the content-free assembly trace under `diagnostic.surfacing.*` in
`kv_meta`: the latest 128 recorded assistant message IDs, at most two attempts
per turn. Explicit allowlists retain provider states/error classes, omission
reasons, stance, optional winner/focus, handling presence and final cue claims
with source revisions. Rendered prompt, cue and transcript text are excluded.
Attempt/claim truncation is counted. These are diagnostic receipts, not cue
supply or learned value, and failed writes cannot undo prompt accounting.

`python scripts/hypothesis_surface_report.py` opens SQLite read-only and follows
the `concept_hypothesis` family through retained final claims, focus, verified
ask receipts, reported delivery, accepted answers and applied updates. Existing
concept targets and invented hypotheses are reported separately. Legacy asks,
missing traces, unreadable data and unavailable delivery remain visible;
feedback keeps only eight events, so these counts are not conversion rates.
The initial offline audit found seven unverified legacy ask receipts among 85
retained cues and no new trace receipts, as expected before restarting Aiko.
This provides the join needed for a later equal-budget placement comparison;
it does not establish that focus improves expression or justify broader
arbitration. Protected-turn admission and cue budgets retain their current policy.

Extend existing telemetry with a bounded turn/assembly-attempt trace:
source reference and revision, provider, eligibility verdict, omission reason,
claim state, final inclusion, handling inclusion, chosen move and downstream
write/action result. Preserve exception categories without storing prompt
text or personal content. Report healthy silence separately from operational
failure. Join the current block/cue/stance ledgers rather than replacing them
with a second outcome database.

This is the prerequisite for tuning: 528 `provider` declines cannot tell us
whether to fix stock, refresh stale material, repair code, or change admission.
Retain counts of unknown reasons and unjoinable outcomes so observability
coverage cannot masquerade as better behavior. Do not learn block value from
copied turn-engagement labels. See [workers.md](../backlog/personality/workers.md)
and [P43](../backlog/personality/perf.md#p43-105-blocks-no-arbitration----replace-the-aggressive-denylist).

### S2. Collect, choose, render, then commit

Expand K92's curiosity pilot incrementally. Begin with one pooled share/ask
family: collect non-mutating candidates, retain hard speech/permission gates,
choose an optional move with actual content and purpose, budget its necessary
context, and commit only that final inclusion. Preserve owed answers, repairs,
world/sleep truth and task obligations outside discretionary competition.

Use an assembly-attempt identity so overflow retries and diagnostic previews
cannot spend a cue twice or exhaust an unseen one. Remove the superseded
imperative text, rather than append a "winning" instruction below it. No
strict global one-block cap: one optional conversational move may need several
evidence blocks and must not hide an unrelated obligation.

Evaluate direct questions, a fresh support turn, a lull, a correction and a
task completion at equal token budgets. Measure answer completeness, distinct
optional moves, source use, unspent losing cues and stale/repeated content.
Following well and appropriate silence are successes. This is the next scope
of [K92](../backlog/personality/patterns.md#k92-conversational-stance--one-decision-per-turn-not-ten-permission-slips),
not a new universal cognitive controller.

### S3. Evidence-bound remembering

Separate **the model chose to retain it** from **the user stated it**. A small
memory candidate should retain subject, source speaker, exact evidence IDs,
temporal scope and intended destination. The server decides whether it is a
new durable memory, a correction, scratchpad inference, temporary working
context, or nothing. Keep intentional self-notes distinct from user testimony.

Begin with plain remember tags and the existing batch extractor, not every
worker at once. Preserve readable-empty watermark behavior while making partial
application retryable and idempotent. Never relabel the live corpus wholesale
from a missing source field. Detailed scope and acceptance are in
[K100](../backlog/personality/patterns.md#k100-evidence-bound-memory-admission).

### S4. Use uncertainty to choose the next useful step

K97 can say which premise is unresolved, but the tool gate currently consumes
text patterns and task continuity plus the initial read-only recall hint. Expand
one bounded, evidence-linked need against the **current** user goal: answer
from available evidence, retrieve/verify, ask one necessary clarification, or
defer. Use the existing tool pass and workflow owners; do not add an always-on
LLM planner or request private chain-of-thought.

Expose only a needed, enabled capability after freshness and relevance checks.
Knowing that information is missing does not grant access or permission to act.
Keep healthy uncertainty as a valid answer when the information is unnecessary
or unavailable. See [K101](../backlog/personality/patterns.md#k101-route-an-unresolved-premise-to-a-bounded-next-step).

### S5. Keep essential handling attached to the selected content

P50's current largest-first fit is a useful size guard, not a semantic policy.
Distinguish short mandatory constraints from optional examples/style prose;
reserve the former with their selected block. If a discretionary cue cannot
fit its essential warning, omit the bundle without spending it. An owed repair
or safety-critical fact instead needs an explicit compact protected form.
Record note omission reasons separately from block omission.

Reuse [P50](../backlog/personality/perf.md#p50-the-persona-hoist-has-no-cap-and-it-is-the-second-largest-block)
and K92/P43 admission. First run isolated tight-budget fixtures; the current
3,276-character sample is below the default budget and does not demonstrate
that a critical note was lost in production.

### S6. Learn from the reply, not just its existence

**Situation evidence repair (23 Oct 2026).** The observer now supplies an explicit
role-separated evidence menu, hides out-of-window citation IDs from its previous
state prompt view, and explains the two observed rejection categories on the
next scheduled call. The stored previous state is unchanged by prompt preparation.
Unknown IDs and assistant-only grounding of user goals remain invalid; no extra
retry call or larger output budget is introduced. Synthetic worker regressions
cover both failures followed by a valid update. This establishes the repair
contract, not a measured reduction in production failures.

Keep K99 delivery evidence alongside, not substituted for, semantic outcome
evidence. A user can answer a question even with missing client receipts;
an audio completion cannot prove they answered it. Join the answer to the
actual asked cue, relevant source proposition and resulting store update.
Preserve original event time when an off-turn adjudicator completes later.

For H7/H44, classify each failed stage before changing thresholds or supplying
more hypotheses. For memory, carry a user correction or explicit acceptance
as new evidence; do not turn Aiko's own generated paraphrase into independent
support. Keep unknowns unknown and never automatically resend every unconfirmed
sentence. K99 already provides the bounded delivery mechanism; this proposal
is about its consumers, not a second delivery ledger.

### Experiments not justified by this audit

- More questions or larger thinking budgets as a generic naturalness fix.
- Relaxing topic/cadence gates to improve a reach percentage.
- Ranking memory truth by how often Aiko repeats it or by user-message length.
- A global summary-versus-RAG dedupe pass: P51 measured that premise and closed
  it; P52's size/carry-over work is the relevant existing follow-up.
- Reducing the block count without checking which obligations or evidence
  disappear. Cache cost, token capacity and semantic usefulness need separate
  evaluation.

## Maintenance and verification

When adding a surface, update the tier registry and append location, wire its
provider, declare whether it offers a stance, and register any conditional
handling. For subject-specific material use the cue policy/producer/claim
owners. Define freshness, failure behavior, one-shot side effects and memory
provenance explicitly. Extend this inventory when a registry name changes.

The original documentation pass checked registry coverage through AST extraction
(all 125 names exactly once in the inventory) and Markdown links with
`scripts/check_backlog_links.py docs`. It did not run synthetic production
turns, mutate memory/configuration, or establish a behavioral improvement.
Implementation experiments should reuse
[test_prompt_assembler.py](../tests/test_prompt_assembler.py),
[test_stance.py](../tests/test_stance.py),
[test_turn_runner_tool_pass.py](../tests/test_turn_runner_tool_pass.py),
[test_conversation_situation.py](../tests/test_conversation_situation.py),
and the existing memory/cue tests before the repository's full code gates.
Compare multi-turn behavior with the
[T5 naturalness track](../backlog/personality/testing.md#27-sep-2026-multi-turn-naturalness-track).
