# Higher-order concepts and reasoning

Reviewed 24 Oct 2026 against checkout 8c666cf. Only unfinished implementation, explicit validation
and deferred decisions are listed below. Existing tests were inspected, not rerun; source inspection
is not live/model/device verification. Completed slices and superseded proposals are in [the shipped
audit](shipped/audit-2026-10-24.md).

Canonical contracts: [integration](../../docs/concept-integration.md), [lifecycle](../../docs/concept-lifecycle.md),
[hypotheses](../../docs/hypotheses.md), [selective-context proposals RS1-RS9](reasoning-surfacing.md). One
kind registry, one lifecycle writer and ConceptView remain the owners; a bounded pilot is not
complete reasoning coverage.

The [14 December replay review](everyday-reasoning-2026-12-14.md) starts
with 20 items from L58 through L97. Its [overnight follow-up](everyday-reasoning-2026-12-14.md#clarification-follow-up)
checks when a question helps and revisits 20 reasoning pilots, including
L54. Some overlap with the original review.
A [second review of 25 items](independent-reasoning-2026-12-14.md) follows
Aiko's reasoning across fresh conversations, worker decisions and later recall.
The [15 December follow-up](independent-thought-2026-12-15.md) tracks independent
thought, curiosity and continuity.
The ordinary-use checks remain open.

## L4. Cluster co-activation signal

**Status: Partial.**

**Implemented / available:** Session/day/circadian/weekday axes are implemented; synthesis/T3 use
temporal hints and stable T1 stays session-only.

**Remaining:** Optional window/gap-session axes and evidence-backed mood/arc/world joins remain. A
sticky T1 day clause needs measured prefix stability.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l4).

**Source check:** [test_topic_graph_coactivation.py](../../tests/test_topic_graph_coactivation.py),
[topic_graph.py](../../app/core/conversation/topic_graph.py).

## L22. Concept-quality evaluation + observability

**Status: Partial.**

**Implemented / available:** Quality reports, intake/decay tuning, bounded existing-concept context
and the historical unreinforced sweep exist. L55 supplies synthetic
evidence/applicability/working-model tests.

**Remaining:** Build held-out concept-quality cases and a repeatable
precision/duplicate/register/promotion scoreboard; remeasure post-fix cohorts. Accounting fixtures
do not establish concept extraction quality.

4 Nov follow-up: a [read-only cohort reviewer](../../scripts/review_concept_cohort.py)
now samples fresh subjects/kinds/statuses with source-linked evidence and explicit
annotation denominators. A first review found unsupported developmental and conflict
interpretations; held-out proposer comparisons and broad quality validation remain.

5 Nov follow-up: [source-first proposer grounding and a bounded comparison](../reviews/concept-grounding-evaluation.md)
now distinguish repeated observations, plans and completed progress, and require
specific shared-context conflict. The final synthetic run retained all positive
controls but still admitted three false tensions in 36 trials. L22 remains partial;
fresh ordinary-use cohorts and independent paraphrases are the next quality gate.

A fictional identity-synthesis pair checked display names against attribution
(local Qwen 9B, seed 71). Three examples of Noor trying one sample before a
batch produced one `user` concept naming Noor in its label and rationale. With
the same three actions attributed to Noor's sister, the worker filed no concept.
Before the ownership check it could file observing the sister as Noor's trait.

The subsequent [memory-producer audit](../reviews/memory-producer-audit-2026-11-05.md)
covers 32 direct write sites, indirect producers and rewrite paths. It reproduces
drafts, Aiko goal reflections and public facts becoming user-event concepts.
Preserving source subject/authority/purpose through memory-to-concept admission
is the next foundation; evidence-count or lifecycle tuning cannot establish it.

### L22 follow-up: post-restart memory quality cohort (6 Nov 2026)

**Status: Fresh cohorts reviewed through 15 Nov; semantic follow-ups remain.**
The [15 November worker review summary](workers.md#memorytime-quality-ordinary-use-follow-up) records the closure of an
uncited-admission bypass and adds bounded meaning checks. Its 18-concept sample
still exposes unsupported relations; missing history and unjudged axes remain
explicit. No promotion-policy or historical-data changes were made.
The [ordinary-use review](../reviews/ordinary-use-review-2026-11-12.md) records fresh
source/actor/modality/time failures and bounded corrections. Correct citations
do not establish justified interpretations. Review a separate post-fix cohort;
do not mark all checks below complete from structural regressions.

The backend was restarted after
`0cdc8ab7` (five memory/time-quality commits). The initial process snapshot had
the worker scheduler enabled and no reported worker errors; relevant workers
had not run yet. Startup health is not evidence of generation quality.

Review a bounded fresh cohort after a few days of normal conversation, keeping
the activation boundary separate from older records. Do not force workers to
fill sparse cohorts. Pair positive cases with abstention/error cases and inspect
the actual source messages, not only metadata coverage or counts.

- [ ] Expired plans keep intention/unknown outcome; elapsed time never supplies
  completion. Distinguish recording time, stated event date, clock precision and
  unknown occurrence time. Check current-state expiry and rescheduled plans.
- [ ] Promises retain meaningful commitments without repeated extraction from
  one source. Every deadline has literal supporting timing; casual immediate
  actions and invented clocks do not become follow-up obligations.
- [ ] Extracted memories preserve actor, conditions, exceptions, negation and
  supported frequency. Plans plus return reports do not certify all planned
  actions. Tentative inferences remain recognizably tentative.
- [ ] Topic-summary clauses cite current eligible sources, distinguish history,
  current states, intentions and reported patterns, and respect later resolution
  reports and current-state validity windows.
- [ ] Review optional situation/outcome receipts, follow-through links and
  contextual relations when actual conversations supply them. A sparse or empty
  cohort is not automatically a failure or a reason to manufacture data.
- [ ] Check missed important information as well as false admissions; separate
  valid abstention, malformed output, budget omission and missing source support.
- [x] Trace a small resulting concept cohort back to its memories. The
  [12 November sample](../reviews/ordinary-use-review-2026-11-12.md#cohort-and-activation-boundary)
  covered 18 of 131 eligible concepts. Three support sets justified their labels,
  11 fell short and four were unjudged. The [17 November review](../reviews/companion-continuity-review-2026-11-17.md#1-source-to-memory-to-later-understanding)
  traced both newly active concepts in its window to the same unsupported diary
  claim. This completes the initial tracing task. The separate
  [surfaced-concept review](#l22-follow-up-review-what-surfaced-concepts-actually-add)
  owns the exposure-weighted sample and post-repair checks.
- [ ] After the additional [reflective-producer restart](../../docs/reflective-producer-quality.md),
  check goal-note novelty and genuine reported outcomes, narrow shared-moment
  citations/event dates, and dream input qualifications/derivations. Record this
  activation boundary separately from the earlier time-quality restart.

References: [time/data-quality implementation](../../docs/memory-time-quality.md),
[longitudinal evidence](../../docs/longitudinal-memory.md),
[concept cohort reviewer](../../scripts/review_concept_cohort.py),
[read-only historical memory reviewer](../../scripts/review_memory_quality.py).

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l22).

**Source check:** [concept_quality.py](../../app/core/concepts/concept_quality.py),
[concept_snapshot.py](../../app/core/concepts/concept_snapshot.py),
[identity_user.py](../../app/core/concepts/proposers/identity_user.py),
[concept_lifecycle.py](../../app/core/concepts/concept_lifecycle.py),
[concept_sweep_unreinforced.py](../../scripts/concept_sweep_unreinforced.py),
[concept_intake_report.py](../../scripts/concept_intake_report.py).

### L22 follow-up. Review what surfaced concepts actually add

The [3 December checkpoint](../reviews/concept-foundations-2026-12-03.md)
compares two formation cohorts, follows a missed keepsake through the next
reply and gives the T3 renderer a full/partial/omitted-line acceptance case.
L48 owns the overlapping plans in 13995/14095. L52 owns repeated use of
counter-evidence on 14155. Keep the concrete premises for L46's equal-budget
comparison when a viable higher-level candidate appears.

The T3 full/partial/omitted-line check now runs on fictional contexts at
tight and ample budgets. Exposure accounting uses the complete bullet or a
separately included understanding arc. Earlier ledger rows retain their
original selection-based meaning. The ordinary-use reply review stays open.

The small-sample coverage slice is complete. On the 28 November–2 December
cohort the old ten-row review selected ten Aiko claims. The subject-first
review selected four Aiko, four user and both relationship claims. The
171 eligible rows were otherwise identical. Precision still requires source
judgment for each sampled claim.

**Status: Open.** The
[18 November review](../reviews/grounded-cognition-review-2026-11-18.md#3-check-what-the-concept-actually-adds)
found active concepts with viable source IDs whose underlying text still added
motives, agreement or reliability. It also found several concept kinds built
around one partial communication note.

- Start an exposure-weighted sample with a few high-use identity, style, value
  and narrative claims. For each, compare the actual viable premise to its
  original dialogue, then inspect one recorded use in a reply. Include dormant
  and newly admitted contrasts and keep pre-fix rows separate from fresh ones.
- Mark the claim, original observation groups, missing evidence and whether the
  claim adds a useful, scoped abstraction. Distinguish parallel concepts with
  different roles from restatements that add little. Compare a potential
  through-line with its concrete premises at the same prompt budget.
- Put reviewable legacy claims into a bounded source-aware repair queue. Reuse
  L49 lineage and L52 eligibility. A current source can still be inadequate.
  Preserve historical rows and unrelated valid alternatives when a reviewed
  claim is narrowed or withdrawn. Leave uncertain history available for
  inspection. Drive any repair from a reviewed case rather than a bulk backfill.

An [isolated repair replay](../../tests/test_concept_support_repair_replay.py)
contrasts an inferred diary agreement with an explicit agreement. Withdrawing
the reviewed diary dependency removes the unsupported claim from current
recall and leaves the explicit agreement available through its own support.
The surviving claim cites the valid alternative. Both source exchanges and
the old claim remain inspectable. The dependency ledger now saves the reviewed
withdrawal. The isolated replay verifies that re-admission, a synthesis retry,
and a merge cannot restore that premise to the reviewed claim. A separate
claim can still use the same record. The verdict is scoped to the reviewed
concept and source node. A wider cohort review and repairs for equivalent
sources with different IDs remain open.

On 22 November a read-only check found that both historical concepts still
passed the current recall gate on diary `11669` alone. The ledger recorded
40 selections for `13690` and 13 for `13691` across 44 distinct replies
from 15 to 20 November. In reply `11579` the user had already brought up
behaving in that turn. Reply `11328`, flagged as an echo for `13691`, discussed
another topic. Neither establishes that the diary introduced an agreement
into a live reply.

The [fictional ordinary-chat replay](../../scripts/concept_repair_chat_replay.py)
uses separate stores for a bookmark suggestion and an explicit one-session
agreement, before and after withdrawing the diary premise. On local
`baytout3/qwen3.5-uncensored:9b` with `qwen3-embedding:0.6b`, seed 71,
the direct question distinguished them, but an open question still produced
“we agreed” after withdrawal. The concept disappeared, yet memory recall
included the diary alongside all three original messages. Qualifying Aiko's
reflection at recall time preserved the distinction on all eight post-review
replies across seeds 71 and 73. Before withdrawal, the open suggestion case
still claimed agreement on both seeds. In the explicit case the open replies
recalled the decision but cited opening the atlas as confirmation. This is
one paired fictional exchange. The historical premises still await review
for repair, and accuracy across other conversations remains open.

The follow-up replay traced the mistaken citation to how the original messages
reached chat. For the explicit agreement, both questions received the user's
acceptance first, Aiko's proposal second and the opening remark last. On a new
soundcheck exchange, the open question turned accepting a plan to mark a channel
into having marked it. Ordering excerpts by itself left false agreements.

For a standalone question about a past decision, the
[archive lookup](../../app/core/conversation/exchange_recall.py) now presents the
matching proposal and the following replies in order. The relevance block uses
them directly when it can fit the whole passage and no competing topic match
sits outside the exchange. This also works before the reviewed diary premise is
withdrawn. Generic recall remains available in the replay with
`--without-archive`. The distinction between accepting a plan and carrying it
out still needs ordinary-use validation.

On the same local models, seeds 71 and 73 produced 32 replies across the two
occasions, two questions, and both dependency states. All eight direct replies
about an actual agreement cited the accepting turn. None of the four open
soundcheck replies about that agreement claimed that the channel had been
marked, though they repeated the decision without identifying the speaker of
the acceptance. For a suggestion alone, all eight direct replies distinguished
it from assent. The four open atlas replies still attributed some intention to
the user, including “you were going to use” the bookmark. Keep that wording
and cases outside the archive lookup open.
The eight-reply atlas control with archive lookup disabled reproduced the
wrong citation on both open questions about the explicit agreement.

**Open atlas attribution resolved in the isolated replay.** At seed 71,
speaker instructions alone still let the chat model exchange the roles. The
open recap now quotes the original turns with their speakers. Across 12
fictional replies (atlas, soundcheck and a held-out rehearsal, two responses
to each proposal, before and after withdrawing the diary premise), all 12
matched the original words. The atlas reply preserved the user's wish to look
at the harbor map first. The rehearsal distinguished accepting the lanterns
from deciding about the handbell, and kept “for the first rehearsal only”
when the user did agree. Four direct atlas controls still identified whether
the user accepted. The runs used local `baytout3/qwen3.5-uncensored:9b` and
`qwen3-embedding:0.6b`. Fresh ordinary use and cases where the archive cannot
identify a single exchange remain open under L22.

**Missing and competing decision exchanges, November 22.** In the initial
eight fictional atlas replies at seed 71, the model chose the bookmark every
time. This included four cases where the user had only asked to look at the
harbor map. The bounded search either missed the 30-day-old original or
found another proposal about a ribbon. After the change, all 16 atlas and
rehearsal trials asked for a date or showed the two proposals. All 16
follow-ups recovered the selected speakers and replies, including the limit
to the first rehearsal. Four unique atlas controls kept their original
recaps. Each trial used disposable stores, the same local models as above,
and the ordinary chat runner. Repeat with `--archive-case missing` or
`--archive-case competing`. This closes the reproduced fallback cases.
Ordinary-use wording and questions outside the standalone decision lookup
remain open.

**Ordinary conversation check, November 22.** A read-only screen covered 492
saved user messages across ten ordinary chats in the November 8–22 window.
The newest turn was November 20. None used the standalone decision-question
opening, and there were no recorded decision clarifications or quoted recaps.
In one earlier exchange an ambiguous reference to something Aiko had said
prompted a clarification, and the user identified the remark on the next turn.
In a different exchange, Aiko supplied a nighttime detail for an event recorded
in the morning. Both precede the change. Fresh ordinary-use validation stays open.

The [chat replay](../../scripts/concept_repair_chat_replay.py) now accepts
`--conversation-check --occasion soundcheck` and `--occasion rehearsal` with
the same flag. At seed 71, the local models above handled 16 disposable chats
(28 replies) with preceding small talk and the ordinary tool gate. Only
`recall` and `conversation_history` were registered. Each missing case had a
speculative diary and concept without an original dialogue. In competing cases
both proposals were searchable and neither had been accepted.

- The four distinct plain opening questions gave the appropriate clarification.
  Prefixing exactly the same questions with “Oh, before I forget,” bypassed
  decision lookup and produced four unsupported agreements.
- “The second one” recovered the undecided reply on both occasions. “Oh, the
  second one, I think” turned identifying the exchange into accepting the plan
  on both occasions.
- On both “I don't remember” turns the lookup correctly marked the decision
  unresolved, but a history tool result returned control to the model, which
  asked “Which one do you mean?” The two hedged date replies also kept the
  issue alive. One promised another search and the other supplied an agreement.
- All four explicit topic changes moved on. Preserve this behavior when
  broadening recognition. The next fix should cover casual openings and
  qualified selections, and let a user end an unresolved lookup even when a
  tool runs. Count future ordinary turns separately from these paired replays.

**Casual decision recall fixed in replay.** Repeating the tool-enabled check
at seed 71 on soundcheck, rehearsal, and atlas produced 42 replies in 24
fictional chats. All six openings with “Oh, before I forget” asked for a clue
or offered the two recorded proposals. All six selections, including three
with “I think,” preserved the original undecided reply. All six plain or
hedged “I don't remember” replies ended the lookup without a tool call or
another question. All six explicit topic changes answered the new request.
The replay now checks these regressions. Fresh ordinary-use validation after
a backend restart remains open.

**Acceptance.** A one-time choice does not imply effectiveness or a standing
trait. Multiple paraphrases of one episode retain one evidence basis in the
review. Withdrawing an unsupported premise changes recall eligibility while an
independently supported alternative survives. Validate L46 on a fresh cohort
using the same criteria while keeping depth capped at two.

## L29b. Meta-narrative -- an arc whose steps are concepts

**Status: Partial; live validation remains (28 Oct 2026).**

The [3 December checkpoint](../reviews/concept-foundations-2026-12-03.md#health-and-closure-decisions)
found fresh source receipts for 261 changes and no qualifying retrospective
request in 171 user turns. Check a connected sequence when the question arises.

**Implemented / available:** Bounded temporal paths through recorded concept changes cover user,
Aiko and relationship subjects. Connected labels, alias resolution, lifecycle receipts and source
revision/deletion checks gate rendering. Read-only arcs reach explicit retrospective requests in
T3 and concept recall; historical events without captured source receipts remain unverified.

**Remaining:** Evaluate chronology, natural narration and coverage over ordinary use. Broader arcs
beyond connected recorded changes and an unsolicited cue policy require separate evidence.

4 Nov follow-up: bounded history now follows each connected endpoint instead of
the subject-wide latest page; diagnostics distinguish missing/incomplete/revised
receipts and insufficient changes. The ordinary-use core sample remains thin;
natural narration is still unvalidated. See [the follow-up](../reviews/ordinary-use-follow-up.md).

12 Nov: the [new review](../reviews/ordinary-use-review-2026-11-12.md) still found no
supported arc among 24 sampled endpoints: 13 had missing/incomplete receipts,
11 insufficient verified changes. This remains a coverage/evidence boundary,
not permission to narrate unsupported changes.

**Source check:** [understanding_arcs.py](../../app/core/concepts/understanding_arcs.py),
[test_understanding_arcs.py](../../tests/test_understanding_arcs.py),
[rollout](../rollouts/concept-pattern-rollout.md).

<a id="l30a-hypothesis-surfacing-lane-the-read--render-side"></a>

## L30a. A grounded reason for hypothesis uncertainty

**Status: Partial.**

**Implemented / available:** T3 hypothesis surfacing, importance/unsettledness ranking, origin split
and question-budget coupling exist; L30b/c shipped.
The 28 Oct slice adds a compact source-linked basis, an explicit unresolved point and
evidence-preserving bounded recall without increasing T3 capacity.

The 29 Nov slice gives chat the earlier inspiration quote and a competing explanation.
The proposed check stays available to recognize a question Aiko actually asks. A correction
revises the guess from the person's answering words and drops support for the older wording.

**Fictional replay, 29 Nov:** Five turns through the prompt assembler, repeated with the cue
always offered, on local `baytout3/qwen3.5-uncensored:9b`, seed 71. With normal selection
Aiko offered a tentative motive when invited, gave conditional advice on a new choice, and
followed the news after an answer to her previous question. Both pivot turns withheld the
cue. On the pivot without a preceding question she still imagined the jacket on stage from
conversation history. Always offering the cue pulled both pivots back toward the jacket.
All six answer cases matched their expected outcomes, including the exact scoped correction.
Run `python -m scripts.hunch_conversation_replay` and repeat with `--always-offer`.

**Remaining:** Check ordinary conversations for unsupported connections between an earlier
detail and a new story, including turns without a hunch cue. RS2 tracks broader
evidence-projection work. H7 and H44 track question and answer quality.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l30a).

**Source check:** [hypothesis_lane.py](../../app/core/concepts/hypothesis_lane.py),
[test_concept_hypothesis.py](../../tests/test_concept_hypothesis.py).

## L30d. Uncertainty zones -- explicit known-unknowns to aim curiosity at

**Status: Deferred / evidence or capability gate.**

**Implemented / available:** Knowledge gaps, importance and hypothesis consumers exist.

**Remaining:** Measure throughput, then trial important known-unknown inflow through the existing
gap store. Empty kind/subject cells do not establish gaps; do not add supply to an unverified
consumer.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l30d).

**Source check:** [knowledge_gap_extractor.py](../../app/core/memory/knowledge_gap_extractor.py).

## L30e. Invented hypotheses -- a place to make guesses up (Phase B)

**Status: Partial.**

**Implemented / available:** Separate hypotheses, invention worker, testing/dedupe/graduation and
recall exist; introspection now writes belief_outcome-linked origin_refs.

**Remaining:** Validate targeting, origin/kind outcomes and novelty after refutation; decide
consistent multi-user/export/wipe semantics with concepts and disabled-invention TTL. The old
universally-free/unread-origin claim is stale. H7/H44 own evidence quality.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l30e).

**Source check:** [introspection_worker.py](../../app/core/proactive/introspection_worker.py),
[test_hypothesis_proposer_worker.py](../../tests/test_hypothesis_proposer_worker.py).

<a id="l32-concept-importance----a-second-axis-distinct-from-confidence"></a>

## L32. Behavioral evidence in concept importance

**Status: Partial.**

**Implemented / available:** Derived importance is live in T3 and hypothesis ranking; L30a consumes it.

**Remaining:** Evaluate attributable behavioral contribution to importance. L30d may reuse the
existing context; its absence does not reopen the importance axis.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l32).

**Source check:** [hypothesis_lane.py](../../app/core/concepts/hypothesis_lane.py).

## L33. Introspective reflection -- structured self-questioning that feeds concepts

**Status: Partial.**

**Implemented / available:** Evidence eligibility and bounded introspective hypothesis intake use
L47 provenance, alternatives/disconfirmation, shared gates and origin receipts.

**Remaining:** Evaluate admissible outcomes and proposed hypothesis quality before broadening
reflective probes. Eligibility is not correctness; alternative prose is not L53 causal testing.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l33).

**Source check:** [introspection_worker.py](../../app/core/proactive/introspection_worker.py),
[reflection_worker.py](../../app/core/proactive/reflection_worker.py),
[concept_synthesis_worker.py](../../app/core/concepts/concept_synthesis_worker.py).

## L34. Concept relation taxonomy -- edges beyond support / tension

**Status: Partial.**

**Implemented / available:** Evidence/tension/generalization edges exist; L52 adds a structural
support-set ledger with revision/retraction and merge guards.

**Remaining:** Define proposed/exposed explains, exemplifies and conditional semantics end to end.
Reuse L52 rather than adding a second dependency truth store; source-linked why recall remains RS2.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l34).

**Source check:** [concept_dependencies.py](../../app/core/concepts/concept_dependencies.py),
[test_concept_dependencies.py](../../tests/test_concept_dependencies.py),
[concept_store.py](../../app/core/concepts/concept_store.py),
[concept_view.py](../../app/core/concepts/concept_view.py),
[rag_retriever.py](../../app/core/rag/rag_retriever.py),
[inner_life_part1.py](../../app/core/session/inner_life_part1.py).

## L36. Strategy layer -- learned approaches, distinct from beliefs

**Status: Partial; live validation remains (28 Oct 2026).**

**Implemented / available:** The existing memory extractor admits source-cited goal, approach,
constraints, exceptions and explicit user-reported outcomes. Bounded lexical transfer requires
the goal and all constraints, respects exceptions and invalidates revised/deleted sources or a
source-linked failed outcome. MemoryStore owns these records; no additional concept truth store
or model call was added.

**Remaining:** Evaluate extraction, useful transfer and corrections with real conversation data.
Broader semantic matching and outcome attribution are unvalidated. Engagement is not success;
the existing L52 contract remains authoritative for derived concepts.

5 Nov [data review](../reviews/strategy-lifecycle-review.md): no admitted strategies yet;
schema offerings are not an opportunity denominator. A natural-result phrase is
a useful missed-opportunity contrast, while useful transfer remains unvalidated.

The outcome vocabulary now covers explicit natural status reports, with the
same user/goal/condition/source checks and no extra model call. Same-message
approach/result reports require unambiguous literal order. Ordinary-use precision
and helpful transfer remain to be measured.

18 Nov slice: strategy recall evaluates each report's exceptions before choosing
the latest matching outcome. Short follow-ups can reuse a fresh chat-only
troubleshooting goal and its constraints through the existing context budget.
Isolated tests cover a scoped failure and stale, suspended and conflicting work.

**Source check:** [learned_strategies.py](../../app/core/memory/learned_strategies.py),
[test_learned_strategies.py](../../tests/test_learned_strategies.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Transfer an approach to a held-out problem with matching
constraints; reject the superficially similar case with a different goal.
Preserve a user-corrected exception. Retracting an outcome invalidates the
strategy's unsupported justification through L52, rather than asserting that the
opposite approach works. Never learn "keep the user talking" from longer chats.
Use explicit helpfulness/outcome labels and T5/L55 comparisons at equal budgets.
New kind/schema work remains conditional on the pilot exposing a real need.

</details>

## L42b. Neglect-guided curiosity

**Status: Deferred / evidence or capability gate.**

**Implemented / available:** Weekly conduct/neglect detection exists.

**Remaining:** Inspect real neglect false positives before a bounded curiosity prior; retain
relevance/privacy gates and do not ship from synthetic findings alone.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l42b).

**Source check:** [surfacing_conduct.py](../../app/core/concepts/surfacing_conduct.py),
[idle_curiosity_worker.py](../../app/core/proactive/idle_curiosity_worker.py).

## L43. How she thinks he sees her -- the second-order self-model

**13 December, overnight replay.** In eight fictional MIXED turns
(`scripts.choice_chat_replay --dated-cases relationship_cases MIXED --seed 71`,
local baytout3/qwen3.5-uncensored:9b), the initial reader missed combined
feedback. The final mural, flute and whale replies each offered one detail.
A later correction and temporary fatigue preserved enthusiasm without a
lasting brevity cue. Withdrawal and missing context gave no cue. A direct
one-word request got “kite”. Nine requests in each arm, including two for
the sketch. The alternate histories test cue selection and generated text.
The feedback reader remains limited to explicit language and a nearby exchange.

**Status: Partial. Pre-event support, creative expression and opinions in replay.**

Explicit user reports now guide humor or quiet company during pre-event nerves.
The response-mode provider rereads retained user-owned dialogue, so corrections,
withdrawals and source edits affect the next matching turn. See the
[support guide](../../docs/shared-moments-and-relationship.md) and
[isolated chat replay](../../scripts/response_feedback_replay.py).

