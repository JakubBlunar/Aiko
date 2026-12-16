# Aiko personality backlog

**Baseline audit 24 October 2026. Validation triage updated 22 November.** This index lists unfinished implementation,
explicit validation and deferred decisions. Completed write-ups live in [shipped](shipped.md); the
[migration audit](shipped/audit-2026-10-24.md) records completed slices and source checks. [Dated
review history](shipped/review-history.md) is reference, not a queue or current production
measurement.

28 Oct implementation update: L29b, L30a/RS2, L36, L50 and K106 now have the
[bounded concept/pattern rollout](../rollouts/concept-pattern-rollout.md). Live-model evaluation remains.

The 12 and 17 November reviews collected ordinary-use data for
[L22's checklist](concepts.md#l22-follow-up-post-restart-memory-quality-cohort-6-nov-2026).
Reflective producer-quality improvements are implemented, with ordinary-use validation under
[workers](workers.md#next-producer-quality-candidates-source-review-6-nov-2026).

**Status meanings:** open = proposed work absent; partial = named implemented slice plus a concrete
remainder; validation = implementation exists but a specific acceptance check remains; deferred = a
stated evidence/capability gate must be met. Opt-in or default-off implementation still counts as
implemented.

12 Nov follow-up: [the fresh ordinary-use review](../reviews/ordinary-use-review-2026-11-12.md)
resumes L22/worker quality, patterns/arcs and cue/surfacing checkpoints. Fresh data
exposed source-valid but semantically wrong interpretations across workers.
Admission/time/research/accounting fixes are implemented; model meaning fidelity,
positive structured-learning/arc cases and post-fix activation remain open.

15 Nov follow-up: the [worker review summary](workers.md#memorytime-quality-ordinary-use-follow-up)
uses a separate fresh cohort, closes an uncited-extraction bypass and adds bounded
promise, timing and reflection checks. Diary/research quality, missed useful
information and downstream semantic support remain open; no historical rows or
promotion thresholds were changed.

The [22 November closure record](shipped.md#22-november-2026-backlog-closures)
covers the two data-backed decisions, topic paging measurements and conversation
bridge verification. IDs are namespaced by area, including health versus
immersion H, concepts versus Live L, and performance versus plugin P.

On 22 November the [active index](#open-items-at-a-glance) contains 177 named
entries. Of those, 62 are open, 89 partial, 14 awaiting validation, nine
deferred, two in pilot and one in replay. This counts each domain entry once.
Checklists inside an entry and the separate workflow plan have their own scope.

Later additions include L58–L97, IM9–IM17 and IM19–IM22. Their current statuses appear below.

The [28 November evidence review](../reviews/worker-and-turn-evidence-2026-11-28.md)
closes P54 and updates the remaining checks for activity, hypotheses,
affective concepts, startup and the recent conversation pilots.

The [30 November review](../reviews/ordinary-use-checkpoints-2026-11-30.md)
closes K111 and P33. It also settles G8's repeated-write check and P7's
embedding-time measurement. Their remaining work is listed below.

## Where to start

- [Independent thinking and personal continuity](../reviews/independent-thinking-2026-12-16.md)
  records 50 follow-ups. Start with the missing account controls for J14,
  plural requests in RS2 and G9's distinction between a plausible explanation
  and a reported one. Keep the ranking comparison in shadow.
- The [15 December cognition queue](../plans/aiko-cognition-2026-12-15.md)
  has [decisions for all 90 investigations](../reviews/aiko-cognition-2026-12-15.md#decision-index).
  Check subsequent replays before treating a historical miss as current.

- [12 December review and suggested order](../reviews/companion-interaction-2026-12-12.md)
  covers L75 and thirteen experiments in thinking, interaction and expression.
- Source-to-answer reliability: H7/H44, K100/K107, L49-L52 and RS1/RS2/RS5.
- One competing optional contribution: K92/K93, G6 and P43/P50; preserve required repairs and permissions.
- Live lifecycle: L19-L24 before broader autonomy; source freshness and queue success are not delivery.
- User-visible new experiences: IM1/IM2 first; existing reading/research notes do not close IM3/IM4.
- Evaluate with T5/L55 alongside implementation. K97-K99/K102/K103 are shipped implementations with
  named checks under T5.

### Grounded memory and cognition

[Overlapping memory groups](../plans/typed-memory-groups.md) includes replay
comparisons, direct links and shadow results. The 16 December follow-ups
cover creative versions, editions, stated preferences and exceptions.

The [13 December review of 25 cognition pilots](../reviews/reasoning-contrasts-2026-12-13.md)
compares fresh wording, earlier sessions and immediately available evidence.
After L86, L91, L85, L74 and L78, a [second review of the remaining 20](../reviews/overnight-reasoning-2026-12-13.md)
tests new examples, including a blind reading for L83.

The [18 November review](../reviews/grounded-cognition-review-2026-11-18.md) traces
original turns through stored memories, topic digests, live concept support and
recorded selections. Pick up these slices in order of dependency. The digest fix
can run alongside capture work using isolated data.

1. [K100 — Preserve the meaning of important exchanges](patterns.md#k100-follow-up-preserve-the-meaning-of-important-exchanges).
2. [F4 — Validate and select topic digest claims at recall](awareness.md#f4-follow-up-validate-and-select-topic-digest-claims-at-recall).
3. [L22 — Review what surfaced concepts actually add](concepts.md#l22-follow-up-review-what-surfaced-concepts-actually-add).
4. [RS3 — Recall the particular episode the turn needs](reasoning-surfacing.md#rs3-follow-up-recall-the-particular-episode-the-turn-needs).

The [L49 retelling pilot](concepts.md#l49-follow-up-recognize-a-retelling-across-topic-clusters)
already distinguished callbacks, repeat events and ambiguous reports in fictional
histories. Broader paraphrases and ordinary chat routing remain open. For
[L46](concepts.md#l46-follow-up-test-competing-abstractions-on-an-unseen-choice),
compare mined parents with their children across new held-out occasions. The
first supplied story gave them equal scores on the configured worker route.
[L56](concepts.md#l56-recall-an-analogy-across-different-topics) stays in offline
replay. Its held-out cases still produced infeasible suggestions after the
analogy was withheld.
[L57](concepts.md#l57-ground-aikos-changing-interests-in-her-own-choices) and
[J14](moments.md#j14-remember-what-changed-after-a-misunderstanding) apply the
same evidence discipline to Aiko's development and the relationship.

The [22 November fictional local replay](../rollouts/concept-pattern-rollout.md#fictional-local-comparison-22-november-2026)
compares a scoped preference with repeated labels, checks which unanswered
curiosities were consumed, and traces an adopted name and a reported strategy
through extraction. The [runtime follow-up](../rollouts/concept-pattern-rollout.md#runtime-follow-up-on-the-same-local-models)
checks both activities, volunteered answers, declined names and an independent
booking through the updated paths. Ordinary-use validation remains open for
L22/L48/L50, H35, K106 and L36.

### Ordinary chat ideas and engineering checks

The [tools queue](#tools-and-developer-diagnostics) tracks archive navigation
and natural references to earlier conversations. The [performance queue](#performance-and-observability)
tracks startup and embedding measurements.

## Open items at a glance

### Architecture and code quality

- [A1](architecture.md#a1-typed-public-access-for-remaining-mcp-consumers) — **partial**: Migrate
  remaining MCP subsystem reads to typed public handles and ratchet the actual guard budget; the
  historical reach counts are stale.
- [A2](architecture.md#a2-public-database-connection-and-transaction-ownership) — **open**: Define a
  public connection/transaction contract and migrate private _get_conn consumers.
- [A3](architecture.md#a3-the-files-over-the-declared-budget--and-the-fact-that-they-grow) —
  **partial**: Continue splitting oversized owners when touched, especially prompt assembly,
  inner-life providers, concept synthesis and settings. Recount current files rather than reusing
  the historical inventory.
- [A4](architecture.md#a4-the-two-layering-inversions) — **open**: Resolve upward infra
  text/scheduling imports and decide the intended core-to-MCP protocol boundary before refactoring.
- [A5](architecture.md#a5-what-should-actually-gate-a-commit) — **partial**: Decide and implement
  hooks/CI and narrow React hook linting. Further Ruff rules remain optional. AGENTS.md supersedes
  the old full-suite-after-every-change proposal.
- [A6](architecture.md#a6-shared-provider-gate-and-error-frames) — **partial**: Standardize
  remaining provider gate/error frames while preserving distinct decline reasons, staging, protected
  blocks and prompt tiers.
- [A7](architecture.md#a7-general-settings-use-regression-guard) — **partial**: Add a general
  settings-use guard with explicit reserved/compatibility exemptions. Do not reopen the six resolved
  wiring bugs.

- [A9](architecture.md#a9-share-the-turn-completion-event-across-text-and-voice) — **open**.
  Keep the saved reply ID and delivery fields consistent across text and voice.

### Avatar and expressiveness

- [B3](avatar.md#b3-blink-rate-modulation-by-arousal-deferred-follow-up-to-b1) — **deferred**: Own
  or extend a safe blink interval setter, then modulate arousal without fighting wink gestures; no
  implemented arousal-controlled driver was found.

### Proactive and presence

- [C3](proactive.md#c3-persisting-last-fired-typed-cooldown-to-disk) — **shipped**. A committed
  typed proactive message carries its remaining cooldown across restart.
- [C6](proactive.md#c6-companion-mode--the-desktop-as-a-sensory-channel) — **partial**: Retain
  memories only after corroborated repeating patterns with a retention/redaction contract. UIA
  remains deferred pending process/performance/privacy design. Later grounded impulses and
  route-aware disclosure belong with Live L25/L27/L29.

### Awareness and grounding

- [F4](awareness.md#f4-source-cited-memories) — **partial**: Carry usable citation provenance
  through fact-check rewrites and remaining tool/document writers; add the general Memory-tab source
  badge/link. Metadata existence is not end-to-end citation coverage.
- [F11](awareness.md#f11-relevance-driven-memory-resurrection-latent-recall-from-the-archive) —
  **replay-tested**: Topic-return archive callbacks use relevance and source checks.
  Remains open for callback frequency in ordinary conversations. F15 shares its pacing.
- [F12](awareness.md#f12-attributable-user-side-memory-retention-credit) — **partial**: Design
  attributable user-side retention credit and decide tiers-disabled recording. Shared following-turn
  engagement is not item-level usefulness; coordinate H34/RS9.
- [F15](awareness.md#f15-memory-repair-requests----admit-the-hole-instead-of-getting-vaguer) —
  **implemented for practical details**. Aiko can ask once and update the
  source-linked memory from a clear answer. Observe timing and phrasing in ordinary use.

### Shared moments and boundaries

- [J1](moments.md#j1-multi-user-moments--participant-attribution) — **open**: Add participant
  attribution, scoped reads/UI and migration for implicitly attributed historical moments.
- [J2](moments.md#j2-exportable-timeline) — **open**: Implement a source-faithful Markdown/PDF
  export endpoint and UI action, preserving participant scope and deletion behavior.
- [J3](moments.md#j3-axes-aware-proactive-nudges) — **shipped**. Relationship context helps
  Aiko choose between open topics during an eligible pause.
- [J7](moments.md#j7-moment-signal-expansion-and-detector-statistics) — **shipped**.
  First-occasion and resolved-reaction screening with observable admission counts.
- [J12](moments.md#j12-explicit-relationship-preferences-and-boundary-propagation) — **partial**:
  Implement the 23 Oct extension: independent friend/flirty/romantic and affection-kind preferences,
  same-turn de-escalation, queued gesture/cue invalidation across clients, restart and paired
  checks. B7 removed touch dispatch gates, so the dial does not prove a universal hard touch cap.
- [J13](moments.md#j13-learned-nickname-adoption-and-reciprocity) — **partial**. Check who
  accepted a nickname. Recent permission can also inform a greeting, with an expiry.
- [J14](moments.md#j14-remember-what-changed-after-a-misunderstanding) — **pilot**.
  Carry a source-backed adjustment into the next relevant exchange.

### Integration and wiring

- [I9](integration.md#i9-mobile-and-pwa-acceptance-checks) — **validation**: Verify installed
  mobile/HTTPS update, offline fallback, keyboard/safe-area and voice behavior on target devices.
  Source/config and layout-state tests are not device E2E proof. Do not rebuild the mobile/PWA
  foundation.
- [I11](integration.md#i11-graduate-a-corroborated-belief-into-a-concept) — **open**: Define
  evidence-spanning graduation, post-promotion ownership and contradiction/retraction routing, then
  implement belief-to-concept promotion. Mood/repetition outcomes are not factual accuracy.

### Background workers

- [G5](workers.md#g5-self-tuning-cue-cooldowns) — **open**: Validate an attributable usefulness
  signal and armed denominators before bounded opt-in cooldown adaptation. Do not tune away topic
  mismatch or use copied turn engagement as item reward.
- [G6](workers.md#g6-per-provider-decline-attribution) — **partial**: Instrument remaining generic
  provider bailouts by failing family; preserve supply-versus-gate and error-versus-silence
  distinctions. Accurate final inclusion precedes learned selection.
- [G7](workers.md#g7-worker-prompt-budget-rollout) — **partial**:
  Roll out to other worker builders with their actual route/output limits and worker-owned reduction
  rules. The helper and summary cursor repair are already implemented.
- [G8](workers.md#g8-refresh-activity-summaries-when-an-existing-session-grows) — **validation**.
  Same-session summary growth verified in ordinary use. Verify interpretation
  runs again when a foreground session crosses five minutes.
- [G9](workers.md#g9-let-a-worker-remember-a-well-founded-abstention) — **partial**.
  [200 logged attempts yielded no writes](../reviews/cognition-2026-12-13.md#other-validation-gates).
  The local multi-source replay now separates independent clues. A screen-layout
  change can still be marked settled without a reason. Check ordinary use separately.

### Higher-order concepts and reasoning

[13 December review](../reviews/cognition-2026-12-13.md) covers L22, L29b, L36, L43,
L46, L48–L52, L94–L95, hunch generation and shadow ranking.

- [L4](concepts.md#l4-cluster-co-activation-signal) — **partial**: Optional window/gap-session axes
  and evidence-backed mood/arc/world joins remain. A sticky T1 day clause needs measured prefix
  stability.
- [L22](concepts.md#l22-concept-quality-evaluation--observability) — **partial**: Build held-out
  concept-quality cases and a repeatable precision/duplicate/register/promotion scoreboard;
  remeasure post-fix cohorts. Accounting fixtures do not establish concept extraction quality.
- [L29b](concepts.md#l29b-meta-narrative----an-arc-whose-steps-are-concepts) — **partial**: Validate
  source-verified temporal arcs for user, Aiko and relationship subjects in ordinary use; broader
  arcs and unsolicited surfacing remain separate work.
- [L30a](concepts.md#l30a-a-grounded-reason-for-hypothesis-uncertainty) — **partial**: Evaluate the
  new source-linked basis and uncertainty reason with the current model. RS2 retains broader
  evidence work; H7/H44 own actual ask/answer quality.
- [L30d](concepts.md#l30d-uncertainty-zones----explicit-known-unknowns-to-aim-curiosity-at) —
  **deferred**: Measure throughput, then trial important known-unknown inflow through the existing
  gap store. Empty kind/subject cells do not establish gaps; do not add supply to an unverified
  consumer.
- [L30e](concepts.md#l30e-invented-hypotheses----a-place-to-make-guesses-up-phase-b) — **partial**:
  Validate targeting, origin/kind outcomes and novelty after refutation; decide consistent
  multi-user/export/wipe semantics with concepts and disabled-invention TTL. The old
  universally-free/unread-origin claim is stale. H7/H44 own evidence quality.
- [L32](concepts.md#l32-behavioral-evidence-in-concept-importance) — **partial**: Evaluate
  attributable behavioral contribution to importance. L30d may reuse the existing context; its
  absence does not reopen the importance axis.
- [L33](concepts.md#l33-introspective-reflection----structured-self-questioning-that-feeds-concepts)
  — **partial**: Evaluate admissible outcomes and proposed hypothesis quality before broadening
  reflective probes. Eligibility is not correctness; alternative prose is not L53 causal testing.
- [L34](concepts.md#l34-concept-relation-taxonomy----edges-beyond-support--tension) — **partial**:
  Define proposed/exposed explains, exemplifies and conditional semantics end to end. Reuse L52
  rather than adding a second dependency truth store; source-linked why recall remains RS2.
- [L36](concepts.md#l36-strategy-layer----learned-approaches-distinct-from-beliefs) — **partial**:
  Validate the implemented source-cited, outcome-backed strategy pilot. Broader semantic transfer
  and outcome attribution remain unvalidated; engagement is not success.
- [L42b](concepts.md#l42b-neglect-guided-curiosity) — **deferred**: Inspect real neglect false
  positives before a bounded curiosity prior; retain relevance/privacy gates and do not ship from
  synthetic findings alone.
- [L43](concepts.md#l43-how-she-thinks-he-sees-her----the-second-order-self-model) — **partial**.
  Revisit explicit feedback on pre-event support, creative expression and independent views.
  Review ordinary use before expanding the situations.
- [L44](concepts.md#l44-outcome-grounded-per-domain-calibration) — **deferred**: Validate
  independent source-grounded outcomes and per-domain coverage before calibration. The ledger
  blocker is resolved; repetition/mood checks cannot be reported as factual accuracy.
- [L45](concepts.md#l45-remaining-gate-tuning-rollout) — **partial**: Complete staged
  lifecycle/generative rollout: align dormant/contradicted revival with kind gates, validate
  write-gate changes, then consider per-kind floors, coupled cosine bands and relevance telemetry.
  Global-floor revival branches remain.
- [L46](concepts.md#l46-validate-useful-depth-2-abstractions) — **validation**: Verify grounded
  depth-2 concepts actually reach T3 and inspect representative label quality. Structural depth
  tests do not establish useful abstraction.
- [L48](concepts.md#l48-validate-evidence-routing-and-duplicate-control) — **validation**: Evaluate
  deployed duplicate/reconsideration quality. The historical causal heading is retained for links,
  not as a verified mechanism; do not raise the evidence cap on that premise.
- [L49](concepts.md#l49-independent-evidence-and-protection-against-self-confirmation) —
  **partial**: Audit a consistent deployment, cover remaining writers/mutable sources, preserve
  observations lost by dedupe and distinguish independent episodes/upstream sources. Unknown history
  stays unknown; shadow is not enforcement.
- [L50](concepts.md#l50-context-scoped-claims-and-temporal-validity) — **partial**: Evaluate model
  behavior, broader factual scoping, erased quotation framing, scoped revival, historical coverage and
  temporal queries. Lexical support is not general entailment.
- [L51](concepts.md#l51-a-bounded-working-model-for-the-current-problem) — **partial**: Measure
  extraction-to-reply entailment, disconfirmation and resumption through corrections/topic changes
  before expansion beyond the pilot.
- [L52](concepts.md#l52-dependency-aware-revision-and-retraction) — **partial**: Extract
  semantically sufficient supports, cover other writers and decide historical backfill. Structural
  conjunctions/alternatives do not establish semantic sufficiency/independence; legacy claims remain
  untracked.
- [L53](concepts.md#l53-causal-explanations-and-counterfactual-checks) — **open**: Trial competing
  mechanisms with assumptions, differing predictions and a permitted disconfirming check; revise
  failed explanations and evaluate matched contrasts.
- [L54](concepts.md#l54-choose-evidence-by-how-much-it-can-change-a-decision) — **open**: Rank
  checks by discrimination and decision value, including retrieval/wait/silence; compare equal
  latency/conversation budgets rather than generating more questions.
- [L55](concepts.md#l55-evaluate-reasoning-independently-of-eloquence) — **partial**: Run repeated
  held-out extraction-to-reply, causal/counterfactual and post-guard fictional-testimony comparisons
  when inference is available. Count timeouts/failures; synthetic correctness is not naturalness.
- [L56](concepts.md#l56-recall-an-analogy-across-different-topics) — **replay**.
  Test whether one earlier case helps with a new situation under its current constraints.
- [L57](concepts.md#l57-ground-aikos-changing-interests-in-her-own-choices) — **pilot**.
  Review activity, voluntary returns and changes in choice patterns before surfacing them in
  Memory Story.
- [L58](concepts.md#l58-find-the-smallest-change-that-makes-a-plan-possible) — **pilot**.
  Check whether advice respects fixed constraints and identify the smallest permitted change.
- [L59](concepts.md#l59-reason-from-what-each-person-was-told) — **pilot**.
  Ordinary chat can answer from the information available to a named person.
  Check speaker attribution, corrections and natural use across longer stories.
- [L60](concepts.md#l60-compare-outcomes-on-the-basis-the-user-asked-for) — **pilot**.
  Distinguish totals, rates and missing observations in everyday comparisons.
- [L61](concepts.md#l61-hear-why-this-part-of-the-story-mattered) — **pilot**.
  Respond to a story's ending in light of what the user hoped for or cared about.
- [L62](concepts.md#l62-follow-a-story-told-out-of-order) — **pilot**.
  Follow flashbacks and answer about the moment the user asked about.
- [L63](concepts.md#l63-keep-track-of-which-backup-plan-applies) — **pilot**.
  Work out which plan applies and whether anyone has actually carried it out.
- [L64](concepts.md#l64-notice-when-two-people-mean-different-things-by-the-same-word) — **pilot**.
  Work out whether a disagreement comes from different meanings or different accounts of a fact.
- [L65](concepts.md#l65-judge-what-a-missing-clue-can-tell-you) — **pilot**.
  Check whether an event would have left an observable trace during the period in question.
- [L66](concepts.md#l66-find-an-option-that-works-for-the-whole-group) — **pilot**.
  Check each proposed option against the people who actually need to take part.
- [L67](concepts.md#l67-see-what-mattered-across-a-stretch-of-life-together) — **pilot**.
  Look back across topics and distinguish time spent, stated importance and shared experience.
- [L68](concepts.md#l68-practise-something-she-chose-and-see-whether-it-carries-over) — **pilot**.
  Let Aiko try a self-chosen improvement and see whether it appears in later work.
- [L69](concepts.md#l69-remember-what-each-of-us-brought-to-something-shared) — **pilot**.
  Trace a contribution from either person to an occasion when the other actually used it.
- [L70](concepts.md#l70-let-a-particular-experience-refine-her-taste) — **pilot**.
  Let an experience refine her taste and see how she chooses in a fresh case.
- [L71](concepts.md#l71-recognize-what-survives-a-change-of-routine) — **pilot**.
  See which part of a shared routine carried forward and what each person misses.
- [L72](concepts.md#l72-choose-what-she-hopes-they-will-carry-forward) — **pilot**.
  Draw on their shared history to name something she would enjoy doing together again.

- [L73](concepts.md#l73-notice-when-her-part-in-a-shared-activity-has-changed) — **pilot**.
  Recognize when the same activity asks her to play a different part.
- [L74](concepts.md#l74-judge-an-earlier-choice-with-what-they-knew-at-the-time) — **pilot**.
  Revisit a shared decision using the reasons available when they made it.
- [L75](concepts.md#l75-make-something-new-out-of-two-different-perspectives) — **pilot**.
  Combine two creative wishes. Separate factual updates can still be missed or reversed.

- [L76](concepts.md#l76-notice-a-milestone-hidden-in-an-ordinary-update) — **pilot**.
  Recognize a concrete step toward a goal the user actually set.
- [L77](concepts.md#l77-develop-an-eye-for-what-she-notices) — **pilot**.
  Let Aiko's earlier observations inform which detail she notices in a new scene.
- [L78](concepts.md#l78-recognize-when-a-shared-project-has-served-its-purpose) — **pilot**.
  Judge an unfinished shared project against the reasons it began.
- [L79](concepts.md#l79-try-an-idea-on-one-revealing-example) — **implemented pilot**.
  Try an idea on a concrete case and reconsider it when the speaker changes a condition.
  Ordinary-use validation remains open.
- [L80](concepts.md#l80-notice-the-work-behind-an-uneventful-day) — **implemented pilot; ordinary-use check open**.
  Give someone credit for the preparation they actually did when things went smoothly.
- [L81](concepts.md#l81-figure-out-what-a-shortcut-would-cost) — **implemented pilot; ordinary-use check open**.
  Notice when removing a chore would also remove something the user values.
- [L82](concepts.md#l82-follow-the-logic-of-a-joke-for-one-more-turn) — **implemented pilot; ordinary-use check open**.
  Build on the particular premise of a fresh joke and follow the user when they move on.
- [L83](concepts.md#l83-form-a-first-impression-from-the-thing-itself) — **implemented pilot; ordinary-use check open**.
  Discover a preference by attending to concrete details in something new.
- [L84](concepts.md#l84-let-a-good-argument-change-what-she-values-in-a-choice) — **implemented pilot; ordinary-use check open**.
  Weigh a reason someone offers and decide how much it matters to her.
- [L85](concepts.md#l85-loosen-an-opinion-when-its-supporting-example-falls-apart) — **implemented pilot; ordinary-use check open**.
  Reconsider how much one example can tell her while the answer is still open.
- [L86](concepts.md#l86-remember-whose-observation-changed-her-reading) — **implemented pilot; ordinary-use check open**.
  Recall what brought her around and who first pointed it out.
- [L87](concepts.md#l87-wonder-about-the-exception-in-a-familiar-pattern) — **pilot**.
  Let an unusual detail spark a question and bring it up when the conversation has room.
- [L88](concepts.md#l88-let-making-something-give-her-a-question) — **implemented pilot**.
  Discover something to wonder about through a choice she tried in her own work.
- [L89](concepts.md#l89-get-curious-about-the-judgment-inside-a-familiar-skill) — **pilot**.
  Notice a choice someone made by feel and ask about it when they welcome the subject.
- [L90](concepts.md#l90-recognize-a-clue-to-an-older-question-in-a-new-subject) — **implemented pilot**.
  Recognize when an unrelated story offers a possible answer to something she wondered earlier.
- [L91](concepts.md#l91-untangle-a-choice-made-out-of-consideration) — **implemented pilot**.
  Notice when each person has been trying to accommodate the other.
- [L92](concepts.md#l92-try-a-borrowed-idea-on-her-own-draft) — **pilot complete, promotion open**. Verify her drafts. Ordinary choice already tried the idea. Check passage-specific readback.
- [L93](concepts.md#l93-keep-the-association-when-the-explanation-changes) — **open after replay**. A guessed cause still sometimes supports an otherwise accurate taste.

- [L94](concepts.md#l94-discover-what-two-surprising-choices-have-in-common) — **implemented pilot**. Restore verifiable source pairs for tastes, values and pursuits before comparing patterns with the children alone.
- [L95](concepts.md#l95-notice-her-own-part-in-a-pattern) — **implemented pilot**. Distinguish an invited response from a request or preference. Watch mixed histories.
- [L96](concepts.md#l96-find-a-different-way-to-get-the-part-that-matters) — **implemented pilot**. Compare an invited alternative with the user's stated purpose and limits.
- [L97](concepts.md#l97-keep-a-what-if-separate-from-the-story-we-kept) — **implemented pilot**. Reconstruct a named pitch, decision and retained detail.

### Companion patterns

- [K12](patterns.md#k12-calendar-linked-anticipation) — **partial**: UI, recurrence/all-day events,
  cancelled-event restoration, sync/alarms, automatic extraction and real-model anticipation checks
  remain.
- [K19](patterns.md#k19-cold-start-companion-onboarding) — **open**: Implement a short
  conversational onboarding arc with explicit preferences/boundaries and evaluated cold-start
  exploration; shared-turn engagement is not cue-level approval.
- [K33](patterns.md#k33-cozy-mode--persistent-register-softening) — **open**: Add explicit
  persistent cozy-register state, controls and bounded auto-entry/exit across prompt/cadence/UI.
- [K40](patterns.md#k40-comfortable-silence--dont-always-fill-space) — **partial**: Evaluate
  inferred comfortable silence separately; brevity, elapsed silence or low engagement do not
  establish completion. Preserve owed repairs/results.
- [K41](patterns.md#k41-same-reply-mid-stream-self-correction-embedding-variant) — **open**: Add a
  validated stream-time contradiction check and bounded abort/continuation splice across
  transcript/TTS; measure cost/detection first.
- [K42](patterns.md#k42-multi-bubble-reply-bursts--texting-rhythm) — **open**: Implement opt-in
  bounded bursts with shared turn identity, delayed-bubble cancellation and delivery/memory
  attribution.
- [K49](patterns.md#k49-rare-earned-self-edit-cues) — **partial**: Evaluate a rare earned self-edit
  cue. Do not manufacture mistakes or claim markup is missing; over-polish detection was
  deliberately deferred after disfluency overuse.
- [K50](patterns.md#k50-typed-mode-delivery-pacing--the-missing-read--pause--type-beat) — **open**:
  Implement opt-in context-sensitive read/pause/type presentation and typed delivery metadata; test
  responsiveness without forced delay on urgent practical replies.
- [K62](patterns.md#k62-co-experience-companion--follow-a-showalbumbook-with-the-user) —
  **partial**: Canonical prefix-limited retrieval, albums, concurrent titles, implicit progress, UI
  and real-model spoiler tests remain; IM3 owns the shared reader.
- [K77](patterns.md#k77-candor-gate--can-i-be-real-with-you) — **partial**: Evaluate generated
  consent and offer-versus-delivery behavior. Broader concern/relationship candor needs
  evidence/calibration, which L44 does not yet supply.
- [K79](patterns.md#k79-hesitation-tell--typing-latency-as-a-signal) — **open**: Define
  privacy-preserving compose timing/baselines and evaluate a rare leave-space cue. Delay plus
  brevity cannot establish concealed feelings; timing need not transmit draft text.
- [K83](patterns.md#k83-the-right-to-decline--she-always-answers-and-thats-the-tell) — **partial**:
  Evaluate generated adherence, alternatives and asking again. Broader emotional requests, affect
  triggers and repair arc remain absent; distinguish chosen boundary from provider refusal.
- [K84](patterns.md#k84-calibrated-jealousy--the-risky-one-written-down-honestly) — **partial**:
  Evaluate no-guilt/no-carryover and boundary behavior. Unsolicited/absence-based jealousy is
  deliberately excluded, not planned missing work.
- [K92](patterns.md#k92-conversational-stance--one-decision-per-turn-not-ten-permission-slips) —
  **partial**: Convert eager legacy providers to non-mutating candidates; arbitrate essential
  handling with content and evaluate final inclusion/real-route quality. Judgment shadow is not
  activated; global arbitration is unfinished.
- [K93](patterns.md#k93-expand-substance-ranking-coverage-and-validation) — **partial**: Extend
  provider coverage and compare useful content at equal budgets. Coarse priors are not semantic
  quality or causal engagement credit.
- [K96](patterns.md#k96-one-shot-per-thought--in-turn-deliberation) — **partial**: Diagnose deployed
  NONE/valid-thought behavior, then measure admission/expression/answer and next-turn interference.
  In-turn effort selection and other experiments remain unimplemented; adapter tests do not prove
  the live failure fixed.
- [K100](patterns.md#k100-evidence-bound-memory-admission) — **partial**: Cover other writers;
  evaluate paraphrase entailment, useful retention and false durable writes. Two guarded writers are
  not graph-wide evidence admission.
- [K101](patterns.md#k101-route-an-unresolved-premise-to-a-bounded-next-step) — **partial**:
  Evaluate decisions/latency and consider bounded ask/tool/wait choices beyond recall;
  empty/disabled subsets stay closed.
- [K104](patterns.md#k104-cause-specific-feelings-and-mixed-emotions) — **partial**.
  Paired replays cover shared anticipation, unrelated good news, and a partially or fully
  tested worry across chats. Everyday use and indirect references remain open.
- [K105](patterns.md#k105-expression-follows-communicative-intent) — **partial**: Run
  semantic-selection/listening and interruption/timing comparisons including neutral controls;
  general intent-to-expression selection and new laughter synthesis are not implemented.
- [K106](patterns.md#k106-shared-shorthand-with-negotiated-meaning) — **partial**: Validate natural
  adoption, reference resolution and unwanted callbacks using the implemented scoped, source-linked
  shorthand path. Literal guards are not general semantic agreement.
- [K107](patterns.md#k107-provider-outcomes-are-not-character-evidence) — **partial**: Establish
  origin for ordinary text-only refusal, audit downstream promotion and evaluate route swaps/partial
  audio/cancellation/tool effects; streamed audio cannot be retracted and tool replay is not
  authorized.

- [K108](patterns.md#k108-let-the-user-teach-by-trying-a-fresh-example) — **implemented pilot**.
  Let Aiko try a user's convention on a new case and learn from the correction.
- [K109](patterns.md#k109-let-having-a-way-out-change-how-a-risk-feels) — **pilot**. A fallback can ease
  the particular worry it addresses.
- [K110](patterns.md#k110-enjoy-someone-elses-win-while-keeping-her-own-pick) — **pilot**. Share someone's
  delight while retaining her own taste.
- [K112](patterns.md#k112-miss-a-small-ritual-inside-a-welcome-change) — **pilot**. Notice what a change
  gives each person and what it takes away.
- [K113](patterns.md#k113-leave-the-reveal-to-the-storyteller) — **implemented pilot**. Let the speaker tell the best part.
- [K114](patterns.md#k114-own-what-happened-after-someone-tried-her-suggestion) — **implemented pilot**. Recognize her part in a suggestion's outcome.
- [K115](patterns.md#k115-find-another-home-for-a-line-she-cut) — **implemented, replay-tested**. A later work can carry a verifiable line from a discarded draft.
- [K116](patterns.md#k116-give-someone-a-moment-to-find-a-word) — **implemented pilot**. Leave room, offer a hint or supply the word according to what the speaker asked.
- [K117](patterns.md#k117-let-what-matters-to-aiko-shape-how-a-moment-feels) — **replay only**.
  The narrower reading noticed a shared draft but kept interpreting ordinary goodbyes. It tied concepts alone on held-out replies.

- [K118](patterns.md#k118-pick-up-her-own-story-where-the-listener-left-it) — **implemented pilot**. Ground a requested draft update in what the listener picked up.
- [K119](patterns.md#k119-think-inside-a-comparison-for-a-little-while) — **implemented pilot**. Use a temporary mapping, including an explicit correction.
- [K120](patterns.md#k120-leave-the-other-person-a-good-part-to-play) — **implemented pilot**. Leave the partner a turn in explicit improvisation.
- [K121](patterns.md#k121-know-which-reply-drew-a-reaction) — **implemented pilot**. Link clicks to surviving replies in conversation, direct recall and humor learning.

### Performance and observability

The [4 December review](../reviews/performance-2026-12-04.md) covers the
latest measured delays, completed checks and storage counts.

- [P56](perf.md#p56-locate-the-expensive-work-inside-graph-candidate-gathering) — **awaiting ordinary turns**.
  Graph stage timers and confidence filtering before source checks shipped. Measure the live breakdown.
- [P7](perf.md#p7-typed-mode-prefetch-parity-with-voice) — **open**: Add bounded cancellable
  typed-draft prewarm with explicit privacy/opt-out behavior. Composing status alone is not draft
  prefetch.
- [P11](perf.md#p11-measure-worker-reasoning-token-overhead-on-the-actual-route) — **partial**:
  Paired concept replay supports keeping reasoning off. Inspect the next ordinary-use cap
  with stream accounting. The [initiative replay](../reviews/performance-2026-12-04.md#who-initiates-a-clarified-request)
  closes the short request-and-clarification case.
- [P16](perf.md#p16-post-turn-inner-life-blocks-the-brain-loop) — **partial**. Eight additional
  post-turn stages and the residual are timed. Review fresh slow turns to locate the cost.
- [P26](perf.md#p26-lip-sync-rides-the-server-clock-not-the-playback-clock) — **partial**.
  Playback-owner metering covers desktop, Tauri and mobile. Device lag measurement remains open.
- [P31](perf.md#p31-audit--trim-the-baseline-system-prompt-25-30k-resting-floor) — **partial**:
  The grammar and handling cost review supports their current tiers. Use new note-size
  receipts to identify worthwhile individual edits.
- [P32](perf.md#p32-concept-maintenance-and-history-growth) — **partial**: Growth census complete.
  Measure worker-specific contention, define snapshot/event thinning and any remaining dirty-work
  refinements without discarding durable history. P34/P49 own retention decisions.
- [P34](perf.md#p34-unbounded-tables-messages-lance-mirror-concept_events) — **open**: Decide
  retention separately for authoritative messages, the Lance mirror and concept-event noise. Add
  reconciled index filtering/thinning only with explicit preservation/deletion semantics.
- [P43](perf.md#p43-105-blocks-no-arbitration----replace-the-aggressive-denylist) — **partial**:
  Complete-entry packing and accepted-only accounting shipped for the covered sources.
  Eager providers, owed replies and other families remain with P43, RS4/RS5 and G6.
- [P49](perf.md#p49-the-telemetry-ledgers-are-the-fastest-growing-tables) — **partial**.
  The 180-day trial retained every row. Keep full history at the current size and revisit
  expiry if storage pressure warrants it. Other aggregate costs remain open.
- [P50](perf.md#p50-finish-joint-handling-and-content-admission) — **consolidated**.
  The cap shipped. RS4/P43 track remaining handling work and P31 tracks frequent-note cost.
- [P52](perf.md#p52-concept-volume-and-topic-aware-continuity) — **partial**: Evaluate smaller
  concept caps and topic-aware carry-over with quality/token/cache controls. Historical
  29.6-line/8.5k-char figures are snapshots. [73 shadow comparisons](../reviews/cognition-2026-12-13.md#shadow-ranking)
  show no extra walks or actual carry. Keep the ranking in shadow.
- [P53](perf.md#p53-reconcile-the-memory-search-index-without-rewriting-it-on-every-boot) — **validation**.
  Measure full cold and warm startup. Unchanged-index reconciliation has its own benchmark.
- [P24a](perf.md#p24a-repair-the-stt-partial-read-and-recorder-lifetime-contracts) — **partial**:
  Add phrase/generation/revision/audio-coverage identity, bound/cancel finalization and check
  microphone behavior. The two-phrase real-recorder fixture exists.
- [P24b](perf.md#p24b-measure-end-of-user-speech-to-useful-audio-not-just-ttft) — **open**: Join
  input end, endpoint, final transcript, brain/tool/prompt, first speakable chunk, synthesis/PCM and
  scheduled onset by IDs. Respect clock mapping, count failures/underruns and compare p50/p95
  useful-answer onset rather than filler.
- [P24c](perf.md#p24c-make-endpointing-responsive-without-cutting-off-thinking-pauses) —
  **partial**. Pause thresholds use actual audio duration. Evaluate voiced evidence for
  short answers, negations, hesitations and noise before changing the minimum-start policy.
- [P24d](perf.md#p24d-finalize-the-already-fed-audio-once-keep-speculation-reversible) —
  **partial**: Validate PTT/concurrent-interim cancellation and cache
  freshness. In-memory finalization and speculative drafting remain experiments; provisional audio
  must not execute tools, consume cues, write memory or speak.
- [P24e](perf.md#p24e-release-a-useful-first-speech-chunk-before-the-whole-answer) — **partial**:
  The normal streaming branch still requires a parsed mood; add safe provisional readiness and a
  bounded complete-first-chunk policy without leaking tags or truncating numbers/filenames/negation.
  Preserve shared offsets and cancellation.
- [P24f](perf.md#p24f-stream-synthesis-not-merely-a-completed-waveform) — **open**: Implement
  incremental synthesis with first-PCM/error/cancel semantics while preserving cache/gate,
  gain/brightness/tempo and pacing parity; emitted chunks of a finished waveform are not incremental
  generation.
- [P24g](perf.md#p24g-tune-client-buffering-only-with-underrun-evidence) — **validation**.
  Mixed-rate chained clips retain their durations in the burst fixture. Measure idle and
  chained onset, underruns and jitter on devices before tuning the buffer.
- [P24h](perf.md#p24h-reduce-recovery-time-after-interruption-not-just-reply-onset) — **partial**:
  Measure cancellation through mic/STT/model/TTS/sidecar/client and new-turn recovery; exercise
  false interrupts and overlap. Full duplex/AEC remains immersion H7c.
- [P24i](perf.md#p24i-benchmark-modelprompt-cost-after-exposing-the-actual-waits) — **validation**:
  Benchmark warm/cold, tool/no-tool, short/long reply and cache conditions after stage tracing. Keep
  answer quality and interruption outcomes alongside latency; no automatic faster-model claim.

### Health checks of shipped behavior

- [H4](health.md#h4-the-cue-shelf-produces-well-and-spends-badly) — **partial**: Remeasure
  producer/renderer usefulness and echo-floor calibration with correct eligible/shown/used
  denominators. Do not lower gates merely to turn genuine misses into hits.
- [H7](health.md#h7-validate-the-grounded-hypothesis-answer-loop) — **partial**: Sample verified ask
  -> actual answer -> resolver reason -> applied update on a consistent deployment, including
  fictional/quoted/unclear negatives. An unscored ask does not prove an answer was missed.
- [H11](health.md#h11-the-prompt-tells-her-what-she-wont-do-45-more-than-how-she-feels) —
  **partial**: Compare instruction register/ratio and total volume on matching contexts; retain real
  boundaries. Do not pin unrelated affect merely to change the mix.
- [H14](health.md#h14-verify-negative-affect-concepts-reach-matching-context) — **validation**:
  Verify a genuinely negative user affective is created and reaches T3 on a matching-topic turn. Do
  not mint tender/tired context as dislike or lower global floors to manufacture a success.
- [H17](health.md#h17-calibrate-the-remaining-short-reply-gate) — **partial**: Decide and measure
  absolute-versus-relative short-reply calibration; no demonstrated shared-predicate defect remains
  beyond that follow-up.
- [H34](health.md#h34-echo-is-a-reliable-measure-and-it-is-not-a-measure-of-him) —
  **replay-tested for cue questions**. Observe how often explicit, source-linked reactions
  occur in conversation. Memory usefulness remains open under F12/RS9.
- [H35](health.md#h35-a-third-of-the-surfacing-ledger-cannot-be-scored-by-either-signal) —
  **closed**. The report distinguishes per-showing cue feedback, current pool state and
  cluster affinity, including counts for showings without a traceable outcome.
- [H44](health.md#h44-validate-graduation-evidence-after-the-loop-repairs) — **validation**: Verify
  source-linked independent confirmations and a valid graduated/merged result. A recorded exit alone
  cannot close this: an earlier audit found unrelated confirmations. Keep H7 evidence review and
  post-guard model revalidation; do not lower support bars.
- [H54](health.md#h54-topic_miss-at-95-of-eligible-declines-is-not-by-itself-a-starvation) —
  **validation**: Hand-check genuine same-subject near-misses with per-turn shelf/eligibility
  context. Separate never-shown, shown/ignored and true semantic misses; a dominant topic_miss
  percentage is not starvation.
- [H22-followup](health.md#h22-followup-distinguish-a-shared-ritual-from-a-timing-habit) —
  **deferred**: Decide and evaluate evidence that makes a repeated calendar slot a shared ritual; do
  not lower thresholds to manufacture names. Historical counts are not current.
- [H20-followup](health.md#h20-followup-fact-check-claim-selection-coverage) — **deferred**: Measure
  source-grounded sentence coverage and false-positive search cost, then decide whether to widen
  named-entity/measurement/date heuristics.

### Tools and developer diagnostics

- [D9](tools.md#d9-bookmark-a-past-exchange) — **open**. Reopen a bookmarked exchange from chat.
- [D10](tools.md#d10-show-what-changed-since-a-particular-conversation) — **validation**.
  Check ambiguous references, paraphrases and reported versus event dates in ordinary chat.
- [D11](tools.md#d11-rehearse-a-conversation-in-a-disposable-draft) — **open**.
  Rehearse an unsent exchange in a disposable preview.
- [D8](tools.md#d8-conversation-archive-recall-with-daily-overviews) — **partial**: Archive review UI
  and source-cited generated discussion summaries are implemented. Real-model recap/tool-selection
  checks, end-to-end latency/token measurements, semantic search, cross-day correction links and
  a cost policy for automatic historical generation remain.
- [D-approval](tools.md#d-approval-spoken--aiko-voiced-task-approvals) — **open**: Add opt-in
  conversational approval wording and unambiguous routing back to the pending task, preserving one
  decision across voice/UI. Do not resurrect timed escalation without a separate explicit policy.
- [DT2](tools.md#dt2-relationship-state-inspector--one-shot-consolidated-snapshot) — **open**:
  Implement one bounded consolidated snapshot and decide a read-only UI surface; do not duplicate
  store ownership.
- [DT3](tools.md#dt3-feature-flag-catalog--minimal-mode-preset) — **open**: Add a catalog with
  current/default/purpose and a reversible minimal-mode preset with explicit restore semantics.
- [DT4](tools.md#dt4-scenario--conversation-replay-harness) — **open**: Implement shared live-app
  replay with isolated state, seeded scenarios and block assertions; exact/model replay is not
  supplied by the short Live action tail.
- [DT5](tools.md#dt5-get_surfacing_outcomes--did-what-she-brought-up-land) — **partial**: Expose a
  consolidated per-turn trace, explicit whole-store coverage and wider inner-life read surface with
  denominators/shrunk estimates. Existing bounded receipts are a partial trace, not full coverage.
- [D7](tools.md#d7-anticipatory-routine-assistance--act-on-what-shes-learned) — **open**: Join
  high-confidence learned slots to one bounded routine-specific offer/preparation, with
  ignore/dismiss behavior and shared C6 intake; destructive work still needs normal approval.
- [D1-R](tools.md#d1-r-reminder-recurrence-and-os-notification-delivery) — **open**: Add explicit
  recurring rules and OS delivery/cancellation/dedupe. Keep recurrence/timezone policy and
  notification permissions separate from the one-shot tool.

### Testing and evaluation

- [T1](testing.md#t1-shared-fakechatclient--behaviorharness) — **open**: Build a reusable
  ChatClient-protocol fake and minimal real-collaborator BehaviorHarness. Do not assume no shared
  fixtures or no integration tests exist.
- [T2](testing.md#t2-end-to-end-behavioural-chain-tests) — **partial**: Add reusable worker -> cue
  -> final prompt -> parsed reply -> post-turn state chains through T1; existing local tests do not
  cover every behavioral chain.
- [T3](testing.md#t3-worker-registry-conformance--smoke--fault-injection) — **partial**: Add
  registry-wide uniqueness/readiness purity, seeded/empty-store repeat runs and LLM fault injection
  without booting live install state.
- [T4](testing.md#t4-prompt-build--tag-parse-contract-golden-tests) — **shipped**.
  Four golden turns connect assembled cues and handling to visible, spoken and saved output.
- [T5](testing.md#t5-llm-behavioural-eval-suite-separate-track-not-a-ci-gate) — **partial**:
  Complete repeated held-out/blinded multi-turn and listening comparisons listed below, with equal
  budgets, source correctness, silence/decline/failure controls and no live relationship mutation.
- [T6](testing.md#t6-determinism-seams-for-flake-free-chain-tests) — **partial**: Standardize seeded
  RNG injection across remaining workers and advance-clock/scheduler chain tests; keep narrative
  clock separate from real runtime timing.

### Immersion and shared activities

- [H2](immersion.md#h2-calendar--time-context-block) — **partial**: Add holiday proximity and
  explicit user-birthday anticipation through existing owners; do not build a second calendar or
  circadian clock.
- [H7](immersion.md#h7-listen-while-speaking--soften-the-half-duplex-turn-lock) — **partial**: H7c
  full duplex/software AEC and actual microphone/playback validation remain. Coordinate P24; the
  overlap ring is not full duplex.
- [H12](immersion.md#h12-aiko-initiated-intentional-gifts--she-leaves-you-something) — **open**:
  Implement intentional Aiko-to-user gifts with a real saved output/source, permission and rare
  grounded delivery; a narrated gift is not an artifact.
- [H23](immersion.md#h23-avatar-shared-moment-snapshot--she-sends-you-a-selfie) — **open**:
  Implement deliberate source-linked avatar snapshots, file lifecycle and user-visible sending; do
  not claim unseen or generated real-world photos.
- [H24](immersion.md#h24-occasion---season-aware-outfits) — **open**: Add explicit occasion/season
  mapping with user override, ownership and no repeated changes; do not confuse existing
  sleep/weather changes with occasion-aware selection.
- [H27](immersion.md#h27-co-presence-mode--in-the-room-not-in-conversation) — **partial**: Evaluate
  coherent quiet co-presence and add explicit joined-activity state via IM1; optional ambience is
  IM8. Live availability/delivery gaps stay L20/L24, not a second controller.
- [IM1](immersion.md#im1-shared-quiet-sessions) — **open**: Implement explicit
  start/pause/resume/leave/checkpoint state with zero inference during silence, restart-as-paused
  and no invented work or attendance reward.
- [IM2](immersion.md#im2-point-at-the-same-thing) — **open**: Attach one explicit text selection
  with source/revision/range, removable preview, bounded context and server-side
  scope/deletion/revision validation.
- [IM3](immersion.md#im3-a-shared-reading-place) — **open**: Build a shared-reader UI and
  permitted-prefix retrieval with IM2 selection, rewind invalidation and actual-route spoiler
  contrasts. Grounded idle reading alone is not shared reading.
- [IM4](immersion.md#im4-aiko-can-show-what-she-made) — **partial**: Add a stable versioned creation
  with draft/ready/failed state, exact referenced-revision opening, cancellation preservation and
  cross-session comparison. Research notes alone are not the full creation contract.
- [IM5](immersion.md#im5-make-something-together) — **open**: Implement a jointly edited bounded
  document with proposed versus accepted revisions, authorship, undo and stale-write protection;
  discussion does not authorize edits.
- [IM6](immersion.md#im6-keepsakes-with-a-real-origin) — **open**: Add explicit pin/open/delete with
  exact origins, scoped excerpts and source-deletion invalidation. Optional revisit needs
  consent/K12; export stays J2.
- [IM7](immersion.md#im7-a-small-game-at-the-same-table) — **implemented**.
  Play tic-tac-toe with Aiko in Together and return to the same board after a pause or reconnect.
- [IM8](immersion.md#im8-a-quiet-acoustic-setting) — **open**: Add an explicitly selected
  local/licensed loop with independent gain/mute/fades/ducking, single-owner playback and STT echo
  checks. No inference is needed.

- [IM9](immersion.md#im9-teach-aiko-how-to-say-a-name) — **implemented**.
  Preview and save how Aiko says a name while preserving its written spelling.
- [IM10](immersion.md#im10-keep-my-place-while-my-hands-are-busy) — **implemented**.
  Follow a supplied list by voice and keep the current step through questions and interruptions.
- [IM11](immersion.md#im11-pick-separately-and-reveal-together) — **implemented chat pilot**.
  Commit Aiko's favorite and her reason before revealing both participants' picks.
- [IM12](immersion.md#im12-take-a-noticing-walk-together) — **implemented text pilot**.
  Take one observation prompt on a walk and bring back a detail to talk about.
- [IM13](immersion.md#im13-lend-each-other-something-from-the-apartment) — **implemented for pencil sets**.
  An accepted loan changes which supplies Aiko can use while sketching.
- [IM14](immersion.md#im14-come-back-to-something-when-it-is-ready) — **implemented pilot**. A print dries between visits and signing remains optional.
- [IM15](immersion.md#im15-remember-where-an-action-stopped) — **implemented pilot**. Recall where watering stopped and recognize a resend.
- [IM16](immersion.md#im16-choose-between-two-uses-of-the-same-thing) — **implemented pilot**. Choose between saved sketches sharing a drying clip, or leave it free.

- [IM17](immersion.md#im17-distinguish-an-intended-action-from-a-completed-one) — **implemented pilot**. Ground replies in room results after Aiko chooses whether to act.

- [IM19](immersion.md#im19-let-an-ordinary-action-leave-a-creative-trace) — **open**. Let a shared action influence a real artifact.
- [IM20](immersion.md#im20-explain-something-by-moving-pieces-on-the-table) — **open**. Reason together by rearranging a scene.
- [IM21](immersion.md#im21-let-a-gesture-carry-the-whole-answer) — **implemented pilot**. Check quiet replies in live windows.
- [IM22](immersion.md#im22-give-aiko-room-to-invent-a-small-physical-action) — **implemented pilot**. Check variety and spoken narration in ordinary use.

### Live mode: remaining runtime work

- [L4](live-mode.md#l4-authored-ambient-motion-presets) — **deferred**: Wait for a real authored
  idle-life motion group before a preset menu. This is a rig capability limit, not policy prompt
  work.
- [L5](live-mode.md#l5-bounded-micro-and-earcon-delivery) — **open**: Add validated
  delivery_style/backchannel_delivery enums mapped through shared TTS/earcon controls, rejecting
  invalid text before synthesis.
- [L9](live-mode.md#l9-floor-manners-while-the-user-owns-the-floor) — **validation**.
  Observe the listening posture on the live rig while typing, speaking and yielding the floor.
- [L11](live-mode.md#l11-circadian-quieting-from-a-period-token) — **validation**.
  Observe the night and late-night breath and reaction changes on the live rig.
- [L13](live-mode.md#l13-glance-targets-from-an-allowlisted-present-set) — **validation**.
  Check live-rig timing and spontaneous glances during shared moments.
- [L14](live-mode.md#l14-return-and-reconnect-companion-beat) — **partial**.
  Check desktop return-glance timing and evaluate an equivalent signal for browser reconnect or activity resume.
- [L15](live-mode.md#l15-compact-policy-prompt-v2-keep-the-4b-reliable) — **partial**: Measure a
  compact actual-route prompt at equal decision quality, preserving schema/rails/menu. Temporal
  context is implemented; smaller sufficient input is not validated.

### Live initiative: remaining lifecycle work

- [L19](live-initiative.md#l19-explain-silence-across-the-entire-funnel) — **partial**: Add
  persistent/reportable pre-policy omissions, complete build/route identity and
  candidate-to-delivery joins with unknown states.
- [L20](live-initiative.md#l20-availability-is-not-window-focus) — **partial**: Add explicit
  away/DND, per-device capability/evidence/expiry and source-aware interruptibility; connection is
  not physical presence.
- [L21](live-initiative.md#l21-durable-intentions-short-lived-action-attempts) — **partial**:
  Persist intention/attempt/outcome ownership across reset, paginate fairly beyond bounded intake
  and model quiet/withdrawn/consumed states without renewing sources.
- [L22](live-initiative.md#l22-event-and-deadline-scheduling-with-a-liveness-guarantee) —
  **partial**: Provide restart-safe event/deadline scheduling with a demonstrated liveness/fairness
  guarantee; no policy call on every heartbeat.
- [L23](live-initiative.md#l23-a-compact-4b-deliberator-with-useful-choices) — **partial**: Run
  paired actual-route choices, compact input and useful alternatives; prompt fixtures do not prove
  the model chooses appropriate speech.
- [L24](live-initiative.md#l24-transactional-brain-handoff-and-honest-completion) — **partial**:
  Settle reservation/claim/dispatch/presentation/playback transactionally, preserve outcomes across
  restart/cancellation and handle consumed-but-undelivered cues. Queue success is not delivery.
- [L25](live-initiative.md#l25-grounded-impulses-and-a-connected-curiosity-ledger) — **partial**:
  Connect fresh result/source renewal and answer/use outcomes with explicit purpose; reuse
  K97-K99/H7 rather than creating a second curiosity ledger.
- [L26](live-initiative.md#l26-background-work-during-real-co-presence) — **open**: Use actual
  capture/inference load and declared worker cost/interruptibility to schedule bounded preparation
  during co-presence; an open mic is not GPU ownership.
- [L27](live-initiative.md#l27-an-extension-contract-for-producers-and-behaviors) — **open**: Define
  a small producer/behavior contract with ownership/freshness/purpose/cost and two real adapters;
  plugin worker/context lifecycle remains platform work.
- [L28](live-initiative.md#l28-learn-timing-and-interests-without-rewarding-pestering) — **open**:
  Learn only from attributable more/less/not-now/dismissal and source-linked use; separate
  unavailable/undelivered/unknown from disinterest and never optimize chat duration.
- [L29](live-initiative.md#l29-desktop-and-mobile-delivery-are-different-capabilities) —
  **partial**: Add per-device delivery capabilities/leases and cross-device attempt/presentation
  dedupe; explicit deployment posture is required and reachability is not audibility.
- [L30](live-initiative.md#l30-replay-and-rollout-are-part-of-the-architecture) — **partial**: Build
  shared DT4/T5 replay, actual-route comparisons and verified whole-build/route rollout identity;
  rotating logs alone are not a reproducible evaluation corpus.
- [L31](live-initiative.md#l31-later-pilot-permissioned-email-assistance) — **deferred**: After
  platform/durable-job work, pilot permissioned read-only email with explicit account/data/operation
  scope; provider integration and sends are not implemented.

### Reasoning Surfacing

- [RS1](reasoning-surfacing.md#rs1-establish-an-end-to-end-reasoning-attention-and-cost-baseline) —
  **partial**. A typed baseline traces two synthetic facts through retrieval,
  assembly and reply. Broader reasoning, cost and voice comparisons remain open.
- [RS2](reasoning-surfacing.md#rs2-preserve-evidence-identity-through-concept-recall-and-compact-context)
  — **partial**. Recall can cite the original and corrected requests for one
  documented change. Isolated replays cover formation from conversation, tool
  choice, a separate activity and a missing original. Immediate corrections
  in a single extraction batch can still lose an original. Check plural
  requests, longer chains and ordinary conversations.
- [RS3](reasoning-surfacing.md#rs3-select-a-sufficient-working-set-for-the-current-question) —
  **partial**. Local chat replays cover episode clarification and corrected show progress.
  Check wider phrasing and source selection in ordinary conversation.
- [RS4](reasoning-surfacing.md#rs4-admit-optional-cues-jointly-with-their-handling) — **open**.
  Exact handling floors tested for two families. Compare competing offers and joint admission.
- [RS5](reasoning-surfacing.md#rs5-commit-t3-accounting-from-complete-final-evidence-bundles) —
  **open**: Commit T3 accounting from complete final evidence bundles
- [RS6](reasoning-surfacing.md#rs6-trial-a-bounded-automatic-reasoning-tool-before-speech) —
  **open**: Trial a bounded automatic reasoning tool before speech
- [RS7](reasoning-surfacing.md#rs7-reuse-stable-evidence-without-freezing-stale-conclusions) —
  **open**. Warm retrieval respected source withdrawal. Measure full prompt reuse and latency.
- [RS8](reasoning-surfacing.md#rs8-compare-explanations-through-discriminating-evidence) — **partial**.
  Aiko can choose a technical check, invent a sample or compare past examples
  across domains. Interacting causes and support sets remain open.
- [RS9](reasoning-surfacing.md#rs9-learn-usefulness-without-rewarding-repetition-or-confidence-theatre)
  — **open**: Learn usefulness without rewarding repetition or confidence theatre

- [RS10](reasoning-surfacing.md#rs10-let-two-kinds-of-reasoning-inform-one-answer) — **open**.
  The combined story and evidence pilot held on a second model. Broader tasks,
  arbitration and first-audio cost remain open.

### Plugin System

- [P3](plugin-system.md#14-implementation-roadmap) — **open**: Versioned descriptors,
  disposal/ownership and scoped grants
- [P4](plugin-system.md#14-implementation-roadmap) — **open**: Bounded discovery, exact selected
  schemas and no full-menu fallback
- [P5](plugin-system.md#14-implementation-roadmap) — **open**: Durable steps/leases/waits/budgets,
  effect journal and result outbox
- [P6](plugin-system.md#14-implementation-roadmap) — **open**: Hosted worker/model/storage lifecycle
- [P7](plugin-system.md#14-implementation-roadmap) — **open**: Read-only source and mail capability pilots
- [P8](plugin-system.md#14-implementation-roadmap) — **open**: Supervised processes, packaging and
  approved external writes

## Product surfaces (11 December 2026)

Chat, library, trust, the turn path, then a second pass over work, shell,
egress, and the room. Full write-ups are in
[product surfaces](../plans/product-surfaces.md). TTS engines and the Live2D
rig are not in this set. Start at
[first pass](../plans/product-surfaces.md#where-to-start) or the
[second-pass clusters](../plans/product-surfaces.md#second-pass).

### Chat

- [UX1](../plans/product-surfaces.md#ux1) — **closed**. Disconnect releases Stop and marks a partial reply. Reconnecting to the same conversation merges the saved transcript and reloads a continuing turn on completion. Verified with isolated sockets for both offline completion and resumed generation, including a late duplicate proactive event.
- [UX2](../plans/product-surfaces.md#ux2) — **closed**. Each send has a session-scoped ID saved atomically with the user row. The sending tab can retry the same text and uploaded references after a drop or reload. Verified lost requests, lost acknowledgements, uncaptioned attachments and intentional repeats through the queue, WebSocket and Chromium.
- [UX3](../plans/product-surfaces.md#ux3) — **closed**. Model failures clear the status and leave an alert with the partial reply. Failed tool chips retain their preview, reconnects are labelled, and history and session fetch failures show toasts. Verified each path in Chromium, including the tool linger timeout.
- [UX4](../plans/product-surfaces.md#ux4) — **closed**. Jump to latest is available while reading earlier messages, including when a new reply arrives.
- [UX5](../plans/product-surfaces.md#ux5) — **closed**. Each conversation owns its draft text, staged upload references and in-flight upload state. A matching echo clears only the submitted version. Verified switching, reload, an upload completing in the background and late acknowledgements in Chromium.
- [UX6](../plans/product-surfaces.md#ux6) — **closed**. Edit latest uses the existing retry, preserving the original row and attachments. Copy and Quote work on transcript text. Verified conflict and rollback paths, queued and direct generation, and the controls in Chromium.
- [UX7](../plans/product-surfaces.md#ux7) — **closed**. Completed replies and failures announce once. Keyboard focus follows Send and Stop, Escape stops generation, and touch and keyboard reveal bubble actions. Verified in isolated Chromium, including quiet streaming and reduced motion.
- [UX8](../plans/product-surfaces.md#ux8) — **closed**. Chat shows remote playback, local mute and microphone ownership. The greeting identifies the browser or desktop mic.
- [UX9](../plans/product-surfaces.md#ux9) — **closed**. The sidebar confirms the active chat and clears it over HTTP. A stale selection or failed request surfaces an error.

### Library and setup

- [UX10](../plans/product-surfaces.md#ux10) — **closed**. Memory rows show friendly labels, original kind and dates, and open the cited message. Archive changes only the tier. Forget asks for confirmation and offers an eight-second undo. Verified the full review and retirement flow at phone width, plus memory and archive route tests.
- [UX11](../plans/product-surfaces.md#ux11) — **closed**. Knowledge previews the first chunk without indexing, shows indexed dates and actual coverage, and lets the person replace a selected edition, keep both or confirm removal. Isolated REST, LanceDB and browser checks covered same-title siblings, partial coverage and failed replacement recovery.
- [UX12](../plans/product-surfaces.md#ux12) — **closed**. Search and local calendar day apply before pagination. Pursuit notes have a badge, and archiving lowers recall priority while preserving the entry. Verified the HTTP filters, durable tier change and phone-width controls.
- [UX13](../plans/product-surfaces.md#ux13) — **closed**. Find a setting opens the matching area and focuses the control. Memory and Diary save memory enablement and explain the restart for extraction and embedding. Checked both recovery paths in desktop and mobile Chromium layouts.
- [UX14](../plans/product-surfaces.md#ux14) — **closed**. Both probe paths classify provider errors. Routes explains automatic context, shows a targeted next step and identifies the short test on success.

### Ownership and safety

- [SF1](../plans/product-surfaces.md#sf1) — **closed**. Network binds require pairing for REST, private files and WebSockets. The published MCP listener accepts the operator key. Isolated browser and desktop-origin checks covered pairing, attachments and reconnects.
- [SF2](../plans/product-surfaces.md#sf2) — **closed**. The offline companion command holds the same writer lock as app startup, snapshots SQLite and recall vectors, and verifies a versioned manifest before restore. On disposable installs, recall, documents and attachments survived a round trip, and interrupted replacement resumed before startup.
- [SF3](../plans/product-surfaces.md#sf3) — **closed**. Chat deletion offers JSON and Markdown export, removes transcript search and affected outlines, and lets people separately erase memories and diary entries citing the chat. The private-text diagnostic switch controls full turn replies. Isolated API, storage and browser checks covered the choices and deferred vector cleanup.
- [SF4](../plans/product-surfaces.md#sf4) — **closed**. Tools shows the registered conversation capabilities, active search provider, connected browser, available folders with access scope and the running chat client’s destination. Isolated REST and phone-width Chromium checks covered runtime changes and both local and remote chat.
- [SF5](../plans/product-surfaces.md#sf5) — **closed**. Book rows accept passages, units and credits, preserve read progress on appended text and reject stale edits. Reading and room summaries use their existing bounded views.
- [SF6](../plans/product-surfaces.md#sf6) — **closed**. The owner can save a local quiet window. Due reminders still persist exactly once as silent system messages and wait in the panel until marked seen. Verified restart, same-day and overnight boundaries, active Live speech, owner isolation and phone-width controls.

### The path a turn takes

- [AR1](../plans/product-surfaces.md#ar1) — **closed**. A cold-start regression runs the normal web entry and requests health and readiness over loopback while the fictional chat model is still warming.
- [AR2](../plans/product-surfaces.md#ar2) — **closed**. Every socket has one ordered JSON writer, including direct replies and hello. Handshakes carry increasing epochs. An interrupted turn pages forward from the last saved message ID. Verified slow and fast sockets, disconnect cleanup, real handshakes and a 202-row reconnect in Chromium.
- [AR3](../plans/product-surfaces.md#ar3) — **closed**. A web timeout requests cancellation and silences that stream while the original queue future retains its socket guard. Verified late tokens are ignored and a returning or failing consumer produces exactly one terminal event.
- [AR4](../plans/product-surfaces.md#ar4) — **closed**. Shared local reply generation and tool selection take the next free slot at user-blocking priority. Tested an occupied gate, a queued worker, the full stream lifetime and independent routes. Chromium verified the wait and generating status in chat.
- [AR5](../plans/product-surfaces.md#ar5) — **closed**. All user override writes advance a persisted revision, including atomic replacements and migrations. GET settings and socket hello return it. PATCH checks unsupported fields up front and reports HTTP 400 before applying a mixed request. Isolated concurrent writes, reloads and normal REST and socket paths passed.
- [AR6](../plans/product-surfaces.md#ar6) — **closed**. The shell can reach health during warmup. The chat status and `/api/ready` report missing models, warmup errors, unavailable retrieval, a stopped brain loop and failed or timed-out replies.
- [AR7](../plans/product-surfaces.md#ar7) — **closed**. The existing turn log counts failed provider calls by name, including calls during aggressive reassembly.
- [AR8](../plans/product-surfaces.md#ar8) — **closed**. The socket queue has byte and frame budgets. Slow-send tests cover cancelling an in-flight clip, dropping an unsent clip, preserving the other stream and bounded cancellation.

### Work (second pass)

- [WK1](../plans/product-surfaces.md#wk1) — **closed**. Work shows the operation and its redacted fields with three explicit decisions. Settings lists revocable session grants.
- [WK2](../plans/product-surfaces.md#wk2) — **closed**. Have her do this starts work from a saved user message and opens the drawer. Chat and button share one admission. Settings controls startup.
- [WK3](../plans/product-surfaces.md#wk3) — **closed**. The drawer copies the full saved answer, links checked quotes to their steps, and opens source on demand.
- [WK4](../plans/product-surfaces.md#wk4) — **closed**. The strip and Work count retain the latest root needing review until opened or dismissed.
- [WK5](../plans/product-surfaces.md#wk5) — **closed**. A safe unsuccessful read can open one fresh attempt with its original request and guidance. Possible writes and cancellation have explicit warnings.
- [WK6](../plans/product-surfaces.md#wk6) — **closed**. Work detail shows overdue heartbeats and the unavailable skill. Manual resume checks its current availability.
- [WK7](../plans/product-surfaces.md#wk7) — **closed**. Paused work shows its deadline. Expired work can be closed explicitly or safely restarted through the fresh-attempt path.
- [WK8](../plans/product-surfaces.md#wk8) — **closed**. The drawer shows usage against all four limits and the extension the runner can grant.

### Shell (second pass)

- [SH1](../plans/product-surfaces.md#sh1) — **closed**. Mobile chat and setup follow the visual viewport, reserve safe areas and scroll long onboarding cards.
- [SH2](../plans/product-surfaces.md#sh2) — **closed**. Setup and Settings capture the browser’s native install offer, explain insecure origins and support manual home-screen installation.
- [SH3](../plans/product-surfaces.md#sh3) — **closed**. Failed browser navigation opens an offline page with device-network status and Retry. Open chat also responds to network changes.
- [SH4](../plans/product-surfaces.md#sh4) — **closed**. The notification drawer explains its window scope and restores the last 50 entries and their unread count after reload.
- [SH5](../plans/product-surfaces.md#sh5) — **closed**. The phone header and desktop tray show the shared presence fold and can hold it away across windows or resume automatic focus. Multi-socket reconnect/disconnect checks, a 320px browser, desktop IPC and the Windows Rust tray code covered the control.
- [SH6](../plans/product-surfaces.md#sh6) — **closed**. The tray can bring either window to the pointer display, falling back to the primary work area. The persona defaults on top and restores a saved off preference. Verified native compilation, monitor geometry and preference reload. Physical monitor removal remains a device check.
- [SH7](../plans/product-surfaces.md#sh7) — **closed**. Diagnostics displays the loaded backend revision, web build and shell. The production worker is stamped for each build. Chromium verified that a replacement offers an explicit reload and first installation stays quiet.
- [SH8](../plans/product-surfaces.md#sh8) — **closed**. The connection badge retains the launch error through socket retries until hello. Startup guidance reflects the platform, and the crash screen reports delivery status. Verified handshake recovery and a failed crash POST in Chromium.

### Privacy and egress (second pass)

- [PR1](../plans/product-surfaces.md#pr1) — **closed**. Both bundled npm servers use exact versions, lock digests and SHA-512-verified dependency trees. Settings discloses the operating-system account and signed-in Chrome access. Isolated activation rejected changed package bytes and a modified lock before launch.
- [PR2](../plans/product-surfaces.md#pr2) — **closed**. Remote read-only annotations grant no host permission. Debug calls create ordinary generation-bound Work tasks. Checked a signed-in snapshot stand-in, stale approval, per-tool session grants and a stored completion receipt.
- [PR3](../plans/product-surfaces.md#pr3) — **closed**. LLM routes names active off-device destinations and the data each receives. Embedding changes use the provider catalogue and require permission for non-loopback hosts. Worker and live policy permissions are independent, revocable and checked at generation. Verified isolated request, settings reload, retargeting and browser paths.
- [PR4](../plans/product-surfaces.md#pr4) — **closed**. The desktop collector and backend use the same title filter for URLs, hosts and absolute paths. Awareness Settings explains worker access.
- [PR5](../plans/product-surfaces.md#pr5) — **closed**. Weather names its endpoints and supports optional rounding for home lookups.
- [PR6](../plans/product-surfaces.md#pr6) — **closed**. Tools manages the write-only search key and provider, shows missing-key fallback, and discloses file-backed credentials.
- [PR7](../plans/product-surfaces.md#pr7) — **closed**. Diagnostics keeps reason codes while hiding private previews by default. A persistent switch restores private text for debugging. Crash reports and dumps rotate and the clear action targets standard diagnostic files. Verified both switch directions, fictional sentinels, and database preservation.
- [PR8](../plans/product-surfaces.md#pr8) — **closed**. Plugin cards explain retention. An owned step can delete its saved source, and browser jobs omit raw accessibility snapshots.

### World and together (second pass)

- [WD1](../plans/product-surfaces.md#wd1) — **closed**. Reminders return to their source chat and keep a delivery and cancellation history.
- [WD2](../plans/product-surfaces.md#wd2) — **closed**. Manage local one-off appointments from Settings and enable Aiko’s calendar tool there.
- [WD3](../plans/product-surfaces.md#wd3) — **closed**. Edit, archive, and restore goals with evidence-checked progress in Settings.
- [WD4](../plans/product-surfaces.md#wd4) — **closed**. Together opens retained evidence for tagged and detected moments, rejects invalid dates and reports the last recorded movement of each relationship score.
- [WD5](../plans/product-surfaces.md#wd5) — **closed**. Idle-life review shows room item names and recorded decision reasons.
- [WD6](../plans/product-surfaces.md#wd6) — **closed**. Cancel a scheduled gift before delivery.
- [WD7](../plans/product-surfaces.md#wd7) — **closed**. Belongings marks weather decor, and the weather panel distinguishes waiting, last success and failed refreshes.
- [WD8](../plans/product-surfaces.md#wd8) — **closed**. Reading advances a supplied passage through the household action and Make tea uses the station and a real vessel. Belongings shows remaining portions. Checked stale and repeated requests, an empty station, and the Chromium book picker.

## Keeping it current

Move completed narratives to shipped and leave only a short pointer in the domain file. A partial
item must name its implemented slice and exact remainder; put shared validation in T5/L55 with the
affected IDs. Retired proposals are not shipped features. Re-read dependencies at closure, preserve
stable links and run [check_backlog_links.py](../../scripts/check_backlog_links.py) over docs and
rules. Use focused/affected tests for code changes and run npm run lint; a full suite is not the
default completion gate.
