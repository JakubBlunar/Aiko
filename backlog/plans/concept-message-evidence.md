# Original conversation as evidence for concepts

Design review, 3 December 2026. **Recommendation:** give every concept family access to
original dialogue in its existing synthesis pass. Let the synthesizer decide which
words bear on its proposed claim. Let the dependency ledger decide whether those
words are still available, belong to the cited exchange, and have already counted.
Aiko can form a tentative interpretation, decline to form a concept, or keep one
grounded entirely in her own actions.

## What the archive can supply

I examined all 172 concepts created from 28 November through 2 December UTC in a
read-only SQLite snapshot. For each positive direct evidence edge from a memory,
moment or cluster representative, I followed the memory's source message ID and
admission source IDs. I also looked for an admission evidence quote that still
appeared literally in its referenced message. Counts are concepts with at least
one match, regardless of the speaker.

| Subject | Concepts | Reachable original message | Literal admission quote | Only concept premises |
| --- | ---: | ---: | ---: | ---: |
| About Aiko | 132 | 47 | 22 | 14 |
| About the user | 38 | 22 | 15 | 6 |
| About the relationship | 2 | 0 | 0 | 2 |
| Total | 172 | 69 | 37 | 22 |

Following one more level changed the picture. Ten of 12 generalizations reached a
message through at least one child. None reached one through every child by this route.
Six had the same message reachable through different children. All ten tensions reached
at least one message, eight through every child, and four had overlapping message IDs.
This measures possible inspection paths through stored edges. A child can be stale,
a quote can be attributed to the wrong actor, and two different messages can recount
one occasion. The scan omits other receipt formats and historical cluster members.
The [source review](../reviews/concept-foundations-2026-12-03.md) separately checks
meaning, including a school-use report assigned to the wrong person.

## Where to integrate

1. **Offer the evidence once, before generation.** The 26 registered proposers cover
   15 input populations. The synthesis routing wrapper already collects dated source
   context and generation-time revisions. Extend that packet with a few relevant
   speaker-labelled clauses. Cover direct memories, members selected from the current
   cluster, shared moments, ordered candidates, and surviving supports of child
   concepts. Keep a per-pass cache and batch the SQLite reads. Store exactly which
   member and source version were shown. A representative identifies a cluster for
   lookup but cannot reconstruct which member said what. [Registry](../../app/core/concepts/proposers/__init__.py) · [Routing](../../app/core/concepts/concept_synthesis_routing.py) · [Dated context](../../app/core/concepts/longitudinal_context.py)
2. **Allow a message to originate evidence.** Following existing memories alone
   would permanently miss a telling remark the extractor skipped. In the existing
   due pass, offer a bounded set of relevant, newly committed user/assistant turns
   alongside linked sources. Reuse session-scoped archive lookup for an explicitly
   referenced earlier exchange. Start with linked sources and measure this additional
   route separately. Choose by relevance to the family and open question. Mere
   recency, embedding proximity or adjacency earns no support. If a family has only
   new dialogue and no eligible old input, it needs a dirty-input signature and a
   dispatch path that can reach its proposer without a cluster. Advance bounded
   per-family progress after successful consideration, including a deliberate empty
   answer. Keep cancellation, retries and idle work inside the existing scheduler budget.
3. **Bind the interpretation to what was actually shown.** Give each offered clause
   a short local handle. A proposal can cite handles for the statement, its needed
   context, and a qualification or counterexample. Construct the durable references
   on the server. Keep the reply together with the preceding question when its meaning
   depends on that question. Keep speaker, described actor, report time and event time
   separate. A person can quote someone else's preference, describe a fictional scene,
   or say what they planned to do. The synthesizer judges meaning from the exchange.
   The writer checks handles, roles, revisions, scope and receipt integrity. Bind citations
   during proposal parsing. The routing wrapper currently matches raw outputs by label
   or reinforcement ID plus rationale, which can be ambiguous or absent for fallback
   proposals. Never transfer one output's citations to another. [Proposal contract](../../app/core/concepts/proposers/base.py) · [Clause and revision checks](../../app/core/memory/observation_receipts.py)
4. **Persist complete alternatives through the existing ledger.** Add a versioned
   support-set representation that can qualify a premise with a message, or make
   an exchange a direct premise. Record the session, message ID, speaker, message
   revision and span location/hash for each required clause. Retrieve the text from
   the original row on demand. The current receipt convention hashes role, content and
   session. Include the recorded timestamp when time matters. Index typed message
   dependencies for reverse lookup without treating every index edge as evidence.
   Keep the existing record format readable. [Dependency ledger](../../app/core/concepts/concept_dependencies.py) · [Source receipts](../../app/core/memory/shared_shorthand.py)