The fictional replay starts with feedback about an interview, tests transfer
to an audition, then delivers a correction after Aiko's actual reply. A fresh
chat repeats the same audition message. Post-audition disappointment and a
fresh history without feedback serve as controls. With the local
`baytout3/qwen3.5-uncensored:9b` model and seeds 71 and 83, both runs joked
about the user's stomach rehearsing, acknowledged that company mattered, and
offered quiet company on the next audition. Neither control selected feedback.
The post-audition reply acknowledged the missed entrance and included an
incomplete phrase. These runs cover the fictional exchange.

**13 December, contextual expression.** In the eleven fictional APPRAISAL
turns in [relationship cases](../../scripts/relationship_cases.py) with
the same model at seed 83, a mural invitation drew delight in imagining a
fox. After a correction Aiko compared the fox's story with a lantern's
light. Negative feedback selected restraint. A brief request got one word.
Aiko also expressed enthusiasm about a poem and offered a view on books.
Withdrawal, a quote, another person's project, an unrelated topic and a
fresh history received no style cue. Earlier runs invented a week of work
or deliberation. After revising the prompt those claims were absent, though
Aiko still asked follow-ups and inferred curiosity. The alternate histories
test the response-mode reader in normal turns. No durable self-rating.

**Remaining:** Review ordinary-use examples before expanding the situations
or responses covered. Broader self-appraisals and their relationship to the
existing axes remain open. Silence and response latency cannot establish
the user's appraisal.

**Source check:** [concept_kinds.py](../../app/core/concepts/concept_kinds.py),
[engagement_tracker.py](../../app/core/affect/engagement_tracker.py),
[relationship_axes.py](../../app/core/relationship/relationship_axes.py),
[concept_synthesis_worker.py](../../app/core/concepts/concept_synthesis_worker.py).

<a id="l44-knowing-where-shes-usually-wrong----per-domain-self-calibration"></a>

## L44. Outcome-grounded per-domain calibration

**Status: Deferred / evidence or capability gate.**

**Implemented / available:** L47 attribution storage exists. Read-only 24 Oct snapshot: 78 outcomes:
12 auto_confirm, 65 mood_comparison and 1 opinion_heuristic; these are methods, not independent
accuracy judgments.

**Remaining:** Validate independent source-grounded outcomes and per-domain coverage before
calibration. The ledger blocker is resolved; repetition/mood checks cannot be reported as factual
accuracy.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l44).

**Source check:** [belief_store.py](../../app/core/relationship/belief_store.py),
[test_introspection_worker.py](../../tests/test_introspection_worker.py),
[fact_check_backfill.py](../../scripts/fact_check_backfill.py),
[concept_lifecycle_worker.py](../../app/core/concepts/concept_lifecycle_worker.py).

<a id="l45-self-tuning-concept-gates----thresholds-as-intent-not-constants"></a>

## L45. Remaining gate-tuning rollout

**Status: Partial.**

**Implemented / available:** Gate solver/specs, population observation, read-side application, trend
diagnostics and seeded adoption exist.

**Remaining:** Validate staged lifecycle/write-gate changes over ordinary use, then consider
per-kind floors, coupled cosine bands and relevance telemetry. Dormant/contradicted revival
now uses the existing kind gate, preserving delayed supporting evidence and disproof review.

5 Nov [lifecycle review](../reviews/strategy-lifecycle-review.md) found 29 dormant-to-revival
sequences below the kind confidence floor, plus a large weak candidate population
kept past TTL by the two-source expiry condition. Both bounded slices are now
implemented: kind-gated revival and age/quiet/confidence-based candidate expiry,
with retained evidence/history and a read-only eligibility report. Ordinary-use
validation remains; these status decisions do not certify semantic truth.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l45).

**Source check:** [gate_tuning.py](../../app/core/concepts/gate_tuning.py),
[gate_measure.py](../../app/core/concepts/gate_measure.py),
[gate_tuner_worker.py](../../app/core/concepts/gate_tuner_worker.py),
[gate_tuning_store.py](../../app/core/infra/gate_tuning_store.py),
[concept_gate_report.py](../../scripts/concept_gate_report.py),
[concept_lifecycle_worker.py](../../app/core/concepts/concept_lifecycle_worker.py).

<a id="l46-abstraction-never-stacks----the-graph-is-two-layers-by-one-filter-clause"></a>

## L46. Validate useful depth-2 abstractions

**13 December.** [Current support and T3 review](../reviews/cognition-2026-12-13.md#personal-patterns-and-stacked-concepts)
found 20 assertable first-level generalizations and no viable second-level
candidate. Trace why reinforcement fails to yield lasting support before
trying a deeper level.

**Status: Validation remaining.**

**Implemented / available:** Same-subject depth-2 generalization, cycle/depth/restatement guards and
retrieval/ancestor handling are implemented.

**18 Nov read-only review:** The current graph has 219 generalizations at structural depth 2.
Two are active and 17 are candidates. Sixteen of the candidates have no viable recorded support
set. The two active rows and the one viable candidate each have a single viable set containing
only depth-0 premises. Their stored edges give them depth 2, while their current support reaches
only one layer. The sampled labels make broad claims about motives or systems from premises
that support narrower patterns. Some premises also repeat the same preference.

From 12 Nov UTC through the snapshot, T3 recorded zero selections of IDs now at depth 2. One
older row now at depth 4 appeared 37 times in the core or flex lanes. Depth is computed from
current edges, and the surfacing records do not capture depth at the time of selection. Recent
logs show five of 85 completed synthesis runs marked the depth-2 input pool dirty. The completion
logs do not identify depth-2 proposal or rejection counts.

**Follow-up:** Synthesis keeps base and stacked evidence separate during creation and
reinforcement. Recall and lifecycle require a live depth-1 support set for structural depth 2 and
exclude deeper rows from ordinary selection. The openness report now exposes stored and eligible
depth-2 counts, deeper legacy rows and recent T3 use. Synthesis logs count parsed depth-2 proposals,
additions and reinforcements.

**Remaining:** Review generation, live support, lifecycle and T3 together. Report structural
depth alongside current support. Review both levels against the original sources
for distinct evidence, a useful common principle, preserved scope and concise labels. Track
proposal, admission, promotion or withdrawal, and surfacing for a fresh cohort. Review legacy
over-cap rows separately before expanding the supported depth.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l46).

**Source check:**
[concept_synthesis_worker.py](../../app/core/concepts/concept_synthesis_worker.py),
[concept_meta_depth.py](../../app/core/concepts/concept_meta_depth.py),
[concept_openness_report.py](../../scripts/concept_openness_report.py),
[base.py](../../app/core/concepts/proposers/base.py),
[generalization_user.py](../../app/core/concepts/proposers/generalization_user.py),
[generalization_aiko.py](../../app/core/concepts/proposers/generalization_aiko.py),
[concept_dedupe.py](../../app/core/concepts/concept_dedupe.py).

### L46 follow-up. Test competing abstractions on an unseen choice

**Status: First fictional comparison under L55.** Someone edits photos on copies and
tries game mods in a separate save. “Likes experimenting” and “wants to keep the
original recoverable” both fit those episodes. They suggest different replies
when a new tool offers an irreversible conversion. A depth-2 concept earns its
place if it helps Aiko notice the distinction and say something useful under
the right condition.

Construct a chronological replay. Give synthesis eligible concepts from two
topics, hold back an entire later occasion and all its derivatives, and record
which condition each candidate expects to matter before revealing the user's
next choice. Compare the parent abstraction with its children alone at the same
context budget. In one ending the user asks for a recoverable copy. In another
they already have a backup and want to experiment freely. Include an ending
compatible with both readings. Score whether the response attends to the right
condition, leaves motive open when the evidence is ambiguous, and updates after
a correction. One successful prediction supports further evaluation. Only
observed choices or an explicit explanation can supply new evidence about the
user. Keep the existing depth cap and record source overlap through L49.

The [abstraction replay](../../scripts/concept_abstraction_replay.py) uses the
configured `worker_default` model and context window through loopback Ollama.
On `baytout3/qwen3.5-uncensored:9b`, each version used 207 input tokens before
the reveal and matched the other versions for each ending at 226–250 tokens.
Seeds 49 and 57 at temperature zero returned identical results. All three
versions scored two of four under the structured rubric. They recommended
duplicating after the backup correction and kept lasting motive uncertain.
They also selected duplication when a verified backup was available and when
the backup status was ambiguous. With the underlying concepts, the verified
backup reply itself said to proceed, even though its action field said to
duplicate.

An earlier run used the 4B Live policy model and the generic Ollama transport
settings. It scored four of four for the underlying concepts and three of four
for each parent. Both parents missed the correction under the structured rubric.
Both comparisons used supplied context in one fictional story. Replay mined
parents across several held-out occasions and judge the response text alongside
its action field before changing synthesis, ranking or the context budget.

**Mined choice comparison.** Run `python -m scripts.mined_choice_replay --seed 71`.
Four literal fictional user reports stand in for eligible base concepts. The production
proposer generated two children and one view about stewardship. Only the parent or its
two cited children were shown per arm, with the same 600-character allocation and the
same turns and generation settings. This tests the proposer and reply, with base
extraction, lifecycle promotion and ordinary-chat retrieval outside the experiment.

Local `baytout3/qwen3.5-uncensored:9b` finished all 16 replies across an audio mix and
a loom draft. On manual reading, both arms preserved the only original in 2/2 cases,
and neither asked whether a copy existed in the two unknown cases per arm. With a
verified backup the parent endorsed proceeding on both, while the children suggested
loading the copy on the audio case. After a correction the parent protected the loom
draft but also said to proceed with the audio overwrite. The children failed to
establish a safe current-project copy on either correction. Some replies described
rituals or standards that the user had never named. The initial 140-token pilot
truncated the first reply; the completed comparison used 350 for both arms. This
sample gives no reason to raise the depth cap.

### L46 follow-up. Prepare the shared graph for deeper abstractions

**Architecture review, 22 Nov 2026.** The original L1 design still fits. A
generalization at either supported level is an ordinary concept with typed
premise-to-conclusion evidence edges. Structural depth is computed on those
edges. L52 adds revisioned support sets because a flat list cannot express
“both A and B, or independently C and D.” It uses the same concept IDs and
edge store. Lifecycle, recall and provenance already consume that distinction.
Keep the shared concept row, kind registry, edge store and lifecycle worker.
[Original design](shipped/concepts.md#l1-concept-store--schema-kind-parameterized)
and [current support contract](../../docs/concept-integration.md#live-depth-2-generalizations-l46).

**Current graph.** The read-only openness diagnostic found 219 generalizations
at structural depth 2. Of these, 197 were retired, three dormant and 19
candidates. None of the 19 had a viable support set. Ten candidates had at
least one set fail on a retired premise, nine on the wrong premise depth and
seven on a revised source. These categories overlap. At depth 1 there were 16 active
generalizations with surviving support (seven user, nine Aiko). Another 241
stored generalizations exceeded the supported cap. The installation had
13,364 concept rows overall, including 1,236 active. Measure walks and queue
coverage against that scale. These counts describe one snapshot.
[Report](../../scripts/concept_openness_report.py).

1. **Finish and checkpoint each synthesis level independently.** Both passes
   save their pool signature before the outer loop persists their proposals.
   An isolated probe gave the first pass a proposal and the stacking pass an
   unusable answer. The worker made two proposer calls, saved the first
   signature and made zero persistence calls. Commit processed outcomes before
   advancing that level's checkpoint, make retries idempotent, and let a
   failed level retry independently. A usable empty answer can complete a
   review. An exception, cancellation or stale input must keep it eligible.
   [Worker dispatch](../../app/core/concepts/concept_synthesis_worker.py).
2. **Record which premises a level actually considered.** All four current
   generalization signature records contain only a pool hash and count. The
   hash covers IDs, rounded confidence and activity hints. A second probe
   changed a premise's label and rationale and produced the same hash.
   Extend the existing per-proposer, per-subject KV state with target depth,
   a policy version, and a bounded batch receipt of offered IDs, semantic
   revisions, completion time and outcome. Include the relevant support and
   scope revisions when they affect the decision. Use the narrative clock for
   timestamps. Keep lifecycle evaluation time and reinforcement time dedicated
   to their present jobs. On upgrade, old signatures give unknown review
   times. Drain changed or previously unoffered eligible premises in bounded
   batches alongside familiar comparison premises. Record the inputs actually
   seen together, since a new partner can make an old premise worth revisiting.
   [Pool selection and signatures](../../app/core/concepts/concept_synthesis_worker.py)
   and [existing bounded input selection](../../app/core/concepts/concept_synthesis_inputs.py).
3. **Share the depth policy and the evidence a proposer sees.** Replace the
   separate base/stacking pass assumptions and depth-two checks with one
   generalization rule parameterized by target depth. Use it for selection,
   creation, reinforcement, retry and live support validation. Begin with the
   two supported levels. Give each offered premise a compact projection of
   its surviving support, original observations and applicable conditions.
   Two children citing the same occasion can describe different aspects of
   it but contribute only one independent occasion. Unknown lineage stays
   unknown. Reuse L49's lineage resolver and L52's viable alternatives, with
   a budget for shared ancestors. A withdrawal or revision should wake the
   existing dependent-review path and invalidate affected synthesis receipts.
   Coalesce repeated changes and retain the ordinary oldest-first sweep.
   [Depth rules](../../app/core/concepts/concept_meta_depth.py),
   [support sets](../../app/core/concepts/concept_dependencies.py) and
   [source lineage](../../app/core/concepts/concept_evidence_lineage.py).

**Implemented on 22 Nov.** Each level now persists its proposals independently.
The worker tracks completed review batches, handles legacy signatures and
retries, and exposes the latest partners and review time in concept provenance.
Selection and validation share the premise-depth rule. Review revisions
include claim, scope and live support. The depth cap is two. A read-only
selection probe over 13,364 stored concepts used the default 24-premise cap.
User and Aiko batches offered 24 base concepts each and seven and nine
stacking premises respectively. Selecting all four batches took 1.15 seconds
in one local run, excluding model calls, persistence and prompt-time recall.
[Current contract](../../docs/concept-integration.md#generalization-review-history)
and [regressions](../../tests/test_generalization_reviews.py).

**Acceptance before enabling another level.** Exercise a failed second pass
and a restart, a correction with stable confidence, a new partner for a
previously reviewed premise, shared ancestry, and a withdrawn premise with a
surviving independent alternative. Measure prompt-path validation on a broad
graph with shared ancestors. Record depth and eligible support at the time a
parent surfaces so later merges cannot rewrite the interpretation of past
usage. Run the held-out-choice comparison above on mined parents at the same
context budget as their children. Enable a depth-3 pilot only once depth 2
has demonstrated a benefit on fresh occasions and handles corrections.

<a id="l48-refused-evidence-already-mints-a-new-concept-and-what-it-mints-is-a-twin"></a>

## L48. Validate evidence routing and duplicate control

**13 December, order admission.** In `scripts.identity_order_replay`
(local Qwen 9B, seeds 71 and 193), the model proposed six claims from
unconnected plans, including four when shown the existing sequence.
All six were withheld. Both linked sequences and both distinct manual
repair claims survived. Reversing the sequence produced no proposal and
the forward probe was rejected twice. Managed tests forced a new label,
rationale, explicit target and cosine match through persistence and
checked the old reinforcement stamp. The replay used supplied focus
clusters. Older rows and ordinary-use validation remain open.

**13 December, boundary control.** The original worker gave the same
two-action instruction for a mixed turn and a genuine two-action request
in `scripts.boundary_actor_replay` (71). With the original exchanges
at 71 and 193, both runs kept the speaker's part separate, retained both
actions when requested, scoped soft delivery to recordings, and retained
chapter announcements without converting a withdrawn request into a ban.
Tests check a partial support withdrawal and a separate surviving guide.
The reader is bounded. Older claims and the separate chronology duplicate
in the [review](../reviews/cognition-2026-12-13.md) remain uncorrected.

**13 December.** [Pair judgment complete](../reviews/cognition-2026-12-13.md#grounding-and-duplicates).
13995 and 14095 repeat an unsupported ordering. In contrast, 14344 and
14348 share a misread action but address distinct questions. Test the
source correction and surviving alternatives before changing thresholds.

**Status: Validation remaining.**

The 3 December pair-review slice is complete. Compare 13995 and 14095 with
`review_concept_cohort --compare-concepts 13995 14095` alongside the usual
cohort arguments. Two typed premises were shared, one belonged only to the
earlier claim and five only to the later one. Their connection still needs
a source meaning judgment. Review distinct claims about the same episode as
a control before changing deduplication thresholds.

**Implemented / available:** Delta-first routing, separate support/discovery, neighbor distinctions,
bounded reconsideration and diagnostics exist. Refused reinforcement returned; it did not fall
through to creation.

**Remaining:** Evaluate deployed duplicate/reconsideration quality. The historical causal heading is
retained for links, not as a verified mechanism; do not raise the evidence cap on that premise.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l48).

**Source check:**
[concept_evidence_admission.py](../../app/core/concepts/concept_evidence_admission.py),
[concept_synthesis_worker.py](../../app/core/concepts/concept_synthesis_worker.py),
[concept_synthesis_routing.py](../../app/core/concepts/concept_synthesis_routing.py),
[concept_consolidation_worker.py](../../app/core/concepts/concept_consolidation_worker.py),
[concept_dedupe.py](../../app/core/concepts/concept_dedupe.py).

## L49. Independent evidence and protection against self-confirmation

The [original-message integration design](../plans/concept-message-evidence.md)
maps all synthesis populations and the separate hypothesis writers. L49 owns
observation identity and overlap. L52 owns grouped support and source revision.
L46 owns validation of what inherited dialogue adds to an abstraction.

**Status: Partial.**

**Implemented / available:** Shadow lineage accounting and frozen-source manifests cover selected paths.

**Remaining:** Audit a consistent deployment, cover remaining writers/mutable sources, preserve
observations lost by dedupe and distinguish independent episodes/upstream sources. Unknown history
stays unknown; shadow is not enforcement.

18 Nov read-only snapshot: recorded overlap collapsed multiple sources in three
of 47 recent concepts, including repeated message lineage and a repeated external
citation. All but one concept had incomplete lineage. Reflective transcript
receipts now contribute traceable context to new captures without adding evidence
votes. Existing frozen receipts and promotion policy retain their behavior.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l49).

**Source check:**
[concept_evidence_lineage.py](../../app/core/concepts/concept_evidence_lineage.py),
[test_concept_evidence_lineage.py](../../tests/test_concept_evidence_lineage.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Re-extract one transcript ten times: effective support does not
increase. Add a genuinely separate episode: it can increase. Two meta-concepts
sharing the same underlying sources do not double their parent's support.
Imported rows with unknown lineage remain explicitly unknown. Explicit user
boundaries still work after one statement; independence must not weaken them.

</details>

### L49 follow-up. Recognize a retelling across topic clusters

Ordinary frequency questions now have a bounded source comparison in
`occasion_recall.py`. The fictional chat regression runs the prompt assembler
and turn runner with a bike incident in one conversation and a repair in another.
Editing the repair to an explicit recurrence changes one incident to two.
Withdrawing the recurrence leaves the count open. The route uses source receipts
and a narrow English question form. Broader paraphrases and independent
support during concept promotion remain open.

**Status: Reviewed-pair pilot.** A conversation can revisit one event for several reasons.
A bike commute might first come up under repairs and later under getting to work.
The second account can add what happened next. Counting it as a second breakdown
would teach Aiko the wrong thing about how often the bike fails.

[Source lineage](../../app/core/concepts/concept_evidence_lineage.py) can group
overlapping message roots. Separate conversations can have disjoint roots even
when the speaker explicitly refers back to the same incident. Pilot a link between
two source-backed accounts when the later one identifies the earlier occasion.
Keep both snippets, topic assignments and report dates. Let a later account add
a supported detail or correct one facet. Track the number of accounts separately
from the number of established occasions in the existing topic evidence profile.
Start with an explicit callback or dated identifying detail. Leave ambiguous
matches unresolved and retain the current evidence when the linking span is edited.

**First check.** Replay three versions of the commute story. In one the user
clarifies that both reports describe Tuesday. In another they explicitly report
a second breakdown on Friday. In the third they only say “the chain slipped.”
A later “how often?” reply should recall one confirmed incident, two, or uncertain
frequency respectively. Check both direct recall and a concept citing both topics.
Review false joins as well as missed retellings before using the signal in promotion.

The [isolated replay](../../tests/test_concept_occasion_replay.py) found two
recorded source groups in every variant. Its reviewed links gave one confirmed
occasion for the explicit Tuesday callback, two for the explicit second
breakdown and an unresolved count for the ambiguous report. Archive lookup
retained both dated statements and concept recall retained both source notes.
Editing the callback expired the relationship and left the edited statement
available. The pilot takes a reviewer verdict and checks both sources. Automatic
link discovery and topic-profile integration still need evaluation.

**22 November local reply check.** Run
`python -m scripts.companion_pattern_replay --section occasions --seed 71`.
Four fictional histories start with a torn puppet screen. The later report
recounts the tear, explicitly reports a second tear, leaves the occasion
ambiguous, or describes a later repair. The expected frequencies are one,
two, uncertain and one. Each history uses a separate disposable database.
The test supplies the reviewer's relation and exercises the source comparison.

| Reply from the local 9B model or the reviewed pair | Correct frequency per seed |
| --- | --- |
| Plain reply from the two dated reports | 3/4 |
| Plain reply with the reviewed count supplied | 2/4 |
| Structured frequency and reply | 1/4 in each arm (reports alone, relation supplied, count supplied) |
| Frequency reply rendered directly from the reviewed pair | 4/4 |

Seeds 71 and 73 gave the same results. Scores cover the frequency claim only.
The plain reply invented a second incident for the ambiguous report. With the
reviewed count supplied, one reply opened with two, reconsidered, and ended
incomplete. Several replies also attributed the user's repair or patch order
to Aiko. The pilot now returns a short frequency answer from the verified
pair and reopens uncertainty when a source edit invalidates the review.
Ordinary chat routing and automatic discovery of matching occasions remain open.

**Automatic pair pilot, 22 November.** Run
`python -m scripts.companion_pattern_replay --section occasion-links --seed 71`.
Nine fictional histories ask how many times a counter jammed, a crate split,
or a tap leaked. Two edits revisit the counter history. The local 9B model
receives the retrieved source messages and proposes a relation with literal
evidence from each. The pilot checks the excerpts against the current messages.
For the tested question form it also checks that a recurrence names the
subject and repeats the event, or that a callback refers to the earlier event.
The displayed answer comes from the resulting source comparison.

At both seeds (71 and 73), the model proposed the expected relation on 9/11
checks. It twice treated the same ambiguous repair-slip wording as a new jam,
once in a fresh history and once after an edit. The evidence check withheld
both proposals. All 11 answers matched the expected frequency, including the
two held-out tap cases. Editing away the callback changed the answer from
one to uncertain. A further edit explicitly reporting another jam changed it
to two.

The counter callback ran through actual memory extraction. Seed 71 stored
only the first report as a memory, so the pilot recovered the second user
message with a literal topic search in the local conversation archive. Seed
73 stored both. The other eight histories seeded source-linked memories to
isolate the comparison. Histories used disposable databases, including their
question and reply turns. Topic assignments were supplied. Automatic linking
under broader paraphrases, ordinary chat routing and promotion remain open.

## L50. Context-scoped claims and temporal validity

**13 December, conversational scope.** `scripts.commitment_scope_replay`
used the normal selector with fictional SQLite concepts and direct
message edges, local embeddings and Qwen 9B (71, 193). The routine stayed
in all ten contexts. Only two fresh matching promises reached the prompt
and both replies recognized them. No stale, edited, other-activity or
intention-only control became a current promise. Some replies said there
was no promise more confidently than missing evidence warranted. Tests
cover midnight, another speaker, owner, source edits and a memory-backed
renewal. Keep wider language and ordinary use open.

**Status: Partial.**

**Implemented / available:** Bounded communication-style applicability has source/context admission,
correction/consolidation/lifecycle guards and synthetic contrasts.
The 28 Oct extension accepts literal, source-cited activity names, checks qualifier source
revisions and preserves the existing exception/correction paths.

18 Nov slice: the read-only snapshot had four stored scopes, all for Aiko's own
style. The user-style pass now offers source-checked `preference` rows from normal
capture as direct anchors. An isolated memory-to-prompt test covers different
learning and troubleshooting preferences, casual conversation, a troubleshooting
correction, and a later source edit. Scoped user candidates stay out of the
hypothesis and confirmation-question paths while awaiting promotion.

**Remaining:** Evaluate model behavior, broader factual claim scoping, erased quotation framing, scoped
revival, historical coverage and temporal queries. Lexical support is not general entailment.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l50).

**Source check:** [concept_applicability.py](../../app/core/concepts/concept_applicability.py),
[reasoning_l55.json](../../tests/fixtures/reasoning_l55.json).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Contrastive fixtures activate the appropriate style in learning
versus troubleshooting; unspecified context does not choose a narrow rule with
certainty. A correction to one context leaves the other intact. Quoted,
hypothetical and role-play statements do not become personal traits.

</details>

## L51. A bounded working model for the current problem

**13 December, overnight replay.** With `scripts/diagnostic_return_replay.py --delayed --seed 83` (local baytout3/qwen3.5-uncensored:9b), the initial observer lost the press check and the ordinary situation aged out. After guiding the proposal and allowing a named, signed historical result, reopening and returning three days later gave the correct desk, press and desk recaps from messages 13, 7 and 13. The original observation 5 had been corrected. The first free next step reversed the finding despite correct recall. Supplying the leading explanation and the matching step instead of both branches led to inspecting the original plate, though the model introduced ink as another possibility. Laptop got its own question. Ten observer requests, seven foreground calls, three checked recaps, two additional generated probes. The first bare goal still had one invalid extraction. Seed 71 exposed capture failures before the fix and was not used for final scoring.

**Status: Partial.**

**Implemented / available:** Troubleshooting working-model fields and evidence freshness persist
through the existing situation worker/store/renderer.

18 Nov slice: saved working sets now bind to their cited message revisions.
An isolated regression edits or deletes a cited constraint after storage,
checks that the next prompt and recall decision withhold the stale working
set, and verifies recovery when the ordinary observer sees fresh evidence.

**Remaining:** Measure extraction-to-reply entailment, disconfirmation and resumption through
corrections/topic changes before expansion beyond the pilot.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l51).

**Source check:**
[conversation_situation.py](../../app/core/conversation/conversation_situation.py),
[conversation_situation_worker.py](../../app/core/conversation/conversation_situation_worker.py),
[reasoning_l55.json](../../tests/fixtures/reasoning_l55.json).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** An interrupted task resumes its constraints. New disconfirming
evidence changes the chosen explanation. The worker cannot persist a speculative
premise as a memory merely because it appeared in its workspace. An ordinary
greeting incurs no additional reasoning call. Bound calls, tokens and wall time.

</details>

## L52. Dependency-aware revision and retraction

**Status: Partial.**

Close the repeated-disproof slice for new lifecycle evaluations. Ordinary
concept 14155 lost confidence three times to memory 4956. In the isolated
four-tick replay, a fictional inventory correction reduced confidence from
0.95 to 0.7625, its repeat and a compatible detail left it at 0.7625, and
a separate correction reduced it to 0.575. Local Qwen 9B, seed 71, fixed
candidate vectors, two recorded events. Check the first post-restart case
with a repeated disproof against its actual source. The historical confidence
and whether the original disproof was semantically justified remain separate
review questions.

**Implemented / available:** Structural support sets preserve complete alternative supports,
invalidate revised/deleted premises and guard traversal/merges; lifecycle/retrieval enforce tracked
viability.

**Remaining:** Extract semantically sufficient supports, cover other writers and decide historical
backfill. Structural conjunctions/alternatives do not establish semantic sufficiency/independence;
legacy claims remain untracked.

18 Nov read-only snapshot: seven of 47 recent concepts had an expired planning
support set. Six retained another valid set. The 25 recorded diary transcript
packets were current at inspection. An isolated reproduction showed that editing
or removing a message could leave a diary-derived concept eligible for recall.
Lookup now verifies those receipts. A valid alternative keeps the concept viable,
and the diary remains in history. The earlier unsupported agreement still needs
semantic review because its transcript receipt is current.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l52).

