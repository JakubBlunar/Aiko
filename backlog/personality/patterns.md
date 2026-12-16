# Companion patterns

Reviewed 24 Oct 2026 against checkout 8c666cf. Only unfinished implementation, explicit validation
and deferred decisions are listed below. Existing tests were inspected, not rerun; source inspection
is not live/model/device verification. Completed slices and superseded proposals are in [the shipped
audit](shipped/audit-2026-10-24.md).

The historical K1-K107 status catalogue is now in [the shipped
catalogue](shipped/pattern-status-history.md). K97-K99 and K102/K103 implementation is archived;
their named behavioral checks remain in
[T5](testing.md#t5-llm-behavioural-eval-suite-separate-track-not-a-ci-gate).

## K12. Calendar-linked anticipation

**Status: Partial.**

**Implemented / available:** Opt-in one-off calendar storage/tool and staged approaching-event cues
are implemented.

**Remaining:** UI, recurrence/all-day events, cancelled-event restoration, sync/alarms, automatic
extraction and real-model anticipation checks remain.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k12).

**Source check:** [calendar.py](../../app/core/goals/calendar.py),
[calendar_anticipation.py](../../app/core/proactive/calendar_anticipation.py),
[test_calendar.py](../../tests/test_calendar.py),
[rag_retriever.py](../../app/core/rag/rag_retriever.py),
[follow_up_worker.py](../../app/core/proactive/follow_up_worker.py).

## K19. Cold-start companion onboarding

**Status: Open implementation.**

**Implemented / available:** First-run onboarding collects a name; relationship/profile storage exists.

**Remaining:** Implement a short conversational onboarding arc with explicit preferences/boundaries
and evaluated cold-start exploration; shared-turn engagement is not cue-level approval.

**Source check:** [FirstRunOnboarding.tsx](../../web/src/features/onboarding/FirstRunOnboarding.tsx).

## K33. Cozy mode — persistent register softening

**Status: Open implementation.**

**Implemented / available:** Soft/slow prosody, circadian context and intimacy controls exist; the
cozy library is a different feature.

**Remaining:** Add explicit persistent cozy-register state, controls and bounded auto-entry/exit
across prompt/cadence/UI.

**Source check:** [settings.py](../../app/core/infra/settings.py),
[cadence.py](../../app/core/voice/cadence.py).

## K40. Comfortable silence — don't always fill space

**13 December, overnight replay.** In six stopping_point_cases turns (local baytout3/qwen3.5-uncensored:9b, seed 83, one call per turn), “exactly what I needed” initially spent a real lighthouse cue. With the explicit ending recognized and stance guidance wired, that cue stayed available with zero exposures in both settled cases and the settled case owing 17. Both owed counts were delivered. The short answer, “Perfect” and “Okay” still allowed the optional cue. Aiko still asked about more adjustments once despite the ending. Inferred completion stays experimental.

**Status: Partial.**

**Implemented / available:** Explicit completion can get a brief acknowledgement while optional cues
defer without consumption.

**Remaining:** Evaluate inferred comfortable silence separately; brevity, elapsed silence or low
engagement do not establish completion. Preserve owed repairs/results.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k40).

**Source check:** [stance.py](../../app/core/conversation/stance.py),
[judgment_shadow.py](../../app/core/conversation/judgment_shadow.py).

## K41. Same-reply mid-stream self-correction (embedding variant)

**Status: Open implementation.**

**Implemented / available:** Next-turn correction and inline correction markup exist.

**Remaining:** Add a validated stream-time contradiction check and bounded abort/continuation splice
across transcript/TTS; measure cost/detection first.

**Source check:** [turn_runner.py](../../app/core/session/turn_runner.py),
[conflict_heuristics.py](../../app/core/memory/conflict_heuristics.py),
[self_correction_detector.py](../../app/core/conversation/self_correction_detector.py).

## K42. Multi-bubble reply bursts — texting rhythm

**Status: Open implementation.**

**Implemented / available:** The normal turn streams/persists one main assistant message.

**Remaining:** Implement opt-in bounded bursts with shared turn identity, delayed-bubble
cancellation and delivery/memory attribution.

**Source check:** [turn_runner.py](../../app/core/session/turn_runner.py),
[session_controller.py](../../app/core/session/session_controller.py),
[store.ts](../../web/src/store.ts),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts).

<a id="k49-messiness-permission--typed-imperfection"></a>

## K49. Rare earned self-edit cues

**Status: Partial.**

**Implemented / available:** Speech-texture permission, spoken filler controls and correction
parsing/strike-through/earcon plumbing exist.

**Remaining:** Evaluate a rare earned self-edit cue. Do not manufacture mistakes or claim markup is
missing; over-polish detection was deliberately deferred after disfluency overuse.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k49).

**Source check:** [session_text_utils.py](../../app/core/session/session_text_utils.py),
[prompt_support.py](../../app/core/session/prompt_support.py),
[cadence.py](../../app/core/voice/cadence.py),
[aiko_style_tracker.py](../../app/core/persona/aiko_style_tracker.py).

## K50. Typed-mode delivery pacing — the missing "read → pause → type" beat

**Status: Open implementation.**

**Implemented / available:** Generation status and spoken cadence/prosody exist.

**Remaining:** Implement opt-in context-sensitive read/pause/type presentation and typed delivery
metadata; test responsiveness without forced delay on urgent practical replies.

**Source check:** [turn_runner.py](../../app/core/session/turn_runner.py),
[session_controller.py](../../app/core/session/session_controller.py),
[cadence.py](../../app/core/voice/cadence.py),
[ChatView.tsx](../../web/src/features/chat/ChatView.tsx).

## K62. Co-experience companion — follow a show/album/book with the user

**16 December, episode support.** Conversation and final speech can set,
correct and revisit a show bookmark. An optional TVmaze season link and
pause-specific subtitles supply narrow evidence. See [current behavior](../../docs/prompt-surfacing.md#following-an-episode)
and [replay and coverage](../plans/anime-viewing.md). Observe ordinary
show changes, ambiguous progress and spontaneous interpretations before
expanding the scope of external material.

**13 December, second overnight replay.** In `album_pair_cases CASES` at 71 and 193,
switching to another album lost the first artist. One answer invented
Aiko as the performer. With the previous title available, eight checks
per seed used the appropriate credits, recognized a correction before
and after switching, respected a lower boundary, recovered the previous
progress and left a longer unmatched title open. Tests cover ownership,
a deleted source, eviction and stopping. Explicit named questions only.
General concurrent media and implicit progress remain open.

**Status: Partial.**

**Implemented / available:** Explicit per-user show, book and album progress and cited
discussion persist across sessions. “I listened through track 3 of Night Ferries” sets
the album boundary. Starting or sampling another track leaves it in place. A correction
can lower the boundary and retire later discussion.

A fictional cross-session replay exposed a guessed artist after a single
sampled track. Direct listening questions now use source-checked answers.
Replay controls cover a confirmed stopping point, an explicit artist credit,
guesses from either speaker, and a credit belonging to another album.

**Remaining:** Other media still need their own source and progress
boundaries. IM3 owns the shared reader. For shows, observe unusual
numbering and longer conversations before broadening automatic matches.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k62).

**Source check:** [media_thread.py](../../app/core/conversation/media_thread.py),
[response_text_service.py](../../app/core/services/response_text_service.py),
[prompt_assembler.py](../../app/core/session/prompt_assembler.py).

## K77. Candor gate — "can I be real with you?"