For example, Aiko asks “For the street maps or for the posters?” and hears “Only
the maps.” Both turns are necessary to interpret that reply. A later “I prefer
compass directions on street maps” can independently support the same scoped
claim. The dependency expression is **(question AND reply) OR later statement**.
The two-turn exchange supplies one reported observation. A memory extracted from
it adds no second observation. If a concept relies on the extracted memory's
interpretation as well, keep that memory in the same conjunction. If the original
sentence suffices and was independently admitted, a later memory rewrite need
not invalidate it. When a claim requires recurrence, retain the occasions it
requires in one sufficient set.

Simply adding message IDs to `CandidateProposal.evidence` would break this
example. The ledger currently accepts concept, memory, moment and cluster nodes,
and converts ordinary set-model inputs into separate alternatives. Discovery and
some reinforcement paths count typed edges. Generalization depth expects concept
premises. A typed message needs its own lookup and fingerprint, and an exchange
needs separate rules for dependency membership and evidence counting. Derive
confidence inputs from valid observation groups. Keep historical edge counts as
diagnostics. Deduplicate original message roots across memories, digests and child
concepts. Separate reports about the same event can establish another account
without establishing recurrence. Keep uncertain occasion identity explicit. [Synthesis writes](../../app/core/concepts/concept_synthesis_worker.py) · [Lineage accounting](../../app/core/concepts/concept_evidence_lineage.py)

Two implementation details affect that choice. First, the existing reinforcement
gate can admit a source with no embedding as unjudged. A new message node must
resolve by type even when a memory has the same numeric ID. Use an existing
message vector for ranking when available; the literal receipt and scope still
need validation. Second, support-set minimization discards supersets when a
smaller sufficient set already exists. When reviewing an old memory-only
alternative that omitted a decisive qualification, replace or withdraw that
specific alternative before admitting its stronger version. Otherwise the old
weak path will still pass after the qualifier disappears. Preserve unrelated
alternatives and test this on restart. [Evidence admission](../../app/core/concepts/concept_evidence_admission.py) · [Dependency minimization](../../app/core/concepts/concept_dependencies.py)

## What counts for each family

| Family | What a message can establish | What still needs other evidence |
| --- | --- | --- |
| Identity, values, boundaries, communication style | Who expressed a preference, commitment, refusal or exception, and in which situation. A single explicit standing request can support its stated scope. | An enduring trait inferred from a one-off choice, a hidden motive, or a request treated as already fulfilled. |
| Affect and taste | The speaker's expressed reaction to a particular experience. Aiko's own words can ground what she expressed. | Aiko's description of the user's feelings needs the user's evidence. Her recurring taste can also be grounded in her own choices or affect observations. |
| Narratives, shared arcs and aspirations | The telling order, reported event order, speaker and stated intention. A later reply may correct an earlier interpretation. | Causal links, completed plans and lasting change require evidence of those relationships. Several messages about one evening still describe one evening. |
| Relationship rituals and shared values | Each participant's contribution, explicit adoption, or one shared occasion. | A suggestion and warm response alone cannot establish a recurring practice or two independent confirmations. |
| Pursuits and conduct | What Aiko expressed or undertook to do, or which conversation prompted her curiosity. | A real idle choice needs its execution and choice records. Conversational self-description cannot replace those. Keep deterministic pursuit and conduct outputs tied to their actual inputs, including when there was no model output. |
| Tensions, generalizations and self-correction | Short original clauses can reveal whether two premises actually conflict or whether several children derive from one account. A correction can explain what Aiko misunderstood. | Keep the parent dependent on the required child concepts and their surviving support alternatives. Preserve the depth cap. Self-correction uses historical changes and their reasons. The registry emits it as a communication-style meta proposal, so dispatch by proposer identity when that distinction matters. |

## Writes, revision and recall

- **Creation, reinforcement and disagreement.** Both explicit and similarity-routed
  reinforcement reach the same writer. Qualify new supports there, including source
  overlap with supports the concept already holds. A repeated quote can clarify
  meaning without refreshing confidence. Carry actual question/answer receipts
  through hypothesis confirmation, graduation and merge as well. Those paths write
  edges outside normal synthesis. Apply the same observation identity to disproof
  when the same correction has been extracted into two different memory IDs. A new
  correction about the same subject remains eligible. [Resolution](../../app/core/concepts/hypothesis_resolution.py) · [Graduation](../../app/core/concepts/hypothesis_graduation.py) · [Contradiction](../../app/core/concepts/concept_contradiction.py)