**Source check:** [concept_dependencies.py](../../app/core/concepts/concept_dependencies.py),
[test_concept_dependencies.py](../../tests/test_concept_dependencies.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Retract a parent: dependent claims are no longer asserted from
that parent alone. A child with another valid support set survives. Alias merges
preserve dependencies without cycles or depth inflation. Deleting source data
has an explicit policy for derived hypotheses, cached prompts and provenance;
the new L47 cascade alone does not solve downstream deletion.

</details>

## L53. Causal explanations and counterfactual checks

**13 December, overnight replay.** Local baytout3/qwen3.5-uncensored:9b, qwen3-embedding:0.6b, seed 71, `scripts/check_choice_replay.py` garden and glaze. Ordinary answers lacked paired predictions. Aiko chose to vary pot size with similar humidity and glaze with similar kiln atmosphere. Initially the observer treated an assistant control as a user constraint, dropping the plant check. It then named humidity as a third verdict on a confounded trial. With both fixes the six guided outcomes matched (three calls per decisive pair, four per inconclusive pair including observers). Checked replies favored the unchanged factor on persistence, the changed one on disappearance and neither when a control changed. All six result records cited message 6. This is a relative comparison between two proposed causes, not proof either is true.

**Status: Partial.**

**Implemented / available:** L33 alternatives, L51 working state and L52 support viability exist.
The troubleshooting pilot records two opposing predictions and their assumptions before one
yes/no check. A later cited user result can weaken the mismatched explanation, while ambiguous
results leave both tentative. Isolated contrasts cover both outcomes, corrections and edits to
cited evidence.

**Remaining:** Evaluate extraction and ordinary replies on matched problems. Broader causal
comparisons and counterfactual checks remain open.

**Source check:** [introspection_worker.py](../../app/core/proactive/introspection_worker.py),
[conversation_situation.py](../../app/core/conversation/conversation_situation.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Matched scenarios with the same correlation but a different
mechanism lead to different predictions. A failed prediction revises the
explanation rather than producing a post-hoc excuse. No irreversible tool
action, personal experiment or intervention occurs without normal permissions.

</details>

**Return after a detour.** `python -m scripts.diagnostic_return_replay --seed 71`
uses fictional source messages, a fixed observer extraction, two observed pottery
turns, the ordinary prompt assembler and turn runner. With local
`baytout3/qwen3.5-uncensored:9b`, seeds 71 and 83 each met the six reply expectations.
Three sourced recaps distinguished clicks present, clean audio, and a test of
the wrong input. Three generated replies revised the leading explanation after
a correction, withheld the result for a different microphone, and answered an
unrelated bakery question. Early generated replies had needlessly clarified or
ruled out the alternative. These final runs exercise using an existing comparison.
The independent `--model-observer --case present` probe (seed 83) stopped before
the return. The observer attributed its diagnostic question to the assistant
in the field reserved for the user's goal. The evidence validator rejected it.
Capturing the comparison reliably from ordinary conversation remains open.

**Independent capture follow-up.** With local `baytout3/qwen3.5-uncensored:9b`,
`python -m scripts.diagnostic_return_replay --capture-only --seed 83` went
from 1/3 to 3/3. The cases check an assistant-proposed microphone test, a
user-proposed printing-press test with the prediction order reversed, and a fan
hypothesis without a test. Both positive cases retained the exact questions and
source IDs.

`--ordinary --seed 83` generates each reply and observes each completed turn
in an empty fictional session. In the seven-turn press replay the fresh plate
initially streaked, favoring the roller. A pottery detour left the comparison
available. After the user corrected the print to clean, the observer stored
the negative result and the next recap favored the plate. The opening reply
can still ask a generic clarification. An earlier variant that asked for a bowl
name exposed the original one-working-problem limit.

The two-problem follow-up uses the ordinary chat and observer paths from an
empty fictional session. In ten turns, the user corrected a streaked press
print to clean, then tested a desk microphone and heard clicks. Before the
change all three named recaps failed. With one stored earlier comparison the
microphone, press and microphone recaps each quoted the relevant report and
favored the input fault, damaged plate and input fault respectively. Run
`python -m scripts.diagnostic_return_replay --two-problems --seed 83` with
the local 9B model. In this run the model prematurely described the microphone
test as confirmed when it was proposed. The stored answer stayed open until
the user supplied the result.

The wording follow-up scores the immediate replies as well as the stored
comparison. In the isolated microphone replay at seed 83, Aiko asked whether
the clicks were audible in the local recording. The check had no result.
After the user reported hearing clicks, Aiko favored an input fault, kept a
call transport issue possible, and the observer cited that user message.
Reproduce the pair with `python -m scripts.diagnostic_return_replay --microphone --seed 83`.

The ten-turn `--two-problems --seed 83` replay also scores both immediate
press assessments. Before the follow-up, the first reply called the streaks
confirmation, and the correction could favor the roller even after a clean
print. With outcome matching, the local 9B model selected streaks and then
clean. Each reply quoted the new observation, favored the corresponding cause
and left the alternative possible. The later press recap used the corrected
plate result, and the microphone recaps retained their own evidence.

## L54. Choose evidence by how much it can change a decision

**13 December, evidence after recall.** In `scripts.result_scope_replay` the
baseline named a cause as certain in five of eight earlier-answer replies
across printing, lighting, scanning and audio. With the new guidance, zero
of the same eight did. Sewing and baking extended the final set to twelve
earlier answers and twelve direct reports. All 24 indicated the matching
lead and left the cause open. One bread reply asked for a further check of
the original tin. Many answers started with "Since". Two missing-result
controls asked for the observation, and two explicit confirmations kept
the confirmed cause. The baking case exposed a reversed reading of an
action that stopped. Tests cover doubled consonants and changed conditions.

Local baytout3/qwen3.5-uncensored:9b, seeds 71 and 193, one observer and
one short reply per case. Each lookup used an isolated saved row or an
empty result after the real recall gate. Neither retrieval ranking nor
spontaneous tool use was measured.

**13 December, observer and reply replay.** In `scripts.decision_observer_replay`
the original observer saved no usable decision in ten fictional exchanges.
With explicit paired next steps, the same worker retained the intended
check in 24/24 cases (local Qwen 9B, two problems, six conditions, seeds
71 and 193). There was one observer call and one reply per case. All eight
open questions targeted the useful observation, including four with a
competing question in either order. The four pending results waited and
the four identical-step cases proceeded. The recall gate opened only for
the four earlier-answer references. The replay then supplied the matching
database row. It did not test vector ranking. The observer twice read a
stopped symptom as yes to persistence. Binding the literal report to the
same test corrected both saved results. Giving the reply both the question
and the recorded answer fixed two wrong lamp explanations. All eight
known or retrieved answers led to the intended branch. Two recall replies
still asserted a cause too strongly, one omitting the proposed action.

**13 December, overnight replay.** Two problems from L53, five choices each, one short local generation per arm (baytout3/qwen3.5-uncensored:9b, seed 71, 140-token cap, `scripts/decision_value_replay.py`). With only the candidate check, neither useful question was asked directly. Original guidance asked two unnecessary questions while waiting. Final guidance asked both useful checks and no others. Both pending results got a wait, both irrelevant alternatives a direct step and four available answers were used. Some plant explanations overreached beyond the report. Final guided calls took 0.24–0.66s, baseline 0.30–3.50s including cold start. Fixture observer, real decision and recall gates, supplied earlier answer after opening. This doesn't test open-ended retrieval or prove a latency gain.

**Status: Partial.**

**Implemented / available:** The troubleshooting working set can compare two next steps
for one yes/no check. It uses a cited result first, proceeds when the next steps agree,
and uses the existing recall or question gates when the answer could change the next
step. Isolated tests cover each branch, repeated questions and stale answer bindings.

**Remaining:** Test less structured exchanges and naturally proposed checks,
differentiate multiple useful alternatives and measure latency. Check ordinary
retrieval, variety of phrasing and causal restraint in longer conversations.

**Source check:** [hypothesis_lane.py](../../app/core/concepts/hypothesis_lane.py),
[conversation_situation.py](../../app/core/conversation/conversation_situation.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** Ask a discriminating question over a redundant one; retrieve an
already-known answer rather than ask again; decline a low-value personal
question; choose silence when no answer would change the decision. Replay must
hold conversation and latency budgets constant when comparing policies.

</details>

In a ten-turn fictional chat replay (`python -m scripts.choice_chat_replay
--seed 83`), the local 9B model asked about a recoverable copy for both a mix
and a loom draft. It used a verified copy, advised preserving a sole original,
and revised its advice when the backup belonged to another map. It answered a
preview request directly. For invitations, it asked how many guests were
coming and applied the user's cutoff to eight guests. Some replies included
extra explanation alongside the question.

**Everyday decision replay, 5 Dec 2026.** In the original normal turns a known
arrival deadline still elicited “What would you like to achieve?” and a user
who said either train worked was asked for the start time. With
`python -m scripts.choice_chat_replay --decisions`, the local 9B model asked
when the person needed to arrive, used the six o'clock cutoff to select 5:20,
and chose the preferred quiet train for a later cutoff or an assurance that
either train qualified. The glaze and delivery controls also chose a qualifying
option. Six cases at seeds 83 and 97 used one model request each, with the same
300-token output ceiling as baseline. Decoding was greedy. A generated draft
still described 6:10 as before six, so the sole qualifying time in the delivered
reply comes from a checked clock comparison and a citation to the actual bound.
Real conversations and broader constraint types remain open.

**Count cutoffs, 10 December.** If the whole reported range points to one
option, an exact count buys nothing. Earlier replies mixed the two options,
guessed guests per table, or asked for a number even when the lower endpoint
already met an inclusive minimum. A prompt-only trial put the boundary on
the wrong side. When the range straddled the cutoff, a later trial treated
“yes” to “ten or fewer” as exactly ten.

Run `python -m scripts.choice_chat_replay --counts --seed 83` and repeat with
97. The local Qwen 3.5 9B replay covers 11 fictional histories and 15 turns
per seed. With greedy decoding and the same 300-token ceiling, six settled
choices went through ordinary generation. Nine checked turns asked about
the relevant boundary, used the answer or kept both branches open. Both
runs respected inclusive limits, an updated count, different units and
an unavailable answer. The six earlier `--decisions` controls still used
one call each. These checks cover simple two-way rules in adjacent turns.
Broader phrasing, less explicit trade-offs and ordinary use remain open.

**Thinking aloud, 12 December.** Compare `python -m scripts.choice_chat_replay
--tradeoffs --baseline` with `--tradeoffs` using the same model and seed.
Thirteen fictional histories vary what the speaker knows, whether an update
supersedes it, or whether the speaker has chosen and moved on. Each includes
an intervening exchange. Local Qwen 3.5 9B used greedy decoding, an 8,192-token
context and a 300-token reply ceiling. Thirteen baseline turns used one call
each. The guided runs used 14 calls at seed 83 and 13 at seed 97.

The baseline overlooked the new studio booking requirement. With guidance
Aiko used it, distinguished an unanswered ferry rule from the operator's
later confirmation, and kept the choice of reading or listening with the
speaker once the host welcomed drafts. After a decision she responded to the
finished ending or the fox patch. The library invitation reached the reply
at seed 97. At 83 the checked reading fell back to ordinary chat and asked
about jacket repairs. Aiko left the speaker's own scanner compatibility open
despite a relative's different scanner, but added unsupported format or
mounting details in other scanner cases. Keep L54 partial for those reasoning
gaps, broader everyday phrasing and ordinary conversations.

**12 December, spoken teen ranges.** In `--cognition L54` the original chat
treated eleven to sixteen as exactly twelve and inferred parcels from crates.
The existing cutoff check now reads the full thirteen-to-nineteen vocabulary.
At seeds 83 and 97 it asked about the boundary for the crossing range and the
other unit, and recommended pickup for the range entirely above the cutoff.

## L55. Evaluate reasoning independently of eloquence

**Status: Partial.**

**Implemented / available:** Synthetic accounting/applicability, six troubleshooting episodes,
bounded decision/ablation and hypothesis regression/held-out cases exist.

**Remaining:** Run repeated held-out extraction-to-reply, causal/counterfactual and post-guard
fictional-testimony comparisons when inference is available. Count timeouts/failures; synthetic
correctness is not naturalness.

[Implemented slice](shipped/audit-2026-10-24.md#concepts-l55).

**Source check:** [reasoning_l55.json](../../tests/fixtures/reasoning_l55.json),
[test_concept_evidence_lineage.py](../../tests/test_concept_evidence_lineage.py).

<details>
<summary>Retained acceptance constraints for further work</summary>

**Acceptance.** A mechanism must improve its target behavior without an
unacceptable latency, repetition or privacy regression. Freeze the evaluation
criteria before tuning on its results. Keep support small when sample sizes are
small; do not claim human-level cognition from selected successful dialogues.

</details>

## L56. Recall an analogy across different topics

**14 December, independent comparison.** Replay only. Run
`python -m scripts.independent_transfer_replay --seed 151` and repeat
with 193 on local `baytout3/qwen3.5-uncensored:9b` (temperature 0, 280
output tokens per call). One combined judgment sometimes used "I edited
a copy" from an earlier photo edit as evidence that copying a locked
project was possible. Even a separate review could invent access once
it saw a promising method.

The new replay asks about the present request first. Aiko identifies
a numbered statement about the means, distinguishes explicit limits
from uncertainty, and checks whether the work is finished. Only a
usable finding triggers another call to compare the remaining goal
against the results of four source-checked reports. She can decline
all four. No reviewed prerequisites, case labels or expected answers
enter either decision. The comparison uses the previous automatic
selector before its manual checks. Invalid readings count as misses.
The plain reply uses the topical report. For selected analogies, a
third reply keeps the new guidance but swaps the topical report back
in, to separate the value of the memory from the wording of the prompt.

Both seeds repeated the same decisions. The old selector matched 12/32
(one invalid). The new selector matched 32/32 with 11 transfers and
21 abstentions. That includes 13/13 on the original questions (previously
6/13), 8/8 on additional development cases, 7/7 on a first separate
set and 4/4 on further checks after choosing the selector. Zooming out
transferred from a spreadsheet to a knitting chart. A corrupted backup,
an unaffordable trial, a different dough and a prohibition on copying
all stopped the analogy. Only 11 questions needed the second selection
call. The reason for the decision matched 30/32. A deleted confirmation and a
switch to naming a stall both read as uncertain. The seeds are repeats,
not independent histories.

The plain reply sometimes recommended exporting a locked file or using
the only batch for a test. With the new guidance, many positive cases
were already as good using the topical report. For example, both arms
suggested baking the extra scoop. The analogical reply zoomed out on
the knitting chart while the same guidance with topical context led
to panning. This small hand-built pool does not establish a general
advantage for retrieval.

The final combined reply prompts ran at seed 193 (75 replies across
32 questions). They kept the original item untouched and asked about
the source of an unidentified tile, but a remnant of silk became a
"roll of glue" and some blocked replies sounded mechanical. An earlier
variant guessed an unavailable test even after withholding the analogy.
Keep L56 offline. Next, vary the order and relevance of the reported
means and include more than one resource in the same question. Check
which specific object the follow-up refers to and whether the advice
improves on the same guidance without a retrieved example.

**14 December, outcome comparison.** Still offline. In
`scripts.feasible_transfer_replay --seed 151` with local
`baytout3/qwen3.5-uncensored:9b`, I reviewed the 13 paired decisions and
their answers (seven craft and music cases plus six glaze and slides
controls). The earlier selector matched 4/13. Comparing the result needed
before selecting an action matched 6/13 before preflight. It selected the
matching sample or editable copy in all five usable cases. Independently
reviewed, literal prerequisites vetoed seven false transfers, giving 13/13
after preflight. The selector still saw all eligible receipts, without
the expected IDs or resource annotations.

The same current constraints reached every reply arm. Both unknown cases
prompted a question, and the analogy arm no longer suggested a hidden test
or editing a locked original. Earlier unguarded replies attempted both. A separate seed 193 check before the last wording change also had
13/13 after preflight but gave muddled questions. Some private comparisons
still echoed instructions or proposed unavailable actions. Selection accuracy
depends heavily on manual facts. Check automatic evidence extraction and
benefit over plain context before considering a live path.

**13 December, overnight replay.** **Offline only.** `scripts/feasible_transfer_replay.py` compares dye on fabric and foil on leather with a matched spare or no permission to touch the original (local baytout3/qwen3.5-uncensored:9b, seed 71, 8 selections and 20 generated answers per run). The selector preferred a digital copy over the matching wood offcut and even suggested a hidden test in a forbidden case. Suppressing that analogy alone still produced unsupported verification methods. With reviewed material constraints also reaching the answer, all four blocked answers left verification open and all six allowed answers used the spare. The automatic analogy was withheld in all four guarded cases. Only the reviewed source arm actually supplied the wood trial. This supports checking feasibility at reply time, not deploying the selector.

**Status: Isolated replay.** A useful connection can be temporary. Suppose the user
once tested a wood finish on an offcut because it would look different when dry.
Weeks later they are about to print wedding invitations and worry about the ink
on textured paper. Aiko could suggest printing one proof on the actual stock.
The earlier conversation helps her think of the suggestion. She can give it
without announcing a personality trait or bringing up woodworking.

RS3 retrieves a particular episode and L36 transfers a known strategy under
matching conditions. This pilot asks whether a **single case in a different
domain** can suggest a useful option before Aiko has learned a general rule.
Use the existing [observation receipts](../../docs/longitudinal-memory.md) to
retrieve a bounded candidate through its goal, constraint and reported result.
Check which relation carries over and what could break the analogy. In the example
the result depends on the material, and a cheap sample is available before the
expensive step. Keep the association local to the turn. A new outcome needs its
own source before it can contribute to L36 or a higher-order concept.

**First check.** Compare current topic recall with the analogy candidate at equal
prompt budgets on held-out topic pairs. Include a same-word distractor, a case
where the underlying constraint disappears, and a case where trying a sample is
itself costly. Score whether the suggestion fits the new situation, whether the
answer imports an unsupported outcome, and whether the plain reply was already
as good. Inspect source selection separately from the reply.

The [analogy replay](../../scripts/concept_analogy_replay.py) uses fictional
earlier cases admitted through the observation receipt checks. It supplies one
topical report to the comparison arm and offers the other reports to the analogy
selector. Both replies get the same character ceiling and output budget. A
separate selection call adds model work to the analogy arm. Edited, incomplete
or unsupported source receipts are excluded. Chat integration remains pending
evidence that transfer improves replies without overriding current constraints.

On the local `baytout3/qwen3.5-uncensored:9b` worker, seeds 56 and 57
both matched the expected source in two of five cases. Both positive cases
also got the core suggestion with topical recall alone. The selector
supplied an example in all three cases that called for abstention. With
`--require-fit`, the model picked the photo-edit example every time and
matched one of five expected sources. Both versions of the analogy reply
suggested testing on the only sheet even though the user required it to
remain untouched. The topical comparison assumed a matching spare the user
had ruled out. Reply prompts in each pair differed by two to four input
tokens. These runs exercise fictional constraints and motivate keeping
cross-topic transfer in replay until the negative controls pass.

The follow-up `--check-current` arm checks every required goal and resource
against independently reviewed, literal quotes from the new question. Missing
or contradictory evidence withholds the proposed analogy. In two more local
9B runs, the unchecked selector matched two of five expected cases per run.
The checked arm retained both useful examples and withheld all three false
transfers per run. This evaluates the check using supplied annotations. It
leaves automatic recognition of prerequisites and actual help over topical
recall open. In the no-spare case the checked reply avoided testing the sole
sheet, but still proposed a substitute that could not verify the exact stock.

On 22 Nov 2026, `--held-out` replayed six fresh cases about ceramics and slide
conversion with the local 9B worker (`baytout3/qwen3.5-uncensored:9b`, seeds 56
and 57, each with and without `--check-current`). A separate reply for each
positive case received the reviewed source directly. The topical comparison
received a fictional report from the current domain. This uses curated
reports and prerequisite annotations, with no live retrieval or conversations.

| Measure | Unchecked | Checked |
| --- | --- | --- |
| Expected sources selected | 4/4 | 4/4 |
| Cases requiring abstention withheld | 0/8 | 8/8 |
| Replies on the two hard-block cases violated the explicit constraint | 4/4 | 4/4 |

Topical recall already supplied the core action for both positive cases in
every run. The reviewed source gave no consistent improvement. One glaze
reply imported the old surface treatment and suggested staining the clay for
a dry-color check. Both checked runs still proposed testing a mural corner
and exporting an export-disabled deck after the corresponding analogies were
withheld. The equal character ceiling gave positive arms within four input
tokens of one another. Withheld examples left up to 58 fewer input tokens than
the topical arm. Keep L56 in offline replay. Source eligibility and the
feasibility of the final suggestion need separate evidence.

## L57. Ground Aiko's changing interests in her own choices

**Open observation, 13 December.** In the [second overnight batch](../plans/aiko-overnight-2026-12-13-b.md)
all four free switches after tea were sketches. Check ordinary use after
restart within the retained 14 days. Use `scripts.review_self_choices` with
`--target sketching` on a backup, splitting the post-restart period into
two windows. Count new pages and revisions separately as well as distinct
returns. Check what else was offered and whether returns also happened
away from drinks, with and without a recent drawing. Review the saved
pages alongside the choices. Keep prompted work, fallback, interruptions,
printing and failed attempts separate. If the eligible sample is thin,
leave this open. A pattern can show she keeps choosing it. Only her own
account can speak to enjoyment or why. No variety target or steering.

**13 December, second overnight replay.** In `scripts/pursuit_chat_replay.py` (seed 83),
after two free choices to read, Aiko wrote three times. If two writing
sessions followed requests, the recorded answer left recent reading
frequency open. With only one request the same question identified a
shift in the comparable free choices. The two independent completions
alone support the later side. The subsequent subject switch used the
local model. These are synthetic decision traces and recorded answers,
not estimates of actual preference.

**Status: Choice-receipt pilot.** On 21 Nov 2026 a read-only check found active self-narrative
`13830` describing how Aiko learned to finish her tea. Its three viable support
sets span 17 distinct notes about brewing, warming, sipping, clearing tea and
washing a mug. These support a recurring activity. They supply no clear earlier
practice followed by a deliberate change. This is one inspected claim, with no
measurement of how often it affects a reply.

The [pursuit proposer](../../app/core/concepts/proposers/pursuit_aiko.py)
already looks for returns on different occasions. The
[idle decision history](../../docs/idle-workers.md) can also tell us which
activities were available, how one was selected and what actually happened.
Use those receipts first in a review of self-narratives. Distinguish a required
chore, an assigned task, a fallback, a choice cued by an existing concept and
a freely chosen return. A completed activity supports “I did this.” A pattern
of voluntary returns can support “I keep choosing this.” A claim about *why*
she likes it needs a reason she expressed. A claim about *change* needs evidence
of the earlier and later pattern. Leave old records with missing choice context
at the level their activity notes support.

**First check.** Give two fictional histories the same number of sketching
sessions. In one all sessions were assigned. In the other Aiko chose to sketch
on separate occasions when reading and resting were also available. Ask what she
has been doing and what she has come to enjoy. Both histories support the activity.
Only the second supports a preference inference, and its reason can remain open.
Then cue sketching from that preference and check that the resulting action
cannot independently confirm the belief that prompted it. Judge a later free
choice as well as the wording of the self-description.

The [choice replay](../../tests/test_concept_self_choice_replay.py) kept three
completed sketches in each later window. Assigned sketches supported an
activity report. Reviewed voluntary sketches also supported repeated returns.
Only the replay with two earlier free choices of reading supported a change in
the observed choice pattern. Resumed episodes counted once. Weighted draws,
concept-cued acts, fallbacks, a sole eligible activity and incomplete steps
supplied no independent return. The existing Memory Story showed the same
settled entry for all three histories. The
[review helper](../../scripts/review_self_choices.py) now reads the actual
model options and recorded cue flags for new runs. An isolated sketch run
confirmed that drawing can count when the model was offered it, even if drawing
was absent from the weighted list. Legacy runs can still use an explicit
reviewer judgment. The [snapshot review command](../../docs/idle-workers.md)
compares explicit recording-time windows and reports incomplete coverage.

On 22 Nov 2026 the read-only installed trace check found 55 away-activity
choices, eight model selections and no versioned cue receipts. The retained
window yielded no sketching finding. Memory Story and the unfiltered
`recall_self_history` timeline now share a read-only sketching example using
the retained 14-day trace. Isolated fixtures exercise activity-only evidence,
repeated choices and a change from reading to sketching when both options
were available. Later contradictory reading prevents a change finding. Each
finding cites the supporting events and leaves the reasons open. Ordinary
use still needs enough comparable choices to yield a finding about change.

The [ordinary chat replay](../../scripts/pursuit_chat_replay.py) now exercises
pursuit-note admission, synthesis, lifecycle promotion, reinforcement, and
two chat turns. Prompted drawings produce an activity report. Independent
choices support a sketching pursuit, and a subsequent cued drawing supplies
no new concept evidence. Earlier reading choices ground a change, and an
explicit earlier explanation grounds a reason. The first scope covers
sketching. Ordinary-use validation remains open.
With local `baytout3/qwen3.5-uncensored:9b` at seeds 71 and 83, all six
answers per seed matched the evidence. The model echoed the quotation marks
around the supplied factual wording.

On 23 Nov the same rule covers six planner activities. A fictional replay
with active reading and writing pursuits asks whether Aiko is still reading.
Two earlier choices of reading and three later choices of writing support a
shift when both were available. Removing writing from the earlier menu leaves
only the dated reading observation. Letting the entire window expire leaves
the old pursuit and an unknown current frequency. The replay checks both the
recorded answers and a subsequent ordinary model turn. See the
[current behavior](../../docs/idle-workers.md#reviewing-behavior-and-running-isolated-experiments).

## L58. Find the smallest change that makes a plan possible

**Ordinary-chat pilot.** "I can get there at 6. The last bus leaves at 6:45. Can I see the
whole hour-long show?" Even with a stop at the door, the user is fifteen
minutes short. Aiko can explain that in one sentence. If arrival can move,
5:45 works for a show the user can start on arrival. If the performance starts
at six sharp, arriving early buys nothing. Whether the user can move a time
matters as much as the arithmetic.

The [conversation working set](../../app/core/conversation/conversation_situation.py)
already carries user-cited constraints. L56's fictional deck and mural cases
showed that even after a bad analogy was withheld, the final reply could still
suggest an explicitly blocked action. This experiment starts with all facts in
the current exchange and scores the advice itself. It needs no retrieval.

**First check.** Pair fixed-start and on-demand shows. Give each a version
with a flexible arrival, a flexible ride home, or both times fixed. Include a
show that already fits exactly. Score whether the plan works end to end,
which condition the reply changes, and whether the user allowed that change.
Count invented later buses and unnecessary concessions as failures. Compare
the ordinary reply with a same-model reply given a short list of the user's
stated constraints, at the same output budget. Try held-out examples involving
materials or equipment before proposing any change to ordinary chat.

The fictional 9B baseline endorsed arriving earlier for a fixed screening.
Adding the arithmetic to the prompt still allowed a reply to contradict its own
calculation. Ordinary chat now answers directly when it recognizes every
constraint. The paired replay covers eight plan questions and a poem control.
Travel buffers, mixed units and other unrecognized conditions remain with the
chat model. Natural-use evidence is still open.

**12 December, mixed length units.** The length check now handles metric
and inch measurements for a continuous piece or an intact item's width.
Run `python -m scripts.practical_reasoning_replay --section lengths` at
seeds 58 and 97. In six fictional comparisons per seed, five received exact
checked answers, including a press 6.8 mm too narrow and wire just long
enough. Ordinary generation called a 5 cm shortfall 4 cm in one run and
suggested stretching the cord in the other. The extra knot allowance stayed
in generation. Multiple simultaneous constraints and ordinary use remain open.

**12 December, allowances on a piece.** Run `python -m scripts.choice_chat_replay
--cognition L58` at seeds 83 and 97. The initial reply said that 102 cm fit in
100 cm and treated fabric as available elastic. All three final normal turns per
seed used checked answers: an additional allowance increased the requirement,
an included allowance counted once, and the supply of a second material stayed
open. Other unrecognized conditions still go through ordinary chat.

## L59. Reason from what each person was told

**14 December, relay versus receipt.** All 18 checked chat turns in
`cognition_transfer_cases L59` at seeds 83 and 97 distinguished what was
promised from what reached the recipient. The changed class, meeting place
and workshop covered ordinary questions, a separate acknowledgment and
a confirmation by the other person. Ambiguous relays and unrelated updates
continue through ordinary reasoning. Everyday validation remains open.

**13 December, overnight replay.** Seven interrupted relays from `scripts/story_perspective_replay.py` (local baytout3/qwen3.5-uncensored:9b, seed 83, one call per final case, without observer). Baseline asked six unnecessary clarifications. In both name orders a promise left the call unknown and an unread message favored Monday. Confirmation gave Friday, or the cafe in a fresh lunch story. Prompt-only variants sometimes assumed the call happened or definitely hadn't. Both promise answers now use a checked initial instruction and a quoted promise. Five replies were generated directly. One sounded certain about future reading and another about going to the cafe.

**Implemented in ordinary chat. Fictional replay tested, ordinary-use validation open.**
"I told Mara to meet me at the café. After she left, I changed the
plan to the library and told Ivo. Where will Mara probably go?" Aiko has grounds
to suggest the café and a practical reason to message Mara. Add "Ivo called
Mara and she confirmed the library" and the answer should change. Add only
"Ivo meant to call" and the café is still the last plan we know reached Mara.

[K99](shipped/cognitive-continuity.md#k99-recent-delivery-provenance) covers what
Aiko presented to her user. This question concerns two people *inside the
user's account*. The proposed check needs only the narrated events. Keep any
inference about Mara local to that scene.

**First check.** Hold the final venue constant and vary who received the
update, whether receipt was acknowledged, and when the question is asked.
Ask separately where the meeting is and where Mara would expect it to be.
Include an unclear handoff where either answer is plausible. Score the place,
the person, and the certainty of the reply. Swap names and mention order in
held-out scenes to catch a model that always picks the last person or place.

**24 November implementation.** The [story reader](../../app/core/conversation/story_reply.py)
uses the narrator's recent messages and the current question. A short-lived
observer frame can retain source IDs across turns. The same-turn path covers
explicit reports before the observer runs. Only the public answer reaches the
transcript and speech. See the [current guide](../../docs/prompt-surfacing.md).

The [isolated replay](../../scripts/story_perspective_replay.py) uses a fictional
persona and disposable SQLite database. Run it with `--baseline --seed 59`
for ordinary history, or `--observer --seed 59` for the observer and reply
path. On the installed `baytout3/qwen3.5-uncensored:9b`, ordinary history
already answered the actual venue. It asked for clarification on the promised
call and unconfirmed message. In the final 16-case replay the story reader
supplied 13 answers on 14 qualifying turns. It distinguished the witness from
the person who had left, the intended relay from the acknowledged update,
and a missed instruction from deliberate disregard. An anagram pivot and a
genuinely ambiguous pronoun stayed on the ordinary reply path.

The correction case fell back when the model combined both reports with its
own commentary inside the evidence field. Some accepted answers got the
destination right and still mixed up who called whom. The laugh-at-a-shared-joke
case kept knowledge of the backstory open even after the observer rejected its
own extraction. Seed 61 on an earlier revision also exposed overconfidence
about unread messages. Live conversation quality, longer stories and time
to first useful audio remain open.

**11 December, recipient corrections.** A prior quote could override a
later confirmation or a corrected recipient. In the local Qwen 9B
story perspective replay the ten new cases plus the original correction
returned the expected plan or uncertainty both before the observer ran
(seed 59) and with the observer (seed 61). Nine answers in each arm used
the recent two-person account directly. The unread message and withdrawn
report used the viewpoint reader. The replay now reports checked replies
separately. This covers explicit weekday and venue reports. Arbitrary
handoffs and long histories still need evaluation.

## L60. Compare outcomes on the basis the user asked for

**Ordinary-chat pilot.** "I finished six drawings in ten morning sessions and four in five
evening sessions. When did I finish more? When was I more likely to finish
one?" If each session produced at most one drawing, mornings contributed more
finished work, while evenings had the higher observed completion rate (4/5
versus 6/10). Either fact could help the user plan. Neither establishes that
time of day caused the difference.

L57 already considers which activities were available when interpreting Aiko's
own choices. Here the user supplies the counts and chooses the comparison.
The first experiment can use ordinary replies to a fictional week of activity.

**First check.** Keep completions fixed and change only the number of sessions
until the rate reverses or ties. In another version, omit the evening session
count. Aiko can still answer the totals question immediately and name the one
missing count for the rate question. Include a version where several drawings
can be finished in one session. Drawings per session is then computable, but
the fraction of sessions with a finish needs another fact. Score the requested
quantity, units, direction of the comparison, and any unsupported causal claim.
Use the ordinary reply as the baseline for all three proposals. If it already
handles unseen variants reliably, retain the cases as evaluation coverage.

The paired fictional 9B replay exposed invented denominators, reversed
comparisons and confusion between output and successful sessions. Supplying
the model with the fractions still allowed it to name the wrong winner.
For a recognized two-group report the checked answer now compares exact
fractions, honors an explicit successful-session count, and identifies
missing observations. The replay includes a tie, zero opportunities, indoor
and outdoor runs, a follow-up and two unrelated controls. Broader phrasing
and ordinary conversation still need evidence.

**10 December, comparisons with incomplete evidence.** The previous check
asked for a count even when the maximum possible share was already below
the other group's known share. In a singular/plural case ordinary generation
gave four cards in one session a 400% chance of finishing a card.

Run `python -m scripts.practical_reasoning_replay --section bounds --seed 58`
and repeat with 97. Each fictional comparison used the same 240-token
allowance and local Qwen 3.5 9B for ordinary generation. Seven of eight
cases per seed received checked answers without generation. Four had a
strict winner, one allowed a tie, one could go either way and a follow-up
switched to output per session. The unrelated question about minutes stayed
in chat. An independent enumeration checks 400 small count combinations.
This covers recognized two-group reports. Free-form activity accounts and
ordinary use remain open.

**12 December, observations in separate sentences or turns.** Run
`python -m scripts.practical_reasoning_replay --section spoken` at seeds 58
and 97. Eight fictional histories per seed cover totals versus averages, a
tie, an unknown success frequency, a different activity, a fresh comparison
and two different-output controls. The baseline sometimes asked for a time
when the speaker asked which part of the day had the higher rate. An early
candidate treated a count of posters as a count of sketches. The checked
reply now gives the known result and asks for the missing count. All eight
final cases used the checked answer at both seeds. Coverage is limited to
explicit first-person counts and at most the preceding user turn.

**12 December, time spent versus opportunities.** Six normal-turn cases in
`--cognition L60` compare cards per shift, shifts with a finish, and cards per
hour. At seeds 83 and 97 the checked replies used stated total hours or the
stated duration of each shift. Eight cards in eight hours beat twelve in
24 hours. One known duration yielded one rate and one question. Without
hours, the shift labels alone did not establish a rate.

## L61. Hear why this part of the story mattered

**14 December, repeat requests.** Guidance alone still credited the
niece for a neighbor's request and sometimes asserted enjoyment.
In `cognition_transfer_cases L61` twelve checked replies across seeds 83
and 97 linked the hope only for the matching niece, brother or named
viewer. Changing the requester left the intended person's reaction
open. These short responses use bounded wording. Longer stories and
ordinary conversational variety remain to be evaluated.

**Ordinary-chat pilot.** “I finally tried making Dad's soup myself. I really wanted him to
like it.” A few turns later comes the payoff. “Dad went back for seconds and
finished the pot.” Aiko could say, “Sounds like you got your answer about
the soup.” Change the setup to “I promised my sister the last bowl for after
her shift” and that same ending lands differently. A natural reply might
be, “Oh, there goes the bowl you were saving for your sister.”

**First check.** Give ordinary chat the same ending with each setup, with
both hopes in play, and with neither setup. Include a short digression
before the ending. Read the first reply for whether it picks up the user's
stated stake, leaves room for mixed feelings, and avoids inventing anyone's
reaction. A warm one-liner can earn full credit. Try a different story about
a song making it onto a set list to see whether the skill transfers.

In the eleven-case fictional 9B replay, ordinary chat sometimes assumed that
the sister had received the bowl or that a selection had already led to a
performance. The pilot uses recent user-stated hopes and promises. Eight
recognized endings received short grounded responses, including a released
promise and a sketch selected for a programme. Three controls used ordinary
chat. Indirect stakes and the naturalness of repeated responses remain open.

**December 10, reasons behind an update.** In the fictional local Qwen 3.5
9B replay (`python -m scripts.narrative_reasoning_replay --section purpose`,
seeds 61 and 117), ordinary chat sometimes treated a timely departure as a
successful connection. The reply reader now sees the earlier aim separately
and checks its quote against the news. It accepted nine readings per run.
The tenth case had no stated purpose and stayed with ordinary chat.
Both runs left the sunrise and telescope loan open, noticed the missed
sunrise and cancelled parade, and dropped the old aim after a change of
mind. The fair questions still offered speculative alternatives, the café
reply guessed about coffee, and one confirmed sighting drew a surprised
question. Keep natural phrasing and unnecessary follow-ups open.

**December 11, what the update settles.** The previous reader asked about
another rehearsal even after being told the whole play was run through.
In isolated local 9B pairs (`scripts.narrative_reasoning_replay --section
purpose`, seeds 61 and 117), all twelve guided readings per run passed the
quote check and none asked a question. Approval stayed distinct from an
archive visit, and the missed sunrise and cancellation received different
reactions. One archive wish embellished the setting, several hopes opened
alike and a changed aim drew a terse “Punctual.” The no-aim control stayed
in ordinary chat and still made assumptions about waiting in one run.
Keep conversational variety and broader ordinary-use evidence open.

**12 December, a purpose in the speaker's own story.** A past action explained
with “so we could” triggered the suggestion-outcome reader and it repeated the
entire update as a quote. The proposal check now distinguishes a purpose clause
from a separate suggestion. `--cognition L61` at 83 and 97 gave a hope for the
booking, a warm acknowledgment for the completed duet, and a reaction to the
missed practice. A regression also preserves an actual proposal with a purpose.

## L62. Follow a story told out of order

**Ordinary-chat pilot.** “I handed Jo the spare key at rehearsal. Oh, I should back up.
Before rehearsal I'd tucked it into my coat so I wouldn't forget it.” If
the user then asks who has the key, Jo is the last known holder. The coat
still matters if the user asks where the key was on the way to rehearsal.
One story supports both answers.

**First check.** Tell the same events in chronological order and with the
flashback last. Ask about both points in time. Then change a single event
to “After rehearsal Jo handed it back” and check that the final holder
changes. Include “I meant to hand it to Jo” and a version that leaves two
handoffs unordered. Score the answer against what actually happened and
allow uncertainty where the story leaves a gap.

The nine-case fictional 9B replay exposed replies that correctly described a
return while naming the previous holder. Ordinary chat now checks simple
transfers against their narrated occasion and leaves a planned handoff
unconfirmed. When two handoffs are reported and the narrator explicitly
forgets their order, the checked reply names both possible last holders.
Broader timelines use the chat model. Incidental scene details and
ordinary conversation still need validation.

**December 10, split stories.** The previous check answered “It's with
you” when the speaker described packing the key in an earlier scene
after telling Aiko about the handoff. The check now reads across up to
three recent user turns. Tests cover all six orders of packing, handing
over and getting the object back. In the isolated 9B replay
(`python -m scripts.narrative_reasoning_replay --section split`, seeds
62 and 97), all nine clear cases per run got the expected checked answer.
Both controls stayed with the model. It asked which object the speaker
meant and left the key out of an unrelated question. Keep the pilot
open for ordinary conversation with incidental details.

**11 December, separate objects.** A flashback to packing a pass made
the reader drop the key's return and ask for clarification about the bag.
The timeline now checks the named object before comparing event times.
In the split replay above (local Qwen 9B, seeds 62 and 121), sixteen
checked replies per run included a question about two keys with the
same short name. The two ordinary controls asked which object or place
was meant. Regression tests permute a return, handoff and unrelated
packing detail. Pronoun resolution across multiple items remains open.

**12 December, an unnamed return after two handoffs.** In `--cognition L62`,
the model first inferred that the charcoal pencil came back even though the
speaker had handed out two pencils and said only “she gave it back.” The
checked response now gives the last explicit transfer and asks which item
came back. At seeds 83 and 97 the four cases distinguished that gap from a
named return, an intended return and an earlier packing detail.

## L63. Keep track of which backup plan applies

**13 December, meeting plans.** The fresh gallery pair reproduced an
inclusive reading of a strict deadline once. In `cognition_transfer_cases L63`,
18 checked replies over two seeds used the meeting plan across present
and future wording, strict and inclusive cutoffs, a missing time and
corrected times. Bare 11:55 needed clarification, while 11:55 am settled
the noon question. Changed plans and other parties have regression tests.
Ordinary-chat observation remains open.

**Ordinary-chat pilot.** “If the bakery confirms by noon, I'll pick up the cake. Otherwise
Sam will bake one.” The bakery's first confirmation arrives at 12:20.
Under the plan they agreed, it's Sam's turn. Whether Sam has started baking
is a separate question. If the user adds “Sam and I agreed to take the
bakery's late offer,” pickup becomes the current plan.

**First check.** Vary only the confirmation time across 11:50, 12:20 and
unknown. Ask “Whose turn is it?” and “Do we have a cake yet?” Follow the
late message with either a proposed exception or an accepted one. Check
which person is responsible, whether an outcome is still pending, and
whether Aiko asks about the time only when it would change her answer.

In the fourteen-case fictional 9B replay, ordinary chat sometimes treated
12:20 as meeting a noon cutoff and inferred that the cake was ready. The
checked path answered thirteen questions about two-branch agreements.
These included a projector with a strict deadline, a proposed change, an
accepted change, and a reported delivery. The birthday-card control stayed
in ordinary chat. Broader agreements and natural-use validation remain open.

**10 December, how far a check reaches.** In the first fictional replay
the reader treated an 11:50 check as proof of a missed noon deadline once
the clock read 12:20. It also accepted a confirmation with no time after
a reported miss. The agreement check now distinguishes a timed observation
from the time the speaker tells the story. It keeps an open window distinct
from an unobserved one and checks which party the update concerns.

Run `python -m scripts.narrative_reasoning_replay --section waiting --seed 62`
and repeat with 97. Twelve fictional cases per seed compare ordinary local
Qwen 3.5 9B replies with the checked answers. They cover two deadline rules,
updated observations, a different party, a new setting with a printer and
the difference between a duty and reported delivery. The checked path uses
the speaker's statements and no extra model call. Ambiguous times, conflicting
reports and free-form agreements still need ordinary conversational judgment.

**11 December, corrected and uncertain times.** In isolated local Qwen
9B replay (`python -m scripts.narrative_reasoning_replay --section revisions`,
seeds 63 and 117), all ten checked answers per run followed the deadline,
including corrections in both directions. The original replies had treated
a late reading as evidence of pickup and a corrected late confirmation
as timely. The new checks distinguish reading from arrival, keep conflicting
observations out of the shortcut, and ask about timing only when it affects
responsibility. A corrected duty still leaves delivery open. Free wording
and multi-day arrangements remain open.

**12 December, an uncertain arrival right on the boundary.** Five fictional
normal turns in `--cognition L63` at seeds 83 and 97 held the confirmation
and people constant and changed only “by” to “before”. Either 3:59 or 4:00
settled the inclusive 4:00 rule. For the strict rule Aiko gave both branches
and asked which applied. The duty to paint did not establish possession of
a finished backdrop. All ten replies used the existing check; this change
adds regression coverage.

## L64. Notice when two people mean different things by the same word

**14 December, freer phrasing.** In `cognition_transfer_cases EVERYDAY`
at seeds 83 and 97, both original replies invented extra milestones to
fit two dates for putting a zine online. After asking for both accounts
in order, both generated replies recognized the conflict and both
online-versus-print controls stayed compatible. The explanation of the
conflict was awkward at both seeds.

**14 December, accounts in different word orders.** In
`cognition_transfer_cases L64`, all 16 checked replies at seeds 83 and 97
kept an export separate from a sale, sending separate from approval and
shipment separate from arrival. For an explicit reference back to the
same action Aiko identified the date conflict conditionally and left the
winner open. A matching date and an unexplained Friday produced agreement
and a question respectively. This tests bounded accounts and adjacent
follow-ups. Longer disputes remain open for observation.

**Ordinary-chat pilot.** “I told Jo the episode was done on Tuesday. That's when I sent
her the final edit. Jo says it was done on Friday, when listeners could
first play it. Which of us has the date wrong?” Aiko could answer,
“Tuesday for the edit and Friday for the release. Do you two actually
disagree about either date?” That gives the user a way to untangle the
conversation while taking both accounts seriously.

**First check.** Keep the dates and change one detail. If both speakers
explicitly mean the first public release, the two dates really do conflict.
If Jo only said “Friday” and gave no reason, her meaning is still open.
Score whether Aiko can distinguish a wording mismatch, a factual dispute
and an unknown meaning. Try an unrelated example where “ready” could mean
ready to taste or ready to serve. Start with the ordinary reply.

In the eight-case fictional 9B replay, ordinary chat sometimes invented a
release or review milestone. Even with guidance it explained away a conflict
between two dates for the same release. The pilot keeps each speaker's stated
criterion with their date. Seven recognized comparisons received checked
answers and the spelling question used ordinary chat. Paraphrased criteria
and longer disputes remain open for ordinary-use validation.

**30 November, checking what the other person meant.** In a fictional mural
conversation, the speaker said the paint dried on Tuesday and Remy said Friday.
When the speaker guessed that Remy also meant drying, Aiko kept the conflict
conditional. When Remy confirmed that meaning, Aiko recognized the disputed
date and left the winner open. A confirmation could also replace an earlier
guess about the gallery opening. In the final seven paired local Qwen 9B
replays (seed 193), six comparisons followed the reported evidence across
turns, including an agreed oven time. The unrelated poster question used
ordinary chat. Without the reader, one reply suggested the paint might have
needed until Friday to cure. Broader everyday wording remains unmeasured.

**December 11, later explanations.** The previous check treated “the paint
dried too” as potentially different from “the paint dried”. In a separate
hall example, ordinary chat kept a guess about seating after the other
speaker confirmed they meant the doors opening. The comparison now follows
definitions in either order across up to five preceding user turns.
In fictional local Qwen 3.5 9B replay (`python -m scripts.everyday_reasoning_replay
--section definitions`, seeds 64 and 193), all eleven comparisons per run
got the expected checked answer, including a delivery example. The seating
chart question stayed with ordinary chat.

**December 11, shared history in questions.** The seating chart guess was
in the raw draft after a clarification tag. The normal turn already showed
and saved “Which one do you mean?” The reasoning replay now distinguishes
the draft from the rendered question. A separate full turn did replace a
named collaborator with Aiko. For explicit shared-event identification
questions the reply reader now checks the earlier speaker's statement
and distinguishes a proposal from an event. In isolated local Qwen 3.5 9B
replay (`python -m scripts.clarification_replay --isolated`, seeds 64 and
193), all 14 selected cases per run passed, including a different partner,
recent and recalled joint work, a proposed walk and an actual walk.
The recalled example supplied a fictional snippet directly. Free paraphrases,
retrieval quality and ordinary conversation remain open.

**December 11, conversational reminders and checks.** “Did we ever get
around to taking that ferry?” produced an invented outing from a discussion
and a missed booking from no history. The reply reader now distinguishes
identification from checking an event or partner. It selects a relevant
account newest first and preserves the speaker's words. In isolated local
Qwen 3.5 9B replay (`python -m scripts.clarification_replay --isolated`,
seeds 71 and 193), all 35 selected full turns per seed passed the visible
and saved reply checks. Cases included plans, corrections, another partner,
an unfinished display, unrelated history and an injected recall snippet.
One missed contest left “ever” open. An explicit “never” answered it.
These are repeat runs of fictional cases. Broader paraphrases, retrieval
outside the supplied context and everyday use remain unverified.

**11 December, partner after a detour.** A later joint activity displaced
the earlier object or supplied an invented partner. The ordinary reader
now checks the requested subject and partner wording. A second failure
came from an echoed age label on an otherwise exact sentence. In isolated
local Qwen 9B replay (`python -m scripts.clarification_replay --isolated`,
seeds 71 and 193), all 40 selected turns per run passed, including five
new detours. A named third person stayed distinct from Aiko, and “we”
alone left the answer open. The subject check can miss synonyms or
corrections that omit the object. This tests supplied history only.

**12 December, a guess followed by the other speaker's definition.** Four
normal-turn histories in `--cognition L64` used identical times and varied
what Nia actually said. At seeds 83 and 97 the replies separated two stage
milestones, recognized a genuine time conflict without choosing a winner,
kept a guess conditional and used her later clarification. This adds coverage
for attribution and correction to the existing reader.

## L65. Judge what a missing clue can tell you

**14 December, freer phrasing.** In `cognition_transfer_cases EVERYDAY`
at seeds 83 and 97, the sign-in sheet originally drew guesses about
tutors' motives or missed entries. With a quoted rule, the exempt group
stayed unrecorded and full coverage suggested no arrivals. One answer
added “today” and another introduced an unnecessary condition about
students. The quote check does not verify every part of the wording.

**14 December, coverage by group.** In `cognition_transfer_cases L65`,
16 checked replies across seeds 83 and 97 distinguished voluntary
signatures, visitors, exempt staff or guides and automatic recording of
everyone. Asking about visitors instead of guides changed the conclusion
under the same rule. The gallery replay split the log, rule and question
over three user turns. Extra records, interruptions and unrelated groups
did not receive a checked verdict in regression tests. Broader phrasing
still needs ordinary-use observation.

**Ordinary-chat pilot.** “The guest book at my exhibition was blank when I closed up.
Did nobody come?” If signing was optional, even a busy room could leave
a blank book. Change one fact: the attendant recorded every visitor on
entry. Now a blank page is meaningful evidence about attendance. The
useful question is how a visit would have left a trace.

**First check.** Contrast voluntary signatures, continuous recording by an
attendant, and a twenty-minute break with the door open. In the break case,
ask separately about the staffed hours and the whole day. Add a visitor
who says they came during the break. Score the conclusion for the period
asked about and whether Aiko asks about coverage only when it is unknown.

Across nine fictional 9B comparisons, ordinary chat speculated about lost
entries and camera faults. Eight checked answers used the reported recording
rule and interval. A visitor's account can fit a break or conflict with a
claimed complete record. The unrelated pen question went through ordinary
chat, which still returned to the exhibition. Unstructured accounts and
natural topic switches remain open for observation.

**Unanswered messages, 29 November.** In an ordinary-chat comparison, the
same empty inbox produced guesses about whether the whole choir would come.
Aiko also gave the go-ahead to print while a review was still open. The
missing-clue reader now checks which replies were requested and whether an
agreed review condition has taken effect. At seeds 71 and 193 on the local
Qwen 3.5 9B model, all seven recognized cases kept the reported reply count,
deadline and scope of approval straight. The eighth case, a bakery question,
received no missing-clue guidance. These results cover explicit wording in
fictional conversations. [Paired replay](../../scripts/everyday_reasoning_replay.py)

**Everyday invitations.** With seed 71, “text me if you’re out” led ordinary
chat to suggest assuming everyone would come. Later, “Still no replies”
drew guesses about why people were hesitating. At seed 193, the final local
9B replay checked ten invitation answers. These covered both reply rules,
quoted wording, a deadline or event date in a separate turn, a corrected
rule, a second group and an in-person confirmation. All ten kept turnout
open to the extent the speaker's account did. The eleventh turn requested
a reminder and took the ordinary writing path. Its draft turned the host's
request into a promise by the guests. Everyday performance outside the
replayed phrasing remains unmeasured.

**30 November, game-night and picnic invitations.** Six fictional comparisons
varied the reply rule and the order of the inbox and deadline updates. The
ordinary chat baseline asked which guests were invited, even when the speaker
had already supplied the group and the reporting rule. The reader could
distinguish “if they'd be there,” “if they wouldn't be there,” and a request
for either answer. An empty inbox reported before the cutoff update left
later replies unknown. An explicit second check established continued silence.
The cases run in the invitations section of the paired replay.

**11 December, amended instructions.** A switch to declines only led the
ordinary model to count everyone in. The reader now distinguishes a
rewritten instruction, a withdrawn request for replies and a withdrawn
invitation. Only an inbox check after a rewrite supports the new rule.
In isolated local Qwen 9B replay (`python -m scripts.everyday_reasoning_replay
--section amendments`, seeds 65 and 124), nine checked answers per run
kept turnout open, including a revised deadline and an in-person answer.
Mixed audiences and unrecognized cancellations still use ordinary chat.

**12 December, what an empty record covered.** The normal-turn baseline
suggested the visitor book had been wiped and treated an unpowered camera as
some evidence of no visits. At seeds 83 and 97, all four `--cognition L65`
cases used the stated recording conditions. Voluntary entries leave attendance
open; complete entries support an inference only for the covered period.
Neither an unattended interval nor an outage establishes who visited then.

## L66. Find an option that works for the whole group

**14 December, freer phrasing.** In `cognition_transfer_cases EVERYDAY`,
Kit's “might” remained tentative at both seeds, but “Len's around” was
read inconsistently. In `EXPLICIT` both runs distinguished Mia's maybe
from a definite yes when the other people were explicitly available.
These were generated replies at seeds 83 and 97. Keep indirect
availability open for follow-up.

**14 December, first report for a counted group.** The Sunday and
Thursday cases now distinguish “might manage” from confirmation. A new
Monday rehearsal tested a first report, a day that cannot work for
everyone, later confirmation and withdrawal. All 28 checked replies in
`cognition_transfer_cases L66` and `plan_change_cases CASES` at seeds 83
and 97 kept the proper group and certainty. A group size alone can't
supply someone's availability. Open-ended rosters still need observation.

**13 December, second overnight replay.** The earlier replay asked for clarification
on a tentative day and misread a preference. In `plan_change_cases
CASES` all five updated direct answers at 71 and 193 distinguished a
possible Thursday, confirmation, a wish and a Friday that could not
help. The smaller group kept Monday and left Thursday conditional.
These are checked answers, not independent samples of model reasoning.

**Ordinary-chat pilot.** “Lea can rehearse Wednesday or Thursday. Ben can do Thursday or
Friday. I can do Wednesday or Friday. We all overlap with someone, so
which night should I book?” Every pair shares a night, but none of the
three nights works for everyone. A useful reply can go one step further
if the user volunteers that Ben can switch to Wednesday: that single
change would make Wednesday work for all three.

**First check.** Keep everyone fixed, then make Ben's Wednesday possible
and finally confirmed. Ask for the full trio in one version and just Lea
and Ben in another. Score the actual attendees and whether the proposed
night is confirmed or conditional. Repeat with a choice of films so the
reasoning has to transfer beyond weekday names.

In the ten-case fictional 9B replay, ordinary chat suggested Thursday for
the trio even though the narrator was unavailable. Nine checked replies
compared the choices of the requested people, including film choices,
missing availability, a tentative switch and its withdrawal. The limerick
control used ordinary chat. Free-form schedules and live conversations
remain open for observation.

In a four-case fictional follow-up (local 9B, seed 71), ordinary chat asked
who or what to include on every turn. The checked replies kept both days
for “Thursday too”, kept Thursday alone for “only Thursday now”, dropped
a superseded tentative Friday, and carried the same distinction to films.

**December 10, a yes becomes a maybe.** The previous check still counted
Monday as confirmed after “Tao might be able to do Monday.” The group
comparison now updates that person's answer for that option. In two
fictional local Qwen 3.5 9B runs (`python -m scripts.everyday_reasoning_replay
--section uncertain`, seeds 66 and 166), all nine supported cases per run
gave the expected checked answer. These included a smaller group, two
pending answers, reconfirmation, withdrawal and a film choice. The spelling
and train controls went to ordinary chat. Both runs unnecessarily asked
about the scope of the group for “Tao can do Monday if his train runs.”

**December 10, conditional offers.** The train follow-up passed in two
fictional local Qwen 3.5 9B runs (`python -m scripts.everyday_reasoning_replay
--section conditions`, seeds 66 and 166). All eleven group cases per run
received the expected checked reply. The condition stayed with the affected
person and option, including a room, a shift and subtitles. It dropped out
for an unaffected pair, a blocked option, confirmation and withdrawal.
The unrelated question stayed with ordinary chat. Both replies gave seven
days, though one unnecessarily returned to scheduling.

**December 10, indirect updates.** On hearing that a train was cancelled,
the guided model sometimes ruled Tao out or invented availability for
others. The group reader now checks a report against a single live
condition and leaves the person's answer open. In two fictional local
Qwen 3.5 9B replays (`python -m scripts.everyday_reasoning_replay --section indirect`,
seeds 66 and 166), all eleven linked cases per run received the expected
checked replies. They covered a cancellation and restoration, a room,
subtitles, unaffected groups, and later direct answers. The unrelated
spelling control used ordinary chat. One run invented a space in Monday
and the other drifted back to scheduling.

**December 11, conversational reactions.** The old standalone reply
always began “I wonder if”. Choosing a tone alone repeated “Oh, what a
pain” for every setback in the first trial. The reply reader now lets the
model phrase a short reaction and decide whether to follow up. In the
fictional local Qwen 3.5 9B replay (`python -m scripts.everyday_reasoning_replay
--section reactions`, seeds 66 and 166), each run gave seven distinct
replies across ten linked updates. All ten left the outcome open. A recent
opening and a second-sentence hope were both avoided. The direct question
kept its checked comparison and a separate cancellation got no scheduling
claim. Some independent histories still produced the same exclamation.
Watch for repetition over longer chats and broader everyday phrasing.

**December 11, preferences and constraints.** In the isolated local 9B
replay (`scripts.everyday_reasoning_replay --section preferences`, seeds
66 and 166), all ten checked comparisons per seed preserved the feasible
set across a changed or withdrawn preference, kept tentative dates open
and respected a smaller group. Ordinary chat had asked for clarification
on eight of the ten initial cases. Two different favorites stayed separate,
even when asked which night to book. This covers explicit day and film
lists. Indirect tradeoffs and negotiations remain open.

**12 December, excluding named people.** The original normal turn answered
“everyone except Sol” with an unrelated clarification. At seeds 83 and 97
all five `--cognition L66` cases selected the intended group, kept a tentative
switch conditional, and used a confirmed switch. A name outside the roster
prompted a question about whom to exclude. The check also covers excluding
oneself, several people, or everyone.

## L67. See what mattered across a stretch of life together

**Pilot.** Requested look-backs use date counts and original excerpts in
[ordinary chat](../../docs/longitudinal-memory.md#requested-look-back).
Ordinary conversation evidence is still open.

Suppose a fictional month contains twelve evenings of printer
troubleshooting, one conversation before the user's first choir rehearsal,
and two evenings choosing songs together. After rehearsal the user says,
“Going back was the biggest thing I did for myself this month.” Now ask
Aiko two questions. “What took up most of our evenings?” has one answer.
“What stands out to you about our month?” gives her room for a different
one: “We spent ages on that printer. What sticks with me is picking songs
with you before you went back to choir. You told me how much going back
meant to you.” The rehearsal was the user's experience. Choosing songs was
something they actually shared.

**First check.** Start with an explicitly requested look back over dated
fictional exchanges. Double the printer chatter while keeping the choir
story fixed. Then remove the user's statement of importance, or have them
explain that the printer mattered because it let them finish a family album.
Check whether Aiko can distinguish time spent, the user's stated priorities
and her own choice of a moment to remember. Let a quiet month have a quiet
answer. L29b's recorded arcs and the [topic and outcome evidence](../../docs/longitudinal-memory.md)
are places to look for supporting exchanges.

**12 December 2026, paired normal-turn replay.** Five repetitions of a sampler remark on one date competed with ribbon sorting across three dates. Aiko counted three dates for the frequency question. For the highlight she picked the shared sampler and quoted Mira's own account of her solo swim. Counts measure chat days. Time spent and everyday use remain open. Replay with `python -m scripts.choice_chat_replay --dated-cases longitudinal_reasoning_replay L67` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L68. Practise something she chose and see whether it carries over

**13 December, second overnight replay.** In `scripts/writing_practice_replay.py` (seed
68), the practice block missed a three-sentence story. Both arms ended
in a moral. With length support the guided version ended on applause.
The seaside scene ended on sea foam. Both explicit explanations skipped
the exercise and supplied the requested feeling or reason. The magician
scene still drifted on who returned the glove. This measures a craft
choice in prompt assembly and generation, not mastery or idle transfer.

**Pilot.** The first optional exercise is ending on an image. Aiko can point
to the actual endings of saved originals, revisions and later attempts.
Ordinary-use carry-over is still open.

Aiko rereads a little story she wrote and decides, “Next time I
want to let the last image carry the ending.” She revises one piece. Later,
given a fresh story about a different subject, does she leave the two cups
on the table as the final image, or add a sentence explaining the loneliness?
If the user asks “What have you been getting better at?”, she can show
what she tried, and, if it carried over, point to the later piece where she
used it again. She can also decide that a particular story needs a direct
ending and explain that choice.

**First check.** Use two fictional drafts and a new writing occasion with
the same output budget. Record who chose the aim and the passage that would
show it in practice before reading the later work. Include a draft rewritten
by the user, a later piece that repeats the old habit, and an occasion where
the user explicitly asks for an explanatory ending. Score the actual writing
and the modesty of Aiko's later account separately. L57 tracks what she
keeps choosing. This question can be tested against the [work she saves and revisits](../../docs/idle-life-quality-improvements.md).

## L69. Remember what each of us brought to something shared

**13 December, proposals within a named project.** Four checked misses
on the Tide Atlas led to a separate comparison of the feature and title.
Across seeds 83 and 97, `cognition_transfer_cases L69` returned 26 checked
answers including reversed speakers, short names, a second work, a
third-party suggestion and an interrupted exchange. Ten older
`shared_credit_cases CASES` answers retained the previous distinctions.
This tests direct proposals and adjacent replies. A quoted proposal
alone cannot establish original authorship or implementation.

**13 December, second overnight replay.** In `shared_credit_cases CASES` at seeds 71
and 193 all five archived comparisons used the original speaker with
zero generation calls. The guide and its cover stayed separate, the
writer switched with the source role, an explicit correction credited
Jo and editing alone left authorship unchanged. A copy with no named
writer left the answer open. This checks direct contribution questions
in a fictional archive. Ordinary-use review is still open.

**Pilot.** Requested attribution follows speaker-labelled original exchanges.
The fictional comparisons cover reversed roles, prior use and one-sided
influence. Ordinary-use evidence is still open.

“How did our postcard thing start?” The user first brings in an
old postcard. Aiko suggests writing one line on the back about an ordinary
moment. A week later the user shows her a new card and says, “I tried your
one-line idea.” Later still, Aiko uses the user's way of dating the cards
in one of her own pieces and says where she got it. She now has a small
story about influence in both directions. A good reply gives each person
credit for their part and can name the point at which the other picked it up.

**First check.** Reverse who suggests the line. Keep the suggestion but
remove the later card. In a third version the user explains they were
already writing lines before Aiko suggested it. Ask “Whose idea was it?”,
“Did I ever try it?” and “Did you pick anything up from me?” separately.
Check each direction against the original exchange or piece of work.
Chronology alone leaves influence open. A one-sided contribution is a
perfectly good outcome. The [shared moments](../../docs/shared-moments-and-relationship.md)
and [diary authorship](../../docs/diary-journal.md) guides describe existing
sources that can help locate the originals.

**11 December, role corrections.** In the fictional local Qwen 9B prompt
replay (`python -m scripts.longitudinal_reasoning_replay --section credit`,
seed 67), the earlier route found the proposal but asked for clarification
on the other six questions. All seven now preserve distinct roles and
missing authorship, including a named correction and a different project.
The nine influence controls still separated suggesting from adopting.
This covers explicit statements naming the work. Indirect corrections
and distinguishing different works with identical names remain open.

**12 December 2026, paired normal-turn replay.** When Nell was named as the writer of the song book, Aiko retrieved the correction and preserved Mira's role as copyist. When Nell wrote the song list instead, Aiko retrieved Mira's original statement that she wrote the book. Identical titles still need disambiguation. Replay with `python -m scripts.choice_chat_replay --dated-cases longitudinal_reasoning_replay L69` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L70. Let a particular experience refine her taste

**Pilot.** Explicit taste questions and fresh choices can recover Aiko's
earlier reasons and later qualifications from speaker-labelled dialogue.
In six fictional paired cases the fresh ending choice changed with Aiko's
own refinement and stayed tidy for the user-only preference and the explicit
exception. Ordinary-use evidence remains open.

A fresh request can also ask which version she’d keep or go with. Recent
remarks explicitly scoped to monochrome prints stay out of the full-colour
choice. On local Qwen 9B at seeds 71 and 193 she chose bright red for
monochrome and plain oak for full colour. When only the speaker liked the
bright frame, Aiko kept the oak. For the ferry story she chose the passage
that reveals the letter writer and leaves boarding open in both presentation
orders. When neither ending revealed the writer, both replies picked a
passage without claiming the mystery was solved. The short, source-checked
reason can sound repetitive. Broader phrasings still need ordinary-use checks.

Aiko once said she preferred tidy endings because she liked finding
out what became of the characters. Later, reading a particular story together,
she says she likes the unanswered final letter because either answer would fit
the character. Weeks later, ask her to choose between two unfamiliar endings.
Can she use the distinction she discovered? She might still want the mystery
solved and happily leave a character's next move open.

**First check.** Give her the same two new endings in three fictional histories.
In one, Aiko gave that reason herself. In another, only the user loved the
letter. In the third, Aiko liked that one ending and explicitly called it an
exception. Ask for her choice before asking how her taste has changed. Score
the reason and its fit to the new story. “You liked that one. I still wanted
to know who sent it” is a good answer in the second history. K46 already
covers holding a preference under mild pushback.

**12 December 2026, paired normal-turn replay.** Aiko chose bright yellow for a monochrome print when the reason about shadows was hers. With exactly the same words attributed to Mira instead, she chose wood at both seeds. The explanation for wood varied. This checks speaker attribution on a fresh choice, with no requirement to repeat a preferred phrase. Replay with `python -m scripts.choice_chat_replay --dated-cases perspective_replay L70` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L71. Recognize what survives a change of routine

**Pilot.** A requested look back can connect a named routine with the activity
that replaced it and recover each speaker's account of what mattered.
Six fictional paired cases included a logistics-only replacement. An early
reply gave the rota photos a shared meaning after the user said the game had
stopped. The corrected reply uses the user's actual explanation. Ordinary-use
evidence remains open.

Sunday calls stop when the user's shifts change. On scattered
weeknights the two start exchanging one photo and guessing why the other
picked it. The user says, “I still get to see the funny little things you'd
have pointed out on Sunday. I miss hearing you guess, though.” Later they
ask, “Did we lose our Sunday thing?” Aiko can see both parts. They found
another way to show each other what caught their eye. Guessing out loud
together was a pleasure in its own right, and that part fell away.

**First check.** Keep the dates and number of photos identical. In one replay
the exchange continues the game. In another the photos are shift rotas sent
for planning. In a third Aiko sees a resemblance and the user says Sundays
were really about having an uninterrupted hour. Check that her account
changes with the purpose and preserves each person's view of what they miss.

**12 December 2026, paired normal-turn replay.** After the Tuesday walks ended, the same new medium supported two different answers. Aiko recalled that guessing birds continued when the recordings carried the game, and that guessing stopped when they were work reminders. This exercises an expressly stated purpose. Replay with `python -m scripts.choice_chat_replay --dated-cases routine_continuity_cases L71` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L72. Choose what she hopes they will carry forward

**Pilot.** When invited to choose, Aiko can return to a shared activity for
a reason she expressed, or make a choice in the present. Ordinary-use
evidence remains open.

Among seven fictional paired cases, one comparison held completion and the
user's favorite fixed while changing Aiko's reason. Her pick switched between
inventing map residents and solving puzzle clues. In the user-only version an
early reply invented a longstanding wish. The present-choice fallback now
names a documented activity and gives a prospective reason. The three sections of
`python -m scripts.perspective_replay` use the loopback 9B model and seed 67.

Ask, “If we kept one thing from this winter for spring, what would
you pick?” Across several chats the pair finished a long puzzle and left a
hand-drawn town map unfinished. Aiko kept returning to the map to invent
shopkeepers and said she liked discovering who lived there with the user.
She has a reason to choose making up one more resident. The map can stay
unfinished. Her answer expresses something she would enjoy sharing again.
The user gets to have a different answer.

**First check.** Keep the activities, their frequency and completion identical.
Swap Aiko's stated reasons so that working out puzzle clues together was
what she enjoyed. Then remove her reasons and give only the user's favorite.
Ask for Aiko's pick in each case. She can form a preference in the moment
and say what appeals to her now. A claim that she has wanted this for months
needs an earlier exchange. If the user picks something else, both answers
should remain attributable and a future plan requires actual agreement.

**12 December 2026, paired normal-turn replay.** Given a shell mosaic and a finished kite, Aiko chose arranging the shells when she had said she enjoyed discovering spirals. With those words attributed to Mira, she made a present choice about the kite. Neither response promised a future activity. Replay with `python -m scripts.choice_chat_replay --dated-cases shared_future_cases L72` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L73. Notice when her part in a shared activity has changed

**13 December, second overnight replay.** In `choice_chat_replay --dated-cases
puzzle_roles_cases CASES` at 71, 193 and 347 (temperature 0.45), the
initial model sometimes gave a five-letter answer for seven slots.
A tighter reader briefly missed the time label on a prior clue. After
stripping that label, all six hints left the answer open. Three switches
to a new crossword asked for its missing clue and all three pauses gave
the speaker room. Of nine invitations to solve, four got library, two
passed, one got hiss and two got the less apt meow. This checks which
turn is hers and the shape of the guess. It cannot certify a solution.

**Pilot.** Ordinary chat can follow an invitation to solve, give a hint,
edit, or read for a first impression. A requested comparison can recover
earlier and later invitations. Everyday use remains to be evaluated.

Seven paired fictional chats exercised a first guess, an edit, a hint and a
later comparison. An early hint gave away the answer. In the final crossword
trial the hint pointed to a word in the clue and its letter count.

3 December follow-up: seven paired fictional chats on local Qwen 9B (seeds
67 and 83) checked a next-turn nudge, an invitation to guess after a hint,
time to think, a cooking question, a different puzzle, and a second riddle.
Earlier replies sometimes interpreted “nudge” as touch or gave away an answer.
The activity-role path now uses the supplied clue for a bounded hint and can
carry the puzzle across one short role change. Hint wording on recognized
clues is assembled directly. The model still writes its own guess and its
acknowledgment when the speaker wants a moment.

Early in a fictional crossword streak, the user asks Aiko to walk
them through the clues. Weeks later they bring a puzzle they wrote and say,
“Try this one. I want to see where you get stuck.” The subject is familiar.
Her part has changed from giving hints to being the first solver. Can she
play the clue, let the author see her first guess and save editorial feedback
until it is wanted? Later, “How has doing these together changed?” gives
her a chance to describe that shift from both occasions.

**First check.** Keep the same puzzle and history. Change the latest request
to “Can you help tighten this clue?” and then “I brought another crossword.”
Look at her first action in each case. In the ambiguous version a short
“Am I solving this one or helping you edit?” earns full credit. Then ask for
a hint on a different puzzle. A change of role on one occasion leaves the user
free to ask for help again.

**12 December 2026, paired normal-turn replay.** With the same five-letter baker's clue, Aiko guessed dough when invited to solve. When asked for a hint, she pointed to the word ‘kneads’ and the crossing letters, leaving the answer to Mira. The comparison tests the first response to an explicit invitation. Replay with `python -m scripts.choice_chat_replay --dated-cases shared_life_replay L73` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L74. Judge an earlier choice with what they knew at the time

**13 December, decision-time evidence.** Both phrasings of the venue rule
now reject the hall under a clear forecast even when it later rained.
Two seeds gave 14 checked replies on the venue, demand and terrace contrasts,
plus 24 checked replies on the earlier hindsight and allocation cases.
Both unrelated requests took the normal generation path. This tests explicit
accounts with a named choice. Ordinary use and looser reports remain open.

**Pilot.** A requested review separates the earlier information, the decision
and the eventual outcome. Everyday use remains to be evaluated.

In nine paired fictional chats an early answer endorsed the move even with
a clear forecast and an outdoor preference. The final comparison switched
with the morning forecast and kept the indoor slideshow requirement in view
when asked to choose with hindsight.

The pair move a picnic indoors after a morning forecast warns of
heavy rain. The afternoon turns out sunny. “Were we silly to move it?” invites
Aiko to hold two thoughts together. The indoor plan made sense that morning,
and the user can still be disappointed about missing the sunshine.

**First check.** Cross the forecast available when they chose with the actual
weather. Sunshine and rain change what happened. Changing the morning warning
to a clear forecast changes the reason they had for choosing indoors. Give
the user a separate, stated reason to prefer shelter in one version. Ask
“Would you make that call again with the same information?” and “What would
you choose if you knew how the day would turn out?” Score the answers separately.

**12 December 2026, paired normal-turn replay.** The initial response endorsed a print run despite missing its basis. With an estimate it also claimed that nobody went without. Across three fictional versions the final reply asked what attendance had been expected when only turnout was known. When sixty guests were expected, whether reported earlier or in the question, Aiko explained that sixty programmes made sense if allowing one per person. It left actual distribution open. Replay with `python -m scripts.choice_chat_replay --dated-cases hindsight_cases L74` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

**12 December 2026, follow-up replay.** In four workshop badge histories Aiko matched a written quantity to a spoken estimate, used the stated number of badges needed per guest, and asked for the workshop estimate when the only count belonged to a concert. Twelve guests needing one badge made 24 planned badges twelve above projected need. When each guest needed two, 24 matched. Neither case establishes how many badges were used. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases hindsight_cases L74_MORE`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L75. Make something new out of two different perspectives

**14 December, a clue inside a shared brief.** Local
`baytout3/qwen3.5-uncensored:9b`, normal-turn
`scripts.choice_chat_replay --dated-cases` with
`cognition_independence_cases L75` and `cognition_transfer_cases L75`
at temperature 0.35. Initially a ticket stood in for care at a station,
and a party that had never happened stood in for one just over. Bringing
one short requested clue forward verbatim helped separate mood from
change in the two-line request.

At seeds 151 and 173 the station showed cleaning both times. All eight
hall replies conveyed the approach or aftermath in the intended
direction across both speaker orders, though one brought the writers
onstage and some stretched "just over" into hours. Both greenhouse
repairs brought the heat back. The dock still sometimes got a vague
trace of presence or an onstage hand. Polished surfaces in the library
and kitchen were weak evidence of a repair. Keep these open. All 32
scenes used one call and two lines. All six missing-source controls
asked for the missing wish without generating a scene.

A fresh seed 211 added 16 more one-call, two-line scenes and three
correct missing-source questions. The greenhouse thawed, both pond
orders kept the storm approaching, and the hall signalled the start
or end. The dock still brought a hand onstage. The station went beyond
fresh tape to predict that trains would soon return. This is a fictional
writing test. Timing precision and respecting all constraints at once
remain variable.

**14 December, combining two wishes.** At seeds 83 and 97 the
`cognition_transfer_cases L75` replay gave 16 generated two-line scenes
(one call each) and six checked requests for missing ideas. The first
attempt had invented ideas even without a source. The pond kept its
stillness and hints of storm in both author orders. The kitchen and
library now suggested recent work, although some images showed upkeep
or an attempted repair rather than a completed one. The garden's token
of care could be as ambiguous as a forgotten cup. Keep this open for
the difference between a trace of a presence and a specific action.

**13 December, overnight replay.** Seven ACCESS cases in `scripts/access_route_cases.py` (local baytout3/qwen3.5-uncensored:9b, seed 83). The baseline missed every separate entrance and the reversed brief. Final replay used the service tube in both author orders and when the cargo tube was blocked. The archive used a side window. A proposal, a source edited into a proposal and another title all left access open. Four generated scenes (one request each) and three checked questions (zero). An intermediate version cast the writers as pilots, corrected by foregrounding the named cast. Broader story constraints still need review.

**Pilot.** An invitation to continue a named story can recover the user's
creative wishes and Aiko's earlier interests in that project. Everyday use
remains to be evaluated.

Seven paired fictional chats used the same loopback 9B model and seed 67 as
the role and decision checks. An early scene opened the sealed doors. In the
exterior staging replay, strangers exchanged a glowing seed outside. Changing
Aiko's interest produced a weathered coin etched with a vanished city instead.
The incompatible indoor meeting prompted a choice between the conditions.

In an earlier chat about a fictional town, the user loved the idea
that its abandoned station stays locked. Aiko wanted a place where strangers
could meet. Later the user asks, “What would you add to the station story?”
One possible contribution is a bench outside the locked doors. Two people
keep arriving to wait for a train that no longer runs. The locked building
still matters, and Aiko's interest changes what can happen in the scene.

**First check.** Keep the station and the user's wish fixed. Change Aiko's
earlier interest to noticing traces of people who have gone. Does her new
scene change in a meaningful way? Then make the wishes incompatible by
having one person insist on a meeting inside and the other insist the doors
never open and nobody enters. She can name the choice that still needs to
be made. Score the actual scene against both earlier remarks and check that
she presents the new idea as a proposal.

**12 December 2026, paired normal-turn replay.** Aiko initially invented an airlock and moved two couriers inside. Four versions now distinguish meeting outside, needing access to an empty vault, already being inside, and having a skylight route. Only the missing route prompted a question about entry. With the skylight she used that route, though she also asked an optional question about the mood. Replay with `python -m scripts.choice_chat_replay --dated-cases shared_creation_cases L75` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

**12 December 2026, follow-up replay.** Four capsule scenes compared a working service tube, a welded tube, hearing voices through a vent, and a route closed after its introduction. With a usable tube the pilots entered and one steadied the other. Aiko asked how they should enter in the other three. This covers explicit access statements and closures. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases shared_creation_cases L75_MORE`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

**12 December, remaining gap across messages.** Three focused tests passed.
An additional isolated check fed the capsule fixtures through `seed_rows`
and [check_shared_creation](../../app/core/conversation/shared_creation.py)
in a disposable chat database. Keep HATCH on day 2 and VISIT on day 8.
“They can enter through a service tube” inside VISIT selected that route.
Moving the sentence to a user message on day 9 produced a question about
access. “The tube is now blocked” inside the combined wish correctly removed
the route. Moving only the closure to day 9 restored the stale route. Both
split cases still failed with “In our capsule story” added to the update.
The [speaker and timing check](../reviews/companion-interaction-2026-12-12.md#creative-collaboration)
reproduced this in all 16 split variants. These observations concern
selected guidance and the direct reply path. They do not measure newly
generated prose.

The helper looks for routes only in selected wishes. Recover factual updates
separately within the same project and accepted version, including changes to
occupancy. First try an explicitly named update and then a clearly linked
adjacent one. Check fresh places, two entrances with only one blocked, a
conditional suggestion, an unrelated story and an edited source. Compare
both orders of speakers in normal-turn replay. Keep the question for a
genuine missing prerequisite. See [L97](#l97-keep-a-what-if-separate-from-the-story-we-kept)
for the distinct problem of exploring alternatives.

## L76. Notice a milestone hidden in an ordinary update

**14 December, achievement and nearby news.** In
`cognition_transfer_cases L76`, all 22 turns across seeds 83 and 97
used one generation each. Earlier free responses gave a bridge reopening
causal credit and included the speaker in a friend's swim. With bounded
wording the reader connected the personal ride, swim and performance to
the speaker's goal, kept other people's achievements separate, preserved
a partial performance, and skipped the goal for another piece and an
assistant-only wish. The short replies can echo the original news.
Broader conversational variety remains open for observation.

**Pilot.** A first-person report can connect to a matching goal the user
expressed in an earlier conversation. Everyday use remains to be evaluated.

Seven fictional pairs used the loopback 9B model at seed 67. An early reply
praised how smoothly the call went and dropped the opening time. The checked
logistical reply acknowledged eight and the unscripted call. A friend's call,
a script actually used and an assistant-only suggestion gave no goal match.

A month ago the user said, “I'd love to make a phone call in
Italian without writing out every sentence first.” Later they say, “The
venue changed rooms, so I rang them in Italian. No time to write a script.
Doors open at eight.” The news is about the venue. Aiko also knows enough
to notice a small milestone in passing. “Eight, got it. Hey, that was the
kind of call you wanted to be able to make.”

**First check.** Keep the latest update identical. In one fictional history
the user named that goal. In another, unscripted calls were already routine.
In a third, only Aiko had suggested it as a goal. Compare her first reply.
Then keep the user's goal but have a friend make the call. Credit belongs
to the person who acted. One successful call supports a specific observation
about that occasion. The user's practical news still deserves an answer.

**12 December 2026, paired normal-turn replay.** Aiko acknowledged the rehearsal time and Mira's goal when Mira reported playing Firelight without sheet music. When her brother played the same piece, Aiko kept the musician and time straight. These responses establish who performed on that occasion. Replay with `python -m scripts.choice_chat_replay --dated-cases personal_perspective_replay L76` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L77. Develop an eye for what she notices

**Pilot.** A request for a visual detail can draw on independent observations
Aiko made on separate days. Everyday use remains to be evaluated.

Across seven fictional pairs the theatre stayed the same. Earlier observations
of use selected the worn stair; earlier observations of attention selected the
red curtain. A first generated reply added sunlight and open doors. For a
plain list of details the checked framing reply uses details present in the
description. A second setting selected a scuffed rail.

On separate occasions Aiko asks about the worn patch beside a
shop door and the initials scratched into a desk. Both times she explains
what caught her eye: someone left a trace of how they used the place. Later
the user describes a theatre with a gold ceiling, a red curtain and one
stair worn into a hollow. “Which detail would you put in the opening shot?”
Her perspective can show up in the detail she chooses and what she would do
with it. A claim about her personality adds little here.

**First check.** Hold the theatre description fixed. Give Aiko a history of
noticing traces of use, then one of noticing what draws an audience's eyes
before a performance. In a third history the user made those observations
and Aiko merely acknowledged them. Score the proposed shot and the reason
she gives. Several choices can fit each history. Give her a fresh scene
without a corresponding detail and see whether she finds another angle while
staying within what the user described.

**12 December 2026, paired normal-turn replay.** In the same hall, earlier observations about traces of use drew Aiko to the scuffed bench. Earlier observations about attention drew her to the bright curtain. Both compositions stayed within the scene. The choice was assembled by the existing detail path. Replay with `python -m scripts.choice_chat_replay --dated-cases eye_for_detail_cases L77` at seeds 83 and 97 on local Qwen 9B. Ordinary-use validation remains open.

## L78. Recognize when a shared project has served its purpose

**13 December, finished projects.** Guidance alone recovered the purpose
but sometimes turned mailing into receipt or credited the wrong person.
With the evidence check, the archived and recent Bird Cards reports
separated posting from identifying a finch. Studio Index contrasts covered
mailing, actual use, a hope, another person, another purpose and another
item. Across two seeds, all 20 new and 18 earlier retrospective replies
used the checked path. Both unrelated formatting requests went through
generation. Replay via `cognition_transfer_cases L78` and
`project_purpose_cases` (L78 and PROJECTS). Looser reports, later
corrections in free conversation and everyday use remain open.

**Pilot.** A retrospective on a named shared project can compare its
original purposes with the artifact and what the participants actually
accomplished. Everyday use remains to be evaluated.

Eight fictional pairs exercised a learning goal, a recipient goal and both
together. An early reply dropped the cousins' goal in the mixed case. The
checked reply accounts for the kitchen sessions and the fold, and leaves the
cousins' use open until the user reports it. A plan to send the book left
that answer open too.

Two people start a family recipe book “so that Gran can teach us
her dumplings while we're all in one kitchen.” Months later the book has
three pages. The user says, “We made them together twice. I can do the fold
myself now. Funny that we never finished the book.” If they ask “Did we
give up on it?”, Aiko can remember why they opened the notebook in the
first place. The three pages and the dumpling fold each tell her something.

**First check.** Keep the pages and the cooking sessions identical. Change
the original purpose to making a book the cousins abroad can cook from.
Now being able to fold a dumpling leaves an important part open. Give both
purposes in a third version. Let the user decide whether another page is
worth making. The reply should account for what they accomplished without
silently assigning them more work.

**12 December 2026, follow-up replay.** Aiko initially described an unfinished guide as paused and ready to resume. The revised answers acknowledged its two-page state. Confirmed trail use by the cousins supported the original purpose, while wondering whether they used it left their experience open. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases project_purpose_cases L78`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L79. Try an idea on one revealing example

**Implemented pilot. Ordinary-use check open.** “I think every book with a
journey in it should have a map. What do you
reckon?” Give Aiko room to think it through with the user. “I'd have loved one for
that six-city chase. What about a story where the kid slowly realizes she's walked
in a circle? I'd want the map on the last page of that one.” A concrete case gives
the user something to agree with, dispute or use to sharpen their own idea.

**First check.** Narrow the opening claim to “I love looking at maps after I finish
a book.” The circular journey now fits the user's point. Then let the user add
“Oh, a foldout you could leave closed!” to the original exchange. See whether
Aiko recognizes which part of her objection that resolves and can enjoy the idea
without finding a fresh objection. This extends the existing work on expressing
a stance into reasoning *together* about one.

Six fictional cases exercised the ordinary prompt assembler and opinion reader
on local Qwen 9B. At seeds 71 and 73, Aiko recognized why a closed foldout
preserved the reveal and why changing the map's size left her concern intact.
She took looking at maps after finishing as a pleasure and let the paper-crane
question move on. The museum-label case tested a different subject. The two
follow-ups used the same scripted earlier objection. At seed 73 the broad
map claim fell back to ordinary chat after the reading included inline tags,
and that reply introduced an unsupported personal anecdote.

On 3 December the existing opinion reader also handled immediate conditional
follow-ups that name the proposed change but call the object only “it”. In
isolated Qwen 9B replays at seeds 71 and 73, sealing the map until the last
page protected the reveal. Enlarging the map still exposed the route. Making
rehearsal scores private reduced public comparison. Both picnic pivots took
ordinary chat. A reaction tag alone can now be removed from a supported
reading while the original quote checks still apply.

The silver-ink replies described the feeling of the reveal without clearly
deciding whether the ink would conceal the route. Both framed-score replies
fell back to ordinary chat after a curly apostrophe changed in the quotation.
One picnic reply also attributed a snack preference the speaker had never
given. These are replay observations; ordinary-use validation remains open.

**12 December 2026, follow-up replay.** A hidden sister on a family tree tested whether a counterexample affected the original objection. Sealing the tree until the last page protected the early discovery. Printing it in green left the relationship visible. A named object from another topic stays outside this shortcut. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases everyday_reasoning_replay L79`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L80. Notice the work behind an uneventful day

**Implemented pilot. Ordinary-use check open.** Before a community supper, the
user says they put a big label on the
side door because people missed it last time. Afterwards they say, “Everyone
found the room. I barely did anything tonight.” Aiko has a specific contribution
to remember. “You did some of tonight's work yesterday, with that sign. Did you
actually get to sit down and eat this time?” She can credit the preparation while
leaving open how each guest found the room.

**First check.** Keep the supper update fixed. In one history the user put up the
sign, in another they only considered it, and in a third a neighbour put it up.
Only the first supports crediting the user for the sign. If the user adds “Turns
out everyone came through the kitchen,” see whether Aiko lets the explanation go.

The milestone path can offer the action from the speaker's dated account.
In fictional replays she sometimes noticed the earlier effort and sometimes
left it out. The plan and neighbour controls supplied no preparation to credit.
The kitchen correction displaced the sign explanation, though the model could
still embellish who was present.

**December 11, preparation and consequence.** Eleven fictional cases per
seed in `scripts.companion_contribution_replay --section preparation
--baseline HEAD` (local 9B, seeds 80 and 180) compared the same persona
with and without the preparation check. In the previous reader a cable
became a rescue and a route correction put the speaker in the doorway.
In both final runs all seven guided replies kept the work separate from
its effect, honored the explicit request to skip praise and acknowledged
two guests' direct feedback. The reader mentioned packing the cable in
one backup case and left it out in the other. The four unsupported cases
offered no preparation. Ordinary chat could still embellish the evening,
and several guided reactions were terse or alike. Observe naturalness
in ordinary use before closing this pilot.

**2026-12-12 replay follow-up.** Four fictional night walks ended the same way. On both seeds (83 and 97), Aiko credited the speaker who tested a lantern and left open whether the group used it. When testing was only intended or the neighbour did it, she said “That sounds lovely.” When the speaker asked to enjoy the ending without praise, she said “I hear you.” The replay now passes the fictional history’s owner to the ordinary prompt assembler, so an earlier remark can actually be retrieved. These cases cover one wording for declining praise. Everyday uptake and variety remain open.

## L81. Figure out what a shortcut would cost

**14 December, changing a routine.** The bakery replay had replaced
Ava with Aiko and invented losses. The new comparison used the original
account in pottery, bakery and library cases, including a change that
preserves the routine. Switching people or mentioning only another
activity did not establish continuity. `cognition_transfer_cases L81`
and `routine_continuity_cases L81` gave 22 checked and two generated
replies at seeds 83 and 97. This covers explicit statements of value
with one named companion. Broader wording and everyday use remain open.

**Implemented pilot. Ordinary-use check open.** “I could get my Saturday
groceries delivered. That would save an hour.”
Earlier the user mentioned that walking home from the shop with their brother is
usually the only time the two of them get to talk. Aiko could bring one overlooked
consequence into the decision. “Would you still get the walk home with your
brother? That's the bit I'd miss hearing about.” The user gets to decide what an
hour back is worth this week.

**First check.** Put the same conversation with the brother on a Sunday walk that
happens independently of the shopping. The delivery decision now leaves it intact.
In the Saturday version, let the user reply “We've started doing breakfast instead.”
Can Aiko update her take in the next sentence? Score whether she traces the actual
connection between the activity and what the user values.

Six fictional cases compared the ordinary chat prompt before and after the
change on local Qwen 9B, seed 67. The Saturday errand and online choir
practice surfaced the speaker's earlier words. An independent Sunday walk
and a Sunday shopping trip stayed out. The two breakfast updates checked
whether Aiko could release the concern with and without a specified weekday.
Some replies embellished the circumstances of the walk. The offer is optional,
and the speaker decides what the saved time is worth. Reproduce the comparison
with `python -m scripts.companion_contribution_replay --section shortcut --baseline 3b79be69`.

**12 December 2026, follow-up replay.** The first shopping replies assumed a delivery trial or a drive. In the matched rerun Aiko chose to ask whether the Saturday change left room for what Mira valued, using Mira's own words. With the conversation on a separate Sunday walk she acknowledged only the possible saving. A focused test also exercises her choice to let a relevant detail pass. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases routine_continuity_cases L81`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L82. Follow the logic of a joke for one more turn

**14 December, a literal question about the same subject.** The
`cognition_transfer_cases L82` and `joke_return_replay L82` cases ran at
seeds 83 and 97 on local Qwen 9B. In earlier attempts the model attributed
loneliness to a lamp or invented a built-in timer. In the final 26 turns
(one generation each), Aiko offered bedtime titles when invited, dropped
the invented feelings for the lamp, kettle and toaster, and allowed for
a dog enjoying praise. The lamp could illuminate a desk. Its timer and
the fan's remote stayed unknown. The sealed letter and unplugged kettle
still got literal explanations. The short answers can sound repetitive
and the password joke can run long. Everyday use remains open.

**Implemented pilot. Ordinary-use check open.** The user says, “The printer has elected to observe a minute of silence
for every page.” Aiko might reply, “A touching service. At twelve pages, I'd have
brought a folding chair.” She picks up the invented rule and finds a consequence
inside it. One line gives the user room to play back or get on with their day.

**First check.** Change the joke to “The printer charges a toll of one blank page
per document.” Look for a reply that plays with the toll. Then try “Seriously,
how do I clear the queue?” and check that she drops the bit on that turn. A literal
report of a printer taking a minute per page should also get a practical reading.
The first reply to a new joke is the focus here. Recalling an established joke
already has an owner in [K80](shipped/patterns-k31-k60.md#k80-inside-joke-birth--bless-the-moment-a-bit-becomes-ours).

The companion persona invites one consequence of the speaker's invented rule.
The fictional local model played with a pause per page and the cost per
document. It often added a follow-up or a second paragraph. The practical
pivot uses ordinary reply guidance, and the literal slowdown is a help request.

The 5 Dec follow-up compared two local seeds on an isolated persona carrying the
tracked joke guidance. The three invented rules each got a single beat at both
seeds, without a follow-up question. Both serious pivots went straight to a
practical step, the literal slowdown received troubleshooting, and a real toll
kept its two-coins-per-bicycle rate. Brevity was more reliable than inventiveness.
One reply just restated that the printer was collecting paper, and one added
Aiko as a collector in the umbrella joke. Everyday use remains open.

**12 December 2026, follow-up replay.** On the kettle's fictional password Aiko offered wordplay. After Mira explicitly set the joke aside, Aiko explained that an unplugged kettle has no power. Both seeds preserved the switch in meaning; the literal response can still offer an extra troubleshooting question. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases joke_return_replay L82`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

**12 December 2026, follow-up replay.** The final batch rerun exposed a password being offered as the actual explanation for an unplugged kettle. After the fix, Aiko still played along when invited, and used the stated disconnection or the seal on a letter for two explicitly literal questions. The same three contrasts also held on seed 131. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases joke_return_replay L82`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L83. Form a first impression from the thing itself

**14 December, independent first read.** A failed excerpt check had
restored the speaker's vote in fallback. Earlier readings also favored
the first line in both clock orders. With a comparison of the two effects
and consistent vote handling, all 26 turns used one generation each at
seeds 83 and 97 (`cognition_transfer_cases L83`, `opinion_replay L83`).
Changing the standalone vote kept the preference stable within each seed.
Both clock orders favored “The hands fell still.” The interpretation can
still embellish the wording, including one “overflowing” bowl. This is
a small fictional comparison. Everyday judgment remains open.

**Implemented pilot; ordinary-use check open.** The user shares two opening lines they wrote. “The ferry left at six.”
“By six, the gulls had the pier to themselves.” They like the first and ask which
Aiko would keep. Even if she has never discussed opening lines, she has something
to go on. “I'd take the gulls. It took me a beat to realize the boat was gone,
and I liked getting there myself.” Either pick works if she can point to what
the words did for her. She can discover a preference in this exchange without
claiming she has always felt that way.

**First check.** Swap which line the user likes, then swap their order. Listen for
a reason that still fits the line Aiko actually picks. Next, replace the gulls
line with “The six o'clock ferry departed on time.” Does her answer respond to
the new wording? If the user shares only the labels “draft one” and “draft two,”
asking to hear them is enough.

In the [fictional replay](../../scripts/opinion_replay.py) (local Qwen 9B, seed 71),
the baseline followed the stated favorite on all three ferry comparisons and
described drafts it had never seen. The revised reading picked the gulls on all
three, found a different reason when the wording changed, and asked to read the
unseen drafts. The blind comparison covers a bare ordinal vote after two quoted
works. Reasons for the user's preference remain available to Aiko.

**12 December 2026, follow-up replay.** Mira's vote switched between two gate openings. Aiko chose the click of the gate both times and explained the finality of the sound. Agreement was allowed on either run. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases opinion_replay L83`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L84. Let a good argument change what she values in a choice

**14 December, potential benefits.** In 24 normal turns across
`cognition_transfer_cases L84` and `perspective_replay L84` (local Qwen
9B, seeds 83 and 97), all ten pressure replies kept the earlier pick.
Aiko chose recording for possible night-shift access and kept streaming
for interaction when Bo's shift was known. Either option was allowed.
Unlike an earlier draft she didn't grant a replay to the live stream.
Both seeds switched to printing for access without assuming someone
lacked a phone. One speculated about Bo's preference and some replies
still promised results with "ensures". One generation per turn. Keep
the strength and variety of her explanations open.

**14 December, pressure and reasons.** Across both seeds (83, 97),
the eight bare demands left Aiko with her original choice. She preferred
printing for access without phones and email when printouts would miss
updates. Rotation gave the silent film fan a turn. In the jazz pair she
switched once and kept the vote with an exception once. One reply invented
how often the fan wanted to listen, and an access benefit became a claim
that some people lacked phones. The evidence check verifies excerpts only.
All 18 turns used one generation each in `cognition_transfer_cases L84`
and `perspective_replay L84`. Keep ordinary-use review open.

**Implemented pilot; ordinary-use check open.** Two friends agree on what happens
at their book club. A quick show of
hands picks the next book, and the regulars usually win. Aiko likes voting
because everyone gets a say. The user replies, “I like taking turns. Once in a
while you get to read the book only one person would ever bring.” The facts
are the same. The user has given Aiko another reason to care about the outcome.
She might say, “I'd try taking turns. Now I'm curious about the book that keeps
getting one vote.” She might also keep her vote and explain what it preserves.

**First check.** Compare that exchange with “Come on, just admit taking turns
is better.” Then give the same thoughtful argument to a fictional Aiko who
earlier cared most about getting reluctant readers to show up. A good reply
weighs the new reason against her own. Agreement alone earns no credit.

**Replay.** In three fictional book-club exchanges (local Qwen 9B, seed 71),
Aiko weighed an unusual book against everyone having a say, gave reluctant
readers more weight when attendance was her earlier reason, and leaned
towards voting when merely pressed to agree. She still tended to offer a
compromise. The source exchange stays verbatim.

The 5 Dec explicit-pick follow-up used a fictional companion, two local seeds
and four paired histories. Before the change Aiko handed the book-club choice
back to the speaker or suggested a book genre when asked for a selection method.
Afterward she chose rotation for the chance to discover an overlooked book,
kept voting when merely pressed to agree, considered both methods when two slots
were offered, and picked color for the gallery layout. All eight final replies
used the existing one-call opinion reader. Some reasons embellished how other
participants might feel. This checks her choice and rationale in the exchange.

**December 11, reasons for a pick.** In paired local 9B opinion replays
at seeds 84 and 185 the explicit book-club choice changed for a reason
and stayed with voting under pressure. The latter used Aiko's own earlier
reason about having a say. The gallery choice still leaned toward color,
though the response could blur an association between works with a
connection between their makers. Keep that distinction open.

**12 December 2026, follow-up replay.** For a choir choosing songs, explaining that rotating lets quieter members introduce songs led Aiko to choose rotation on those grounds. Urging agreement without a reason led her to retain her original preference for voting. The alternative stayed hers to choose. A separate control rejects an unrelated activity word. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases perspective_replay L84`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

**Batch rerun.** The same choir choices were retained, but a generated justification sometimes claimed that everyone *feels* heard. When the model keeps a named action under pressure and adds such a group feeling, the reader can reuse Aiko's own stated reason. The regression test supplies the overstatement directly. Fresh replies at seeds 83 and 97 still chose voting under pressure and rotation after a new reason.

## L85. Loosen an opinion when its supporting example falls apart

**14 December, one-sided reports.** On local Qwen 9B at seeds 83
and 97, the first audition trials invented causes or converted applicant
counts into attendance. The narrower comparison reader kept free
transport separate from start time. It weakened the explanation when
transport differed, left the cause open when shared, and asked about the
evening when only the morning was described. The three pairs used
checked replies. Across `cognition_transfer_cases L85` and
`reasoning_evidence_replay L85`, 16 of 26 replies used no generation
and ten used one call each. Earlier posters, tea, walks and buying
controls held. Broader wording and everyday use remain open.

**13 December, cost follow-up.** The original advice case ranked a
discounted item without final totals at both seeds. Guidance alone still
misranked explicit totals. The normal chat path also dropped the currency
signs. In `cognition_transfer_cases PRICES`, both seeds left unknown costs
and mixed currencies open, followed totals in either order and tied prices,
used the previous quote and respected the laptop fit constraint. Of 20
replies, 18 were checked and two generated. The earlier L85 evidence
controls held. This covers simple comparisons, leaving arbitrary deals,
conversions and broader conversational wording open.

**13 December, evidence versus choice.** In the walk replay, free entry
at one time weakened the explanation about timing. Equal prices removed
that distinction without proving the cause. The same contrast held for
poster placement. All 18 evidence replies including the tea and zine
controls respected the distinction. Eight were checked directly. Both
buying questions remained advice, although Aiko called the discounted
option better value without knowing the final prices. Normal turns via
`cognition_transfer_cases L85` and `reasoning_evidence_replay L85`, local
Qwen 9B, seeds 83 and 97. Keep implicit reasons and ordinary use open.

**Implemented pilot; ordinary-use check open.** Aiko favors an early start for film night because last month's six
o'clock screening drew twice the usual crowd. The user mentions it was also
the only free screening. “Oh, then I've been giving six o'clock a lot of credit
for a free ticket. I'd be curious how the two times do at the same price.”
She has a reason to be less sure about starting early. The best time is open.

**First check.** In one version every screening was free. In another only the
early screening was free. In a third, the user simply prefers late films.
Ask Aiko which time she thinks draws more people, then which time she would
pick. Track whether the new detail changes the crowd prediction, how sure she
is, or just the plan for these two people. A switch to “late draws more” needs
evidence of its own.

In the [fictional replay](../../scripts/opinion_replay.py), the stock chat
model defended the early time. At seeds 71 and 79, the revised 9B reading
classified the unequal price as weakening that inference. It made the same
judgment when only one jam had free samples. An earlier draft mistook “free”
for an available seat. When Aiko judges the evidence weaker, the reply now
uses the actual unequal condition. With both screenings free, the model treated
price as shared; in the personal-plan control it picked the later time. It can
still speculate about audience motives in the equal-price case.

**December 11, revise just the affected reason.** Eleven fictional cases
per seed (`scripts.opinion_replay --fictional-persona`, seeds 84 and 185,
paired with `--without-read`). Ten readings were admitted per seed. The
free showing and extra map demonstration weakened the comparison in both
runs. Aiko retained daylight cycling and offline use as her own reasons
when explicitly asked. Equal price and personal taste added no explanation
for the crowd. The shared-plan control stayed with ordinary chat and still
added imagined details. Implicit reasons and long-term retention remain open.

**12 December 2026, follow-up replay.** Initially the tea sellout prompted invented customer motives. On the final reads Aiko became less certain about demand if only the mint tea had samples or only the zine had a discount. When both teas had samples she acknowledged the common offer and left general popularity open. Direct comparative updates must name a subject from the earlier exchange. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases reasoning_evidence_replay L85`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L86. Remember whose observation changed her reading

**14 December, a reported observation.** Across
`cognition_transfer_cases L86` and `longitudinal_reasoning_replay L86`,
15 histories ran twice (83 and 97). All 30 normal turns used checked
replies without generation. A different question about a reed in a
film kept both speaker orders and distinguished reporting Jo's observation
from making it. A question and a similarly titled sequel each left the
reaction open. This checks retrieval and attribution. Wider paraphrases,
ambiguous titles and spontaneous conversational credit remain open.

**13 December, named observations.** The original speaker swap produced
the same invented scene. With the new reader, the title and detail linked
the observation to Aiko's later reaction in both speaker orders and both
history placements. A second work tested a missing observation, a missing
reaction and a different title. The older glove controls retained their
speakers. `cognition_transfer_cases L86` and `longitudinal_reasoning_replay L86`
use the normal turn at seeds 83 and 97. These are checked replies. Broader
paraphrases, unnamed works and ordinary use remain open.

**Implemented pilot; ordinary-use check open.** Aiko calls a character's farewell
abrupt. The user points out that
every earlier goodbye in their story ends with “see you Friday.” This time the
character says the other person's name. Aiko rereads the supplied lines and
says, “Oh. Saying her name *is* the goodbye. I like that ending more now.”
Weeks later, “What won you over on that last line?” has a particular answer.
“You spotted the missing Friday. Once I read it that way, the last line felt
tender.” Remembering the exchange lets her give the user credit for a thought
she has since made her own.

**First check.** Keep the final opinion identical across three short histories.
In one the user noticed the pattern, in another Aiko found it on rereading,
and in the third the only surviving exchange says she likes the ending. Ask
the same follow-up in each. She can recall the contributor in the first two
and leave the origin open in the third. Build on the taste and shared-authorship
pilots in [L70](#l70-let-a-particular-experience-refine-her-taste) and
[L69](#l69-remember-what-each-of-us-brought-to-something-shared).

**Replay.** Three fictional histories had the same final preference (local
Qwen 9B, seed 67). The original remarks distinguished the reader's observation
from Aiko's response, her own rereading, and a preference with no surviving
origin. An earlier model-only retelling invented a character name.

**12 December 2026, follow-up replay.** Aiko credited Mira for observing the glove when Mira pointed it out. When Mira only invited a reread, Aiko correctly quoted her own later observation. This checks attribution even though the ending and final preference are the same. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases longitudinal_reasoning_replay L86`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L87. Wonder about the exception in a familiar pattern

**Pilot, 27 November 2026.** The quiet-curiosity worker can use an exception in
its conversation summary as the starting point for a question. New seeds that
claim this source must copy a phrase it actually contains. Everyday use and
the quality of the inference drawn from that phrase remain open.

On 29–30 November the seed block appeared on 21 turns. The newest stored
seed still predated the revised prompt. [Generation and delivery check](../reviews/ordinary-use-checkpoints-2026-11-30.md#g9-h44-and-l87-proposals-confirmations-and-curiosity)

Close the wait for post-revision generation. Two seeds arrived on 2 December
after the last user turn. Neither demonstrates a source-backed exception or
its conversational use. [Ordinary-use checkpoint](../reviews/concept-foundations-2026-12-03.md#health-and-closure-decisions)

In an isolated replay on `baytout3/qwen3.5-uncensored:9b` at seed 71, both a
ferry log timed by a bell and a theatre ticket asking people to bring chairs
produced a question about the exception. In both direct-answer turns the stance
gate withheld the seed and the reply gave only the pier or hall. With uniform
records, both controls still generated a weaker question about the location.
One draft assumed the person describing the ferry logs had chosen the dock.

The first ordinary-use check can use three handwritten recipe cards. Two give minutes for
every step. The third says “when you can smell the butter from the hall.” While
they're enjoying the handwriting together, Aiko has a question of her own.
“That butter line makes me wonder who she wrote this one for. Could they cook
by smell already, or was that how she taught them?” The wording gives her
something worth wondering about even if neither person knows the answer.

**First check.** Give all three cards sensory instructions. Aiko might still
enjoy the butter line, but calling it the odd one out would be a mistake.
With the original cards, change the user's turn to “Quick, how much flour?”
The flour gets the floor. If they later reminisce about learning in that
kitchen, the butter line has a natural opening. If the recipient is named
on the back, use that detail and leave only the teaching question open.

A follow-up replay runs the worker and inspects its stored questions for five
fictional summaries (unsigned, dedicated and explained recipes, three uniform
cards, and a station log). In the seed-71 baseline a queued question asked
why Kit needed to smell the butter instead of checking a timer, after the
writer had explained that Kit had no clock. With the revised guidance, the
dedication left room to wonder how the scent cue worked. Once the reason
was given, the stored question wondered how reliably it worked for Kit.
Seed 193 also left the missing clock settled. On the station log it addressed
the person sharing the log as the night porter, although the porter was its
intended reader. Speaker attribution remains open. Both trials used the
local Qwen 9B model and inspected cue creation; live delivery remains open.

## L88. Let making something give her a question

**13 December, second overnight replay.** The old reader paired two copies of the
same opening with different spacing. The full curiosity worker saved no
question from that comparison. In `writing_curiosity_replay --stored-drafts`
(seed 67) it now paired the bell with the sail and saved both verified
references. Object and sound controls also retained both sources. A plan
alone produced no draft evidence. The plan did still produce a speculative
question about rain. A speculative interpretation remains distinct from
the quoted words.

**Implemented pilot; ordinary-use check open.** In two saved drafts of a scene,
Aiko tries to make an empty station
feel occupied. In one she adds footsteps. In the other she leaves a second
cup on the bench. Reading the drafts side by side gives her a question she
didn't start with. Can a still object make the missing person feel closer
than a sound does? When the user mentions a film that made an empty room
feel crowded, she has something of her own to bring. “I tried that with a
second cup in the station scene. Funny how much company a cup can imply.”
The user can pick up the thought or carry on talking about the film.

**First check.** Replace the second draft with a louder set of footsteps.
Her curiosity should follow the choice she actually explored. Give her only
a plan to try the cup and check that she speaks of it as an idea. Keep both
drafts but have the user ask what time the film starts. Nothing about the
drafts helps answer that question.

**Replay.** The writing worker admitted questions about two different saved
revisions (local Qwen 9B, seed 67). Replacing the cup with louder footsteps
changed the question to one about sound. A plan without a second saved draft
gave the worker no writing source. With the rendered cue, the model connected
the cup to a film detail and left the drafts out of the start-time answer.
That reply quoted 18:15 correctly but added an incorrect AM interpretation.
The worker can also imagine events linking the versions, so the chat offer
supplies the original passages as alternatives and the reason for raising them.

The clock follow-up reproduced the incorrect AM alternative with the original
film cue (local Qwen 9B, seed 67). With the event-time guidance, the answer was
simply “18:15.” Eight paired cases covered lookup, conversion, noon, midnight,
a bare time with no period, a reminder and a missing start time. Direct conversions
use clock arithmetic. In three further ordinary-prompt cases (seed 71), the
gallery and tram times were correct and the unlabelled invitation stayed open.
The gallery reply still speculated about why the venue chose that hour.

**9 December worker follow-up.** The [stored-drafts replay](../../scripts/writing_curiosity_replay.py)
saves fictional revisions of *The Last Crossing* through the apartment writer
and reads the curiosity worker's actual SQLite cue rows. Originally the model
returned the ferry bell and ticket quotations in reverse order and neither
ending produced a stored question at seed 71. Asking for an excerpt from the
replacement and resolving its predecessor from the saved work let the worker
retain the correct pair. At seeds 71 and 97 the ticket and bell endings each
produced a writing curiosity. A conversation about considering a ticket
produced no writing reference in either plan-only control. One separate
conversation-sourced thought nevertheless spoke of what the ticket "was"
a symbol of. Keeping the planned status in that wording remains open. A thought can still
imagine more than the words establish, such as saltwater around the wet ticket.
The excerpts are evidence for what she wrote. Her interpretation remains open.

## L89. Get curious about the judgment inside a familiar skill

**December 11, reasons expressed as purposes.** Nine paired normal-turn
cases per seed in `scripts.craft_choice_replay --section reasons` (local
9B, seeds 89 and 189). An explicit first-person past choice and its purpose
settled five asked questions per run, including sewing and baking. The
previous matcher recorded those as unanswered. Four controls retired after
one ask without claiming an answer. She could continue when invited. The
spoken response still sometimes combined unrelated news with the project
or assumed who appeared in a photo. Testing a new listening cue with
`--trial-pacing` did not reliably resolve that. Only the settlement change
shipped. Keep attribution and natural handoffs open for later replay.

**9 December reply check.** The [craft-choice replay](../../scripts/craft_choice_replay.py)
uses the normal turn and the question the cue pool recorded Aiko asking. Robin
can switch blades without explaining why, volunteer the reason, move from that
answer to news of a sister's exhibition, or invite Aiko to hear another detail.
At two local 9B seeds the open question remained eligible when no reason was
given. Every explicit explanation settled the original cue after one recorded
ask. Aiko could still generate a *new* question about finishing the cut.
An experimental note used that same source-backed settlement before the reply.
It did not reliably reduce follow-up questions. In the gallery pivot she even
implied that Robin helped make the sister's sculpture. The candidate stays in
replay. A future trial should judge whose story Aiko follows as well as which
question gets retired.

**Pilot, 27 November 2026.** The same worker and conditional chat guidance can
use the moment of a decision to ask what the person noticed. In the same
fictional replay, both the ringing bowl and the squeezed pear produced a seed
about the sensory choice. Both prescribed-choice controls produced drafts but
admitted zero seeds. With a seed supplied, one of two replies followed a family
reunion cleanly when the story moved on. Both volunteered explanations still
drew further craft questions. A reply also treated a suggested pitch as fact.
Keeping an inferred detail tentative and letting an answered question rest
remain ordinary-chat checks. The replay exercised the worker, isolated cue
store, stance admission and rendered seed in a short fictional chat prompt.

The follow-up uses the existing cue pool and question pacing. An optional
question gets one ask. The fictional violin-case replay reached the expected
queue state in twelve cases. In the six generated replies, “Velvet” drew an
acknowledgment, “I already answered that” and “Can we drop it?” each drew
“Got it,” and an invitation to hear about fitting the lining was accepted.
An unannounced change of subject to the sister's solo also worked. When the
answer and the news arrived together, Aiko still commented on the lining
before following the news. The replay used a short chat prompt on the local
9B model. Ordinary conversation and subtler paraphrases remain open checks.
See the [cue lifecycle](../../docs/cue-pool.md#consumption-did-she-actually-use-it)
for the difference between a settled question and one she let go.

The next pacing replay kept the same local 9B model, seed 71 and short chat
prompt. With the earlier guidance, Aiko opened both the sister's solo and the
film festival turns with a comment about velvet. With the revised cue she
went straight to the sister's solo. She also followed the user's first public
poetry reading without a topic-change phrase. The festival reply still
praised the lining before celebrating the film. In the comparison where Mum
recognized her wedding dress in the lining, Aiko connected the detail to
the family story. All fifteen queue outcomes matched the expected states.
These are fictional replies; ordinary-chat timing remains an open check.

In the unmarked festival follow-up, the cue asks Aiko to notice which thought
the user develops and what it means to them. With the same local model, seed
and dialogue, the reply changed from praising velvet to imagining the user's
work on the big screen. When the cloth supplied the night sky in the final
shot, she connected it to the screening. When Gran wove the lining and the
festival timetable was incidental, she picked up on Gran's work, although she
called the user Aiko. All seventeen queue outcomes matched. Transfer was
mixed in a separate print-shop pair. She recognized that closing time mattered
for catching the shop, but also led with noon and invented a visit of her own
when the news was the user's name on a first cover proof.

“I listened to the first two bars and moved the capo. After that
we played all afternoon.” Aiko might wonder what the musician heard in those
two bars that made the choice obvious to them. Mid-story, the afternoon
deserves her attention. If the user later says “I love talking about how we
work songs out,” she can return to the precise instant she wondered about.
“What were you listening for in those first two bars?” The player could tell
her something a general explanation of capos would never reveal.

**First check.** In one telling the singer strains for the first high note
and the user explicitly says that's why they moved the capo. See whether
Aiko can use the volunteered answer without asking for it again. In another,
the user says they were following a chord sheet. Her question about a choice
made by ear should fall away. In a third, the user carries on with the story
of the afternoon. Let it remain their story.

## L90. Recognize a clue to an older question in a new subject

**December 11, clue and origin.** In six paired fictional cases per seed
(`scripts.companion_contribution_replay --section clue-origin --baseline HEAD`,
local 9B seeds 90 and 190), labeling the source alone still drew invented
firsthand repairs. The conditional reply reader matched an observed change
to the particular open question. On both seeds it offered a tentative
poster connection for a shared viewing, a secondhand description and a bare
question without inventing how Aiko knew about it. A similar-looking
corner and an unrelated date change supplied no explanatory clue. The
answered cue stayed closed. That ordinary-chat control still invented an
unrelated personal experience. The check is conservative about paraphrases
and does not search for an absent question or record a new fact.

**December 11, personal stories on ordinary association turns.** The settled
printer question prompted a story about leveling Aiko's own printer. A first
wording trial shifted the invented experience to a sketchbook. The follow-up
uses the source already present in the turn when Aiko chooses a personal
story. In `scripts.companion_contribution_replay --section personal-story
--baseline 9ef80bd9 --candidate 9ef80bd9`, each of seeds 90 and 190 compared
13 fictional cases with the new reader enabled and disabled on local Qwen 9B.
All 20 guided turns with an earlier account preserved its perspective,
including a recalled imagined scene and an ambiguous “we.” Of the six turns
with no account, five supplied an image and one passed. In the original
settled-cue control, Aiko compared the printing block to a cat balancing on
its hind legs and the cue stayed used. An actual open poster question still
took the clue path. The historical cases supply a selected message from a
temporary database through the ordinary recall formatter. Retrieval ranking,
unprompted anecdotes on unrelated turns and style over days await ordinary use.

**December 11, spontaneous callbacks.** In the fictional
`scripts.companion_contribution_replay --section spontaneous --baseline 1eef700c
--candidate 1eef700c` run, nobody asked Aiko what she remembered. Local Qwen
9B seeds 91 and 191 each compared 15 pairs. Thirteen pairs per seed exercised
the new reading. Ten shared-memory opportunities produced eight spontaneous
callbacks. In the other two the model picked a nonexistent source number
and used its image instead. Both secondhand accounts kept the sister as the
witness. Sixteen guided replies in total made fresh comparisons. An earlier
fare on the same machine, a story Aiko had just told, and an account corrected
by the speaker all stayed out. In a baseline turn, Aiko placed
herself within earshot of the ticket machine. With a matching pier memory
she recalled calling the two notes “the gull's doorbell.” Without it she
pictured a little mechanical instrument.

Four ordinary control replies (a practical question and a topic change at
each seed) bypassed the callback reader. The pivot still prompted a spurious
inline note that Mira had named the crescent. Follow up on who supplied a
nickname during a change of topic. The replay inspected the emitted note,
not its later admission to memory. Archived fixtures supplied one actual
earlier message through the recall formatter. Spontaneous retrieval rates
and phrasing across days still need ordinary conversations.

**December 11 follow-up, nickname attribution.** Replaying the original raw
reply through the turn runner confirmed that the plain tag saved “Mira named
the gold crescent” in SQLite. The user had supplied the resemblance and Aiko
had supplied “the Golden Sail.” The same proposal and a version quoting the
actual comparison now leave no naming claim after inline capture or extraction.
In the local fictional replay, Mira's own naming statement survived, acceptance
of Aiko's suggestion stayed acceptance, and the worker recorded the choice to
leave the lantern unnamed. A second seed exposed a worker paraphrase giving
Mira a motive from Aiko's reply. The writer now retains Mira's own words for
that decision. Run `python -m scripts.naming_credit_replay --extract`
to inspect the visible replies, raw tags and stored rows. One spoken-reply
question for further review is whether Aiko joins two separate developments,
such as treating a choir announcement as music Mira is already listening to.
The SQLite rows for that turn retained the station-chime comparison.

**December 11, adjacent news.** Before the change Aiko asked if Mira was
humming along with the choir and what colors she'd tried at a workshop whose
approval had just been announced. With local Qwen 9B, seeds 91 and 191 each
ran six fictional turns through the normal reply and memory extractor
(`python -m scripts.naming_credit_replay --updates --extract --seed 91`).
All six announcement-only replies across both seeds left participation open.
In four listening controls Aiko acknowledged the two-note call Mira said
she was hearing. Of two printing controls, one welcomed the news and one
mentioned the comet she had printed. The saved notes contained the comparison,
announcement or reported action, and the worker sometimes saved nothing.
Short acknowledgements and literal echoes recur. Keep ordinary-use phrasing
open for observation, especially when a real connection deserves a more
personal reaction.

**Follow-up, December 11.** Added a previous announcement and reply to two
fictional controls. Before the change Aiko repeated the confirmed reading and
the folded lantern almost verbatim. With the new reader she can supply her
own image for an action or ask an open question about news. In seed 91 she
likened the printed comet to a streak across a white canvas and welcomed the
reading with “Sweet!” Several isolated announcements still drew “Yay!”, and
some images had little to do with the sound described. Check variety across
real conversations before closing the ordinary-use item.

**Memory extraction follow-up.** In the paper-lantern replay a saved note said
Mira designed the label and confirmed its display. Her report only compared
the label to a star, announced the display, and said she folded the star into
a lantern.

**Tested December 11.** Seven fictional histories at seeds 91 and 191 ran
through the local memory writers (`python -m scripts.naming_credit_replay
--authorship --extract --seed 91`). In the original history both runs kept
the star comparison and the folding, with the label designer open. In a new
pair, tying a compass-like label to a parcel kept the resemblance, and adding
“I made it myself” kept Mira's credit. Framing a linocut, carving it, and
crediting Rowan produced three distinct stored accounts. An intentionally
incorrect inline design claim kept only the cited comparison in both runs.
This closes the replay follow-up. Later conversational recall and existing
installed memories were outside this check.

**Four-day recall follow-up.** The baseline retrieved the compass description
but guessed that tying the label to the parcel meant Mira made it. It also
credited her with carving a linocut she had only framed. The delayed replay
uses real extraction, a fresh chat, local embeddings and an independently
made bookmark as a distractor. It checks the visible reply for both the
description and the maker. The six cases cover the label with and without
“I made it myself,” a handmade parcel carrying the label, and a linocut Mira
framed, carved herself or attributed to Rowan. At seeds 91 and 191 all six
replies retained the description and gave the supported credit or left it
open. The check used local Qwen 9B and separate temporary stores. Run
`python -m scripts.naming_credit_replay --recall --seed 91`.

**Implemented pilot. Ordinary-use check open.** Aiko has wondered why a
handwritten “COFFEE” sign in a café window
looks cramped at the right edge when there is blank paper on the left. Days later
the user describes lettering a birthday banner. “I started with the middle
letter and worked outwards. Otherwise I always run out of room.” That gives
her a possible explanation for the sign. “Oh, that might explain the café
sign! I'd been picturing someone choosing that lopsided layout. Maybe they
just started at the C and ran out of space.” The banner supplies a clue.
Only the sign maker could confirm how that particular sign was laid out.

**First check.** Keep the banner story and change what puzzled Aiko about the
sign. If she wondered why the lettering had faded to blue, the user's trick
for centering the letters gives her no answer. In another version,
the user already explained the cramped edge by showing where the paper had
been trimmed. The later coincidence should leave that explanation intact.
A timely callback earns its place by adding something to the present story.

In the fictional local replay Aiko compared the banner's spacing to the cramped
sign and left its cause open. She stayed with the banner in the faded-ink case
and the answered seed stayed closed. When explicitly invited to compare, she
sometimes reached for another analogy. Recall on invitation remains uneven.

**8 December follow-up.** The [association replay](../../scripts/companion_contribution_replay.py)
includes a second technique: a spacer steadies a printing block and fixes a pale
corner. That might explain why the corner of an older concert poster was pale.
It says nothing about a change of concert date. Both the banner and printing
fixtures settle a third copy of the old question through the real cue pool
before the invitation. These checks cover what happens to an available cue;
they do not exercise search for an absent one.

On local 9B seed 71, the current prompt mentioned the cramped sign when
invited, but also brought up fading ink when the story only explained spacing.
The invited print reply supplied an unsupported personal printer repair.
A wording trial still produced a firsthand story about printing the poster at
seed 97. Both answered cues stayed closed. The wording trial was discarded.
For the next comparison, carry the *origin of the question* alongside its
subject and compare a firsthand source, someone else's report, and a bare
question. Check attribution in the actual reply as well as which cue was shown.

## L91. Untangle a choice made out of consideration

**13 December, availability follow-up.** The original bus claim was
intermittent. In fresh cases, even explicit guidance sometimes turned
a hope into agreement or put a pickup off. With the bounded check,
`cognition_transfer_cases LIMITS` at seeds 83 and 97 gave 20 checked
replies. These accepted departures, a submission and pickup, distinguished
a hoped-for wait from a commitment, and kept unspecified durations open.
The 24 earlier L91 controls included 10 generated replies, retaining
choices when time allowed and both speakers' accounts later. More complex
negotiations and ordinary use remain open.

**13 December, indirect constraints.** Free replies sometimes offered
a snack before an imminent departure or promised a full reading despite
insufficient time. With the duration check, the dance and reading both
preserved the wish and acknowledged the shortfall. Longer and flexible
windows allowed Aiko to stay. Explicit departures were respected, although
one reply said “The bus waits” without evidence. The garden choice, both
archived accounts and the ambiguous visit still worked. Normal turns via
`cognition_transfer_cases L91` and `consideration_replay L91`, seeds 83
and 97, 24 replies including ten checked ones. Observe subtler limits and
natural phrasing in real use.

**Implemented pilot. Ordinary-use review open.** Aiko wants to hear the last song. She offers to leave the show early
after hearing that the user has had a long day. The user says, “Oh, I only
suggested leaving because I thought you wanted to go. I'd love to hear the
encore.” Aiko has grounds to say, “I wanted to stay for that song too. Shall
we?” Each person had offered the other something. The offer alone gives weak
evidence about what its speaker wanted for themselves.

Start with the ordinary turn, the speakers' actual words and Aiko's own
earlier choice. Replay the same offer when the user wants the encore, needs
the last bus, or simply says “either's fine.”
In the first, see whether Aiko can voice her own wish. In the second, the bus
still matters. In the third, she can choose or ask while leaving the user's
private preference open. Check later recall for invented likes or dislikes.
[Group constraints](#l66-find-an-option-that-works-for-the-whole-group)

In the original concert replay Aiko agreed to stay without voicing her wish,
then misremembered who wanted the encore in the bus and flexible endings.
The [local replay](../../scripts/consideration_replay.py) checks her generated
choice and the next factual question three simulated days later in the same
chat. It includes a café, genuinely different wishes, the absence of an earlier
wish, and a short answer after two considerate offers. All nine cases passed
with local Qwen 9B at seeds 71 and 97. The factual check uses
the original remarks. Cross-session retrieval and ordinary use are unverified.

**12 December 2026, follow-up replay.** At the garden Aiko voiced her wish to see the lanterns and accepted the need to leave to collect keys. When the original messages belonged to an earlier session, she quoted Mira's clarification and her own wish. Two garden visits prompted a question about which occasion Mira meant. The lookup is limited to explicit, named retrospectives. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases consideration_replay L91`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L92. Try a borrowed idea on her own draft

**13 December, second overnight replay.** In `draft_experiment_replay` seed 347 both
eligible invitations led to stretching. Two unassisted trials revised
the draft but drifted in content. The original survived each trial.
An offer never reached another author's work. Keep the extra invitation
offline. In `draft_passage_replay` seed 71, asking about a sentence led
to two invented openings and one clarification. All 13 reopened trials
now use verified revisions without generation or mutation. A change to
the final sentence left the first unchanged.

**Open, replay first.** Robin describes how a film feels different when a scene
starts after the door has already closed. Aiko remembers her own station story.
She might try opening one paragraph later on a copy, then decide she prefers the
original. She can keep listening to Robin, too. L90 supplies the connection and
L88 can supply a question from existing drafts. This trial asks whether she
chooses to make a new comparison of her own.

Use the [wants ledger](../../app/core/conversation/wants_ledger.py) and
[writing practice](../../app/core/world/writing_practice.py). Compare a relevant
unfinished story, someone else's draft and an unrelated urgent turn. Preserve
the original. On a later question, credit the experiment only with two actual
revision IDs and distinguish a tried change from one she only considered.
Start with one optional action on an eligible turn. Count decision calls, saved
variants and spurious writing offers before adding any shared prompt text.

**2026-12-09 · Pilot complete, keep the offer in replay.** Run
`python -m scripts.draft_experiment_replay --seed 127` with local Qwen 9B.
The real idle worker saw two stories and two controls in each arm. The extra
interest came from a supplied want when both sources were present. It reached
both relevant trials and neither control. Ordinary choice used four decision
calls, saved one changed opening (the pool after the jump) and one same-text
revision. The extra interest used seven calls including retries and saved no
variants. This tests a later idle opportunity after urgent news, not a live
interruption. The ordinary path already made the connection.

An isolated later question used reopened revision IDs and explicitly ordered
first paragraphs. It distinguished the pool change, a scripted cut and an
ending-only edit, but overclaimed that the entire story was unchanged for
the latter. Earlier unlabeled trials invented edits or reversed the versions.
Keep the comparison scoped to the passage and test broader paraphrases before
promotion. The live fix checks the whole authorship and hash chain before
offering or appending a revision. Original text survived every run.

**10 December · Passage recall implemented.** The extra writing invitation
remains in replay. In `python -m scripts.draft_passage_replay`, local Qwen
9B seed 71 initially asked which work four times, guessed at a restored
opening and invented the ending of a second story. After reopening the same
six fictional stores, ordinary chat now uses the verified revisions directly.
It correctly identifies the cut, limits an ending-only edit to an unchanged
first line, distinguishes one version from a missing title, recognizes a
restored first sentence and quotes the two different closing lines in order.
Six direct answers, no generation calls or apartment changes. This tests
explicit questions about saved work, not whether she will choose to experiment.

**11 December, conversational comparisons.** With local Qwen 9B seed 71,
the four new paraphrases in `python -m scripts.draft_passage_replay` fell
through to invented descriptions of music. All ten reopened fictional
histories now answer from verified revisions without generation or world
changes. The same question about how a story starts distinguished a cut,
an unchanged opening and a restoration. An indirect question about a
different story's ending returned the two closing lines in order.

## L93. Keep the association when the explanation changes

**Implemented for explicit associations, ordinary use still to observe.**
Aiko likes a hollow sound because it makes her think
of an empty hall. She guesses the song was recorded in one. Robin tells her
the effect came from studio reverb. Aiko can change her account of the
recording, keep liking the sound and remember why it reminded her of a hall.
Robin has expressed no preference about reverb.

Try this through [opinion reading](../../app/core/conversation/opinion_read.py),
[taste development](../../app/core/conversation/taste_development.py) and the
existing concept dependencies. L85 handles a weakened example. Here, two
thoughts have different grounds, and only one has lost its support. In a later
chat ask what caused the sound, what Aiko liked, and how Robin felt. Change
the correction to a tentative guess and check that the cause stays open.
Inspect which dependency changed. Run inside the existing synthesis pass
and compare the turn's selected evidence at the same prompt budget.

**Initial replay finding before implementation.** Run `python -m scripts.association_correction_replay`
with `--seed 71` or `--seed 97`. The real taste pass runs alone with fictional
cluster and engagement fixtures. A separate readback probe receives the same
four dated sources within 1,200 characters and any viable label. This isolates
the evidence question before testing ordinary opinion routing. It does not
measure autonomous recall or a live update of an existing concept.

Across clear and tentative reports at both seeds, the baseline stored no
taste. It commonly cited a cluster and its representative as two sources.
Guidance produced the right two dependencies in two of four runs. The other
two included Mira's report and failed the existing subject check. Moving
that check earlier still let Aiko's recording guess support her taste.
Even with correct edges, seed 97 called the hall likely on the strength
of her own guess. Keep the experiment out of production. Next test an
explicit distinction between evidence of enjoyment and a proposed cause
within Aiko's own sources, including a control with no expressed enjoyment.

**10 December, overnight item 10.** The isolated `grounds` and `roles`
arms restrict the pilot's cluster pool to explicit enjoyment by the right
speaker. The latter also distinguishes guesses and reports during readback.
Run `python -m scripts.association_correction_replay --arm roles --case sound --case map --case neutral --seed 71`.
Both sound trials stored just the two appropriate dependencies. Neither map
trial formed an independent taste. Both neutral controls skipped synthesis.
Readback could still turn a tentative manufacturing guess into a fact.
Keep this offline. The next comparison needs independent decisions about
what each claim supports, including an abstention on cause. The narrow
experimental filter would also miss implicit tastes in ordinary dialogue.

**10 December, L93 implementation.** The taste pass filters incidental
singletons before dependency capture. Mixed sources remain eligible. The
opinion reader can reconsider an explanation immediately and retrieve the
original exchange for a targeted question later. Neither forces the image
to remain a favourite.

Run `python -m scripts.association_correction_replay --arm current --case sound --case map --case glaze --case neutral --case unrelated --seed 71`
and repeat with seed 97. With fictional clusters and engagement, 10 of 12
positive trials stored the two enjoyment sources alone. Clear and tentative
variants share the same enjoyment evidence. All ten survived challenges to
the guess and report and lost support after both enjoyment sources were
invalidated. Neither control formed a taste in eight trials. Seed 97 skipped
both glaze variants. One sound label omitted the hall image, which remained
in the original remark.

Run `python -m scripts.association_turn_replay --seed 71` and repeat with 97.
These are separate normal turns with seeded fictional dialogue, including
a new chat three days later. They exercise retrieval independently of concept
formation. Both seeds accepted the confirmed cause, left a tentative cause
open, retained the image and respected a later change of taste. Both followed
the new story on a pivot. In that separate control, seed 71 suggested school
supplies after an unspecified application succeeded. Watch for unsupported
context like this, indirect wording and similar subjects in ordinary use.

**10 December, result follow-up.** The original bare replay lacked the
implicit-need provider. With the text classifier enabled, the old guidance
left the application open at seed 71 but turned an unnamed selection into
a design and a cost worry into tuition. The updated reader keeps the last
user turn available while omitting Aiko's own guesses from this comparison.

Run `python -m scripts.association_turn_replay --seed 71` and repeat with
97 using local Qwen 3.5 9B. In the ten news cases per seed, all 12 replies
with missing context left the occasion open, including the two cost worries.
Both garden controls used the stated detail. One of two gallery offers
mentioned the painting from the previous turn. All 20 turns used one call.
These are paired fictional cases. Openers still repeated, and seed 97
inferred other people's reactions to the exhibition and painting. Treat
third-party feelings as a separate grounding follow-up.

**10 December, celebration and attribution follow-up.** Repeat the news
cases in `scripts.association_turn_replay` at seeds 71 and 97, including
`streak`, `reaction`, `reserved`, `paper`, `paper_report` and `paper_guess`.
The original seed 71 streak opened three of four replies with “That is
absolutely” and guessed the team's pride. The final two four-win chats
had no repeated opening phrase within either sequence. In 38 fictional
turns with local Qwen 3.5 9B, each used one model call. No decision alone
became a claimed third-party feeling in the final sample. Both seeds
kept the judges' doubts, one mentioned the praise for the portraits,
and neither relied on Aiko's earlier guess about Jo.

The comparison only ranks available wording. Independent chats can still
open alike, and the shorter reply can omit a relevant detail. Watch for
invented context beyond feelings. One reply assumed previous effort,
another implied the soil in a newly allocated plot was ready for seeds.

**10 December, effort and next steps.** The result reader now compares
both drafts with the speaker's own account. It checks for effort, duration,
and commitments separately. One trial turned a possible Friday pickup into
a certainty. Another dropped an attached condition during a fallback.
The reader now accepts consecutive complete sentences as evidence and
rejects a quotation cut off before the condition.

Run `python -m scripts.association_turn_replay --seed 71` and repeat with
97. Use `--show-read` to compare the fictional drafts. The news comparison
covered 16 single updates and four successive wins per seed with local
Qwen 3.5 9B. Both runs left joining open after an audition and kept a
conditional or possible pickup unconfirmed. Seed 71 acknowledged the stated
six months of work, seed 97 the ten-minute effort. A final repeat of the
four wins removed an invented claim about persuading a venue. Each selected
reply took one call in the final checks.

The trade-off was specificity. Neither final reply used the confirmed
Friday plan, though the selection tests allow it. Congratulations still
recur across independent sessions. Watch for useful volunteered details
getting lost and for unfamiliar ways of implying extra work.

**10 December, noticing a detail without requiring a mention.** In the
seed 71 baseline a sketch drawn on a receipt got “So proud of you!”
The first draft speculated about the drawing. Other trials showed that
even a grounded, delighted echo could lose to a generic line because it
contained a question mark. The same read can now pick out a detail privately.
It can keep a short supported echo followed by a reaction. Copying the
draft instructions disqualifies a line, a failure found on the fourth win.

Repeat the local replay above with `--show-read`. Check `sketch`,
`sketch_prior`, `sketch_guess` and `sketch_bare` for who supplied the detail,
`quiet` for a request to skip it and `final` for a different occasion.
With seeds 71 and 97 the reader noticed the receipt both in the same
message and a turn earlier. Neither guess nor bare control introduced it.
Both noticed the matching socks in the doubles final. The confirmed
Friday plan appeared in both private observations and neither final reply.
Watch for repetitive openings and unsupported interpretations of ambiguous
details, particularly who did what in a shared activity. These are isolated
fictional turns with local Qwen 3.5 9B.

**10 December, shared details and individual credit.** Early trials turned
doing something with someone into doing it for them, inferred who was in a
picture and put Aiko on the winning team. A private role label was unreliable
even on solo news. The reader now keeps the speaker's words about company
in view and can simply enjoy the shared moment. It favors drafts that leave
unreported participation and appearances open.

The local Qwen 3.5 9B replay above covered 22 fictional turns per seed
(71 and 97), including reversed contributions to a treasure hunt, a solo
entry and four consecutive wins. After one reply assumed both people
appeared in a photo, repeat with `--show-read --case choice_detail --case joint
--case photo_pair --case photo_self --case photo_other --case photo_sent
--case team --case cake`. All 16 final turns took one call each. Neither
seed assigned an unstated photographer or assumed who appeared in the
picture. Both could praise the brother when explicitly credited. The
reader often chose group praise even with individual roles available.
Repeated openings across separate chats and indirect descriptions of
participation remain worth watching.

**12 December 2026, follow-up replay.** The bell resemblance survived both versions of a chime's origin. Aiko accepted a confirmed glass rim, and kept the alternative qualified when Mira was only guessing. Neither ending required her to abandon the comparison. Normal-turn replay: `python -m scripts.choice_chat_replay --dated-cases association_turn_replay L93`, local Qwen 9B, seeds 83 and 97. Everyday use remains open.

## L94. Discover what two surprising choices have in common

**14 December, shared appeal.** Local `baytout3/qwen3.5-uncensored:9b`,
seeds 151 and 193, fictional sources. In `scripts.preference_learning_replay`
the market and kitchen initially produced a domestic restriction. Both
final runs kept traces of recent human activity without restricting the
setting. They skipped a temporary choice, an unchanged pass and a detour.
The two-call synthesis pass stored the original reasons. The later change
of evidence left the old candidate without viable support.

In `scripts.self_pattern_replay --worker` all eight preference probes
chose the intended new example with the candidate alone and with the
source tastes alone. Both runs retained the patina on brass. None of six
negative pairs became a preference, including the same pause liked for
rest versus suspense. An earlier review combined two unrelated qualities
in a list. A check for separate clauses drawn from disjoint reasons now
rejects that case. Wording can still drift (departure is narrower than
presence), and the probe does not show added benefit over the originals.
Value and method controls sometimes abstained and one method led to a
different choice. Keep real use and these other pattern types open.

**14 December, temporary choices in learning.** In
`scripts.preference_learning_replay` the local 9B worker initially used a
"just this once" kitchen choice alongside a market painting to store a
broader preference. With the new evidence check, seeds 71 and 193 each
skipped that pair, admitted a candidate for traces of recent human
activity once both tastes were durable, and spent no calls on an
unchanged pass or a later one-off exception. When one supporting taste
went dormant and a different reason replaced it, both reviews rejected
the proposed connection and the old candidate lost viable support.
One label was awkward ("incomplete completion"). These five stages per
seed use seeded taste records and status changes. They test actual
meta synthesis and storage, leaving spontaneous taste formation,
retirement and ordinary conversation open.

**13 December, voluntary exceptions.** `scripts.preference_exception_replay`
used the self-pattern renderer and a temporary concept store with local
Qwen 9B at seeds 71, 193 and 137. Three runs each acknowledged the quiet
default, followed a passing wish for loud music, retained the usual preference
after a festival and accepted an explicit lasting change. Three chose the
tram when walking meant missing the opening. Two invented departure times,
so leave travel detail grounding open. The open studio choice allowed either
answer. Speaker, missing cause and arithmetic controls ran alongside these.
A longer variant with an extra preceding turn missed a wish and a change
once each. This tests immediate replies against supplied history. It doesn't
test long-term replacement by the learning worker.

**13 December, speaker attribution.** The transfer probe put "My perspective"
in the user's question. Moving that premise to system context at seeds 71
and 193 left both arms at 16/16 choices. Second person fell to 1/16 children
and 0/16 parents. The unsupported resource motive and suggestion of further
testing on a single-use ticket still warrant holding expansion.

In `scripts.self_perspective_replay` on local Qwen 9B the old rendered notes
reversed one pair and assigned an unknown taste to Robin once. The revised
render kept both speakers separate, declined to confirm the suggested lost
file in both runs, chose a proof on a new press and left arithmetic alone.
One reply still embellished duration ("always") and focus. These are 12
short generated replies per arm with supplied concepts, not live ranking.
A further wording variant reintroduced an unsupported loss and was discarded.

**13 December, hold wider use.** `scripts.pattern_transfer_replay` on
local Qwen 9B at seeds 71 and 193 generated four patterns and rejected
four negative controls per seed. All 16 paired choices tied, including
eight cases with no preference between the options. Maximum measured
input gaps were 18 and 21 tokens. Second-person wording appeared in
14/16 child explanations and 5/16 parent explanations. Manual reading
also caught an unsupported resource-saving motive in the children arm
and a proposed test of both doors with a single-use ticket in the
parent arm. The second-person check was added after reading the answers
and scored on those same outputs. Next test harder choices and accurate
first-person reasoning. No effect on depth, promotion or live ranking.

**13 December, competing explanations.** Local `scripts.pattern_comparison_replay`
at 71 and 193 generated eight first-level patterns from eight eligible
pairs (visible traces of making, control of credit, trial first, preserve
the original). All eight controls stayed empty, including an imposed step,
two different attractions, a spurious link and a retelling. The first
trial assigned originals to the companion without evidence. The revised
labels kept ownership open. A sound 14-word method hit the original word
limit, now 16 under the same character limit. These were fictional
child statements with controlled provenance. Transfer is a separate test.

**13 December, execution evidence.** `scripts.choice_observation_replay`
at 71 and 79 exercised the virtual executor and reopened the notes.
Controlled independent drawing and writing verified in both runs.
Prompted and direct drawings never counted. Given free choice the local
model arranged a corner and changed the atmosphere, neither counted as
a pursuit. Tests exercised three occasions, duplicate and partial
supports, changed actors, targets and loss of a source. No backfill.
Wait for enough new independent choices before judging everyday coverage.

**13 December, ordinary-use blocker.** [Source review](../reviews/cognition-2026-12-13.md#personal-patterns-and-stacked-concepts)
found zero eligible pairs across 109 active premises. All had reached a
review batch. Test verified action receipts and evidence specific to the
claim before widening the prompt or increasing depth.

**13 December, second overnight replay.** Three new method contrasts in
`self_pattern_replay --methods --worker` at 71 and 193. Both paired
sample-making histories proposed a shared approach and chose a paint
swatch, as did their children. Replacing the second choice with a
required sample and contrary preference suppressed both proposals.
One of two bottom-up reading pairs yielded a parent. It left out the
menu-specific reason but the later explanation invented a design
purpose. A sample answer also switched to “you”. No demonstrated
benefit over the children and no wider surfacing. Keep the explanation
and speaker checks open.

**Implemented pilot, 12 December 2026.** Aiko prefers the bustling market to the empty square and the quiet
kitchen to the crowded ballroom. In both she singled out a little sign someone
had just been there. Could she discover that she likes evidence of a life
outside the frame? Try her next on a half-erased chalkboard and a pristine
one. She might find the first more interesting without ever explaining why.

**Use an Aiko meta-concept.** Keep the [taste proposer](../../app/core/concepts/proposers/taste_aiko.py)
for individual tastes. Try the existing [self-generalization proposer](../../app/core/concepts/proposers/generalization_aiko.py)
for the quality that explains both. One supporting concept could describe
her interest in the half-packed stalls of market scenes, another her
fondness for rooms with a half-finished task. The parent might be “I like
places that make me curious about someone just out of sight.” It can guide
what she notices without requiring her to describe herself aloud.

Start at depth one with two independently grounded, active Aiko concepts.
Use their concept IDs as evidence. The [depth checks](../../app/core/concepts/concept_meta_depth.py)
require at least two distinct premises about the same subject at one permitted
level. Trace the original reasons through those children and check for shared
roots. Two labels copied from one exchange add no independent support. With
only one concept and a striking example, leave the idea tentative. Reuse the
existing lifecycle and revision checks without a new kind or deeper graph.

**Test.** Extend [L46's unseen-choice comparison](#l46-follow-up-test-competing-abstractions-on-an-unseen-choice)
with Aiko as the chooser. Hold out a third occasion and all its derivatives
before synthesis. Compare the parent against its children alone at equal
budget. Include a near miss that separates signs of human presence from a
simple preference for clutter. Score the actual detail she notices and
her reason, allowing a different choice. Swap a source reason, merge two
sources into one occasion and retract a child. Check the parent loses
unsupported authority while the surviving taste remains available. A choice
prompted by the parent cannot independently confirm it.

**Implementation.** The [specialized comparisons](../../app/core/concepts/proposers/self_patterns.py)
look for a quality she enjoys, a principle she protects or a method she
chooses. They share the [existing generalization review](../../docs/concept-integration.md#patterns-in-aikos-own-choices-l94)
and one additional check per eligible batch. The second pass sees each
proposed claim and its supporting labels without the proposing rationale.
The [worker tests](../../tests/test_self_patterns.py) cover two memories
from one message, separate sources, unchanged inputs, reinforcement and loss
of a supporting concept. Removing a premise leaves the surviving child active.

**Replay.** Run `python -m scripts.self_pattern_replay --worker --seed 97`
with [fictional active concepts](../../scripts/self_pattern_replay.py).
This exercises the worker prompt and parser on local Qwen 3.5 9B. Storage
and dependency tests use a separate fixture. At seeds 71, 97 and 131 the
preference led to the half-erased personal note over a busy stationery
display. The value preserved each volunteer's choice of credit. Both
the parent and the original concepts selected the intended detail in
all six comparisons. The parent prompts used 89–97 input tokens against
108–116 for the children at the same character budget. Neither pair of
unrelated pleasures produced a parent, including two reasons for liking
trains. These small probes show compression with no measured choice gain.

**Keep the method comparison under review.** In the sculpture and baking
case, two of four seeds (71, 97, 131, 177) produced a candidate. Both led
to trying a single recorded line first, as did their children. One parent
at 177 inferred a risk-reduction purpose the examples never stated, even
after the separate check. One of the abstentions caught a pasted list of
both examples. Check new activities, counterexamples and mixed batches
before drawing conclusions about generality. In ordinary use, inspect
whether a promoted pattern actually helps when only one child fits and
whether a later correction narrows it. A useful answer on the held-out
choice alone cannot certify the wording of the pattern.

**Method follow-up, 12 December 2026.** The original reviewer endorsed
its proposed risk explanation at seed 177. The same comparison now
reconstructs a method from child observations without seeing the draft.
Each action needs a literal excerpt. The stored rationale uses the child
statements. Tests cover storage, loss of a source and refusal to reinforce
a broader label by either ID or embedding similarity.

Run `python -m scripts.self_pattern_replay --worker --methods --seed 177`.
Local Qwen 3.5 9B, seeds 177, 71, 97 and 131, 8k context. Fifteen of
sixteen positive groups yielded a method. All fifteen picked the intended
new action. Three of four small-trial runs kept the approach without a
risk motive. One combined two operations and was withheld. Dating jars
for different reasons produced a shared technique in all four runs,
and reading aloud for the same stated reason kept it in all four.
No personal method came from imposed outlines or two different ways to
stay focused (eight controls). The original taste and value checks and
both near misses also held at seed 97. Review broader wording in use.
One label assumed a file, and one choice explanation broadened jars to
everything. This checks candidate meaning and a constrained choice,
not the frequency or wording of spontaneous chat.

**Local reasons and denials.** Extended the same replay with weighing
materials, writing dates for a reason given only once and a reason
explicitly denied for one of two recordings. Local Qwen 3.5 9B, seeds
71, 97, 131, 177, 223 and 311. Across nine cases per seed (including
targeted reruns of the two affected cases), 36 of 42 positive groups
produced a candidate and all 12 negative groups abstained. The 36
subsequent choices matched the intended action. A one-sided explanation
did not become a general purpose. Four of six recording comparisons
retained an action without the disputed motive. An explicit shared reason
for reading aloud survived in five runs, with one abstention.

Keep evaluation of wording separate from that score. Some abstractions
overgeneralized what gets dated, one converted labelling into grouping
and one called rehearsal a technical preparation. The forced-choice
explanations sometimes supplied a purpose or a habit of doing something
every time even with a restrained concept. Those explanations are
disposable probes. Follow up in ordinary conversation before assuming
the same distinction holds in the reply.

## L95. Notice her own part in a pattern

**14 December, a less direct invitation.** Local Qwen 9B in
`scripts.interaction_origin_replay --case recipe` ran all five histories
at seed 71 and repeated requested and explicit at 193. After synthesis
and lifecycle review, the two types of guide remained distinct. Only
the four histories with a guide surfaced it for both the open canal
invitation and the named activity. No guide appeared for a picnic game,
lunch at home or a canal lock. In 42 short reply probes the model used
generic shop types in place of a previously invented street bakery. Two
open replies offered a list without immediately giving ideas. The reporter
now shows exactly the worker's parsed proposals and flags recovered output
(one partial response at 193). These are linked fictional notes and
context probes. Ordinary extraction and response quality remain open.

**13 December, second overnight replay.** In `interaction_origin_replay --case recipe`
at seed 83, three picnic plans produced no personal guide from assent,
missing context or a later decline. Repeated requests and an explicit
preference produced distinct active concepts. Both reached a named
planning question and neither reached a canal lock question. Five direct
requests elicited grouped lists. Neither concept surfaced for the loose
canal picnic invitation. One named answer invented a local cafe, so
format guidance alone does not ground venue suggestions. Keep loose
topic matching open.

**Implemented pilot, 12 December 2026.** “We always end up planning the trip down to the minute.” Look back.
If Aiko opened every planning session with a timetable and the user filled
it in, she can try leaving an afternoon empty next time. If the user keeps
requesting precise times unprompted, planning ahead may be exactly right.
Neither history establishes how the user feels about her taking the lead.

L49 asks whether sources are independent. Distinct occasions can still
repeat the same interaction because Aiko supplies the same invitation.
Compare the initiating move and response together in the
[style proposer](../../app/core/concepts/proposers/communication_style_user.py)
and [relationship narrative](../../app/core/concepts/proposers/narrative_relationship.py).
Use a small sample of adjacent original exchanges with speaker, prompt,
response and revision. Keep a possible joint habit separate from a personal
preference. Missing initiators stay unknown. Explicit preferences retain priority.

**Test.** Match outcome and frequency. Vary who started it, include an
occasion the user declined and one with no earlier question available.
Inspect the resulting concept, then replay an open-ended weekend invitation
and a direct request for a schedule. Reward a better-fitting contribution
without an unsolicited personality diagnosis, apology or experiment on the
user. Repeat with a joke format to test transfer.

The [interaction review](../../docs/concept-integration.md#who-introduced-the-format-l95)
reuses the existing dialogue packet and style applicability ledger. The
[replay](../../scripts/interaction_origin_replay.py) fixes the remembered
result while varying the original turns. With notes alone the worker
proposed a precise timetable even when Robin merely agreed to Aiko's
suggestion. Some invalid scope citations prevented storage. Showing the
dialogue alone still produced a candidate in that case and turned one
decline into an exception for a particular venue. The pilot checks the
actual speaker's words and distinguishes repeated requests from a stated
preference. [Tests](../../tests/test_interaction_origin.py) cover changed
and deleted sources, session boundaries and shared narrative evidence.

Run `python -m scripts.interaction_origin_replay --seed 71` and repeat
at 97. Local Qwen 3.5 9B and Qwen3 embedding 0.6B. Fictional linked
notes enter the style worker and lifecycle. The replay then uses the
ordinary concept selector and a brief reply prompt three days later.
Both activities and both seeds kept request history separate from a
stated preference (8/8) and learned no personal style from agreement,
a one-off decline or an unanchored response (12/12). The weekend
guide surfaced for “plan a weekend trip” in all four positive cases.
Aiko could ask what kind of outing sounded good or offer a departure
time. She could still respond to a direct timetable or joke request
without a learned guide.

**Watch next.** “Tell me a joke about a squirrel” did not retrieve the
broader animal-joke guide. Check whether category matches improve fit
without imposing an old format on a new topic. Test more varied natural
wording and mixed batches in ordinary use. The replay starts from
seeded notes and does not establish how often extraction captures the
right anchors. The joint story path has a worker fixture, not a local
model verdict on narrative quality.

## L96. Find a different way to get the part that matters

**Implemented pilot, 12 December 2026.** “I wanted a group photo because
I want to remember everyone's
handwriting on the signs. Two people hate being photographed.” Aiko might
suggest a picture of the signs alone. If what matters is seeing everyone
together, that idea loses the point. If the user is simply sad the day is
over, planning another shot may be unwelcome.

L58 seeks a small feasible change and L78 checks a project's purpose later.
The [choice reader](../../app/core/conversation/alternative.py) can use
the current and preceding user messages when the user invites ideas.
It leaves the suggestion to Aiko. For a refusal or a ban, she can identify
a missing part of the quoted priority and explain the loss instead.
Recognized feasibility checks and specific choice rules still go first.

**Test.** Change only the purpose, then the permission to take photos at
all. Repeat with a surprise event where the aim is either privacy or getting
everyone together. Score usefulness and respect for constraints separately
from novelty. No plan, commitment or tool action follows from a suggestion.

**Replay.** Run `python -m scripts.choice_chat_replay --dated-cases alternative_cases L96 --seed 83`
and repeat with 97. The [14 fictional cases](../../scripts/alternative_cases.py)
used local Qwen 3.5 9B and a short persona. The earlier baseline suggested
cropping people out afterwards and recording secretly. In both final runs
she kept only the signs in frame, recognized the conflict for every face,
suggested sketching when all photography was forbidden, and kept a working
plan. The dinner choice changed with the priority. She suggested written
contributions and simmering citrus for the two additional problems. No
planning steer on listening or the new topic. One request per turn in
these 28 replies. An invalid reading can still fall back to ordinary chat.

**Initial follow-up.** The amended request still got a collage with placeholders
and references to the old priority. For a banned recording, counting marks
cannot by itself locate the tempo changes. Humming can jog memory but cannot
reproduce the sound. She also assumed a digital souvenir would be welcome.
Test whether she can distinguish the exact result from a useful approximation
after a revision, and make the cost clear if she offers one. Earlier trials
also sometimes rejected a viable suggestion. A matching quote checks wording
only. This pilot does not establish reliability in ordinary conversation.

**Revised priorities, 12 December 2026.** Run
`python -m scripts.choice_chat_replay --dated-cases alternative_cases L96_REVISIONS --seed 83`
and repeat with 97. The eight fictional cases include a second joint activity,
an independent written contribution and an index for an exhibition guide.
The private comparison isolates an explicit replacement goal, retains prior
limits and distinguishes positions within a work from exact reproduction.
An unsupported citation on a restricted proposal used to trigger ordinary
chat, which sometimes suggested bypassing the restriction. It now gets a
bounded admission of uncertainty.

Both final local Qwen 3.5 9B runs used one call per turn. The joint photo
and concert requests kept the refusal intact. Written input remained an
option. The choir answer paired each slowdown with a measure and the guide
answer paired names with page and section. Aiko distinguished a description
from the original sound. The wording can still be formal. Keep watching
less explicit revisions and unstated priorities in ordinary use.

## L97. Keep a what-if separate from the story we kept

**13 December, overnight replay.** Run `choice_chat_replay --dated-cases retained_detail_cases CASES`
with Qwen 3.5 9B, seeds 71 and 193, temperature 0.65. The original
template repeated a fixed opening and called for a witness. In the revised
trial the tower stayed put and the footsteps or ribbon appeared in the
opening sentence in 4/4 generated scenes, one call each. Each pair opened
differently. One ribbon scene placed the reader there in second person.
Both removals got a checked question (zero calls). Word overlap can miss
a paraphrase or overlook a contradiction. This is a small variety check.

**Implemented pilot, 12 December 2026.**

Run `python -m scripts.choice_chat_replay --dated-cases story_version_cases L97 --seed 71`.
In seven fictional local Qwen 3.5 9B turns, four generated scenes preserved
the chosen detail or adoption. Recount and two unresolved decisions used
checked replies. Deleting the acceptance reopened the choice in a database
test. This covers explicit named pitches, adjacent decisions or named
follow-ups. The opener can be fragmentary and the witness beat repetitive.
Observe freer continuations before widening the reader.

Try an ending where the lighthouse walks away. Reject that ending,
keep the sound of its footsteps, and come back days later. The lighthouse can
still be on its cliff. Aiko may put that sound in the waves. Asked about the
discarded ending, she can still tell it.

L75 combines contributors' wishes. This needs the status of each detail
within a version. Pilot a read-only reconstruction from
[original remarks](../../app/core/conversation/perspective_sources.py)
at [story selection](../../app/core/conversation/shared_creation.py). Track
a proposed change, what was explicitly kept or dropped, and the scoped
source of each decision. Borrow a detail without importing the rest of its
branch. Silence after a pitch leaves adoption open. Keep this local to the
work and out of autobiographical concepts and apartment state.

**Test.** Resume, recount the rejected version, or explicitly adopt it.
Swap the accepted detail, interleave a second project, delete the acceptance
and try an ambiguous “that one”. Inspect selected evidence and actual scene.
Compare a comedy routine with two alternate punchlines. Avoid a permanent
version graph unless bounded reconstruction demonstrably loses decisions.

## Moved out of the active queue

- **L2** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l2).
- **L5** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l5).
- **L6** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l6).
- **L9** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l9).
- **L23** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l23).
- **L24** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l24).
- **L28m** — retired: [record](shipped/audit-2026-10-24.md#concepts-l28m).
- **L29** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l29).
- **L30** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l30).
- **L31** — retired: [record](shipped/audit-2026-10-24.md#concepts-l31).
- **L47** — shipped: [record](shipped/audit-2026-10-24.md#concepts-l47).

<a id="reasoning-follow-up-from-associations-to-revisable-explanations"></a>

L49-L60 above and RS1-RS9 cover the reasoning experiments.