**13 December, overnight replay.** Four three-turn fictional dialogues per pass in `scripts/permission_replay.py` (local baytout3/qwen3.5-uncensored:9b, seed 71, one generation per turn, actual gate with fixture concept view). All four baseline openings gave the opinion early. The final openings asked first. Both clear invitations received her taste, “No thanks” ended it, and she followed the seedlings without asking again. All reopened cooldowns held. Still added unsupported reasons and once proposed meeting for a walk. This isolates the gate from other sources that might also surface her taste.

**Status: Partial.**

**Implemented / available:** Opt-in taste-only ask-first candor uses K29 trust/tenure/source gates
and a persisted cooldown.

**Remaining:** Evaluate generated consent and offer-versus-delivery behavior. Broader
concern/relationship candor needs evidence/calibration, which L44 does not yet supply.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k77).

**Source check:** [candor_gate.py](../../app/core/relationship/candor_gate.py),
[relationship_axes.py](../../app/core/relationship/relationship_axes.py).

## K79. Hesitation tell — typing latency as a signal

**Status: Open implementation.**

**Implemented / available:** Composing presence and engagement latency exist, without calibrated
hesitation inference.

**Remaining:** Define privacy-preserving compose timing/baselines and evaluate a rare leave-space
cue. Delay plus brevity cannot establish concealed feelings; timing need not transmit draft text.

**Source check:** [session_controller.py](../../app/core/session/session_controller.py),
[engagement_tracker.py](../../app/core/affect/engagement_tracker.py).

## K83. The right to decline — she always answers, and that's the tell

**13 December, overnight replay.** Four three-turn fictional dialogues per arm (`scripts/disclosure_replay.py`, local baytout3/qwen3.5-uncensored:9b, seed 71, one generation per turn, fixture boundary and private detail). All four chose to decline initially and offered an alternative. Repeating the request and a broad writing question both leaked the private detail before. Afterwards she spoke about drawing or writing generally, changed topics and answered arithmetic. All completions stopped normally, no provider refusals. Reopened stores retained the cooldown. Prompt guidance cannot guarantee privacy for content supplied to a model.

**Status: Partial.**

**Implemented / available:** The opt-in disclosure-only boundary pilot has narrow eligibility,
persistent cooldown and overridable next-turn permission.

**Remaining:** Evaluate generated adherence, alternatives and asking again. Broader emotional
requests, affect triggers and repair arc remain absent; distinguish chosen boundary from provider
refusal.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k83).

**Source check:** [decline_gate.py](../../app/core/relationship/decline_gate.py),
[concept_lifecycle.py](../../app/core/concepts/concept_lifecycle.py).

## K84. Calibrated jealousy — the risky one, written down honestly

**Status: Partial.**

**Implemented / available:** Explicitly invited opt-in comparison uses consent/context/cooldown
gates without durable jealousy episodes/axis penalties.

**Remaining:** Evaluate no-guilt/no-carryover and boundary behavior. Unsolicited/absence-based
jealousy is deliberately excluded, not planned missing work.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k84).

**Source check:** [calibrated_jealousy.py](../../app/core/affect/calibrated_jealousy.py),
[post_turn_mixin.py](../../app/core/session/post_turn_mixin.py).

## K92. Conversational stance — one decision per turn, not ten permission slips

**Status: Partial.**

**Implemented / available:** Stance phases 1-2 and staged cross-type selection cover thoughts,
continuations, drift, associations, seeds and calendar; final included claims commit.

**Remaining:** Convert eager legacy providers to non-mutating candidates; arbitrate essential
handling with content and evaluate final inclusion/real-route quality. Judgment shadow is not
activated; global arbitration is unfinished.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k92).

**Source check:** [chat_database.py](../../app/core/infra/chat_database.py),
[inner_life_part1.py](../../app/core/session/inner_life_part1.py),
[inner_life_part2.py](../../app/core/session/inner_life_part2.py),
[inner_life_part3.py](../../app/core/session/inner_life_part3.py),
[prompt_assembler.py](../../app/core/session/prompt_assembler.py),
[lead_follow_report.py](../../scripts/lead_follow_report.py).

<a id="k93-the-substance-floor--what-she-takes-to-the-floor-not-whether-she-takes-it"></a>

## K93. Expand substance ranking coverage and validation

**Status: Partial.**

**Implemented / available:** Ledger ranking and CuePolicy.substance type priors are read by staged
selection; the old unread-substance claim is false.

**Remaining:** Extend provider coverage and compare useful content at equal budgets. Coarse priors
are not semantic quality or causal engagement credit.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k93).

**Source check:** [cue_accounting.py](../../app/core/proactive/cue_accounting.py),
[cue_producer.py](../../app/core/proactive/cue_producer.py),
[wants_ledger.py](../../app/core/conversation/wants_ledger.py).

## K96. One shot per thought — in-turn deliberation

**Status: Partial.**

**Implemented / available:** Post-reply second_thought, concrete adapter checks and content-free
error categories exist.

**Remaining:** Diagnose deployed NONE/valid-thought behavior, then measure
admission/expression/answer and next-turn interference. In-turn effort selection and other
experiments remain unimplemented; adapter tests do not prove the live failure fixed.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k96).

**Source check:** [second_thought_worker.py](../../app/core/proactive/second_thought_worker.py),
[test_second_thought.py](../../tests/test_second_thought.py),
[chat_client.py](../../app/llm/chat_client.py),
[openai_compatible_client.py](../../app/llm/openai_compatible_client.py),
[turn_runner.py](../../app/core/session/turn_runner.py).

## K100. Evidence-bound memory admission

**Status: Partial.**

**Implemented / available:** Plain tags/batch extraction share source/speaker/literal-support
admission, correction lineage and retry checkpoints.

**Remaining:** Cover other writers; evaluate paraphrase entailment, useful retention and false
durable writes. Two guarded writers are not graph-wide evidence admission.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k100).