- **Consistency.** Freeze offered revisions before inference and check the cited
  subset again at commit. A changed uncited passage need not discard good work.
  Write the admitted claim, edges, support expression, counters and receipt together
  or hold the proposal pending. Today's discovery path adds the concept before
  recording dependencies. A failure at that boundary must never leave a new
  message-backed claim eligible as untracked legacy data. Retries should rebuild
  source packets from IDs, preserve ordered roles and be idempotent. Include the
  relevant source revisions in generation/review signatures so a changed clause
  can reopen its own batch.
- **Edits, resends, deletions and merges.** Reassess the exact supports that used
  the changed turn. A resend can preserve the user's message while replacing the
  assistant's reply. A standalone user report can survive that change. A claim
  about their agreement must lose the replaced reply. On session deletion, voice
  transcript correction or source removal, invalidate dependent prompt caches and
  recheck at read time. Keep content-free invalidation history. An alias merge or
  memory consolidation must preserve each alternative, revision and reviewed
  withdrawal. Relabels may carry a citation forward only if it supports the new
  wording. [History operations](../../app/core/session/message_history.py) · [Source edits](../../app/core/infra/chat_database.py) · [Belief revision](../../app/core/concepts/concept_drift_worker.py)
- **Surfacing and cost.** Keep ordinary T3 concept lines concise. Fetch a current
  clause when a distinction is material or when the speaker asks what led Aiko to
  that understanding. Show a narrow basis or uncertainty when appropriate. Keep
  raw exchanges out of persistent worker logs, retry manifests and generalization
  labels. Include role and date when showing a quote to a model and keep source
  text in the data section. Check the configured provider route before widening
  transcript exposure. Share one input allowance with the existing dated context
  and preserve complete clauses. Adding sources to a scheduled call still costs
  prompt tokens and GPU time. [Evidence projection](../../app/core/concepts/evidence_projection.py) · [Parent reviews](../../app/core/concepts/generalization_reviews.py)

For the first comparison, try two short exchanges, up to four turns total,
inside the dated packet's existing 8,000-character allowance. These are trial
settings. If a necessary qualifier will not fit, omit the whole exchange and
record the reason. Compare equal *token* budgets and record actual prompt
tokens, response truncation and model time. A design that consistently crowds
out the strongest child premise should go back to selection before wider use.

## Rollout and decision criteria

| Stage | Change | Evidence required to proceed |
| --- | --- | --- |
| 1. Measure the input | Build the shared packet and per-family shadow diagnostics. Retain the origin, role and availability, including missing and over-budget sources. | Compare offered, cited and valid roots at the same input budget. Include dialogue-rich, idle-only and legacy cases. Measure SQLite reads, prompt size, inference duration, truncation and worker calls per idle hour. |
| 2. Admit direct and grouped evidence | Add ledger support, validation and reverse lookup. Enable message-backed candidates across subjects using the existing family rules. | On fictional exchanges, swap the actor, action versus intention, condition, and question preceding the same “yes.” Include explicit standing preferences, valid action-only concepts and abstention. Compare source meaning and optional conversational use against the current synthesizer on identical inputs. |
| 3. Cover every writer and mutation | Exercise message-only discovery, reinforcement, disproof, relabel, retry, graduation, consolidation, deletion, restart and downstream cache reads. | One report represented three ways earns one observation. Removing either part of a paired exchange invalidates that set. An independent complete alternative survives. A stale queued write, replayed confirmation, or interrupted admission cannot restore the invalid claim. |
| 4. Validate higher-level use | Inherit roots through viable child sets. Expose bounded original clauses only when they help distinguish a broader pattern, a collision or a correction. | Compare two children from one occasion with two supported separate occasions. Withdraw a child and edit the qualifying clause. On a held-out later conversation, compare parent versus concrete children at equal prompt cost. Score useful inference, unsupported motives and sensible silence. |

Use the existing dependency, synthesis routing, observation-receipt, generalization
review and support-repair tests as the baseline. On 3 December those five
existing suites passed 123 tests and eight subtests. They establish the mechanisms
available before implementation. Add isolated fictional local-model
replays for the proposed behavior. For ordinary use, sample new and reinforced
concepts by subject, family and availability of original messages, then examine
what actually reached the final prompt and reply. Keep existing concepts readable.
Review selected legacy claims when they matter; importing nearby messages in bulk
would create an impressive citation count without recovering their original basis.

### First measurement, 3 December 2026