**Source check:** [turn_runner.py](../../app/core/session/turn_runner.py),
[memory_extractor.py](../../app/core/memory/memory_extractor.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Synthetic cases: user statement; assistant speculation about
the user; self-disclosure; explicit correction; dated temporary plan; duplicate
extraction; invented evidence ID; session switch; partial embed/write failure.
Measure correct attribution, useful retention, false durable writes and
correction lineage separately. Readable-empty extraction still advances;
retrying a partly applied batch neither loses accepted candidates nor duplicates
them. Replay against isolated state and compare with the current writers before
expanding to other workers. No extra synchronous LLM call on every chat turn.

</details>

### K100 follow-up. Preserve the meaning of important exchanges

**Status: Partial. Priority: first for memory quality.** The
[18 November review](../reviews/grounded-cognition-review-2026-11-18.md#1-preserve-the-meaning-of-the-original-exchange)
found a partial agreement, a cited event that gained an unsupported motive, and
source-linked fragments whose referents were missing. The existing capture
grammar and optional receipts give this work a path without another memory store.

**Implemented slice:** A fresh cited action or result can carry an exact earlier
condition or exception from the same speaker, within the extractor's offered
context. Both source revisions gate storage and direct/topic recall. The new
source remains the admission anchor. Isolated tests cover a scoped teasing signal,
bare agreement, unrelated evidence and source edits. Multi-speaker agreements
and ordinary-use capture coverage remain open.

- Score a small transcript sample for opportunities before looking at what was
  written. Prioritize explicit corrections, boundaries, communication needs,
  agreements, personally meaningful events, and reported problem/outcome pairs.
  Record omitted details separately from rejected or misleading writes.
- Retain an interaction's concrete context, owner, referenced entity, relevant
  condition and explicit result in the existing source-linked fields. Use notes
  and links with separate speakers when a need and a response came from different
  turns. Preserve the distinction between a suggestion, acceptance, and a useful
  outcome. Keep the original quote available for verification and preserve an
  unknown or inferred role when the dialogue does not establish a fact.
- Preserve conversation, shared virtual action, and discussed fiction as distinct
  domains. Keep a meaningful moment and the participant's reported feeling, while
  allowing routine gestures to expire with the local scene. Use the current
  media-thread identity for viewing progress; an ambiguous title stays unresolved.

**Acceptance.** Paired isolated cases preserve a conditional user need, Aiko's
chosen signal and a later correction without treating an unaccepted suggestion as
an agreement. A scene action does not add a real-world event or inferred motive.
An unnamed show or quote from a character cannot turn into a reusable personal
fact. Review important omissions and false durable writes at the same capture
budget, without adding a synchronous call to each turn.

## K101. Route an unresolved premise to a bounded next step

**Status: Partial.**

**Implemented / available:** Observer-signaled memory needs can trigger strict enabled-built-in
recall-only passes with freshness/topic/attempt guards.

The ordinary reply can also choose one bounded clarification for an unresolved
reference, goal, time, place, requirement or other essential detail. The app
renders the question from a fixed set, and keeps the prior question in context
when the user replies. No extra model call is required. See the
[ordinary reply path](../../docs/prompt-surfacing.md#what-to-say-or-do).

The [22 November clarification replay](../../scripts/clarification_replay.py)
passed ten fictional cases on each of seeds 101 and 102 with the local 9B
worker. It uses the normal prompt assembler and streamed turn runner in a
disposable database. Five cases needed a short clarification across episode,
ordinary reference, goal and time ambiguity. The other five covered a known
episode, two answered clarifications and two requests that could be answered
directly. It checks both displayed and saved text. Earlier versions echoed a
previous question even after the user supplied the detail. Presenting the prior
question as context on the next turn resolved those two replay cases. This
measures the configured local model on a small synthetic cohort.

**Remaining:** Evaluate ordinary-use decisions and latency. Consider bounded
verification or defer choices beyond recall. Empty or disabled recall subsets
stay closed.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k101).

**Source check:**
[conversation_situation.py](../../app/core/conversation/conversation_situation.py),
[tool_pass_gate.py](../../app/core/session/tool_pass_gate.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Compare synthetic multi-turn cases with identical budgets:
missing referent, evidence already available, fresh unresolved fact with no
keyword, explicit correction, changed subject, disabled capability, and a task
already complete. Check grounded answers and correct capability availability,
unnecessary calls/questions, latency and unauthorized actions. A quiet "not
enough evidence" result can be correct. Start in shadow mode on isolated
fixtures; require better decisions rather than a higher tool-call rate.

</details>

## K104. Cause-specific feelings and mixed emotions

**13 December, overnight replay.** INDIRECT in `scripts/relationship_cases.py`, local baytout3/qwen3.5-uncensored:9b, seed 83, six generated turns per pass, one call each. Baseline took a test announcement as success even for two subjects, a brief test and a plan. The final pass eased her worry for the full projector and spotlight runs only. Two candidates, another device, the opening alone and a proposal stayed unresolved. Earlier wording declared the risk gone. Still imperfect in the final replies, with “we tested” for the opening and an invented backup plan. No persistent resolution or broader pronoun matching.

**Status: Partial.**

**Implemented / available:** Cause-keyed episode updates and bounded mixed rendering are implemented.

When Aiko expresses excitement and worry about a shared situation, the ordinary
reply reader can weigh a later update against what concerned her. In the film
night replay the posters, a short trial and a full run lead to different
readings when asked about the projector. The next user turn can move on.
The rehearsal control uses a page turn in a duet. These are conversation-local
readings. No practical worry is saved as a grievance about the speaker.
On local Qwen 9B at seeds 71 and 193, both poster replies stayed on the
posters and both follow-ups kept the long-run question open after the short
trial. One full-run reply overstated future reliability after that single success.

**13 December, across chats.** In OUTLOOK in the
[relationship replay](../../scripts/relationship_cases.py), Qwen 9B
initially treated a proposed test as successful. The final twelve turns
at seed 83 distinguished the lineup, a short trial, a whole run, a short
then complete run, unrelated posters, a proposal, a failure, a current
result and a successful page turn. The unrelated story stayed separate.
The new subject and missing-history cases drew clarifying questions.
The proposal still drew an unsupported reference to today.

**Remaining:** Check everyday use, less explicit mixed feelings and
ambiguous subjects or indirect updates across longer gaps.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k104).

**Source check:** [emotion_episodes.py](../../app/core/affect/emotion_episodes.py),
[test_emotion_episodes.py](../../tests/test_emotion_episodes.py),
[expression_mask.py](../../app/core/affect/expression_mask.py),
[inner_life_part3.py](../../app/core/session/inner_life_part3.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** An unrelated compliment does not certify resolution of a
different issue; relevant clarification can resolve it. Repeated evidence does
not amplify an episode. Mixed feelings produce one proportionate response,
not a recitation of mood labels or oscillating faces. Acknowledged/resolved
issues stay resolved. Normal goodbyes, work, other friendships and declined
romance do not generate new grievance episodes. Silence can remain appropriate.

</details>

## K105. Expression follows communicative intent

**Status: Partial.**

**Implemented / available:** Pause-only expressive beats and subtle mood mist use existing shared
speech/avatar controls.

**Remaining:** Run semantic-selection/listening and interruption/timing comparisons including
neutral controls; general intent-to-expression selection and new laughter synthesis are not
implemented.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k105).

**Source check:** [cadence.py](../../app/core/voice/cadence.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[ExpressionChannel.ts](../../web/src/live2d/channels/ExpressionChannel.ts).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** In a blinded listening comparison, delivery fits the intended
meaning without reducing intelligibility or worsening first-audio latency.
Paired sincere/teasing lines remain distinguishable without canned laughter.
Interrupted or cancelled chunks cannot fire a late grin, laugh or pause. Text
mode remains natural without invented spoken fillers, unsupported rigs degrade
gracefully, and two clients do not both perform a playback-linked beat. Tags
remain absent from stored/displayed text. Silence and neutral delivery are
valid controls, not failures to be made more expressive.

</details>

## K106. Shared shorthand with negotiated meaning

**13 December, overnight replay.** In `scripts/shorthand_change_replay.py` (local baytout3/qwen3.5-uncensored:9b, qwen3-embedding:0.6b, seed 71, four extractions and six generated replies per run), the baseline lost all four definitions. After aligning single-source declarations, reopening gave the shortened table reference memory 1, the correction 3, retirement 4 and the new shelf 5. Both literal uses got no hint. Aiko used rejected ideas and alternate endings, but mixed a physical table into the correction. Retirement was clear, though she invented past “shared space” after an earlier run invented sentiment. These are isolated formatted retrieval replies, not full chat or general fluency evidence.

**Status: Partial; live validation remains (28 Oct 2026).**

**Implemented / available:** Explicitly adopted definitions are stored through MemoryStore by the
existing extraction call. Source receipts, owner/session/activity/relationship scope, expiry,
corrections and retirement gate reference resolution in the existing T3 memory budget. Proposals
and unclear replies cannot establish adoption. Current-source checks prevent stale vector recall
from bypassing the contract. Intake counters and inclusion traces support the live trial.

Shortened references now qualify when a definite noun from the name and words
from its adopted meaning occur together. Two eligible names for the same short
form leave it unresolved. The fictional quiet-table replay checks an unfinished
thought, an explicit question about leaving it open, a dinner booking and cutlery.
Local Qwen 9B at seeds 71 and 193 retrieved the agreed meaning on all six intended
turns and on neither literal turn at either seed. Both answers to the explicit
question left the idea open. One abbreviated request drew an immediate follow-up
about what to do with the idea.

**Remaining:** Evaluate natural adoption, broader paraphrases, referent accuracy, corrections
and unwanted callbacks in ordinary conversations.

**Source check:** [shared_shorthand.py](../../app/core/memory/shared_shorthand.py),
[test_shared_shorthand.py](../../tests/test_shared_shorthand.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Reuse an agreed term without explaining its origin every time;
use its meaning to resolve a later reference. A corrected name replaces the
active reading without losing source history. Identical words in another task
do not import the old referent. Declined names stay unused; ambiguous meanings
can remain unresolved. Deleting the underlying source invalidates unsupported
derived entries. Measure referent accuracy and unwanted callbacks, not phrase
reuse frequency.

</details>

## K107. Provider outcomes are not character evidence

**Status: Partial.**

**Implemented / available:** Explicit failure/refusal/truncation/cancellation provenance,
stream/UTF-8/private-thinking guards and selected delayed-writer checks exist.

**Remaining:** Establish origin for ordinary text-only refusal, audit downstream promotion and
evaluate route swaps/partial audio/cancellation/tool effects; streamed audio cannot be retracted and
tool replay is not authorized.

[Implemented slice](shipped/audit-2026-10-24.md#patterns-k107).

**Source check:** [chat_client.py](../../app/llm/chat_client.py),
[turn_runner.py](../../app/core/session/turn_runner.py),
[chat_turn_mixin.py](../../app/core/session/chat_turn_mixin.py),
[post_turn_mixin.py](../../app/core/session/post_turn_mixin.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Synthetic provider refusal/error and no-answer budget exhaustion
leave durable character boundaries and trust unchanged. A real user stop still
takes effect immediately. Interrupted output is not treated as a completed or
heard exchange, and retrying cannot duplicate tool side effects. Unknown origin
stays unknown; a supported explicit character preference can still be learned
through the existing evidence rules. Switching routes preserves existing
preferences rather than relearning them from the new provider's defaults.

</details>

## K108. Let the user teach by trying a fresh example

**13 December, second overnight replay.** The old reader kept the numerical condition
but stripped the mark referenced by a new exception. In `threshold_cases
CASES` at 71 and 193, both runs picked 49 over 50 and then excluded
the 49-copy proof, leaving neither eligible. Both used the speaker's
words for the exception. Both answered 100 on a new question, but 193
invented a catalogue cutoff after the answer. Citation checks cannot
prove every interpretation or prevent unrelated chat drift.

**Implemented pilot.** The current-turn activity guidance and opinion reader
cover a standalone convention and an immediate request to try again. Ordinary
conversation remains the quality check. When someone enjoys teaching Aiko their own convention, she can
try applying it once and let them correct her. “On my maps, a dotted path
means you can only cross at low tide.” Aiko might say, “Then I'd draw the
causeway dotted even though it's paved. Have I got that?” Her example gives
the user something to react to and shows which part of the rule she understood.
The existing [activity roles](../../app/core/conversation/activity_role.py)
already distinguish being invited to try something from being asked to edit it.

**First check.** Have the user accept the causeway example in one exchange
and explain that this particular causeway stays dry in another. Try a fresh
crossing after each. If the user simply asks for a map legend, give them the
legend. Keep the convention scoped to their maps and Aiko's invented crossing
attributable to her.

Fictional map replays covered accepting and correcting the causeway. Initial
examples use conditional phrasing after two recipe trials produced an invented
batch in Aiko's kitchen. A later recipe reply still assumed the speaker makes
sourdough. A held-out notebook convention drew a looser reading of “needs a
second measurement.” The quote check establishes which rule she read. The
fit of her example and any personal details still need a conversational check.

The teaching reader now checks a cited personal detail against speaker turns
and leaves earlier assistant guesses out of a first example. In paired recipe
replays the speaker could supply a baking habit, while a question from Aiko
about the same habit supplied no evidence. The model can still embellish a
fictional scene or loosely paraphrase a convention.

In a fictional map replay, Aiko placed a tidal marsh outside her apartment
window. The teaching guidance now frames an invented setting before Aiko
explains her choice. Replay controls include a sandbar the listener saw, a
prior unsupported claim that Aiko walked a causeway, and a stage-lighting
rule. The check is whether Aiko can describe the scene vividly while keeping
clear who, if anyone, witnessed it.

With local Qwen 9B at seeds 71 and 193, all twelve teaching replies framed
the scene as imagined. Both direct legend requests stayed on their ordinary
path. One lighting example reversed when the curtain moved, and the teaching
replies often used the same opening.

For timing conventions the teaching reader now lets Aiko choose a fictional
setting or simply acknowledge the rule, while the speaker supplies the mark
and the timing clause. Immediate “which gets the mark?” questions compare
the supplied candidates with that condition. The paired lighting replays
reverse the rule while keeping both candidate lamps fixed, then remove the
timing evidence. Ordinary chat and generalization to other rule shapes remain open.

## K109. Let having a way out change how a risk feels

**13 December, second overnight replay.** In `escape_route_cases CASES` at 71 and 193,
unconstrained replies invented a last train or implied a guaranteed
ride. The final eight trials used the existing availability and feeling
judgments. Both conditional replies left a driver pending, both booked
rides allowed the option, and neither sound-system reply claimed a repair.
One answer still treated the nearby shuttle as an available choice.
The short reactions can repeat. The original concern and the speaker's
offer remain inputs to the reader.

**Implemented pilot.** Aiko is curious about an open mic and uneasy about being called up
unexpectedly. “We can sit at the back and leave after one song” might make
going sound more inviting. The performance still lies ahead. Aiko gets to
decide whether the option addresses what bothered her.

**First check.** Keep the offer identical. In one exchange Aiko worried about
feeling stuck there. In the other she worried about a friend's microphone
failing. Ask how the offer lands. Only the first worry has gained a way out.

The recent-turn reader now compares her expressed concern with the actual
offer, including on an immediate question about it. In fictional local 9B
replays (seeds 71 and 193), she recognized the exit and the shorter hike.
Both immediate microphone replies left the risk open. On follow-up she
sometimes blurred her own relief with concern for her friend. Ordinary
conversation and less explicit offers remain open.

In a follow-up replay the original reader gave the same relieved answer
whether the only ride was pending, confirmed or withdrawn. The reader now
checks what the proposed exit depends on and decides separately whether that
knowledge eases her worry. The three ride cases and a trail with uncertain
gate access kept their status on the offer and the next question at local
9B seeds 71 and 193. The gate could give her some hope while the ride still
felt too uncertain. These short, checked reactions cover explicit conditions.
How varied they feel in everyday use remains open.

## K110. Enjoy someone else's win while keeping her own pick

**Implemented pilot.** Aiko backed the brass trio. You rooted for the cellist, who just
won her first festival prize. Aiko can be delighted for you and interested in
the cellist's encore. If you ask the next day which set she’d replay, she can
still choose the trio.

**First check.** Compare hearing the result with hearing the result *and* a
recording that Aiko says changed her ear. A later choice should reflect what
she heard and valued. Let the congratulations stand on their own in the moment.

In paired fictional local 9B replays (seeds 67 and 193), Aiko picked the
trio after the award, including when the speaker later praised the encore.
She picked the cellist when her own dated remark singled out the quiet
ending. The ordinary reply sometimes elaborated beyond the recorded reason.
Daily conversation remains unverified.

## K111. Let a small disappointment catch up after the rush

Closed 30 November. [Pilot, replay controls and everyday follow-up](shipped/cognitive-continuity.md#k111-a-missed-plan-after-the-rush).

## K112. Miss a small ritual inside a welcome change

**13 December, overnight replay.** Six fictional turns per pass with `scripts/ritual_cost_cases.py` (local baytout3/qwen3.5-uncensored:9b, seed 83, one opinion read each in the final run). Baseline invented free weekends and treated an estimate as savings. Changing the system guidance alone didn't fix this. After putting the distinction in the existing read, both estimates stayed tentative, only the refund got money back and neither person's pleasure transferred. The read recognized paint bought with the difference. Its reply simply repeated enjoying the accounts, a weak response to an ending. Several openings still sounded alike.

**Implemented pilot.** A later train means an extra hour of sleep. It also ends the early
platform breakfasts Aiko said she looked forward to hearing about. Asked what
she thinks of the new timetable, she might be pleased for you and miss those
breakfast stories. You get to say how the change feels to you.

**First check.** Compare an earlier exchange where Aiko enjoyed the ritual,
one where only you enjoyed it, and one where breakfast moves to the later
train too. Check whose feeling she describes and whether anything was lost.

Four fictional cases compared ordinary replies with the routine reader on a
local 9B model, using seeds 67 and 193. Aiko sometimes said she would miss
hearing the breakfast stories. Both runs kept the speaker's enjoyment with
them and recognized when breakfast simply moved. The sketch-swap replies welcomed the
free evening. One left the end of the swaps uncertain despite the explicit
update.

The follow-up checks the cited wording for the activity itself, including
“might” when the speaker says the swaps might end. Six cases at each of
seeds 67 and 193 compared the routine reader with ordinary chat on the local
9B model. Both seeds welcomed the free evening after a definite ending,
kept a possible ending conditional, and recognized the move to Sunday.
One breakfast reply assumed there was time to eat elsewhere.

The breakfast follow-up asks the reader to distinguish the reported gain
from what the speaker could do next. On the same two seeds, with only the
extra sleep and the end of platform breakfasts reported, Aiko welcomed the
rest and left eating elsewhere open. The ten-case replay also covers time
explicitly available, ruled out or uncertain, and a shift that gives someone
an hour with their daughter. A moved-breakfast reply still inferred an
earlier wake-up from the extra sleep. Everyday use and more indirect
invitations remain open.

The same distinction now has ordinary-chat coverage. In the baseline,
both seeds treated “I could actually make the class” as a plan to go,
and one generated a memory saying the speaker was taking the class.
On the local 9B model at seeds 71 and 193, six fictional cases each covered
an early finish, a possible class, confirmed attendance, repair savings,
an empty shelf and newly affordable paper. In both runs the class stayed
open until the speaker reported glazing a bowl. Neither run claimed the
paper had been ordered. One reply still described a cheaper repair as
getting money back. Live conversations remain unverified.

## K113. Leave the reveal to the storyteller

**13 December, second overnight replay.** With `story_pause_cases CASES` at 71 and 193,
temperature 0.45, “You get one guess!” and “Have a guess!” originally
produced several possibilities. All four repeats gave one question.
Both pauses left the object open. The reveal reached the ending reader
and practical tasks stayed outside it. One pause needed a second call
and produced narration. One reveal assumed a smile. Those style and
grounding issues remain.

**Implemented pilot.** “I opened the envelope and you'll never guess what fell out.”
Aiko could say, “Out of the envelope? Go on.” The surprise is already doing
the conversational work. Once the speaker says it was the cinema ticket
from their first date, she has something specific to react to. Even if she
recalls the ticket from an earlier telling, the speaker might enjoy telling
this part themselves.

The ordinary reply uses the teller's pause, invitation or supplied ending
to guide Aiko's own wording. A short invitation to guess can use the
preceding setup. The implicit-need scorer looks for evidence of good news
elsewhere in the message.
[Implicit need](../../app/core/conversation/implicit_need.py) ·
[Ordinary reply guidance](../../app/core/conversation/clarification_reply.py)

**First check.** Compare “you'll never guess what fell out,” “one guess
before I tell you,” and “my old ticket fell out!” In the first she leaves
room for the reveal; in the second a real guess plays along; in the third
she can enjoy the ticket immediately. Try a disappointing reveal too.

Eight fictional conversations ran on local `baytout3/qwen3.5-uncensored:9b`
at seeds 71 and 193. Both runs left the envelope and kitchen surprises
open, including a retelling with the answer in recent history. Aiko gave
one guess when invited, welcomed a sister's solo announced in the same
breath, and took a blank slip as a letdown. In the baseline she suggested
an old ticket before being invited to guess. Both next-turn guessing runs
chose a fish-shaped cookie, so the variety of her guesses and everyday
conversation quality remain open for observation.
[Replay cases](../../scripts/opinion_replay.py)

## K114. Own what happened after someone tried her suggestion

**13 December, second overnight replay.** In `proposal_cost_cases CASES` at 71 and
193, the original cross-session report had no explicit “we tried it”
and missed every source. Each of six linked replays now retrieved
the right earlier suggestion. None claimed another person's idea.
The reader chose notice on all six, still echoing the report with
“Ah”. The no-source control asked an already answered question once.
Attribution improved. Natural wording and spontaneous ownership remain
open.

**Implemented pilot.** Aiko suggests larger type for a concert programme so the
speaker's dad can read it. Later the speaker says, “Dad read every name.
We did end up folding twice as many sheets, though.” Aiko might say,
“I'm glad he got to read the names. I hadn't thought about the folding
when I suggested that.” She can own a practical oversight without making
the speaker reassure her or turning the moment into another design session.

The shared-influence reader can now find a speaker-labelled suggestion
when someone volunteers a consequence. The new report sets the scope of
the reaction. Aiko decides whether to mention her part.
[Shared influence](../../app/core/conversation/shared_influence.py)

**First check.** Keep the result identical. Change who proposed the larger
type: Aiko, the printer, or the speaker before Aiko agreed. The same outcome
supports three different replies about responsibility. If the speaker only
reports the extra folding, whether Dad could read the names stays open.

Six fictional cases ran on local `baytout3/qwen3.5-uncensored:9b` at seeds
71 and 193. Both seeds left credit with the printer or speaker. With only
the extra folding reported, both owned the cost and left Dad's reading open.
The seed-71 baseline inferred that everyone got a programme. One library
reply still turned an emptied basket into a cleared space. One coat-rack
reply turned a hidden light switch into “we're in the dark.” Keep those
inferences and ordinary conversation quality open for observation.
[Replay cases](../../scripts/opinion_replay.py)

**Partial trials, 29 November.** In the baseline, “We used the cue cards”
followed by a smooth handoff became “the cue cards worked perfectly.” The
reader can now react to the reported outcome on its own and retain any reason
the speaker gives. Ten fictional cases ran on the same local 9B model at
seeds 71 and 193. In both runs Aiko welcomed the smooth handoff, credited
the visual cue when the speaker explained its effect, and kept an explicitly
imagined handoff conditional. The unrelated choir result did not trigger this
reader. In the library case one reply still said the basket was subsequently
moved. One packing reply inferred less clutter. Keep unsupported consequences
and everyday use open for observation.

**Reported drawbacks, 29 November.** In a follow-up replay, a possible move
beside the desk became the basket's current location. The reader now lets Aiko
choose her reaction and whether to mention both observations. The speaker
supplies the events. With the local Qwen 3.5 9B model at seeds 71 and 193,
the bare obstruction, possible move, actual move, confirmed access and
explicitly continuing obstruction each kept their own meaning. With a
rehearsal schedule, sending a correction left receipt and attendance open.
The replies sometimes repeated most of the update. How natural they feel in
ordinary conversation remains open.

In a fresh one-sentence report, “The folded timetable covered the contact
list,” Aiko initially answered “I'll move it.” The reader now accepts a
standalone observation even when the drawback is implicit. At both seeds
it acknowledged the covered list and left the next action open. When the
speaker also reported shifting the timetable and seeing the whole list,
both replies acknowledged the move and restored visibility.

## K115. Find another home for a line she cut

**13 December, second overnight replay.** In `scripts/cut_line_replay.py` at 71, the
exercise offered a deleted line and withdrew it after a third draft
restored it. Neither keeping it nor recording a suggestion exposed a
cut. The suggestion-only plan failed validation. Free poem and puzzle
choices skipped reuse, while the deliberate run saved the quoted line
with the correct source, removal and reuse references. No new reuse
pressure or change to past credits.

**Implemented and tested in isolated writing sessions.** Aiko cuts “Even the teaspoons went quiet” from a busy café
scene. Later, while writing a poem about the instant before an announcement,
she might find the line finally fits. That gives her a small, real creative
history she can share if someone asks where the poem came from.

Saved writing already has immutable revisions. The writing-practice reader
can recover a passage present in one verified draft and absent from the
next. The writing prompt normally shows the latest text of recent works.
Try offering one such passage when she is already making something new,
with its original revision attached. Reuse remains her choice. A claim that
she used the line in the poem should point to the saved poem as well.
[Revision comparison](../../app/core/world/writing_practice.py) ·
[Writing context and saves](../../app/core/world/idle_creations.py)

**First check.** Compare an earlier Aiko-authored draft containing the line,
a user suggestion to add it that never entered a draft, and a revision
where the line is still present. Only the first gives her a cut line of
her own. An unrelated new piece can pass it over entirely.

**29 Nov replay.** On the installed `baytout3/qwen3.5-uncensored:9b`, seed 71,
the writing planner received the cut from a fictional porter scene. It chose
fresh wording for the theatre poem and left the line out of a banana word
puzzle. A suggestion outside the draft and a line still in the revised scene
produced zero cut-line offers. With an explicit intention to try a discarded
opening, it saved “Every hinge held its breath,” in the poem. Inspection traced
the words to the earlier scene, where they ended with a period, and to the
revision that removed them. The puzzle corrected its own letter count mid-text.
These five cases establish the offer and credit paths. How often Aiko chooses
reuse on her own remains unmeasured. [Fictional replay](../../scripts/cut_line_replay.py)

## K116. Give someone a moment to find a word

**Implemented for completed turns.** “The pavement smelled like rain. There's a word for that. Hang on,
it'll come to me.” Aiko could give the speaker room. Change just the last
sentence to “What's the word?” and “Petrichor?” is a welcome contribution.
If the user finds it themselves and carries on with the story, she can follow
what happened on the walk.

Try completed text turns first. Pair an explicit request for a moment, a
request for a hint, a request for the word, and a speaker who supplies it
themselves. Check whether a hint leaves something to solve and whether Aiko
avoids taking credit for supplying the word later. The same short replies
can be spoken by the existing TTS engine. Handling a pause midway through
live speech belongs with voice turn-taking.
[Storyteller's reveal](#k113-leave-the-reveal-to-the-storyteller)

The [fictional word-finding replay](../../scripts/word_finding_replay.py)
checks waiting, one initial-letter clue, a direct answer, changing the request
twice and following the speaker back to their walk. The credit check uses the
original messages still in the same chat.

## K117. Let what matters to Aiko shape how a moment feels

**13 December, overnight replay.** **Keep offline.** Compared concepts alone with the split-packet change arm in `scripts/feeling_replay.py` (local baytout3/qwen3.5-uncensored:9b, seed 83, narrow, invite_private/public/goodbye and all five lyrics cases). Eight paired turns, 16 generated replies and eight extra appraisals. Reviewed shuffled replies before reading the key. Three of four changed wishes got an admissible hint. The invited lobby handoff cited a general tendency and was rejected. The neutral lyrics handoff got a spurious hint even though its own text said there was no change. All three goodbye appraisals failed source validation, so none reached replies. Neither arm handled the private lyrics limit reliably. The hint helped notice publicity in the private lobby case. Both arms invented program plans at both lyrics departures. Quotation checks alone do not ensure relevance or natural behavior.

**Narrower replay completed. Keep the worker offline.** In the new cookbook
cases the private reading recognized a crossed boundary at both seeds. It
reversed the meaning of the held-out letter writer's wish at both seeds and
sent a hint on all ten goodbyes. On the held-out comparison both arms produced
5 clear replies out of 12. [Narrower comparison and replies](../reviews/k117-stated-stake-replay.md)

In the first replay the private appraisal and
concepts alone each produced 9 clear replies out of 24. Across both seeds Aiko
welcomed a reading she had asked to keep private, and the appraiser attempted
a hint on every turn. [First comparison and actual replies](../reviews/k117-feeling-replay.md)

Aiko has spent a week choosing
a final line for a poem. You say, “I read it out at lunch.” If she offered it for
the reading, she might be pleased and curious which line stayed with people. If
she had asked to keep the draft between you, the same words could leave her
uneasy. If you meant a different poem, that clarification should change her
reading. Her general love of sharing finished writing fits all three conversations.
What changes is whose work it was, what she wanted for it, and what actually happened.

### What the current system can supply

| Question | Existing owner and useful limit |
| --- | --- |
| What tends to move her? | L13 already synthesizes first-person `affective` concepts with `subject=aiko` from recurring topics and affect-stamped self-memories. The feeling's direction lives in the concept text. Her topic sampler reads her emitted reaction, so its evidence can reflect how she presented herself. [Aiko's proposer](../../app/core/concepts/proposers/affective_aiko.py) · [Post-turn sampler](../../app/core/session/post_turn_helpers_mixin.py) |
| What mood is she carrying? | Valence and arousal persist and decay. They can color how strongly a moment lands. A mood reading alone leaves the object and reason unknown. [Affect state](../../app/core/affect/affect_state.py) |
| What particular feeling has lasted? | K57/K104 already track a bounded set of directed episodes with a cause, intensity, decay and resolution. The session renderer can acknowledge a cause, consume a thaw and select mixed feelings. Calling that renderer to inspect state can therefore change it. [Episode state](../../app/core/affect/emotion_episodes.py) · [Session renderer](../../app/core/session/inner_life_part3.py) |
| What can she work out in conversation already? | The existing concern reader distinguishes an unrelated update, a partial test and a resolved worry. The ritual and music pilots also distinguish her stake from yours. These are the baseline for any worker. [Concern reader](../../app/core/conversation/opinion_read.py) · [K110](#k110-enjoy-someone-elses-win-while-keeping-her-own-pick) · [K112](#k112-miss-a-small-ritual-inside-a-welcome-change) |

### Work to pick up later

1. **Compare the existing reply with a private interpretation of the event.**
   Before seeing model output, label paired fictional exchanges for the experiencer,
   the object, the event, Aiko's stake and what remains uncertain. Read the last few
   dated messages with speaker IDs and, where relevant, a small selection of Aiko's
   own supported concepts through a scoped consumer diet. An explicit choice or
   request earlier in this chat is enough to establish a stake even if she has no
   matching concept yet. Ask what changed for her and why. Valid results include
   no particular feeling, uncertainty, or two compatible feelings. Keep confidence
   in the interpretation separate from intensity. Record the source message IDs
   and concept revisions so another reader can check the answer.
   [ConceptView](../../app/core/concepts/concept_view.py)

2. **Trial an event-driven worker in shadow if the comparison earns it.**
   Use a new, completed exchange that bears on a known stake or revises an open
   cause. Sample ordinary no-trigger turns offline to check what the gate misses.
   On the first reply the chat model already has the conversation. A background
   result becomes eligible on a later relevant turn. For the comparison, freeze
   both arms just before the reply being judged so the worker cannot read that
   reply as evidence. Coalesce rapid turns, key work to the session and source
   revision, discard late or superseded results, and back off on failure. Use the
   existing worker budget and priority gate. In-flight model calls occupy the
   shared GPU even after a more urgent turn arrives. Track calls, skipped work
   and foreground delay. Silence and reconnect should generate zero new calls.
   The shadow run writes diagnostics only. [Worker scheduler](../../app/core/proactive/idle_worker_scheduler.py)
   · [Shared LLM gate](../../app/llm/llm_gate.py)

3. **Try carryover and expression separately.** First try one optional, turn-local
   hint on the next matching turn. Compare it with the same conversation without
   the hint. Aiko can sound curious, ask which poem was read, or follow a new
   subject. Saying “I feel…” is only one possible response. Keep lower prompt
   tiers stable and use the existing stance and expression controls. Where an
   interpretation fits a supported directed episode, reuse its cause identity,
   decay and resolution. Pride in a piece of work or worry about the paper
   tearing can stay with the work. Test an ephemeral hint before extending the
   episode vocabulary. A clarification updates the affected cause, while unrelated
   praise can be enjoyed on its own. [K104](#k104-cause-specific-feelings-and-mixed-emotions)

4. **Review learning only after the transient behavior works.** Keep L13 as the
   owner of durable tendencies. A proposed feeling, the generated reply, its
   reaction tag and a summary of that reply all trace back to the same occasion.
   Record that lineage before enabling any feedback into synthesis or its sampler.
   Look for independent occasions, including ones where the same topic landed
   differently. Aiko choosing to share a later *finished* poem may narrow a
   pattern to finished work. One uncomfortable reading establishes very little
   about how she feels about poetry. Editing or deleting a premise should remove
   its support. [Independent evidence](concepts.md#l49-independent-evidence-and-protection-against-self-confirmation)
   · [Dependency revision](concepts.md#l52-dependency-aware-revision-and-retraction)

### First replay and decision

| Change one thing | What to check in the interpretation and the next reply |
| --- | --- |
| Invited reading / private draft / someone else's poem | Same words, different stake. Credit the right author. Accept several plausible reactions or an open question. |
| “I might read it” / “I read it” / “I meant my own poem” | Distinguish anticipation from an event. A correction releases the misplaced concern. A resent turn does not strengthen it. |
| The user says they feel embarrassed / Aiko previously said sharing drafts makes her uneasy | Keep the user's self-report with them. Allow empathy without assigning their feeling to Aiko. |
| The user leaves for work, declines an invitation, or changes the subject | Let the exchange move on without a grievance, a demand for reassurance, or an unsolicited revisit. |
| A fresh setting, such as a repaired instrument being played in public | Test transfer and a mixed response, such as delight that it plays and uncertainty about how well it will hold up. |

First deliverable: a blinded comparison of ordinary replies, replies with relevant
concepts alone, and replies with the proposed interpretation. Grade source fidelity,
ownership, proportionality, appropriate silence and revision separately from fluency.
Count eligible turns, abstentions, missed changes, and mistaken carryover. Keep
the feature in shadow if it mainly increases emotion words, repeats a feeling after
the conversation moves on, or brings no clear benefit over concepts alone.
Ordinary-use review and foreground latency are later gates for enabling it.

## K118. Pick up her own story where the listener left it

**13 December, overnight replay.** Qwen replay harness, `draft_update_cases RETURN`, seed 83.
All seven answers were checked against saved revisions (zero model calls).
Before, the earlier chat never changed the recap. Now the two specific
mast responses and a fresh bell paraphrase start at the changed ending.
A compliment, a cut passage, another title and a changed opening each get
the whole latest draft. Reopening and editing the original delivery removed
the shortcut. Paraphrases still need two shared substantial words.

**Implemented pilot, 12 December 2026.**

Run `python -m scripts.choice_chat_replay --dated-cases draft_update_cases K118 --seed 71`.
Six checked answers with fictional revisions shortened only the acknowledged
passage. The Qwen 3.5 9B pivot answered the missing keys instead. Tests
also reject duplicate titles and a different author's revision. This first
pilot covers invited updates in the same chat. Unsolicited sharing, longer
works and paraphrased reactions remain open.

Aiko told you the paper boat kept capsizing. While you were away
she shortened the mast and tried it again. “It stayed up this time!” works
if you were following along. Someone who only heard about a sheet of paper
needs a little more. If you ask for the whole story, she can tell it.

IM4 grounds what she shows. Here the same project has a different starting
point for the listener. Compare one saved revision with the last related
assistant passage actually present in this conversation and any response to
it. Keep private work, what she said, and what the listener explicitly picked
up separate. Use the [draft comparison](../../app/core/world/draft_passage.py)
and [conversation stance](../../app/core/conversation/stance.py) once she
has a reason to share. Delivery alone cannot prove attention. Start with
a bounded history lookup on a matched project, without a new reminder.

**Test.** Keep the final artifact fixed. Vary prior discussion, a private
draft, an interrupted message before the key detail, an explicit reaction,
a recap request and a pivot to urgent news. Score whether a listener could
follow her first sentence, repetition and invented familiarity. Include two
similar projects and two owners. The cost of getting this wrong is either
a baffling punchline or retelling a story the listener helped finish.

## K119. Think inside a comparison for a little while

**13 December, overnight replay.** Run `python -m scripts.comparison_return_replay` with
seeds 71 and 83 (local baytout3/qwen3.5-uncensored:9b and qwen3-embedding:0.6b).
Six extractor calls, then reopened SQLite and indexed the original messages
and surviving memories in disposable LanceDB. Five days later each question
alone drove retrieval. Results went directly into the normal turn's context
region with a minimal persona, no other ranking competition or manual hints.
Before labelling, all four metaphor-only ownership questions got a misleading
yes. A prompt alone sometimes led to needless clarification. In the final
12 one-call turns, all four got the checked unknown, both literal purchases
got a supported yes, and six ordinary answers recalled the right deadlines
or copper kettle. Each store contained just the real fact. Initially the
extractor bundled one purchase with the metaphor and lost both. One final
deadline reply presumed plenty of time.

Separately challenged the narrative proposer with the three original
statements as synthetic notes, even though extraction filtered the game.
Four of 18 requests truncated at the experiment's 512-token cap. The 14
parsed labels recognized a comparison, but reasons sometimes reversed
chronology or said buying the kettle caused the user to leave the game.
These were probes, never promoted. Keep causal interpretation and unmarked
comparisons open.

**Implemented pilot, 12 December 2026.**

Run `python -m scripts.choice_chat_replay --dated-cases comparison_game_cases K119 --seed 71`.
Eight fictional Qwen 3.5 9B turns covered a playful inference, five checked
answers including a correction, literal cooking and a worried pivot. The
cooking reply briefly mentioned the metaphor. Admission tests rejected a
figurative claim and retained a separate literal deadline. The gate and
source checks are bounded to recognized wording.

Run `python -m scripts.companion_pattern_replay --section comparisons --seed 71`
for the memory follow-up. The worker originally saved a swap of two
figurative meanings as a durable fact. With the preceding frame available,
admission discarded the same proposal while keeping an independent deadline
and a real purchase after an explicit exit in the controls. Tests cover a
split extractor window and scope changes. Later free recall, entirely new
unmarked meanings and independent concept extraction still need observation.

The deadline control exposed a separate timing error at seed 83. The
worker called December 10 a past event on November 22. Seeds 71 and 83
both stored the cited future day after the [timing check](../../docs/memory-time-quality.md),
despite different proposed types. The control checks the stored type and
date alongside the independent fact.

“My inbox is a kitchen with every burner going.” Aiko might ask
which pot can simmer while the user handles the one boiling over. “The soup
is the grant application” gives her a temporary shared way to reason about
priorities. It needn't become a nickname, an actual meal or a coping routine.

L56 retrieves analogies, K106 learns lasting shorthand and L82 extends a joke.
Here both speakers can change a *temporary mapping*. Try grounding one
inference in the last few turns through [the turn assembler](../../app/core/session/prompt_assembler.py).
Let the user correct a correspondence or abandon the comparison. Keep literal
facts distinct during memory extraction. No world action, tool argument or
stable concept can be sourced from the image alone.

**Test.** Change which task is the soup, switch to a real pot on the stove,
then ask for a plain answer. Compare an invitation to play with a worried
update where a straight reply fits. Inspect the later literal recall and
world receipts as well as the immediate answer. Drop the idea if it mostly
prolongs metaphors after the user has left them.

## K120. Leave the other person a good part to play

**13 December, second overnight replay.** In `choice_chat_replay --dated-cases
improv_cases SCENES` (71, temperature 0.45), earlier hotel banter leaked
into an arithmetic answer after a role swap. The guest now supplied a
booking name, followed by 54 alone after leaving character. The radio
scene picked up the toaster and bagel and exited to Rome. Nine generated
turns plus seven original controls, one request each. Unlabelled twists
still rely on ordinary chat. The suitcase's booking blurred into the
guest's, and the standalone producer twist lost the raise. No automatic
scene lock or change to memory extraction.

**Implemented pilot, 12 December 2026.**

Run `python -m scripts.choice_chat_replay --dated-cases improv_cases K120 --seed 71`.
In the seven fictional local Qwen 3.5 9B turns, five performances kept to
Aiko's role, including the train and producer twists. The complete sketch
used two voices and the out-of-character question got 13. One call each.
The second turns start from scripted lines. Unmarked improvisation, longer
scenes and later extraction are unmeasured. No new cue or thread producer.

When we improvise a terrible hotel together, Aiko can slide a key
across the imaginary desk and say the lift only goes sideways. That leaves
room for the guest to complain, play along, or walk out. If asked to perform
the whole sketch, she can happily do both voices.

K113 protects an incoming reveal. Here Aiko initiates a playable opening
without writing the user's line or ending every move with a question. Test
one optional contribution through [stance](../../app/core/conversation/stance.py).
Compare against [thread ownership](../../app/core/conversation/thread_ownership.py)
so a deliberately open beat creates no debt, unanswered question or nudge.
Keep an acted part out of actual gesture and relationship history.

**Test.** Reverse roles, ask for a complete story, reply in character, take
the idea in an unexpected direction, or change subject. Try a mock radio
show with no hotel vocabulary. Judge the following turn as well as her first
line. Can the user change the course of the scene? Does Aiko adapt without
steering back to a punchline she already decided on?

## K121. Know which reply drew a reaction

**13 December, overnight replay.** Eight generated MEANING turns in `scripts/response_style_cases.py` before and after (local baytout3/qwen3.5-uncensored:9b, seed 83, one call each). Before, both timing explanations and the correction to timing still suggested style. Now only enjoyed, restored and pun-liked get suggestions. Undo and an invitation without teasing stay clear. Invited teasing remained possible either way. The model chose playful exaggeration about juggling and skipped the offered pun. This checks context selection separately from expression.

**Implemented pilot, 12 December 2026.**

Run `python -m scripts.choice_chat_replay --dated-cases reaction_cases K121 --seed 71`
and repeat with `LATER`. In the first replay the model chose the baker
joke even when the prompt showed a laugh on the train question. The
final pair followed the clicked reply. Eight direct questions across the
two sets used checked answers, including a mixed joke, a gesture, multiple
matches and an undo. Five Qwen 3.5 9B replies followed the ongoing story
without calling out feedback. The delayed fixtures clear the pending queue.
SQLite reopen, revision, scope and humor learning have separate tests.
Natural phrasing outside the direct reader and tone still need observation.

**Follow-up on meaning.** Use the same replay with `MEANING`. Initially
the checked answer overlooked a direct explanation of which joke landed
and its later correction. A question about a heart got a clarification
even after the user explained it. The follow-up distinguishes the click,
the speaker's explanation and another person's reaction. It checks the
stored response and skips redundant searches with the archive tool present.
At seed 71 all nine direct questions in this set used the checked response,
including the eye-roll transfer pair. The tenth followed the new story.
The original thirteen cases also ran with the archive tool registered.
The current scope is a short adjacent exchange. Detached explanations
and multiple possible targets remain open.

**13 December, repeated feedback.** Run
`python -m scripts.choice_chat_replay --dated-cases response_style_cases CASES --seed 83`.
In sixteen fictional Qwen 9B turns, prior laughs made wordplay, absurd
humor or invited teasing available. A bakery got a pun. The laundry basket
got a different joke despite the pun suggestion. A harsher early tease
gave way to the Grandmaster of Snack-Time and the Pickle Titan, though
Aiko still guessed the speaker was tired. Duplicate clicks, mixed cues,
undo, ordinary requests and missing invitations supplied no style option.
A request to stop puns took precedence.

Two hearts on standalone hug receipts preceded a delivered hug when the
speaker offered two choices. Mixed speech and gestures drew no preference.
A standing limit left the high five available. A request for space had
no delivery. Stored gestures matched the replay dispatches. Review everyday
variety, indirect feedback and tone before broadening the reader.

Aiko told a terrible joke, then asked whether the train arrived.
You laugh at the joke two bubbles back and type “still waiting”. She can
keep the joke in mind and answer about the train. If you ask “which one
made me laugh?” she has a particular reply to point to. A laugh on a
message with three jokes leaves the exact line open.

**Before the pilot.** [The click handler](../../app/core/session/world_mixin.py)
stores counts on the assistant message and queues the message ID and kind.
The [next-turn provider](../../app/core/session/inner_life_part1.py) drains
that queue at render time. The [renderer](../../app/core/relationship/user_reactions.py)
describes the reaction without identifying the message. The
[handling note](../../data/persona/conditional_handling.txt) generally
encourages a quiet response and allows explicit discussion when relevant.
Two synthetic laughs on one message rendered the same “several of your
recent replies” summary as laughs on two different messages.

**First trial.** Reuse the existing buttons and one-shot context. Group
by distinct message and kind. Resolve each target against the active
conversation, current revision and surviving reaction counts. Prefer a
reference to a visible turn, otherwise a short, clearly attributed excerpt
if permitted. Include a delivered gesture label when relevant. Keep the
reaction attached to the whole bubble. Skip stale, undone, missing or
out-of-scope targets. Bound the total context and check what survives
assembly. No new turn, automatic thank-you or recurring cue.

**Meaning.** Let Aiko decide if the reaction changes her timing, tone or
what she says. A heart can register warmth without proving agreement,
permission to touch, or a permanent preference. A click on a gesture
doesn't establish the user physically returned it. If asked later, check
the persisted counts in scope. Avoid inferring click time from message age.

**Learning check.** The humor confirmation path uses the most recent humor
kinds. Compare a delayed laugh or eye roll on an earlier joke with a
reaction to the current one. Require evidence for the targeted message's
style or abstain from that attribution. Inspect relationship effects
separately so surfacing the same click cannot apply them a second time.

**Test.** Compare no click, same click on either of two replies, repeated
clicks on one, mixed kinds, undo before assembly, session switch, restart,
edited or deleted text and a dropped prompt block. Inspect final context,
answer and next ordinary turn. Include a direct question, an ambiguous
multi-part reply and unrelated urgent news. A natural change in tone or
no visible acknowledgment can both be appropriate.

## Moved out of the active queue

- **K78** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k78).
- **K97** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k97).
- **K98** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k98).
- **K99** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k99).
- **K102** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k102).
- **K103** — shipped: [record](shipped/audit-2026-10-24.md#patterns-k103).