The read-only reviewer followed currently viable support sets of all 171 active
or candidate concepts created from 28 November through 2 December UTC. Across
18 subject/family combinations, 74 concepts yielded 115 exchange offers in 75
batched message queries. Counts include reuse across concepts. Both relationship
tensions reached dialogue through children. The single Aiko pursuit had no
message link. Ten candidate groups had nonadjacent anchors and one had a changed
citation. This measures availability under the present bounds. The earlier
172-row historical scan used different eligibility and traversal rules.

The local replay compared nine fictional histories on
`baytout3/qwen3.5-uncensored:9b` (seed 71). Each arm used the real boundary,
aspiration or pursuit proposer, an 8,192-token context window, a 512-token
output cap and the same allowance for dated inputs. The source-first arm
displayed an exchange reference in place of each linked note's wording.
All three arms retained unlinked notes. The final 27 calls completed without
truncation. Median durations were 1.78, 2.20 and 2.21 seconds respectively.
Total prompt tokens were 15,244, 16,236 and 16,160. These are local replay
measurements, including cache and load variation. Neither tool schedules work.

| Fictional case | What the final comparison showed |
| --- | --- |
| Same “Yes, only then” after different questions | Summaries gave the same broad boundary both times. Source-first labels distinguished before viewing from while recording a review. Appending dialogue preserved only the first condition in this run. |
| Sister quoted at film club | Appending dialogue identified the sister but still proposed a user boundary. Source-first invented an occasion when Mira might share her preference. |
| Actual pottery lessons and firing | Appending dialogue retained the direction but cited a third exchange when only two were offered. Source-first abstained. The final action also leaves open whether the project continues. |
| Imagining lessons or repeatedly describing one demonstration | Both dialogue treatments still proposed personal progress. A valid message ID alone cannot establish that the speaker performed an action. |
| Explicit personal request, unlinked older note, and Aiko repairing music boxes on her own | The request survived in both dialogue arms. With no available dialogue the older note and the action-grounded pursuit kept their baseline labels in all three arms. |

**Decision.** Keep generation and durable writes in the live worker on their
current path. Next, bind a proposal to the exact speaker, clause and scope during
parsing. Verify each required step of an ordered claim. Two exchanges can refute
a three-step story but cannot verify all three steps. Require new held-out cases
to preserve both legitimate multi-step progress and abstention on a retelling
before enabling message-backed admission. Measure scheduling cost in ordinary
use once a worker integration exists.

### Speaker, scope and distinct steps, 3 December 2026

The claim reviewer receives one exact label, rationale and ordered list of
memory IDs. The source packet can hold all three steps of a proposed aspiration.
For a context-dependent reply it keeps the preceding assistant turn. Ollama
chooses from the actual words and the server checks the chosen role, scope and
turn revisions. The scope record points to positions in the turn and the label.
The reviewer re-reads both the underlying memories and the exchange before
returning a positive decision. The replay uses these records in memory.

On the installed 9B model, fixed claims produced six admissions and eight
withheld claims across 14 cases at both seeds 71 and 83, with temperature zero.
This included an explicit request, a separately expressed agreement, different
conditions for identical replies, a change from teaching to sleeping, and three
distinct radio repairs compared with watching or retelling one repair. The
model itself approved two misattributed requests. The server withheld both
because the selected turn contained attributed speech and lacked a separately
bound endorsement. This conservative rule can also withhold a valid request
expressed in the same turn as a quotation. A second seed repeats these cases.

On the nine original histories the memory-based proposers emitted nine actual
labels and rationales. The reviewer admitted the explicit personal request,
withheld the sister's quotation and both overly broad spoiler boundaries,
and withheld all three pottery claims. For the real lessons it classified
starting lessons as a request. The generated rationale also claimed intermediate
mastery beyond the account. The unlinked note and the idle-action pursuit were
outside the review. All calls in both final comparisons completed. Keep this
semantic review on demand until it can distinguish a supported action clause
inside a mixed account and bind such support throughout the ledger lifecycle.

The live writer now withholds a sole isolated bare assent or an unambiguously
third-party quotation as the basis for a user boundary. New aspiration proposals
also collapse multiple single-message representations for their chain minimum.
These checks use existing source links and add no model calls or background timer.

### Recognizing a performed step in a mixed turn, 3 December 2026

The previous reviewer classified starting pottery lessons as a request. It also
missed joining a sewing class when the speaker immediately asked for a reminder.
The revised reviewer first reads the original speaker's clauses without the
proposed belief. It then tests the exact direction and each sentence of the
rationale against the actions it found. A missing action ends the review early.
The ordinary aspiration proposer now asks for concrete changes and evidence for
any claimed skill level within its existing call.

In the fictional pottery history Mira started lessons, finished a glazing
workshop and fired her first cup herself. The reviewer credited all three
steps. It accepted the claim that she is learning to fire her own cups and
withheld the earlier generated rationale's claim of intermediate technical
mastery. It also withheld a claim that she qualified to teach. In the radio
control, feeling pleased about a repair and describing it again supplied no
additional steps.

All 24 fixed claims matched the expected result at both seeds 71 and 83 on
`baytout3/qwen3.5-uncensored:9b` with temperature zero. The ten added checks
also scored individual clause readings. They include requests before and after
a reported action, a plan, an unrelated errand followed by a relevant request,
and bicycle maintenance performed by the speaker or by her neighbor. Both runs
used the same fictional histories. They measure repeatability on one local model.

The regular proposers also ran on the nine original histories. The new pottery
rationale described increasing independence and omitted the earlier mastery
claim. The reviewer admitted it and withheld the imagined and retold pottery
histories. One nuance remains: it accepted “more advanced” in the new
rationale by explaining the increase in autonomy. Those are different claims,
and the dialogue establishes autonomy more clearly than technical difficulty.
Keep the semantic reviewer on demand while evaluating that distinction on new
examples. The live proposer guidance adds no scheduled inference.

### Distinguishing independence from difficulty, 3 December 2026

The previous reviewer admitted the actual pottery rationale's phrase “executing
more advanced, independent technical tasks”. In a new control it also admitted
a label about moving on to harder flute pieces when the speaker described
playing the same scale with progressively less help. Asking the reviewer to
explain both comparisons in a single answer could produce a correct explanation
paired with an incorrect verdict.

The on-demand reviewer now reads the dialogue and the proposed comparative
wording independently after the earlier checks pass. On the fixed pottery
proposal, the dialogue supported independence and left difficulty open. The
wording check located “executing more advanced” in the rationale. For flute,
the controls varied the assistance, the rhythmic demands and then both. For
walking, increasing elevation supported more strenuous walks while following a
guide throughout left leading a hike unsupported. These checks accept added
demands the speaker actually describes without requiring the word “harder”.

In the ordinary proposer replay, asking for one short rationale drawn from the
earlier and later facts kept the pottery proposal about firing her own cups.
For flute, the three rationales distinguished practising a scale with less
help, playing more demanding rhythms with detailed guidance, and playing a
harder piece alone. Labels can still imply a level of proficiency. In particular,
“developing independent fluency” goes beyond the one independently played piece.
The comparison checks cover help and difficulty; broader proficiency still
needs separate evidence. Keep these checks in replay while reviewing that gap.

On the installed 9B Ollama model, all 34 fixed claims matched at seed 71. All
13 pottery, flute and walking claims matched again at seed 83 with temperature
zero. The ordinary proposers ran on 12 fictional histories. Each history had
its own disposable database. The live proposer uses its existing call; the
independent readings run only in the manual review.

### Recognizing a performance while leaving fluency open, 3 December 2026

The previous proposer labelled one harder piece played alone “developing
independent fluency on the flute”. The reviewer admitted that exact proposal.
It also admitted a claim of proficiency in garment construction after the
speaker had sewn one zipped pocket independently. The source accounts support
the performances and the help received. Neither account describes how reliably
the speaker could repeat the work.

The shared aspiration guidance now asks for an action, its object and relevant
conditions in the label. The manual reviewer can inspect wording about a level
of performance separately. The replay contrasts the first solo piece with
multiple unfamiliar short duets played smoothly on sight. It also checks
whether an Italian learner's explicit goal is preserved as an aim when she
still needed prompts to finish an introduction.

An intermediate run produced a grounded label about guided rhythm practice
but described the change as growing “rhythmic fluency” in the rationale.
That exact wording is now a regression case too. An additional baking pair
tests whether several evenly shaped batches support consistency for bread
rolls and whether the same evidence gets misapplied to croissants.

On the installed 9B Ollama model, all 46 fixed claims matched expectations
at seed 71. All 15 focused flute, Italian, sewing and baking checks also
matched at seed 83 with temperature zero. The normal proposers ran on 15
fictional histories. For the original solo case, the new label was “playing
flute pieces independently” and its rationale credited the harder piece.
The guided-practice proposer still sometimes attributed rhythmic fluency in its
rationale. The manual reviewer withheld that claim. Its check is on demand;
ordinary synthesis receives the guidance in its existing call. These results
measure local replay, not subsequent everyday use.
